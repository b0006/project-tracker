# Phase 1: Secure Team Onboarding - Research

**Researched:** 2026-11-06
**Domain:** FastAPI/SQLite auth hardening, RBAC in services, attachment safety, SPA CSP, Alembic/SQLite transactions, CI + OpenAPI codegen
**Confidence:** HIGH. Both flagged questions were answered by prototypes run this session against the real code (scratch copies) and the real built bundle. They were not answered from memory.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Roles & the production data (ROLE-01, ROLE-03)
- **D-01:** `users.role` is a non-null text column, values exactly `lead` | `member` (CHECK constraint), default `member`. No permission configurator.
- **D-02:** The migration backfills the lead explicitly: user `andrew` (case-insensitive) becomes `lead`; if no such user exists, the lowest-id active user becomes `lead` (so a fresh/dev DB is never lead-less). Production audit (2026-11-06): the `users` table holds exactly one row, id 1 `andrew`, active; no case duplicates; alembic at `0005`; 0 tickets; 2 API tokens (Andrew's — must keep working).
- **D-03:** Last-lead guard: demoting or deactivating the last *active* lead is refused with a conflict error (409 / ToolError), in the service, not the router.
- **D-04:** Recovery CLI: `python -m src.cli set-role --username <u> --role lead|member` (bypasses the guard only in the "grant lead" direction; it still refuses to remove the last lead).
- **D-05:** Lead-only actions in this phase = user management (create, reset password, deactivate/reactivate, change role). Labels have no management endpoint today (they are free-form ticket fields, `GET /labels` is autocomplete only), so there is nothing to gate yet; cycles arrive in Phase 2. Members keep read access to `GET /users` (assignee pickers need it).

#### Authorization seams (ROLE-02)
- **D-06:** Authorization lives inside services: `require_lead(actor)` in a new `services/authz.py` (or `core/authz.py`), raising `ForbiddenError`. MCP bypasses FastAPI dependencies, so router-level `Depends` alone is not acceptable.
- **D-07:** `core/errors.py` defines an `AppError` hierarchy (`NotFoundError`, `ForbiddenError`, `ConflictError`, `ValidationError`/`BadRequestError`, `AuthenticationError`, `PasswordChangeRequiredError`) each carrying a stable machine `code`. Mapped once per adapter: a FastAPI exception handler → `{detail, code}` JSON with the right 4xx; one MCP wrapper → `ToolError(message)` (the module's own `ToolError`, so messages reach the model).
- **D-08:** "Adapters commit, services only flush": services call `flush()`, the REST/MCP/CLI adapter owns `commit()`. Apply it to every service touched in this phase (user/auth/ticket/comment) and record the rule in ARCHITECTURE.md.
- **D-09:** A parametrized test asserts a member gets 403 / ToolError on every lead-only operation through REST *and* MCP.

#### Accounts, temp passwords, forced change (ACCT-01..03, SEC-01)
- **D-10:** Lead creates an account (username, display name, role default `member`); the server generates the temporary password with `secrets` (16 chars from an unambiguous alphabet — no `0O1lI`), returns it exactly once in the create/reset response, never logs it, stores only the Argon2 hash. `must_change_password = true`.
- **D-11:** Lead "reset password" = new temp password shown once, `must_change_password = true`, `token_version += 1`, and all of that user's API tokens revoked (a reset implies suspected compromise).
- **D-12:** Self-service change: `POST /auth/change-password {current_password, new_password}` for the caller only; wrong current password → 400/401-class error with code; success clears `must_change_password`, bumps `token_version`, and returns fresh tokens for the current client (so the user who just changed it stays logged in on this device while every other session dies). The old `PATCH /users/{id}` password path is removed or made lead-only-for-others → it must not let anyone change someone else's password.
- **D-13:** Password policy (minimal, no configuration surface): new password ≥ 10 characters, not equal to the username, not equal to the current password.
- **D-14:** While `must_change_password` is true the server allows only `GET /auth/me`, `POST /auth/change-password`, `POST /auth/logout` and `POST /auth/refresh`; everything else (all REST incl. `POST /api-tokens`, every MCP tool) returns 403 with code `password_change_required` / a ToolError saying so. Enforced in the shared auth dependency + the MCP token verifier/actor resolution, not only in React.
- **D-15:** Temp passwords over MCP are forbidden: creating users and resetting passwords are UI/REST-only, because a temp password returned by an MCP tool would pass through a third-party LLM provider. MCP gets lead-only `set_user_active(username, active)` and `set_user_role(username, role)` so ROLE-02's "identical in MCP" is real and tested. (Tool count goes 10 → 12, inside the ~20 budget.)

#### Session revocation (SEC-02)
- **D-16:** `users.token_version` (int, default 0). Access and refresh JWTs carry it as a `tv` claim; all three auth entry points (JWT dependency, refresh endpoint, MCP verifier) reject a token whose `tv` ≠ the user's current value or whose user is inactive. Bumped on: self password change, lead reset, deactivation (and role change is NOT a bump — roles are read from the DB on each request).
- **D-17:** API tokens are separate long-lived credentials: deactivation makes them fail via `is_active`; a lead reset revokes them (D-11); a self password change leaves them (the user manages them in Settings). JWTs issued before this phase lack `tv` → treated as `tv=0`... no: treated as invalid, forcing one re-login after deploy (acceptable: one user today).
- **D-18:** `last_used_at` on API tokens is written at most once per 5 minutes (throttle), to keep MCP reads from becoming writes.

#### Case-insensitive usernames (SEC-06)
- **D-19:** Keep the username as typed for display; uniqueness by a `lower(username)` unique index; one lookup helper (`get_user_by_username_ci` or similar) used by login, REST, MCP (`_resolve_usernames`, assignee filters) and CLI. The migration first checks for case duplicates and aborts with a readable message naming them (prod has none). Usernames are trimmed; allowed charset `[A-Za-z0-9._-]`, 2–32 chars, for new accounts.

#### Attachments (SEC-03)
- **D-20:** Detect type from magic bytes at upload (stdlib-only sniffing; no python-magic system dep). The stored `content_type` is the sniffed one, never the client's claim.
- **D-21:** Inline only for an allowlist: `image/png`, `image/jpeg`, `image/gif`, `image/webp`. Everything else — explicitly including SVG, HTML, XML, PDF — is served `Content-Disposition: attachment` (with a safe RFC 6266 filename) and `Content-Type: application/octet-stream` when not allowlisted. Every attachment response sets `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox; default-src 'none'; img-src 'self'` (or stricter). Old rows are re-sniffed at read time, so no data migration is needed.
- **D-22:** The UI builds image previews/blob URLs only from the server's sanitised type.

#### Content-Security-Policy (SEC-04)
- **D-23:** The SPA CSP is set in `ui/nginx.conf`. Baseline: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'` — the exact list is the research question below. `style-src 'unsafe-inline'` is accepted (AntD CSS-in-JS); inline/injected scripts are not.
- **D-24:** Rollout inside this phase: ship `Content-Security-Policy-Report-Only` with a `report-uri` to a tiny `POST /api/v1/csp-report` endpoint that logs (rate-limited, no auth, body size-capped); exercise the app in production; when there are no violations from the app's own flows, switch the header to the enforced `Content-Security-Policy` in a follow-up commit and deploy. Phase verification requires the enforced header in production.
- **D-25:** Also on the SPA: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY` (if not already set by the edge — don't duplicate conflicting values).

#### Unsafe production defaults (SEC-05)
- **D-26:** New setting `ENVIRONMENT` (`development` default). `deploy/compose.yml` sets `ENVIRONMENT: production` in the api `environment:` block (the box's env file is never rewritten after the first deploy, so the marker must live in the repo compose file). In production the API refuses to start when `JWT_SECRET` is the default value or shorter than 32 chars; the `seed` CLI command refuses to run. (The prod secret was generated on the box and is long — verify by length check without printing it.)

#### SQLite seams (foundation, verified later by PLAT-05)
- **D-27:** On connect: `busy_timeout=5000`, `synchronous=NORMAL` (keep WAL + foreign_keys). Writes use `BEGIN IMMEDIATE` (SQLAlchemy `isolation_level=None`-style autocommit at the driver + a `begin` event that emits `BEGIN IMMEDIATE`) — exact aiosqlite/Alembic/FTS5-trigger wiring is the second research question. Alembic must keep working (its own transaction handling) and the FTS5 triggers on `tickets`/`comments` must survive.
- **D-28:** `UTCDateTime` TypeDecorator (always tz-aware UTC in, aware UTC out) for new/changed columns; adopt on existing models only where it's a no-risk swap.
- **D-29:** Never use Alembic `batch_alter_table` on `tickets` or `comments` (drops FTS5 triggers). Adding columns to `users` via plain `op.add_column` is fine.

#### Code layout seams (PLAT-04)
- **D-30:** Keep the layer-first backend layout (`models/ schemas/ services/ api/v1/`) and record the deviation from the pattern library's module-first layout as `docs/adr/0001-layer-first-backend-layout.md`. Other deviations found while working (e.g. `@rtk-query/codegen-openapi` instead of the pattern library's orval note) get their own ADRs.
- **D-31:** Split `mcp_server.py` into an `mcp/` package (server/auth/tools by area) and extract `comment_service` and `search_service` from routers, only as far as it's needed for this phase's seams (keep behaviour identical; existing MCP tests must pass unchanged in intent). Check whether @mention parsing exists while extracting `comment_service` and note the answer in the SUMMARY.

#### CI, codegen, docs (PLAT-01..03)
- **D-32:** GitHub Actions `.github/workflows/ci.yml` on push + PR: `api` job (ruff, migrations upgrade-from-empty + single head + `alembic check`, pytest), `ui` job (eslint with a new flat config, `tsc -b`, vitest, `vite build`), `contract` job (export the OpenAPI schema from the app, regenerate the client, `git diff --exit-code`). Pin a lockfile for the API (`uv.lock` via uv, or a pinned requirements file — pick the one that works with the current pyproject; uv recommended by research). The org is free/private, so checks are advisory but must be green.
- **D-33:** `@rtk-query/codegen-openapi` generates RTK Query endpoints into `ui/src/shared/api/` from a committed `openapi.json`; backend gets `generate_unique_id_function`, `response_model`s and router tags so operation IDs are stable. New endpoints in this phase (users admin, change-password, auth/me) use the generated client; migrating every old hand-written endpoint is not required in this phase.
- **D-34:** `docs/ARCHITECTURE.md`: components, data model, request flows (UI, REST, MCP, webhooks/worker marked "planned, Phase 4"), deploy topology (shared droplet, Cloudflare → Caddy edge → nginx → api). Rewrite `CLAUDE.md` (and `.claude/CLAUDE.md` if it duplicates) to describe this tracker, not Skuware.

#### UI
- **D-35:** UI follows `01-UI-SPEC.md` (Users admin page, create-account dialog with one-time temp password, forced change-password screen, role display, Settings change-password). English UI.

### Claude's Discretion
- Exact module names/paths for errors/authz/helpers, test file organisation, the temp-password alphabet details, and how much of the old hand-written RTK API is moved to the generated client.
- Whether `.claude/CLAUDE.md` is merged into `CLAUDE.md` or both are rewritten.

### Deferred Ideas (OUT OF SCOPE)
- Read-only MCP token scopes (v2).
- One-time invite links instead of temp passwords (not needed: the lead hands the temp password over directly).
- Moving every existing hand-written RTK endpoint to the generated client — incremental, later phases.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SEC-01 | Only your own password, with the current one; only a lead resets others | §Auth code paths (every password write site); `PATCH /users/{id}` password path removed; change-password pattern; error codes in UI-SPEC |
| SEC-02 | Password change, reset and deactivation kill sessions (access + refresh) | `tv` claim design, three entry points listed; old JWTs without `tv` rejected; Pitfall "token_version not checked on refresh" |
| SEC-03 | Content-sniffed attachments, allowlisted inline, nosniff + sandbox CSP | Magic-byte table, `safe_mime()` at read time, RFC 6266 header builder, verified Starlette `setdefault` behaviour, UI blob gating |
| SEC-04 | SPA CSP blocks injected scripts, report-only then enforced | **Flag 1 answered:** probe of the built bundle in headless Chrome; exact header; report endpoint; nginx placement |
| SEC-05 | No default JWT secret in prod; seed refuses in prod | `ENVIRONMENT` + Settings validator; compose `environment:`; export/CI still work in `development` |
| SEC-06 | Case-insensitive unique usernames, case-insensitive lookups | Migration 0006 prototype (dup-abort, `lower(username)` index, verified); list of every lookup site; one helper |
| ACCT-01 | Lead creates account, temp password shown once | `secrets`-based generator; create response schema; MCP excluded (D-15) |
| ACCT-02 | Forced change enforced server-side (UI, REST, API-token creation, MCP) | Two-dependency design (`get_current_user` blocks, `get_current_user_allow_pending` for 4 routes); MCP `_actor` check |
| ACCT-03 | Lead resets password, deactivates/reactivates | Reset bumps `tv` + revokes tokens; deactivation bumps `tv`; last-lead guard |
| ROLE-01 | Exactly two roles | Column-level CHECK on `role` (verified that SQLite enforces it); model `CheckConstraint` |
| ROLE-02 | Identical checks in UI, REST, MCP | `require_lead` in services; one MCP adapter decorator (verified that it keeps the tool schema and the message); D-09 parametrized test |
| ROLE-03 | Last-lead guard + CLI recovery | Guard in the service, serialized by `BEGIN IMMEDIATE` (no race); `cli set-role` |
| PLAT-01 | CI: lint, types, tests, build, migration checks | Workflow skeleton; **`alembic check` fails today** (two causes, both fixed in a prototype); ruff baseline needed (201 findings today); ESLint config prototype (0 errors) |
| PLAT-02 | Generated client + drift check | Codegen config **run this session**; three prerequisites found (`HTTPBearer`, path-prefix strip, endpoint-name collisions) |
| PLAT-03 | `docs/ARCHITECTURE.md` | Components, flows and topology listed in §Architecture; the rules to record |
| PLAT-04 | Pattern library followed, deviations as ADRs | ADR list (layout, ADR location, error envelope, refresh/token_version, create_all tests, migrations in api CMD, codegen tool) |
</phase_requirements>

## Summary

Both research flags are answered with evidence from this session.

**CSP (flag 1).** The production build of the current UI (`VITE_API_BASE_URL=""`) emits one `<script type="module" src="/assets/index-*.js">` and one stylesheet link. It has no inline script, and the bundle has zero `eval(`, `new Function`, `Function(`, Worker, `blob:`, `data:`, `@font-face` or `url(` occurrences. A headless-Chrome probe sent three Report-Only policies at once across all 12 routes, with a real API, a logged-in session and a ticket holding a PNG and an SVG attachment. The probe showed:
- the proposed policy produced **zero** violations;
- dropping `'unsafe-inline'` from `style-src` produced `style-src-elem` violations on every page (AntD cssinjs injects 22–76 `<style>` tags per page);
- dropping `blob:` from `img-src` produced a violation on the ticket page (the authed image preview);
- dropping `data:` from `img-src` and `font-src` produced nothing.

The recommended enforced header is therefore D-23 minus the two unused `data:` sources. A per-request nonce is not worth it: nginx serves a static SPA, and AntD's `csp.nonce` covers only AntD/icons styles.

**SQLite transactions (flag 2).** A prototype ran on SQLAlchemy 2.0.57 + aiosqlite 0.22.1 + SQLite 3.54.1 with 5 concurrent read-then-write transactions across 2 engines:
- the current legacy driver mode **silently loses updates** (final count 1 of 5);
- a SQLAlchemy-emitted deferred `BEGIN` fails 4 of 5 with an immediate "database is locked", ignoring `busy_timeout`;
- `BEGIN IMMEDIATE` serializes all 5 correctly (count 5), and `busy_timeout` is honoured (a 1000 ms timeout failed at 1.06 s).

The aiosqlite connect-event object exposes an `isolation_level` setter that SQLAlchemy itself routes to the worker thread. The full 42-test suite passes with the change under `StaticPool` + shared-cache memory. FTS triggers fire inside the transaction and roll back with it. Alembic uses its **own** sync pysqlite engine, so it needs its own hooks to get transactional DDL. With them, a failing migration rolls back completely (prototype: version stays `0005` and no column is added).

**Two pre-existing defects the planner must absorb:**
1. **The `tickets` FTS5 triggers do not exist in any migrated database.** Migration 0003's `batch_alter_table("tickets")` dropped them. An upgrade from empty leaves only `comments_ai/ad/au`, which means production ticket search never indexes new tickets. Tests hide this because they build the schema with `create_all` + their own trigger DDL. Migration 0006 must recreate the triggers and `rebuild` the index (prototype verified).
2. **`alembic check` fails today**, because of the FTS shadow tables and an `attachments.stored_path` unique-index/constraint mismatch. Both are fixed in a prototype (an `include_object` filter plus `index=True` on the model).

**Primary recommendation:** Land the seams first as Wave 0:
- the ruff/format baseline;
- `AppError` and `require_lead`;
- `HTTPBearer`;
- the `BEGIN IMMEDIATE` engine;
- the transactional Alembic env;
- migration 0006, including the FTS trigger repair.

Then build accounts/roles and the UI on top. Ship the CSP as Report-Only with a `report-uri` in the same deploy as the attachment fix, and flip it to enforced in a follow-up commit.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Password policy, temp-password generation, token_version bump | API / Backend (`services/user_service.py`, `core/security.py`) | — | Must be identical for REST and CLI. MCP is barred from temp passwords (D-15) |
| Authorization (`require_lead`, last-lead guard) | API / Backend services | Browser (hide/disable only) | MCP bypasses FastAPI deps (D-06). The UI gating is cosmetic |
| Forced password change gate | API (auth dependency + MCP `_actor`) | Browser (redirect to `/change-password`) | Server-side enforcement (D-14). The UI only routes |
| Session revocation (`tv`) | API (`deps.py`, `/auth/refresh`, MCP verifier) | Database (`users.token_version`) | Stateless JWTs plus one DB integer |
| Case-insensitive uniqueness | Database (`lower(username)` unique index) | API helper | The index is the race-free guarantee; the helper is for lookups |
| Attachment type detection and serving headers | API (`attachment_service`, attachments router) | Browser (blob type from server field) | The server decides what renders inline |
| SPA CSP + security headers | CDN/Static (nginx in the UI image) | API (`/api/v1/csp-report` sink) | Static SPA; there is no SSR to mint nonces |
| Transaction mode / busy handling | Database driver config (`core/db.py`, `alembic/env.py`) | — | One place, all adapters |
| OpenAPI contract + client | API (export) → Browser (generated RTK endpoints) | CI (drift) | The FastAPI schema is the source of truth |

## Project Constraints (from CLAUDE.md)

These come from `./CLAUDE.md` (Skuware-era, being rewritten in this phase) and the project's `.claude/CLAUDE.md`. They carry locked-decision weight unless this phase explicitly changes them.
- The FSD import direction in `ui/` is `app → pages → widgets → features → entities → shared`, never reversed. Every slice exports via `index.ts`, with no deep imports across slices.
- Every ticket mutation goes through `ticket_service` / `log_event(...)`. Never write `ActivityEvent` rows by hand.
- Attachment files are stored by UUID. The original name is only metadata for the download header.
- There is no self-signup. **This phase changes "created by any existing user" to "created by a lead"**, and the CLAUDE.md rewrite must say so.
- "No public access: all routes except `/health`, `/auth/login`, `/auth/refresh` require auth." **This phase adds `POST /api/v1/csp-report` as a public exception**, and the rewrite must list it.
- Migrations are deploy-safe and data-preserving (`_docs/MIGRATIONS.md`): backfill before dropping.
- Never log request bodies, tokens or password values. Never log a raw `skut_` token. This also covers temp passwords (D-10) and CSP report bodies (log only selected, truncated fields).
- MCP tools raise the module's own `ToolError`, or the model sees only "Error executing tool". `main.py`'s lifespan must keep entering `mcp.session_manager.run()`.
- Global user instruction: use Context7 for library docs (done for AntD and RTK codegen; SQLAlchemy docs were read from the installed package source, which is the same text).

## Standard Stack

### Core (already installed — versions read from `api/.venv` and `ui/node_modules` this session)
| Library | Version | Purpose | Note |
|---------|---------|---------|------|
| SQLAlchemy (asyncio) | 2.0.57 | ORM, engine events | `<2.1` cap stays. The `begin`/`connect` event recipe is documented in the installed `dialects/sqlite/base.py` [VERIFIED: installed source] |
| aiosqlite | 0.22.1 | async driver | Connect-event object is `AsyncAdapt_aiosqlite_connection`, which has an `isolation_level` setter [VERIFIED: installed `sqlalchemy/dialects/sqlite/aiosqlite.py:295-317`] |
| Alembic | 1.20.1 | migrations | SQLiteImpl reports "non-transactional DDL" unless `transactional_ddl=True` [VERIFIED: run output] |
| FastAPI | 0.162.0 | REST | Uses `_IncludedRouter` (lazy). App-level `generate_unique_id_function` still applies to included routers [VERIFIED: export prototype] |
| mcp | 2.3.0 | MCP server | `MCPServer`, `ToolError` from `mcp.server.mcpserver.exceptions` [VERIFIED: `api/src/mcp_server.py:26-27`] |
| PyJWT 2.15.1, argon2-cffi 25.1.0 | — | tokens, hashing | unchanged |
| antd | 6.3.6 | UI | `ConfigProvider csp={{ nonce }}` exists [CITED: Context7 /ant-design/ant-design/6.5.0 config-provider docs] |
| Python (CI/Docker) | 3.12 | runtime | Local venv is 3.13. Suite verified on 3.12 via `uv sync` [VERIFIED] |

### New dev tooling
| Package | Version | Purpose | Evidence |
|---------|---------|---------|----------|
| uv | 0.13.7 | `api/uv.lock`, CI installs | `uv lock` resolved 70 packages. Project is `source = { virtual = "." }` because pyproject has no `[build-system]`. `uv sync --locked --extra dev --python 3.12` + pytest: 42 passed [VERIFIED: scratch run] |
| @rtk-query/codegen-openapi | 2.2.0 | generated RTK endpoints | Ran against the exported schema this session [VERIFIED: npm + Context7 /reduxjs/redux-toolkit] |
| eslint | ^10.8 (10.14.0 tested) | UI lint | Pattern library pins `^10.8` (frontend.md:52). Flat config prototype: 0 errors, 1 warning on current code [VERIFIED: scratch run] |
| @eslint/js | ^10.0.1 | recommended rules | peer `eslint ^10` [VERIFIED: npm view] |
| typescript-eslint | ^8.72 | TS rules | peer `eslint ^8.57 \|\| ^9 \|\| ^10`, `typescript <6.1` [VERIFIED: npm view] |
| eslint-plugin-react-hooks | ^7.1 | hooks rules | peer includes `^10` [VERIFIED] |
| eslint-plugin-react-refresh | ^0.5.7 | Vite HMR rule | peer `^9 \|\| ^10` [VERIFIED] |
| globals | ^16.5 | browser globals | 17.x is "too-new" (published 2026-11-01). Pin ^16 |

**Not added:** `esbuild-runner`. The codegen CLI loads a `.ts` config only when `esbuild-runner` or `ts-node` is installed. The CLI source does `e.resolve("esbuild-runner")… "Encountered a TypeScript configfile, but neither esbuild-runner nor ts-node are installed."` [VERIFIED: `node_modules/@rtk-query/codegen-openapi/lib/bin/cli.mjs`]. Use **`openapi-config.mjs`** with a JSDoc type instead. No extra dependency is needed, and the CLI regex accepts `.mjs`.

**Not added:** python-magic, puremagic, or any CSP/helmet library. Stdlib suffices.

**Deferred to the planner's choice (ADR):** `eslint-plugin-boundaries` + `steiger` (pattern library frontend.md:29). Adding the FSD boundary rules now means fixing any existing violations first. The recommendation is to add `boundaries` later, or advisory-only, and to record that in the CI ADR. Pattern library frontend.md:236 also warns that steiger sees 0 files in iCloud Drive, and this repo lives in iCloud.

**Installation:**
```bash
# api (uv is not installed on this Mac; install it with pipx or brew; both exist: /opt/homebrew/bin/pipx, brew)
pipx install uv==0.13.7      # or: brew install uv
cd api && uv lock             # commit api/uv.lock
# ui
cd ui && npm i -D eslint@^10.8.0 @eslint/js@^10.0.1 typescript-eslint@^8.72.0 \
  eslint-plugin-react-hooks@^7.1.0 eslint-plugin-react-refresh@^0.5.7 globals@^16.5.0 \
  @rtk-query/codegen-openapi@2.2.0
```

## Package Legitimacy Audit

| Package | Registry | Age (latest publish) | Downloads/wk | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| @rtk-query/codegen-openapi | npm | 2025-12-08 | 316k | github.com/reduxjs/redux-toolkit | OK | Approved |
| @eslint/js | npm | 2026-02-06 | 178M | github.com/eslint/eslint | OK | Approved |
| eslint-plugin-react-hooks | npm | 2026-04-17 | 117M | (facebook/react) | OK | Approved |
| eslint-plugin-react-refresh | npm | 2026-09-14 | 30M | (ArnaudBarre) | OK | Approved |
| eslint | npm | 2026-10-30 (10.14.0) | 204M | github.com/eslint/eslint | SUS (`too-new`: latest release is 7 days old) | Approved with pin. The flag concerns release recency, not the package. Pin `^10.8` with the lockfile. Planner adds a `checkpoint:human-verify` before install per protocol |
| typescript-eslint | npm | 2026-10-26 | 114M | github.com/typescript-eslint | SUS (`too-new` latest) | Same as eslint |
| globals | npm | 2026-11-01 (17.x) | 318M | github.com/sindresorhus/globals | SUS (`too-new` latest) | Pin `^16.5` (16.5.0 tested) |
| uv | PyPI | 2026-11-03 (0.13.7) | n/a | astral-sh/uv | SUS (`too-new` latest) | Approved with exact pin `0.13.7` in CI (`setup-uv` `version:`). Same recency caveat |
| esbuild-runner | npm | 2022-10-14 | 191k | — | OK | **Not used** (`.mjs` config instead) |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** eslint, typescript-eslint, globals, uv. Every flag is the "too-new latest version" heuristic on mainstream packages. The planner inserts one `checkpoint:human-verify` before the tooling install task. Python dependencies are unchanged, apart from adding the lock.

## Architecture Patterns

### System Architecture Diagram

```
Browser (SPA, CSP-guarded) ──fetch Bearer──┐        AI client ──Bearer skut_ / /mcp/t/<tok>/──┐
   │ refresh cookie (httpOnly) ────────────┤                                                  │
   ▼                                       ▼                                                  ▼
Cloudflare → Caddy edge (ulbi.caddy) → nginx (ui image: CSP, nosniff, XFO, Referrer) ── /api/ ──► FastAPI
                                                   └── /mcp ───────────────────────────────────► MCP sub-app
FastAPI adapters                                       MCP adapters
  get_current_user (HTTPBearer)                          ApiTokenVerifier.verify_token (token, is_active, throttle)
   ├─ API token: hash→row→user.is_active                 _actor(): user active? must_change_password? → ToolError
   └─ JWT: decode→typ→tv==user.token_version             @mcp_adapter: AppError → ToolError(message+code)
   └─ must_change_password? → 403 password_change_required (except me/change-password/logout/refresh)
          │                                                    │
          ▼                                                    ▼
      services (flush only): user_service / auth_service / authz.require_lead / ticket_service / comment_service
          │        raise AppError(code)  ──► REST handler → {detail, code} + 4xx ; MCP → ToolError
          ▼
      AsyncSession ──► engine (aiosqlite, isolation_level=None, BEGIN IMMEDIATE, busy_timeout=5000, WAL, NORMAL)
          │                      adapters own commit() ; FileResponse routes end the txn before returning
          ▼
      SQLite file (/data/tracker.db) + FTS5 triggers (tickets_* restored by 0006, comments_*)
Alembic (own pysqlite engine, isolation_level=None + BEGIN IMMEDIATE, transactional_ddl, per-migration txn)
CI: export_openapi → api/openapi.json → codegen (ui/src/shared/api/generated/) → git diff --exit-code
```

### Recommended Project Structure (additions only)
```
api/src/
├── core/errors.py          # AppError hierarchy + codes (D-07)
├── core/types.py           # UTCDateTime (D-28)
├── core/db.py              # + isolation_level=None, BEGIN IMMEDIATE, busy_timeout, synchronous
├── services/authz.py       # require_lead(actor), is_lead(actor)
├── services/user_service.py# create/reset/deactivate/reactivate/set_role/change_password, last-lead guard, get_user_by_username_ci
├── services/comment_service.py, services/search_service.py   # extracted (D-31)
├── api/v1/csp_report.py    # public, rate-limited, size-capped, include_in_schema=False
├── export_openapi.py       # python -m src.export_openapi ../api/openapi.json (strips /api/v1, sets servers)
└── mcp_server/             # PACKAGE replacing mcp_server.py (see Pitfall 7 for why not `src/mcp/`)
    ├── __init__.py         # re-exports mcp, build_mcp_app, ToolError and every tool fn (tests call m.whoami())
    ├── server.py  auth.py  serializers.py
    └── tools/{tickets.py,users.py}
api/openapi.json            # committed, generated
api/uv.lock                 # committed
ui/eslint.config.js  ui/openapi-config.mjs  ui/src/shared/api/generated/trackerApi.ts
.github/workflows/ci.yml   docs/ARCHITECTURE.md   docs/adr/0001-layer-first-backend-layout.md …
```

### Pattern 1: SQLite `BEGIN IMMEDIATE` wiring (app engine), verified

```python
# api/src/core/db.py: verified this session (42/42 tests pass; concurrency prototype correct)
engine = create_async_engine(
    settings.database_url, echo=False,
    poolclass=StaticPool if ":memory:" in settings.database_url else None,
    connect_args={"check_same_thread": False},
)

@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    # dbapi_connection is SQLAlchemy's AsyncAdapt_aiosqlite_connection; its isolation_level
    # setter hops onto aiosqlite's worker thread. None = the driver never emits BEGIN itself.
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()

@event.listens_for(engine.sync_engine, "begin")
def _begin_immediate(conn):
    conn.exec_driver_sql("BEGIN IMMEDIATE")   # take the write lock up front; waits busy_timeout
```
Source: the SQLAlchemy recipe "Using SQLAlchemy to emit BEGIN in lieu of SQLite's transaction control … When using the asyncio variant `aiosqlite`, refer to `engine.sync_engine`" [VERIFIED: installed `sqlalchemy/dialects/sqlite/base.py` §sqlite_enabling_transactions]. The `connect_args={"autocommit": False}` alternative emits a plain deferred BEGIN and cannot do IMMEDIATE, so it is not used.

Observed prototype output (`concurrency.py`: 5 writers, read → sleep 0.2 s → write, 2 engines):
```
[legacy   ] -> final n=1 (expected 5); all 'ok'                        # lost updates, silent
[deferred ] -> final n=1; 4x 'OperationalError: database is locked' at 0.21s   # busy_timeout ignored on upgrade
[immediate] -> final n=5; all 'ok', waits 0.21..1.08s                  # correct, serialized
[immediate] writers=2 hold=2.0s busy=1000ms -> one 'database is locked' at 1.06s  # busy_timeout honoured
```
`PRAGMA` readback through the app engine: `journal_mode wal busy_timeout 5000 synchronous 1 (1=NORMAL)`.

### Pattern 2: Transactional Alembic env + `alembic check` that passes, verified
```python
# api/alembic/env.py (diff vs today). Alembic builds its OWN sync pysqlite engine
# (engine_from_config, env.py:42); the app engine's hooks do not apply here.
from sqlalchemy import engine_from_config, event, pool

def _include_object(obj, name, type_, reflected, compare_to):
    # FTS5 virtual tables + shadow tables (tickets_fts, tickets_fts_data, …) are not in metadata.
    if type_ == "table" and name and (name.endswith("_fts") or "_fts_" in name):
        return False
    return True

def run_migrations_online() -> None:
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}),
                                     prefix="sqlalchemy.", poolclass=pool.NullPool)

    @event.listens_for(connectable, "connect")
    def _no_driver_begin(dbapi_connection, _rec):
        dbapi_connection.isolation_level = None
        dbapi_connection.execute("PRAGMA busy_timeout=5000")   # NOT foreign_keys (batch rebuilds need FKs off)

    @event.listens_for(connectable, "begin")
    def _begin(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=True, transactional_ddl=True,
                          transaction_per_migration=True, include_object=_include_object)
        with context.begin_transaction():
            context.run_migrations()
```
Also set `stored_path: … unique=True, index=True` on `models/attachment.py:25`. The 0002 migration created a unique **index** `ix_attachments_stored_path`, while the model declares a unique **constraint**. That mismatch is the second `alembic check` failure.

Observed:
- **Today:** `alembic check` → `FAILED: New upgrade operations detected: [('remove_table', … 'comments_fts' …), …, ('remove_index', Index('ix_attachments_stored_path' …)), ('add_constraint', UniqueConstraint(… 'stored_path' …))]`.
- **With the two fixes:** `No new upgrade operations detected.`
- **Failing-migration test:** a 0006 that runs `add_column` + `UPDATE` and then raises left `alembic_version = 0005` and no `role` column. Log line: `Will assume transactional DDL.`
- **Upgrade from empty** through 0001→0005 (including 0003's batch rebuilds) succeeded under transactional DDL.

### Pattern 3: Migration 0006, prototype that upgrades, checks, downgrades and aborts on duplicates

```python
# api/alembic/versions/0006_roles_and_account_security.py (prototype, all paths exercised this session)
def upgrade() -> None:
    conn = op.get_bind()
    dups = conn.execute(sa.text(
        "SELECT group_concat(username, ', ') FROM users "
        "GROUP BY lower(trim(username)) HAVING count(*) > 1")).scalars().all()
    if dups:   # BEFORE any DDL; with transactional DDL nothing is left behind anyway
        raise RuntimeError("0006 aborted: usernames that differ only by case/whitespace must be "
                           "merged or renamed first: " + "; ".join(dups))
    # Raw SQL so the CHECK is COLUMN-level: SQLite's DROP COLUMN refuses columns named in a
    # table-level CHECK, so this keeps downgrade() working.
    op.execute("ALTER TABLE users ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'member' "
               "CONSTRAINT ck_users_role CHECK (role IN ('lead', 'member'))")
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False,
                                     server_default=sa.false()))
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE users SET role = 'lead' WHERE id = COALESCE("
               " (SELECT id FROM users WHERE lower(username) = 'andrew' AND is_active = 1 ORDER BY id LIMIT 1),"
               " (SELECT min(id) FROM users WHERE is_active = 1))")
    op.drop_index("ix_users_username", table_name="users")
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)
    for ddl in _TICKET_TRIGGERS:          # same 3 statements as 0002, with IF NOT EXISTS
        op.execute(ddl)
    op.execute("INSERT INTO tickets_fts(tickets_fts) VALUES ('rebuild')")

