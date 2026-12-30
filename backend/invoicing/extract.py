import os
import re
import subprocess
import sys
from threading import BoundedSemaphore

from pydantic import BaseModel

from .schema import Document

MAX_BYTES = 5 * 1024 * 1024
SLOTS = BoundedSemaphore(2)
MONEY = r"(?:0|[1-9][0-9]{0,11})\.[0-9]{2}"
ROW = re.compile(
    rf"(?:Item:\s*)?([A-Z0-9][A-Z0-9._/-]{{0,47}})\s+([1-9][0-9]{{0,5}})\s+({MONEY})\s+({MONEY})",
    re.I | re.ASCII,
)
LABELS = {
    "invoice": "number",
    "invoice number": "number",
    "invoice no": "number",
    "date": "issued",
    "invoice date": "issued",
    "supplier id": "supplier",
    "supplier": "name",
    "po": "po",
    "purchase order": "po",
    "currency": "currency",
    "subtotal": "subtotal",
    "tax": "tax",
    "total": "total",
}


class Extraction(BaseModel):
    document: Document
    ocr_pages: list[int]


def parse(text: str) -> Document:
    fields = {}
    items = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if not line or line.casefold() in {
            "invoice",
            "sku qty unit price amount",
            "sku quantity unit price amount",
        }:
            continue
        if row := ROW.fullmatch(line):
            sku, count, price, amount = row.groups()
            items.append(
                {
                    "sku": sku.upper(),
                    "quantity": int(count),
                    "unit_price": price,
                    "amount": amount,
                }
            )
            continue
        label, sep, value = line.partition(":")
        key = LABELS.get(label.strip().lower())
        value = value.strip()
        if not sep or not key or key in fields or not value or not value.isprintable():
            raise ValueError("Unexpected or repeated field")
        if key in {"subtotal", "tax", "total"} and not re.fullmatch(MONEY, value):
            raise ValueError("Invalid amount")
        if key == "issued" and not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Invalid date")
        fields[key] = value if key == "name" else value.upper()
    return Document.model_validate({**fields, "items": items})


def extract(raw: bytes) -> Extraction:
    if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF")
    if not SLOTS.acquire(blocking=False):
        raise TimeoutError
    try:
        allowed = {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "TESSDATA_PREFIX",
            "LANG",
            "LD_LIBRARY_PATH",
        }
        result = subprocess.run(
            [sys.executable, "-m", "backend.invoicing.reader"],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                **{k: v for k, v in os.environ.items() if k.upper() in allowed},
                "OMP_THREAD_LIMIT": "1",
                "PYTHONNOUSERSITE": "1",
            },
            timeout=35,
            check=False,
        )
        if result.returncode == 3:
            raise RuntimeError("OCR unavailable")
        if result.returncode:
            raise ValueError("Unsupported PDF")
        return Extraction.model_validate_json(result.stdout)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError from exc
    finally:
        SLOTS.release()
