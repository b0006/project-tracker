<!-- GSD:project-start source:PROJECT.md -->

## Project

**Project Tracker (ulbi-project-group-12)**

A lean, deliberately anti-Jira task tracker for the 8-person **ulbi-project-group-12** team: 6 frontend-leaning devs, 2 backend devs and the team lead. Most of the team is in Russia. It is a brownfield fork of SkuTickr, live at https://ulbi.soadap.com.

The team plans and runs work in **weekly cycles**. GitHub moves tickets **automatically**. The lead gets a **ready-to-paste Friday report** and an at-a-glance view of who's doing what and what's stuck. **MCP and the REST API are the main way people work with it**, because most of the team works through AI clients. The web UI must still be fully workable for everything.

It is an internal tool for this team only, not a product.

**Core Value:** The board must reflect reality with near-zero effort, so the lead can run the team and produce the Friday report «Что сделано / Что планируем / Сложности» without chasing anyone or clicking through Jira-style ceremony.

### Constraints

- **Timeline:** ASAP. Core-first ordering: security, accounts, cycles and the Friday report must be usable in the first real team week. GitHub automation and Telegram follow right after.
- **Tech stack:** keep the existing stack: FastAPI + SQLite + Alembic, React/FSD/AntD/RTK Query, MCP 2.x. SQLite is enough for 9 users.
- **Hosting:** the shared DigitalOcean droplet behind the Cloudflare edge. Follow the box contract: one edge site file, no host-wide changes. Deploy with `deploy/scripts/deploy.sh`.
- **Russia reachability:** no feature may depend on services blocked in Russia for core use. Telegram is an add-on, and the in-app bell is the guaranteed channel.
- **Simplicity:** every feature must keep tickets to 1–2 clicks per common action and add no configuration surface (the anti-Jira rule).
- **Mutations:** every ticket change goes through `ticket_service` / `log_event` (history and notifications), from REST, MCP and webhooks alike.
- **Single maintainer:** the lead plus Claude maintain it. Keep the code small, tested and documented.
- **Interface priority:** API + MCP is the primary surface and the UI is the complete secondary surface. Business logic lives once in services, and REST, MCP and webhooks are thin adapters over it.
- **Conventions:** follow `docs/pattern-library/`. It is the user's own pattern library, distilled from royalCRM, apple-tree, kopkocrm and Affini.

<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->

## Technology Stack

## Languages

- Python 3.12+ - Entire backend under `api/src/` and migrations under `api/alembic/` (`requires-python = ">=3.12"` in `api/pyproject.toml`; Docker base `python:3.12-slim` in `api/Dockerfile`)
- TypeScript ~5.9.3 - Entire frontend under `ui/src/` (`ui/package.json`, `ui/tsconfig.app.json`)
- SQL (SQLite dialect, incl. FTS5 virtual tables) - Schema in `api/alembic/versions/0001_initial_users_and_api_tokens.py`, `api/alembic/versions/0002_tickets_and_friends.py`, and later revisions `0003`-`0005`
- Shell - Deployment and backup scripts in `deploy/scripts/` (`deploy.sh`, `backup.sh`, `remote-install.sh`, `install-edge-site.sh`, `dns.sh`)
- CSS - `ui/src/widgets/Sidebar/Sidebar.css`
- Caddyfile syntax - `deploy/edge/ulbi.caddy` (template for the shared edge)
- nginx config - `ui/nginx.conf`

## Runtime

- CPython 3.12 (uvicorn ASGI server)
- Package manager: pip with setuptools-style project metadata in `api/pyproject.toml` (Dockerfile runs `pip install -e ".[dev]"`)
- Lockfile: missing (no `uv.lock` or pinned requirements file under `api/`; versions are lower bounds only)
- Node.js 22 (`node:22-slim` in `ui/Dockerfile`, `node:22-alpine` in `ui/Dockerfile.prod`)
- Package manager: npm
- Lockfile: present (`ui/package-lock.json`; `Dockerfile.prod` uses `npm ci`)
- Build output: `ui/dist/` (gitignored build artifact)
- `api` service: `api/Dockerfile` (python:3.12-slim, runs `alembic upgrade head` then `uvicorn src.main:app --port 8100`)
- `ui` service: `ui/Dockerfile.prod` (multi-stage: node:22-alpine build, then nginx:alpine serving static files and proxying `/api/` and `/mcp` to the API)

