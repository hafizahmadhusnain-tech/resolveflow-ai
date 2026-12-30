"""Optional real-browser check against an isolated database and a loopback API."""

import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.db import connect
from backend.invoicing.demo import pdf
from backend.main import create_app
from backend.seed import seed
from backend.showcase import bootstrap


@pytest.mark.skipif(
    not os.getenv("BROWSER_CHANNEL"), reason="Set BROWSER_CHANNEL to run Playwright"
)
@pytest.mark.parametrize("public", [False, True])
def test_dashboard_browser(
    database: Settings, tmp_path: Path, public: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample = tmp_path / "invoice.pdf"
    if public:
        monkeypatch.setenv("AUTH_MODE", "showcase")
        monkeypatch.setenv("DEMO_TOKEN", "")
        bootstrap()
        database = Settings(_env_file=None)
    else:
        command.upgrade(Config("alembic.ini"), "head")
        engine = connect(database)
        with Session(engine) as db, db.begin():
            seed(db)
        engine.dispose()
        sample.write_bytes(pdf(scanned=True))
    server = uvicorn.Server(
        uvicorn.Config(create_app(database), log_level="warning", http="h11")
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            env = {
                **os.environ,
                "DEMO_TOKEN": "" if public else database.demo_token.get_secret_value(),
                "DEMO_URL": f"http://127.0.0.1:{port}",
                "DASHBOARD_URL": f"http://127.0.0.1:{port}/app/",
                "TEST_PDF": str(sample),
            }
            subprocess.run(
                ["node", "smoke.mjs"]
                if public
                else ["node", "node_modules/@playwright/test/cli.js", "test"],
                cwd="frontend",
                env=env,
                check=True,
                timeout=95,
            )
        finally:
            server.should_exit = True
            thread.join(6)
