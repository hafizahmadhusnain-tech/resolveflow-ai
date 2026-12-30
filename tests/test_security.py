import json
import secrets
import time
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.auth import Auth
from backend.boundary import Window
from backend.config import Settings
from backend.db import Ticket, connect
from backend.invoicing.demo import pdf
from backend.invoicing.extract import extract
from backend.main import create_app
from backend.observability import logger
from backend.support.mail import Gmail


def local(**kwargs) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://localhost/test",
        auth_mode="demo",
        tenant_id=None,
        demo_token=secrets.token_hex(32),
        **kwargs,
    )


def test_tenant_config() -> None:
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://localhost/test",
            auth_mode="supabase",
            tenant_id=None,
            supabase_url="https://example.test",
        )
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://localhost/test",
            auth_mode="demo",
            tenant_id=uuid4(),
            demo_token=secrets.token_hex(32),
        )


def test_tenant_isolation(database: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    tenant, other = uuid4(), uuid4()
    monkeypatch.setenv("AUTH_MODE", "supabase")
    monkeypatch.setenv("TENANT_ID", str(tenant))
    command.upgrade(Config("alembic.ini"), "head")
    origin = "https://example.test"
    settings = Settings(
        _env_file=None,
        auth_mode="supabase",
        tenant_id=tenant,
        supabase_url=origin,
        database_url=database.database_url,
    )
    engine = connect(settings)
    with Session(engine) as db, db.begin():
        db.add(Ticket(customer="Synthetic", subject="Private record"))
    engine.dispose()
    signing_key = ec.generate_private_key(ec.SECP256R1())

    def headers(org: str | None) -> dict:
        now = int(time.time())
        claims = {
            "sub": str(uuid4()),
            "iat": now,
            "exp": now + 180,
            "iss": origin + "/auth/v1",
            "aud": "authenticated",
            "role": "authenticated",
            "app_metadata": {"app_role": "admin", "tenant_id": org},
            "user_metadata": {"tenant_id": str(tenant)},
        }
        token = jwt.encode(
            claims, signing_key, algorithm="ES256", headers={"kid": "test"}
        )
        return {"Authorization": "Bearer " + token, "X-Tenant-ID": str(tenant)}

    with patch.object(
        jwt.PyJWKClient,
        "get_signing_key_from_jwt",
        return_value=signing_key.public_key(),
    ):
        with TestClient(create_app(settings)) as client:
            assert (
                client.get("/tickets", headers=headers(str(tenant))).json()[0][
                    "subject"
                ]
                == "Private record"
            )
            for org in (None, str(other)):
                for route in (
                    "/tickets",
                    "/invoices",
                    "/dashboard/overview",
                    "/workflows",
                    "/jobs/1",
                ):
                    assert client.get(route, headers=headers(org)).status_code == 403
        wrong = settings.model_copy(update={"tenant_id": other})
        with TestClient(create_app(wrong)) as client:
            assert client.get("/health/ready").status_code == 503
            assert (
                client.get("/tickets", headers=headers(str(other))).status_code == 503
            )
        for wrong_settings in (database, wrong):
            engine = connect(wrong_settings)
            with Session(engine) as db, pytest.raises(SQLAlchemyError):
                db.get(Ticket, 1)
            engine.dispose()


def test_limit_reset_and_capacity() -> None:
    window = Window(capacity=1)
    with patch("backend.boundary.monotonic", return_value=65):
        assert window.check("ip", "a", 1) == 0
        assert window.check("ip", "a", 1) == 55
        assert window.check("ip", "b", 1) == 55
    with patch("backend.boundary.monotonic", return_value=121):
        assert window.check("ip", "b", 1) == 0


def test_rate_limits() -> None:
    settings = local(requests_per_minute=2)
    with (
        TestClient(create_app(settings)) as client,
        patch("backend.boundary.monotonic", return_value=20),
    ):
        for _ in range(2):
            assert client.get("/me").status_code == 401
        blocked = client.get("/me", headers={"X-Forwarded-For": "other"})
        assert blocked.status_code == 429 and blocked.headers["retry-after"] == "40"
        auth = Auth(settings)
        for _ in range(2):
            auth._principal("subject", "finance")
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as error:
            auth._principal("subject", "finance")
        assert error.value.status_code == 429


def test_body_and_log_redaction() -> None:
    settings = local()
    secret = secrets.token_hex(32)
    with (
        patch.object(logger, "info") as log,
        TestClient(create_app(settings)) as client,
    ):
        response = client.post(
            "/workflows",
            headers={
                "Authorization": "Bearer " + settings.demo_token.get_secret_value()
            },
            json={"unexpected": secret},
        )
        assert response.status_code == 422 and secret not in response.text
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cache-control"] == "no-store"
        assert client.post("/workflows", content=b"x" * 65537).status_code == 413
        assert (
            client.post("/workflows", headers={"Content-Encoding": "gzip"}).status_code
            == 415
        )
        assert (
            client.get(
                "/" + secret, headers={"Authorization": "Bearer " + secret}
            ).status_code
            == 404
        )
        events = [json.loads(c.args[0]) for c in log.call_args_list]
        assert events[0]["request_id"] == response.headers["x-request-id"]
        assert secret not in str(
            events
        ) and settings.demo_token.get_secret_value() not in str(events)


def test_upload_boundary() -> None:
    settings = local(uploads_per_minute=3)
    with (
        TestClient(
            create_app(settings),
            headers={
                "Authorization": "Bearer " + settings.demo_token.get_secret_value()
            },
        ) as client,
        patch("backend.boundary.monotonic", return_value=60),
    ):
        for name in ("invoice.txt", "../invoice.pdf", "file.pdf.exe"):
            assert (
                client.post(
                    "/invoices/verify", files={"file": (name, pdf(), "application/pdf")}
                ).status_code
                == 415
            )
        assert client.post("/invoices/verify").status_code == 429


def test_reject_nonstatic_pdf() -> None:
    with pymupdf.open(stream=pdf(), filetype="pdf") as document:
        document.embfile_add("note.txt", b"Example attachment")
        with pytest.raises(ValueError):
            extract(document.tobytes())
    with pytest.raises(ValueError):
        extract(pdf() + b"unexpected trailer")
    with pymupdf.open(stream=pdf(), filetype="pdf") as document:
        document[0].add_text_annot((30, 30), "Sample note")
        with pytest.raises(ValueError):
            extract(document.tobytes())


def test_bounded_provider_retry() -> None:
    gmail = Gmail(secrets.token_hex(32))
    with (
        patch.object(
            gmail,
            "_attempt",
            side_effect=[httpx.ReadTimeout("timeout"), {"messages": []}],
        ) as call,
        patch("backend.support.mail.time.sleep"),
    ):
        assert gmail.inbox() == [] and call.call_count == 2
    with (
        patch.object(
            gmail, "_attempt", side_effect=httpx.ConnectError("offline")
        ) as call,
        patch("backend.support.mail.time.sleep"),
    ):
        with pytest.raises(httpx.ConnectError):
            gmail.inbox()
        assert call.call_count == 3
    with pytest.raises(httpx.TimeoutException):
        gmail._attempt("", {}, 0)


def test_deadline_and_streamed_body() -> None:
    settings = local()
    with TestClient(create_app(settings)) as client:
        with patch("backend.boundary.monotonic", side_effect=[0, 0, 16, 16]):
            assert (
                client.post(
                    "/workflows", json={"kind": "support", "source_id": 1}
                ).status_code
                == 408
            )
        assert (
            client.post(
                "/workflows", content=iter([b"x" * 64000, b"x" * 2000])
            ).status_code
            == 413
        )
        assert (
            client.get(
                "/me",
                headers=[
                    ("authorization", "Bearer test"),
                    ("authorization", "Bearer second"),
                ],
            ).status_code
            == 400
        )


def test_failure_does_not_log_payload() -> None:
    settings = local()
    secret = secrets.token_hex(32)
    with (
        patch.object(logger, "info") as log,
        TestClient(create_app(settings)) as client,
        patch.object(Auth, "_principal", side_effect=RuntimeError(secret)),
    ):
        response = client.get(
            "/me",
            headers={
                "Authorization": "Bearer " + settings.demo_token.get_secret_value()
            },
        )
        assert response.status_code == 500
        assert secret not in str(log.call_args_list) and secret not in response.text
        assert any(
            json.loads(entry.args[0])["event"] == "server_error"
            for entry in log.call_args_list
        )