## Frameworks

- FastAPI >=0.115.0 - HTTP API, mounted under `/api/v1` (`api/src/main.py`, routers in `api/src/api/v1/`)
- Starlette (transitive via FastAPI) - `app.mount("/mcp", ...)` for the MCP sub-app
- SQLAlchemy >=2.0.36, <2.1 (asyncio extension) - ORM and async sessions (`api/src/core/db.py`, models in `api/src/models/`)
- Alembic >=1.14.0 - Schema migrations (`api/alembic.ini`, `api/alembic/env.py`)
- Pydantic >=2.10.0 with pydantic-settings >=2.7.0 - Schemas in `api/src/schemas/` and settings in `api/src/core/config.py`
- MCP SDK `mcp` >=2.3,<3 - Model Context Protocol server built with `MCPServer` in `api/src/mcp_server.py`
- React ^19.2.0 and react-dom ^19.2.0 - UI (`ui/src/main.tsx`)
- Ant Design (`antd`) ^6.3.1 with `@ant-design/icons` ^6.1.0 - Component library (themes in `ui/src/app/providers/ThemeProvider/config/themeConfig.ts`)
- Redux Toolkit ^2.11.0 and react-redux ^9.2.0 - State; RTK Query base API in `ui/src/shared/api/rtkApi.ts`
- react-router-dom ^7.9.6 - Client routing (`ui/src/app/providers/router/AppRouter.tsx`)
- react-markdown ^10.0.0 with remark-gfm ^4.0.1, rehype-raw ^7.0.0, rehype-sanitize ^6.0.0 - Markdown rendering (`ui/src/shared/ui/Markdown/Markdown.tsx`)
- @dnd-kit/core ^6.3.1 and @dnd-kit/utilities ^3.2.2 - Kanban drag and drop (`ui/src/widgets/KanbanBoard/KanbanBoard.tsx`)
- pytest >=8.3.0 with pytest-asyncio >=0.24.0 (`asyncio_mode = "auto"`, `testpaths = ["src/tests"]`) - Backend tests in `api/src/tests/`
- httpx >=0.28.0 - Test client (dev extra)
- Vitest ^4.0.18 with jsdom ^28.1.0 and @testing-library/react ^16.3.2, @testing-library/jest-dom ^6.9.1 - Frontend tests (`ui/vitest.config.ts`, `ui/src/test/setup.ts`)
- Vite ^7.2.4 with @vitejs/plugin-react ^5.1.1 - Dev server and bundler (`ui/vite.config.ts`)
- TypeScript ~5.9.3 - `tsc -b` runs as part of `npm run build` (`ui/package.json`)
- ruff >=0.8.0 - Python lint and format (dev extra; `api/.ruff_cache` present)
- ESLint - `npm run lint` script exists, but no ESLint config file was found at the repo root or under `ui/`
- Docker and Docker Compose - `docker-compose.yml`, `docker-compose.dev.yml`, `deploy/compose.yml`

## Key Dependencies

- `sqlalchemy[asyncio]` <2.1 plus `greenlet` >=3.0 - Pinned upper bound and explicit greenlet because SQLAlchemy 2.1 no longer installs greenlet and the asyncio extension fails on import without it (comment in `api/pyproject.toml`)
- `aiosqlite` >=0.20.0 - Async SQLite driver for `sqlite+aiosqlite` URLs
- `pyjwt` >=2.10.0 - Access and refresh JWTs, HS256 (`api/src/core/security.py`)
- `argon2-cffi` >=23.1.0 - Argon2id password hashing and API token hashing (`api/src/core/security.py`)
- `slowapi` >=0.1.9 - Per-IP rate limiting on login (`api/src/api/v1/auth.py`, `LOGIN_RATE_LIMIT` default `5/minute`)
- `python-multipart` >=0.0.20 - Multipart uploads for attachments (`api/src/api/v1/attachments.py`)
- `email-validator` >=2.2.0 - Pydantic email fields for users
- `typer` >=0.15.0 - Admin CLI `python -m src.cli` (`api/src/cli.py`)
- `uvicorn[standard]` >=0.32.0 - ASGI server
- `antd` and `react` - Core UI; the theme provider and tokens depend on Ant Design 6 APIs
- `@reduxjs/toolkit` - RTK Query drives all API calls (`ui/src/entities/*/api/*.ts`)
- `react-markdown` + `rehype-sanitize` - Ticket and comment bodies are rendered as Markdown; sanitization is the XSS guard
- SQLite with FTS5 - Full-text search over tickets and comments (`api/alembic/versions/0002_tickets_and_friends.py`, `api/src/api/v1/search.py`)
- Local filesystem - Attachments stored by UUID name under `ATTACHMENTS_DIR` (`api/src/services/attachment_service.py`)

