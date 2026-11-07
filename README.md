# Project Tracker

A lean, anti-Jira task tracker for **ulbi-project-group-12**: Kanban board, tickets, comments, attachments with paste-in screenshots, watchers, in-app notifications, FTS5 search, per-user API tokens and an **MCP endpoint** (`/mcp`) for AI clients ([_docs/MCP-SETUP.md](_docs/MCP-SETUP.md), in Russian). Two roles, `lead` and `member`; accounts are created by a lead with a one-time temporary password that must be changed at first login.

**Live:** https://ulbi.soadap.com (shared DigitalOcean droplet behind Cloudflare and the shared Caddy edge). Deploy runbook: [deploy/README.md](deploy/README.md).

**Design:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (components, data model, request flows, deploy topology, known gaps), ADRs in [docs/adr/](docs/adr/README.md), working rules for contributors and AI assistants in [CLAUDE.md](CLAUDE.md). Roadmap and planning state: `.planning/` (GSD).

Stack: FastAPI + SQLAlchemy 2 (async) + SQLite (WAL, FTS5) + Alembic · React 19 + Vite 7 + Ant Design 6 + RTK Query (FSD, English UI) · MCP 2.x.

## Quick start (local)

```bash
# API: Python 3.12+ (CI and the Docker image use 3.12); dependencies are pinned in api/uv.lock
cd api && uv sync --locked                       # or: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cp ../.env.example ../.env                       # then set JWT_SECRET=$(openssl rand -hex 32)
.venv/bin/alembic upgrade head
.venv/bin/uvicorn src.main:app --reload --port 8100
.venv/bin/python -m pytest -q

# UI (another terminal)
cd ui && npm ci && npm run dev                   # http://localhost:5173
npm test && npm run lint && npm run build
```

Or with Docker: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build` (API on :8100 with Swagger at `/docs`, UI on :5173).

> **iCloud Drive:** keep `node_modules` and `.venv` out of sync. They are `*.nosync` directories with symlinks (`ln -s node_modules.nosync node_modules`); both are git-ignored, and vitest/ESLint exclude `*.nosync`.

### First user and accounts

There is no self-signup. Create the first lead with the CLI; it prints a one-time temporary password (there is no `--password` option):

```bash
cd api && .venv/bin/python -m src.cli create-user --username you --name "You" --role lead
```

Log in, set your own password on the forced "Set your password" screen, then create teammates on the **Users** page (each gets a temporary password shown once). Other CLI commands: `reset-password --username <u>` (new temp password; that user's sessions and API tokens are revoked) and `set-role --username <u> --role lead|member` (recovery; it never removes the last lead). `seed` creates dev demo data and refuses to run when `ENVIRONMENT=production`.

### AI clients and scripts

Issue a personal token in **Settings → API tokens** (`skut_…`, shown once, sha256-hashed on the server, revocable). Use it as `Authorization: Bearer <token>` for the REST API under `/api/v1` or for the MCP endpoint at `/mcp/`. Setup for Cline, Roo, OpenCode and Zed: [_docs/MCP-SETUP.md](_docs/MCP-SETUP.md).

## Production

Deploy only with `deploy/scripts/deploy.sh` from this repo (see [deploy/README.md](deploy/README.md)): it ships a release to the droplet, takes an integrity-checked SQLite snapshot before migrating, starts the containers with `ENVIRONMENT=production` (the API refuses the dev JWT secret), installs the edge site file and smoke-tests `https://ulbi.soadap.com/api/v1/health`. Nightly backups are installed by the same script. CI (`.github/workflows/ci.yml`) runs the api, ui and contract jobs on every push and PR.

## Version history

See [CHANGELOG.md](./CHANGELOG.md). This project started as a fork of SkuTickr (April 2026); its original aaPanel deployment notes are obsolete and were removed.
