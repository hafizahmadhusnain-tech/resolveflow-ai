from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from .schema import Difference, Document, Purchase, Receipt, SupplierData


def cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def reconcile(
    doc: Document,
    supplier: SupplierData | None,
    po: Purchase | None,
    receipts: list[Receipt],
    prior: int | None,
) -> tuple[list[Difference], Decimal | None]:
    issues: list[Difference] = []

    def check(
        code: str, expected: object, actual: object, sku: str | None = None
    ) -> None:
        if expected == actual:
            return
        delta = None
        if isinstance(expected, (Decimal, int)) and isinstance(actual, (Decimal, int)):
            delta = Decimal(actual) - Decimal(expected)
        issues.append(
            Difference(
                code=code,
                sku=sku,
                expected=str(expected),
                actual=str(actual),
                variance=delta,
            )
        )

    if supplier is None:
        check("unknown_supplier", "registered", doc.supplier)
    else:
        check("supplier_status", "active", "active" if supplier.active else "inactive")
        check("supplier_name", supplier.name.casefold(), doc.name.casefold())
    if prior is not None:
        check("po_already_invoiced", "unused", str(prior))
    billed = Counter()
    for item in doc.items:
        if item.sku in billed:
            check("repeated_item", "unique", "repeated", item.sku)
        billed[item.sku] += item.quantity
        check(
            "line_amount", cents(item.unit_price * item.quantity), item.amount, item.sku
        )
    check("subtotal", sum((x.amount for x in doc.items), Decimal(0)), doc.subtotal)
    check("invoice_total", doc.subtotal + doc.tax, doc.total)
    if po is None:
        check("unknown_po", "registered", doc.po)
        return issues, None
    check("po_status", "open", po.state)
    check("po_supplier", po.supplier, doc.supplier)
    check("currency", po.currency, doc.currency)
    ordered = {x.sku: x for x in po.items}
    received = Counter()
    for receipt in receipts:
        if receipt.po == po.number:
            received.update(receipt.accepted)
    if not received:
        check("receipt", "present", "missing")
    for sku in sorted(set(ordered) | set(received) | set(billed)):
        quantity = ordered[sku].quantity if sku in ordered else 0
        check("ordered_quantity", quantity, billed[sku], sku)
        check("received_quantity", received[sku], billed[sku], sku)
        check("receipt_vs_order", quantity, received[sku], sku)
    for item in doc.items:
        if item.sku in ordered and po.currency == doc.currency:
            check("unit_price", ordered[item.sku].unit_price, item.unit_price, item.sku)
    net = sum((x.unit_price * x.quantity for x in po.items), Decimal(0))
    tax = cents(net * po.tax_rate / 100)
    if po.currency == doc.currency:
        check("po_subtotal", net, doc.subtotal)
        check("tax", tax, doc.tax)
        check("po_total", net + tax, doc.total)
    return issues, net + tax
