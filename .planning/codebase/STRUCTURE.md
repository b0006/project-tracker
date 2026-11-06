---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# Codebase Structure

**Analysis Date:** 2026-11-06

## Directory Layout

```
project-tracker/                       # repo root (SkuTickr, team ulbi-project-group-12)
├── api/                               # FastAPI + SQLAlchemy + SQLite + Alembic service
│   ├── alembic/                       # migration env + versions/ (0001–0005)
│   ├── src/                           # Python package `src` (uvicorn src.main:app)
│   │   ├── api/v1/                    # REST routers
│   │   ├── core/                      # config, db, deps, security, enums
│   │   ├── models/                    # SQLAlchemy ORM models
│   │   ├── schemas/                   # Pydantic request/response models
│   │   ├── services/                  # business logic
│   │   ├── tests/                     # pytest suite
│   │   ├── main.py                    # app factory, lifespan, mounts
│   │   ├── mcp_server.py              # MCP tools
│   │   └── cli.py                     # operator CLI
│   ├── _test_attachments/             # test upload artifacts (gitignored)
│   ├── Dockerfile
│   ├── alembic.ini
│   └── pyproject.toml
├── ui/                                # React 19 + Vite + Ant Design SPA
│   ├── src/                           # FSD layers (app, pages, widgets, features, entities, shared)
│   ├── index.html
│   ├── nginx.conf                     # prod static serving
│   ├── vite.config.ts                 # alias `@` → `src/`, HMR pinned, port 5173
│   ├── vitest.config.ts
│   ├── tsconfig*.json
│   ├── Dockerfile / Dockerfile.prod
│   └── package.json
├── deploy/                            # production deployment (DigitalOcean + Caddy)
│   ├── compose.yml
│   ├── edge/ulbi.caddy                # Caddy site config
│   ├── scripts/                       # deploy.sh, backup.sh, dns.sh, install-edge-site.sh, remote-install.sh
│   ├── cron/ulbi-tracker-backup       # backup cron entry
│   └── README.md
├── _docs/                             # DEPLOYMENT.md, MIGRATIONS.md, MCP-SETUP.md
├── .planning/codebase/                # generated codebase maps (this document lives here)
├── docker-compose.yml                 # prod-like stack (src baked into images)
├── docker-compose.dev.yml             # dev override (bind mounts + HMR)
├── .env.example                       # env var names template (never read .env)
├── CLAUDE.md                          # project instructions for Claude Code
├── README.md
├── CHANGELOG.md
└── .gitignore
```

## Directory Purposes

**`api/src/api/v1/`:**
- Purpose: HTTP route modules, one per resource, mounted under `/api/v1` by `api/src/api/v1/__init__.py`.
- Contains: `auth.py`, `api_tokens.py`, `users.py`, `tickets.py`, `comments.py`, `attachments.py`, `notifications.py`, `dashboard.py`, `search.py`, `labels.py`, `health.py`.
- Key files: `api/src/api/v1/tickets.py` (list filters, bulk, watch), `api/src/api/v1/auth.py` (login/refresh/logout/me, `limiter`).

**`api/src/core/`:**
- Purpose: Cross-cutting infrastructure shared by all layers.
- Contains: `config.py` (`settings`), `db.py` (`engine`, `SessionLocal`, `get_db`), `deps.py` (`get_current_user`), `security.py` (JWT, Argon2, token hashing), `enums.py` (status/area/priority/type/view constants).

**`api/src/models/`:**
- Purpose: ORM tables. `base.py` defines `Base` and `TimestampMixin`; `__init__.py` re-exports all models.
- Contains: `user.py`, `api_token.py`, `ticket.py` (includes `TicketAssignee`), `watcher.py`, `comment.py`, `event.py` (`ActivityEvent`), `notification.py`, `attachment.py`.

