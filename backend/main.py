import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Error as DriverError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import __version__
from .auth import Auth, Principal
from .boundary import Boundary
from .config import Settings
from .dashboard import router as dashboard_router
from .db import Event, Invoice, Job, Ticket, connect
from .invoicing.api import router as invoice_router
from .invoicing.models import GoodsReceipt, PurchaseOrder, Supplier, Verification
from .jobs import enqueue
from .orchestration.api import router as workflow_router
from .orchestration.models import Action, Audit, Run
from .support.api import router
from .support.models import Customer, Draft, Order, Policy


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    provider = Auth(settings)
    auth = provider.viewer if settings.auth_mode == "showcase" else provider
    engine = connect(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="ResolveFlow AI",
        version=__version__,
        lifespan=lifespan,
        openapi_url=None if settings.auth_mode == "showcase" else "/openapi.json",
    )

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        return RedirectResponse("/app/")

    app.add_middleware(Boundary, settings=settings)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request fields"}, 422)

    def session() -> Iterator[Session]:
        with Session(engine, expire_on_commit=False) as db:
            yield db

    @app.exception_handler(DriverError)
    @app.exception_handler(SQLAlchemyError)
    async def unavailable(
        request: Request, exc: SQLAlchemyError | DriverError
    ) -> JSONResponse:
        return JSONResponse({"detail": "Database unavailable"}, 503)

    if settings.auth_mode == "showcase":

        @app.get("/health/release")
        def release() -> dict[str, str]:
            return {"commit": os.getenv("RENDER_GIT_COMMIT", "local")}

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready(db: Session = Depends(session)) -> dict[str, str]:
        if db.scalar(text("SELECT version_num FROM alembic_version")) != "0005":
            raise HTTPException(503, "Migration required")
        db.execute(
            text(
                "SELECT 1 FROM rf_graph.checkpoints, rf_graph.checkpoint_blobs, rf_graph.checkpoint_writes LIMIT 0"
            )
        )
        for table in (
            Ticket,
            Invoice,
            Job,
            Event,
            Customer,
            Order,
            Policy,
            Draft,
            Supplier,
            PurchaseOrder,
            GoodsReceipt,
            Verification,
            Run,
            Action,
            Audit,
        ):
            db.execute(select(table).limit(0))
        return {"status": "ready"}

    @app.get("/me")
    def identity(user: Principal = Depends(auth)) -> Principal:
        return user

    @app.get("/tickets", response_model=None)
    def tickets(
        user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> list[Ticket]:
        if user.role not in ("admin", "support"):
            raise HTTPException(403, "Support access required")
        return list(db.scalars(select(Ticket).order_by(Ticket.id).limit(100)))

    @app.get("/invoices")
    def invoices(
        user: Principal = Depends(auth), db: Session = Depends(session)
    ) -> list[dict[str, str | int]]:
        if user.role not in ("admin", "finance"):
            raise HTTPException(403, "Finance access required")
        return [
            {
                "id": i.id,
                "supplier": i.supplier,
                "amount": str(i.amount),
                "currency": i.currency,
            }
            for i in db.scalars(select(Invoice).order_by(Invoice.id).limit(100))
        ]

    def admin(user: Principal = Depends(auth)) -> Principal:
        if user.role != "admin":
            raise HTTPException(403, "Admin required")
        return user

    @app.post("/jobs/summary", status_code=202)
    def submit(
        idempotency_key: str = Header(pattern=r"^[A-Za-z0-9_-]{1,100}$"),
        user: Principal = Depends(admin),
        db: Session = Depends(session),
    ) -> dict[str, int]:
        with db.begin():
            job = enqueue(db, user.id, idempotency_key)
        return {"id": job.id}

    @app.get("/jobs/{job_id}")
    def status(
        job_id: int, user: Principal = Depends(admin), db: Session = Depends(session)
    ) -> dict[str, str | int | None]:
        job = db.get(Job, job_id)
        if not job or job.owner != user.id:
            raise HTTPException(404, "Job not found")
        return {
            "id": job.id,
            "status": job.status,
            "result": job.result,
            "attempts": job.attempts,
        }

    app.include_router(router(settings, auth, session))
    app.include_router(invoice_router(auth, session))
    app.include_router(workflow_router(auth, session, settings.auth_mode == "demo"))
    app.include_router(dashboard_router(auth, session, settings))
    assets = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if (assets / "index.html").is_file():
        app.mount("/app", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
