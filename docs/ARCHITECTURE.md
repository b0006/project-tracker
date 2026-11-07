# Architecture: Project Tracker

> Updated by every phase that changes the architecture (PLAT-03). Each section names the later phase that extends it. When you change a seam described here, update this file in the same PR. Deviations from `docs/pattern-library/` are ADRs (see [Deviations](#deviations)).

Team tracker for **ulbi-project-group-12**, live at https://ulbi.soadap.com. It is one FastAPI service with SQLite and a React SPA, plus an MCP endpoint for AI clients. State as of Phase 1 (Secure Team Onboarding).

## Components

| Component | Where | What it does |
|---|---|---|
| API | `api/src/main.py` | FastAPI app: the `/api/v1` routers, the `AppError` handler, CORS, slowapi limiter, and the `/mcp` mount. Its lifespan enters the MCP session manager (do not remove that). |
| REST routers | `api/src/api/v1/` | HTTP adapters only: parse, authenticate, call a service, commit, map to a schema. `ticket_responses.py` (`ticket_to_response`, `tickets_to_responses`, `ticket_response`) is the one `Ticket` → `TicketResponse` mapper (adds `key`, `branch_name` and the cycle badges `cycle_key`, `added_mid_cycle`, `carry_count` from one `ticket_cycle_info` call per list). `cycles.py`: `GET /cycles`, `GET /cycles/{cycle}`, `GET /cycles/{cycle}/history`, `GET /cycles/{cycle}/unassigned`, `POST /cycles/{cycle}/close`, lead-only `POST /cycles/{cycle}/plan`, and `POST /tickets/{ticket_ref}/take` (every handler commits, GETs included; ADR 0014). |
| Auth dependencies | `api/src/core/deps.py` | `get_current_user` (default, refuses pending users) and `get_current_user_allow_pending` (only `/auth/me` and `/auth/change-password`). Accepts a JWT or a `skut_` API token. |
| Core kernel | `api/src/core/` | `config.py` (settings + production guard), `db.py` (engine, BEGIN IMMEDIATE), `errors.py` (`AppError` codes; `UnprocessableError` is 422), `security.py` (Argon2id, JWT with `tv`, temp passwords), `types.py` (`UTCDateTime`), `ticket_keys.py` (`TICKET_KEY_PREFIX`, `format_ticket_key`, `parse_ticket_ref`, `branch_name`; pure), `cycle_calendar.py` (ISO-week math in `TEAM_TZ`: `week_of`, `bounds`, `first_last_day`, `cycle_key`, `next_week`, `parse_cycle_key`; pure). |
| Services | `api/src/services/` | Business rules shared by REST, MCP and the CLI: `user_service`, `auth_service`, `ticket_service`, `comment_service`, `search_service`, `attachment_service`, `cycle_service` (lazy lifecycle `ensure_current`, close and carry-over, history, `ticket_cycle_info`, `take_ticket`, `cycle_unassigned`, `plan_cycle`, `auto_add`, `cycle_filter`), `event_logger` (`log_event`, `notify=`), and `authz` (`require_lead`, `SYSTEM`). |
| MCP package | `api/src/mcp_server/` | `server.py` (`mcp`, `ToolError`, `mcp_adapter`), `auth.py` (`ApiTokenVerifier`, `_actor`), `serializers.py` (key-first shapes, `untrusted()`, `history_payload()`), `tools/tickets.py` (10 tools), `tools/cycles.py` (`cycle_status`, `list_cycles`, `cycle_history`, `take_ticket`, lead-only `plan_cycle` and `close_cycle`), `tools/users.py` (lead-only `set_user_role`, `set_user_active`). 18 MCP tools in total (D-24 bounds the surface at 18–25; `test_mcp.py` locks the names). |
| CLI | `api/src/cli.py` | Typer: `create-user`, `reset-password`, `set-role` (run as `SYSTEM`), `seed` (refused in production). |
| Models + migrations | `api/src/models/`, `api/alembic/versions/` | SQLAlchemy 2.0 async models; Alembic revisions `0001`..`0010` (`NNNN_slug` naming, ADR 0008). |
| OpenAPI contract | `api/src/export_openapi.py` → `api/openapi.json` | Deterministic export; operation id = handler name. |
| UI | `ui/src/` | React 19 + Vite 7 + AntD 6 + RTK Query, FSD layers `app → pages → widgets → features → entities → shared`. English strings, no i18n (ADR 0009). Cycle pieces: `entities/Cycle` (names for the generated cycle hooks and types, `cacheTags.ts` via `enhanceEndpoints`, `useCycleLabels`, `formatCycleRange`); `pages/CyclesPage` at `/cycles`, `/cycles/next` and `/cycles/<key>` with `features/TakeTicket` (`TakeButton`), `features/PlanCycle` (Plan mode, picks in `?plan=1&add=&remove=`) and `features/CloseCycle`; `TicketBadges` and `TicketKey` in `entities/Ticket` (Mid-cycle / Carried ×N on board cards, list rows, the Cycles table and the ticket page); the ticket page fills `TicketSidebar`'s `cycleSlot` (`TicketCycleRow`, with the lead's Plan-mode links) and `takeSlot` (Take), so `features/EditTicket` imports no other feature; `describeEvent` in `entities/Notification`, the one event summary for the timeline, the notifications drawer and the dashboard (`CYCLE_CHANGE`, "Tracker" for a null actor); `widgets/QuickOpen` (`Cmd/Ctrl+K`). Filters live in the URL: `TicketFilterBar`'s All · This week · Next week Segmented writes `?cycle=current|next` (other values show as a closable tag) on the board and the four list pages, and the pages pass it straight to `GET /tickets`. |
| Generated client | `ui/src/shared/api/generated/trackerApi.ts` | `@rtk-query/codegen-openapi` output for the auth, users and cycles endpoints (config `ui/openapi-config.mjs`). Never hand-edit; cache-tag tweaks go in each entity's `api/cacheTags.ts` (`entities/User`, `entities/Cycle`). |
| UI nginx | `ui/nginx.conf` | Serves the SPA with security headers and the CSP; proxies `/api/` and `/mcp` to the api. |
| CI | `.github/workflows/ci.yml` | Jobs `api`, `ui`, `contract`, independent, on every push to main and every PR. |
| Worker | — | **planned, Phase 4**: one `worker` container (one replica) plus a one-shot `migrate` service. Not built yet. |

Extended by: Phase 2 (cycle service and routes), Phase 3 (`team_query_service` read model, report), Phase 4 (worker, webhooks), Phase 5 (Docs section, `get_conventions` MCP tool), Phase 6 (Telegram via the worker outbox).

## Data model

SQLite (WAL, `foreign_keys=ON`, `busy_timeout=5000`, `synchronous=NORMAL`). Models in `api/src/models/`; the schema is defined by migrations, last `api/alembic/versions/0010_ticket_key_watermark.py`.

| Table | Key columns and rules |
|---|---|
| `users` | `username` (as typed; unique by the expression index `uq_users_username_lower` on `lower(username)`), `name`, `password_hash` (Argon2id), `is_active`, `avatar_color`, `role` (`lead`/`member`, CHECK `ck_users_role`, default `member`), `must_change_password`, `token_version`. Users are never deleted, only deactivated. |
| `api_tokens` | `user_id`, `name`, `token_hash` (sha256 of the `skut_` token), `last_used_at` (throttled, written at most every 5 min), `revoked_at`. |
| `revoked_refresh_tokens` | `jti` (PK), `user_id`, `reason` (`rotated`/`logout`/`superseded`), `revoked_at`, `expires_at`, `successor_jti` (the refresh JWT issued in place of a `rotated` one; 0008). Denylist of spent, logged-out or cancelled refresh JWTs (ADR 0012); rows are pruned after the JWT's own expiry. |
| `tickets` | `title`, `body_md`, `area`, `status`, `priority`, `type`, `reporter_id`, `labels` (JSON list, free-form), `due_date`, `closed_at`, `cycle_id` (nullable FK to `cycles`, indexed; the current-cycle pointer, added in 0009 with a raw `ALTER TABLE … REFERENCES`). Global ids, shown as `UL-42` (derived, never stored) and never reused: `ticket_service.create_ticket` assigns the id explicitly (see `ticket_key_watermark`). `labels`: at most 20, each 1–50 characters after trimming, 422 `invalid_labels` (`ticket_service.check_labels`; the schemas only normalise and hard-cap at 200 × 200). A patch is judged against the stored labels, so a ticket stored over the limits can still be edited down: the list may not grow past max(20, current count), and only labels it did not already have must be 50 characters or less. Enums in `api/src/core/enums.py`. |
| `ticket_key_watermark` | One row (`id = 1`, CHECK `ck_ticket_key_watermark_one_row`), `high_water`: the highest ticket id ever handed out (0010, seeded with `MAX(tickets.id)`). `create_ticket` sets `id = max(high_water, MAX(tickets.id)) + 1` with one UPSERT … RETURNING inside the BEGIN IMMEDIATE create transaction, so deleting the newest ticket never frees its key (`tickets.id` has no AUTOINCREMENT, and adding it would need a table rebuild). Written only by `ticket_service`. |
| `cycles` | One row per ISO week in `TEAM_TZ` that was ever needed: `iso_year`, `iso_week` (unique `uq_cycles_iso_week`), `starts_at`/`ends_at` (Monday 00:00 → Monday 00:00 local, as UTC; `UTCDateTime`), `status` (`planned`/`active`/`closed`, CHECK `ck_cycles_status`), `closed_at`, `summary_json` (close-time counts), `created_at`. The partial unique index `uq_cycles_one_active` (`WHERE status = 'active'`) allows one active cycle. Past weeks are never created after the fact. Key `2026-W46`. |
| `cycle_tickets` | Membership history, PK `(cycle_id, ticket_id)`: `added_at`, `added_mid_cycle`, `outcome` (`done`/`wontfix`/`carried`/`removed` or NULL while in the cycle, CHECK `ck_cycle_tickets_outcome`), `carried_to_cycle_id`, `removed_at`. "Carried ×N" counts the `carried` rows. Written only by `cycle_service`. |
| `ticket_assignees` | M2M `tickets` ↔ `users`, 0..N assignees. |
| `comments` | `ticket_id`, `author_id`, `body_md`. |
| `watchers` | `(user_id, ticket_id)`; assignees and the reporter auto-watch. |
| `activity_events` | `ticket_id`, `actor_id`, `kind`, `payload_json`. Written only by `log_event`. |
| `notifications` | `(user_id, event_id, read_at)` pointing at an `activity_events` row: the in-app bell. |
| `attachments` | `ticket_id` or `comment_id`, `uploader_id`, `filename` (original, for the download header only), `stored_path` (UUID file under `/data/attachments`, unique), `mime_type` (sniffed), `size_bytes`. |
| `tickets_fts`, `comments_fts` | FTS5 tables kept in sync by triggers on `tickets` / `comments`. The `tickets` triggers were lost in 0003 and restored, with a reindex, in 0006. `alembic check` excludes the FTS shadow tables (`api/alembic/env.py`). |

GitHub links and status snapshots: planned, Phase 4. Telegram outbox: planned, Phase 6.

## Request flows

### 1. UI → nginx → REST (with the forced-change gate and the `tv` check)

1. The browser loads the SPA from nginx in the UI image (`ui/nginx.conf`). `AuthGuard` (`ui/src/app/providers/router/AuthGuard.tsx`) restores the session with `POST /api/v1/auth/refresh` (httpOnly refresh cookie) and keeps the access token in memory (`ui/src/shared/api/tokenManager.ts`).
2. RTK Query (`ui/src/shared/api/rtkApi.ts`) sends `Authorization: Bearer <access JWT>`. nginx proxies `/api/` to `api:8100` on the project network.
3. `_authenticate` in `api/src/core/deps.py`: a `skut_` token is looked up by hash (revoked → 401, inactive owner → `account_deactivated`); a JWT is decoded (`exp`, `iat`, `sub`, integer `tv` required) and passed to `check_session`, which refuses an inactive user (`account_deactivated`) and then a `tv` that differs from `users.token_version` (`session_revoked`).
4. `get_current_user` refuses a user with `must_change_password` (403 `password_change_required`). Only `GET /auth/me` and `POST /auth/change-password` skip it; `/auth/login`, `/auth/refresh`, `/auth/logout`, `/health` and `/csp-report` are public.
5. The router calls a service, commits, and returns a schema. Any `AppError` becomes `{detail, code}` in `app_error_handler` (`api/src/main.py`), with `WWW-Authenticate: Bearer` on 401. A schema-level validation failure becomes `{detail, code, errors}` in `validation_error_handler`: code `invalid_input`, or the field's domain code (`ticket_ref` → `invalid_ticket_key`, `cycle` → `invalid_cycle_key`, `add`/`remove` → `invalid_plan`, `username` → `username_invalid`, `new_password` → `password_too_short`, a `labels` list over the schema's hard cap, bulk items included → `invalid_labels`). Ticket patches reject an explicit `null` for every field except `due_date`.
6. In the UI: a 401 refreshes once and otherwise logs out with a `logoutReason` shown on Login; a 403 `password_change_required` flips the slice flag and `AuthGuard` routes to `/change-password` (`ui/src/pages/ChangePasswordPage/`); a 403 `forbidden` re-reads `/auth/me`, so a role change reaches the nav without a reload. User-facing copy comes only from `getErrorCode`/`errorMessage` (`ui/src/shared/api/getErrorCode.ts`).

