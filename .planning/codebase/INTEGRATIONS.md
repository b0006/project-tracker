---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# External Integrations

**Analysis Date:** 2026-11-06

## APIs & External Services

**Outbound third-party APIs:**
- None detected in application code. No HTTP client calls to external SaaS from `api/src/` (httpx and requests are only in dev/test deps and egg-info metadata). No analytics, error-tracking, or CDN scripts were found in `ui/src/` or `ui/index.html`.

**Inbound API consumers (first-party):**
- React SPA - Calls the REST API at `/api/v1` via RTK Query and raw `fetch` (`ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/apiConfig.ts`)
- MCP clients (Claude Code, Cline, Cursor-style clients, and other MCP-capable tools) - Connect to `/mcp/` over streamable HTTP with a personal `skut_` API token (`api/src/mcp_server.py`, `api/src/main.py`, `_docs/MCP-SETUP.md`)

## Data Storage

**Databases:**
- SQLite (single file) - Primary and only datastore
  - Connection: `DATABASE_URL` (default `sqlite+aiosqlite:////data/skutickr.db`; compose sets `sqlite+aiosqlite:////data/tracker.db`)
  - Client: SQLAlchemy 2.x async engine with aiosqlite (`api/src/core/db.py`)
  - Pragmas on connect: `foreign_keys=ON`, `journal_mode=WAL`
  - Full-text search: FTS5 virtual tables `tickets_fts` and `comments_fts` with sync triggers (`api/alembic/versions/0002_tickets_and_friends.py`)
  - Migrations: Alembic, run at container start (`alembic upgrade head` in `api/Dockerfile` and `deploy/compose.yml`)
  - Test DB: in-memory SQLite via `api/src/tests/conftest.py`

**File Storage:**
- Local filesystem only
  - Attachments written to `ATTACHMENTS_DIR` (default `/data/attachments`) with UUID-based stored names (`api/src/services/attachment_service.py`)
  - Max size `MAX_UPLOAD_SIZE_BYTES` (default 25 MB); nginx `client_max_body_size 26m` in `ui/nginx.conf`
  - Production bind mount: `/var/lib/ulbi-tracker/data/attachments` (`deploy/compose.yml`)

**Caching:**
- None. No Redis or memcached. Session state is stateless JWT plus DB-backed API tokens.

## Authentication & Identity

**Auth Provider:**
- Custom, first-party. No external identity provider (no OAuth/OIDC/SSO SDK in the codebase).
  - Passwords: Argon2id via `argon2-cffi` (`api/src/core/security.py`)
  - Web sessions: short-lived access JWT (HS256, 12h by default) held only in memory on the client (`ui/src/shared/api/tokenManager.ts`) plus long-lived refresh JWT (7d) in an HTTP-only cookie named by `REFRESH_TOKEN_COOKIE_NAME` (default `skutickr_refresh_token`), set in `api/src/api/v1/auth.py`
  - Cookie flags configurable: `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`
  - Programmatic/MCP access: personal API tokens prefixed `skut_`, stored hashed (`hash_api_token` in `api/src/core/security.py`), managed in `api/src/api/v1/api_tokens.py` and the UI's `ui/src/features/ApiTokens/`
  - MCP auth: custom `TokenVerifier` (`api/src/mcp_server.py`) validates bearer `skut_` tokens; no OAuth flow, although the MCP SDK advertises OAuth protected-resource metadata at `/.well-known/oauth-protected-resource/mcp` (`_docs/MCP-SETUP.md`, `deploy/README.md`)
  - Brute-force protection: `slowapi` limiter on login, default `5/minute` per client IP (`api/src/api/v1/auth.py`)

## Monitoring & Observability

**Error Tracking:**
- None (no Sentry or similar SDK detected)

**Logs:**
- Python `logging` and uvicorn access logs to stdout. A filter drops access-log lines containing `/mcp/t/` so the token-in-URL form is never logged (`api/src/main.py`, `_DropTokenPaths`)
- Container JSON-file logs, 10 MB x 3 rotation (`deploy/compose.yml` `x-log`)
- nginx `access_log off` for `/mcp` locations (`ui/nginx.conf`)
- Health endpoint `GET /api/v1/health` (`api/src/api/v1/health.py`), also a UI page `ui/src/pages/HealthPage/HealthPage.tsx`; nginx `/healthz` returns `ok`

## CI/CD & Deployment

**Hosting:**
- Self-managed DigitalOcean droplet, deployed by SSH from `deploy/scripts/deploy.sh` and bootstrapped by `deploy/scripts/remote-install.sh`
- Releases under `/opt/ulbi-tracker/releases/<stamp>-<sha>` with `/opt/ulbi-tracker/current` symlink (per `deploy/README.md`)

**Edge / TLS / DNS:**
- Cloudflare: DNS A record for `ulbi` in zone `soadap.com`, proxied, managed via `deploy/scripts/dns.sh` (Cloudflare API, uses a local key file outside the repo; not read here)
- Caddy edge (shared container `edge`): site file rendered from `deploy/edge/ulbi.caddy` by `deploy/scripts/install-edge-site.sh`, Cloudflare origin certificate mounted at `/certs/`
- Docker network `edge` (external) with alias `ulbi-web`

**CI Pipeline:**
- None detected (no `.github/workflows`, `.gitlab-ci.yml`, or similar in the repo root)

## Environment Configuration

**Required env vars (production, per `.env.example` and `deploy/README.md`):**
- `JWT_SECRET` - signing key for JWTs (generated on the box at install)
- `DATABASE_URL`, `ATTACHMENTS_DIR`
- `CORS_ORIGINS` - JSON array of allowed origins
- `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`, `REFRESH_TOKEN_COOKIE_NAME`
- `PUBLIC_API_URL`, `PUBLIC_UI_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` - MCP DNS-rebinding protection
- `VITE_API_BASE_URL` (build arg; empty string in production means same-origin), `VITE_APP_NAME`
- `TRACKER_DATA_DIR`, `TRACKER_APP_NAME`, `RELEASE` - compose-level variables

**Secrets location:**
- Production: `/etc/ulbi-tracker/ulbi-tracker.env` on the droplet (root, mode 0600), referenced by `deploy/compose.yml` via `--env-file`
- Local development: a `.env` file at the repo root (copied from `.env.example`), loaded by `docker-compose.yml` `env_file` and by pydantic-settings. Contents are not recorded in this document.
- Initial admin password is kept outside the repo per `deploy/README.md`. Cloudflare credentials are kept outside the repo per `deploy/README.md`.

## Webhooks & Callbacks

**Incoming:**
- None. No webhook receivers found in `api/src/api/v1/`.

**Outgoing:**
- None. The app does not call external webhooks. In-app notifications are stored in the DB (`api/src/models/notification.py`, `ui/src/widgets/NotificationBell/`) and are not pushed externally.

## Other Network Dependencies

- Russian-ISP throttling of Cloudflare-proxied hosts is an operational risk noted in `deploy/README.md` (connections stalling after about 16 KB). Not a code integration, but affects upload and UI reachability for the team.

---

*Integration audit: 2026-11-06*
