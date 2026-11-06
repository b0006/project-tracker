# Project Tracker

Jira-lite ticket tracker for team **ulbi-project-group-12** (~9 people), based on SkuTickr (built for Skuware, Apr 2026). Single access level (everyone is admin), no roles, no sprints yet. Repo: `ulbi-project-group-12/project-tracker`. Live at https://ulbi.soadap.com on the shared DigitalOcean droplet behind the Cloudflare-proxied Caddy edge. Deploy with `deploy/scripts/deploy.sh`; see `deploy/README.md`. Most of the team is in Russia, so Cloudflare throttling there is a known risk.

Roadmap and rationale: `../skutickr-team-plan.md` (outside this repo).

## Why it exists

TODOs were scattered across `ui/TODO.md`, `ui/CHANGELOG.md`, chat. The non-tech PM had nowhere to file bug reports with screenshots. Claude Code couldn't read/write ticket state programmatically. SkuTickr fixes all three.

## Architecture at a glance

```
SkuTickr/
├── api/            FastAPI + SQLAlchemy + SQLite (FTS5) + Alembic — single service
├── ui/             React 19 + Vite + AntD + RTK Query + FSD (forked from Skuware ui/)
├── _docs/          MIGRATIONS.md, DEPLOYMENT.md
├── docker-compose.yml      prod (image-baked src)
└── docker-compose.dev.yml  dev override (bind-mounts src for HMR + anonymous /app/node_modules)
```

- **Auth**: access JWT (12h) + refresh JWT (7d in httpOnly cookie). Same dual-token shape as Skuware `auth_service`, minus Redis sessions and impersonation. **Argon2id** passwords (matches Skuware `services/shared/shared/auth/password.py`).
- **Everyone is admin**: no roles, no permission checks. If you're logged in, you can do anything.
- **Username, not email**: `users.username` is a free-form string (loose regex `^\S+$`); login is `{username, password}`. No email format enforcement, no SMTP.
- **Area is an enum**, not a table: `FRONTEND | BACKEND | FULLSTACK | INFRA | DESIGN | QA | DOCS | TRACKER`. It is mirrored in `ui/src/entities/Ticket/model/types.ts`, so keep the two in sync. Ticket IDs are global `#42`.
- **Status enum**: `IDEA / BACKLOG / TODO / IN_PROGRESS / IN_REVIEW / BLOCKED / DONE / WONTFIX`.
  - Backend "view" filter shortcuts: `view=current` (TODO/IN_PROGRESS/IN_REVIEW/BLOCKED), `view=icebox` (IDEA/BACKLOG), `view=archive` (DONE/WONTFIX).
- **Multi-assignee**: `tickets.assignees` is a M2M (`ticket_assignees` table). 0..N users per ticket.
- **Watchers**: assignee(s) + reporter auto-watch on create/reassign; anyone can click Watch in the sidebar to subscribe. All watchers get in-app notifications on any ticket change.
- **Notifications = in-app bell only** (no email). `Notification(user_id, event_id, read_at)` pointing at an existing `ActivityEvent` row — zero duplication.
- **Attachments**: 25 MB cap, any type, **clipboard-paste screenshots** (essential for QA). Files stored by UUID under `/data/attachments/`; original name only used for `Content-Disposition`. Served auth-gated via `/api/v1/attachments/{id}` (browsers can't pass Bearer on `<img src>`, so the UI fetches as blob and renders from object URLs).
- **Search**: SQLite FTS5 over `tickets(title, body_md)` + `comments(body_md)` with sync triggers.
- **API tokens**: any user can issue API tokens in Settings → API tokens. Tokens are sha256-hashed in DB, prefixed `skut_`, accepted alongside JWTs by `get_current_user`.
- **MCP** (`api/src/mcp_server.py`, mounted at `/mcp` in `main.py`): streamable HTTP. Bearer = the user's `skut_` token, also accepted as `/mcp/t/<token>/` for header-less clients (those paths are filtered from the access log). Writes are attributed to the token owner. There is no fallback identity and there are no delete tools. Tools go through `ticket_service` and `log_event`, the same as REST. Raise `ToolError` (it subclasses the SDK's), or the model only sees "Error executing tool". ⚠ `main.py`'s lifespan must enter `mcp.session_manager.run()`. Client setup for the team, in Russian: `_docs/MCP-SETUP.md`.

## Pages (current shape)

| Page | Path | Notes |
|---|---|---|
| Dashboard | `/dashboard` | My open tickets + my recent activity + watched-ticket updates + stats |
| Board | `/board` | 4-column Kanban (TODO / IN_PROGRESS / IN_REVIEW / BLOCKED). Status changes via per-card dropdown (no drag in v1). |
| Backlog | `/backlog` | Filterable table. **Active / Unscheduled segmented toggle** at top — Active = view=current, Unscheduled = view=icebox. URL-driven filters serve as bookmarkable saved views. |
| Archive | `/archive` | DONE + WONTFIX tickets |
| Ticket detail | `/tickets/:id` | Title + body markdown (with `#42` autolinks), attachments gallery, comments + ActivityTimeline; sidebar with status/priority/type/area/assignees/labels/watchers/watch toggle |
| Users | `/users` | List + create + deactivate |
| Settings | `/settings` | Profile (edit username + display name), change password, API tokens (issue/revoke) |

