---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
<!-- refreshed: 2026-11-06 -->

# Architecture

**Analysis Date:** 2026-11-06

## System Overview

```text
┌──────────────────────────────────────────────────────────────────────┐
│                    React 19 SPA  (`ui/src/`)                          │
│  app → pages → widgets → features → entities → shared (FSD layers)    │
│  Redux store (`ui/src/app/providers/StoreProvider/store.ts`)          │
│  RTK Query `rtkApi` (`ui/src/shared/api/rtkApi.ts`)                   │
└───────────────┬──────────────────────────────────────┬────────────────┘
                │ REST JSON  /api/v1/*  (Bearer JWT    │ (browser, cookies)
                │ or `skut_` API token)                │
┌───────────────▼──────────────────────────────────────┴────────────────┐
│              FastAPI app  (`api/src/main.py`)                          │
│  ┌──────────────────────────┐   ┌──────────────────────────────────┐  │
│  │ REST routers             │   │ MCP server (streamable HTTP)     │  │
│  │ `api/src/api/v1/*.py`    │   │ mounted at `/mcp`                │  │
│  │ deps: `core/deps.py`     │   │ `api/src/mcp_server.py`          │  │
│  └────────────┬─────────────┘   └───────────────┬──────────────────┘  │
│               ▼                                 ▼                     │
│  ┌──────────────────────────────────────────────────────────────┐     │
│  │ Services  `api/src/services/`                                 │     │
│  │ ticket_service · event_logger · auth_service · attachment_svc │     │
│  └────────────┬──────────────────────────────┬──────────────────┘     │
│               ▼                              ▼                        │
│  ┌──────────────────────────┐   ┌──────────────────────────────┐      │
│  │ ORM models `api/src/models│   │ Filesystem `/data/attachments│      │
│  │ + SQLAlchemy async        │   │ (UUID-named files)           │      │
│  └────────────┬─────────────┘   └──────────────────────────────┘      │
└───────────────▼───────────────────────────────────────────────────────┘
                ▼
┌──────────────────────────────────────────────────────────────────────┐
│ SQLite (WAL, FK on, FTS5)  `DATABASE_URL` → `/data/skutickr.db`        │
│ Schema managed by Alembic `api/alembic/versions/`                      │
└──────────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| App entry / lifespan | Builds FastAPI app, CORS, rate-limit handler, mounts REST + MCP, creates attachments dir, enters MCP session manager | `api/src/main.py` |
| Settings | Env-driven config (JWT, DB URL, attachments dir, CORS, MCP URLs) | `api/src/core/config.py` |
| DB engine / session | Async SQLite engine, PRAGMAs (FK on, WAL), `get_db` dependency | `api/src/core/db.py` |
| Auth dependency | Resolves `Authorization: Bearer` to a `User` via API token (`skut_` prefix) or JWT access token | `api/src/core/deps.py` |
| Security primitives | JWT encode/decode, Argon2 password hashing, API-token hashing | `api/src/core/security.py` |
| Enums | Status / area / priority / type / view buckets / closed statuses | `api/src/core/enums.py` |
| REST router aggregation | Mounts all v1 routers under `/api/v1` | `api/src/api/v1/__init__.py` |
| Ticket REST | List with filters, create, get, patch, bulk, watch, events | `api/src/api/v1/tickets.py` |
| Ticket service | Create/update tickets, assignee M2M diffing, auto-watch, per-field events | `api/src/services/ticket_service.py` |
| Event logger | Single writer of `ActivityEvent` rows and `Notification` fan-out | `api/src/services/event_logger.py` |
| Attachments | Size-capped upload, UUID storage, auth-gated streaming | `api/src/services/attachment_service.py`, `api/src/api/v1/attachments.py` |
| MCP server | Exposes tracker tools to AI clients; uses same services as REST | `api/src/mcp_server.py` |
| CLI | Create user, reset password, seed demo data | `api/src/cli.py` |
| Migrations | Alembic revisions 0001–0005 | `api/alembic/versions/` |
| Frontend bootstrap | React root, StrictMode, BrowserRouter, providers | `ui/src/main.tsx`, `ui/src/App.tsx` |
| Routing + auth gate | Route table, `AuthGuard` silent refresh | `ui/src/app/providers/router/AppRouter.tsx`, `ui/src/app/providers/router/AuthGuard.tsx` |
| API client | RTK Query base with refresh-on-401 and token-expiry pre-refresh | `ui/src/shared/api/rtkApi.ts` |
| Access-token memory | In-memory token store (not localStorage) | `ui/src/shared/api/tokenManager.ts` |

## Pattern Overview

**Overall:** Two-tier monolith. A single FastAPI service (REST + MCP) over SQLite, and a Feature-Sliced Design (FSD) React SPA. No separate worker process, no message bus, no Redis.

**Key Characteristics:**
- Thin routers, logic in `services/`: REST handlers validate and delegate to `ticket_service` / `attachment_service`; the MCP tools call the same services so behavior matches the UI.
- Centralized side effects: every ticket mutation must go through `log_event` (`api/src/services/event_logger.py`), which writes `ActivityEvent` and fans out `Notification` rows to assignees + reporter + watchers minus the actor.
- Dual auth on one dependency: `get_current_user` (`api/src/core/deps.py`) accepts JWT access tokens and long-lived `skut_` API tokens; the MCP verifier (`ApiTokenVerifier` in `api/src/mcp_server.py`) accepts only API tokens.
- Everyone is admin: no roles or permission layer exists; any authenticated active user may call any endpoint.
- Strict FSD import direction in the UI: `app → pages → widgets → features → entities → shared`.

## Layers

**API routers (presentation):**
- Purpose: HTTP request parsing, Pydantic validation, response shaping.
- Location: `api/src/api/v1/`
- Contains: one module per resource (`tickets.py`, `comments.py`, `attachments.py`, `notifications.py`, `dashboard.py`, `search.py`, `labels.py`, `users.py`, `auth.py`, `api_tokens.py`, `health.py`).
- Depends on: `core/deps.py`, `core/db.py`, `services/`, `schemas/`, `models/`.
- Used by: the UI via `/api/v1`, external clients.

**Services (business logic):**
- Purpose: Ticket lifecycle, watcher/assignee rules, event + notification writes, auth, attachment storage.
- Location: `api/src/services/`
- Contains: `ticket_service.py`, `event_logger.py`, `auth_service.py`, `attachment_service.py`.
- Depends on: `models/`, `core/enums.py`, `core/config.py`.
- Used by: REST routers, `mcp_server.py`, `cli.py`.

**Models (persistence):**
- Purpose: SQLAlchemy 2.x declarative ORM over SQLite.
- Location: `api/src/models/` (`base.py` holds `Base` and `TimestampMixin`)
- Contains: `User`, `ApiToken`, `Ticket`, `TicketAssignee` (M2M), `Watcher`, `Comment`, `ActivityEvent`, `Notification`, `Attachment`.
- Depends on: nothing app-internal.
- Used by: services and routers.

**Schemas (transport contracts):**
- Purpose: Pydantic request/response models.
- Location: `api/src/schemas/`
- Contains: `ticket.py` (`TicketCreate`, `TicketPatch`, `TicketResponse`, `TicketListResponse`, `BulkPatchRequest`), plus per-resource files.
- Used by: routers and `mcp_server.py` (which validates with `TicketCreate` / `TicketPatch`).

**Core (cross-cutting):**
- Location: `api/src/core/`
- Contains: `config.py`, `db.py`, `deps.py`, `security.py`, `enums.py`.

**UI layers (FSD):**
- `app/` — providers (`StoreProvider`, `ThemeProvider`, `router/`), global bootstrap.
- `pages/` — one folder per route (`DashboardPage`, `BoardPage`, `ActivePage`, `MyBacklogPage`, `BacklogPage`, `ArchivePage`, `TicketPage`, `UsersPage`, `SettingsPage`, `LoginPage`, `HealthPage`).
- `widgets/` — composite UI blocks (`AppShell`, `Sidebar`, `Header`, `KanbanBoard`, `TicketListView`, `ActivityTimeline`, `CommentsFeed`, `NotificationBell`, …).
- `features/` — user actions (`CreateTicket`, `EditTicket`, `CommentForm`, `MarkdownEditor`, `AuthByCredentials`, `ApiTokens`, `UserForm`, `ThemeSwitcher`).
- `entities/` — domain slices with `api/`, `model/`, `index.ts` (`Ticket`, `User`, `Comment`, `Attachment`, `Notification`, `Dashboard`, `ApiToken`).
- `shared/` — `api/` (RTK base, token manager, `apiConfig`), `const/` (routes, storage keys, themes, layout), `lib/` (hooks, theme helpers, ticket display helpers), `ui/` (`Markdown`, `UserAvatar`).

## Data Flow

### Primary Request Path (REST, ticket update from UI)

1. Page or widget dispatches an RTK Query mutation from an entity API slice (e.g. `ui/src/entities/Ticket/api/ticketApi.ts`), which goes through `baseQueryWithReauth` (`ui/src/shared/api/rtkApi.ts`) and attaches the in-memory Bearer token.
2. FastAPI routes the request to `api/src/api/v1/tickets.py` (`PATCH /api/v1/tickets/{id}`); `get_current_user` (`api/src/core/deps.py`) and `get_db` (`api/src/core/db.py`) are injected.
3. The router validates the body against `TicketPatch` (`api/src/schemas/ticket.py`) and calls `update_ticket` in `api/src/services/ticket_service.py`.
4. `update_ticket` diffs fields, applies assignee M2M changes, sets/clears `closed_at`, then calls `log_event` once per changed field (`api/src/services/event_logger.py`), which inserts `ActivityEvent` and `Notification` rows.
5. The session commits, the response is serialized with `_ticket_to_response`, and RTK Query invalidates the matching tags (`Ticket`, `TicketList`, `Notification`, `Dashboard`).

### Ticket Creation (REST and MCP share the same path)

1. UI: `ui/src/features/CreateTicket/CreateTicketModal.tsx` (opened from `AppShell` via Cmd/Ctrl+K) → `POST /api/v1/tickets`.
2. MCP: `create_ticket` tool in `api/src/mcp_server.py` → `ApiTokenVerifier` resolves the actor → `svc_create_ticket`.
3. Both reach `create_ticket` in `api/src/services/ticket_service.py`, which inserts the ticket, `TicketAssignee` rows, auto-watchers (reporter + assignees), then a `CREATE` event.

### Attachment Upload and Read

1. Upload: `MarkdownEditor` (`ui/src/features/MarkdownEditor/MarkdownEditor.tsx`) handles clipboard paste → multipart upload → `api/src/api/v1/attachments.py` → `save_upload` in `api/src/services/attachment_service.py` (25 MB cap, UUID filename on disk under `ATTACHMENTS_DIR`).
2. Read: the UI fetches `/api/v1/attachments/{id}` as a blob with the Bearer header and renders via object URLs, because `<img src>` cannot send the header.

### Authentication Flow

1. Login: `LoginForm` (`ui/src/features/AuthByCredentials/`) → `POST /api/v1/auth/login` (rate-limited via slowapi, `LOGIN_RATE_LIMIT`). Access JWT (12h) returned in JSON; refresh JWT (7d) set as httpOnly cookie.
2. Boot: `AuthGuard` (`ui/src/app/providers/router/AuthGuard.tsx`) calls `/auth/refresh` if no in-memory token, then `/auth/me`.
3. Renewal: `rtkApi` refreshes pre-emptively when `isTokenExpiringSoon()` and once on any 401, de-duplicating concurrent refreshes via `getRefreshPromise()`.
4. API tokens: `Settings → API tokens` issues `skut_…` tokens (sha256 stored); accepted by `get_current_user` and by the MCP verifier.

### MCP Flow

1. Client sends `Authorization: Bearer skut_…` to `/mcp` (or uses `/mcp/t/<token>/`, rewritten by `_TokenInPath` in `api/src/main.py`).
2. `ApiTokenVerifier` (`api/src/mcp_server.py`) maps the token to a user; `_actor(db)` resolves the acting user for every tool call.
3. Tools call the same services as REST. Errors must be raised as `ToolError` to reach the model.

**State Management (frontend):**
- Server state: RTK Query cache (`rtkApi`), with tag-based invalidation.
- Auth state: Redux slice `auth` (`ui/src/entities/User/model/authSlice.ts`) with `isInitializing` and `isAuthenticated` selectors.
- Access token: module-level memory in `ui/src/shared/api/tokenManager.ts`; never persisted to storage.
- UI preferences: theme in `ThemeProvider`; sidebar collapse in `localStorage` via `STORAGE_KEYS` (`ui/src/shared/const/storageKeys.ts`).
- Local component state for modals, filters in URL (Backlog filters are URL-driven and serve as bookmarks).

**State Management (backend):**
- Stateless HTTP requests; all durable state in SQLite at `DATABASE_URL`. Attachments as files under `ATTACHMENTS_DIR`.

## Key Abstractions

**Ticket (aggregate root):**
- Purpose: The unit of work. Scalar fields plus M2M assignees and labels (JSON list).
- Examples: `api/src/models/ticket.py`, `ui/src/entities/Ticket/model/types.ts`
- Pattern: Mutations go through `create_ticket` / `update_ticket`; never mutate ORM rows in routers for business fields.

**ActivityEvent + Notification (fan-out):**
- Purpose: Append-only history; notifications point to an existing event (no duplicated payload).
- Examples: `api/src/models/event.py`, `api/src/models/notification.py`, `api/src/services/event_logger.py`
- Pattern: `log_event(db, ticket=..., actor_id=..., kind=..., payload=...)`. Kinds are in `api/src/core/enums.py` (`EVENT_KINDS`).

**Watcher:**
- Purpose: Subscribes a user to ticket notifications. Auto-added for reporter, assignees on create, and newly added assignees on reassignment (except the actor).
- Examples: `api/src/models/watcher.py`, `_add_watcher` in `api/src/services/ticket_service.py`

**Enum-as-string:**
- Purpose: Status, area, priority, type are TEXT columns validated at the Pydantic boundary; not DB enums or lookup tables.
- Examples: `api/src/core/enums.py`; mirrored in `ui/src/entities/Ticket/model/types.ts` (keep in sync manually).
- Pattern: `VIEWS` dict maps `active | backlog | archive` to status sets used by list `?view=`.

**Entity API slice:**
- Purpose: Each FSD entity exposes RTK Query endpoints and hooks through `rtkApi.injectEndpoints`.
- Examples: `ui/src/entities/Ticket/api/ticketApi.ts`, `ui/src/entities/Notification/api/notificationApi.ts`, `ui/src/entities/Attachment/api/attachmentApi.ts`
- Pattern: Import from the entity's `index.ts` only.

**Tracked tokens vs JWT:**
- Purpose: Long-lived API tokens for scripts/MCP clients alongside short-lived JWTs for the browser.
- Examples: `api/src/core/deps.py` (`_resolve_user`), `api/src/models/api_token.py`

## Entry Points

**REST API (`uvicorn src.main:app`):**
- Location: `api/src/main.py` (`app = FastAPI(...)`)
- Triggers: Container start (`api/Dockerfile`), dev command in `docker-compose.dev.yml` (runs `alembic upgrade head` then uvicorn with `--reload`).
- Responsibilities: Lifespan (attachments dir, first-run hint, MCP session manager), routing, CORS, rate-limit handler.

**Health:**
- Location: `api/src/api/v1/health.py` (`GET /api/v1/health`); UI page `ui/src/pages/HealthPage/HealthPage.tsx` at `/health`.
- Triggers: Docker healthcheck in `docker-compose.yml`.

**MCP:**
- Location: `api/src/mcp_server.py` (`mcp` object), mounted in `api/src/main.py` at `/mcp`.
- Triggers: MCP clients with a tracker API token.

**CLI:**
- Location: `api/src/cli.py` (`python -m src.cli create-user | reset-password | seed`).
- Triggers: Manual operator commands, usually via `docker exec skutickr-api`.

**Frontend SPA:**
- Location: `ui/src/main.tsx` (`createRoot`), `ui/src/App.tsx`.
- Triggers: Browser load of the Vite dev server (`:5173`) or the nginx-served build (`ui/nginx.conf`, `ui/Dockerfile.prod`).

## Architectural Constraints

- **Threading:** Async single-process model. FastAPI runs on uvicorn's asyncio event loop; SQLAlchemy uses `AsyncSession` with `aiosqlite`. `check_same_thread=False` is set in `api/src/core/db.py`. No worker threads or background tasks are present.
- **Global state:** Module-level singletons: `settings` (`api/src/core/config.py`), `engine` and `SessionLocal` (`api/src/core/db.py`), `mcp` server and `limiter` (`api/src/mcp_server.py`, `api/src/api/v1/auth.py`), `store` (`ui/src/app/providers/StoreProvider/store.ts`), access-token memory store (`ui/src/shared/api/tokenManager.ts`).
- **Single-writer SQLite:** Writes serialize at the SQLite level; WAL mode allows concurrent readers. Horizontal scaling of the API is not supported by this storage design.
- **Attachments on local disk:** `ATTACHMENTS_DIR` (default `/data/attachments`) must be a shared volume for any multi-container setup.
- **Session manager lifecycle:** `mcp.session_manager.run()` must be entered in the FastAPI lifespan (`api/src/main.py`); Starlette does not run mounted sub-app lifespans.
- **Circular imports:** `api/src/mcp_server.py` imports `_fts_escape` from `api/src/api/v1/search.py`, coupling the MCP module to a REST router module. Not a cycle today but a cross-layer dependency.
- **FSD boundary:** Each slice must export only through its `index.ts`; no deep imports across slices.

## Anti-Patterns

### Writing ActivityEvent rows directly

**What happens:** Code that builds `ActivityEvent(...)` outside `log_event` would skip notification fan-out.
**Why it's wrong:** Watchers and assignees silently miss updates; the activity log and notification bell diverge.
**Do this instead:** Call `log_event(db, ticket=..., actor_id=..., kind=..., payload=...)` from `api/src/services/event_logger.py`, as `ticket_service.py` does.

### Returning raw exceptions from MCP tools

**What happens:** A plain Python exception inside an MCP tool.
**Why it's wrong:** The SDK masks it as "Error executing tool <name>", so the model cannot correct its input.
**Do this instead:** Raise `ToolError` (defined in `api/src/mcp_server.py`), as `_resolve_usernames` and `_get_ticket` do.

### Logging request paths for `/mcp/t/` URLs

**What happens:** Adding access logging that prints raw paths.
**Why it's wrong:** The token is in the URL for header-less clients.
**Do this instead:** Extend `_DropTokenPaths` in `api/src/main.py`, and ensure the reverse proxy (`deploy/edge/ulbi.caddy`) does not log `/mcp/t/`.

### Hand-rolled status/area lists in the UI

**What happens:** Duplicating enum values in components.
**Why it's wrong:** Drifts from `api/src/core/enums.py`.
**Do this instead:** Use the types in `ui/src/entities/Ticket/model/types.ts` and keep them in sync with the backend file.

### Importing across FSD slices

**What happens:** `pages/` importing `features/*/ui/...` internals, or `entities/A` importing `entities/B` internals.
**Why it's wrong:** Breaks the FSD import rule and creates hidden coupling.
**Do this instead:** Import from the slice's `index.ts` and keep dependencies pointing down the layer stack.

## Error Handling

**Strategy:** HTTP errors via `HTTPException` in routers and services; `AuthError` (subclass of `HTTPException`, 401) in `api/src/core/deps.py`; rate-limit errors mapped to 429 in `api/src/main.py`. The UI's RTK Query layer clears the session and resets API state on unrecoverable 401s.

**Patterns:**
- Validation: Pydantic models raise 422 before the service layer runs.
- Business rule violations raise `HTTPException(400)` (for example, invalid assignees in `_validate_assignees` in `api/src/api/v1/tickets.py`).
- MCP: `ToolError` for user-facing messages; other exceptions are masked.

## Cross-Cutting Concerns

**Logging:** Uvicorn access log with a filter for `/mcp/t/` paths (`api/src/main.py`). No structured application logger detected.
**Validation:** Pydantic schemas in `api/src/schemas/`; UI forms via Ant Design forms.
**Authentication:** `get_current_user` dependency (REST) and `ApiTokenVerifier` (MCP); frontend guard in `AuthGuard`.
**Rate limiting:** slowapi on login (`api/src/api/v1/auth.py`, `LOGIN_RATE_LIMIT`).
**Search:** SQLite FTS5 over tickets and comments with sync triggers (migration `api/alembic/versions/0002_tickets_and_friends.py`); queried via `api/src/api/v1/search.py`.

---

*Architecture analysis: 2026-11-06*