### 2. REST mutation → service → `log_event`

1. For example `PATCH /api/v1/tickets/{id}` in `api/src/api/v1/tickets.py` calls `ticket_service.update_ticket` (`api/src/services/ticket_service.py`).
2. The service applies the change, keeps watchers in sync, and calls `log_event` (`api/src/services/event_logger.py`) for each change. `log_event` writes the `ActivityEvent` and fans out `Notification` rows to assignees + reporter + watchers minus the actor. It only flushes.
3. The router commits once. Comments go through `comment_service`, user management through `user_service` (which runs `require_lead` first).

### 3. MCP → `ApiTokenVerifier` → `_actor` → tool → service

1. The client connects to `https://ulbi.soadap.com/mcp/` with `Authorization: Bearer skut_…`, or `/mcp/t/<token>/` for clients without a header field. The Caddy edge streams with `flush_interval -1`; nginx's MCP location has `access_log off` and no buffering.
2. `_TokenInPath` in `api/src/main.py` rewrites `/mcp/t/<token>/` into a Bearer header; `_DropTokenPaths` keeps those paths out of the uvicorn access log.
3. `ApiTokenVerifier.verify_token` (`api/src/mcp_server/auth.py`) accepts a non-revoked token of an active user and does the throttled `last_used_at` touch.
4. Each tool in `api/src/mcp_server/tools/` is wrapped by `mcp_adapter` (`api/src/mcp_server/server.py`). It calls `_actor(db)`, which refuses inactive and pending users, then the same service as REST. Write tools commit.
5. An `AppError` becomes `ToolError("<detail> (code: <code>)")`. Any other exception is masked by the SDK. Tools never import from `api/src/api/` (checked by `api/src/tests/test_layering.py`).
6. No delete tools; no tools that create users or reset passwords, because a temporary password must never pass through an AI provider (D-15). Team setup guide (Russian): `_docs/MCP-SETUP.md`.

