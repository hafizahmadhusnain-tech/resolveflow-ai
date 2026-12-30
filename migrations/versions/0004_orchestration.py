"""orchestration

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30 15:05:35.584381

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("initiator", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("reviewer", sa.String(), nullable=True),
        sa.Column("decision", sa.String(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind in ('support','invoice') AND source_id > 0"),
        sa.CheckConstraint(
            "status in ('pending','approved','rejected','blocked','completed')"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "source_id"),
    )
    op.create_table(
        "agent_actions",
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_table(
        "agent_audit",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("event", sa.String(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_agent_audit_run_id"), "agent_audit", ["run_id"], unique=False
    )

    for name in ("agent_runs", "agent_actions", "agent_audit"):
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
    # Use the pinned saver migrations in an isolated schema. New tables need
    # ordinary indexes so the entire revision can commit atomically.
    from langgraph.checkpoint.postgres import PostgresSaver

    op.execute("CREATE SCHEMA rf_graph")
    op.execute("REVOKE ALL ON SCHEMA rf_graph FROM PUBLIC")
    conn = op.get_bind()
    previous = conn.exec_driver_sql("SHOW search_path").scalar_one()
    op.execute("SET LOCAL search_path TO rf_graph")
    for version, sql in enumerate(PostgresSaver.MIGRATIONS[:10]):
        conn.exec_driver_sql(sql.replace("INDEX CONCURRENTLY", "INDEX"))
        conn.execute(
            sa.text("INSERT INTO checkpoint_migrations (v) VALUES (:v)"), {"v": version}
        )
    conn.execute(
        sa.text("SELECT set_config('search_path', :path, true)"), {"path": previous}
    )


def downgrade() -> None:
    """Downgrade schema."""

    for name in (
        "checkpoint_writes",
        "checkpoint_blobs",
        "checkpoints",
        "checkpoint_migrations",
    ):
        op.execute(f"DROP TABLE rf_graph.{name}")
    op.execute("DROP SCHEMA rf_graph")
    op.drop_index(op.f("ix_agent_audit_run_id"), table_name="agent_audit")
    op.drop_table("agent_audit")
    op.drop_table("agent_actions")
    op.drop_table("agent_runs")
