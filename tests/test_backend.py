import os
import secrets
import time
from collections.abc import Iterator
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.db import Event, connect
from backend.jobs import enqueue, process_one
from backend.main import create_app
from backend.seed import seed

URL = "postgresql+psycopg://localhost/test"
TOKEN = secrets.token_hex(32)


def demo(url: str = URL) -> Settings:
    return Settings(
        _env_file=None, database_url=url, auth_mode="demo", demo_token=TOKEN
    )


def test_config() -> None:
    with pytest.raises(ValueError):
        demo("sqlite:///test")
    with pytest.raises(ValueError):
        Settings(_env_file=None, database_url=URL, auth_mode="demo", demo_token="short")
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            database_url=URL,
            auth_mode="supabase",
            supabase_url="http://example.com",
        )


def test_health_and_auth() -> None:
    with TestClient(create_app(demo())) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/tickets").status_code == 401
        assert (
            client.get(
                "/tickets", headers={"Authorization": "Bearer wrong"}
            ).status_code
            == 401
        )
        assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize(
    ("role", "path", "code", "override"),
    [
        ("admin", "/me", 200, {}),
        ("support", "/me", 200, {}),
        ("finance", "/me", 200, {}),
        ("support", "/invoices", 403, {}),
        ("finance", "/tickets", 403, {}),
        ("unknown", "/tickets", 403, {}),
        ("admin", "/tickets", 401, {"exp": 1}),
        ("admin", "/tickets", 401, {"aud": "wrong"}),
        ("admin", "/tickets", 401, {"iss": "wrong"}),
        ("admin", "/tickets", 401, {"role": "anon"}),
    ],
)
def test_jwt(role: str, path: str, code: int, override: dict) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    origin = "https://project.example.org"
    settings = Settings(
        _env_file=None, database_url=URL, auth_mode="supabase", supabase_url=origin
    )
    claims = {
        "sub": str(uuid4()),
        "exp": int(time.time()) + 300,
        "iat": int(time.time()),
        "iss": origin + "/auth/v1",
        "aud": "authenticated",
        "role": "authenticated",
        "app_metadata": {"app_role": role},
        "user_metadata": {"app_role": "admin"},
        **override,
    }
    token = jwt.encode(claims, key, algorithm="ES256", headers={"kid": "test"})
    with (
        patch.object(
            jwt.PyJWKClient, "get_signing_key_from_jwt", return_value=key.public_key()
        ),
        TestClient(create_app(settings)) as client,
    ):
        assert (
            client.get(path, headers={"Authorization": "Bearer " + token}).status_code
            == code
        )


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> "Iterator[Settings]":
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Set TEST_DATABASE_URL to enable PostgreSQL integration")
    url = make_url(os.environ["TEST_DATABASE_URL"])
    name = "rf_test_" + uuid4().hex
    root = create_engine(url, isolation_level="AUTOCOMMIT")
    with root.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
        try:
            settings = demo(
                url.set(database=name).render_as_string(hide_password=False)
            )
            monkeypatch.setenv("DATABASE_URL", settings.database_url.get_secret_value())
            yield settings
        finally:
            conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
    root.dispose()


def test_database(database: Settings) -> None:
    config = Config("alembic.ini")
    engine = connect(database)
    with TestClient(
        create_app(database), headers={"Authorization": "Bearer " + TOKEN}
    ) as client:
        assert client.get("/health/ready").status_code == 503
        command.upgrade(config, "head")
        command.check(config)
        assert client.get("/health/ready").status_code == 200
        with Session(engine) as db, db.begin():
            seed(db)
            seed(db)
        assert len(client.get("/tickets").json()) == 1
        assert client.get("/invoices").json()[0]["amount"] == "125.40"
        assert client.post("/jobs/summary").status_code == 422
        client.headers["Idempotency-Key"] = "example"
        first = client.post("/jobs/summary")
        assert first.status_code == 202
        assert first.json() == client.post("/jobs/summary").json()
        with Session(engine) as db, db.begin():
            assert process_one(db)
            with Session(engine) as other, other.begin():
                assert not process_one(other)
        assert (
            client.get(f"/jobs/{first.json()['id']}").json()["result"]
            == "1 tickets, 1 invoices"
        )
        with Session(engine) as db, db.begin():
            job = enqueue(db, "other", "example")
            with patch("backend.jobs.summarize", side_effect=SQLAlchemyError()):
                for _ in range(3):
                    job.available = func.now()
                    assert process_one(db)
            assert job.status == "failed"
            assert db.scalars(
                select(Event.action).where(Event.job_id == job.id).order_by(Event.id)
            ).all() == ["queued", "retry", "retry", "failed"]
            job_id = job.id
        assert client.get(f"/jobs/{job_id}").status_code == 404
        command.downgrade(config, "base")
        assert client.get("/health/ready").status_code == 503
    engine.dispose()