def downgrade() -> None:   # keep the triggers: they were meant to exist since 0002
    op.drop_index("uq_users_username_lower", table_name="users")
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.drop_column("users", "token_version")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "role")
```
Model side (`models/user.py`): drop `unique=True, index=True` from `username`, and add the three mapped columns plus:
```python
__table_args__ = (
    CheckConstraint("role IN ('lead', 'member')", name="ck_users_role"),
    Index("uq_users_username_lower", text("lower(username)"), unique=True),
)
```
Observed:
- `andrew` → `lead`, `zed` → `member`.
- Inserting `ANDREW` fails with `UNIQUE constraint failed: index 'uq_users_username_lower'`.
- `role='admin'` fails with `CHECK constraint failed: ck_users_role`.
- `downgrade -1` restores `ix_users_username`, and re-upgrade works.
- With `Andrey` + `andrey` present, the upgrade raises the readable error and the version stays `0005`.
- `alembic check` passes but warns `autogenerate skipping metadata-specified expression-based index 'uq_users_username_lower'; dialect 'sqlite' … can't reflect these`. That is a warning, not a failure, so **add a migration test that asserts the index exists in `sqlite_master`**.
- After 0006, `tickets_ai/ad/au` exist and a newly inserted ticket is found by `MATCH`.

### Pattern 4: Auth dependency with `tv` + forced-change gate
```python
# core/deps.py: HTTPBearer instead of Header(None, alias="Authorization") (deps.py:61).
# Verified: removes the `authorization` header param from OpenAPI (it otherwise breaks codegen typecheck)
_bearer = HTTPBearer(auto_error=False)

async def _authenticate(db, creds) -> User:            # API token OR JWT; inactive/revoked/tv-mismatch → AuthenticationError(code)
    ...
    payload = decode_token(raw)                          # require "tv" claim; missing → invalid (D-17)
    if user.token_version != payload.tv: raise AuthenticationError("session_revoked")
    if not user.is_active:               raise AuthenticationError("account_deactivated")

async def get_current_user_allow_pending(creds=Depends(_bearer), db=Depends(get_db)) -> User:
    return await _authenticate(db, creds)               # used ONLY by GET /auth/me, POST /auth/change-password

async def get_current_user(user: User = Depends(get_current_user_allow_pending)) -> User:
    if user.must_change_password:
        raise PasswordChangeRequiredError()             # 403 code=password_change_required
    return user                                          # default for every other router (safe by default)
```
`/auth/logout` and `/auth/refresh` take no user dependency today, so they keep working (D-14). `/auth/refresh` must perform the same `tv` + `is_active` check on the refresh JWT. The UI-SPEC wants the 401 to carry `session_revoked` / `account_deactivated`.