## Configuration

- Backend settings are read by `pydantic-settings` from environment variables and `.env` in the working directory (`api/src/core/config.py`). Key variables: `JWT_SECRET`, `JWT_ACCESS_TOKEN_EXPIRE_HOURS`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS`, `DATABASE_URL`, `ATTACHMENTS_DIR`, `MAX_UPLOAD_SIZE_BYTES`, `CORS_ORIGINS`, `REFRESH_TOKEN_COOKIE_NAME`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`, `LOGIN_RATE_LIMIT`, `PUBLIC_API_URL`, `PUBLIC_UI_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`
- Template of variable names: `.env.example` at repo root (values intentionally not recorded here)
- Frontend build-time variables (Vite inlines them): `VITE_API_BASE_URL` (default `http://localhost:8100` in `ui/src/shared/api/apiConfig.ts`), `VITE_APP_NAME`, and dev-only `VITE_HMR_HOST` / `VITE_HMR_PORT` (`ui/vite.config.ts`)
- Production env file lives on the host at `/etc/ulbi-tracker/ulbi-tracker.env` (referenced by `deploy/compose.yml`; not in repo)
- Database default: `sqlite+aiosqlite:////data/skutickr.db` in code; compose and deploy override to `tracker.db`
- `ui/vite.config.ts` - Vite config, `@` alias to `ui/src`, dev server on port 5173
- `ui/vitest.config.ts` - Vitest config (jsdom, `--no-experimental-webstorage` exec flag)
- `ui/tsconfig.json`, `ui/tsconfig.app.json`, `ui/tsconfig.node.json` - TypeScript project references (strict mode, `verbatimModuleSyntax`, `@/*` path alias)
- `api/alembic.ini` - Migration config
- `api/pyproject.toml` - Python project, dependencies and pytest settings
- `ui/nginx.conf` - Production SPA serving, security headers, `/api/` and `/mcp` reverse proxy

## Platform Requirements

- Python 3.12+ for the API, Node.js 22 for the UI (matching the Dockerfiles)
- Docker Compose for the containerized dev stack (`docker-compose.dev.yml` bind-mounts `api/src`, `api/alembic`, and `ui/src` with hot reload)
- Ports: API 8100, Vite dev server 5173
- Single DigitalOcean droplet running Docker, project compose name `ulbi-tracker` (`deploy/compose.yml`)
- Shared Caddy edge with Cloudflare origin certificate terminates TLS and reverse-proxies to the UI container alias `ulbi-web` on the external `edge` Docker network (`deploy/edge/ulbi.caddy`)
- Persistent data bind-mounted from `/var/lib/ulbi-tracker/data` (SQLite DB and attachments); nightly backup via cron (`deploy/cron/ulbi-tracker-backup`, `deploy/scripts/backup.sh`)
- Public host: `ulbi.soadap.com` (domain from `deploy/README.md`)

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

## Naming Patterns

