# Invoice verification

## Run the synthetic example

Follow [Sprint 1 environment setup](sprint-1.md) to generate a private demo token and database password. Back up existing databases before migrating. Compose includes pgvector for Sprint 2 and English Tesseract data for Sprint 3. Run from the repository root in PowerShell.

```powershell
docker compose up --build -d
docker compose run --rm api python -m backend.seed
docker compose run --rm -v "${PWD}:/output" api python -m backend.invoicing.demo /output/scan.pdf --scan
```

Open http://127.0.0.1:8000/docs and authorize with DEMO_TOKEN. Choose POST /invoices/verify, select multipart/form-data and upload scan.pdf under file. The endpoint also accepts raw application/pdf bytes. GET /invoices/{invoice_id}/reports returns the latest 50 reports for the invoice, newest first. GET /invoices retains the original summary format. All three require a finance or admin role.

The example bills ten BOX-24 units at USD 12.00 plus 5% tax. Receipts GR-101 and GR-102 confirm six and four units. On a clean seed the expected result is matched with USD 126.00 and OCR page 1. Omit --scan to generate a text PDF. The generator requires a new output filename.

## Native execution

Use Python 3.13.17, PostgreSQL 16 with pgvector, and English Tesseract data. Install the language data separately and set TESSDATA_PREFIX in the process environment to the directory containing eng.traineddata. Configure DATABASE_URL and authentication per Sprint 1. The following assumes an activated virtual environment and a dedicated demo database.

```powershell
python -m pip install -r requirements-backend.txt pytest ruff
alembic upgrade head
python -m backend.seed
python -m backend.invoicing.demo scan.pdf --scan
uvicorn backend.main:create_app --factory
```

Revision 0003 creates four tables with row security enabled. As in Sprint 1 the server uses a trusted database owner. Downgrading to 0002 removes the verification history, duplicate keys and reference tables. Legacy invoice summaries remain and cannot establish prior invoice numbers. Do not downgrade and re-import without reconciling those summaries.

## Input contract

The supported layout is a labeled English invoice with one PO, ISO date, uppercase identifiers, a three-letter currency code and exactly two decimal places. Use positive whole quantities. Each line item is SKU, quantity, unit price and extended amount separated by spaces. Multiple line items are supported. The parser rejects ambiguous or unrecognized fields. Use the following layout.

```text
Invoice: INV-7246
Date: 2026-12-20
Supplier ID: PACK-42
Supplier: Example Packaging
PO: PO-7246
Currency: USD
SKU Qty Unit Price Amount
BOX-24 10 12.00 120.00
Subtotal: 120.00
Tax: 6.00
Total: 126.00
```

The API accepts one PDF up to 5 MiB, five pages, 1,400 points per page dimension, 30,000 text characters per page and 100 items. A short-lived PyMuPDF subprocess uses English OCR at 200 DPI for pages with little usable text. Each API process admits two readers, each with a 35-second timeout. Linux additionally limits CPU time and address space. Deploy behind a request size limit and use an isolated runtime for untrusted files. A subprocess alone is not a security sandbox. The application retains extracted fields and a file digest. It discards the source PDF after processing. Keep the original in a controlled system for manual comparison.

HTTP 413 indicates size limits, 415 an incorrect media type, 422 unreadable or unsupported content and 503 database, reader capacity or OCR availability problems. Rejected files create no financial records. Scans can misread characters, particularly invoice numbers. Manually verify all results against the original.

## Trusted purchasing data

Use a separate operator-controlled export from your supplier, procurement and receiving systems. Never populate these records from an invoice. Run `python -m backend.invoicing.provision <path-to-json>` against the target database. Keep real data outside the repository. This example is synthetic.

```json
{
  "suppliers": [{"code":"PACK-42","name":"Example Packaging","active":true}],
  "orders": [{
    "number":"PO-7246","supplier":"PACK-42","currency":"USD",
    "state":"open","tax_rate":"5.00",
    "items":[{"sku":"BOX-24","quantity":10,"unit_price":"12.00"}]
  }],
  "receipts": [
    {"number":"GR-101","po":"PO-7246","accepted":{"BOX-24":6}},
    {"number":"GR-102","po":"PO-7246","accepted":{"BOX-24":4}}
  ]
}
```

Imports accept up to 1 MB, 500 suppliers, 500 POs and 1,000 receipts per batch. Existing identical records are reusable. Conflicts abort the batch. Only accepted quantities count. Each PO permits one full matched invoice and up to 1,000 receipts for automatic matching.

## How to read the report

- **matched** means an active supplier ID and name match, the PO belongs to that supplier and is open, and quantities, receipts, prices, currency, tax and totals agree exactly. A human must still verify the source. There is no approval or payment action.
- **review** identifies discrepancies. Each difference gives a code, optional SKU, expected and actual values, and signed variance where comparable. Variance is actual minus expected. Currency mismatches suppress cross-currency calculations. Monetary calculations use Decimal with half-up rounding to cents on total PO tax. Partial invoices, repeat SKUs and previously matched POs require review.
- **duplicate** records a different file with the same normalized supplier ID and invoice number. The report links to the original invoice without creating a second summary. Identical bytes return the saved result with replayed set to true. Reports are snapshots. New references do not automatically re-evaluate prior reviews. Escalate corrections to finance before any action.

The invoice identity is serialized with a PostgreSQL transaction lock. A row lock and unique matched PO constraint prevent simultaneous claims. Reports persist the operator ID and creation timestamp for audit. No document data goes to an external AI service. The workflow uses a single organization's records and a single tax rate per PO. It does not handle credits, discounts, freight, foreign exchange or arbitrary supplier layouts.

## Verification

Set TEST_DATABASE_URL to a disposable PostgreSQL server with pgvector and database creation privileges. Set TESSDATA_PREFIX for the real scan test. Run `python -m pytest -q`, `ruff check` and `ruff format --check`. Without those settings the corresponding integration and OCR tests skip. Local OCR consumes CPU and memory. Size worker concurrency to the available free-tier resources.
