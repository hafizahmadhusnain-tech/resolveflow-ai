import argparse
from pathlib import Path

from sqlalchemy.orm import Session

from backend.config import Settings
from backend.db import connect

from .models import GoodsReceipt, PurchaseOrder, Supplier
from .schema import ReferenceData


def provision(db: Session, batch: ReferenceData) -> None:
    def save(record: Supplier | PurchaseOrder | GoodsReceipt, key: str) -> None:
        existing = db.get(type(record), key)
        if existing:
            if existing.data != record.data:
                raise ValueError("Conflicting reference data")
            return
        db.add(record)
        db.flush()

    for supplier in batch.suppliers:
        save(
            Supplier(code=supplier.code, data=supplier.model_dump(mode="json")),
            supplier.code,
        )
    for po in batch.orders:
        if not db.get(Supplier, po.supplier):
            raise ValueError("Unknown supplier")
        save(
            PurchaseOrder(
                number=po.number, supplier=po.supplier, data=po.model_dump(mode="json")
            ),
            po.number,
        )
    for receipt in batch.receipts:
        if not db.get(PurchaseOrder, receipt.po, with_for_update=True):
            raise ValueError("Unknown PO")
        save(
            GoodsReceipt(
                number=receipt.number,
                po=receipt.po,
                data=receipt.model_dump(mode="json"),
            ),
            receipt.number,
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as f:
            data = f.read(1000001)
        if len(data) > 1000000:
            raise ValueError
        batch = ReferenceData.model_validate_json(data)
        with Session(connect(Settings())) as db, db.begin():
            provision(db, batch)
    except (OSError, ValueError):
        raise SystemExit(
            "Check configuration, input and conflicting reference records."
        ) from None


if __name__ == "__main__":
    main()
