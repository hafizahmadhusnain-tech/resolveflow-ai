import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from backend.config import Settings
from backend.db import connect
from backend.main import create_app
from backend.showcase import bootstrap


def test_public_deployment(database: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_MODE", "showcase")
    monkeypatch.setenv("DEMO_TOKEN", "")
    bootstrap()
    bootstrap()
    settings = Settings(_env_file=None)
    engine = connect(settings)
    with engine.connect() as conn, pytest.raises(DBAPIError):
        conn.exec_driver_sql("UPDATE tickets SET subject = subject")
    engine.dispose()
    with TestClient(create_app(settings)) as client:
        assert client.get("/health/ready").status_code == 200
        assert client.get("/dashboard/config").json()["mode"] == "showcase"
        assert client.get("/dashboard/overview").json()["counts"] == {"pending": 2}
        assert client.get("/dashboard/policies").json()
        for kind in ("support", "invoice", "approval", "audit"):
            records = client.post("/dashboard/records/" + kind, json={"q": ""}).json()
            assert records["total"] == 2
            row = records["items"][0]
            if kind == "support":
                assert client.get(f"/support/drafts/{row['id']}").json()["reply"]
            elif kind == "invoice":
                assert (
                    client.get(f"/invoices/{row['id']}/reports").json()[0]["document"][
                        "number"
                    ]
                    == "INV-7246"
                )
            else:
                assert client.get(f"/dashboard/history/{row['id']}").json()["history"]
        for path in (
            "/support/demo",
            "/jobs/summary",
            "/workflows",
            "/invoices/verify",
            "/workflows/x/resume",
            "/workflows/x/decision",
        ):
            assert client.post(path).status_code == 403
        for path in ("/me", "/tickets", "/support/gmail"):
            assert client.get(path).status_code == 403
        csp = client.get("/app/").headers["content-security-policy"]
        assert csp == csp.strip()
    with TestClient(create_app(database)) as private:
        assert private.get("/health/ready").status_code == 503


def test_refuses_private_database(
    database: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    command.upgrade(Config("alembic.ini"), "head")
    monkeypatch.setenv("AUTH_MODE", "showcase")
    monkeypatch.setenv("DEMO_TOKEN", "")
    with pytest.raises(ValueError, match="fresh dedicated"):
        bootstrap()


@pytest.mark.parametrize(
    "extra",
    [
        {"gmail_access_token": "forbidden"},
        {"demo_token": "forbidden"},
        {"database_url": "postgresql+psycopg://remote.example/test"},
    ],
)
def test_showcase_config(extra: dict) -> None:
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            auth_mode="showcase",
            **{"database_url": "postgresql+psycopg://localhost/test", **extra},
        )
