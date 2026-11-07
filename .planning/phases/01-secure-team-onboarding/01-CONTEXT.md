# Phase 1: Secure Team Onboarding - Context

**Gathered:** 2026-11-06 (YOLO mode — no interactive discuss-phase; the orchestrator picked the recommended option at every open question, grounded in `.planning/research/SUMMARY.md` and the codebase)
**Status:** Ready for planning

<domain>
## Phase Boundary

Turn the single-user SkuTickr fork into a tracker the lead (Andrew) can safely invite 8 teammates into:
hardened auth and attachments (SEC-01..06), lead-created accounts with a one-time temporary password and a
server-enforced forced change (ACCT-01..03), exactly two roles with service-level checks shared by UI, REST
and MCP plus a last-lead guard and CLI recovery (ROLE-01..03), and the platform seams: CI, the generated
OpenAPI client with a drift check, `docs/ARCHITECTURE.md`, a de-Skuware'd `CLAUDE.md`, and the first ADR
(PLAT-01..04).

Out of scope here (later phases): `UL-n` keys (Phase 2, KEY-01/02 — despite research SUMMARY listing it
under its P1), cycles, the report/dashboard, the worker container and one-shot `migrate` service (Phase 4 —
migrations keep running in the api container command for now), GitHub/Telegram.

</domain>

<decisions>
## Implementation Decisions