- Python modules: `snake_case.py` — e.g. `api/src/services/ticket_service.py`, `api/src/services/event_logger.py`, `api/src/core/security.py`
- Python tests: `test_<area>.py` inside `api/src/tests/` — e.g. `api/src/tests/test_auth.py`, `api/src/tests/test_mcp.py`
- React components: `PascalCase.tsx` matching the folder name — e.g. `ui/src/widgets/TicketList/TicketList.tsx`, `ui/src/pages/BoardPage/BoardPage.tsx`
- Non-component TS modules: `camelCase.ts` — e.g. `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/tokenManager.ts`, `ui/src/entities/Ticket/api/ticketApi.ts`
- Type-only modules: always `model/types.ts` inside an entity slice — e.g. `ui/src/entities/Ticket/model/types.ts`
- Slice barrel files: always `index.ts` — e.g. `ui/src/widgets/TicketList/index.ts` (contains `export { TicketList } from './TicketList'`)
- Frontend tests: co-located `*.test.ts(x)` next to the unit — e.g. `ui/src/shared/lib/hooks/useTheme.test.ts`, `ui/src/features/ThemeSwitcher/ui/ThemeSwitcher.test.tsx`
- Test setup: `ui/src/test/setup.ts`
- `snake_case` for functions and async handlers — e.g. `log_event`, `create_ticket`, `_validate_assignees`
- Private helpers are prefixed with a single underscore — e.g. `_parse_csv`, `_ticket_to_response`, `_recipients_for` in `api/src/services/event_logger.py`
- Pydantic validators are named `_<field>` and decorated with `@field_validator` — e.g. `_area`, `_status`, `_priority` in `api/src/schemas/ticket.py`
- `camelCase` for functions and hooks; hooks always start with `use` — e.g. `useUsersById` in `ui/src/shared/lib/tickets/useUsersById.ts`, `useTheme` in `ui/src/shared/lib/hooks/useTheme.ts`
- Component definitions are arrow functions assigned to a `const` with a named export — e.g. `export const TicketList = ({ ... }: Props) => { ... }` in `ui/src/widgets/TicketList/TicketList.tsx`, `export const BoardPage = () => {` in `ui/src/pages/BoardPage/BoardPage.tsx`
- Route helpers are `getRoute<Name>()` functions plus a `RoutePaths` constant — `ui/src/shared/const/router.ts`
- RTK Query endpoint names are `list<Thing>`, `get<Thing>`, `create<Thing>`, `patch<Thing>`, `delete<Thing>` and generated hooks are `use<Name>Query` / `use<Name>Mutation` — `ui/src/entities/Ticket/api/ticketApi.ts`
- Redux actions are plain verbs — `setUser`, `clear` in `ui/src/entities/User/model/authSlice.ts`
- Python: `snake_case`; module-level constants `UPPER_SNAKE_CASE` — e.g. `AREAS`, `STATUSES`, `VIEWS`, `CLOSED_STATUSES` in `api/src/core/enums.py`
- TypeScript: `camelCase` for locals; module-level constant objects `UPPER_SNAKE_CASE` — e.g. `STORAGE_KEYS` in `ui/src/shared/const/storageKeys.ts`, `PRIORITY_COLOR` in `ui/src/shared/lib/tickets/display.ts`
- Booleans read as predicates: `isAuthenticated`, `isInitializing`, `isDarkMode`, `isTokenExpiringSoon`
- `PascalCase` interfaces and type aliases; union literals are used for enums — `ui/src/entities/Ticket/model/types.ts` (`export type TicketStatus = 'IDEA' | 'BACKLOG' | ...`)
- Props are declared as a local `interface Props { ... }` in the component file (not exported) — e.g. `ui/src/widgets/TicketList/TicketList.tsx`
- Wire-format field names are kept `snake_case` in types (`reporter_id`, `body_md`, `created_at`) to mirror the API; do not camelCase them
- `PascalCase` classes; Pydantic request/response models are suffixed by role: `TicketCreate`, `TicketPatch`, `TicketResponse`, `TicketListResponse`, `BulkPatchRequest` — `api/src/schemas/ticket.py`, `api/src/api/v1/tickets.py`
- SQLAlchemy ORM classes are singular nouns: `Ticket`, `User`, `Comment`, `ActivityEvent`, `Watcher` — `api/src/models/`
- Exceptions end in `Error`: `AuthError` (`api/src/core/deps.py`), `ToolError` (`api/src/mcp_server.py`)
- Stored as uppercase strings (`TODO`, `IN_PROGRESS`, `FRONTEND`) — defined once in Python (`api/src/core/enums.py`) and mirrored by hand in TypeScript (`ui/src/entities/Ticket/model/types.ts`). Keep both in sync when adding values.

## Code Style

