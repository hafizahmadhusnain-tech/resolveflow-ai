from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import Principal

from . import service
from .contracts import Decision, Start, Summary
from .models import Action, Audit, Run
from .sources import load_source


def router(auth: Callable, session: Callable, demo: bool) -> APIRouter:
    api = APIRouter(prefix="/workflows", tags=["agent workflows"])

    @api.post("", response_model=Summary)
    def start(
        request: Start, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> Summary:
        with db.begin():
            return service.start(db, user, request)

    @api.get("")
    def inbox(
        user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> list[Summary]:
        query = select(Run).where(Run.status.in_(("pending", "approved")))
        if user.role != "admin":
            if user.role not in ("support", "finance"):
                raise HTTPException(403, "Workflow access denied")
            query = query.where(
                Run.kind == ("support" if user.role == "support" else "invoice")
            )
        return [
            service.view(row)
            for row in db.scalars(query.order_by(Run.created).limit(100))
        ]

    @api.get("/{key}")
    def status(
        key: UUID, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> Summary:
        return service.view(service.lookup(db, str(key), user))

    @api.get("/{key}/review")
    def review(
        key: UUID, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> dict:
        run = service.lookup(db, str(key), user, True)
        action = db.get(Action, run.id)
        events = db.scalars(
            select(Audit).where(Audit.run_id == run.id).order_by(Audit.id)
        )
        source = load_source(db, run.kind, run.source_id)
        return {
            "workflow": service.view(run),
            "proposal": source.payload,
            "current": source.fingerprint == run.fingerprint and not source.reason,
            "executed": action.payload if action else None,
            "history": [
                {"status": event.event, "actor": event.actor, "at": event.created}
                for event in events
            ],
        }

    @api.post("/{key}/decision")
    def decide(
        key: UUID,
        request: Decision,
        user: Principal = Depends(auth),
        db: Session = Depends(session),
    ) -> Summary:
        with db.begin():
            return service.decide(db, user, str(key), request, demo)

    @api.post("/{key}/resume")
    def resume(
        key: UUID, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> Summary:
        with db.begin():
            return service.resume(db, user, str(key))

    return api
