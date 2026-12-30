"""Read-only projections for the role-scoped dashboard."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import Date, String, and_, case, cast, func, or_, select
from sqlalchemy.orm import Session

from .auth import Principal
from .config import Settings
from .db import Invoice, Ticket
from .invoicing.models import Verification
from .orchestration.models import Audit, Run
from .orchestration.service import view
from .support.models import Draft, Policy
from .support.workflow import CATALOG


def domains(user: Principal) -> tuple[str, ...]:
    allowed = {
        "admin": ("support", "invoice"),
        "viewer": ("support", "invoice"),
        "finance": ("invoice",),
        "support": ("support",),
    }
    if user.role not in allowed:
        raise HTTPException(403, "Workspace access denied")
    return allowed[user.role]


def router(auth: Callable, session: Callable, settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/dashboard", tags=["dashboard"])

    @api.get("/config")
    def config() -> dict:
        key = settings.supabase_publishable_key
        return {
            "mode": settings.auth_mode,
            "origin": str(settings.supabase_url)
            if settings.auth_mode == "supabase"
            else None,
            "publishable": key
            if settings.auth_mode == "supabase"
            and key
            and key.startswith("sb_publishable_")
            else None,
        }

    @api.get("/history/{key}")
    def history(
        key: UUID, user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> dict:
        if settings.auth_mode != "showcase":
            raise HTTPException(404)
        run = db.get(Run, str(key))
        if not run or run.kind not in domains(user):
            raise HTTPException(404)
        events = db.scalars(
            select(Audit).where(Audit.run_id == run.id).order_by(Audit.id)
        )
        return {
            "workflow": view(run),
            "proposal": {},
            "executed": None,
            "current": False,
            "history": [
                {"status": e.event, "actor": e.actor, "at": e.created} for e in events
            ],
        }

    @api.get("/overview")
    def overview(
        days: Literal["7", "14", "30"] = "7",
        user: Principal = Depends(auth),
        db: Session = Depends(session),
    ) -> dict:
        kinds = domains(user)
        counts = dict(
            db.execute(
                select(Run.status, func.count())
                .where(Run.kind.in_(kinds))
                .group_by(Run.status)
            ).all()
        )
        totals = {}
        for kind, table in (("support", Ticket), ("invoice", Invoice)):
            if kind in kinds:
                totals[kind] = db.scalar(select(func.count()).select_from(table))
        first = datetime.now(UTC).date() - timedelta(days=int(days) - 1)
        day = cast(func.timezone("UTC", Audit.created), Date)
        rows = db.execute(
            select(day, Run.kind, func.count())
            .join_from(Audit, Run)
            .where(Run.kind.in_(kinds), day >= first)
            .group_by(day, Run.kind)
        )
        activity = [
            {"date": str(first + timedelta(days=i)), **dict.fromkeys(kinds, 0)}
            for i in range(int(days))
        ]
        for date, kind, count in rows:
            if (date - first).days < len(activity):
                activity[(date - first).days][kind] = count
        return {"counts": counts, "totals": totals, "activity": activity}

    @api.get("/policies")
    def policies(
        user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> list[dict]:
        if "support" not in domains(user):
            raise HTTPException(403, "Support access required")
        return [
            {"code": row.code, "body": row.body}
            for row in db.scalars(
                select(Policy).where(Policy.code.in_(CATALOG)).order_by(Policy.code)
            )
            if CATALOG.get(row.code) == row.body
        ]

    @api.post("/records/{kind}")
    def records(
        kind: Literal["support", "invoice", "audit", "approval"],
        q: str = Body("", embed=True, max_length=100),
        page: int = Query(1, ge=1, le=1000000),
        status: str = Query("", max_length=32),
        user: Principal = Depends(auth),
        db: Session = Depends(session),
    ) -> dict:
        kinds = domains(user)
        if kind in ("support", "invoice") and kind not in kinds:
            raise HTTPException(403, "Workspace access denied")
        if kind == "support":
            intent = Draft.analysis["intent"].as_string()
            stage = func.coalesce(
                Run.status,
                case((Draft.ticket_id.is_not(None), "draft"), else_="unprocessed"),
            )
            query = (
                select(
                    Ticket.id,
                    Ticket.subject,
                    Ticket.customer,
                    Draft.created,
                    intent.label("intent"),
                    Draft.verification,
                    Run.id.label("run"),
                    stage.label("status"),
                )
                .outerjoin(Draft, Draft.ticket_id == Ticket.id)
                .outerjoin(Run, and_(Run.kind == "support", Run.source_id == Ticket.id))
                .order_by(Ticket.id.desc())
            )
            searchable = [
                Ticket.subject,
                Ticket.customer,
                intent,
                cast(Ticket.id, String),
            ]
        elif kind == "invoice":
            number = Verification.report["document"]["number"].as_string()
            duplicate = (
                select(Verification.digest)
                .where(
                    Verification.invoice_id == Invoice.id,
                    Verification.identity_key.is_(None),
                )
                .correlate(Invoice)
                .exists()
            )
            stage = case(
                (duplicate, "duplicate"),
                else_=func.coalesce(
                    Verification.report["status"].as_string(), "unprocessed"
                ),
            )
            query = (
                select(
                    Invoice.id,
                    Invoice.supplier,
                    Invoice.currency,
                    cast(Invoice.amount, String).label("amount"),
                    number.label("number"),
                    Verification.created,
                    Run.id.label("run"),
                    Run.status.label("workflow"),
                    stage.label("status"),
                )
                .outerjoin(
                    Verification,
                    and_(
                        Verification.invoice_id == Invoice.id,
                        Verification.identity_key.is_not(None),
                    ),
                )
                .outerjoin(
                    Run, and_(Run.kind == "invoice", Run.source_id == Invoice.id)
                )
                .order_by(Invoice.id.desc())
            )
            searchable = [Invoice.supplier, number, cast(Invoice.id, String)]
        else:
            stage = Audit.event if kind == "audit" else Run.status
            query = select(
                Run.id, Run.kind, Run.source_id, stage.label("status")
            ).where(Run.kind.in_(kinds))
            searchable = [Run.id, Run.kind, cast(Run.source_id, String)]
            if kind == "audit":
                query = (
                    query.join(Audit, Audit.run_id == Run.id)
                    .add_columns(Audit.actor, Audit.created, Audit.id.label("event_id"))
                    .order_by(Audit.id.desc())
                )
                searchable.append(Audit.actor)
            else:
                query = query.add_columns(Run.created, Run.reason).order_by(
                    Run.created.desc()
                )
        if status:
            query = query.where(stage == status)
        if q.strip():
            query = query.where(
                or_(
                    *(
                        column.icontains(q.strip(), autoescape=True)
                        for column in searchable
                    )
                )
            )
        total = db.scalar(
            select(func.count()).select_from(query.order_by(None).subquery())
        )
        rows = db.execute(query.limit(12).offset((page - 1) * 12)).mappings()
        return {"total": total, "items": [dict(row) for row in rows]}

    return api
