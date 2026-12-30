# Deploy the synthetic demo

React and FastAPI share one non-root image. Open / and select **Explore demo** to inspect a refund draft, a matched invoice, pending approvals, policies and audit history. No login or shared token is needed. Use the [private dashboard](sprint-5.md) for interactive uploads and decisions.

## Local smoke test

Use Docker Compose v2, Node 24 and Chrome. Run these commands from the repository root in PowerShell.

```powershell
$env:POSTGRES_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
docker compose -p rf-smoke -f compose.showcase.yaml up --build --wait --wait-timeout 150
npm.cmd --prefix frontend ci
$env:DEMO_URL = "http://127.0.0.1:8000"
node frontend/smoke.mjs
```

Visit [the local demo](http://127.0.0.1:8000/). Remove only this disposable stack and its data with `docker compose -p rf-smoke -f compose.showcase.yaml down -v`. Keep port 8000 and this project name separate from private installations.

## Free cloud setup

1. Create a dedicated Supabase Free project with an empty public schema. [Disable the Data API](https://supabase.com/docs/guides/database/hardening-data-api). Allow the migration to create vector or enable it in extensions with extensions on the session search path. Use the [session pooler](https://supabase.com/docs/guides/database/connecting-to-postgres) on port 5432. Copy the exact host and username from Connect. URL-encode the database password once, change the driver to postgresql+psycopg and append ?sslmode=require. Prefer verify-full with the matching CA where available. The require setting encrypts traffic without guaranteeing hostname verification.
2. After an approved push and successful CI, create a [Render Blueprint](https://render.com/docs/blueprint-spec) from feature/deployment using render.yaml. Verify the Free plan. Supply DATABASE_URL only in the host secret settings. Never share it in chat or commit it. Leave tenant, token, Gmail and Supabase Auth settings unset.
3. The service runs `python -m backend.showcase`. It migrates, provisions samples, creates two pending LangGraph workflows and starts Uvicorn on PORT. Fresh installations can bind revision 0005 to showcase. Existing private installations retain their binding and are rejected. Never edit a binding to reuse a database. Startup needs schema creation privileges. API transactions use the same credential with PostgreSQL read-only enforcement. Isolate this database from all private data for its entire lifetime.
4. Check /health/live, /health/ready and /health/release on the assigned HTTPS origin. Set DEMO_URL to that origin and run `node frontend/smoke.mjs` for a hosted Chrome check.
5. For CD create a GitHub environment named showcase restricted to feature/deployment. Store the [Render deploy hook](https://render.com/docs/deploy-hooks) as environment secret RENDER_DEPLOY_HOOK and set environment variable DEMO_URL to the HTTPS onrender.com origin without a trailing slash. Set repository variable DEPLOY_SHOWCASE to true only when automated deployments are authorized. Leave Render automatic deployments off. Pull requests only verify. Pushes run tests, build the image, start isolated pgvector and exercise the container in Chrome. The optional deployment job requests the verified SHA and checks [RENDER_GIT_COMMIT](https://render.com/docs/environment-variables) before running the hosted smoke test.
6. Remove DEPLOY_SHOWCASE to suspend CD. Roll back through Render to a previously verified compatible commit. Use a fresh synthetic project if schema compatibility is uncertain. Rotate exposed credentials and hooks.

## Operating limits

- [Render Free](https://render.com/docs/free) can sleep after 15 idle minutes. Expect cold starts and ephemeral files. Check both providers for quotas and suspended projects before demos. Avoid artificial keep-alive traffic and paid upgrades.
- Run one instance with serialized deployments. The web process allows 24 concurrent connections and pools two database connections without overflow. Compose tests impose a 512 MiB memory limit. Check hosted usage before sharing the URL. Proxied visitors may share rate limits.
- Public viewers can only use selected read projections. Search uses POST with a read-only query. Uploads, Gmail, decisions, execution, refunds and payments are disabled. No worker or external AI service runs.
- Run `npm --prefix frontend test`, `npm --prefix frontend run build`, `ruff check`, `ruff format --check` and `python -m pytest -q` with the [integration environment](sprint-6.md). Set BROWSER_CHANNEL=chrome, TESSDATA_PREFIX and a separate local TEST_DATABASE_URL with database creation privileges. Never run pytest against the hosted database.