### Pattern 5: MCP adapter. Errors keep the tool schema and reach the model (verified)
```python
def mcp_adapter(fn):                     # one wrapper for every tool
    @functools.wraps(fn)
    async def inner(*a, **kw):
        try:
            return await fn(*a, **kw)
        except AppError as e:
            raise ToolError(f"{e.message} (code: {e.code})") from e
    return inner

@mcp.tool()
@mcp_adapter
async def set_user_role(username: str, role: str) -> dict: ...
```
Observed: `list_tools()` still reports `required: ['username', 'role']` and the docstring. `call_tool` raises `ToolError: Error executing tool set_user_role: Only a lead can change roles. (code: forbidden)`. `_actor()` raises `ToolError("Password change required: sign in to the web UI and set your own password first.")` when `must_change_password` is set, and `ApiTokenVerifier.verify_token` keeps returning `None` for revoked tokens and inactive users. `last_used_at` is updated only if `None` or older than 5 min; this needs `UTCDateTime` on `api_tokens.last_used_at` (see Pitfall 5).

### Pattern 6: Attachments, sniff at upload and re-sniff at read
```python
_SIGS = [(b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
         (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif")]
INLINE_ALLOWLIST = {"image/png", "image/jpeg", "image/gif", "image/webp"}

def sniff_mime(head: bytes) -> str:          # head = first 16+ bytes
    for sig, mime in _SIGS:
        if head.startswith(sig): return mime
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP": return "image/webp"
    return "application/octet-stream"        # SVG/HTML/XML/PDF/anything else → download

def safe_mime(a: Attachment) -> str:         # old rows: client-claimed mime_type; never trust it
    with open(a.stored_path, "rb") as f: return sniff_mime(f.read(16))

def content_disposition(kind: str, filename: str) -> str:   # RFC 6266 + RFC 5987
    fallback = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "") or "file"
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{urllib.parse.quote(filename, safe='')}"

# download route:
mime = safe_mime(a); inline = mime in INLINE_ALLOWLIST
headers = {"Content-Disposition": content_disposition("inline" if inline else "attachment", a.filename),
           "X-Content-Type-Options": "nosniff",
           "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'",
           "Cache-Control": "private, no-store"}
await db.rollback()                          # END THE TXN before streaming (Pitfall 3)
return FileResponse(path, media_type=mime if inline else "application/octet-stream", headers=headers)
```
Starlette's `FileResponse` sets content-disposition with `self.headers.setdefault("content-disposition", …)`, so a passed header wins [VERIFIED: installed `starlette/responses.py:314-331`]. `AttachmentResponse.mime_type` in list responses must also be `safe_mime(a)`, because the UI's `AuthedImage` branch keys on `a.mime_type.startswith('image/')` [VERIFIED: `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx`]. With D-22 the UI checks the allowlist and builds the blob with `new Blob([buf], { type: safeType })`. The UI should also revoke object URLs, which it never does today (CONCERNS.md).

