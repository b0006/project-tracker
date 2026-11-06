---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# Technology Stack

**Analysis Date:** 2026-11-06

## Languages

**Primary:**
- Python 3.12+ - Entire backend under `api/src/` and migrations under `api/alembic/` (`requires-python = ">=3.12"` in `api/pyproject.toml`; Docker base `python:3.12-slim` in `api/Dockerfile`)
- TypeScript ~5.9.3 - Entire frontend under `ui/src/` (`ui/package.json`, `ui/tsconfig.app.json`)

**Secondary:**
- SQL (SQLite dialect, incl. FTS5 virtual tables) - Schema in `api/alembic/versions/0001_initial_users_and_api_tokens.py`, `api/alembic/versions/0002_tickets_and_friends.py`, and later revisions `0003`-`0005`
- Shell - Deployment and backup scripts in `deploy/scripts/` (`deploy.sh`, `backup.sh`, `remote-install.sh`, `install-edge-site.sh`, `dns.sh`)
- CSS - `ui/src/widgets/Sidebar/Sidebar.css`
- Caddyfile syntax - `deploy/edge/ulbi.caddy` (template for the shared edge)
- nginx config - `ui/nginx.conf`

## Runtime

**Backend:**
- CPython 3.12 (uvicorn ASGI server)
- Package manager: pip with setuptools-style project metadata in `api/pyproject.toml` (Dockerfile runs `pip install -e ".[dev]"`)
- Lockfile: missing (no `uv.lock` or pinned requirements file under `api/`; versions are lower bounds only)

**Frontend:**
- Node.js 22 (`node:22-slim` in `ui/Dockerfile`, `node:22-alpine` in `ui/Dockerfile.prod`)
- Package manager: npm
- Lockfile: present (`ui/package-lock.json`; `Dockerfile.prod` uses `npm ci`)
- Build output: `ui/dist/` (gitignored build artifact)

**Production runtime (containers):**
- `api` service: `api/Dockerfile` (python:3.12-slim, runs `alembic upgrade head` then `uvicorn src.main:app --port 8100`)
- `ui` service: `ui/Dockerfile.prod` (multi-stage: node:22-alpine build, then nginx:alpine serving static files and proxying `/api/` and `/mcp` to the API)

## Frameworks

**Backend core:**
- FastAPI >=0.115.0 - HTTP API, mounted under `/api/v1` (`api/src/main.py`, routers in `api/src/api/v1/`)
- Starlette (transitive via FastAPI) - `app.mount("/mcp", ...)` for the MCP sub-app
- SQLAlchemy >=2.0.36, <2.1 (asyncio extension) - ORM and async sessions (`api/src/core/db.py`, models in `api/src/models/`)
- Alembic >=1.14.0 - Schema migrations (`api/alembic.ini`, `api/alembic/env.py`)
- Pydantic >=2.10.0 with pydantic-settings >=2.7.0 - Schemas in `api/src/schemas/` and settings in `api/src/core/config.py`
- MCP SDK `mcp` >=2.3,<3 - Model Context Protocol server built with `MCPServer` in `api/src/mcp_server.py`

**Frontend core:**
- React ^19.2.0 and react-dom ^19.2.0 - UI (`ui/src/main.tsx`)
- Ant Design (`antd`) ^6.3.1 with `@ant-design/icons` ^6.1.0 - Component library (themes in `ui/src/app/providers/ThemeProvider/config/themeConfig.ts`)
- Redux Toolkit ^2.11.0 and react-redux ^9.2.0 - State; RTK Query base API in `ui/src/shared/api/rtkApi.ts`
- react-router-dom ^7.9.6 - Client routing (`ui/src/app/providers/router/AppRouter.tsx`)
- react-markdown ^10.0.0 with remark-gfm ^4.0.1, rehype-raw ^7.0.0, rehype-sanitize ^6.0.0 - Markdown rendering (`ui/src/shared/ui/Markdown/Markdown.tsx`)
- @dnd-kit/core ^6.3.1 and @dnd-kit/utilities ^3.2.2 - Kanban drag and drop (`ui/src/widgets/KanbanBoard/KanbanBoard.tsx`)

**Testing:**
- pytest >=8.3.0 with pytest-asyncio >=0.24.0 (`asyncio_mode = "auto"`, `testpaths = ["src/tests"]`) - Backend tests in `api/src/tests/`
- httpx >=0.28.0 - Test client (dev extra)
- Vitest ^4.0.18 with jsdom ^28.1.0 and @testing-library/react ^16.3.2, @testing-library/jest-dom ^6.9.1 - Frontend tests (`ui/vitest.config.ts`, `ui/src/test/setup.ts`)

**Build/Dev:**
- Vite ^7.2.4 with @vitejs/plugin-react ^5.1.1 - Dev server and bundler (`ui/vite.config.ts`)
- TypeScript ~5.9.3 - `tsc -b` runs as part of `npm run build` (`ui/package.json`)
- ruff >=0.8.0 - Python lint and format (dev extra; `api/.ruff_cache` present)
- ESLint - `npm run lint` script exists, but no ESLint config file was found at the repo root or under `ui/`
- Docker and Docker Compose - `docker-compose.yml`, `docker-compose.dev.yml`, `deploy/compose.yml`

