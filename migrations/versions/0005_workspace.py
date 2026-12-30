"""Bind one database and its checkpoint store to exactly one deployment."""

import os
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from dotenv import dotenv_values

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    env = {**dotenv_values(".env"), **os.environ}
    mode = env.get("AUTH_MODE", "supabase")
    tenant = env.get("TENANT_ID")
    if mode == "showcase" and not tenant:
        if op.get_bind().scalar(
            sa.text(
                "SELECT EXISTS(SELECT FROM tickets UNION ALL SELECT FROM invoices UNION ALL SELECT FROM jobs)"
            )
        ):
            raise ValueError("Showcase requires an empty database")
        workspace = "showcase"
    elif mode == "demo" and not tenant:
        workspace = "demo"
    elif mode == "supabase" and tenant and UUID(tenant).int:
        workspace = str(UUID(tenant))
    else:
        raise ValueError("Set AUTH_MODE and TENANT_ID before binding this database")
    table = op.create_table(
        "workspace_binding",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("workspace", sa.String, nullable=False),
        sa.CheckConstraint("id = 1"),
    )
    op.bulk_insert(table, [{"id": 1, "workspace": workspace}])
    op.execute("ALTER TABLE workspace_binding ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON workspace_binding FROM PUBLIC")


def downgrade() -> None:
    op.drop_table("workspace_binding")