### Roles & the production data (ROLE-01, ROLE-03)
- **D-01:** `users.role` is a non-null text column, values exactly `lead` | `member` (CHECK constraint), default `member`. No permission configurator.
- **D-02:** The migration backfills the lead explicitly: user `andrew` (case-insensitive) becomes `lead`; if no such user exists, the lowest-id active user becomes `lead` (so a fresh/dev DB is never lead-less). Production audit (2026-11-06): the `users` table holds exactly one row, id 1 `andrew`, active; no case duplicates; alembic at `0005`; 0 tickets; 2 API tokens (Andrew's — must keep working).
- **D-03:** Last-lead guard: demoting or deactivating the last *active* lead is refused with a conflict error (409 / ToolError), in the service, not the router.
- **D-04:** Recovery CLI: `python -m src.cli set-role --username <u> --role lead|member` (bypasses the guard only in the "grant lead" direction; it still refuses to remove the last lead).
- **D-05:** Lead-only actions in this phase = user management (create, reset password, deactivate/reactivate, change role). Labels have no management endpoint today (they are free-form ticket fields, `GET /labels` is autocomplete only), so there is nothing to gate yet; cycles arrive in Phase 2. Members keep read access to `GET /users` (assignee pickers need it).

### Authorization seams (ROLE-02)
- **D-06:** Authorization lives inside services: `require_lead(actor)` in a new `services/authz.py` (or `core/authz.py`), raising `ForbiddenError`. MCP bypasses FastAPI dependencies, so router-level `Depends` alone is not acceptable.
- **D-07:** `core/errors.py` defines an `AppError` hierarchy (`NotFoundError`, `ForbiddenError`, `ConflictError`, `ValidationError`/`BadRequestError`, `AuthenticationError`, `PasswordChangeRequiredError`) each carrying a stable machine `code`. Mapped once per adapter: a FastAPI exception handler → `{detail, code}` JSON with the right 4xx; one MCP wrapper → `ToolError(message)` (the module's own `ToolError`, so messages reach the model).
- **D-08:** "Adapters commit, services only flush": services call `flush()`, the REST/MCP/CLI adapter owns `commit()`. Apply it to every service touched in this phase (user/auth/ticket/comment) and record the rule in ARCHITECTURE.md.
- **D-09:** A parametrized test asserts a member gets 403 / ToolError on every lead-only operation through REST *and* MCP.

### Accounts, temp passwords, forced change (ACCT-01..03, SEC-01)
- **D-10:** Lead creates an account (username, display name, role default `member`); the server generates the temporary password with `secrets` (16 chars from an unambiguous alphabet — no `0O1lI`), returns it exactly once in the create/reset response, never logs it, stores only the Argon2 hash. `must_change_password = true`.
- **D-11:** Lead "reset password" = new temp password shown once, `must_change_password = true`, `token_version += 1`, and all of that user's API tokens revoked (a reset implies suspected compromise).
- **D-12:** Self-service change: `POST /auth/change-password {current_password, new_password}` for the caller only; wrong current password → 400/401-class error with code; success clears `must_change_password`, bumps `token_version`, and returns fresh tokens for the current client (so the user who just changed it stays logged in on this device while every other session dies). The old `PATCH /users/{id}` password path is removed or made lead-only-for-others → it must not let anyone change someone else's password.
- **D-13:** Password policy (minimal, no configuration surface): new password ≥ 10 characters, not equal to the username, not equal to the current password.
- **D-14:** While `must_change_password` is true the server allows only `GET /auth/me`, `POST /auth/change-password`, `POST /auth/logout` and `POST /auth/refresh`; everything else (all REST incl. `POST /api-tokens`, every MCP tool) returns 403 with code `password_change_required` / a ToolError saying so. Enforced in the shared auth dependency + the MCP token verifier/actor resolution, not only in React.
- **D-15:** Temp passwords over MCP are forbidden: creating users and resetting passwords are UI/REST-only, because a temp password returned by an MCP tool would pass through a third-party LLM provider. MCP gets lead-only `set_user_active(username, active)` and `set_user_role(username, role)` so ROLE-02's "identical in MCP" is real and tested. (Tool count goes 10 → 12, inside the ~20 budget.)

### Session revocation (SEC-02)
- **D-16:** `users.token_version` (int, default 0). Access and refresh JWTs carry it as a `tv` claim; all three auth entry points (JWT dependency, refresh endpoint, MCP verifier) reject a token whose `tv` ≠ the user's current value or whose user is inactive. Bumped on: self password change, lead reset, deactivation (and role change is NOT a bump — roles are read from the DB on each request).
- **D-17:** API tokens are separate long-lived credentials: deactivation makes them fail via `is_active`; a lead reset revokes them (D-11); a self password change leaves them (the user manages them in Settings). JWTs issued before this phase lack `tv` → treated as `tv=0`... no: treated as invalid, forcing one re-login after deploy (acceptable: one user today).
- **D-18:** `last_used_at` on API tokens is written at most once per 5 minutes (throttle), to keep MCP reads from becoming writes.

### Case-insensitive usernames (SEC-06)
- **D-19:** Keep the username as typed for display; uniqueness by a `lower(username)` unique index; one lookup helper (`get_user_by_username_ci` or similar) used by login, REST, MCP (`_resolve_usernames`, assignee filters) and CLI. The migration first checks for case duplicates and aborts with a readable message naming them (prod has none). Usernames are trimmed; allowed charset `[A-Za-z0-9._-]`, 2–32 chars, for new accounts.

### Attachments (SEC-03)
- **D-20:** Detect type from magic bytes at upload (stdlib-only sniffing; no python-magic system dep). The stored `content_type` is the sniffed one, never the client's claim.
- **D-21:** Inline only for an allowlist: `image/png`, `image/jpeg`, `image/gif`, `image/webp`. Everything else — explicitly including SVG, HTML, XML, PDF — is served `Content-Disposition: attachment` (with a safe RFC 6266 filename) and `Content-Type: application/octet-stream` when not allowlisted. Every attachment response sets `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox; default-src 'none'; img-src 'self'` (or stricter). Old rows are re-sniffed at read time, so no data migration is needed.
- **D-22:** The UI builds image previews/blob URLs only from the server's sanitised type.

### Content-Security-Policy (SEC-04)
- **D-23:** The SPA CSP is set in `ui/nginx.conf`. Baseline: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'` — the exact list is the research question below. `style-src 'unsafe-inline'` is accepted (AntD CSS-in-JS); inline/injected scripts are not.
- **D-24:** Rollout inside this phase: ship `Content-Security-Policy-Report-Only` with a `report-uri` to a tiny `POST /api/v1/csp-report` endpoint that logs (rate-limited, no auth, body size-capped); exercise the app in production; when there are no violations from the app's own flows, switch the header to the enforced `Content-Security-Policy` in a follow-up commit and deploy. Phase verification requires the enforced header in production.
- **D-25:** Also on the SPA: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY` (if not already set by the edge — don't duplicate conflicting values).

### Unsafe production defaults (SEC-05)
- **D-26:** New setting `ENVIRONMENT` (`development` default). `deploy/compose.yml` sets `ENVIRONMENT: production` in the api `environment:` block (the box's env file is never rewritten after the first deploy, so the marker must live in the repo compose file). In production the API refuses to start when `JWT_SECRET` is the default value or shorter than 32 chars; the `seed` CLI command refuses to run. (The prod secret was generated on the box and is long — verify by length check without printing it.)

### SQLite seams (foundation, verified later by PLAT-05)
- **D-27:** On connect: `busy_timeout=5000`, `synchronous=NORMAL` (keep WAL + foreign_keys). Writes use `BEGIN IMMEDIATE` (SQLAlchemy `isolation_level=None`-style autocommit at the driver + a `begin` event that emits `BEGIN IMMEDIATE`) — exact aiosqlite/Alembic/FTS5-trigger wiring is the second research question. Alembic must keep working (its own transaction handling) and the FTS5 triggers on `tickets`/`comments` must survive.
- **D-28:** `UTCDateTime` TypeDecorator (always tz-aware UTC in, aware UTC out) for new/changed columns; adopt on existing models only where it's a no-risk swap.
- **D-29:** Never use Alembic `batch_alter_table` on `tickets` or `comments` (drops FTS5 triggers). Adding columns to `users` via plain `op.add_column` is fine.

### Code layout seams (PLAT-04)
- **D-30:** Keep the layer-first backend layout (`models/ schemas/ services/ api/v1/`) and record the deviation from the pattern library's module-first layout as `docs/adr/0001-layer-first-backend-layout.md`. Other deviations found while working (e.g. `@rtk-query/codegen-openapi` instead of the pattern library's orval note) get their own ADRs.
- **D-31:** Split `mcp_server.py` into an `mcp/` package (server/auth/tools by area) and extract `comment_service` and `search_service` from routers, only as far as it's needed for this phase's seams (keep behaviour identical; existing MCP tests must pass unchanged in intent). Check whether @mention parsing exists while extracting `comment_service` and note the answer in the SUMMARY.

### CI, codegen, docs (PLAT-01..03)
- **D-32:** GitHub Actions `.github/workflows/ci.yml` on push + PR: `api` job (ruff, migrations upgrade-from-empty + single head + `alembic check`, pytest), `ui` job (eslint with a new flat config, `tsc -b`, vitest, `vite build`), `contract` job (export the OpenAPI schema from the app, regenerate the client, `git diff --exit-code`). Pin a lockfile for the API (`uv.lock` via uv, or a pinned requirements file — pick the one that works with the current pyproject; uv recommended by research). The org is free/private, so checks are advisory but must be green.
- **D-33:** `@rtk-query/codegen-openapi` generates RTK Query endpoints into `ui/src/shared/api/` from a committed `openapi.json`; backend gets `generate_unique_id_function`, `response_model`s and router tags so operation IDs are stable. New endpoints in this phase (users admin, change-password, auth/me) use the generated client; migrating every old hand-written endpoint is not required in this phase.
- **D-34:** `docs/ARCHITECTURE.md`: components, data model, request flows (UI, REST, MCP, webhooks/worker marked "planned, Phase 4"), deploy topology (shared droplet, Cloudflare → Caddy edge → nginx → api). Rewrite `CLAUDE.md` (and `.claude/CLAUDE.md` if it duplicates) to describe this tracker, not Skuware.

### UI
- **D-35:** UI follows `01-UI-SPEC.md` (Users admin page, create-account dialog with one-time temp password, forced change-password screen, role display, Settings change-password). English UI.

### Post-research decisions (YOLO, 2026-11-06, answering 01-RESEARCH.md open questions)
- **D-36:** Ticket deletion by any member stays as-is in this phase (D-05 scope); record it as a known gap in ARCHITECTURE.md / SUMMARY, not a fix.
- **D-37:** The api Dockerfile installs from the committed `uv.lock` in this phase (`uv sync --frozen` or `uv export` → pinned requirements), so CI and production run the same pinned dependency set. Keep the image on Python 3.12.
- **D-38:** Keep the 12 h access-token lifetime; the per-request `token_version` check makes revocation immediate. Record the deviation from the pattern library's 15 min in an ADR.
- **D-39:** Supply-chain: do not install tool releases younger than ~14 days. Pin eslint, typescript-eslint, globals, uv/setup-uv (and any new dev dependency) to the newest version that is at least two weeks old, exact versions, no `latest`. No human checkpoint is needed for this.
- **D-40:** The research-found defects are in scope because they block the phase's own gates: restore the `tickets` FTS triggers lost in migration 0003 (with a reindex of existing rows) and make `alembic check` pass (FTS shadow tables excluded, `attachments.stored_path` index/constraint reconciled) — both in migration 0006 or a sibling 0007.

### Claude's Discretion
- Exact module names/paths for errors/authz/helpers, test file organisation, the temp-password alphabet details, and how much of the old hand-written RTK API is moved to the generated client.
- Whether `.claude/CLAUDE.md` is merged into `CLAUDE.md` or both are rewritten.

</decisions>

<specifics>
## Specific Ideas

- Research flags to answer in RESEARCH.md: (1) the exact CSP source list against the *built* AntD 6 bundle (does the build emit any inline script, `eval`/`new Function`, data:/blob: fonts or workers; does AntD 6 cssinjs need `'unsafe-inline'` only for styles); (2) SQLAlchemy `BEGIN IMMEDIATE` wiring with aiosqlite + Alembic migrations + FTS5 triggers.
- Before the first deploy that runs the username/roles migration, re-run the production `users` audit (done once on 2026-11-06, see D-02).
- Cloudflare ~16 KB throttling from Russian ISPs cannot be measured from here; it is a user action before sending invites.

</specifics>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope & decisions
- `.planning/ROADMAP.md` §Phase 1 — goal, 5 success criteria, suggested 3-plan split, foundation seams
- `.planning/REQUIREMENTS.md` — SEC-01..06, ACCT-01..03, ROLE-01..03, PLAT-01..04
- `.planning/research/SUMMARY.md` — reconciled decisions (authz in services, AppError, token_version, CSP, migrations)
- `.planning/research/PITFALLS.md` — security pitfalls, roles migration, case-dup usernames, CSP vs AntD
- `.planning/research/ARCHITECTURE.md`, `.planning/research/STACK.md` — seams, codegen, CI tooling
- `.planning/codebase/CONCERNS.md` — current security holes (anyone can change anyone's password, inline attachments, default JWT secret, seed in prod)

### Conventions
- `docs/pattern-library/backend-and-infra.md`, `docs/pattern-library/frontend.md` — conventions; deviations need ADRs
- `CLAUDE.md`, `_docs/MIGRATIONS.md`, `_docs/DEPLOYMENT.md`, `_docs/MCP-SETUP.md`

### UI
- `.planning/phases/01-secure-team-onboarding/01-UI-SPEC.md` — UI design contract

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `api/src/core/security.py`: Argon2 hashing, JWT encode/decode (`TokenPayload`), API token generation — extend with `tv`.
- `api/src/core/deps.py`: `_resolve_user` handles both API tokens (`skut_` prefix) and JWTs — the single place to add token_version / must_change_password / throttle checks for REST.
- `api/src/mcp_server.py`: `verify_token` + `_actor(db)` — the MCP auth entry point that must get the same checks.
- `api/src/cli.py`: Typer app with `create-user`, `reset-password`, `seed` — add `set-role`, guard `seed`.
- `api/src/api/v1/users.py` / `auth.py`: current user CRUD and auth routes (PATCH lets anyone change any password today).
- `ui/src/pages/UsersPage`, `SettingsPage`, `LoginPage`, `features/UserForm`, `features/AuthByCredentials`.

### Established Patterns
- Async SQLAlchemy 2.0, SQLite WAL, Alembic migrations `0001..0005`; FTS5 triggers on tickets/comments.
- 42 backend tests pass today (`cd api && .venv/bin/python -m pytest -q`).

### Integration Points
- `deploy/compose.yml` (api command runs `alembic upgrade head`), `ui/nginx.conf` (CSP/security headers), `deploy/scripts/deploy.sh`.

</code_context>

<deferred>
## Deferred Ideas

- Read-only MCP token scopes (v2).
- One-time invite links instead of temp passwords (not needed: the lead hands the temp password over directly).
- Moving every existing hand-written RTK endpoint to the generated client — incremental, later phases.

</deferred>

---

*Phase: 01-secure-team-onboarding*
*Context gathered: 2026-11-06 (YOLO, orchestrator-decided)*
