from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import Settings
from .db import Invoice, Ticket, connect
from .invoicing.demo import references
from .invoicing.provision import provision
from .support.models import Customer, Order
from .support.provision import index_catalog


def seed(db: Session) -> None:
    provision(db, references())
    email = "buyer@example.test"
    db.execute(
        insert(Customer).values(email=email, verified=True).on_conflict_do_nothing()
    )
    db.execute(
        insert(Order)
        .values(
            reference="ORD-1001",
            email=email,
            delivered=datetime.now(UTC).date() - timedelta(days=5),
        )
        .on_conflict_do_nothing()
    )
    index_catalog(db)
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