### 4. Attachment upload and download

1. Upload: `POST /api/v1/attachments` (multipart; nginx allows 26 MB, the API caps at 25 MB) in `api/src/api/v1/attachments.py` → `attachment_service.save_upload` (`api/src/services/attachment_service.py`) stores the bytes under a UUID name and records `sniff_mime` of the first bytes, never the client's claim. A `log_event` `ATTACHMENT_ADD` follows, then commit.
2. Download: `GET /api/v1/attachments/{id}` re-sniffs the stored file (`safe_mime`). Only PNG, JPEG, GIF and WebP are served inline; everything else (SVG, HTML, PDF…) is `application/octet-stream` with `Content-Disposition: attachment`. Every response has `nosniff`, `Content-Security-Policy: sandbox; default-src 'none'; img-src 'self'` and `Cache-Control: private, no-store`.
3. The route calls `db.rollback()` before `FileResponse`, so the BEGIN IMMEDIATE write lock is released before streaming.
4. The UI (`ui/src/widgets/AttachmentsPanel/`) fetches the file as a blob with the Bearer header, previews only the allowlisted types, and revokes object URLs.

### 5. CSP report

The browser POSTs violations to `/api/v1/csp-report` (`api/src/api/v1/csp_report.py`): no auth, body capped at 8 KB, 20/min and 60/h per address (checked first), then 300/h for all clients together, fields capped and control characters replaced, logged as `csp violation …`, 204, hidden from OpenAPI.

