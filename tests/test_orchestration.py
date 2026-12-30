import asyncio
import secrets
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.auth import Auth, Principal
from backend.config import Settings
from backend.db import connect
from backend.invoicing.demo import EXAMPLE, pdf
from backend.main import create_app
from backend.orchestration.contracts import Decision, Start
from backend.orchestration.mcp import create_server
from backend.orchestration.models import Action
from backend.orchestration.service import authorize, decide
from backend.seed import seed
from backend.support.api import DEMO
from backend.support.mail import parse
from backend.support.models import Draft
from backend.support.workflow import MockCRM, process


@pytest.mark.parametrize(
    ("kind", "role"),
    [("support", "finance"), ("invoice", "support"), ("invoice", "unknown")],
)
def test_permissions(kind: str, role: str) -> None:
    with pytest.raises(HTTPException) as err:
        authorize(Principal("test", role), kind)
    assert err.value.status_code == 403


def test_inputs() -> None:
    with pytest.raises(ValueError):
        Start.model_validate({"kind": "invoice", "source_id": 1, "amount": "2.00"})
    with pytest.raises(ValueError):
        Decision(decision="approve", fingerprint="invalid")
    with pytest.raises(ValueError):
        create_server("")


def test_mcp() -> None:
    async def check() -> None:
        server = create_server(secrets.token_hex(32))
        assert {t.name for t in await server.list_tools()} == {
            "start_workflow",
            "workflow_status",
            "resume_workflow",
        }
        with patch.object(
            httpx.AsyncClient, "request", return_value=httpx.Response(403)
        ) as request:
            response = await server.call_tool(
                "resume_workflow", {"run_id": str(uuid4())}
            )
            assert "403" in str(response)
            assert request.call_args.args[1].endswith("/resume")

    asyncio.run(check())


def test_workflows(database: Settings) -> None:
    command.upgrade(Config("alembic.ini"), "head")
    engine = connect(database)
    with Session(engine) as db, db.begin():
        seed(db)
        for key in ("reject", "change", "unmatched"):
            mail = parse(
                DEMO if key != "unmatched" else DEMO.replace(b"buyer", b"unknown")
            )
            process(db, key, "tester", mail, MockCRM())
    headers = {"Authorization": "Bearer " + database.demo_token.get_secret_value()}
    with TestClient(create_app(database), headers=headers) as client:
        source = client.post("/support/demo").json()["ticket_id"]
        body = {"kind": "support", "source_id": source}
        assert (
            client.post("/workflows", json={**body, "role": "admin"}).status_code == 422
        )
        assert (
            client.post(
                "/workflows", json={"kind": "invoice", "source_id": 123}
            ).status_code
            == 404
        )
        pending = client.post("/workflows", json=body).json()
        assert pending["status"] == "pending"
        assert client.post("/workflows", json=body).json()["id"] == pending["id"]
        url = "/workflows/" + pending["id"]
        assert client.post(url + "/resume").status_code == 409
        approval = {"decision": "approve", "fingerprint": pending["fingerprint"]}
        assert (
            client.post(
                url + "/decision", json={**approval, "fingerprint": "0" * 64}
            ).status_code
            == 409
        )
        with patch.object(
            Auth, "__call__", lambda self, auth=None: Principal("user", "finance")
        ):
            assert client.get(url).status_code == 403
            assert client.get("/workflows").json() == []
        with patch.object(
            Auth, "__call__", lambda self, auth=None: Principal("user", "support")
        ):
            assert client.post(url + "/decision", json=approval).status_code == 403
        with Session(engine) as db, db.begin():
            with pytest.raises(HTTPException) as err:
                decide(
                    db,
                    Principal("demo", "admin"),
                    pending["id"],
                    Decision(**approval),
                    False,
                )
            assert err.value.status_code == 403
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM rf_graph.checkpoints WHERE thread_id=:id"
                    ),
                    {"id": pending["id"]},
                )
                > 0
            )
        assert (
            client.post(url + "/decision", json=approval).json()["status"] == "approved"
        )
        assert (
            client.post(url + "/decision", json=approval).json()["status"] == "approved"
        )
        assert (
            client.post(
                url + "/decision", json={**approval, "decision": "reject"}
            ).status_code
            == 409
        )

    # Rebuild the application to prove the interrupt survives a restart.
    with TestClient(create_app(database), headers=headers) as client:

        def resume(_: int) -> str:
            return client.post(url + "/resume").json()["status"]

        # Simulate a failure after LangGraph wrote the resumed checkpoint.
        from sqlalchemy.exc import SQLAlchemyError

        with patch(
            "backend.orchestration.service.record", side_effect=SQLAlchemyError()
        ):
            assert client.post(url + "/resume").status_code == 503
        assert client.get(url).json()["status"] == "approved"
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(Action)) == 0

        with ThreadPoolExecutor(3) as pool:
            assert list(pool.map(resume, range(3))) == ["completed"] * 3
        review = client.get(url + "/review").json()
        assert review["executed"] == review["proposal"]
        assert [e["status"] for e in review["history"]] == [
            "pending",
            "approved",
            "completed",
        ]
        for name in ("reject", "change", "unmatched"):
            with Session(engine) as db:
                ticket = db.get(Draft, name).ticket_id
            run = client.post(
                "/workflows", json={"kind": "support", "source_id": ticket}
            ).json()
            path = "/workflows/" + run["id"]
            if name == "unmatched":
                assert run["status"] == "blocked"
                assert client.post(path + "/resume").status_code == 409
                continue
            choice = "reject" if name == "reject" else "approve"
            outcome = client.post(
                path + "/decision",
                json={"decision": choice, "fingerprint": run["fingerprint"]},
            ).json()
            if choice == "reject":
                assert outcome["status"] == "rejected"
                assert client.post(path + "/resume").status_code == 409
            else:
                with Session(engine) as db, db.begin():
                    db.get(Draft, name).reply += " changed"
                changed = client.post(path + "/resume").json()
                assert (
                    changed["status"] == "blocked"
                    and changed["reason"] == "source_changed"
                )
        for content in (
            EXAMPLE,
            EXAMPLE.replace("INV-7246", "INV-9999").replace("126.00", "130.00"),
        ):
            invoice = client.post(
                "/invoices/verify",
                headers={"Content-Type": "application/pdf"},
                content=pdf(content),
            ).json()
            run = client.post(
                "/workflows",
                json={"kind": "invoice", "source_id": invoice["invoice_id"]},
            ).json()
            if invoice["status"] == "review":
                assert run["reason"] == "invoice_review" and run["status"] == "blocked"
                continue
            path = "/workflows/" + run["id"]
            assert (
                client.post(
                    path + "/decision",
                    json={"decision": "approve", "fingerprint": run["fingerprint"]},
                ).status_code
                == 200
            )
            assert client.post(path + "/resume").json()["status"] == "completed"
            assert client.get(path + "/review").json()["executed"]["amount"] == "126.00"
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(Action)) == 2
    engine.dispose()
