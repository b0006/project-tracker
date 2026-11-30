#!/usr/bin/env bash
# ============================================================================
# deploy.sh - ship the project tracker to its box and serve it at https://tracker.planktonic.app
#
#   deploy/scripts/deploy.sh [--host deploy@77.216.159.10] [--public-host tracker.planktonic.app]
#                            [--edge traefik|caddy] [--ssh-key <file>] [--dry-run]
#
# The default target is the Planktonic VPS (user `deploy`, key ~/.planktonic/id_ed25519, root
# via passwordless sudo) behind its Traefik edge (`--edge traefik`: the route lives in
# /opt/app/edge/.env and this script never edits it). The old shared DigitalOcean droplet is
# `--host root@164.90.135.230 --public-host ulbi.soadap.com --edge caddy --ssh-key ''` (kept only
# for a rollback until it is retired).
#
# Runs on the Mac. What it does, in order:
#   1. Ships api/ ui/ deploy/ plus the bundled docs (docs/, _docs/MCP-SETUP.md) and the root
#      .dockerignore as one tarball over ssh into /opt/ulbi-tracker/releases/<stamp> (never
#      node_modules, .venv, .env, databases, test artefacts). The api image is built from that
#      release root and carries the docs; the worker's docs_sync job syncs them.
#   2. On the box (remote-install.sh):
#      - First deploy only: writes /etc/ulbi-tracker/ulbi-tracker.env (root 0600). JWT_SECRET is
#        generated ON THE BOX and never leaves it. An existing env file is never touched.
#      - Builds and starts the containers (no host ports) and waits for the API health check.
#      - Runs an origin smoke test through the UI's nginx.
#      - Caddy edge only: installs the edge site file (validated, reloaded under the edge lock,
#        rolled back on failure). Traefik edge: checks that its .env routes the public host.
#      - Flips /opt/ulbi-tracker/current, installs the nightly backup cron, keeps the last 3
#        releases.
#   3. First deploy only (no users in the DB): creates the admin user. The password is generated
#      HERE and written to $TRACKER_ACCESS_FILE (0600, outside the repo). It is sent to the box
#      over ssh stdin and never printed. Change it after the first login.
#   4. Public smoke through Cloudflare (warns only until the DNS record exists).
# ============================================================================
set -euo pipefail

HOST="${TRACKER_DEPLOY_HOST:-deploy@77.216.159.10}"
PUBLIC_HOST="${TRACKER_PUBLIC_HOST:-tracker.planktonic.app}"
EDGE="${TRACKER_EDGE:-traefik}"
SSH_KEY="${TRACKER_SSH_KEY-$HOME/.planktonic/id_ed25519}"
ADMIN_USER="${TRACKER_ADMIN_USER:-andrew}"
ADMIN_NAME="${TRACKER_ADMIN_NAME:-Andrew}"
DRY_RUN=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --host) HOST="$2"; shift 2 ;;
    --public-host) PUBLIC_HOST="$2"; shift 2 ;;
    --edge) EDGE="$2"; shift 2 ;;
    --ssh-key) SSH_KEY="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,32p' "$0"; exit 0 ;;
    *) echo "deploy: unknown argument $1" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../.." && pwd)"
ACCESS_FILE="${TRACKER_ACCESS_FILE:-$REPO/../_secrets/tracker-admin.md}"
REL="$(date +%Y%m%d-%H%M%S)-$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo nogit)"
case "$EDGE" in traefik|caddy) ;; *) echo "deploy: --edge must be traefik or caddy" >&2; exit 2 ;; esac
# Plain connections, no ControlMaster: a persisting master inherits this script's stderr and keeps
# a pipe like `deploy.sh | tee log` open after the script ends. A run opens about four connections,
# minutes apart, well under the Planktonic box's ssh limit (ufw limit: 6 in 30 s).
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=10)
[ -z "$SSH_KEY" ] || SSH+=(-i "$SSH_KEY" -o IdentitiesOnly=yes)
# Root on the box: directly as root (the droplet), else through passwordless sudo.
SUDO="sudo -n"; case "$HOST" in root@*) SUDO="" ;; esac
DC_REMOTE="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"

log() { printf '\033[1mdeploy:\033[0m %s\n' "$*"; }
die() { printf 'deploy: ERROR: %s\n' "$*" >&2; exit 1; }

[ -d "$REPO/api/src" ] && [ -d "$REPO/ui/src" ] || die "run from the project-tracker repo (api/ and ui/ not found)"
if [ -n "$(git -C "$REPO" status --porcelain 2>/dev/null)" ]; then
  log "WARN: the working tree has uncommitted changes; the release is the files on disk, not HEAD"
fi

