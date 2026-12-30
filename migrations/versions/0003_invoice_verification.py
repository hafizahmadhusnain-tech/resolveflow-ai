"""invoice_verification

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-30 14:57:34.939798

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "suppliers",
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("code"),
    )
    op.create_table(
        "purchase_orders",
        sa.Column("number", sa.String(), nullable=False),
        sa.Column("supplier", sa.String(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["supplier"],
            ["suppliers.code"],
        ),
        sa.PrimaryKeyConstraint("number"),
    )
    op.create_table(
        "goods_receipts",
        sa.Column("number", sa.String(), nullable=False),
        sa.Column("po", sa.String(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["po"],
            ["purchase_orders.number"],
        ),
        sa.PrimaryKeyConstraint("number"),
    )
    op.create_index(
        op.f("ix_goods_receipts_po"), "goods_receipts", ["po"], unique=False
    )
    op.create_table(
        "invoice_verifications",
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("identity_key", sa.String(), nullable=True),
        sa.Column("matched_po", sa.String(), nullable=True),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
        ),
        sa.ForeignKeyConstraint(
            ["matched_po"],
            ["purchase_orders.number"],
        ),
        sa.PrimaryKeyConstraint("digest"),
        sa.UniqueConstraint("identity_key"),
        sa.UniqueConstraint("matched_po"),
    )
    op.create_index(
        op.f("ix_invoice_verifications_invoice_id"),
        "invoice_verifications",
        ["invoice_id"],
        unique=False,
    )
    for table in (
        "suppliers",
        "purchase_orders",
        "goods_receipts",
        "invoice_verifications",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_invoice_verifications_invoice_id"), table_name="invoice_verifications"
    )
    op.drop_table("invoice_verifications")
    op.drop_index(op.f("ix_goods_receipts_po"), table_name="goods_receipts")
    op.drop_table("goods_receipts")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
