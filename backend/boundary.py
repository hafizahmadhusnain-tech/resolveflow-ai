"""ASGI resource limits and request telemetry, before request body parsing."""

import asyncio
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Settings
from .invoicing.extract import MAX_BYTES
from .observability import emit, request_id


class Window:
    def __init__(self, capacity: int = 8192):
        self.capacity = capacity
        self.lock = Lock()
        self.counts: dict[tuple[str, str], int] = {}
        self.minute = -1

    def check(self, bucket: str, identity: str, limit: int) -> int:
        with self.lock:
            now = int(monotonic())
            if now // 60 != self.minute:
                self.minute = now // 60
                self.counts.clear()
            key = (bucket, identity)
            if self.counts.get(key, 0) >= limit or (
                key not in self.counts and len(self.counts) >= self.capacity
            ):
                return 60 - now % 60
            self.counts[key] = self.counts.get(key, 0) + 1
            return 0


class Boundary:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings
        self.limits = Window()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = monotonic()
        trace = uuid4().hex
        reset = request_id.set(trace)
        status = 500
        sent = False
        path = scope["path"]
        upload = path == "/invoices/verify"
        cap = MAX_BYTES + 65536 if upload else 65536
        consumed = 0

        async def output(message: Message) -> None:
            nonlocal status, sent
            if message["type"] == "http.response.start":
                status = message["status"]
                sent = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = trace
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                if not path.startswith("/app/assets/"):
                    headers["Cache-Control"] = "no-store"
                if path.startswith("/app/"):
                    origin = (
                        str(self.settings.supabase_url or "")
                        if self.settings.auth_mode == "supabase"
                        else ""
                    )
                    headers["Content-Security-Policy"] = (
                        f"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; connect-src 'self' {origin}".rstrip()
                    )
            await send(message)

        async def bounded() -> Message:
            nonlocal consumed
            try:
                message = await asyncio.wait_for(
                    receive(), timeout=max(0, 15 - (monotonic() - started))
                )
            except TimeoutError as exc:
                raise HTTPException(408, "Request body timeout") from exc
            consumed += len(message.get("body", b""))
            if consumed > cap:
                raise HTTPException(413, "Request too large")
            return message

        async def reject(code: int, detail: str, headers: dict | None = None) -> None:
            await JSONResponse({"detail": detail}, code, headers=headers)(
                scope, receive, output
            )

        try:
            headers = Headers(scope=scope)
            client = (scope.get("client") or ("unknown", 0))[0]
            delay = self.limits.check("ip", client, self.settings.requests_per_minute)
            if upload and not delay:
                delay = self.limits.check(
                    "upload", client, self.settings.uploads_per_minute
                )
            if delay:
                await reject(429, "Rate limit exceeded", {"Retry-After": str(delay)})
                return
            size = headers.get("content-length", "0")
            if (
                not size.isdigit()
                or not size.isascii()
                or len(size) > 12
                or len(headers.getlist("content-length")) > 1
                or len(headers.getlist("authorization")) > 1
                or len(headers.getlist("content-type")) > 1
                or len(headers.getlist("content-encoding")) > 1
            ):
                await reject(400, "Invalid request headers")
                return
            if int(size) > cap:
                await reject(413, "Request too large")
                return
            if headers.get("content-encoding", "identity").lower() != "identity":
                await reject(415, "Unsupported content encoding")
                return
            await self.app(scope, bounded, output)
        except Exception as exc:
            emit("server_error", category=type(exc).__name__)
            if sent:
                raise
            await reject(500, "Internal server error")
        finally:
            route = getattr(scope.get("route"), "path", "unmapped")
            emit(
                "request",
                route=route,
                status=status,
                elapsed_ms=int((monotonic() - started) * 1000),
            )
            request_id.reset(reset)
