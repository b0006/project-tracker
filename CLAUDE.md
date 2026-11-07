# Project Tracker

Lean, anti-Jira task tracker for team **ulbi-project-group-12** (the lead plus 8 teammates, most of them in Russia). A brownfield fork of SkuTickr. Repo: `ulbi-project-group-12/project-tracker`. Live at **https://ulbi.soadap.com** on the shared DigitalOcean droplet, behind Cloudflare and the shared Caddy edge. Deploy with `deploy/scripts/deploy.sh` (runbook: `deploy/README.md`). MCP and the REST API are the main surfaces (most of the team works through AI clients); the web UI must still do everything.

**Source of truth for the design:** [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) (components, data model, request flows, deploy topology, rules, known gaps) and the ADR index [`docs/adr/README.md`](./docs/adr/README.md). Conventions: `docs/pattern-library/`; every deviation is an ADR. Planning state: `.planning/` (GSD).

## Architecture summary

```
api/   FastAPI + SQLAlchemy 2 async + SQLite (WAL, FTS5) + Alembic; MCP server at /mcp
  src/core/        config (prod guard), db (BEGIN IMMEDIATE), deps (auth), errors (AppError codes), security
  src/services/    business rules shared by REST, MCP and CLI (user, auth, ticket, comment, search, attachment, cycle, report, team_query, mentions, authz, event_logger)
  src/api/v1/      REST adapters        src/mcp_server/   MCP package (server, auth, serializers, tools/)
  src/cli.py       Typer CLI            alembic/versions/ 0001..0011
ui/    React 19 + Vite 7 + AntD 6 + RTK Query, FSD; generated client in src/shared/api/generated/
deploy/  compose.yml, edge/ulbi.caddy, scripts/ (deploy, backup, edge install, dns), cron/
docs/    ARCHITECTURE.md, adr/, pattern-library/      _docs/  MIGRATIONS.md, MCP-SETUP.md (Russian)
```

