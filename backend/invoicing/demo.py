"""Synthetic purchase records and reproducible PDF fixture."""

from .schema import ReferenceData

EXAMPLE = """Invoice: INV-7246
Date: 2026-12-20
Supplier ID: PACK-42
Supplier: Example Packaging
PO: PO-7246
Currency: USD
SKU Qty Unit Price Amount
BOX-24  10  12.00  120.00
Subtotal: 120.00
Tax: 6.00
Total: 126.00"""


def references() -> ReferenceData:
    return ReferenceData.model_validate(
        {
            "suppliers": [
                {"code": "PACK-42", "name": "Example Packaging", "active": True}
            ],
            "orders": [
                {
                    "number": "PO-7246",
                    "supplier": "PACK-42",
                    "currency": "USD",
                    "tax_rate": "5.00",
                    "state": "open",
                    "items": [{"sku": "BOX-24", "quantity": 10, "unit_price": "12.00"}],
                }
            ],
            "receipts": [
                {"number": "GR-101", "po": "PO-7246", "accepted": {"BOX-24": 6}},
                {"number": "GR-102", "po": "PO-7246", "accepted": {"BOX-24": 4}},
            ],
        }
    )


def pdf(text: str = EXAMPLE, scanned: bool = False) -> bytes:
    import pymupdf

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 80), text, fontsize=16, lineheight=1.8)
        if scanned:
            image = page.get_pixmap(dpi=200)
            scan = doc.new_page()
            scan.insert_image(scan.rect, pixmap=image)
            doc.delete_page(0)
        return doc.tobytes(deflate=True)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--scan", action="store_true")
    args = parser.parse_args()
    with args.output.open("xb") as output:
        output.write(pdf(scanned=args.scan))
