from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Connection,
    DateTime,
    Engine,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    create_engine,
    event,
    func,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import Settings


def connect(settings: Settings, *, bootstrap: bool = False) -> Engine:
    showcase = settings.auth_mode == "showcase"
    engine = create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_timeout=4,
        pool_size=2 if showcase else 5,
        max_overflow=0 if showcase else 10,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 4,
            **(
                {}
                if showcase
                else {
                    "options": "-c statement_timeout=5000 -c lock_timeout=3000 -c idle_in_transaction_session_timeout=15000"
                }
            ),
        },
    )

    @event.listens_for(engine, "begin")
    def check_workspace(conn: Connection) -> None:
        if showcase:
            if not bootstrap:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL statement_timeout = 5000")
            conn.exec_driver_sql("SET LOCAL lock_timeout = 3000")
        if (
            conn.scalar(
                text("SELECT workspace FROM public.workspace_binding WHERE id=1")
            )
            != settings.workspace
        ):
            raise SQLAlchemyError("Database workspace mismatch")

    return engine


class Base(DeclarativeBase):
    pass


class WorkspaceBinding(Base):
    __tablename__ = "workspace_binding"
    __table_args__ = (CheckConstraint("id = 1"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    workspace: Mapped[str]


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer: Mapped[str]
    subject: Mapped[str]


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (CheckConstraint("amount > 0 AND length(currency)=3"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str]


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("owner", "request_key"),
        CheckConstraint(
            "status in ('queued','done','failed') AND attempts BETWEEN 0 AND 3"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str]
    request_key: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    available: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    result: Mapped[str | None]


class Event(Base):
    __tablename__ = "job_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    action: Mapped[str]
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