Current state, observed: uploading `x.svg` (containing `<script>`) with the client type `image/svg+xml` is stored as-is and served with `content-type: image/svg+xml`, `content-disposition: attachment; filename="x.svg"`, no `nosniff` and no CSP.

### Anti-Patterns to Avoid
- **Router-level `Depends(require_lead)` only.** MCP never runs it (D-06).
- **Deferred `BEGIN` plus read-then-write.** It returns immediate `database is locked` with no retry (prototype).
- **Opening a second `SessionLocal()` while the first holds a transaction in the same task.** It self-deadlocks for `busy_timeout`, then errors (Pitfall 2).
- **`batch_alter_table` on `tickets`/`comments`.** Proven: 0003 already destroyed the tickets triggers.
- **Trusting `upload.content_type` or the DB `mime_type` of old rows.**
- **A `src/mcp/` package name.** It shadows the `mcp` SDK whenever `api/src` is on `sys.path` (Pitfall 7).
- **Returning the temp password from MCP**, or logging it anywhere (D-10, D-15).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| RTK endpoints/types for new API | hand-written `injectEndpoints` + TS types | `@rtk-query/codegen-openapi` 2.2.0 | Drift is caught by CI. Output is deterministic (same sha twice) |
| Bearer parsing | manual `Header("Authorization")` split | `fastapi.security.HTTPBearer(auto_error=False)` | Correct OpenAPI `securitySchemes`. The header param otherwise yields 34 TS errors in generated code |
| Temp passwords | `random` | `secrets.choice` over an unambiguous alphabet | CSPRNG |
| Password hashing | — | existing Argon2 `hash_password` | already correct |
| Unique case-insensitive names | app-level "check then insert" | `lower(username)` unique index | race-free |
| Row-level write serialization (last-lead guard) | app locks | `BEGIN IMMEDIATE` | the count-check and update are serialized across processes |
| Content-Disposition encoding | ad-hoc quoting | the RFC 6266 `filename*=UTF-8''` builder above (stdlib `urllib.parse.quote`) | Unicode names, no header injection |
| MIME sniffing | python-magic (libmagic system dep) | 4 stdlib signatures + allowlist | everything else is a download anyway |
| Login rate limit | — | existing slowapi `limiter`; reuse it on change-password and csp-report | already wired |