- **Roles:** exactly `lead` and `member` (`users.role`). Leads manage accounts (create, reset password, deactivate/reactivate, change role). Members do everything else. The last active lead can never be demoted or deactivated (`last_lead`).
- **Accounts:** no self-signup. A lead creates the account on the Users page or with `python -m src.cli create-user --role`. The server generates a one-time temporary password (shown once, only the Argon2id hash is stored) and sets `must_change_password`. Until the user sets their own password, every route, API-token request and MCP tool refuses them.
- **Usernames** are kept as typed but unique case-insensitively; new ones match `[A-Za-z0-9._-]{2,32}`. Login is `{username, password}`; no email, no SMTP.
- **Sessions:** access JWT (12 h) + refresh JWT (7 d by default, 14 d in production; httpOnly cookie, single-use with a denylist, ADR 0012), both carrying `tv` = `users.token_version`. Password change, lead reset and deactivation bump it, so old sessions die immediately (ADR 0004).
- **API tokens** (`skut_…`, Settings → API tokens): sha256-hashed, used for MCP and scripts. A lead reset revokes them; deactivation blocks them; a self password change keeps them.
- **MCP** (`api/src/mcp_server/`, mounted at `/mcp`): 23 tools, final for Phase 3 (D-24 bounds the surface at 18–25; `test_mcp.py` locks the names), including the report tools `draft_weekly_report`, `submit_weekly_report`, `team_report` and the team tools `team_status`, `spec_progress` (with `my_work` extended), every write attributed to the token owner. No delete tools, no user-creation or password-reset tools. `set_user_role`, `set_user_active`, `plan_cycle`, `close_cycle` and `team_report` (read-only) are lead-only; `plan_cycle` (`apply`), `close_cycle` (`confirm`) and `submit_weekly_report` (`confirm`) are the preview/confirm tools. Conventions: flat verb-named tools (no `action=`), `ticket` arguments that take `UL-42` or 42 (typed `TicketRefInput`: the raw value reaches `parse_ticket_ref`, so `true` or `3.0` is `invalid_ticket_key`, never ticket 1 or 3), key-first results, `_actor(db)` first in every tool, user text wrapped by `untrusted()` in `<untrusted-data>` markers, preview by default with `apply`/`confirm` for bulk or irreversible tools. Team setup guide: `_docs/MCP-SETUP.md` (Russian); `test_mcp_setup_doc.py` fails if a tool is missing from it or a write tool is auto-approved there.
- **Tickets:** keys `UL-42` derived from `tickets.id` (never stored; `api/src/core/ticket_keys.py`, `parse_ticket_ref` is the only parser). Ids are never reused, even after a delete: `ticket_service.create_ticket` assigns them from the one-row `ticket_key_watermark` table (0010). REST paths and MCP tools accept `UL-42`, `ul-42`, `42` and `#42`; ids inside request bodies stay ints. `branch_name` (`feat/UL-42-<slug>`, `fix/` for a BUG) is computed server-side; enums in `api/src/core/enums.py` (area `FRONTEND | BACKEND | FULLSTACK | INFRA | DESIGN | QA | DOCS | TRACKER`, status `IDEA / BACKLOG / TODO / IN_PROGRESS / IN_REVIEW / BLOCKED / DONE / WONTFIX`), mirrored by hand in `ui/src/entities/Ticket/model/types.ts`. Multi-assignee, watchers, in-app notifications only, FTS5 search, attachments up to 25 MB with clipboard-paste screenshots.
- **Cycles:** every ISO week in `TEAM_TZ` (default Europe/Moscow) is a cycle keyed like `2026-W46` (`api/src/core/cycle_calendar.py`; 2026-W53 is followed by 2027-W01), planned Monday–Friday, windowed Monday 00:00 → Monday 00:00. Nobody creates or closes them: `cycle_service.ensure_current` runs on every cycle-aware request, closes due cycles oldest first and carries unfinished tickets into the successor (never into empty past weeks) as `SYSTEM`, with `CYCLE_CHANGE` events and no notifications (ADR 0014; the Phase 4 worker takes over). A lead plans the current or next week with a preview (`POST /cycles/{cycle}/plan {add, remove, apply}` / `plan_cycle`; writes only with `apply=true`) and may close the active week early (`POST /cycles/{cycle}/close` / `close_cycle`, preview unless `confirm=true`). Any member takes an unassigned ticket (`POST /tickets/{ticket_ref}/take` / `take_ticket`; list: `GET /cycles/{cycle}/unassigned`). A status change into IN_PROGRESS adds the ticket to the active week (`cycle_service.auto_add`, reason `auto_add`). Ticket responses carry `cycle_key`, `added_mid_cycle` and `carry_count` (MCP rows: `cycle`, `added_mid_cycle`, `carry_count`), and ticket reads run `ensure_current`. Tables `cycles` (one active, partial unique index), `cycle_tickets` (membership history) and `tickets.cycle_id` (current pointer). Codes: 422 `invalid_cycle_key` and `invalid_plan`; 409 `cycle_not_active`, `cycle_read_only`, `already_taken` and `ticket_closed`.
- **Friday report:** `GET /reports/me?cycle=current|previous|<key>`, `PUT /reports/{report_id}` (autosave with `revision`), `POST /reports/{report_id}/regenerate` (`{revision}`, like every write), `POST /reports/{report_id}/submit` (`confirm`), and MCP `draft_weekly_report` / `submit_weekly_report`, all over `report_service`. The draft is deterministic, from the STATUS_CHANGE events in the cycle window on tickets assigned to the member (no LLM); «Сложности» starts empty. Submissions (`weekly_report_submissions`) are append-only, enforced by DB triggers that `tests/conftest.py` mirrors. The current and the previous week are editable, older weeks read-only, a week after the active one is 422 `invalid_cycle_key`; another user's report is 404. Codes: 409 `stale_draft`; 422 `unknown_ticket_keys` (body field `keys`), `problems_required`, `report_too_long`. **Team report (lead only, `require_lead` first in the service):** `GET /reports/team?cycle=` and MCP `team_report` return `{submitted}/{expected}` (active members only; leads are in the text, never in the count), the missing members with `has_draft`, and `team_text` built from each latest submission's stored `rendered_text`, members then leads; `POST /reports/team/drafts {cycle}` (`create_missing_drafts`) drafts for members who have none, never overwriting. The tracker never posts the report; the lead copies it (UI `/report/team`).
- **Team views:** `team_query_service` is the one read model (computed on read) behind `GET /team/status`, `GET /me/work`, `GET /specs/progress` and MCP `team_status`, `my_work`, `spec_progress`, so REST and MCP return the same data. People in name order with current / in-review / blocked tickets, last active by `TEAM_TZ` day, Free + a suggested unassigned cycle ticket; stuck tickets (no status change for `STUCK_AFTER_DAYS`, default 3, team days; flagged on tickets only); cycle progress (done / total without WONTFIX) and `spec:*` progress. No per-person counts, scores or rankings anywhere. My work is the caller's own: this week's tickets, unread mentions of the last 14 days, the report status (never creates a draft). Phase 4 fills `open_prs`, `prs_waiting_review` and `reviews`.
- **Errors:** services raise `AppError` (`api/src/core/errors.py`); REST returns `{detail, code}` plus the error's additive `extra` fields (ADR 0015), MCP returns `ToolError("… (code: …)")`. Codes are a contract. A malformed ticket key is 422 `invalid_ticket_key` (`UnprocessableError`); a valid key for a missing ticket is 404 `not_found`.