## Key Dependencies

**Critical (backend):**
- `sqlalchemy[asyncio]` <2.1 plus `greenlet` >=3.0 - Pinned upper bound and explicit greenlet because SQLAlchemy 2.1 no longer installs greenlet and the asyncio extension fails on import without it (comment in `api/pyproject.toml`)
- `aiosqlite` >=0.20.0 - Async SQLite driver for `sqlite+aiosqlite` URLs
- `pyjwt` >=2.10.0 - Access and refresh JWTs, HS256 (`api/src/core/security.py`)
- `argon2-cffi` >=23.1.0 - Argon2id password hashing and API token hashing (`api/src/core/security.py`)
- `slowapi` >=0.1.9 - Per-IP rate limiting on login (`api/src/api/v1/auth.py`, `LOGIN_RATE_LIMIT` default `5/minute`)
- `python-multipart` >=0.0.20 - Multipart uploads for attachments (`api/src/api/v1/attachments.py`)
- `email-validator` >=2.2.0 - Pydantic email fields for users
- `typer` >=0.15.0 - Admin CLI `python -m src.cli` (`api/src/cli.py`)
- `uvicorn[standard]` >=0.32.0 - ASGI server

**Critical (frontend):**
- `antd` and `react` - Core UI; the theme provider and tokens depend on Ant Design 6 APIs
- `@reduxjs/toolkit` - RTK Query drives all API calls (`ui/src/entities/*/api/*.ts`)
- `react-markdown` + `rehype-sanitize` - Ticket and comment bodies are rendered as Markdown; sanitization is the XSS guard

**Infrastructure (backend):**
- SQLite with FTS5 - Full-text search over tickets and comments (`api/alembic/versions/0002_tickets_and_friends.py`, `api/src/api/v1/search.py`)
- Local filesystem - Attachments stored by UUID name under `ATTACHMENTS_DIR` (`api/src/services/attachment_service.py`)

## Configuration

**Environment:**
- Backend settings are read by `pydantic-settings` from environment variables and `.env` in the working directory (`api/src/core/config.py`). Key variables: `JWT_SECRET`, `JWT_ACCESS_TOKEN_EXPIRE_HOURS`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS`, `DATABASE_URL`, `ATTACHMENTS_DIR`, `MAX_UPLOAD_SIZE_BYTES`, `CORS_ORIGINS`, `REFRESH_TOKEN_COOKIE_NAME`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`, `LOGIN_RATE_LIMIT`, `PUBLIC_API_URL`, `PUBLIC_UI_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`
- Template of variable names: `.env.example` at repo root (values intentionally not recorded here)
- Frontend build-time variables (Vite inlines them): `VITE_API_BASE_URL` (default `http://localhost:8100` in `ui/src/shared/api/apiConfig.ts`), `VITE_APP_NAME`, and dev-only `VITE_HMR_HOST` / `VITE_HMR_PORT` (`ui/vite.config.ts`)
- Production env file lives on the host at `/etc/ulbi-tracker/ulbi-tracker.env` (referenced by `deploy/compose.yml`; not in repo)
- Database default: `sqlite+aiosqlite:////data/skutickr.db` in code; compose and deploy override to `tracker.db`

**Build:**
- `ui/vite.config.ts` - Vite config, `@` alias to `ui/src`, dev server on port 5173
- `ui/vitest.config.ts` - Vitest config (jsdom, `--no-experimental-webstorage` exec flag)
- `ui/tsconfig.json`, `ui/tsconfig.app.json`, `ui/tsconfig.node.json` - TypeScript project references (strict mode, `verbatimModuleSyntax`, `@/*` path alias)
- `api/alembic.ini` - Migration config
- `api/pyproject.toml` - Python project, dependencies and pytest settings
- `ui/nginx.conf` - Production SPA serving, security headers, `/api/` and `/mcp` reverse proxy

## Platform Requirements

**Development:**
- Python 3.12+ for the API, Node.js 22 for the UI (matching the Dockerfiles)
- Docker Compose for the containerized dev stack (`docker-compose.dev.yml` bind-mounts `api/src`, `api/alembic`, and `ui/src` with hot reload)
- Ports: API 8100, Vite dev server 5173

**Production:**
- Single DigitalOcean droplet running Docker, project compose name `ulbi-tracker` (`deploy/compose.yml`)
- Shared Caddy edge with Cloudflare origin certificate terminates TLS and reverse-proxies to the UI container alias `ulbi-web` on the external `edge` Docker network (`deploy/edge/ulbi.caddy`)
- Persistent data bind-mounted from `/var/lib/ulbi-tracker/data` (SQLite DB and attachments); nightly backup via cron (`deploy/cron/ulbi-tracker-backup`, `deploy/scripts/backup.sh`)
- Public host: `ulbi.soadap.com` (domain from `deploy/README.md`)

---

*Stack analysis: 2026-11-06*
