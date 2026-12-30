# ResolveFlow AI v1.0.0

First stable portfolio release. The supported demonstration covers synthetic order verification, draft replies, PDF extraction, receipt matching, approval checkpoints and local mock execution. No new schema migration is required beyond revision 0005. The private API now reports version 1.0.0.

[Client video](demo/walkthrough.mp4) · [Evaluation report](evaluation.md) · [Run the showcase](../README.md#try-the-demo)

## Present the demo

The silent 1080p walkthrough uses captioned screens captured in Chrome against the running application. Download the MP4 if the repository viewer does not play it inline.

| Time | Talking point |
|---|---|
| 00:00 | Choose Explore demo. This session has viewer access. |
| 00:05 | Two proposals await review across support and finance. |
| 00:10 | Open the synthetic refund request for ORD-1001. |
| 00:15 | Compare the verified order and policy with the unsent draft. |
| 00:20 | Inspect the pending review. Visitors cannot decide. |
| 00:25 | Open Example Packaging invoice INV-7246. |
| 00:30 | Confirm ten units received across GR-101 and GR-102, USD 126 total and zero discrepancies. |
| 00:35 | Compare standard and damaged-item policies. |
| 00:40 | Trace each pending case in the audit log. |

The [showcase bootstrap](../backend/showcase.py) loads two tickets and two invoices including one legacy example in each domain. It processes one refund email and one supplier invoice and starts two pending workflows. Seeds use a delivery date five days before first setup. Use a fresh disposable demo for date-sensitive demonstrations. The [sample files](demo/) match the source fixtures. The demo database is seeded programmatically.

## Private demo login

Stop the public stack first to free port 8000. Run these commands in a fresh PowerShell session on a trusted workstation. Use a fresh project name and volume for the first run. Keep the same variables until teardown.

```powershell
$env:AUTH_MODE = "demo"
$env:POSTGRES_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
$env:DEMO_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
docker compose -p rf-private up --build -d
docker compose -p rf-private run --rm api python -m backend.seed
Set-Clipboard -Value $env:DEMO_TOKEN
```

Open [the local dashboard](http://127.0.0.1:8000/app/), paste the token into **Demo access token** and sign in. Clear the clipboard after use. Keep this administrator credential private. Leave TENANT_ID and live integration settings unset. Import the sample in Smart inbox or upload [the example invoice](demo/invoice.pdf). Start the workflow, inspect the evidence and try approving and resuming the mock action. Private demo self-review is an explicit exception to the independent reviewer rule.

To discard this private sample stack run `docker compose -p rf-private down -v` and close the shell. Never use this command on a persistent business installation.

## Release boundaries

The versioned API contract can be regenerated with `python -m backend.contract`. Release checks compare it to the application and verify the sample data. [Deployment instructions](sprint-7.md) describe the separate free-tier showcase. CD targets the deployment branch only. A portfolio tag does not publish a site. The current scope excludes real transactions, outgoing mail and production service guarantees.
