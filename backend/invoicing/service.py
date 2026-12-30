from hashlib import sha256

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import Invoice
from backend.observability import emit, span

from .extract import extract
from .matching import reconcile
from .models import GoodsReceipt, PurchaseOrder, Supplier, Verification
from .schema import Difference, Purchase, Receipt, Report, SupplierData


def verify(db: Session, raw: bytes, actor: str) -> Report:
    digest = sha256(raw).hexdigest()
    with db.begin():
        existing = db.get(Verification, digest)
        if existing:
            return Report.model_validate(existing.report).model_copy(
                update={"replayed": True}
            )
    with span("invoice_extraction"):
        extracted = extract(raw)
    emit(
        "extraction",
        ocr_pages=len(extracted.ocr_pages),
        items=len(extracted.document.items),
    )
    doc = extracted.document
    identity = f"{doc.supplier}:{doc.number}"
    with db.begin():
        db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(identity, 0)))
        )
        existing = db.get(Verification, digest)
        if existing:
            return Report.model_validate(existing.report).model_copy(
                update={"replayed": True}
            )
        original = db.scalar(
            select(Verification.invoice_id).where(Verification.identity_key == identity)
        )
        supplier = db.get(Supplier, doc.supplier)
        purchase = db.get(PurchaseOrder, doc.po, with_for_update=True)
        po = Purchase.model_validate(purchase.data) if purchase else None
        receipts = db.scalars(
            select(GoodsReceipt)
            .where(GoodsReceipt.po == doc.po)
            .order_by(GoodsReceipt.number)
            .limit(1001)
        ).all()
        prior = db.scalar(
            select(Verification.invoice_id).where(Verification.matched_po == doc.po)
        )
        issues, expected = reconcile(
            doc,
            SupplierData.model_validate(supplier.data) if supplier else None,
            po,
            [Receipt.model_validate(row.data) for row in receipts],
            prior,
        )
        if len(receipts) > 1000:
            issues.append(
                Difference(
                    code="receipt_limit",
                    expected="at most 1000",
                    actual="more than 1000",
                )
            )
        if original is not None:
            issues.append(
                Difference(
                    code="duplicate_number",
                    expected="new supplier invoice",
                    actual=str(original),
                )
            )
            invoice_id = original
        else:
            invoice = Invoice(
                supplier=doc.name, amount=doc.total, currency=doc.currency
            )
            db.add(invoice)
            db.flush()
            invoice_id = invoice.id
        report = Report(
            invoice_id=invoice_id,
            receipt_numbers=[row.number for row in receipts],
            verified_supplier=not any(
                issue.code
                in {
                    "unknown_supplier",
                    "supplier_name",
                    "supplier_status",
                    "po_supplier",
                }
                for issue in issues
            ),
            status="duplicate"
            if original is not None
            else "review"
            if issues
            else "matched",
            document=doc,
            ocr_pages=extracted.ocr_pages,
            differences=issues,
            expected_total=expected,
            expected_currency=po.currency if po else None,
            duplicate_of=original,
        )
        db.add(
            Verification(
                digest=digest,
                identity_key=identity if original is None else None,
                matched_po=doc.po if not issues else None,
                invoice_id=invoice_id,
                actor=actor,
                report=report.model_dump(mode="json"),
            )
        )
        return report