**Key insight:** almost every risk in this phase comes from code that *already exists* and was trusted too much: the client MIME type, the stateless refresh, `PATCH /users` password, the legacy driver transactions and the batch migration. The work is mostly removing trust and adding two small seams (`AppError` and `require_lead`), not adding libraries.

## Runtime State Inventory

This phase changes the users schema and rewrites auth. These are the runtime systems that hold state the repo change does not update.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | Prod `users`: 1 row (`andrew`, id 1), alembic `0005`, 0 tickets, 2 API tokens (D-02 audit 2026-11-06). Prod `tickets_fts` lacks triggers (0003 dropped them; inferred from upgrade-from-empty, which prod used). Attachments: old rows carry client MIME types | 0006 data migration (role backfill, triggers + `rebuild`). **Re-run the users audit right before deploy** (operator step, read-only SQL on the box). Old attachment rows: no migration, re-sniffed at read time (D-21) |
| Live service config | Shared Caddy edge site file `/srv/edge/caddy/sites/ulbi.caddy` sets only `X-Robots-Tag` and TLS. It does not set CSP/XFO/Referrer [VERIFIED: `deploy/edge/ulbi.caddy`], so the CSP belongs in nginx with no edge change. Cloudflare: none of these headers are known to be set there | None. Do not add CSP to the edge |
| OS-registered state | `deploy/cron` (backup). Compose project `ulbi-tracker`; the api container runs `alembic upgrade head && uvicorn …` on every start [VERIFIED: `deploy/compose.yml`] | None. Note: a 0006 abort would crash-loop the api container (data safe, transactional), so the pre-deploy audit matters |
| Secrets/env vars | `/etc/ulbi-tracker/ulbi-tracker.env` is written once. `JWT_SECRET=$(openssl rand -hex 32)` gives 64 chars, which passes the ≥32 check. `COOKIE_SECURE=true` [VERIFIED: `deploy/scripts/remote-install.sh:25,30`]. No `ENVIRONMENT` key is present | Add `ENVIRONMENT: production` to `deploy/compose.yml` api `environment:` (D-26). All existing access/refresh JWTs become invalid (no `tv`), so Andrew logs in once. His 2 `skut_` tokens keep working |
| Build artifacts | `ui/dist` (gitignored). The api Docker image installs with `pip install -e ".[dev]"` from floors (no lock) | Optional: Dockerfile installs from `uv.lock` (see Open Question 2). Otherwise prod deps are not pinned by the new lock |

## Common Pitfalls

### Pitfall 1: The tickets FTS triggers are already gone
**What goes wrong:** Search silently misses every ticket created or edited since 0003.
**Why it happens:** `batch_alter_table("tickets")` (0003:53) recreates the table, and the triggers die with the old table. Tests use `create_all` + `_FTS_DDL` in conftest, so CI never sees it.
**How to avoid:** 0006 recreates the triggers and runs `rebuild` (Pattern 3). Add a migration test that upgrades a temp file DB in a subprocess and asserts all six trigger names plus `uq_users_username_lower` are in `sqlite_master`.
**Warning signs:** `SELECT name FROM sqlite_master WHERE type='trigger'` on prod shows only `comments_*`.

### Pitfall 2: Nested sessions under `BEGIN IMMEDIATE`
**What goes wrong:** Code that opens a second session while the first holds a transaction, in the same coroutine.
- File DB: observed `database is locked after 1.03s` (busy_timeout 1000).
- Tests (`StaticPool`, one shared connection): observed `cannot start a transaction within a transaction after 0.00s`.

**How to avoid:** One session per adapter call. Services take `db` as a parameter, and helpers never call `SessionLocal()`. The current code has no nesting: all 42 tests pass, and every `SessionLocal()` use was checked (`cli.py`, `main.py` lifespan, `mcp_server.py` per tool / verifier, `db.py:get_db`).
**Warning signs:** Intermittent 5 s stalls followed by `database is locked`.

### Pitfall 3: The lock is held while a response streams
**What goes wrong:** In FastAPI 0.162, a `yield` dependency exits **after** a streaming response finishes. Observed order: `dep: enter → stream chunk 0,1,2 → dep: exit`. A 25 MB attachment download to a slow client therefore holds the IMMEDIATE write lock for the whole transfer, and every writer waits, then fails after 5 s.
**How to avoid:** `await db.rollback()` (read-only route) or `commit()` before returning `FileResponse`/`StreamingResponse`. Add a test where a write completes during a download. Also commit the throttled `last_used_at` update inside the auth dependency, so it is not silently rolled back on GET routes (today it is flushed and discarded, `deps.py:41-44`).

### Pitfall 4: `tv` checked on access tokens but not on refresh
**What goes wrong:** A stolen refresh cookie mints new access tokens after a reset.
**How to avoid:** One `_check_session(user, payload)` used by `deps.py`, `/auth/refresh` and the change-password response. Require the `tv` claim in `decode_token`, so pre-phase tokens are rejected.

### Pitfall 5: Naive datetimes from SQLite
**What goes wrong:** `datetime.now(timezone.utc) - row.last_used_at` raises `TypeError` (aware minus naive). Observed: `created_at tzinfo: None`.
**How to avoid:** `UTCDateTime` on `api_tokens.last_used_at`, and on any new timestamp. Prototype: stored `2026-11-06 09:00:00.000000` for a +03:00 input, read back `2026-11-06T09:00:00+00:00`, and `alembic check` reports no diff for the swap.

### Pitfall 6: `alembic check` and `ruff` red on day one
**What goes wrong:** CI is red before any feature code lands.
- `alembic check` fails (Pattern 2 causes).
- `ruff check` reports 201 findings and `ruff format --check` wants 46 files reformatted. Ruff 0.17.4's defaults are broader than E/F, and the repo has no `[tool.ruff]`.

**How to avoid:** Wave 0 makes a dedicated mechanical commit:
- add `[tool.ruff]` (pattern library §7.2: `line-length = 100`, `target-version = "py312"`, `select = ["E","F","W","I","N","UP","B","SIM","RUF"]`, `ignore = ["E501","B008"]`, `extend-exclude = ["alembic/versions"]`);
- run `ruff check --fix` and `ruff format`.

Prototype: 3 manual leftovers (`E731` lambda-assignment, `RUF043`, `SIM105`), and the suite still passes (42).

### Pitfall 7: Naming the MCP package `src/mcp/`
**What goes wrong:** `from mcp.server…` resolves to the local package whenever `api/src` is on `sys.path` (running a file directly, some tooling). Observed: `ModuleNotFoundError: No module named 'mcp.server'` from inside `src/`, while it works from `api/`.
**How to avoid:** Convert the module into a package with the **same name**, `src/mcp_server/`. Then `main.py`'s `from .mcp_server import build_mcp_app, mcp` and the tests' `from src import mcp_server as m; m.whoami()` keep working. Record this in the D-31 note. One caveat: the tests monkeypatch `m._token_user_id`. Once `_actor` lives in `mcp_server/auth.py`, that patch no longer reaches it, so retarget it to `src.mcp_server.auth._token_user_id`. That is a one-line change of patch target, not of test intent.

