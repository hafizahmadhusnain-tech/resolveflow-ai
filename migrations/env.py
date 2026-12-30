import os

from alembic import context
from dotenv import dotenv_values
from sqlalchemy import create_engine

from backend.db import Base
from backend.invoicing import models as invoice_models  # noqa: F401
from backend.orchestration import models as agent_models  # noqa: F401
from backend.support import models  # noqa: F401

url = os.getenv("DATABASE_URL") or dotenv_values(".env").get("DATABASE_URL")
if not url or not url.startswith("postgresql+psycopg://"):
    raise ValueError("Set DATABASE_URL for PostgreSQL")
with create_engine(url, connect_args={"connect_timeout": 5}).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        if os.getenv("AUTH_MODE", dotenv_values(".env").get("AUTH_MODE")) == "showcase":
            connection.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(71007)")
            if connection.exec_driver_sql(
                "SELECT to_regclass('public.alembic_version')"
            ).scalar():
                if (
                    not connection.exec_driver_sql(
                        "SELECT to_regclass('public.workspace_binding')"
                    ).scalar()
                    or connection.exec_driver_sql(
                        "SELECT workspace FROM public.workspace_binding WHERE id=1"
                    ).scalar()
                    != "showcase"
                ):
                    raise ValueError("Showcase requires a fresh dedicated database")
            elif connection.exec_driver_sql(
                "SELECT count(*) FROM pg_tables WHERE schemaname='public'"
            ).scalar():
                raise ValueError("Showcase requires an empty public schema")
        context.run_migrations()