## Public routes

Everything requires auth except: `GET /api/v1/health`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `POST /api/v1/csp-report`. A user with a pending forced change can additionally use only `GET /api/v1/auth/me` and `POST /api/v1/auth/change-password`.

## Hard invariants

- **FSD import direction in `ui/src`:** `app → pages → widgets → features → entities → shared`. Never reverse. Import other slices only through their `index.ts`.
- **Cycle membership changes only through `cycle_service`**, which moves `tickets.cycle_id` via `ticket_service.update_ticket(..., cycle_reason=...)` and alone writes `cycle_tickets`; `cycle_id` is never an editable ticket field. Every handler or tool that calls `ensure_current` commits, GETs included, or the lazy close is rolled back.
- **Every ticket change goes through `ticket_service` / `log_event`** (`api/src/services/event_logger.py`), from REST, MCP and (later) webhooks. Never write `ActivityEvent` or `Notification` rows by hand.
- **Adapters commit, services only flush.** REST handlers, MCP tools and CLI commands own `commit()`.
- **Authorization lives in services:** `require_lead(actor)` from `api/src/services/authz.py`, checked before existence. MCP bypasses FastAPI dependencies, so a router-only check is a hole. The CLI passes `SYSTEM`.
- **New routes use `get_current_user`** (forced-change gate). `get_current_user_allow_pending` is only for `/auth/me` and `/auth/change-password`.
- **No temporary passwords over MCP.** Creating users and resetting passwords stay UI/REST/CLI-only.
- **Attachments** are stored by UUID, never by original name; served by sniffed type, inline only for PNG/JPEG/GIF/WebP, with `nosniff` and a sandbox CSP.
- **SQLite transactions are BEGIN IMMEDIATE and short.** End the transaction before streaming a response.
- **Migrations are deploy-safe and data-preserving** (`_docs/MIGRATIONS.md`). **Never use Alembic batch mode (`batch_alter_table`) on `tickets` or `comments`**: it drops the FTS5 triggers. Plain `op.add_column` is fine (a FK column needs a raw `ALTER TABLE … ADD COLUMN … REFERENCES`, see 0009). Next revision is `0012_<slug>.py`.
- **Contract:** after changing any route or schema, export the OpenAPI schema and run codegen, and commit both; the CI `contract` job fails on drift. Never hand-edit `ui/src/shared/api/generated/`.
- **No secrets in the repo or in docs.** Name env var keys only; never copy `.env` values or tokens.
- **iCloud Drive:** `api/.venv` → `.venv.nosync` and `ui/node_modules` → `node_modules.nosync` are symlinks so iCloud does not sync them. Never delete or replace the symlinks, never commit them (both are gitignored).

## Quick commands

