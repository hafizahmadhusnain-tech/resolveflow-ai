# Production hardening and operating limits

## Deployment boundary

Each installation serves **one organization**. Give every tenant a separate database, database credential, API, worker, MCP client configuration and Gmail mailbox. Multiple deployments may share a PostgreSQL host if their runtime credentials cannot connect to each other's databases. No request header, query parameter or tool argument selects a tenant. The Compose file is a local demo with a PostgreSQL bootstrap user. Keep it private. For a hosted deployment use a dedicated non-superuser database owner, a private network, TLS and restricted schema permissions. Do not expose the PostgreSQL or checkpoint schemas through a public API.

### Upgrade from revision 0004

1. Stop writes and back up the database. Verify that **all** existing records, jobs, approvals and rf_graph checkpoints belong to the same organization. Revision 0005 binds the entire database, including legacy data. It cannot partition a mixed database. Separate those records before upgrading.
2. For synthetic demonstrations set AUTH_MODE=demo and leave TENANT_ID empty. Keep DEMO_TOKEN secret. Never point demo mode at live data.
3. For Supabase set AUTH_MODE=supabase, SUPABASE_URL and TENANT_ID before migrating. Generate one stable nonzero organization UUID with `python -c "import uuid; print(uuid.uuid4())"` if needed. Retain the canonical lowercase UUID in the deployment configuration. Assign that same string to app_metadata.tenant_id and an authorized app_metadata.app_role of support, finance or admin through a trusted administrator. Issue fresh access tokens. Keep client-editable user metadata separate. Supabase JWTs remain usable until expiry, so plan for role and tenant changes. Use a dedicated mailbox access token only on the API.
4. Run `alembic upgrade head` with the selected database and settings. Start the API and worker with the same configuration. Confirm /health/ready returns 200. The server verifies membership on each authenticated request. Every application transaction, including jobs, provisioning and the transaction containing LangGraph writes, checks the workspace binding. Independent administrator review remains mandatory outside demo mode.
5. A foreign or missing JWT tenant returns 403. A mismatched database binding makes readiness and data operations unavailable. Verify deployment secrets and routing before resuming. Do not clear the binding to work around a mismatch. Downgrading to 0004 drops the binding and removes this protection. Restrict migration credentials and use a tested backup for rollback.

## Run and verify

Generate the private demo .env as described in [Sprint 1](sprint-1.md). Use a separate Compose project name and volume for each isolated demo. From the repository root run the following.

```powershell
docker compose up --build -d
docker compose run --rm api python -m backend.seed
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

Open [the dashboard](http://127.0.0.1:8000/app/). To run natively use [Sprint 5](sprint-5.md) with the new tenant settings and start Uvicorn with `--no-access-log --no-proxy-headers --limit-concurrency 80 --timeout-keep-alive 5`. These flags are included in the Docker image. The application containers run with a read-only filesystem, bounded temporary storage, dropped Linux capabilities and a process limit. Verify the target runtime supports these options.

For complete local testing install the native dependencies, Node 24, Chrome, PostgreSQL with pgvector and English Tesseract language data. Set TEST_DATABASE_URL to a disposable PostgreSQL instance allowing creation of temporary databases. Set TESSDATA_PREFIX to the directory containing eng.traineddata. Use an isolated test shell with no live credentials.

```powershell
Set-Location frontend
npm ci
npm test
npm run build
Set-Location ..
$env:BROWSER_CHANNEL="chrome"
python -m pytest -q
ruff check
ruff format --check
```

To repeat the security and behavioral evaluations alone run `python -m pytest tests/test_security.py tests/test_evaluations.py -q`. The labeled cases exercise intent, order extraction, instruction screening, grounding and workflow blocking. They evaluate the deterministic classifier, retrieval and templates used here. No external model or paid evaluator is called. A passing suite does not measure general model accuracy or prove resistance to every injection. Missing browser, database or OCR environment variables cause the corresponding full-suite checks to skip.

## Controls and failure handling

| Boundary | Behavior |
|---|---|
| Request limits | REQUESTS_PER_MINUTE defaults to 240 per peer address and per authenticated principal. UPLOADS_PER_MINUTE defaults to 12 per peer. Fixed windows have bounded in-memory counters and return 429 with Retry-After. Each process has separate counters and restarts clear them. |
| Reverse proxy | The container ignores forwarded headers. Clients sharing a proxy may share its peer quota. Configure client limits and TLS at the trusted edge, including aggregate limits across replicas. If enabling forwarded headers, restrict trusted addresses to the actual proxy. Avoid logging credentials, message IDs, search text or request bodies. |
| HTTP input | A 15-second body-read deadline, 64 KiB general cap and 5 MiB PDF limit plus 64 KiB envelope allowance apply. Compressed request bodies and duplicate sensitive headers are rejected. Set header, body and upstream timeouts at the edge as well. |
| PostgreSQL | Connection and pool waits are bounded at four seconds. Statements use five seconds, locks three seconds and idle transactions fifteen seconds. Jobs retain bounded retries. Keep free-tier connection and polling budgets in mind. |
| Gmail | Only read operations retry, up to three attempts for selected transient failures with exponential delays. Four-second HTTP phase timeouts and a 12-second budget checked between attempts and chunks apply. Retry-After stops immediate retries. These checks do not forcibly interrupt a blocking network call. |
| Upload processing | The subprocess checks PDF version, EOF, revision count, encryption, active content markers, annotations, embedded files and image budgets before extraction. It retains the [Sprint 3](sprint-3.md) page, text, concurrency and execution limits. Only static documents are supported. Interactive or signed PDFs can be rejected. This is heuristic filtering. For untrusted public uploads deploy a separate restricted processing environment with network isolation and malware scanning. |
| Prompt injection | Normalize Unicode and flag suspicious control characters or instruction patterns. Flagged email gets a neutral subject and no order references. Workflow execution is blocked. Suspicious invoice text is rejected. Retrieved policies must match reviewed clauses. No source text can specify a database query, role, tool or approval. Human review and server-side checks remain required. |
| Dashboard | A same-origin content security policy allows the configured authentication origin. Sensitive API responses disable caching. The authenticated dashboard requires a fresh sign-in after reload. |

## Observability

The API emits JSON lines on stderr. Match the response X-Request-ID with request_id in log entries. Request records carry UTC time, route template, status and duration. Pipeline events measure classification, retrieval, draft composition, Gmail reads, invoice extraction and graph invocation. Additional events include retry attempts, screening flags, grounding hits, OCR page counts and proposed workflow transitions. These events omit bearer tokens, customer names, message bodies, invoice values and raw URLs. Review access logs at the proxy and provider separately.

Track increases in 403, 408, 413, 422, 429 and 503 responses, slow pipeline stages, repeated retry events and a falling grounding hit rate. A staged action event can precede a rollback. Use committed workflow history as the source of truth. Keep logs private with bounded storage and retention. No paid telemetry backend is required.

Mock actions remain enabled for both authentication modes. No production payment, email delivery or automatic refund path is provided.
