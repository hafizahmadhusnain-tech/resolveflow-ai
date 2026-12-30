from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import Settings
from .db import Invoice, Ticket, connect


def seed(db: Session) -> None:
    db.execute(
        insert(Ticket)
        .values(id=-1, customer="Sample Bakery", subject="Where is my order?")
        .on_conflict_do_nothing()
    )
    db.execute(
        insert(Invoice)
        .values(
            id=-1,
            supplier="Example Packaging",
            amount=Decimal("125.40"),
            currency="USD",
        )
        .on_conflict_do_nothing()
    )


if __name__ == "__main__":
    settings = Settings()
    if settings.auth_mode != "demo":
        raise SystemExit("Seed only in demo mode")
    with Session(connect(settings)) as db, db.begin():
        seed(db)
