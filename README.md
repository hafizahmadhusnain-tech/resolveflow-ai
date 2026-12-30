# ResolveFlow AI

**Customer support and invoice review in one workspace.** ResolveFlow drafts policy-backed replies, checks supplier invoices against orders and receipts, and pauses proposals for human approval.

[Watch the 45-second walkthrough](docs/demo/walkthrough.mp4) · [Architecture](docs/architecture.md) · [API reference](docs/api.md) · [Evaluation](docs/evaluation.md) · [v1.0.0 release notes](docs/release.md)

[![Dashboard showing two pending proposals and their audit history](docs/demo/dashboard.png)](docs/demo/walkthrough.mp4)

## Try the demo

With Docker Compose v2 and Python available, run these PowerShell commands from the repository root. Use a fresh demo project on the first run.

```powershell
$env:POSTGRES_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
docker compose -p rf-tour -f compose.showcase.yaml up --build --wait --wait-timeout 150
```

Open [ResolveFlow on localhost](http://127.0.0.1:8000/) and select **Explore demo**. The viewer needs no password. Keep the generated database password in the same shell. Use `docker compose -p rf-tour -f compose.showcase.yaml down -v` to discard the demo and its data.

| Open | What to verify |
|---|---|
| Smart inbox → Refund request ORD-1001 | Compare the [customer email](docs/demo/request.eml) with the order reference, policy and draft. |
| Invoices → INV-7246 | Compare the [PDF](docs/demo/invoice.pdf) with the [purchase order and receipts](docs/demo/purchasing.json). Ten units at $12 plus $6 tax give $126. |
| Approval center → Pending | Inspect the proposal and source evidence. Visitors cannot approve or execute. |
| Knowledge base and Audit log | Find the applicable policy and trace both pending cases. |

For a hands-on approval and resume exercise, use the [private demo login](docs/release.md#private-demo-login). All examples are synthetic. Execution records a mock action. No email, payment or refund leaves the application.

## How it works

- **Support** uses local intent rules, customer verification and pgvector retrieval over a reviewed policy catalog. Suspicious instructions trigger manual review.
- **Finance** extracts PDF text or uses English OCR. Decimal arithmetic checks line amounts, tax and receipt quantities. Duplicate checks cover files and invoice identity.
- **Review** uses LangGraph checkpoints and a separate decision and resume sequence. A changed proposal can block execution. Local MCP tools cannot approve a workflow.

The React, TypeScript and Tailwind dashboard shares an origin with FastAPI. PostgreSQL stores evidence, jobs and workflow history. Private deployments can verify Supabase identities. The reference demo runs without a hosted model or paid API.

## Verification and deployment

The local v1.0.0 run passed **87 pytest checks and 3 frontend tests**. The [measurement report](docs/evaluation.md) describes the fixed synthetic cases, test environment and limits. These results do not estimate field accuracy.

| Goal | Guide |
|---|---|
| Inspect interfaces | [OpenAPI JSON](docs/openapi.json) and [request examples](docs/api.md) |
| Configure workflows | [Support](docs/sprint-2.md) · [Invoice matching](docs/sprint-3.md) · [Orchestration](docs/sprint-4.md) |
| Run a private workspace | [Backend](docs/sprint-1.md) · [Dashboard](docs/sprint-5.md) · [Tenant isolation](docs/sprint-6.md) |
| Deploy a public showcase | [Docker, Render and Supabase](docs/sprint-7.md) |

The walkthrough is available offline. Hosting requires separate provisioning. Use a dedicated database per organization and keep synthetic and private environments separate.
