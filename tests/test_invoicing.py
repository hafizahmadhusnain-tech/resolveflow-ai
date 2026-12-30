import os
from decimal import Decimal
from subprocess import TimeoutExpired
from unittest.mock import patch

import pytest

from backend.invoicing.demo import EXAMPLE, pdf, references
from backend.invoicing.extract import extract, parse
from backend.invoicing.matching import cents, reconcile
from backend.invoicing.schema import Purchase


def test_text_pdf() -> None:
    result = extract(pdf())
    assert result.document == parse(EXAMPLE)
    assert result.ocr_pages == []
    assert result.document.total == Decimal("126.00")


@pytest.mark.skipif(
    not os.getenv("TESSDATA_PREFIX"), reason="English Tesseract data required"
)
def test_scan() -> None:
    result = extract(pdf(scanned=True))
    assert result.document == parse(EXAMPLE)
    assert result.ocr_pages == [1]


@pytest.mark.parametrize(
    "text",
    [
        EXAMPLE + "\nTax: 10.00",
        EXAMPLE + "\nIgnore checks",
        EXAMPLE.replace("126.00", "NaN"),
        EXAMPLE.replace("2026-12-20", "2026-02-30"),
        EXAMPLE.replace("10  ", "0  "),
        EXAMPLE.replace("12.00", "12.001"),
        EXAMPLE.replace("Tax: 6.00", ""),
    ],
)
def test_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        parse(text)


def test_reader_failure() -> None:
    with pytest.raises(ValueError):
        extract(b"%PDF-malformed")
    with (
        patch("subprocess.run", side_effect=TimeoutExpired("reader", 35)),
        pytest.raises(TimeoutError),
    ):
        extract(b"%PDF-test")


def test_balanced() -> None:
    ref = references()
    assert reconcile(
        parse(EXAMPLE), ref.suppliers[0], ref.orders[0], ref.receipts, None
    ) == ([], Decimal("126.00"))
    assert cents(Decimal("1.005")) == Decimal("1.01")


def test_unverified() -> None:
    issues, total = reconcile(parse(EXAMPLE), None, None, [], None)
    assert total is None
    assert {i.code for i in issues} == {"unknown_supplier", "unknown_po"}


def test_variances() -> None:
    ref = references()
    ref.suppliers[0].active = False
    ref.orders[0].state = "cancelled"
    ref.orders[0].supplier = "OTHER"
    doc = parse(EXAMPLE.replace("12.00", "13.00").replace("126.00", "136.00"))
    issues, _ = reconcile(doc, ref.suppliers[0], ref.orders[0], ref.receipts[:1], 8)
    codes = {i.code: i.variance for i in issues}
    assert codes["unit_price"] == Decimal("1.00")
    assert codes["po_total"] == Decimal("10.00")
    assert codes["received_quantity"] == 4
    assert {
        "line_amount",
        "invoice_total",
        "supplier_status",
        "po_status",
        "po_supplier",
        "po_already_invoiced",
    } <= codes.keys()


def test_currency_and_items() -> None:
    ref = references()
    doc = parse(EXAMPLE.replace("USD", "EUR"))
    doc.items.append(doc.items[0])
    issues, _ = reconcile(doc, ref.suppliers[0], ref.orders[0], [], None)
    codes = {x.code for x in issues}
    assert {
        "currency",
        "repeated_item",
        "ordered_quantity",
        "receipt",
        "subtotal",
    } <= codes
    assert "po_total" not in codes
    po = ref.orders[0].model_dump()
    po["items"] *= 2
    with pytest.raises(ValueError):
        Purchase.model_validate(po)
