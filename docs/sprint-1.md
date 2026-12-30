# ResolveFlow backend

## Local Docker demo

Run from the repository root in PowerShell with Python and Docker Compose installed.
This creates a fresh .env only when one does not already exist.

```powershell
python -c "import secrets; f=open('.env','x'); print('AUTH_MODE=demo','POSTGRES_PASSWORD='+secrets.token_hex(24),'DEMO_TOKEN='+secrets.token_hex(32),sep=chr(10),file=f); f.close()"
docker compose up --build -d
docker compose run --rm api python -m backend.seed
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

If .env exists, compare it with .env.example. Use URL-safe random hex strings.
Compose runs migrations before launching the API and worker. The named volume keeps data across docker compose down. The database password is applied on first initialization only. The demo database owner is a local container superuser. Keep this stack private. Seed runs are repeatable and reserve negative IDs for synthetic records.

Open http://127.0.0.1:8000/docs and authorize with DEMO_TOKEN from .env.
Demo grants one administrator identity. No payment, refund or external action exists.
Use GET /me to inspect your role. GET /tickets allows support and admin. GET /invoices allows finance and admin. Each list returns up to 100 rows.
POST /jobs/summary requires admin and an Idempotency-Key header of 1â€“100 letters, digits, underscores or hyphens. Repeating a key for the same caller returns the original job ID. Poll GET /jobs/{id} as that caller. GET /health/live checks API liveness. GET /health/ready checks revision 0005 and table access. Update the expected revision with future migrations.

## Native development

Use Python 3.13.17 with PostgreSQL 16 and a dedicated database. From [Sprint 2](sprint-2.md) onward, install pgvector before migrating. The current readiness check expects revision 0005. See [Sprint 3](sprint-3.md) for OCR setup and [Sprint 4](sprint-4.md) for workflow approvals and MCP.
Add DATABASE_URL to .env as shown in .env.example with your own URL-encoded credentials. Use a direct connection. Compose sets its own internal database URL.

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-backend.txt pytest ruff httpx
alembic upgrade head
python -m backend.seed
uvicorn backend.main:create_app --factory
```

Run `python -m backend.jobs` in another activated terminal. Only seed in demo mode.
For schema changes review `alembic revision --autogenerate -m description` before upgrading. Downgrading to base removes all application tables and data.

## Supabase

Before migrating, set TENANT_ID to the dedicated organization UUID and assign the same app_metadata.tenant_id to authorized users. See [Sprint 6](sprint-6.md). Set AUTH_MODE=supabase, remove DEMO_TOKEN and set SUPABASE_URL to the project's HTTPS origin without a path. The client signs in through Supabase Auth and sends its access token as a Bearer credential. Use ES256 or RS256 project signing keys. The API verifies the signature via cached JWKS, issuer, authenticated audience, timestamps, UUID subject and authenticated role. Assign app_metadata.app_role through a trusted administrative process to support, finance or admin. User metadata cannot grant permissions. Refresh tokens after role changes. Existing access tokens can remain valid until expiry.

The system assumes one organization. Row security is enabled without public policies on application tables. Use a dedicated application owner for migrations and server access, never expose its credentials to clients. For hosted PostgreSQL require TLS and restrict schema access. Compose always uses local PostgreSQL. Hosted quotas, idle suspension and connection limits vary. Budget connections for each process and monitor worker polling before using a free tier.

## Architecture and verification

FastAPI dispatches synchronous psycopg and JWKS calls in its thread pool. The worker polls once per idle second. SELECT FOR UPDATE SKIP LOCKED holds a row during the short read-only count job. A crash rolls back the claim. Savepoints allow up to three attempts for database errors during computation with 2 and 4 second delays. Job events record transitions without business payloads. Connection loss can roll back attempt counters. External side effects would need separate delivery and approval controls.

```powershell
python -m pytest -q
ruff check
ruff format --check
```

Set TEST_DATABASE_URL to a disposable PostgreSQL server URL with database creation rights for integration coverage. Tests create and drop a random isolated database. Without this setting the database test skips. GitHub Actions runs the suite, schema checks and Docker build on pushes and pull requests once the workflow is published. Direct runtime dependencies are pinned separately from the broader project requirements. Transitive versions may vary.