```bash
# Backend (from api/)
cd api
.venv/bin/python -m pytest -q                       # full suite
uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .   # the version CI locks
.venv/bin/alembic upgrade head                      # also: alembic current | check | heads | downgrade -1
.venv/bin/uvicorn src.main:app --reload --port 8100

# UI
npm --prefix ui test                                # vitest
npm --prefix ui run lint                            # ESLint flat config
npm --prefix ui run build                           # tsc -b + vite build
npm --prefix ui run dev                             # http://localhost:5173

# Contract (after any route/schema change), then commit both files
cd api && .venv/bin/python -m src.export_openapi openapi.json && cd ..
npm --prefix ui run codegen

# CLI (locally from api/, or on the box via `docker compose ... exec api`, see deploy/README.md)
python -m src.cli create-user --username <u> --name "<Name>" --role member   # prints a one-time temp password
python -m src.cli reset-password --username <u>                               # new temp password, sessions + API tokens revoked
python -m src.cli set-role --username <u> --role lead|member                  # recovery; never removes the last lead
python -m src.cli seed                                                        # dev only, refused when ENVIRONMENT=production
```

Local setup (venv, `.env` from `.env.example`, Docker dev compose): `README.md`.

## CI

`.github/workflows/ci.yml` runs on every push to main and every PR, three independent jobs:
- **api:** `uv sync --locked`, ruff check + format, migrations (`upgrade head` on an empty DB, `alembic check`, exactly one head), pytest.
- **ui:** `npm ci`, ESLint, vitest, `tsc -b` + `vite build`.
- **contract:** export `api/openapi.json`, regenerate the client, `git diff --exit-code`.

Dependencies: Python from `api/uv.lock` (the Docker image installs the same hash-pinned set), npm from `ui/package-lock.json`. Supply-chain rule: no tool release younger than ~14 days, exact pins.

## Deploy

`deploy/scripts/deploy.sh --dry-run` shows the plan; `deploy/scripts/deploy.sh` ships a release over ssh to the shared droplet (compose project `ulbi-tracker`, `deploy/compose.yml`). Path: Cloudflare → Caddy edge site (`deploy/edge/ulbi.caddy`, alias `ulbi-web`) → nginx in the UI image (`ui/nginx.conf`: SPA, CSP, security headers, `/api` + `/mcp` proxy) → api container. The api command runs `alembic upgrade head` before uvicorn (until Phase 4). `ENVIRONMENT: production` in compose makes the api refuse a weak `JWT_SECRET` and refuse `seed`. Data lives in `/var/lib/ulbi-tracker/data` with nightly backups. Follow the box contract: one edge site file, never touch the edge or other projects. Deploy only when asked.

## Calling the live API

```bash
BASE=https://ulbi.soadap.com/api/v1
TOKEN=...   # your personal skut_ token from Settings → API tokens; never commit or paste it

curl -s -H "Authorization: Bearer $TOKEN" "$BASE/auth/me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/tickets?view=active&assignee=me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/dashboard"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/team/status"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/me/work"
curl -s -X POST "$BASE/tickets" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"...", "area":"FRONTEND", "type":"TASK", "assignees":[2]}'
```

`/tickets` filters: `area`, `status` (CSV), `assignee_id`, `assignee=me`, `reporter=me`, `watcher=me`, `label`, `type`, `priority`, `q`, `view=active|backlog|archive`, `cycle=current|next|none|<key>` (`none` = no cycle or a closed one), `order=-updated_at`, `limit`, `offset`. MCP endpoint: `https://ulbi.soadap.com/mcp/` (trailing slash).

## Key file paths