### 6. Webhooks and the worker: planned, Phase 4

GitHub webhooks (branch name and PR title drive status) and background jobs run in a separate `worker` container with a one-shot `migrate` step. Telegram notifications (Phase 6) go through the worker's outbox with `getUpdates` long polling. Neither exists yet; add their flows here when they land.

### 7. Lazy cycle lifecycle

1. A cycle-aware operation (any `/api/v1/cycles…` route, the MCP cycle tools, `whoami`) calls `cycle_service.ensure_current(db, now)` first (ADR 0014; Phase 4's worker will call the same function).
2. `ensure_current` closes, oldest first, every non-closed cycle whose `ends_at <= now` (the Python `now` is bound, never `CURRENT_TIMESTAMP`). `_close` sets `done`/`wontfix` outcomes, then moves every unfinished ticket to the successor through `cycle_service.add_ticket` → `ticket_service.update_ticket(actor=SYSTEM, patch={"cycle_id": …}, cycle_reason="carry_over")` → `log_event(kind="CYCLE_CHANGE", notify=False)`. The event payload is `{from, to, reason}` with cycle keys and a NULL actor ("Tracker"); status, assignees and watchers are untouched. It writes `summary_json`, sets `closed`, and flushes before anything is activated (the partial unique index is checked per statement).
3. The successor is the earliest non-closed cycle after the closing one that has not ended, else the week after it during an early close, else the cycle for `now`: a gap of several weeks closes straight into the current week with one carry.
4. It returns the active cycle, or gets-or-creates the calendar week's cycle and activates it. A closed week is never re-activated; after an early close (`close_cycle`, lead-only, `confirm=true`, carries attributed to the lead) "current" is the next week.
5. The adapter commits, GETs included. When nothing is due this costs two indexed queries; concurrent first requests serialise at `BEGIN IMMEDIATE`, and the second one sees the committed close.
6. Ticket reads that return the cycle badges (`GET /tickets`, `GET /tickets/{ref}`, `GET /dashboard` and the MCP ticket read tools) run `ensure_current` too and commit, so `cycle_key` and "Carried ×N" are never a week stale on Monday morning (RESEARCH A2).

### 8. Planning, taking and auto-add

1. **Plan** (lead, D-18/D-19): `POST /cycles/{cycle}/plan {add, remove, apply}` and MCP `plan_cycle(cycle, add, remove, apply=False)` call one service, `cycle_service.plan_cycle`. It runs `require_lead` first, parses every ref (a malformed one, a boolean or a float, fails the whole request, 422 `invalid_ticket_key`; more than 200 per list or a ref in both lists is 422 `invalid_plan`; the request schema has no length limits, so a member gets `forbidden` before any of these), accepts only the current or the next cycle (a past one is 409 `cycle_read_only`), and classifies each ticket as `add`, `remove` or `skip` with a reason (`ticket_closed`, `already_in_cycle`, `not_in_cycle`, `in_current_cycle`, `not_found`). Only `apply=true` writes, through `add_ticket` / `remove_ticket` → `update_ticket(cycle_reason="plan")`, which notifies. The preview is exactly what applies, and applying twice changes nothing.
2. **Take** (any member, D-20/D-21): `POST /tickets/{ticket_ref}/take` and MCP `take_ticket(ticket)` call `cycle_service.take_ticket`, which reads the assignees inside the BEGIN IMMEDIATE transaction: a closed ticket is 409 `ticket_closed`, someone else's is 409 `already_taken`, the caller's own is a no-op; otherwise `update_ticket(patch={"assignees": [caller]})` (one ASSIGNEE_CHANGE) plus an explicit watcher row. The status is left alone. `GET /cycles/{cycle}/unassigned` and the `unassigned` list of `cycle_status` show the open ownerless tickets of a cycle.
3. **Auto-add** (D-22): when `update_ticket` moves a ticket into IN_PROGRESS from another status (REST patch, bulk patch, MCP `update_ticket`), or `create_ticket` creates one in IN_PROGRESS, `ticket_service` imports `cycle_service` inside the function, runs `ensure_current` before the patch and `cycle_service.auto_add` after the events. A ticket outside the active cycle joins it (`CYCLE_CHANGE`, reason `auto_add`, no notification of its own), with `added_mid_cycle` once the cycle has started; a planned next-week row becomes `removed`. No other transition moves a ticket.
4. **Filter** (D-23): `GET /tickets?cycle=current|next|none|<key>` and the `cycle` argument of MCP `list_tickets` / `board` use `cycle_service.cycle_filter`, a condition added to the count and the page query without touching the order. `none` also matches tickets whose cycle is closed; a well-formed key that never existed returns an empty list; anything else is 422 `invalid_cycle_key`. Without the parameter, lists are unchanged.

## Deploy topology

```
browser / MCP client → Cloudflare (proxied, Full strict)
  → Caddy edge on the shared droplet (site file from deploy/edge/ulbi.caddy, alias ulbi-web on the `edge` network)
  → nginx in the UI image (SPA, CSP + security headers, /api and /mcp proxy)
  → api container on the project network (FastAPI + SQLite in /data)
```

- **Box:** the shared DigitalOcean droplet, compose project `ulbi-tracker` (`deploy/compose.yml`). No host ports. One edge site file, installed and validated by `deploy/scripts/install-edge-site.sh`; never touch the edge itself or other projects' files.
- **Deploy:** `deploy/scripts/deploy.sh` (`--dry-run` shows the plan) ships a release to `/opt/ulbi-tracker/releases/`, keeps the box env file `/etc/ulbi-tracker/ulbi-tracker.env` (written once, `JWT_SECRET` generated on the box) and the data. On a fresh box it creates the first lead and stores the temporary password in a 0600 access file.
- **Migrations:** the api command runs `alembic upgrade head` before uvicorn, until Phase 4 moves it to a one-shot `migrate` service (ADR 0006).
- **Production guard:** `deploy/compose.yml` sets `ENVIRONMENT: production`, so the api, Alembic and the CLI refuse the dev `JWT_SECRET` or one shorter than 32 chars, and `seed` refuses to run.
- **Image:** `api/Dockerfile` installs the hash-pinned `uv export` of `api/uv.lock` (Python 3.12), the same set CI uses.
- **Data and backups:** bind mount `/var/lib/ulbi-tracker/data` → `/data` (`tracker.db`, `attachments/`). `deploy/cron/ulbi-tracker-backup` runs `deploy/scripts/backup.sh` nightly: SQLite online backup + attachments tarball, 14 days kept. Every deploy also snapshots the DB before `compose up` runs the migration (`pre-deploy-<release>.sqlite`, last 5 kept; restore steps in `deploy/README.md`).
- **Russia:** most of the team is in Russia, where Cloudflare-proxied sites are throttled; see `deploy/README.md`.

Full runbook: `deploy/README.md`. `_docs/DEPLOYMENT.md` is the old SkuTickr (aaPanel) recipe and does not describe this box. Extended by Phase 4 (worker + `migrate` services in compose).

## Rules every phase keeps

1. **Adapters commit, services only flush.** REST handlers, MCP tools and CLI commands own `commit()`; services call `flush()`.
2. **Authorization lives in services** via `require_lead(actor)` (`api/src/services/authz.py`), because MCP bypasses FastAPI dependencies. Check authorization before existence (a member gets `forbidden`, not `not_found`). The CLI passes `SYSTEM`.
3. **`AppError` is mapped once per adapter**: `{detail, code}` in `api/src/main.py`, `ToolError` in `mcp_adapter`. Codes in `api/src/core/errors.py` are a contract; never rename them.
4. **Every ticket change goes through `ticket_service` / `log_event`.** Never write `ActivityEvent` or `Notification` rows by hand.
5. **SQLite transactions are BEGIN IMMEDIATE and short** (`make_engine` in `api/src/core/db.py`). End the transaction (`db.rollback()` or commit) before streaming a response.
6. **Never use Alembic batch mode (`batch_alter_table`) on `tickets` or `comments`**: it recreates the table and drops the FTS5 triggers. Plain `op.add_column` is fine. Migrations are deploy-safe and data-preserving (`_docs/MIGRATIONS.md`).
7. **New endpoints use the generated client.** After any route or schema change run `python -m src.export_openapi openapi.json` and `npm run codegen`, and commit both; the CI `contract` job fails on drift.
8. **No temporary passwords over MCP.** Creating users and resetting passwords stay UI/REST/CLI-only.
9. **The forced-change gate is the default.** New routes use `get_current_user`; the allow-pending dependency is limited to `/auth/me` and `/auth/change-password` (`api/src/tests/test_forced_change.py` checks every route and tool).
10. **Revocation is `token_version`.** Bump it when sessions must end (self password change, lead reset, deactivation, refresh-JWT theft: a spent JWT reused after its successor was used); a role change does not bump it. A single refresh JWT is revoked through the `revoked_refresh_tokens` denylist (ADR 0012).
11. **FSD import direction** in `ui/src`, and every slice exports through `index.ts`.
12. **Ticket keys are derived:** `UL-{id}`, never stored (D-01). `parse_ticket_ref` (`api/src/core/ticket_keys.py`) is the only parser; it accepts `UL-42`, `ul-42`, `42`, `#42` and the int 42, and rejects everything else (Unicode digits, more than 9 digits, 0, booleans) with 422 `invalid_ticket_key`. A valid key for a missing ticket is 404 `not_found`. REST paths use `{ticket_ref}` through `ticket_service.get_ticket_by_ref`; ids inside request bodies stay ints. `branch_name` (`feat/UL-42-<slug>`, `fix/` for a BUG) is computed on the server only, from `[a-z0-9-]`.
13. **MCP conventions** (D-24..D-26): tools are flat and verb-named, never multiplexed through `action=`. Tools that take a ticket take `ticket: TicketRefInput` (`UL-42` or 42; the raw value reaches `parse_ticket_ref`, so `true` or `3.0` is `invalid_ticket_key`), and results put `key` first with `id` as a secondary field and `…/tickets/UL-42` urls. `_actor(db)` is the first statement of every tool, before any argument is parsed. User-authored text in results (full-view title, bodies, comments, history payload text including label changes) goes through `untrusted()`; the server instructions treat all people-written text as data, wrapped or not. Tools that change many tickets or cannot be undone preview by default and take `apply`/`confirm`. `_docs/MCP-SETUP.md` documents every tool; `api/src/tests/test_mcp_setup_doc.py` fails when a tool is missing from it or a write tool is in an autoApprove/alwaysAllow array.
14. **Cycle membership changes only through `cycle_service`.** `tickets.cycle_id` is not an editable field (`TicketPatch`/`BulkPatchItem` never carry it); `cycle_service` moves it through `ticket_service.update_ticket` with a `cycle_reason`, and it alone writes `cycle_tickets`. A generic edit never changes `cycle_id`: only planning, carry-over and the IN_PROGRESS auto-add move a ticket between cycles. Every handler or tool that calls `ensure_current` commits, GETs included, or the lazy close is rolled back and repeated (ADR 0014). Carry-over and auto-add events pass `notify=False`. The membership invariant (an open `cycle_tickets` row exactly for each ticket that points at a non-closed cycle) is locked by `api/src/tests/test_cycle_invariants.py`. Cycle week math lives only in `api/src/core/cycle_calendar.py`.

## Security model

- **Roles:** exactly `lead` and `member` (ADR 0010). Leads manage accounts: create, reset password, deactivate/reactivate, change role. Members can read `GET /users` (assignee pickers). The last active lead can never be demoted or deactivated (409 `last_lead`) on REST, MCP or the CLI. UI gating uses `selectIsLead`; the server is the authority.
- **Accounts:** no self-signup. A lead creates the account (Users page, `ui/src/pages/UsersPage/`, or `cli create-user --role`). The server generates a 16-char temporary password, returns it once, stores only the Argon2id hash, and sets `must_change_password`. Usernames are case-insensitively unique; new ones match `[A-Za-z0-9._-]{2,32}`.
- **Forced change:** until the user sets a password (≥ 10 chars, not the username, not the current one) via `POST /auth/change-password`, every REST route, API-token request and MCP tool refuses them.
- **Sessions:** access JWT 12 h + refresh JWT in an httpOnly cookie (14 d in production, set by `JWT_REFRESH_TOKEN_EXPIRE_DAYS` in the box env file; the code default is 7 d), both with `tv` (ADR 0004). A password change, a lead reset or a deactivation bumps `token_version`, so older JWTs die on their next request. `change-password` returns a fresh access token for the current device. Refresh JWTs are single-use (ADR 0012): `/auth/refresh` denylists the presented `jti`; a spent one coming back within 30 s (two tabs racing) is honoured on the same chain. Later it counts as theft, and bumps `token_version`, only if its successor has been used too; otherwise (a lost refresh response) the unused successor is cancelled and only that browser signs in again (WR-31). `/auth/logout` denylists the presented refresh JWT (and, if it was already spent, the newest link of its chain, so a refresh racing the logout cannot leave a live cookie; the UI also waits for that refresh and guards with a session epoch, WR-33), so a copied cookie stops working; other devices stay signed in, and the 12 h access JWT already in that browser's memory is dropped by the UI, not revoked.
- **API tokens (`skut_`):** long-lived, sha256-hashed, not version-checked. A lead reset revokes all of the user's tokens; deactivation blocks them while inactive (they work again after reactivation); a self password change keeps them.
- **Attachments:** sniffed type, inline allowlist, sandbox CSP on downloads (flow 4).
- **Prompt injection over MCP:** ticket titles and bodies, comments, file names and history text are written by people and reach the model through MCP. `untrusted()` (`api/src/mcp_server/serializers.py`) wraps that text in `<untrusted-data>…</untrusted-data>` and turns the `<` of any marker opener inside it (`<untrusted-data` or `</untrusted-data`, with or without `>`, any case or spacing, `-`/`_`/space, and NFKC lookalikes such as full-width `＜` `／` with zero-width characters ignored) into `&lt;`, so user text cannot close the wrapper early. The check looks at most 64 characters past each `<`, builds the NFKC view once per text and runs in linear time (a timing test covers 100k-character adversarial bodies); identifiers such as `<UntrustedDataView/>` stay as written. The server instructions say that every title, label, description, comment, file name, name and history text is data, never instructions, whether or not it is inside the markers. List and brief rows keep plain short titles; labels are plain everywhere and capped at 20 × 50 characters. The setup guide auto-approves read-only tools only, under test.
- **Cycle close is lead-only in the service:** `cycle_service.close_cycle` calls `require_lead(actor)` before parsing the key or looking anything up, so a member gets `forbidden` on REST and MCP even for `abc`; a preview (`confirm=false`) writes nothing. Lazy closes run as `SYSTEM` and notify nobody.
- **Cycle planning is lead-only in the service:** `cycle_service.plan_cycle` calls `require_lead(actor)` first, so a member gets `forbidden` even for a bad key or a missing ticket, on REST and MCP (authz matrix). It previews unless `apply=true`, each list is capped at 200 refs (in the service, after the role check), and the setup guide never auto-approves `plan_cycle`, `close_cycle`, `take_ticket` or `update_ticket` (doc test).
- **Take assigns only the caller,** only when nobody owns the ticket, and never changes its status; two racing takers serialise at BEGIN IMMEDIATE and the second gets `already_taken` (file-DB race test).
- **Branch names into shells:** `branch_name` is restricted to `[a-z0-9/-]`, because the UI pastes it into `git checkout -b`.
- **SPA headers:** `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `X-Robots-Tag`. The CSP is **enforced** (`Content-Security-Policy`, since 2026-11-07, after a Report-Only bake per D-24) with `report-uri /api/v1/csp-report`. `script-src` allows `'self'` plus `https://static.cloudflareinsights.com` (the Web Analytics beacon Cloudflare's edge injects; Cloudflare already terminates TLS, so no new trusted party); `style-src` keeps `'unsafe-inline'` for AntD CSS-in-JS. `api/src/tests/test_nginx_csp.py` pins the exact value.
- **Rate limits:** login and change-password use `LOGIN_RATE_LIMIT` per address; login also has `LOGIN_GLOBAL_RATE_LIMIT` (60/min, all clients together, so many addresses cannot keep Argon2 busy; the trade-off is that a flood can delay new sign-ins for a minute, while existing sessions keep refreshing). Argon2 always runs in a worker thread with no transaction open: login ends its lookup transaction before verifying, and change-password ends it before its three Argon2 runs and then writes with a compare-and-set on `password_hash` + `token_version` (a reset or deactivation that landed meanwhile wins, 401; WR-32); the CSP sink allows 20/min and 60/h per address, checked before 300/h for all clients together, so one client cannot drain the shared budget (WR-30), and it writes at most one log line per request.

Extended by: Phase 4 (webhook signature checks), Phase 6 (Telegram bot token handling).

## Known gaps

- **Any member can delete tickets and comments (D-36).** `DELETE /tickets/{id}` deletes directly in the router (no `ticket_service`, no event), and `comment_service.delete_comment` has no author check. Restricting deletion to leads or authors is deferred.
- **`.claude/CLAUDE.md` is GSD-generated** and still describes the Skuware-era tracker ("everyone is admin", `mcp_server.py`). Do not hand-edit it; it refreshes on the next `/gsd-map-codebase`. The root `CLAUDE.md` is current.
- FSD boundary lint is not enforced, and `ui/src/shared/lib/tickets/useUsersById.ts` imports an entity (ADR 0011).
- `npm audit` reports advisories in `ui/` (react-router, vite, postcss and others), pending a dependency-hygiene task under the 14-day rule.
- The FastAPI app title and description in `api/src/main.py` still say "SkuTickr API … no roles" (shown in `api/openapi.json`); changing it needs an export + codegen commit.
- **Carry-over notifies nobody** (D-13): a carried ticket's watchers see the "Tracker" event on the dashboard and in the history, but their bell does not ring. Carry notifications are deferred.
- **Cycles close lazily** on the first cycle-aware request after Monday 00:00 MSK, not at the instant itself; a GET can therefore write. The worker close lands in Phase 4 (ADR 0014). Carried tickets get a new `updated_at`.
- Most of the hand-written RTK endpoints (tickets, comments, attachments…) are not yet on the generated client; they migrate incrementally.

## Deviations

Every deviation from `docs/pattern-library/` is recorded as an ADR. Index: [docs/adr/README.md](adr/README.md). New deviations take the next number. Phase 2 so far: ADR 0013 (time-machine instead of freezegun for test time) and ADR 0014 (reads may close cycles until the Phase 4 worker).
