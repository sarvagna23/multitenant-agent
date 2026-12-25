# Multi-Tenant Agent Platform

An AI agent API where tenant A can never read tenant B's data, and the tests that prove it.

The problem: when many customers share one agent, a single bug, a forged token or a hijacked model must not expose one customer's data to another. This project enforces isolation in the database, not in prompts, and attacks itself to check.

## How isolation works

```mermaid
flowchart LR
    C[Client] -->|Bearer token| A[API]
    A -->|verify signature, expiry, tenant claim| X[TenantContext]
    X --> L[Per-tenant limits]
    L --> G[Agent loop]
    G -->|tool calls, no tenant argument| T[Tools]
    T -->|set_config app.tenant_id per transaction| D[(Postgres with row-level security)]
    T --> U[(Per-tenant audit log)]
```

1. **Identity comes only from a signed token.** The algorithm is pinned (so `alg: none` is rejected), and the tenant id must match a strict pattern. Request bodies that name a tenant are rejected, and tenant headers or query parameters are ignored.
2. **The database enforces it.** Row-level security is on and forced for the application role, and a missing tenant setting returns no rows. The setting is transaction-local, so a reused connection cannot carry one tenant's identity into another request.
3. **Tools never take a tenant argument.** Calls with extra arguments, unknown tools and oversized values are refused and logged.
4. **Every tool call is audited per tenant,** allowed or blocked.
5. **Limits are per tenant:** requests per minute and a daily token budget. One tenant using its limits does not change another's.

## Tests

36 tests, run against a real Postgres in CI. CI fails if any test is skipped.

| Area | What is proven |
|---|---|
| Tokens (5) | forged, expired, tampered and malformed tokens are rejected |
| Database (6) | each tenant sees only its rows; no tenant means no rows; guessed ids return nothing; cross-tenant insert, update and delete fail; the tenant setting does not leak between transactions |
| Tools (6) | the model cannot pass a tenant; SQL-injection-style queries leak nothing; the audit log is written and isolated |
| Hijacked model (4) | a scripted model that tries other tenants, invents admin tools or loops forever gets nothing and is cut off |
| API (7) | missing or forged tokens give 401; bodies naming a tenant give 422; rate limits and budgets apply per tenant |
| Attacks (8) | forged headers and query parameters, `alg: none`, edited tokens, a non-existent tenant, 60 concurrent requests from two tenants, and a note written by one tenant is invisible to the other |

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d          # Postgres on port 5434
python -m pytest -q
uvicorn tenantagent.api:app --reload
```

## Limitations

- The "hijacked model" tests use a scripted fake model. They prove the platform holds if the model misbehaves, not how any real model behaves.
- Rate limits and budgets are in memory and reset on restart. A real deployment would use Redis.
- Tokens use a shared secret (HS256). A real deployment would use asymmetric keys and an identity provider.
- No per-tenant vector memory yet. The `documents` table is the only per-tenant store.
- One Postgres database with row-level security. Stronger isolation (a schema or database per tenant) is a different trade-off and is not built.
- Local development credentials are in `docker-compose.yml` and `db/init.sql`. They are not real secrets.