- No formatter config is committed (no `[tool.black]`, `[tool.ruff.format]`, or `ruff.toml` in `api/pyproject.toml`). Follow the existing style: 4-space indent, double quotes, roughly 100–120 character lines (long kwargs lists are wrapped one per line in routers, but test call sites are often single-line).
- Every module starts with a docstring and `from __future__ import annotations` (checked across `api/src/`).
- `ruff>=0.8.0` is a dev dependency (`api/pyproject.toml` under `[project.optional-dependencies] dev`) and `.ruff_cache/` exists under `api/`, but there is **no ruff rule configuration** — ruff runs with defaults. Run as `ruff check api/src`.
- No Prettier config is committed. Observed style: no semicolons, single quotes, 2-space indent (e.g. `ui/src/shared/api/rtkApi.ts`, `ui/src/entities/Ticket/api/ticketApi.ts`). Trailing commas in multi-line objects and arguments.
- Some legacy files use semicolons (e.g. `ui/src/pages/BoardPage/BoardPage.tsx` uses `;` in places); new code should follow the no-semicolon majority.
- `ui/package.json` declares `"lint": "eslint ."`, but **no ESLint dependency and no ESLint config file exist** in `ui/`. Treat `npm run lint` as non-functional; do not rely on it.
- Strictness is enforced by the TypeScript compiler through `ui/tsconfig.app.json`: `"strict": true`, `"noUnusedLocals": true`, `"noUnusedParameters": true`, `"verbatimModuleSyntax": true`, `"erasableSyntaxOnly": true`, `"noUncheckedSideEffectImports": true`.
- Use `import type { ... }` for type-only imports (required by `verbatimModuleSyntax`) — e.g. `import type { SorterResult } from 'antd/es/table/interface'` in `ui/src/widgets/TicketList/TicketList.tsx`.
- Run type checks with `npm run build` (runs `tsc -b && vite build`) in `ui/`.

## Import Organization

- `@/` → `ui/src/` (configured in `ui/vite.config.ts`, `ui/vitest.config.ts`, and `ui/tsconfig.app.json`). Use `@/` for every cross-slice import.
- Relative imports (`../`) are only used inside one slice, e.g. `ui/src/app/providers/ThemeProvider/ui/ThemeProvider.tsx` importing `../lib/ThemeContext`.
- Import direction in `ui/` is strictly `app → pages → widgets → features → entities → shared`. Never import upward.
- Import other slices only through their `index.ts` barrel. Do not deep-import, e.g. write `import { useListTicketsQuery } from '@/entities/Ticket'`, never `@/entities/Ticket/api/ticketApi`.
- Shared primitives (`ui/src/shared/`) have no dependencies on higher layers.

## Error Handling