| What | Path |
|---|---|
| App, error handler, MCP mount | `api/src/main.py` |
| Auth dependencies, `check_session`, token touch | `api/src/core/deps.py` |
| JWT (`tv`), Argon2id, temp passwords | `api/src/core/security.py` |
| Error codes | `api/src/core/errors.py` |
| Settings + production guard | `api/src/core/config.py` |
| Engine, BEGIN IMMEDIATE | `api/src/core/db.py` |
| Accounts, roles, last-lead guard | `api/src/services/user_service.py`, `api/src/services/authz.py` |
| `log_event` + notification fan-out (read before any ticket work) | `api/src/services/event_logger.py` |
| Ticket / comment / search services | `api/src/services/ticket_service.py`, `comment_service.py`, `search_service.py` |
| Attachment serving policy | `api/src/services/attachment_service.py` |
| MCP tools and auth | `api/src/mcp_server/tools/`, `api/src/mcp_server/auth.py` |
| CLI | `api/src/cli.py` |
| Migrations (latest `0011_reports_and_mentions.py`) | `api/alembic/versions/` |
| Cycles: lazy lifecycle, close, carry-over, history, plan, take, auto-add, `?cycle=` filter | `api/src/services/cycle_service.py`, `api/src/api/v1/cycles.py`, `api/src/mcp_server/tools/cycles.py` |
| Cycle membership invariant test | `api/src/tests/test_cycle_invariants.py` |
| Friday report: draft, save, regenerate, submit, validation, status | `api/src/services/report_service.py`, `api/src/api/v1/reports.py`, `api/src/mcp_server/tools/reports.py` |
| Report channel format, `UL-n` key regex, Russian date range (pure) | `api/src/core/report_format.py` |
| Team read model: team status, stuck, cycle and spec progress, my work | `api/src/services/team_query_service.py`, `api/src/api/v1/team.py`, `api/src/mcp_server/tools/team.py` |
| ISO-week math in `TEAM_TZ` (pure) | `api/src/core/cycle_calendar.py` |
| Ticket keys `UL-42`, `branch_name` (pure) | `api/src/core/ticket_keys.py` |
| Route-by-route forced-change and role matrices | `api/src/tests/test_forced_change.py`, `api/src/tests/test_authz_matrix.py` |
| RTK Query base (refresh, 403 handling) | `ui/src/shared/api/rtkApi.ts` |
| Error copy map | `ui/src/shared/api/getErrorCode.ts` |
| Generated client / codegen config | `ui/src/shared/api/generated/trackerApi.ts`, `ui/openapi-config.mjs` |
| Auth guard, lead-only routes | `ui/src/app/providers/router/AuthGuard.tsx`, `RequireLead.tsx` |
| Role selector | `ui/src/entities/User/model/selectors.ts` (`selectIsLead`) |
| Users admin page | `ui/src/pages/UsersPage/` |
| My work (Home `/`; `/dashboard` redirects here) and its cards | `ui/src/pages/MyWorkPage/`, `ui/src/widgets/MyWork/` |
| Team page (`/team`) | `ui/src/pages/TeamPage/`, `ui/src/widgets/TeamView/`, `ui/src/entities/Team/` |
| My report (`/report`) and the report editor (autosave, regenerate, submit) | `ui/src/pages/ReportPage/`, `ui/src/features/EditReport/`, `ui/src/entities/Report/` |
| Team report (`/report/team`, lead only) | `ui/src/pages/TeamReportPage/` |
| App shell (phone Drawer below `md`), sidebar, header | `ui/src/widgets/AppShell/`, `ui/src/widgets/Sidebar/`, `ui/src/widgets/Header/` |
| CSP and security headers | `ui/nginx.conf` |

## See also

- [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) and [docs/adr/README.md](./docs/adr/README.md): the design and its recorded deviations.
- [deploy/README.md](./deploy/README.md): deploy, rollback, logs, backups, the Russia/Cloudflare note.
- [_docs/MIGRATIONS.md](./_docs/MIGRATIONS.md): writing migrations, backups and restores.
- [_docs/MCP-SETUP.md](./_docs/MCP-SETUP.md): MCP client setup for the team (Russian).
- [CHANGELOG.md](./CHANGELOG.md), [README.md](./README.md).
- `_docs/DEPLOYMENT.md` is the historical SkuTickr recipe for a different server; it does not describe this deployment.
- `.claude/CLAUDE.md` is generated by GSD from `.planning/codebase/`; do not hand-edit it. Where it disagrees with this file or `docs/ARCHITECTURE.md`, those win.