**`api/src/schemas/`:**
- Purpose: Pydantic models for requests and responses. Matches the model files one-to-one (`ticket.py`, `comment.py`, `user.py`, `auth.py`, `attachment.py`, `event.py`, `search.py`, `dashboard.py`).

**`api/src/services/`:**
- Purpose: Business logic called by routers, MCP, and CLI.
- Contains: `ticket_service.py`, `event_logger.py`, `auth_service.py`, `attachment_service.py`.

**`api/src/tests/`:**
- Purpose: pytest suite, run inside the API container (`docker exec -it skutickr-api pytest`).
- Contains: `conftest.py`, `test_auth.py`, `test_enums_views.py`, `test_mcp.py`, `test_phase2.py`.

**`api/alembic/versions/`:**
- Purpose: Schema migrations. Latest is `0005_user_avatar_color.py`. `0002` holds FTS5 triggers; `0003` is the username and multi-assignee migration; `0004` collapses backlog into TODO.
- Generated: Partly. Revisions are hand-written; `script.py.mako` is the Alembic template.
- Committed: Yes.

**`ui/src/app/`:**
- Purpose: Application shell and providers.
- Contains: `providers/StoreProvider/` (Redux store), `providers/ThemeProvider/` (Ant Design theme config and context), `providers/router/` (`AppRouter.tsx`, `AuthGuard.tsx`).

**`ui/src/pages/`:**
- Purpose: One folder per route. Each folder has `<Name>Page.tsx` and `index.ts`.
- Contains: `DashboardPage`, `BoardPage`, `ActivePage`, `MyBacklogPage`, `BacklogPage`, `ArchivePage`, `TicketPage`, `UsersPage`, `SettingsPage`, `LoginPage`, `HealthPage`.

**`ui/src/widgets/`:**
- Purpose: Composite UI blocks that combine features and entities.
- Contains: `AppShell`, `Sidebar` (with `Sidebar.css`), `Header`, `KanbanBoard`, `TicketList`, `TicketListView`, `TicketFilterBar`, `BulkActions`, `ActivityTimeline`, `CommentsFeed`, `AttachmentsPanel`, `MyTicketsPanel`, `RecentActivityPanel`, `NotificationBell`, `NotificationsPanel`.

**`ui/src/features/`:**
- Purpose: User-facing actions and forms.
- Contains: `AuthByCredentials`, `CreateTicket`, `EditTicket` (`TicketSidebar.tsx`, `TitleAndBody.tsx`), `CommentForm`, `MarkdownEditor`, `ApiTokens` (`IssueModal.tsx`), `UserForm`, `ThemeSwitcher`.

**`ui/src/entities/`:**
- Purpose: Domain slices. Each has `api/` (RTK endpoints), `model/` (types, slices, selectors), and `index.ts`.
- Contains: `Ticket`, `User` (includes `model/authSlice.ts`), `Comment`, `Attachment`, `Notification`, `Dashboard`, `ApiToken`.

**`ui/src/shared/`:**
- Purpose: Framework-level code with no domain knowledge.
- Contains: `api/` (`rtkApi.ts`, `apiConfig.ts`, `tokenManager.ts`, `index.ts`), `const/` (`router.ts`, `storageKeys.ts`, `themes.ts`, `layout.ts`, `app.ts`), `lib/` (`hooks/`, `theme/`, `tickets/` display helpers), `ui/` (`Markdown/`, `UserAvatar/`), `test/` setup is in `ui/src/test/setup.ts`.

**`ui/src/test/`:**
- Purpose: Vitest setup file only.
- Contains: `setup.ts`.

**`deploy/`:**
- Purpose: Production host configuration and operational scripts. Not used by the local dev stack.
- Contains: Compose file for the droplet, Caddy edge config, install/backup/DNS scripts, backup cron.

**`_docs/`:**
- Purpose: Operator and team documentation referenced from CLAUDE.md.
- Contains: `DEPLOYMENT.md`, `MIGRATIONS.md`, `MCP-SETUP.md`.

