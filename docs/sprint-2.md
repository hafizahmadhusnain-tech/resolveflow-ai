# Customer support drafts

## Run locally

Follow the [environment setup](sprint-1.md) to generate demo secrets. Use a separate demo database. Compose uses PostgreSQL 16 with pgvector. Back up any existing data before upgrading. Migration 0002 requires permission to create the vector extension or an existing installation on the database search path. Downgrading drops support records and leaves the shared extension installed.

```powershell
docker compose up --build -d
docker compose run --rm api python -m backend.seed
```

Open http://127.0.0.1:8000/docs and authorize with DEMO_TOKEN. POST /support/demo processes a synthetic refund email. Expect order_match, standard-v1 and mode draft. GET /support/drafts/{ticket_id} returns the saved result. GET /tickets includes the mock CRM ticket. Repeating the import returns the first result, including its original policy version. The workflow runs inside the request and needs no worker.

For native execution, configure DATABASE_URL, AUTH_MODE and DEMO_TOKEN as in Sprint 1. Install pgvector on the PostgreSQL server first.

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-backend.txt pytest ruff
alembic upgrade head
python -m backend.seed
uvicorn backend.main:create_app --factory
```

## Operator setup for Gmail

Use one dedicated support mailbox per database. Enable the Gmail API, obtain an OAuth access token with only gmail.readonly, and set GMAIL_ACCESS_TOKEN in the API environment. Use AUTH_MODE=supabase and the Sprint 1 Supabase settings. Restart the API after token rotation. There is no automatic refresh, background polling, mail modification or delivery. Demo mode blocks Gmail. Requests use a six-second HTTP timeout per operation. Provider failures return 502. Gmail quotas apply.

Before using business data, review the two **sample** policy clauses and 30-day window in backend/support/workflow.py. Change them to approved terms with new version codes and update retrieval checks accordingly. The CLI indexes the bundled catalog. Existing versions are immutable through the importer. Protect the source file below and keep it outside the repository. Only import verified records from a trusted account system. Never use an email as provisioning input.

```json
{"records":[{"email":"buyer@example.test","verified":true,"reference":"ORD-1001","delivered":"2026-12-25"}]}
```

Run `python -m backend.support.provision <path-to-json>` from a configured native environment against the target database. Each batch accepts up to 1,000 rows and 1 MB. Use lowercase email, uppercase references and null for unknown delivery dates. Identical rows are reusable. Conflicting records abort the transaction.

| Route | Access | Purpose |
|---|---|---|
| GET /support/gmail | Admin | List up to ten inbox message IDs |
| POST /support/gmail/{message_id} | Admin | Import one raw message and persist a local draft |
| GET /support/drafts/{ticket_id} | Support or admin | Review a saved draft |
| POST /support/demo | Demo admin | Run the synthetic example |

## Review boundaries

The parser accepts up to 512,000 raw bytes, a 300-character subject and a 20,000-character body. It prefers plain text and extracts HTML text without rendering. Attachments are ignored. Render stored subjects as untrusted text. The English classifier extracts up to two distinct ORD- references and a damage flag. Quoted history, negations and mixed requests can confuse keyword rules.

Only a verified customer record with a single matching order qualifies for order_match. From headers can be spoofed. Confirm identity separately before sharing any private information. The replies do not include order details. The application cannot send email, issue refunds or cancel orders. An operator must review each draft.

For matched refunds a weighted 16-feature keyword vector drives a pgvector cosine search. Only a sufficiently close, exact approved clause for the classified topic can enter the template. Missing or altered clauses trigger review. The 30-day boundary uses UTC dates. No hosted model or embedding service is required.

PostgreSQL locks each message key until its mock ticket and draft commit together. The stored draft records actor, timestamp, analysis, verification, policy version and reply. Raw bodies and attachments are discarded. Sender, subject and provider IDs persist. Restrict access and establish retention before live deployment. This design assumes one organization and one mailbox.

## Verify

Set TEST_DATABASE_URL to a disposable pgvector-enabled PostgreSQL server with database creation rights. Run `python -m pytest -q`, `ruff check` and `ruff format --check`. Without the test URL, two integration tests skip. Gmail and Supabase network calls are mocked.
