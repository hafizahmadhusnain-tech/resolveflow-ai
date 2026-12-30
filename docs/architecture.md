# Architecture and trust boundaries

[Overview](../README.md) · [HTTP contract](api.md) · [Deployment](sprint-7.md)

```mermaid
flowchart TD
  UI[React dashboard] --> API[FastAPI request limits and role checks]
  JWT[Supabase signing keys] --> API
  API --> S[Support service]
  API --> I[Invoice service]
  S --> P[Customer and order checks / pgvector policies]
  I --> O[PDF reader / English OCR / Decimal matching]
  P --> DB[(PostgreSQL)]
  O --> DB
  API --> G[LangGraph supervisor]
  MCP[Authorized local MCP tools] --> API
  G --> DB
  G --> H{Eligible and approved?}
  H -->|No| W[Wait, block or reject]
  H -->|Yes, on resume| M[Revalidate and record mock action]
  M --> DB
  DB <--> J[Private summary job worker]
```

## One installation per organization

FastAPI serves the compiled React application at /app/. The browser keeps its credential in memory. In Supabase mode the API verifies the JWT signature, issuer, audience, subject and trusted app metadata. Database transactions check the deployment workspace against a singleton binding. Each organization needs its own database, credentials and services. See [tenant setup](sprint-6.md).

The showcase bootstraps a separate synthetic database and restricts viewers by HTTP method and route. Runtime transactions are read-only. The private demo uses an administrator token and allows self-review for demonstrations. Keep it on loopback. Neither mode needs a paid inference service.

## Evidence before action

1. **Support.** Parse a sample or Gmail message as untrusted input. Classify intent and order references with rules. Flagged requests go to manual review. Verify the customer and order, retrieve an approved policy using pgvector cosine distance on local term features, and validate its code and body. Store a draft and mock CRM ticket. [Details](sprint-2.md)
2. **Finance.** Check file type and size, extract text or run English OCR, validate the invoice schema, and reconcile supplier, purchase order and accepted quantities. Decimal arithmetic preserves currency precision. Byte-level replay and business identity checks address different duplicate cases. [Details](sprint-3.md)
3. **Orchestration.** A typed source selects a graph branch. The service reloads evidence and saves workflow state, audit history and PostgreSQL checkpoints. Reviewers inspect a fingerprinted proposal. Approval and execution are separate requests. Resume rechecks evidence before recording an idempotent mock action. MCP uses the same service boundaries. [Details](sprint-4.md)

```mermaid
stateDiagram-v2
    [*] --> pending : eligible
    [*] --> blocked : unsafe or ineligible
    pending --> rejected : reviewer declines
    pending --> approved : reviewer accepts
    approved --> completed : resume and record mock action
    approved --> blocked : evidence fails recheck
```

## Operating boundaries

The summary job queue uses PostgreSQL and a separate worker. It does not drive the synchronous support and invoice endpoints. The lean showcase runs without that worker. Request counters are local to each API process. Use a shared limiter before scaling horizontally. Database readiness checks schema and checkpoint access. It cannot establish Gmail availability or OCR quality. Structured telemetry avoids recording raw customer messages.

The demo does not send email, transfer funds or issue refunds. Live delivery would require provider-level idempotency, reconciliation and a separate operational review.