**`api/_test_attachments/`:**
- Purpose: Leftover files from attachment tests.
- Generated: Yes (by pytest).
- Committed: No (gitignored).

**`api/src/skutickr_api.egg-info/`:**
- Purpose: Packaging metadata produced by an editable install.
- Generated: Yes.
- Committed: No (gitignored by `*.egg-info/`).

## Key File Locations

**Entry Points:**
- `api/src/main.py`: FastAPI app and lifespan.
- `api/src/cli.py`: operator CLI.
- `ui/src/main.tsx`: React root.
- `ui/src/App.tsx`: provider composition.

**Configuration:**
- `api/src/core/config.py`: all backend settings from env.
- `.env.example`: variable names template at repo root (read this, not `.env`).
- `ui/vite.config.ts`: Vite alias, dev server, HMR.
- `ui/src/shared/api/apiConfig.ts`: `VITE_API_BASE_URL` resolution.
- `api/pyproject.toml`: Python project and dependencies.
- `ui/package.json`, `ui/tsconfig.app.json`, `ui/vitest.config.ts`: frontend tooling.
- `docker-compose.yml`, `docker-compose.dev.yml`: local container stacks.

**Core Logic:**
- `api/src/services/ticket_service.py`: ticket create/update rules.
- `api/src/services/event_logger.py`: activity and notification fan-out.
- `api/src/core/deps.py`: authentication resolution.
- `api/src/mcp_server.py`: MCP tool surface.
- `ui/src/shared/api/rtkApi.ts`: client-side auth refresh and base query.
- `ui/src/app/providers/router/AppRouter.tsx`: route table.

**Testing:**
- `api/src/tests/`: backend pytest suite.
- `ui/src/**/*.test.ts(x)`: co-located Vitest tests (`themeConfig.test.ts`, `useTheme.test.ts`, `ThemeSwitcher.test.tsx`).
- `ui/src/test/setup.ts`: Vitest setup.
- `api/src/tests/conftest.py`: pytest fixtures.

## Naming Conventions

**Files:**
- Python modules: `snake_case.py` (`ticket_service.py`, `attachment_service.py`, `api_tokens.py`).
- React components: `PascalCase.tsx`, one component per file, named after the component (`TicketListView.tsx`).
- Non-component TS: `camelCase.ts` (`rtkApi.ts`, `tokenManager.ts`, `apiConfig.ts`, `authSlice.ts`, `ticketApi.ts`).
- Test files: `test_*.py` in the backend; `*.test.ts` / `*.test.tsx` co-located in the frontend.
- Migrations: `NNNN_snake_description.py` (`0005_user_avatar_color.py`).
- Slice barrels: every slice folder has `index.ts`.

**Directories:**
- Backend packages: `snake_case` (`api/v1`, `core`, `services`).
- Frontend FSD layers: lowercase plural for layer folders (`pages`, `widgets`, `features`, `entities`), lowercase singular for `shared` and `app`.
- Frontend slices: `PascalCase` folder per slice (`pages/BoardPage/`, `widgets/KanbanBoard/`, `features/CreateTicket/`, `entities/Ticket/`).
- Heavy dependency dirs (`node_modules`, `.venv`) are suffixed `.nosync` when iCloud-symlinked.

**Symbols:**
- Route helpers: `getRoute<Name>()` in `ui/src/shared/const/router.ts`; paths are kept in `RoutePaths`.
- Enum constants: `UPPER_SNAKE` strings in `api/src/core/enums.py` (`TODO`, `IN_PROGRESS`).

## Where to Add New Code

**New REST endpoint for an existing resource:**
- Route: `api/src/api/v1/<resource>.py` (add to the existing router).
- Business logic: `api/src/services/<resource>_service.py` if it mutates tickets, go through `ticket_service.py` and `log_event`.
- Schemas: `api/src/schemas/<resource>.py`.
- Tests: `api/src/tests/test_<area>.py`.

