from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class Supplier(Base):
    __tablename__ = "suppliers"
    code: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    number: Mapped[str] = mapped_column(primary_key=True)
    supplier: Mapped[str] = mapped_column(ForeignKey("suppliers.code"))
    data: Mapped[dict] = mapped_column(JSON)


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"
    number: Mapped[str] = mapped_column(primary_key=True)
    po: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), index=True)
    data: Mapped[dict] = mapped_column(JSON)


class Verification(Base):
    __tablename__ = "invoice_verifications"
    digest: Mapped[str] = mapped_column(primary_key=True)
    identity_key: Mapped[str | None] = mapped_column(unique=True)
    matched_po: Mapped[str | None] = mapped_column(
        ForeignKey("purchase_orders.number"), unique=True
    )
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    actor: Mapped[str]
    report: Mapped[dict] = mapped_column(JSON)
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