log "release $REL -> $HOST, public host https://$PUBLIC_HOST"
if [ "$DRY_RUN" -eq 1 ]; then
  echo "  [dry-run] tar api ui deploy docs _docs/MCP-SETUP.md .dockerignore | ${SSH[*]} $HOST $SUDO tar -x -C /opt/ulbi-tracker/releases/$REL"
  echo "  [dry-run] ${SSH[*]} $HOST $SUDO bash /opt/ulbi-tracker/releases/$REL/deploy/scripts/remote-install.sh $REL $PUBLIC_HOST $EDGE"
  echo "  [dry-run] if no users exist: create lead '$ADMIN_USER', temporary password into $ACCESS_FILE"
  exit 0
fi

if [ "$EDGE" = caddy ]; then EDGE_CONTAINER=edge; else EDGE_CONTAINER=edge-traefik-1; fi
"${SSH[@]}" "$HOST" "$SUDO docker inspect -f '{{.State.Running}}' $EDGE_CONTAINER" >/dev/null \
  || die "cannot reach $HOST over ssh (key-only), or docker / the edge container $EDGE_CONTAINER is missing there"

# --- 1. ship the release -----------------------------------------------------
log "shipping api/ ui/ deploy/ docs/ _docs/MCP-SETUP.md .dockerignore to /opt/ulbi-tracker/releases/$REL"
# COPYFILE_DISABLE + --no-mac-metadata/--no-xattrs: no AppleDouble `._*` files on the box
# (alembic loads every *.py in versions/, so a `._0001_x.py` would take the API down).
# The symlinked .venv/node_modules and their *.nosync targets are excluded.
COPYFILE_DISABLE=1 tar -C "$REPO" --no-mac-metadata --no-xattrs --no-fflags -czf - \
  --exclude='api/.venv' --exclude='api/.venv.nosync' --exclude='api/.env' --exclude='api/data' \
  --exclude='api/_test_attachments' --exclude='api/.pytest_cache' --exclude='api/.ruff_cache' \
  --exclude='ui/node_modules' --exclude='ui/node_modules.nosync' --exclude='ui/dist' \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.DS_Store' --exclude='*.db' --exclude='*.db-*' \
  --exclude='* 2.*' --exclude='._*' \
  api ui deploy docs _docs/MCP-SETUP.md .dockerignore \
  | "${SSH[@]}" "$HOST" "$SUDO mkdir -p /opt/ulbi-tracker/releases/$REL && $SUDO tar -xzf - -C /opt/ulbi-tracker/releases/$REL"

# --- 2. install on the box ---------------------------------------------------
log "building and starting on the box"
"${SSH[@]}" "$HOST" "$SUDO bash /opt/ulbi-tracker/releases/$REL/deploy/scripts/remote-install.sh $REL $PUBLIC_HOST $EDGE"

# --- 3. first admin (only when the database has no users) --------------------
users="$("${SSH[@]}" "$HOST" "$SUDO $DC_REMOTE exec -T api python -c 'import asyncio
from sqlalchemy import func, select
from src.core.db import SessionLocal
from src.models import User
async def n():
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(User))).scalar_one()
print(asyncio.run(n()))'" | tr -d '[:space:]')"
if [ "$users" = "0" ]; then
  log "no users yet: creating lead '$ADMIN_USER'"
  # The CLI generates a one-time temporary password and prints it once; it takes no --password
  # (01-04, T-01-20). Capture it straight into the access file, never to the terminal.
  out="$("${SSH[@]}" "$HOST" "$SUDO $DC_REMOTE exec -T api python -m src.cli create-user --username $ADMIN_USER --name \"$ADMIN_NAME\" --role lead")"
  PW="$(printf '%s\n' "$out" | sed -n 's/^Temporary password (shown once): //p')"
  unset out
  if [ -z "$PW" ]; then
    log "ERROR: create-user did not return a temporary password"
    exit 1
  fi
  umask 077
  mkdir -p "$(dirname "$ACCESS_FILE")"
  {
    echo "# Project tracker: first lead login"
    echo
    echo "- URL: https://$PUBLIC_HOST"
    echo "- Username: $ADMIN_USER"
    echo "- Temporary password: $PW"
    echo
    echo "Created by deploy.sh $(date '+%Y-%m-%d %H:%M'). The tracker asks you to set your own"
    echo "password at the first sign-in. Then delete this file."
  } >"$ACCESS_FILE"
  chmod 600 "$ACCESS_FILE"
  unset PW
  log "admin password written to $ACCESS_FILE (not printed)"
else
  log "users in the database: $users (no admin created)"
fi

# --- 4. public smoke (warn only) --------------------------------------------
if out="$(curl -fsS -m 15 "https://$PUBLIC_HOST/api/v1/health" 2>/dev/null)"; then
  log "public: https://$PUBLIC_HOST/api/v1/health -> $out"
else
  log "WARN: https://$PUBLIC_HOST is not reachable yet. It needs a Cloudflare record: A $PUBLIC_HOST -> the box IP, proxied, and (Traefik) the edge route."
fi
log "done: release $REL"
