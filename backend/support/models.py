from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class Customer(Base):
    __tablename__ = "customers"
    email: Mapped[str] = mapped_column(primary_key=True)
    verified: Mapped[bool]


class Order(Base):
    __tablename__ = "customer_orders"
    reference: Mapped[str] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(ForeignKey("customers.email"))
    delivered: Mapped[date | None]


class Policy(Base):
    __tablename__ = "refund_policies"
    code: Mapped[str] = mapped_column(primary_key=True)
    body: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(16))


class Draft(Base):
    __tablename__ = "support_drafts"
    source_key: Mapped[str] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), unique=True)
    actor: Mapped[str]
    analysis: Mapped[dict] = mapped_column(JSON)
    verification: Mapped[str]
    policy_code: Mapped[str | None]
    reply: Mapped[str]
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
