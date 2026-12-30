"""Provision the disposable public workspace before accepting requests."""

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import Principal
from .config import Settings
from .db import connect
from .invoicing.demo import pdf
from .invoicing.models import Verification
from .invoicing.service import verify
from .orchestration.contracts import Start
from .orchestration.service import start
from .seed import seed
from .support.api import DEMO
from .support.mail import parse
from .support.workflow import MockCRM, process


def bootstrap() -> None:
    settings = Settings()
    if settings.auth_mode != "showcase":
        raise ValueError("Expected AUTH_MODE=showcase")
    command.upgrade(Config("alembic.ini"), "head")
    engine = connect(settings, bootstrap=True)
    actor = Principal("sample", "admin")
    try:
        with Session(engine) as db, db.begin():
            seed(db)
            draft = process(db, "showcase:1", actor.id, parse(DEMO), MockCRM())
            ticket = draft.ticket_id
            invoice = db.scalar(select(Verification.invoice_id).limit(1))
        if invoice is None:
            with Session(engine) as db:
                invoice = verify(db, pdf(), actor.id).invoice_id
        with Session(engine) as db, db.begin():
            start(db, actor, Start(kind="support", source_id=ticket))
            start(db, actor, Start(kind="invoice", source_id=invoice))
    finally:
        engine.dispose()


if __name__ == "__main__":
    bootstrap()
    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "backend.main:create_app",
            "--factory",
            "--host",
            "0.0.0.0",
            "--port",
            str(int(os.getenv("PORT", "8000"))),
            "--no-access-log",
            "--no-proxy-headers",
            "--limit-concurrency",
            "24",
            "--timeout-keep-alive",
            "5",
        ],
    )
