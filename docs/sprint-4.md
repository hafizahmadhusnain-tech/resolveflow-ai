# Controlled support and invoice workflows

Sprint 4 starts with a persisted [support draft](sprint-2.md) or [invoice verification](sprint-3.md). The LangGraph supervisor routes the typed source to the matching branch. The server loads trusted records, validates the proposed action and pauses eligible runs at an interrupt. No email is sent, no refund is issued and no payment is made. Both authentication modes use local mock actions.

## Setup

Follow [environment setup](sprint-1.md). Use only synthetic records in a demo database. Back up existing data first. With Docker Compose, run the following from the repository root.

```powershell
docker compose up --build -d
docker compose run --rm api python -m backend.seed
```

For native execution, activate the virtual environment and set DATABASE_URL, AUTH_MODE and the corresponding authentication settings. Use PostgreSQL 16 with pgvector. Set TESSDATA_PREFIX for scanned invoices. Run the seed command only in demo mode.

```powershell
python -m pip install -r requirements-backend.txt pytest ruff
alembic upgrade head
python -m backend.seed
uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000
```

Migration 0004 needs schema creation rights. It creates agent_runs, agent_actions and agent_audit with row security plus a dedicated rf_graph schema for the pinned PostgresSaver version. Keep that schema private and use a trusted server connection. Downgrading removes all workflow history, checkpoints, action records and deduplication keys. Back up and reconcile before replaying any sources.

## Review a run

Open http://127.0.0.1:8000/docs and authorize with the demo bearer token. For a fresh support example call POST /support/demo and copy ticket_id. For an invoice use POST /invoices/verify and copy invoice_id. Legacy summary rows without drafts or reports cannot be orchestrated.

1. POST /workflows with `{"kind":"support","source_id":1}` or `{"kind":"invoice","source_id":1}`. Substitute the returned source ID. Keep the workflow UUID from the response.
2. GET /workflows/{id}/review shows the current proposal, workflow summary, transition history and any executed mock action. Compare the recipient and draft or invoice amount with the original source. Verify identity and supporting documents independently. Reject uncertain results. Treat displayed text as untrusted data.
3. An administrator submits POST /workflows/{id}/decision with `{"decision":"approve","fingerprint":"<workflow.fingerprint>"}` or uses `reject`. Copy the fingerprint from the reviewed summary. A decision is final. Supabase mode requires a different administrator from the initiator. Demo mode permits the single demo identity to perform both steps.
4. POST /workflows/{id}/resume with no body after approval. GET /workflows/{id}/review shows the mock reply or payable and audit events. GET /workflows/{id} returns status. GET /workflows lists up to 100 pending and approved runs for the caller's domain.

Support agents can start, inspect and resume support runs. Finance agents can do the same for invoice runs. Administrators have both domains and the exclusive decision permission. Authentication identifies the reviewer. Keep administrator credentials under human control. The API cannot distinguish a person from a script using their credentials.

## MCP over stdio

Run the MCP bridge locally on the same host as the API. Configure your MCP client to launch the virtual environment's Python with arguments `-m backend.orchestration.mcp` and the repository root as working directory. Pass MCP_ACCESS_TOKEN through the client's secret environment. Use a short-lived support or finance access token in Supabase mode. In a synthetic demo only, use the demo token. Replace expired tokens and restart the bridge. The bridge reads process environment variables directly. Keep the token out of prompts and tool arguments.

```powershell
python -m backend.orchestration.mcp
```

This command waits for an MCP client on stdin. Protocol output goes to stdout. It contacts only http://127.0.0.1:8000 with redirects and proxy inheritance disabled. The API checks permissions on every call.

| Tool | Inputs | Effect |
|---|---|---|
| start_workflow | kind, source_id | Start or retrieve the run for a saved source |
| workflow_status | run_id | Return status without source contents or fingerprint |
| resume_workflow | run_id | Resume an approved run or return its completed status |

MCP exposes no decision, SQL, arbitrary HTTP, payment or email tool. A denied or unavailable request returns an error object. A 409 on resume indicates that approval is missing or the run is terminal.

## Control and recovery

- A missing order match, ambiguous intent or ungrounded refund draft blocks the reply. Invoice discrepancies, duplicate reports and changed receipt evidence block the payable. The workflow reuses the deterministic three-way matcher and Decimal calculations.
- One workflow is allowed per domain and source ID. Approved runs retain the interrupt until explicitly resumed. Rejection closes it. Changes in the proposal or its evidence prevent execution. A blocked or rejected run is terminal. Correct the underlying issue through human review. There is no reset or override tool.
- The graph stores identifiers, routing state and fingerprints in PostgreSQL. An interrupt survives API restarts. The run, synchronous checkpoint writes, audit entries and staged mock action commit together per request. Row locks and the unique action key prevent repeated execution. After a timeout check status and repeat the same operation. This guarantee covers local database actions only.
- Audit entries contain event names, actor IDs and timestamps. Mock action payloads contain business data. Restrict database access and define retention before handling live records. All roles assume one organization. Graph execution is limited to ten steps, with database statement and lock timeouts. The MCP HTTP timeout is ten seconds. There is no polling worker, hosted model or paid orchestration service. Monitor database storage as checkpoints accumulate.

## Tests

Set TEST_DATABASE_URL to a disposable PostgreSQL server with pgvector and database creation privileges. Set TESSDATA_PREFIX for the real OCR test. Run `python -m pytest -q`, `ruff check` and `ruff format --check`. Integration coverage includes restart, rollback, concurrency, rejection, source changes and domain permissions. The test database fixture creates and removes isolated databases.