### Pitfall 8: Codegen collisions and the double `/api/v1`
**What goes wrong:**
- FastAPI paths include `/api/v1`, while `rtkApi.baseUrl` is `${API_BASE_URL}/api/v1` (`rtkApi.ts:52`). Generated URLs then become `/api/v1/api/v1/...`.
- With `route.name` ids, generated endpoints collide with hand-written ones (`login`, `me`, `listUsers`, `createUser`, `patchUser`, `deactivateUser`, …).

**How to avoid:**
- `export_openapi` strips the `/api/v1` prefix from paths and sets `servers: [{url: "/api/v1"}]`. Verified: the generated `url: '/auth/me'`.
- Generate only the `auth` + `users` tags (`filterEndpoints` function in `.mjs`) and **delete the hand-written user/auth endpoints in `entities/User/api/userApi.ts`**, re-exporting the generated hooks from `entities/User/index.ts`.
- Rename the ambiguous handlers so the operation names match the existing hook names: `issue` → `issue_api_token`, `list_tokens` → `list_api_tokens`, `revoke` → `revoke_api_token`.
- `filterEndpoints` matches **camelCased** names. `list_users` matched only as `listUsers` (verified).

### Pitfall 9: Settings validation that breaks CI and the export
**What goes wrong:** A production check on the JWT secret that runs unconditionally breaks `python -m src.export_openapi` and pytest.
**How to avoid:** Validate only when `ENVIRONMENT == "production"`, in a Settings `model_validator(mode="after")`. That fails closed for the api, alembic, the CLI and MCP alike in prod, while CI and dev keep the `development` default. Verify the prod secret by length on the box, never by printing it.

### Pitfall 10: CSP report endpoint abuse
**What goes wrong:** An unauthenticated sink becomes a log-spam or disk-fill vector.
**How to avoid:**
- Read at most 8 KB: reject when `Content-Length` > 8192, and read `request.stream()` with a cap.
- Apply `@limiter.limit("60/minute")`.
- Accept `application/csp-report` (observed from Chrome) **and** `application/reports+json` (Reporting API).
- Log only `effective-directive`, `blocked-uri` and the `document-uri` path, truncated to 200 chars, at WARNING.
- Return 204 and set `include_in_schema=False`, so it stays out of codegen.

## Code Examples

### Exact CSP (SEC-04), the evidence-based answer to flag 1

**Enforced value (final):**
```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'
```
Why each source is there:

| Directive | Value | Evidence |
|-----------|-------|----------|
| `script-src` | `'self'` | `dist/index.html` has one external module script and no inline script. The bundle has 0 `eval(`, 0 `new Function`/`Function(`, 0 workers. The Vite modulepreload polyfill lives inside the external chunk [VERIFIED: grep of built `dist/assets/index-*.js`] |
| `style-src` | `'self' 'unsafe-inline'` | Policy without `'unsafe-inline'` → `style-src-elem` 'inline' violations on all 12 routes. DOM shows 22 (login) to 76 (settings) `<style>` tags from `@ant-design/cssinjs` (`document.createElement('style')` with optional `csp.nonce`). A probe with `style-src-attr 'none'` + `style-src-elem 'unsafe-inline'` gave **0** violations (React sets styles via CSSOM), so attribute styles are not the reason |
| `img-src` | `'self' blob:` | Without `blob:` → `img-src` 'blob' violation on `/tickets/1` (`AuthedImage` uses `URL.createObjectURL`). `data:`: no violations, and 0 `data:` URIs in the bundle. rehype-sanitize's default schema does not allow `data:` image src anyway [ASSUMED for the sanitize detail] |
| `font-src` | `'self'` | 0 `@font-face`/`url(` in the bundle (AntD uses the system font stack); no violations without `data:` |
| `connect-src` | `'self'` | Prod build uses `VITE_API_BASE_URL: ""` (same origin) [VERIFIED: `deploy/compose.yml` ui build args]. Note: a local build without that var bakes `http://localhost:8100` |
| `frame-ancestors`, `object-src`, `base-uri`, `form-action` | hardening | No app usage observed |

**Rollout (D-24), Report-Only first.** Add the header in **both** `location /` and `location /assets/`. nginx `add_header` does not inherit into a location that sets its own headers (`ui/nginx.conf:26-28`). Do not set it at server level, because `/api/` inherits server-level headers and attachment responses carry their own sandbox CSP:
```nginx
add_header Content-Security-Policy-Report-Only "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; report-uri /api/v1/csp-report" always;
```
**Enforce (follow-up commit).** Rename the header to `Content-Security-Policy`, keep `report-uri`, and verify with `curl -sI https://ulbi.soadap.com/ | grep -i content-security-policy`.

On `report-to`: observed with Chrome headless, `report-uri` delivered `application/csp-report` bodies within seconds. A `report-to` + `Reporting-Endpoints` probe delivered **nothing** within the probe window, because the Reporting API batches and delays. Ship `report-uri` (works now). Adding `report-to csp` + `Reporting-Endpoints: csp="https://$host/api/v1/csp-report"` is optional [ASSUMED: delivery behaviour in production browsers].

**Existing headers, keep and don't duplicate (D-25).** nginx already sets `X-Content-Type-Options nosniff`, `X-Frame-Options DENY` and `Referrer-Policy "no-referrer"` [VERIFIED: `ui/nginx.conf:29-31`]. `no-referrer` is **stricter** than D-25's `strict-origin-when-cross-origin`, so keep `no-referrer`. The edge adds only `X-Robots-Tag`.

**Nonce: not worth it.** AntD supports `<ConfigProvider csp={{ nonce }}>` [CITED: Context7 `/ant-design/ant-design/6.5.0` config-provider docs]. A static nginx SPA could only fake per-request nonces with `sub_filter $request_id` into `index.html`, plus a meta tag, plus wiring into ConfigProvider/StyleProvider. Even then, any non-AntD style injection breaks, and once a nonce is present browsers ignore `'unsafe-inline'`. The residual risk of `'unsafe-inline'` styles is CSS injection, which needs an HTML injection point. Markdown is rendered with `rehype-sanitize` and **no** `rehype-raw` [VERIFIED: `ui/src/shared/ui/Markdown/Markdown.tsx`]. The decision is to keep `'unsafe-inline'` for styles only.

### Temp password + policy
```python
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"   # no 0 O 1 l I (D-10)
def generate_temp_password(n: int = 16) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(n))          # ~92 bits

def check_new_password(user: User, current_plain: str, new: str) -> None:
    if len(new) < 10: raise BadRequestError("password_too_short", "Use at least 10 characters.")
    if new.casefold() == user.username.casefold(): raise BadRequestError("password_matches_username", "…")
    if verify_password(new, user.password_hash): raise BadRequestError("password_reused", "…")
```

### Case-insensitive lookup helper (every site listed below must use it)
```python
def normalize_username(raw: str) -> str: return raw.strip()
async def get_user_by_username_ci(db, username: str, *, active_only: bool = False) -> User | None:
    stmt = select(User).where(func.lower(User.username) == normalize_username(username).lower())
    if active_only: stmt = stmt.where(User.is_active.is_(True))
    return (await db.execute(stmt)).scalar_one_or_none()
```
SQLite `lower()` folds ASCII only. That is safe because new names are `[A-Za-z0-9._-]{2,32}` (D-19) and prod has only `andrew` [ASSUMED: no legacy non-ASCII names, consistent with the D-02 audit].

**Every username lookup today** (grep + read, this session):
- `services/auth_service.py:12` (login, exact match);
- `api/v1/users.py:34` (create dup check) and `:75` (patch dup check);
- `cli.py:19` (`create-user`), `:31` (`reset-password`), `:73` (`seed`);
- `mcp_server.py:162` (`_resolve_usernames`, already uses `lower()`, used by the `board`/`list_tickets` assignee filters and `create_ticket`/`update_ticket` assignees).

REST ticket filters take user ids or `"me"`, not usernames (`api/v1/tickets.py:67-98`).

**Every place a password is set today:**
- `api/v1/users.py:40` (create, client-chosen);
- `api/v1/users.py:79-80` (PATCH, **any user, any target**);
- `cli.py:22` (`create-user`), `:35` (`reset-password`), `:76` (`seed`).

After this phase only these remain:
- `user_service.create_user` / `reset_password` (temp);
- `user_service.change_password` (self);
- the CLI equivalents. Recommended: CLI `reset-password`/`create-user` *generate and print* a temp password instead of taking `--password` (shell history), with `create-user --role lead|member`.

### CI skeleton (`.github/workflows/ci.yml`)
```yaml
on: { push: { branches: [main] }, pull_request: {} }
jobs:
  api:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: api } }
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3        # NO moving v10 tag exists (gh api …/git/ref/tags/v10 → 404)
        with: { version: "0.13.7", python-version: "3.12", enable-cache: true, cache-dependency-glob: api/uv.lock }
      - run: uv sync --locked --extra dev
      - run: uv run ruff check . && uv run ruff format --check .
      - run: |
          export DATABASE_URL="sqlite+aiosqlite:///$RUNNER_TEMP/ci.db"
          uv run alembic upgrade head
          uv run alembic check
          test "$(uv run alembic heads | grep -c '(head)')" -eq 1
      - run: uv run pytest -q
  ui:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: ui } }
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-node@v7
        with: { node-version: 22, cache: npm, cache-dependency-path: ui/package-lock.json }
      - run: npm ci
      - run: npm run lint
      - run: npm test            # vitest.config.ts passes --no-experimental-webstorage (valid on Node 22)
      - run: npm run build       # tsc -b && vite build
  contract:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3
        with: { version: "0.13.7", python-version: "3.12" }
      - uses: actions/setup-node@v7
        with: { node-version: 22, cache: npm, cache-dependency-path: ui/package-lock.json }
      - run: cd api && uv sync --locked && uv run python -m src.export_openapi openapi.json
      - run: cd ui && npm ci && npm run codegen
      - run: git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/
```
Verified: `actions/checkout` and `actions/setup-node` have moving `v7` tags. Latest releases: `checkout v7.0.1`, `setup-node v7.1.0`, `setup-uv v10.3.3`, `setup-python v7.1.0` [VERIFIED: `gh api`]. Actions are enabled on the private repo `ulbi-project-group-12/project-tracker` (default branch `main`).

