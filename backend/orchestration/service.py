from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import Principal

from .contracts import Decision, Kind, Start, Summary
from .graph import advance
from .models import Audit, Run
from .sources import load_source


def authorize(user: Principal, kind: Kind) -> None:
    if user.role not in ("admin", {"support": "support", "invoice": "finance"}[kind]):
        raise HTTPException(403, "Workflow access denied")


def view(run: Run) -> Summary:
    return Summary.model_validate(run)


def record(db: Session, run: Run, user: Principal) -> Summary:
    db.flush()
    db.add(Audit(run_id=run.id, actor=user.id, event=run.status))
    return view(run)


def lookup(db: Session, key: str, user: Principal, lock: bool = False) -> Run:
    run = db.get(Run, key, with_for_update=lock)
    if not run:
        raise HTTPException(404, "Workflow missing")
    authorize(user, run.kind)
    return run


def start(db: Session, user: Principal, request: Start) -> Summary:
    authorize(user, request.kind)
    identity = f"run:{request.kind}:{request.source_id}"
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(identity, 0))))
    existing = db.scalar(
        select(Run).filter_by(kind=request.kind, source_id=request.source_id)
    )
    if existing:
        return view(existing)
    source = load_source(db, request.kind, request.source_id)
    run = Run(
        id=str(uuid4()),
        kind=request.kind,
        source_id=request.source_id,
        initiator=user.id,
        fingerprint=source.fingerprint,
        reason=source.reason,
    )
    state = advance(db, run, source)
    if state["status"] not in ("pending", "blocked"):
        raise RuntimeError("Invalid initial state")
    run.status = state["status"]
    db.add(run)
    return record(db, run, user)


def decide(
    db: Session, user: Principal, key: str, request: Decision, demo: bool
) -> Summary:
    if user.role != "admin":
        raise HTTPException(403, "Administrator review required")
    run = lookup(db, key, user, True)
    if not demo and user.id == run.initiator:
        raise HTTPException(403, "Independent reviewer required")
    if request.fingerprint != run.fingerprint:
        raise HTTPException(409, "Review fingerprint mismatch")
    if run.decision == request.decision:
        return view(run)
    if run.status != "pending":
        raise HTTPException(409, "Not awaiting review")
    if request.decision == "approve":
        source = load_source(db, run.kind, run.source_id)
        if source.reason or source.fingerprint != run.fingerprint:
            raise HTTPException(409, "Proposal changed or no longer eligible")
    run.reviewer = user.id
    run.decision = request.decision
    run.decided_at = datetime.now(UTC)
    if run.decision == "reject":
        run.status = advance(db, run)["status"]
        if run.status != "rejected":
            raise RuntimeError("Invalid rejection")
    else:
        run.status = "approved"
    return record(db, run, user)


def resume(db: Session, user: Principal, key: str) -> Summary:
    run = lookup(db, key, user, True)
    if run.status == "completed":
        return view(run)
    if run.status != "approved" or run.decision != "approve" or not run.reviewer:
        raise HTTPException(409, "Approval required")
    source = load_source(db, run.kind, run.source_id)
    state = advance(db, run, source)
    run.status = state["status"]
    run.reason = state["reason"]
    if run.status not in ("completed", "blocked"):
        raise RuntimeError("Invalid execution transition")
    return record(db, run, user)
