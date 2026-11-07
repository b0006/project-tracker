#!/usr/bin/env bash
# Remote half of deploy.sh. Runs as root on the droplet from the shipped release:
#   remote-install.sh <release> <public-host>
# Changes nothing host-wide (no ufw, sshd, Docker daemon or prune changes).
set -euo pipefail
REL="${1:?release}"; PUBLIC_HOST="${2:?public host}"
BASE=/opt/ulbi-tracker; RDIR="$BASE/releases/$REL"
ENV_DIR=/etc/ulbi-tracker; ENV_FILE=$ENV_DIR/ulbi-tracker.env
DATA=/var/lib/ulbi-tracker/data
DC="docker compose -p ulbi-tracker -f $RDIR/deploy/compose.yml --env-file $ENV_FILE"
log() { printf 'remote: %s\n' "$*"; }
die() { printf 'remote: ERROR: %s\n' "$*" >&2; exit 1; }

# --- preflight ---------------------------------------------------------------
[ "$(docker inspect -f '{{.State.Running}}' edge 2>/dev/null || true)" = "true" ] || die "the shared edge container is not running"
docker network inspect edge >/dev/null 2>&1 || die "the docker network 'edge' does not exist"

# --- first deploy: env file (secret generated here, never leaves the box) -----
if [ ! -f "$ENV_FILE" ]; then
  log "writing $ENV_FILE (first deploy)"
  umask 077
  mkdir -p "$ENV_DIR"
  # JWT_REFRESH_TOKEN_EXPIRE_DAYS=14 is the production session length (the code default is 7);
  # ADR 0004/0012 and docs/ARCHITECTURE.md document 14. This file is written on first deploy only.
  cat >"$ENV_FILE" <<ENVF
# Project tracker production settings (root 0600). Created by remote-install.sh $(date -u +%FT%TZ).
JWT_SECRET=$(openssl rand -hex 32)
JWT_ACCESS_TOKEN_EXPIRE_HOURS=12
JWT_REFRESH_TOKEN_EXPIRE_DAYS=14
CORS_ORIGINS=["https://$PUBLIC_HOST"]
REFRESH_TOKEN_COOKIE_NAME=tracker_refresh_token
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
COOKIE_DOMAIN=
LOGIN_RATE_LIMIT=10/minute
MAX_UPLOAD_SIZE_BYTES=26214400
PUBLIC_API_URL=https://$PUBLIC_HOST
PUBLIC_UI_URL=https://$PUBLIC_HOST
MCP_ALLOWED_HOSTS=$PUBLIC_HOST
MCP_ALLOWED_ORIGINS=https://$PUBLIC_HOST,https://claude.ai
ENVF
  chmod 600 "$ENV_FILE"
fi
[ "$(stat -c '%a %U' "$ENV_FILE")" = "600 root" ] || die "$ENV_FILE must be root 0600"
mkdir -p "$DATA/attachments" "$DATA/backups" "$BASE/releases"
chmod 700 /var/lib/ulbi-tracker "$DATA"

# macOS metadata files must never reach the images.
find "$RDIR" -name '._*' -type f -delete 2>/dev/null || true

# --- build + start -------------------------------------------------------------
log "compose build (release $REL)"
RELEASE="$REL" $DC build --pull -q

# --- pre-deploy DB snapshot (WR-12) --------------------------------------------------
# `compose up` starts the new api, whose command runs `alembic upgrade head` at once. Take a
# restore point first, so a release that fails after the migration can go back to the old code
# with the matching schema (deploy/README.md "Rollback"). Runs in a throwaway, network-less
# container from the image just built; touches only $DATA. A failed snapshot stops the deploy
# before anything changed.
if [ -f "$DATA/tracker.db" ]; then
  SNAP="pre-deploy-$REL.sqlite"
  log "snapshot $DATA/backups/$SNAP"
  docker run --rm -i --network none -v "$DATA:/data" "ulbi-tracker-api:$REL" \
    python - /data/tracker.db "/data/backups/$SNAP" <"$RDIR/deploy/scripts/snapshot_db.py" \
    || die "pre-deploy snapshot failed; nothing was changed"
  # keep the last 5 pre-deploy snapshots (the nightly backups have their own 14-day rotation)
  ls -1t "$DATA"/backups/pre-deploy-*.sqlite 2>/dev/null | tail -n +6 | while read -r old; do rm -f "$old"; done
else
  log "no database yet (first deploy): no snapshot"
fi

log "compose up"
RELEASE="$REL" $DC up -d --remove-orphans

st=starting
for _ in $(seq 1 45); do
  st="$(docker inspect -f '{{.State.Health.Status}}' ulbi-tracker-api-1 2>/dev/null || echo starting)"
  [ "$st" = "healthy" ] && break
  sleep 2
done
[ "$st" = "healthy" ] || { $DC logs --tail 60 api >&2 || true; die "api did not become healthy"; }

# --- origin smoke through the UI's nginx (what the edge talks to) ------------------
health="$($DC exec -T ui wget -qO- http://127.0.0.1/api/v1/health)" || die "origin smoke failed: nginx -> api"
log "origin: /api/v1/health -> $health"
$DC exec -T ui wget -qO- http://127.0.0.1/ | grep -q '<div id="root">' || die "origin smoke failed: UI index"
code="$($DC exec -T ui sh -c "wget -S -qO- --header='Host: $PUBLIC_HOST' --post-data='{}' --header='Content-Type: application/json' http://127.0.0.1/mcp/ 2>&1 | awk '/HTTP\//{print \$2; exit}'" || true)"
[ "$code" = "401" ] || die "origin smoke failed: /mcp/ without a token should answer 401 (got '${code:-nothing}')"
log "origin: /mcp/ without a token -> 401 (auth gate on)"
docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}:{{join $v.Aliases ","}} {{end}}' ulbi-tracker-ui-1 | grep -q 'ulbi-web' \
  || die "the ui container does not carry the ulbi-web alias on the edge network"

# --- edge site -----------------------------------------------------------------------
log "installing the edge site file"
bash "$RDIR/deploy/scripts/install-edge-site.sh" --host "$PUBLIC_HOST"

ln -sfn "$RDIR" "$BASE/current"
echo "RELEASE=$REL" >"$ENV_DIR/release.env"
chmod +x "$RDIR"/deploy/scripts/*.sh
install -m 0644 "$RDIR/deploy/cron/ulbi-tracker-backup" /etc/cron.d/ulbi-tracker-backup

# keep the last 3 releases (never volumes, never other projects' images)
ls -1dt "$BASE"/releases/*/ 2>/dev/null | tail -n +4 | while read -r old; do rm -rf "$old"; done
docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E '^ulbi-tracker-(api|ui):' | grep -v -E ":($REL|latest)$" | xargs -r docker image rm >/dev/null 2>&1 || true
log "release $REL is current"
