# ResolveFlow dashboard

The dashboard is a React and TypeScript application styled with Tailwind. FastAPI serves the production bundle at [localhost:8000/app/](http://127.0.0.1:8000/app/) alongside the existing API. The client uses the same origin and bundles its icons and fonts locally. No external analytics or chart service is required.

## Start a local demo

Use a separate PostgreSQL database with synthetic data only. Follow [Sprint 1 setup](sprint-1.md) to create a private .env with AUTH_MODE=demo, POSTGRES_PASSWORD and a random DEMO_TOKEN. In PowerShell at the repository root run the following.

```powershell
docker compose up --build -d
docker compose run --rm api python -m backend.seed
```

Open [the dashboard](http://127.0.0.1:8000/app/) and enter DEMO_TOKEN. Keep this token private. The demo identity has administrator access. The dashboard reads the server's authentication mode and never embeds a demo credential in the bundle.

1. In **Smart inbox** choose **Import sample** and open the draft. Check the extracted order reference, policy and suggested reply. Start the workflow. Repeat imports open the same source.
2. In **Approval center** inspect the source, approve or reject, and confirm the decision. Approved workflows require a separate resume and confirmation. Rejected or blocked workflows cannot be resumed. The synthetic identity may review its own requests in demo mode.
3. Generate a synthetic PDF as described in [Sprint 3](sprint-3.md). Choose **Invoices → Upload invoice**, then inspect OCR pages, quantities, purchase order totals, receipt numbers and discrepancies. Open the workflow for controlled processing. Repeated or mismatched invoices can block processing. Legacy summaries without a source report or draft are read-only.
4. **Overview** shows all-time record totals, workflow status counts and 7, 14 or 30 days of UTC audit events. Each transition counts as an event. No sample history is invented. Empty charts are expected before the first workflow. Use refresh to pick up other operators' changes.
5. **Knowledge base** searches the exact reviewed refund clauses matching the server catalog. **Audit log** shows workflow transitions. Select an event for its complete workflow history. These views are read-only. List pages show 12 rows at a time. Use Ctrl+K or Command+K to find a page.

All actions remain mock records. No customer email, refund, payment or third-party CRM write is sent.

## Native development

Use Node.js 24, Python 3.13.17 and PostgreSQL 16 with pgvector. Configure native DATABASE_URL and authentication as described in [Sprint 1](sprint-1.md). Configure the English OCR language data from [Sprint 3](sprint-3.md) for scanned PDFs. From the activated Python environment run the following.

```powershell
python -m pip install -r requirements-backend.txt pytest ruff
alembic upgrade head
python -m backend.seed
Set-Location frontend
npm ci
npm run build
Set-Location ..
uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000
```

Only seed a demo database. The production mount is registered at API startup if frontend/dist/index.html exists. Restart the API after the first build. For hot reloading, also run `npm run dev` in frontend and visit http://localhost:5173/app/. Vite proxies /api/ to the local backend. The Docker image builds the client in a Node stage and copies only dist into the Python stage. Sprint 5 added no migration. Apply the [Sprint 6 tenant binding](sprint-6.md) before running the current server.

## Authentication and permissions

For Supabase mode follow [the server setup](sprint-1.md). Set SUPABASE_PUBLISHABLE_KEY to a browser-safe project publishable key beginning with sb_publishable_ to enable email and password sign-in. Never use a service-role or secret key. The browser sends credentials directly to the configured HTTPS Supabase project. Without the publishable key use an existing Supabase access token. The server verifies the token and derives roles from trusted app metadata. Only the public authentication mode, project origin and publishable key are available at GET /dashboard/config.

Access tokens stay in memory. Reloading or signing out clears the dashboard session locally. The app does not store a refresh token or revoke external sessions. A 401 requires signing in again. Use HTTPS for any non-local deployment.

| Capability | Support | Finance | Admin |
|---|---|---|---|
| Inbox, drafts and policies | Yes | No | Yes |
| Invoice upload and reports | No | Yes | Yes |
| Analytics, workflow history and resume | Support | Invoice | Both |
| Import Gmail in Supabase mode | No | No | Yes |
| Approve or reject | No | No | Independent reviewer |

Gmail requires the read-only credential from [Sprint 2](sprint-2.md). Review [Sprint 4](sprint-4.md) for human control and MCP boundaries. The application assumes a single organization. Search text travels in POST bodies. Do not enable request body logging. Database counts, filtering and OCR consume shared capacity. Monitor quotas, query latency, and worker memory before any free-tier deployment.

## Verification

Run `npm ci`, `npm test` and `npm run build` in frontend. From the root with the virtual environment active, set TEST_DATABASE_URL to a disposable pgvector-enabled PostgreSQL server with database creation rights, set TESSDATA_PREFIX to the English language data directory, and install Chrome. Then run the following.

```powershell
$env:BROWSER_CHANNEL="chrome"
python -m pytest -q
ruff check
ruff format --check
```

The optional browser fixture creates a fresh database, synthetic scanned invoice and local API on a temporary port. It drives Playwright against the built bundle. Browser screenshots go to ignored frontend/test-results. The Supabase browser scenario uses intercepted test responses. Without BROWSER_CHANNEL the browser fixture skips. Database and OCR coverage also skip when their prerequisites are absent.