**Removed in 0.5.x:** the standalone `/icebox` page (folded into Backlog's segmented toggle), Bug/Feature/Task/Idea body templates, the "Open ticket after create" toggle (Create now always navigates to the new ticket).

**Sidebar:** Dashboard · Board · Backlog · Archive · Users · Settings (6 items).

## Hard invariants

- **FSD import direction in `ui/`**: `app → pages → widgets → features → entities → shared`. Never reverse.
- **Every slice exports via `index.ts`**. No deep imports across slice boundaries.
- **Notification fan-out is centralized**: `event_logger` writes the `ActivityEvent` AND fans out `Notification` rows to `{assignees, reporter, watchers} - {actor}`. **Never write `ActivityEvent` rows by hand** — go through `log_event(...)` so notifications stay correct.
- **Attachment files stored by UUID**, never by original name. Original name lives in the `filename` column for the download header only.
- **No self-signup**. Users are created by any existing user via the Users page. First user via CLI: `python -m src.cli create-user ...`.
- **No public access**: all routes except `/health`, `/auth/login`, `/auth/refresh` require auth.
- **Migrations are deploy-safe and data-preserving** — see [`_docs/MIGRATIONS.md`](./_docs/MIGRATIONS.md). Always backfill before dropping; the canonical example is migration 0003 (email→username + assignee_id→ticket_assignees).

## Quick commands

```bash
# From SkuTickr/ — local dev
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build  # bind-mounted src + HMR
docker compose up -d --build                                                # prod-like (src baked into image)

# CLI (after api is running)
docker exec -it skutickr-api python -m src.cli create-user \
  --username andrey --name "Andrey" --password 'real-password'

docker exec -it skutickr-api python -m src.cli reset-password \
  --username andrey --password 'new-password'

docker exec -it skutickr-api python -m src.cli seed         # dev demo users + tickets

# Tests
docker exec -it skutickr-api pytest                         # 25 tests
docker exec -it skutickr-ui npm test                        # vitest scaffolded, no tests yet

# Migrations
docker exec -it skutickr-api alembic current
docker exec -it skutickr-api alembic upgrade head
docker exec -it skutickr-api alembic downgrade -1
```

## Calling the live API from Claude

```bash
TOKEN=$SKUTICKR_API_TOKEN     # see memory: reference_skutickr_api.md
BASE=https://skutickr.soadap.com/api/v1

# Read
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/auth/me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/tickets?view=current&assignee=me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/dashboard"

# Write
curl -s -X POST "$BASE/tickets" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"...", "area":"UI", "type":"TASK", "assignees":[2]}'
```

Useful query params on `/tickets`: `area`, `status` (CSV), `assignee_id`, `assignee=me`, `reporter=me`, `watcher=me`, `label`, `type`, `priority`, `q`, `view=current|icebox|archive`, `order=-updated_at`, `limit`, `offset`.

## Ports

- API: `8100` (container) → bound to `127.0.0.1:8100` on host in prod
- UI: `5173` (container) → bound to `127.0.0.1:5173` on host in prod
- Public: `https://skutickr.soadap.com` via aaPanel nginx reverse proxy

## Key file paths (where to make common changes)

| What | Path |
|---|---|
| Status / area / priority / type enums | `api/src/core/enums.py` |
| JWT create/decode + bcrypt argon2 | `api/src/core/security.py` |
| Auth dep (`get_current_user`, accepts JWT or API token) | `api/src/core/deps.py` |
| Login / refresh / logout / me | `api/src/api/v1/auth.py` |
| **`event_logger.log_event` + notification fan-out** (read this before any ticket-mutation work) | `api/src/services/event_logger.py` |
| Ticket service (create/update with auto-watch) | `api/src/services/ticket_service.py` |
| Ticket routes (list filters + bulk + watch + events) | `api/src/api/v1/tickets.py` |
| Alembic migrations | `api/alembic/versions/` (latest: `0003_username_multi_assignee.py`) |
| FTS5 triggers (in 0002) | `api/alembic/versions/0002_tickets_and_friends.py` |
| CLI (create-user / reset-password / seed) | `api/src/cli.py` |
| RTK Query base + refresh interceptor | `ui/src/shared/api/rtkApi.ts` |
| Access-token memory store + JWT-payload type | `ui/src/shared/api/tokenManager.ts` |
| Auth guard (silent refresh on first paint) | `ui/src/app/providers/router/AuthGuard.tsx` |
| Markdown renderer (`#42` autolinks) | `ui/src/shared/ui/Markdown/Markdown.tsx` |
| MarkdownEditor (clipboard-paste image upload) | `ui/src/features/MarkdownEditor/MarkdownEditor.tsx` |
| Letter avatar | `ui/src/shared/ui/UserAvatar/UserAvatar.tsx` |
| Backlog page (Active/Unscheduled toggle) | `ui/src/widgets/TicketListView/TicketListView.tsx` + `ui/src/pages/BacklogPage/` |

## See also

- [CHANGELOG.md](./CHANGELOG.md) — per-version log.
- [README.md](./README.md) — local dev setup.
- Live backlog lives on SkuTickr itself at [https://skutickr.soadap.com](https://skutickr.soadap.com) — no more `TODO.md` in the tree (deleted 2026-04-22; source of truth is the app).
- [_docs/DEPLOYMENT.md](./_docs/DEPLOYMENT.md) — full aaPanel + Let's Encrypt deploy recipe.
- [_docs/MIGRATIONS.md](./_docs/MIGRATIONS.md) — schema migrations, backups, restores, troubleshooting.