### ESLint flat config (tested: 0 errors, 1 warning on the current code)
```js
// ui/eslint.config.js
import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist', 'src/shared/api/generated']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [js.configs.recommended, tseslint.configs.recommended,
              reactHooks.configs.flat['recommended-latest'], reactRefresh.configs.vite],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
  },
])
```

### Codegen config (`.mjs`, no TS runner needed)
```js
// ui/openapi-config.mjs
/** @type {import('@rtk-query/codegen-openapi').ConfigFile} */
export default {
  schemaFile: '../api/openapi.json',
  apiFile: './src/shared/api/rtkApi.ts',
  apiImport: 'rtkApi',
  outputFile: './src/shared/api/generated/trackerApi.ts',   // directory must exist (ENOENT otherwise, observed)
  exportName: 'trackerApi',
  hooks: true,
  tag: true,                                                // adds tags from FastAPI router tags ('auth','users')
  filterEndpoints: (name, def) => (def.operation.tags ?? []).some((t) => ['auth', 'users'].includes(t)),
}
// package.json: "codegen": "rtk-query-codegen-openapi openapi-config.mjs"
```
The backend side is `FastAPI(..., generate_unique_id_function=lambda route: route.name)`. This was verified to produce ids such as `list_users`, `me` and `login`, with no duplicates across the current 38 operations. The schema export is byte-identical across runs (same sha1 twice).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| sqlite3 legacy transaction control | SQLAlchemy-emitted `BEGIN` via events (or `autocommit=False` on Py≥3.12) | Legacy mode stops being the default in Python 3.16 [CITED: installed SQLAlchemy docs] | The events recipe works on 3.12 through 3.16 |
| aiosqlite file DB → `NullPool` | `AsyncAdaptedQueuePool` default | SQLAlchemy 2.0.38 [CITED: installed aiosqlite dialect docs] | `db.py` passes `poolclass=None` for files, so it gets the queue pool (fine) |
| FastAPI yield-deps exit before response | exit after the streaming response | observed on 0.162 | Pitfall 3 |
| `report-uri` | `report-to` + `Reporting-Endpoints` | CSP3 | Ship both or `report-uri` only (see above) |
| ESLint 9 eslintrc/flat | ESLint 10 flat-only | 2026 | Pattern library standard is `^10.8` |

**Deprecated/outdated in this repo:**
- `USERNAME_RE = r"^\S+$"` (`schemas/auth.py:11`) is replaced for new accounts by `^[A-Za-z0-9._-]{2,32}$`. Login stays loose, per UI-SPEC.
- `password` `min_length=8` (`schemas/user.py:16,22`) becomes 10, and leaves those schemas.
- The startup hint in `main.py` lifespan prints `create-user --email`, which is stale (the option is `--username`).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Production DB lacks the tickets FTS triggers (inferred: prod was built by the same 0001→0005 chain) | Pitfall 1 / Runtime State | Low. 0006 uses `CREATE TRIGGER IF NOT EXISTS` + `rebuild`, idempotent either way |
| A2 | `report-to` delivery is batched/delayed, not broken | CSP | Low. `report-uri` was observed working |
| A3 | rehype-sanitize's default schema strips `data:` image src | CSP img-src | Low. Worst case a Report-Only violation shows up before enforcing |
| A4 | No legacy non-ASCII usernames in prod besides `andrew` | SEC-06 helper | Low. Covered by the pre-deploy audit |
| A5 | Untested AntD flows (modals, dropdowns, DatePicker, drag overlay, paste upload) use only the same `<style>`-element mechanism | CSP | Low-Med. Report-Only in prod catches it before enforcement (D-24 exists for exactly this) |
| A6 | `UV_PROJECT_ENVIRONMENT=/usr/local` + `uv sync --locked --no-dev` is a working Docker install path | Open Q2 | Med if adopted. Verify with a local `docker build` (Docker 29.9 is available) |

## Open Questions (RESOLVED)

1. **RESOLVED (CONTEXT D-36: deferred as a known gap in ARCHITECTURE.md; not fixed this phase) — Ticket/comment delete is unrestricted** (CONCERNS.md: any user can `DELETE /tickets/{id}`).
   - D-05 limits lead-only actions to user management. This research does not override that.
   - Recommendation: record it as a known gap in ARCHITECTURE.md and the SUMMARY, and gate it in a later phase.
2. **RESOLVED (CONTEXT D-37: yes, in this phase — plan 01-02) — Should the api Dockerfile install from `uv.lock` in this phase?**
   - Without it, CI is pinned but prod is not.
   - Recommendation: a small optional task:
     - `COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv`;
     - `UV_PROJECT_ENVIRONMENT=/usr/local uv sync --locked --no-dev`;
     - verify with `docker build` + `docker run … alembic heads`.
   - If time is short, defer it to Phase 4 (which rewrites compose anyway) and note it in the ADR.
3. **RESOLVED (CONTEXT D-38: keep 12 h, recorded in an ADR — plan 01-09) — Access-token TTL is 12 h** (`JWT_ACCESS_TOKEN_EXPIRE_HOURS`); the pattern library says 15 min.
   - With per-request `tv` + `is_active` DB checks, revocation is immediate regardless of TTL.
   - Recommendation: keep 12 h and record it in the auth ADR. The UI refreshes on 401 anyway.