**New backend resource:**
- Model: `api/src/models/<resource>.py`, then export it in `api/src/models/__init__.py`.
- Schema: `api/src/schemas/<resource>.py`, then export it in `api/src/schemas/__init__.py`.
- Router: `api/src/api/v1/<resource>.py`, then register it in `api/src/api/v1/__init__.py` with a prefix.
- Migration: `api/alembic/versions/000N_<description>.py` (must be deploy-safe; see `_docs/MIGRATIONS.md`).

**New schema change to tickets:**
- Model: `api/src/models/ticket.py`.
- Migration: new revision in `api/alembic/versions/`.
- Enum values: `api/src/core/enums.py` and `ui/src/entities/Ticket/model/types.ts`.
- MCP exposure if relevant: `api/src/mcp_server.py`.

**New MCP tool:**
- Implementation: `api/src/mcp_server.py` as an `@mcp.tool()` function; raise `ToolError`.

**New frontend page:**
- Page: `ui/src/pages/<Name>Page/<Name>Page.tsx` plus `index.ts`.
- Route: add the path to `RoutePaths` and a `getRoute<Name>()` helper in `ui/src/shared/const/router.ts`, then register the `<Route>` in `ui/src/app/providers/router/AppRouter.tsx` inside the `AuthGuard` layout.
- Sidebar entry: `ui/src/widgets/Sidebar/Sidebar.tsx` (`items` array).

**New frontend feature (user action):**
- Implementation: `ui/src/features/<Name>/<Name>.tsx` plus `index.ts`.
- Use entity APIs via `@/entities/<Entity>`; never import another feature's internals.

**New widget (composite block):**
- Implementation: `ui/src/widgets/<Name>/<Name>.tsx` plus `index.ts`.

**New entity or API endpoint on the client:**
- Endpoints: `ui/src/entities/<Entity>/api/<entity>Api.ts`, using `rtkApi.injectEndpoints`; add a tag to `tagTypes` in `ui/src/shared/api/rtkApi.ts` if needed.
- Types: `ui/src/entities/<Entity>/model/types.ts`.
- Export through `ui/src/entities/<Entity>/index.ts`.

**Shared utilities:**
- Frontend: `ui/src/shared/lib/` (hooks in `lib/hooks/`, helpers in `lib/<area>/`).
- Frontend UI primitives: `ui/src/shared/ui/<Name>/` with `index.ts`.
- Backend helpers: `api/src/core/` for infrastructure, `api/src/services/` for domain logic.

**Tests:**
- Backend: `api/src/tests/test_<topic>.py`, shared fixtures in `api/src/tests/conftest.py`.
- Frontend: co-locate `<name>.test.ts(x)` next to the source file; global setup in `ui/src/test/setup.ts`.

## Special Directories

**`.planning/`:**
- Purpose: GSD planning and codebase-map artifacts.
- Generated: Yes.
- Committed: Per project policy; `.planning/codebase/` holds these documents.

**`api/_test_attachments/`:**
- Purpose: Output from attachment tests.
- Generated: Yes.
- Committed: No.

**`api/.pytest_cache/`, `api/.ruff_cache/`:**
- Purpose: Tool caches.
- Generated: Yes.
- Committed: No.

**`/data` (container volume `skutickr-data`):**
- Purpose: SQLite DB (`/data/skutickr.db`) and attachments (`/data/attachments`) in containers.
- Generated: Yes at runtime.
- Committed: No (`.gitignore` excludes `/data/`).

**`ui/node_modules`, `api/.venv` (and `*.nosync` symlink targets):**
- Purpose: Dependencies.
- Generated: Yes.
- Committed: No.

**`ui/dist/`:**
- Purpose: Vite production build output.
- Generated: Yes.
- Committed: No.

---

*Structure analysis: 2026-11-06*
