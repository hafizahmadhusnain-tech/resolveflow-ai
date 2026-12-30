"""Load trusted order records and the reviewed policy catalog from an operator session."""

import argparse
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.db import connect

from .models import Customer, Order, Policy
from .workflow import CATALOG, embed


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: str = Field(pattern=r"^[a-z0-9._%+'-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}$")
    verified: bool = Field(strict=True)
    reference: str = Field(pattern=r"^ORD-[0-9]{4,12}$")
    delivered: date | None


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    records: list[Record] = Field(max_length=1000)


def provision(db: Session, batch: Batch) -> None:
    for rec in batch.records:
        customer = db.get(Customer, rec.email)
        if customer is None:
            db.add(Customer(email=rec.email, verified=rec.verified))
            db.flush()
        elif customer.verified != rec.verified:
            raise ValueError("Conflicting customer verification")
        order = db.get(Order, rec.reference)
        if order is None:
            db.add(
                Order(reference=rec.reference, email=rec.email, delivered=rec.delivered)
            )
            db.flush()
        elif order.email != rec.email or order.delivered != rec.delivered:
            raise ValueError("Conflicting order record")
    index_catalog(db)


def index_catalog(db: Session) -> None:
    for code, body in CATALOG.items():
        db.execute(
            insert(Policy)
            .values(code=code, body=body, embedding=embed(body))
            .on_conflict_do_nothing()
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as stream:
            data = stream.read(1000001)
        if len(data) > 1000000:
            raise ValueError
        batch = Batch.model_validate_json(data)
        with Session(connect(Settings())) as db, db.begin():
            provision(db, batch)
    except (ValueError, OSError):
        raise SystemExit(
            "Check configuration, input format and conflicting records."
        ) from None


if __name__ == "__main__":
    main()
