import re
from collections.abc import AsyncGenerator, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from backend.auth import Principal

from .extract import MAX_BYTES
from .models import Verification
from .schema import Report
from .service import verify


async def upload(request: Request) -> bytes:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in ("application/pdf", "multipart/form-data"):
        raise HTTPException(415, "Expected PDF")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES + 65536:
            raise HTTPException(413, "File too large")
        data.extend(chunk)
    if content_type == "multipart/form-data":

        async def stream() -> AsyncGenerator[bytes]:
            yield bytes(data)
            yield b""

        try:
            form = await MultiPartParser(
                request.headers, stream(), max_files=1, max_fields=0
            ).parse()
            try:
                file = form.get("file")
                if (
                    not isinstance(file, UploadFile)
                    or file.content_type != "application/pdf"
                    or not re.fullmatch(
                        r"[^/\\:\x00-\x1f]{1,150}\.pdf", file.filename or "", re.I
                    )
                ):
                    raise HTTPException(415, "Expected PDF file")
                data = await file.read(MAX_BYTES + 1)
            finally:
                await form.close()
        except (MultiPartException, ValueError, KeyError) as exc:
            raise HTTPException(400, "Invalid multipart upload") from exc
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF")
    return bytes(data)


def router(auth: Callable, session: Callable) -> APIRouter:
    api = APIRouter(prefix="/invoices", tags=["invoice verification"])

    def finance(user: Principal = Depends(auth)) -> Principal:
        if user.role not in ("finance", "admin"):
            raise HTTPException(403, "Finance access required")
        return user

    @api.post(
        "/verify",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["file"],
                            "properties": {
                                "file": {"type": "string", "format": "binary"}
                            },
                        }
                    },
                    "application/pdf": {
                        "schema": {"type": "string", "format": "binary"}
                    },
                },
            }
        },
    )
    def submit(
        user: Principal = Depends(finance),
        raw: bytes = Depends(upload),
        db: Session = Depends(session),
    ) -> Report:
        try:
            return verify(db, raw, user.id)
        except TimeoutError:
            raise HTTPException(503, "Document processing busy or timed out") from None
        except RuntimeError:
            raise HTTPException(503, "OCR unavailable") from None
        except ValueError:
            raise HTTPException(
                422,
                "Unreadable or unsupported invoice. Check required fields and line items.",
            ) from None

    @api.get("/{invoice_id}/reports")
    def reports(
        invoice_id: int,
        user: Principal = Depends(auth),
        db: Session = Depends(session),
    ) -> list[Report]:
        if user.role != "viewer":
            finance(user)
        rows = db.scalars(
            select(Verification)
            .where(Verification.invoice_id == invoice_id)
            .order_by(Verification.created.desc())
            .limit(50)
        ).all()
        if not rows:
            raise HTTPException(404, "Report not found")
        return [Report.model_validate(row.report) for row in rows]

    return api