4. **RESOLVED (keep `render_as_batch=True`; the trigger-assertion migration test in plan 01-01 is the guard; CONTEXT D-29 forbids batch on tickets/comments) — `render_as_batch=True` in env.py.** It is kept for autogenerate on other tables. The trigger-assertion migration test is the guard against a future batch on `tickets`/`comments`.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (venv) | api dev/tests | ✓ | 3.13.18 (CI/Docker: 3.12) | uv fetches 3.12 (verified) |
| uv | lockfile | ✗ (not installed) | — | `pipx install uv==0.13.7` / `brew install uv` (both present); verified in a scratch venv |
| sqlite3 CLI | audits, migration tests | ✓ | lib 3.54.1 | Python `sqlite3` |
| Node / npm | ui | ✓ | 26.13.0 / 11.20.0 (CI: Node 22) | — |
| Google Chrome | CSP probe (research only) | ✓ | /Applications | — |
| Docker | optional Dockerfile check | ✓ | 29.9.2 | — |
| gh CLI | repo/Actions checks | ✓ | 2.103.3 | — |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** uv (install via pipx or brew).

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`. The section is included because the orchestrator asked for it.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 + pytest-asyncio 1.4.1 (`asyncio_mode = "auto"`); Vitest 4 + jsdom + Testing Library |
| Config file | `api/pyproject.toml` `[tool.pytest.ini_options]`; `ui/vitest.config.ts` |
| Quick run command | `cd api && .venv/bin/python -m pytest -q -x` (about 3 s today) / `cd ui && npm test` (<1 s) |
| Full suite command | `cd api && .venv/bin/python -m pytest -q && cd ../ui && npm run lint && npm test && npm run build` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SEC-01 | Member cannot change another's password; self change needs the current one (400 `invalid_current_password`) | integration | `pytest src/tests/test_accounts.py -k password -x` | ❌ Wave 0 |
| SEC-02 | After change/reset/deactivate: old access JWT → 401 `session_revoked`, old refresh → 401, API tokens dead on reset/deactivate | integration | `pytest src/tests/test_sessions.py -x` | ❌ Wave 0 |
| SEC-02 | Pre-phase JWT without `tv` rejected | unit | `pytest src/tests/test_sessions.py -k legacy -x` | ❌ |
| SEC-03 | SVG/HTML upload → `application/octet-stream` + `attachment` + `nosniff` + sandbox CSP; PNG → inline `image/png`; an old row with a lying `mime_type` is re-sniffed | integration | `pytest src/tests/test_attachments.py -x` | ❌ |
| SEC-03 | A write completes while a download streams (Pitfall 3) | integration | `pytest src/tests/test_attachments.py -k concurrent -x` | ❌ |
| SEC-04 | nginx config contains the exact CSP (Report-Only, then enforced) in `/` and `/assets/` | static/smoke | `grep -c "Content-Security-Policy" ui/nginx.conf` + manual prod `curl -sI` | manual-only for prod (deploy) |
| SEC-04 | `/api/v1/csp-report` accepts both content types, caps the body, rate-limits, 204 | integration | `pytest src/tests/test_csp_report.py -x` | ❌ |
| SEC-05 | `ENVIRONMENT=production` + default/short secret → Settings raises; `seed` refuses | unit | `pytest src/tests/test_settings_guard.py -x` (subprocess with env) | ❌ |
| SEC-06 | `Andrey`/`andrey` conflict → 409 `username_taken`; login any case; MCP `_resolve_usernames` any case | integration | `pytest src/tests/test_accounts.py -k username -x` | ❌ |
| SEC-06 / D-27/29 | Upgrade from empty: 6 FTS triggers + `uq_users_username_lower` present; 0006 dup-abort leaves `0005`; downgrade -1 works | migration (subprocess, temp file DB) | `pytest src/tests/test_migrations.py -x` | ❌ |
| D-27 | Concurrent writers under `BEGIN IMMEDIATE` don't lose updates | integration (file DB) | `pytest src/tests/test_sqlite_txn.py -x` | ❌ |
| ACCT-01 | Lead create → temp password in response once, `must_change_password`, hash only, not in logs (caplog) | integration | `pytest src/tests/test_accounts.py -k create -x` | ❌ |
| ACCT-02 | Pending user: every REST route except 4 → 403 `password_change_required`; `POST /auth/api-tokens` 403; every MCP tool → ToolError | integration (parametrized over `app.routes` + `mcp.list_tools()`) | `pytest src/tests/test_forced_change.py -x` | ❌ |
| ACCT-03 | Reset bumps `tv` + revokes tokens; deactivate/reactivate | integration | `pytest src/tests/test_accounts.py -k "reset or active" -x` | ❌ |
| ROLE-01 | `role` CHECK rejects others; default member | unit/migration | in `test_migrations.py` | ❌ |
| ROLE-02 (D-09) | Member → 403 `forbidden` on each lead-only REST op and ToolError on `set_user_active`/`set_user_role` | integration (parametrized) | `pytest src/tests/test_authz_matrix.py -x` | ❌ |
| ROLE-03 | Last active lead cannot be demoted/deactivated (409 `last_lead`), REST + MCP + CLI; `cli set-role` grants | integration | `pytest src/tests/test_authz_matrix.py -k last_lead -x` | ❌ |
| MCP split | Existing 10 MCP tests pass after the package move (patch target updated) | regression | `pytest src/tests/test_mcp.py -x` | ✅ |
| PLAT-01 | CI green on a PR | CI | GitHub Actions run | manual check of the run |
| PLAT-02 | Drift: changing a schema without regenerating fails | CI/local | `cd api && uv run python -m src.export_openapi openapi.json && cd ../ui && npm run codegen && git diff --exit-code` | ❌ |
| UI (UI-SPEC §4) | 400 from change-password keeps the session and sets the field error; `password_change_required` routes to `/change-password`; `RequireLead` shows 403 Result | unit (Vitest) | `cd ui && npx vitest run src/features/ChangePassword` | ❌ |
| PLAT-03/04 | Docs exist with the required headings; ADR files present | static | `test -f docs/ARCHITECTURE.md && ls docs/adr/0001-*.md` | ❌ |

### Sampling Rate
- **Per task commit:** `cd api && .venv/bin/python -m pytest -q -x` (and `cd ui && npm test` for UI tasks).
- **Per wave merge:** full suite + `ruff check` + `ruff format --check` + `npm run lint && npm run build` + the migration test.
- **Phase gate:** CI green on `main`, plus the enforced CSP header observed in prod with `curl -sI`.

### Wave 0 Gaps
- [ ] `[tool.ruff]` + mechanical `ruff --fix`/`format` commit (CI otherwise red)
- [ ] `api/uv.lock` (uv 0.13.7)
- [ ] `alembic/env.py`: `include_object` + transactional hooks; `models/attachment.py` `index=True`
- [ ] `src/tests/test_migrations.py` (subprocess `alembic upgrade head` on a temp file DB; assert triggers + index)
- [ ] conftest: the `role`/`must_change_password`/`token_version` defaults on `_mk_user`; fixtures `lead`, `member`, `pending_user`. Note: `PRAGMA foreign_keys=OFF` inside `engine.begin()` becomes a no-op under the BEGIN hook; deletes are already child-first, so tests still pass (verified)
- [ ] `ui/eslint.config.js` and its devDeps; `ui/openapi-config.mjs`; `ui/src/shared/api/generated/` directory

## Security Domain

ASVS Level 1 (`security_asvs_level: 1`, `security_block_on: high`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | Argon2id (existing); temp password via `secrets`, shown once; forced change; min 10 chars, ≠ username, ≠ current; identical login error for unknown, wrong and deactivated (already so). **Add a dummy Argon2 verify for unknown users** so timing does not reveal existence (CONCERNS.md); slowapi limit on login (existing) and on change-password |
| V3 Session Management | yes | `tv` claim checked at all three entry points; bump on change/reset/deactivate; refresh rotation (existing); httpOnly cookie, `COOKIE_SECURE=true` in prod (verified in the install script); pre-phase JWTs invalid |
| V4 Access Control | yes | `require_lead` inside services; last-lead guard under `BEGIN IMMEDIATE`; parametrized REST + MCP matrix test; member keeps read-only `GET /users` |
| V5 Input Validation | yes | Pydantic schemas (username regex `^[A-Za-z0-9._-]{2,32}$` after trim); magic-byte sniffing; RFC 6266 filename; CSP report body cap |
| V6 Cryptography | yes (light) | PyJWT HS256 with a ≥32-char secret enforced in prod; `secrets` CSPRNG; sha256 API-token hashes (existing). Nothing hand-rolled |
| V7 Logging | yes | Never log passwords, temp passwords, tokens or report bodies; `/mcp/t/` path filter kept through the package split |
| V12 Files & Resources | yes | Allowlist inline; octet-stream + `attachment` + `nosniff` + `sandbox` CSP; UUID storage (existing); size cap (existing 25 MB) |
| V14 Configuration | yes | `ENVIRONMENT` gate; seed refusal; SPA CSP; XFO/nosniff/Referrer (existing) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Account takeover via `PATCH /users/{id}` password (exists today, `users.py:79-80`) | Elevation of privilege | Remove the password from PATCH; self change needs the current password; lead reset only via a dedicated endpoint |
| Stolen refresh cookie survives a reset | Spoofing | `tv` in the refresh JWT, checked on `/auth/refresh` |
| Member calls lead-only operation over MCP | Elevation of privilege | `require_lead` in services + the MCP adapter; matrix test |
| Pending (temp-password) user uses API tokens/MCP | Elevation of privilege | Default `get_current_user` blocks; `_actor` blocks; `POST /auth/api-tokens` blocked |
| Temp password leaks via LLM provider | Information disclosure | No create/reset tools over MCP (D-15) |
| Stored XSS via SVG/HTML attachment or blob URL | Tampering / EoP | Sniffed type, allowlist, octet-stream, sandbox CSP, nosniff, UI gating on server type; SPA CSP `script-src 'self'` |
| Markdown sanitizer bypass → script | Tampering | rehype-sanitize (existing) + CSP `script-src 'self'`, no `'unsafe-eval'` |
| Clickjacking | Tampering | `frame-ancestors 'none'` + `X-Frame-Options DENY` (existing) |
| Forged JWTs with the default secret | Spoofing | Prod refuses to start with the default or a short secret |
| Demo users with known passwords in prod | Spoofing | `seed` refuses in production |
| Username confusion `Andrey`/`andrey` | Spoofing | `lower(username)` unique index + ci lookups |
| Last lead lockout | Denial of service | Guard + `cli set-role` recovery |
| CSP report endpoint flooding | Denial of service | 8 KB cap, 60/min limit, truncated logging, no DB writes |
| Online guessing of the current password with a stolen access token | Spoofing | slowapi limit on `/auth/change-password` (e.g. 5/minute), 400 not 401 (UI-SPEC) |
| Lock-hold DoS via slow download | Denial of service | End the transaction before `FileResponse` (Pitfall 3) |

## Sources

### Primary (HIGH confidence)
- Prototypes run this session in the scratchpad (repo untouched):
  - `concurrency.py`, `nested.py`, `fts.py`;
  - the 0006 migration and env.py variants;
  - the full test suite on the modified copy (42 pass on 3.13, and on 3.12 via uv);
  - the CSP probe: nginx-like server + real API + headless Chrome over CDP, with Report-Only policies A–F;
  - the codegen runs and tsc on the generated output;
  - the ESLint 9/10 and ruff baseline runs.
- Installed package sources:
  - `sqlalchemy/dialects/sqlite/base.py` (transactions section) and `aiosqlite.py` (isolation_level setter);
  - `alembic/runtime/migration.py` (`begin_transaction`);
  - `starlette/responses.py` (FileResponse disposition);
  - `@rtk-query/codegen-openapi/lib/bin/cli.mjs` (TS config loader).
- Context7:
  - `/ant-design/ant-design/6.5.0` (ConfigProvider `csp` nonce, FAQ);
  - `/reduxjs/redux-toolkit` (codegen ConfigFile options, `filterEndpoints`, `apiFile`/`apiImport`).
- npm registry (`npm view`), gsd package-legitimacy seam, and `gh api` (action releases and tags, repo settings).

### Secondary (MEDIUM confidence)
- `.planning/research/{SUMMARY,STACK,PITFALLS,ARCHITECTURE}.md` (milestone research, built on, not redone).
- `docs/pattern-library/backend-and-infra.md` §4.3, §5.1–5.4, §7.2, §11; `frontend.md:29,52,236`.

### Tertiary (LOW confidence)
- Reporting-API (`report-to`) delivery timing: not observed within the probe window (A2).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. Installed versions were read directly, and new tools were installed and run in scratch.
- Architecture: HIGH. Every seam was prototyped against real code, except the Dockerfile uv path (A6).
- CSP: HIGH for the routes exercised; MEDIUM for unexercised UI flows (A5). Report-Only covers that gap by design.
- Pitfalls: HIGH. Each one was reproduced (lost updates, nested lock, stream-holds-lock, missing triggers, alembic check, ruff count, package shadowing, codegen collisions).

**Research date:** 2026-11-06
**Valid until:** 2026-12-06 (stable stack; re-check the ESLint and uv minor versions at install time)

**PLAT-04 ADR candidates found while researching:**
1. `0001` layer-first layout (D-30).
2. ADR location `docs/adr/` vs the pattern library's `docs/architecture/decisions/` (pattern library §11).
3. Error envelope `{detail, code}` vs the pattern library's `{"error": {code, message, context}}` (§5.2; D-07 is locked).
4. Stateless refresh JWT + `token_version` vs a hashed refresh store with reuse detection (§5.1), plus the 12 h access TTL.
5. Tests built with `create_all` vs `alembic upgrade head` (§4.3.4), mitigated by the migration test.
6. Migrations still run in the api `CMD` until Phase 4 (§4.3.10).
7. `@rtk-query/codegen-openapi` (§5.4's orval mention is wrong for RTK).
8. Migration file naming kept at `NNNN_slug` (§4.3.1).

**D-31 answer:** no @mention parsing exists anywhere in `api/src` or `ui/src`. A grep for "mention" finds only a test string in `test_phase2.py:303`.
