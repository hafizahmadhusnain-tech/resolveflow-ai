import re
from datetime import UTC, date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import Ticket
from backend.observability import emit, span

from .mail import Analysis, Mail, classify
from .models import Customer, Draft, Order, Policy

TERMS = "refund return standard damage broken defective delivery delivered review item request days proof photo packaging purchase".split()
WINDOW = 30
CATALOG = {
    "standard-v1": f"Standard refund requests require review within {WINDOW} days of delivery.",
    "damage-v1": "Damaged, broken or defective items require a separate refund review. Please keep the packaging and a photo of the damage.",
}


def embed(text: str) -> list[float]:
    words = set(re.findall("[a-z]+", text.lower()))
    return [float(any(word.startswith(term) for word in words)) for term in TERMS]


def retrieve(db: Session, mail: Mail, analysis: Analysis) -> Policy | None:
    topic = "damage" if analysis.damaged else "standard"
    query = embed(f"refund {mail.subject} {mail.body}")
    query[TERMS.index(topic)] = 4.0
    distance = Policy.embedding.cosine_distance(query)
    policy = db.scalar(
        select(Policy).where(distance < 0.65).order_by(distance, Policy.code).limit(1)
    )
    if (
        policy
        and policy.code == topic + "-v1"
        and CATALOG.get(policy.code) == policy.body
    ):
        return policy
    return None


class Result(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ticket_id: int
    analysis: Analysis
    verification: Literal["unmatched", "customer_match", "order_match"]
    policy_code: str | None
    reply: str
    mode: Literal["draft"] = "draft"


class CRM(Protocol):
    def create(self, db: Session, mail: Mail) -> int: ...


class MockCRM:
    def create(self, db: Session, mail: Mail) -> int:
        ticket = Ticket(customer=mail.sender, subject=mail.subject or "(no subject)")
        db.add(ticket)
        db.flush()
        return ticket.id


def verify(db: Session, mail: Mail, analysis: Analysis) -> Order | None:
    if len(analysis.orders) != 1:
        return None
    return db.scalar(
        select(Order).where(
            Order.reference == analysis.orders[0], Order.email == mail.sender
        )
    )


def compose(
    analysis: Analysis, order: Order | None, policy: Policy | None, today: date
) -> str:
    if analysis.intent in ("ambiguous", "other"):
        return "Thanks for writing. Could you clarify what you need help with?"
    if order is None:
        return "Please sign in through your usual account and confirm the order reference with support. Please do not email passwords or payment details."
    if analysis.intent == "refund" and policy:
        context = ""
        if policy.code == "standard-v1":
            if not order.delivered or order.delivered > today:
                context = (
                    " We need to confirm delivery before assessing the review window."
                )
            elif (today - order.delivered).days > WINDOW:
                context = " The usual review window appears to have passed. Our team can review exceptions."
        return f"Thanks for contacting us. {policy.body}{context} A support specialist must confirm the details before any refund decision."
    if analysis.intent == "status":
        return "Please check the Orders section of your signed-in account for the latest delivery status."
    if analysis.intent == "cancel":
        return "Our team needs to review your cancellation request. No cancellation has been made."
    return "A support specialist needs to review your request before we can confirm any refund terms."


def process(db: Session, key: str, actor: str, mail: Mail, crm: CRM) -> Result:
    # Serialize competing imports of the same provider message until commit.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))
    existing = db.get(Draft, key)
    if existing:
        return Result.model_validate(existing)
    with span("classification"):
        analysis = classify(mail)
    emit(
        "classification",
        intent=analysis.intent,
        flagged=analysis.flagged,
        order_count=len(analysis.orders),
    )
    if analysis.flagged:
        mail = Mail(
            sender=mail.sender, subject="Manual review required", body="Quarantined"
        )
    customer = db.get(Customer, mail.sender)
    known = bool(customer and customer.verified)
    order = verify(db, mail, analysis) if known else None
    policy = None
    if order and analysis.intent == "refund":
        with span("retrieval"):
            policy = retrieve(db, mail, analysis)
        emit("grounding", matched=policy is not None)
    with span("reply"):
        reply = compose(analysis, order, policy, datetime.now(UTC).date())
    draft = Draft(
        source_key=key,
        actor=actor,
        ticket_id=crm.create(db, mail),
        analysis=analysis.model_dump(),
        verification="order_match"
        if order
        else "customer_match"
        if known
        else "unmatched",
        policy_code=policy.code if policy else None,
        reply=reply,
    )
    db.add(draft)
    db.flush()
    return Result.model_validate(draft)
