"""Bounded telemetry: callers supply categories and counts, never source data."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from time import perf_counter
from typing import Literal

request_id: ContextVar[str] = ContextVar("request_id", default="-")
logger = logging.getLogger("resolveflow.events")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


def emit(event: str, **fields: str | int | bool) -> None:
    logger.info(
        json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
                "event": event,
                "request_id": request_id.get(),
                **fields,
            },
            separators=(",", ":"),
        )
    )


@contextmanager
def span(
    stage: Literal[
        "classification",
        "retrieval",
        "reply",
        "invoice_extraction",
        "workflow",
        "gmail_read",
    ],
) -> Iterator[None]:
    start = perf_counter()
    outcome = "failed"
    try:
        yield
        outcome = "ok"
    finally:
        emit(
            "pipeline",
            stage=stage,
            outcome=outcome,
            elapsed_ms=int((perf_counter() - start) * 1000),
        )
