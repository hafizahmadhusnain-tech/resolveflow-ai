import json
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import Ticket
from backend.guard import suspicious
from backend.invoicing.matching import reconcile
from backend.invoicing.models import GoodsReceipt, PurchaseOrder, Supplier, Verification
from backend.invoicing.schema import Purchase, Receipt, Report, SupplierData
from backend.support.models import Customer, Draft, Order, Policy
from backend.support.workflow import CATALOG, Result

from .contracts import Kind, Source


def snapshot(payload: dict, evidence: dict, reason: str | None) -> Source:
    encoded = json.dumps(
        [payload, evidence], sort_keys=True, separators=(",", ":")
    ).encode()
    return Source(
        payload=payload, fingerprint=sha256(encoded).hexdigest(), reason=reason
    )


def support(db: Session, key: int) -> Source:
    draft = db.scalar(select(Draft).where(Draft.ticket_id == key).with_for_update())
    ticket = db.get(Ticket, key, with_for_update=True)
    if not draft or not ticket:
        raise HTTPException(404, "Support draft missing")
    result = Result.model_validate(draft)
    customer = db.get(Customer, ticket.customer, with_for_update=True)
    refs = result.analysis.orders
    order = db.get(Order, refs[0], with_for_update=True) if len(refs) == 1 else None
    reason = None
    if result.analysis.flagged or suspicious(ticket.subject) or suspicious(draft.reply):
        reason = "untrusted_content"
    elif (
        result.verification != "order_match"
        or not customer
        or not customer.verified
        or not order
        or order.email != customer.email
    ):
        reason = "identity_review"
    elif result.analysis.intent in ("ambiguous", "other"):
        reason = "intent_review"
    elif result.analysis.intent == "refund":
        policy = (
            db.get(Policy, result.policy_code, with_for_update=True)
            if result.policy_code
            else None
        )
        if (
            not policy
            or CATALOG.get(policy.code) != policy.body
            or policy.body not in draft.reply
        ):
            reason = "policy_review"
    return snapshot(
        {"ticket_id": key, "recipient": ticket.customer, "reply": draft.reply},
        {
            # Preserve pre-hardening fingerprints for existing safe drafts.
            "draft": result.model_dump(
                mode="json",
                exclude=None if result.analysis.flagged else {"analysis": {"flagged"}},
            ),
            "delivered": str(order.delivered) if order else None,
        },
        reason,
    )


def invoice(db: Session, key: int) -> Source:
    # Serialize against new verification imports before checking for duplicate files.
    original = db.scalar(
        select(Verification).where(
            Verification.invoice_id == key, Verification.identity_key.is_not(None)
        )
    )
    if not original:
        raise HTTPException(404, "Invoice verification missing")

    db.execute(
        select(
            func.pg_advisory_xact_lock(func.hashtextextended(original.identity_key, 0))
        )
    )
    report = Report.model_validate(original.report)
    doc = report.document
    po = db.get(PurchaseOrder, doc.po, with_for_update=True)
    supplier = db.get(Supplier, doc.supplier, with_for_update=True)
    rows = db.scalars(
        select(GoodsReceipt)
        .where(GoodsReceipt.po == doc.po)
        .order_by(GoodsReceipt.number)
        .limit(1001)
    ).all()
    duplicate = db.scalar(
        select(Verification.digest)
        .where(Verification.invoice_id == key, Verification.identity_key.is_(None))
        .limit(1)
    )
    issues, _ = reconcile(
        doc,
        SupplierData.model_validate(supplier.data) if supplier else None,
        Purchase.model_validate(po.data) if po else None,
        [Receipt.model_validate(row.data) for row in rows],
        None,
    )
    reason = None
    if suspicious(doc.name):
        reason = "untrusted_content"
    elif duplicate:
        reason = "duplicate_invoice"
    elif (
        report.status != "matched"
        or report.differences
        or issues
        or original.matched_po != doc.po
        or report.receipt_numbers != [r.number for r in rows]
    ):
        reason = "invoice_review"
    return snapshot(
        {
            "invoice_id": key,
            "supplier": doc.supplier,
            "number": doc.number,
            "amount": str(doc.total),
            "currency": doc.currency,
        },
        {
            "digest": original.digest,
            "report": original.report,
            "receipts": [r.data for r in rows],
        },
        reason,
    )


def load_source(db: Session, kind: Kind, key: int) -> Source:
    return {"support": support, "invoice": invoice}[kind](db, key)