- Domain/validation failures raise `fastapi.HTTPException` with an explicit status and a human-readable `detail` string. Example from `api/src/api/v1/tickets.py`:
- Authentication failures use the `AuthError` subclass in `api/src/core/deps.py` (401, default detail `"Not authenticated"`). Raise `AuthError("...")` rather than constructing `HTTPException` for 401s.
- Input validation is delegated to Pydantic. Field validators raise `ValueError` with the allowed set, which FastAPI converts to 422 — see `api/src/schemas/ticket.py` (`_area`, `_status`, `_priority`, `_type`).
- Use `status.HTTP_*` constants when the code is non-obvious (`status.HTTP_401_UNAUTHORIZED` in `api/src/core/deps.py`), but literal ints (`status_code=400`) are common in routers.
- Business-logic routines in `api/src/services/` raise exceptions up to the router; they do not return error tuples.
- Raise `ToolError` (defined in `api/src/mcp_server.py`, subclassing the SDK's `ToolError`) for user-facing tool failures. Plain exceptions are reported to the model as the generic "Error executing tool". This is required by `CLAUDE.md`.
- Errors surface through RTK Query's `error` and `isError` fields on hooks; components check them rather than wrapping calls in try/catch.
- Low-level network code in `ui/src/shared/api/rtkApi.ts` uses `try { ... } catch { ... } finally { ... }` and returns `null` on failure instead of throwing (see `refreshAccessToken`).
- Token refresh is de-duplicated through a shared promise (`getRefreshPromise` / `setRefreshPromise` in `ui/src/shared/api/tokenManager.ts`). Reuse this pattern for other single-flight work.
- Every ticket mutation must go through `log_event(...)` in `api/src/services/event_logger.py`. Never insert `ActivityEvent` rows directly — the function also fans out `Notification` rows to assignees, reporter, and watchers minus the actor.

## Logging

- Uses the stdlib `logging` module only for configuration: `api/src/main.py` attaches a `logging.Filter` (`_DropTokenPaths`) to `uvicorn.access` so token-bearing MCP paths (`/mcp/t/<token>/`) are not written to the access log. Keep that filter in place when changing routes.
- Application code does not emit log lines. Operational output in `api/src/main.py` and `api/src/cli.py` uses `print(...)` (for example the first-run banner printed when no users exist).
- Never log request bodies, tokens, or password values. Never log the raw `skut_` API token — it is hashed before storage (`hash_api_token` in `api/src/core/security.py`).
- No logging framework. `console.*` calls are not used in `ui/src` production code.

## Comments

- Explain *why* rather than *what*. Examples: the explanation of `updated_at` synchronisation in `api/src/models/base.py`, the rationale for `--no-experimental-webstorage` in `ui/vitest.config.ts`, and the note on the `greenlet` pin in `api/pyproject.toml`.
- Put rules that protect invariants in the module docstring (e.g. "every ticket mutation must go through `log_event`" in `api/src/services/event_logger.py`).
- Inline comments mark intentional workarounds with a dated or versioned reason where useful (`"Forced by SQLAlchemy 2.1 ... (Affini fork, 2026-10-03)"`).
- Module-level docstrings are standard and describe the module's role and any invariants — e.g. `api/src/deps.py`-style: `"""FastAPI dependencies. Forked from Skuware ..."""`.
- Function docstrings are used sparingly, mostly on public helpers and test modules.
- Used for component-level or hook-level intent, typically a short block comment above the function, e.g. the "Guards routes" block in `ui/src/app/providers/router/AuthGuard.tsx` and the `Canonical localStorage key names` block in `ui/src/shared/const/storageKeys.ts`.
- Do not add types in comments — TypeScript types are the source of truth.

## Function Design

- Python: use keyword-only arguments for multi-field calls that have side effects — `log_event(db, *, ticket, actor_id, kind, payload)` in `api/src/services/event_logger.py`.
- FastAPI route params use `Query(...)` for query filters and `Depends(...)` for `db`, `current_user`. Filters for list endpoints are plain `Optional[str]` with explicit defaults of `None`.
- TypeScript: components take a single typed `Props` object destructured in the signature, with default values inline — `({ tickets, loading, page = 1, pageSize = 50, ... }: Props)`.
- Python services return ORM objects or Pydantic response models; routers return Pydantic models with `response_model=` declared on the decorator.
- Python: `async def` everywhere in the request path. Blocking I/O is not used.
- TypeScript hooks return named objects, not tuples — e.g. `{ users, byId, nameOf, colorOf }` from `ui/src/shared/lib/tickets/useUsersById.ts`.

## Module Design

- Modules expose functions and classes directly. Package `__init__.py` files re-export the public names — e.g. `api/src/models/__init__.py` exports `ActivityEvent`, `Ticket`, `User`, etc., which the routers import from `...models`.
- Named exports only. Verified: no `export default` in `ui/src` `.tsx` components — 41 files use `export const`.
- Every slice has an `index.ts` barrel that re-exports the public surface, including types via `export type { ... }` — see `ui/src/entities/Ticket/index.ts`.
- Pages are one folder each (`ui/src/pages/<Name>Page/`) with `<Name>Page.tsx` and an `index.ts`.
- Required for every FSD slice (`entities/`, `features/`, `widgets/`, `pages/`, `shared/*`). Barrels are the only allowed cross-slice import path.
- Do not create barrel files inside `ui/src/shared/ui/` sub-components beyond the one `index.ts` per component folder that already exists (`ui/src/shared/ui/Markdown/index.ts`).

## Patterns to Follow When Adding Code

- **New backend endpoint:** add the router function in `api/src/api/v1/<area>.py`, register it in `api/src/api/v1/__init__.py`, define request/response models in `api/src/schemas/<area>.py`, and put multi-table logic in `api/src/services/`.
- **New ticket mutation:** route through `ticket_service` and call `log_event(...)`. Do not write `ActivityEvent` directly.
- **New enum value:** update `api/src/core/enums.py` **and** `ui/src/entities/Ticket/model/types.ts` in the same change.
- **New RTK endpoint:** add it inside `rtkApi.injectEndpoints` in the entity's `api/` folder (e.g. `ui/src/entities/Ticket/api/ticketApi.ts`), export the generated hook from the entity's `index.ts`, and set `providesTags` / `invalidatesTags` using the existing tag types (`Ticket`, `TicketList`, `Dashboard`, `Notification`).
- **New shared UI primitive:** place it in `ui/src/shared/ui/<Name>/` with an `index.ts`. Feature code imports it from `@/shared/ui/<Name>`.
- **Never add:** upward imports in `ui/` (e.g. `shared` importing `entities`), `ActivityEvent` rows written by hand, secrets or tokens in `localStorage` (only `STORAGE_KEYS` non-sensitive preferences belong there), or `.env` values in committed docs.

<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

## System Overview

```text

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

- Thin routers, logic in `services/`: REST handlers validate and delegate to `ticket_service` / `attachment_service`; the MCP tools call the same services so behavior matches the UI.
- Centralized side effects: every ticket mutation must go through `log_event` (`api/src/services/event_logger.py`), which writes `ActivityEvent` and fans out `Notification` rows to assignees + reporter + watchers minus the actor.
- Dual auth on one dependency: `get_current_user` (`api/src/core/deps.py`) accepts JWT access tokens and long-lived `skut_` API tokens; the MCP verifier (`ApiTokenVerifier` in `api/src/mcp_server.py`) accepts only API tokens.
- Everyone is admin: no roles or permission layer exists; any authenticated active user may call any endpoint.
- Strict FSD import direction in the UI: `app → pages → widgets → features → entities → shared`.

## Layers

- Purpose: HTTP request parsing, Pydantic validation, response shaping.
- Location: `api/src/api/v1/`
- Contains: one module per resource (`tickets.py`, `comments.py`, `attachments.py`, `notifications.py`, `dashboard.py`, `search.py`, `labels.py`, `users.py`, `auth.py`, `api_tokens.py`, `health.py`).
- Depends on: `core/deps.py`, `core/db.py`, `services/`, `schemas/`, `models/`.
- Used by: the UI via `/api/v1`, external clients.
- Purpose: Ticket lifecycle, watcher/assignee rules, event + notification writes, auth, attachment storage.
- Location: `api/src/services/`
- Contains: `ticket_service.py`, `event_logger.py`, `auth_service.py`, `attachment_service.py`.
- Depends on: `models/`, `core/enums.py`, `core/config.py`.
- Used by: REST routers, `mcp_server.py`, `cli.py`.
- Purpose: SQLAlchemy 2.x declarative ORM over SQLite.
- Location: `api/src/models/` (`base.py` holds `Base` and `TimestampMixin`)
- Contains: `User`, `ApiToken`, `Ticket`, `TicketAssignee` (M2M), `Watcher`, `Comment`, `ActivityEvent`, `Notification`, `Attachment`.
- Depends on: nothing app-internal.
- Used by: services and routers.
- Purpose: Pydantic request/response models.
- Location: `api/src/schemas/`
- Contains: `ticket.py` (`TicketCreate`, `TicketPatch`, `TicketResponse`, `TicketListResponse`, `BulkPatchRequest`), plus per-resource files.
- Used by: routers and `mcp_server.py` (which validates with `TicketCreate` / `TicketPatch`).
- Location: `api/src/core/`
- Contains: `config.py`, `db.py`, `deps.py`, `security.py`, `enums.py`.
- `app/` — providers (`StoreProvider`, `ThemeProvider`, `router/`), global bootstrap.
- `pages/` — one folder per route (`DashboardPage`, `BoardPage`, `ActivePage`, `MyBacklogPage`, `BacklogPage`, `ArchivePage`, `TicketPage`, `UsersPage`, `SettingsPage`, `LoginPage`, `HealthPage`).
- `widgets/` — composite UI blocks (`AppShell`, `Sidebar`, `Header`, `KanbanBoard`, `TicketListView`, `ActivityTimeline`, `CommentsFeed`, `NotificationBell`, …).
- `features/` — user actions (`CreateTicket`, `EditTicket`, `CommentForm`, `MarkdownEditor`, `AuthByCredentials`, `ApiTokens`, `UserForm`, `ThemeSwitcher`).
- `entities/` — domain slices with `api/`, `model/`, `index.ts` (`Ticket`, `User`, `Comment`, `Attachment`, `Notification`, `Dashboard`, `ApiToken`).
- `shared/` — `api/` (RTK base, token manager, `apiConfig`), `const/` (routes, storage keys, themes, layout), `lib/` (hooks, theme helpers, ticket display helpers), `ui/` (`Markdown`, `UserAvatar`).

## Data Flow

### Primary Request Path (REST, ticket update from UI)

### Ticket Creation (REST and MCP share the same path)

### Attachment Upload and Read

### Authentication Flow

### MCP Flow

- Server state: RTK Query cache (`rtkApi`), with tag-based invalidation.
- Auth state: Redux slice `auth` (`ui/src/entities/User/model/authSlice.ts`) with `isInitializing` and `isAuthenticated` selectors.
- Access token: module-level memory in `ui/src/shared/api/tokenManager.ts`; never persisted to storage.
- UI preferences: theme in `ThemeProvider`; sidebar collapse in `localStorage` via `STORAGE_KEYS` (`ui/src/shared/const/storageKeys.ts`).
- Local component state for modals, filters in URL (Backlog filters are URL-driven and serve as bookmarks).
- Stateless HTTP requests; all durable state in SQLite at `DATABASE_URL`. Attachments as files under `ATTACHMENTS_DIR`.

## Key Abstractions

- Purpose: The unit of work. Scalar fields plus M2M assignees and labels (JSON list).
- Examples: `api/src/models/ticket.py`, `ui/src/entities/Ticket/model/types.ts`
- Pattern: Mutations go through `create_ticket` / `update_ticket`; never mutate ORM rows in routers for business fields.
- Purpose: Append-only history; notifications point to an existing event (no duplicated payload).
- Examples: `api/src/models/event.py`, `api/src/models/notification.py`, `api/src/services/event_logger.py`
- Pattern: `log_event(db, ticket=..., actor_id=..., kind=..., payload=...)`. Kinds are in `api/src/core/enums.py` (`EVENT_KINDS`).
- Purpose: Subscribes a user to ticket notifications. Auto-added for reporter, assignees on create, and newly added assignees on reassignment (except the actor).
- Examples: `api/src/models/watcher.py`, `_add_watcher` in `api/src/services/ticket_service.py`
- Purpose: Status, area, priority, type are TEXT columns validated at the Pydantic boundary; not DB enums or lookup tables.
- Examples: `api/src/core/enums.py`; mirrored in `ui/src/entities/Ticket/model/types.ts` (keep in sync manually).
- Pattern: `VIEWS` dict maps `active | backlog | archive` to status sets used by list `?view=`.
- Purpose: Each FSD entity exposes RTK Query endpoints and hooks through `rtkApi.injectEndpoints`.
- Examples: `ui/src/entities/Ticket/api/ticketApi.ts`, `ui/src/entities/Notification/api/notificationApi.ts`, `ui/src/entities/Attachment/api/attachmentApi.ts`
- Pattern: Import from the entity's `index.ts` only.
- Purpose: Long-lived API tokens for scripts/MCP clients alongside short-lived JWTs for the browser.
- Examples: `api/src/core/deps.py` (`_resolve_user`), `api/src/models/api_token.py`

## Entry Points

- Location: `api/src/main.py` (`app = FastAPI(...)`)
- Triggers: Container start (`api/Dockerfile`), dev command in `docker-compose.dev.yml` (runs `alembic upgrade head` then uvicorn with `--reload`).
- Responsibilities: Lifespan (attachments dir, first-run hint, MCP session manager), routing, CORS, rate-limit handler.
- Location: `api/src/api/v1/health.py` (`GET /api/v1/health`); UI page `ui/src/pages/HealthPage/HealthPage.tsx` at `/health`.
- Triggers: Docker healthcheck in `docker-compose.yml`.
- Location: `api/src/mcp_server.py` (`mcp` object), mounted in `api/src/main.py` at `/mcp`.
- Triggers: MCP clients with a tracker API token.
- Location: `api/src/cli.py` (`python -m src.cli create-user | reset-password | seed`).
- Triggers: Manual operator commands, usually via `docker exec skutickr-api`.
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

### Returning raw exceptions from MCP tools

### Logging request paths for `/mcp/t/` URLs

### Hand-rolled status/area lists in the UI

### Importing across FSD slices

## Error Handling

- Validation: Pydantic models raise 422 before the service layer runs.
- Business rule violations raise `HTTPException(400)` (for example, invalid assignees in `_validate_assignees` in `api/src/api/v1/tickets.py`).
- MCP: `ToolError` for user-facing messages; other exceptions are masked.

## Cross-Cutting Concerns

<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
