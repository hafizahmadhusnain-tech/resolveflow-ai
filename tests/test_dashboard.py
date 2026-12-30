from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.auth import Auth, Principal
from backend.config import Settings
from backend.dashboard import domains
from backend.db import Ticket, connect
from backend.invoicing.demo import pdf
from backend.main import create_app
from backend.seed import seed
from backend.support.models import Policy


def test_scope() -> None:
    assert domains(Principal("user", "finance")) == ("invoice",)
    assert domains(Principal("user", "support")) == ("support",)
    with pytest.raises(HTTPException):
        domains(Principal("user", "guest"))


def test_public_config() -> None:
    for key in ("sb_publishable_test", "private"):
        settings = Settings(
            _env_file=None,
            database_url="postgresql+psycopg://localhost/test",
            auth_mode="supabase",
            tenant_id=uuid4(),
            supabase_url="https://project.example.org",
            supabase_publishable_key=key,
        )
        with TestClient(create_app(settings)) as client:
            config = client.get("/dashboard/config").json()
            assert config["publishable"] == (
                key if key.startswith("sb_publishable_") else None
            )
            assert client.get("/dashboard/overview").status_code == 401


def test_dashboard(database: Settings) -> None:
    command.upgrade(Config("alembic.ini"), "head")
    engine = connect(database)
    with Session(engine) as db, db.begin():
        seed(db)
        db.add_all(Ticket(customer="Sample", subject=f"Request {i}") for i in range(13))
        db.get(Policy, "damage-v1").body = "altered"
    with TestClient(
        create_app(database),
        headers={"Authorization": "Bearer " + database.demo_token.get_secret_value()},
    ) as client:
        assert client.get("/dashboard/config").json() == {
            "mode": "demo",
            "origin": None,
            "publishable": None,
        }
        assert client.get("/dashboard/overview?days=6").status_code == 422
        assert client.post("/dashboard/records/support?page=0").status_code == 422
        assert (
            client.post("/dashboard/records/audit", json={"q": "x" * 101}).status_code
            == 422
        )
        assert len(client.get("/dashboard/policies").json()) == 1
        assert (
            len(client.post("/dashboard/records/support?page=2").json()["items"]) == 2
        )
        assert (
            client.post("/dashboard/records/support", json={"q": "%"}).json()["total"]
            == 0
        )
        draft = client.post("/support/demo").json()
        invoice = client.post(
            "/invoices/verify",
            headers={"Content-Type": "application/pdf"},
            content=pdf(),
        ).json()
        for kind, key in [
            ("invoice", invoice["invoice_id"]),
            ("support", draft["ticket_id"]),
        ]:
            assert (
                client.post("/workflows", json={"kind": kind, "source_id": key}).json()[
                    "status"
                ]
                == "pending"
            )
        assert (
            client.post(
                "/dashboard/records/support?status=pending", json={"q": "refund"}
            ).json()["total"]
            == 1
        )
        assert (
            client.post(
                "/dashboard/records/invoice?status=matched", json={"q": "7246"}
            ).json()["items"][0]["amount"]
            == "126.00"
        )
        assert client.post("/dashboard/records/audit").json()["total"] == 2
        for role, allowed, denied in [
            ("support", "support", "invoice"),
            ("finance", "invoice", "support"),
        ]:
            with patch.object(
                Auth,
                "__call__",
                lambda self, auth=None, role=role: Principal("test", role),
            ):
                assert client.post("/dashboard/records/" + denied).status_code == 403
                overview = client.get("/dashboard/overview?days=14").json()
                assert list(overview["totals"]) == [allowed]
                assert overview["counts"] == {"pending": 1}
                assert len(overview["activity"]) == 14
                assert sum(day[allowed] for day in overview["activity"]) == 1
                assert client.get("/dashboard/policies").status_code == (
                    403 if role == "finance" else 200
                )
                for collection in ("approval", "audit"):
                    records = client.post("/dashboard/records/" + collection).json()
                    assert (
                        records["total"] == 1 and records["items"][0]["kind"] == allowed
                    )
    engine.dispose()
