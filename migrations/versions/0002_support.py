"""Support records and pgvector policy index."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "customers",
        sa.Column("email", sa.String(), primary_key=True),
        sa.Column("verified", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "customer_orders",
        sa.Column("reference", sa.String(), primary_key=True),
        sa.Column(
            "email", sa.String(), sa.ForeignKey("customers.email"), nullable=False
        ),
        sa.Column("delivered", sa.Date()),
    )
    op.create_table(
        "refund_policies",
        sa.Column("code", sa.String(), primary_key=True),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("embedding", Vector(16), nullable=False),
    )
    op.create_table(
        "support_drafts",
        sa.Column("source_key", sa.String(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id"),
            unique=True,
            nullable=False,
        ),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("analysis", sa.JSON(), nullable=False),
        sa.Column("verification", sa.String(), nullable=False),
        sa.Column("policy_code", sa.String()),
        sa.Column("reply", sa.String(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    for name in ("customers", "customer_orders", "refund_policies", "support_drafts"):
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for name in ("support_drafts", "refund_policies", "customer_orders", "customers"):
        op.drop_table(name)
