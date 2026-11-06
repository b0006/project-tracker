# Project Tracker

Task tracker for **ulbi-project-group-12**: a Jira-lite with a Kanban board, tickets, comments, attachments with paste-in screenshots, watchers, notifications, FTS5 search, per-user API tokens and an **MCP endpoint** (`/mcp`) for AI clients. See [_docs/MCP-SETUP.md](_docs/MCP-SETUP.md).

**Live:** https://ulbi.soadap.com (shared DigitalOcean droplet behind Cloudflare; see [deploy/README.md](deploy/README.md)).

Based on SkuTickr (April 2026). Roadmap:
- **P1:** ✅ MCP endpoint (10 tools). Next: an observer role and self-service token docs.
- **P2:** sprints, GitHub integration (PR/branch → ticket links, automatic status changes), and the Friday weekly-report generator.

## Quick start (local)

```bash
# API: Python 3.12 or 3.13
cd api && python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cp ../.env.example ../.env      # then set JWT_SECRET=$(openssl rand -hex 32)
.venv/bin/alembic upgrade head && .venv/bin/uvicorn src.main:app --reload --port 8100
.venv/bin/python -m pytest -q

# UI
cd ui && npm ci && npm run dev  # http://localhost:5173
npm test && npm run build
```

> **iCloud Drive users:** keep `node_modules` and `.venv` out of sync. Make them `*.nosync` directories and symlink to them (`ln -s node_modules.nosync node_modules`). Both are git-ignored.

---

## Original SkuTickr notes

Internal ticket tracker originally built for the Skuware team. Jira-lite — tickets, dashboards, watchers, notifications, attachments, FTS5 search, markdown everywhere. Public-internet-safe. Claude-Code-friendly API.

## Stack

- **Backend**: FastAPI + SQLAlchemy + Alembic + SQLite (with FTS5).
- **Frontend**: React 19 + Vite 7 + AntD 6 + RTK Query + Feature-Sliced Design (English-only, no i18n).
- **Auth**: JWT access (12h) + refresh (7d, httpOnly cookie). Passwords Argon2id (via `argon2-cffi`).
- **Infra**: two Docker containers (`api`, `ui`) + two named volumes (`skutickr-data`, `skutickr-attachments`).

---

## Local dev

```bash
# From SkuTickr/
cp .env.example .env
# Generate a real JWT secret and paste into .env:
openssl rand -hex 32

docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

- API at http://localhost:8100 (Swagger at http://localhost:8100/docs).
- UI at http://localhost:5173.

On first boot the API will print a hint in the logs telling you how to create your first user.

### Create the first user

No self-signup. Create it via CLI:

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username you --name "You" --password 'YourPassword123!'
```

### Seed demo data (dev only)

```bash
docker exec -it skutickr-api python -m src.cli seed
```

Creates three users (`admin@local`, `claude@local`, `qa@local`) and ~5 sample tickets across areas. Idempotent — safe to re-run.

### Create the Claude system user

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username claude --name "Claude Code" --password 'ClaudePass123!'
```

Log in as Claude once in the UI, open **Settings → API tokens**, click **Issue token**, copy the raw token (shown once only), paste into Claude's environment as `SKUTICKR_API_TOKEN`.

### Reset a password

```bash
docker exec -it skutickr-api python -m src.cli reset-password \
  --username you --password 'NewPassword123!'
```

---

## Deployment (aaPanel + Let's Encrypt)

Assumes your server has aaPanel + Docker installed and a domain pointed at the server.

### 1. Check out the repo on the server

```bash
cd ~ && git clone https://github.com/SkuwareWMS/Skuware-WMS.git
cd Skuware-WMS/SkuTickr
```

### 2. Generate production env

```bash
cp .env.example .env
nano .env
```

Edit:

```dotenv
JWT_SECRET=<output of: openssl rand -hex 32>
CORS_ORIGINS=["https://skutickr.yourdomain.com"]
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
COOKIE_DOMAIN=.yourdomain.com
LOGIN_RATE_LIMIT=5/minute
VITE_API_BASE_URL=https://skutickr.yourdomain.com
```

### 3. Start the containers

```bash
docker compose up -d --build
```

### 4. Configure aaPanel site + SSL

In aaPanel:

1. **Website → Add site** → domain `skutickr.yourdomain.com`, no PHP, no DB.
2. **Site → SSL → Let's Encrypt** → issue cert (auto-renew on).
3. **Site → Reverse proxy** — add:

| Path         | Target                          | Notes |
|--------------|---------------------------------|-------|
| `/api/`      | `http://127.0.0.1:8100/api/`    | Preserve `/api/` prefix. |
| `/`          | `http://127.0.0.1:5173/`        | UI. |

Or if you prefer to serve the UI as a production build (faster, no Vite dev server in prod), add a multi-stage Dockerfile that runs `npm run build` and serves `dist/` via nginx. Vite-dev-in-prod works fine for a 3-person internal tool, so it's not mandatory.

### 5. Bootstrap the first user

```bash
ssh yourserver
docker exec -it skutickr-api python -m src.cli create-user \
  --username you --name "You" --password 'SomethingLongAndPrivate123!'
```

Visit `https://skutickr.yourdomain.com`, log in. Done.

### 6. Issue Claude's API token

Create the `claude@local` user (either from Users page in the UI or via CLI), log in as them once, **Settings → API tokens → Issue token** → copy the value into Claude's env. That token can hit the API from anywhere you run Claude Code.

---

## Backups

SQLite DB + attachments are the entire state. Both live in named Docker volumes.

### Ad-hoc

```bash
docker cp skutickr-api:/data/skutickr.db ./backup/skutickr-$(date +%F).db
docker cp skutickr-api:/data/attachments ./backup/attachments-$(date +%F)
```

### Daily cron (on the host)

```cron
0 2 * * * docker exec skutickr-api sqlite3 /data/skutickr.db ".backup /data/backup-$(date +\%F).db"
5 2 * * * rsync -a /var/lib/docker/volumes/skutickr-attachments/_data/ /backups/skutickr-attachments/
```

### Restore

```bash
docker compose down
docker cp ./backup/skutickr-2026-04-20.db skutickr-api:/data/skutickr.db
docker compose up -d
```

---

## Testing

```bash
docker exec skutickr-api pytest                 # backend
docker exec skutickr-ui npm test                # frontend (when a test is added)
```

---

## API access for Claude Code

```bash
curl -H "Authorization: Bearer $SKUTICKR_API_TOKEN" \
  https://skutickr.yourdomain.com/api/v1/tickets?assignee=me&view=current
```

API tokens are per-user, `sha256`-hashed server-side, and revokable anytime from **Settings → API tokens**.

---

## Version history

See [CHANGELOG.md](./CHANGELOG.md).

## Architecture notes

See [CLAUDE.md](./CLAUDE.md).
