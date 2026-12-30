from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base

from .contracts import ACTIONS


class Run(Base):
    @property
    def action(self) -> str:
        return ACTIONS[self.kind]

    __tablename__ = "agent_runs"
    __table_args__ = (
        UniqueConstraint("kind", "source_id"),
        CheckConstraint("kind in ('support','invoice') AND source_id > 0"),
        CheckConstraint(
            "status in ('pending','approved','rejected','blocked','completed')"
        ),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    source_id: Mapped[int]
    initiator: Mapped[str]
    fingerprint: Mapped[str]
    status: Mapped[str]
    reason: Mapped[str | None]
    reviewer: Mapped[str | None]
    decision: Mapped[str | None]
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Action(Base):
    __tablename__ = "agent_actions"
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"), primary_key=True)
    name: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Audit(Base):
    __tablename__ = "agent_audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    actor: Mapped[str]
    event: Mapped[str]
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
