import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import Settings
from .db import Event, Invoice, Job, Ticket, connect


def enqueue(db: Session, owner: str, key: str) -> Job:
    job = db.scalar(
        insert(Job)
        .values(owner=owner, request_key=key)
        .on_conflict_do_nothing(index_elements=["owner", "request_key"])
        .returning(Job)
    )
    if job is None:
        return db.scalars(select(Job).filter_by(owner=owner, request_key=key)).one()
    db.add(Event(job_id=job.id, action="queued"))
    return job


def summarize(db: Session) -> str:
    tickets = db.scalar(select(func.count()).select_from(Ticket))
    invoices = db.scalar(select(func.count()).select_from(Invoice))
    return f"{tickets} tickets, {invoices} invoices"


def process_one(db: Session) -> bool:
    job = db.scalar(
        select(Job)
        .where(Job.status == "queued", Job.available <= func.now())
        .order_by(Job.available, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return False
    job.attempts += 1
    try:
        with db.begin_nested():
            job.result = summarize(db)
            job.status = "done"
    except SQLAlchemyError:
        if job.attempts >= 3:
            job.status = "failed"
        else:
            job.available = func.now() + timedelta(seconds=2**job.attempts)
    db.add(
        Event(job_id=job.id, action="retry" if job.status == "queued" else job.status)
    )
    return True


def run() -> None:
    engine = connect(Settings())
    while True:
        with Session(engine) as db, db.begin():
            worked = process_one(db)
        if not worked:
            time.sleep(1)


if __name__ == "__main__":
    run()
