from collections.abc import Callable

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import Principal
from backend.config import Settings

from .mail import Gmail, parse
from .models import Draft
from .workflow import MockCRM, Result, process

DEMO = b"From: buyer@example.test\r\nSubject: Refund request ORD-1001\r\n\r\nCan I return my purchase?"


def router(settings: Settings, auth: Callable, session: Callable) -> APIRouter:
    api = APIRouter(prefix="/support", tags=["support"])

    def agent(user: Principal = Depends(auth)) -> Principal:
        if user.role not in ("admin", "support"):
            raise HTTPException(403, "Support access required")
        return user

    @api.post("/demo")
    def demo(
        user: Principal = Depends(agent), db: Session = Depends(session)
    ) -> Result:
        if settings.auth_mode != "demo":
            raise HTTPException(404, "Demo disabled")
        with db.begin():
            return process(db, "demo:1", user.id, parse(DEMO), MockCRM())

    def mailbox(user: Principal = Depends(agent)) -> Gmail:
        if user.role != "admin":
            raise HTTPException(403, "Mailbox admin required")
        if settings.auth_mode == "demo" or not settings.gmail_access_token:
            raise HTTPException(503, "Gmail unavailable")
        return Gmail(settings.gmail_access_token.get_secret_value())

    @api.get("/gmail")
    def inbox(reader: Gmail = Depends(mailbox)) -> list[str]:
        try:
            return reader.inbox()
        except (httpx.HTTPError, ValueError, RecursionError):
            raise HTTPException(502, "Gmail listing failed") from None

    @api.post("/gmail/{message_id}")
    def gmail(
        message_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,128}$"),
        user: Principal = Depends(agent),
        reader: Gmail = Depends(mailbox),
        db: Session = Depends(session),
    ) -> Result:
        try:
            raw = reader.fetch(message_id)
        except (httpx.HTTPError, ValueError, RecursionError):
            raise HTTPException(502, "Gmail import failed") from None
        try:
            mail = parse(raw)
        except ValueError:
            raise HTTPException(422, "Unsupported message") from None
        with db.begin():
            return process(db, "gmail:" + message_id, user.id, mail, MockCRM())

    @api.get("/drafts/{ticket_id}")
    def draft(
        ticket_id: int, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> Result:
        if user.role != "viewer":
            agent(user)
        record = db.scalar(select(Draft).where(Draft.ticket_id == ticket_id))
        if record is None:
            raise HTTPException(404, "Draft not found")
        return Result.model_validate(record)

    return api
