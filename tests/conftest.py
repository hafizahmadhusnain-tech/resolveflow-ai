import os
import secrets
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from backend.config import Settings


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> "Iterator[Settings]":
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Set TEST_DATABASE_URL to enable PostgreSQL integration")
    monkeypatch.setenv("AUTH_MODE", "demo")
    monkeypatch.setenv("TENANT_ID", "")
    url = make_url(os.environ["TEST_DATABASE_URL"])
    name = "rf_test_" + uuid4().hex
    root = create_engine(url, isolation_level="AUTOCOMMIT")
    with root.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
        try:
            settings = Settings(
                _env_file=None,
                auth_mode="demo",
                demo_token=secrets.token_hex(32),
                database_url=url.set(database=name).render_as_string(
                    hide_password=False
                ),
            )
            monkeypatch.setenv("DATABASE_URL", settings.database_url.get_secret_value())
            yield settings
        finally:
            conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
    root.dispose()
