# HTTP API · v1.0.0

[OpenAPI JSON](openapi.json) · [Architecture](architecture.md) · [Private setup](sprint-5.md)

Use the same origin as the dashboard. The private server exposes /docs and /openapi.json. Export the contract offline with `python -m backend.contract`. The exported route list includes mode-specific operations. A listed path does not confer access.

## Choose a session

- **Showcase** — select **Explore demo**. No token. Only dashboard reads, search, draft and report inspection, and showcase history are available to visitors. Interactive API documentation is disabled.
- **Private demo** — pass the locally generated DEMO_TOKEN as a Bearer token. This grants administrator privileges. Never publish it.
- **Supabase** — pass a verified user access token. Support and finance roles see their own domain. Administrators can access both. Approval requires an independent administrator outside the private demo.

## Inspect a private synthetic case

Run against a fresh seeded private demo using PowerShell. The token must already be available in this shell. This example stops before a decision.

```powershell
$base = "http://127.0.0.1:8000"
$headers = @{ Authorization = "Bearer $env:DEMO_TOKEN" }
$draft = Invoke-RestMethod "$base/support/demo" -Method Post -Headers $headers
$body = @{ kind = "support"; source_id = $draft.ticket_id } | ConvertTo-Json
$run = Invoke-RestMethod "$base/workflows" -Method Post -Headers $headers -ContentType application/json -Body $body
Invoke-RestMethod "$base/workflows/$($run.id)/review" -Headers $headers
```

For finance, POST [the sample PDF](demo/invoice.pdf) to /invoices/verify as application/pdf or one multipart file field named file. The maximum file size is 5 MiB. Use the returned invoice_id with kind invoice. Inspect differences even on HTTP 200.

## Route guide

| Operation | Purpose and constraints |
|---|---|
| GET /health/live, /health/ready | Process and database readiness. Showcase also exposes GET /health/release for the hosted commit. |
| GET /dashboard/config, /me | Public sign-in configuration and authenticated private identity, respectively. |
| GET /dashboard/overview, /dashboard/policies | Activity over 7, 14 or 30 days and support policy entries. |
| POST /dashboard/records/{kind} | Read-only search. Send `{"q":"refund"}` with optional page and status query parameters. Kinds are support, invoice, approval and audit. |
| GET /dashboard/history/{key} | Showcase audit history for a workflow UUID. |
| GET /tickets, /invoices | Private domain lists. |
| GET /support/gmail, POST /support/gmail/{message_id} | Configured mailbox administrator listing and import. |
| GET /support/drafts/{ticket_id}, /invoices/{invoice_id}/reports | Persisted evidence. |
| GET /workflows, /workflows/{key}, /workflows/{key}/review | Scoped list, status and full proposal. |
| POST /workflows/{key}/decision | Send decision approve or reject and the exact fingerprint from the reviewed proposal. |
| POST /workflows/{key}/resume | Separate request after approval. Repeated completed requests return the existing result. |
| POST /jobs/summary, GET /jobs/{job_id} | Private administrator queue. Supply a stable Idempotency-Key header on submission and poll as the same owner. |

## Errors

Expect a JSON detail field on typical API errors. Refresh credentials on 401. Check role, mode and workspace on 403. A 409 requires reviewing current workflow state. Fix file size, type or validation on 413, 415 or 422. Honor Retry-After on 429. Check readiness on 503. After a timeout read existing state before retrying any action.
