# Walking Skeleton — Project Tracker (ulbi-project-group-12)

**Phase:** 1
**Generated:** 2026-11-06
**Kind:** brownfield. The skeleton below already exists and is live at https://ulbi.soadap.com. Phase 1 re-scaffolds nothing; it adds one new end-to-end slice on top.

## Capability Proven End-to-End

**Existing:** a signed-in user creates a ticket in the web UI (or over MCP with a `skut_` token), and it shows on the board with history and notifications. The full stack, browser → Cloudflare → Caddy edge → nginx → FastAPI → SQLite, is deployed with `deploy/scripts/deploy.sh`.

**This phase's thinnest new slice (the phase tracer):**
1. A lead creates a teammate's account on the Users page and sees a temporary password once.
2. The teammate logs in with it and is forced onto "Set your password".
3. The teammate sets their own password and continues on the same session.

Until step 3, the server refuses everything else, the same way in REST, API-token creation and MCP.

Which plan delivers each leg:

| Leg | Plan |
|---|---|
| DB columns (`role`, `must_change_password`, `token_version`) | 01-01 |
| Service + REST + MCP gate (backend tracer) | 01-03 |
| Session revocation behind it | 01-04 |
| Generated client | 01-05 |
| Forced-change UI (teammate tracer) | 01-07 |
| Users page create + reveal (lead tracer) | 01-08 |

## Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Framework | FastAPI (async) + SQLAlchemy 2.0 asyncio + Alembic; React 19 + Vite 7 + AntD 6 + RTK Query, FSD layers | Existing, shipped stack (PROJECT.md constraint) |
| Data layer | SQLite (WAL, FTS5) via aiosqlite. Every transaction is BEGIN IMMEDIATE with busy_timeout 5000 (01-01). The Alembic env is transactional. `lower(username)` unique index | Enough for 9 users. BEGIN IMMEDIATE fixes the lost updates measured in research |
| Auth | Access JWT (12 h) + refresh JWT in an httpOnly cookie, both carrying `tv` = `users.token_version`, checked per request. Long-lived `skut_` API tokens for MCP/scripts. Argon2id. Two roles, `lead`/`member`, checked inside services (`require_lead`). Forced change while `must_change_password` | Immediate revocation without a session store (ADR 0004). Authorization in services because MCP bypasses FastAPI dependencies (D-06) |
| Error contract | `AppError` → REST `{detail, code}` + status; MCP `ToolError("… (code: …)")` through one adapter | One mapping per adapter (D-07, ADR 0003) |
| API contract | `api/openapi.json` exported from FastAPI (operation id = handler name) → `@rtk-query/codegen-openapi` → `ui/src/shared/api/generated/trackerApi.ts`. CI fails on drift | PLAT-02 (ADR 0007) |
| Deployment target | Shared DigitalOcean droplet. Cloudflare → Caddy edge site `deploy/edge/ulbi.caddy` → nginx in the UI image (SPA, CSP, security headers, `/api` + `/mcp` proxy) → api container (migrations in its command until Phase 4). `ENVIRONMENT: production` set in `deploy/compose.yml` | Box contract: one edge site file, no host-wide changes |
| Directory layout | Backend layer-first `api/src/{core,models,schemas,services,api/v1,mcp_server}` (ADR 0001); UI FSD `app → pages → widgets → features → entities → shared` | Keep the working layout; deviation recorded |
| CI | `.github/workflows/ci.yml`: jobs `api` (uv locked, ruff, migrations upgrade/check/single-head, pytest), `ui` (eslint, vitest, tsc + vite build), `contract` (export + codegen + `git diff --exit-code`) | PLAT-01 |

## Stack Touched in Phase 1

- [x] Project scaffold: exists. Phase 1 adds the ruff config, `uv.lock`, ESLint flat config and CI.
- [x] Routing: exists. Phase 1 adds `/change-password` and the lead-gated `/users`.
- [x] Database: real reads and writes exist. Phase 1 adds migration 0006 and the BEGIN IMMEDIATE engine.
- [x] UI: Users page create → one-time reveal; forced change-password form, wired to the generated client.
- [x] Deployment: exists (`deploy/scripts/deploy.sh`). The orchestrator deploys after verification. The CSP flips to enforced in a follow-up commit after the production bake (see 01-02).

## Out of Scope (Deferred to Later Slices)

- `UL-n` keys, cycles, carry-over and the MCP tool conventions (Phase 2).
- The Friday report, dashboard and @mentions (Phase 3). No @mention parsing exists today.
- Background worker, one-shot `migrate` service, GitHub webhooks, load test (Phase 4).
- Docs section in the UI (Phase 5); Telegram (Phase 6).
- Read-only MCP token scopes, one-time invite links, migrating every hand-written RTK endpoint to the generated client (deferred ideas).
- Restricting ticket/comment deletion to leads (D-36, a known gap).

## Subsequent Slice Plan

Each later phase adds one vertical slice on top of this skeleton without changing its decisions:

- Phase 2: weekly cycles with `UL-n` keys, planned by the lead (`require_lead`), taken by members, over UI + REST + MCP.
- Phase 3: the Friday report and the team dashboard on a `team_query_service` read model.
- Phase 4: one worker container plus a `migrate` one-shot; GitHub webhooks drive ticket status.
- Phase 5: Docs section and `get_conventions` over MCP.
- Phase 6: Telegram notifications through the worker outbox.
