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
        context.run_migrations()
