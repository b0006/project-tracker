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

# --- github env keys (Phase 4, D-24): added once, never rotated, never printed ------
# A key that is already there (even empty) is kept byte for byte: rotating the webhook secret
# would silently break the live GitHub hook. The secret is generated on the box straight into
# the env file; only the key name is ever logged. GITHUB_TOKEN, GITHUB_HOOK_ID and
# GITHUB_HOOK_SCOPE are optional and added by hand by the lead (deploy/README.md "GitHub").
umask 077
if ! grep -q '^GITHUB_WEBHOOK_SECRET=' "$ENV_FILE" || ! grep -q '^GITHUB_ORG=' "$ENV_FILE"; then
  # never glue a new key onto a last line that has no newline
  [ -z "$(tail -c 1 "$ENV_FILE")" ] || printf '\n' >>"$ENV_FILE"
fi
if ! grep -q '^GITHUB_WEBHOOK_SECRET=' "$ENV_FILE"; then
  gh_secret="$(openssl rand -hex 32)" || die "could not generate GITHUB_WEBHOOK_SECRET"
  [[ "$gh_secret" =~ ^[0-9a-f]{64}$ ]] || die "could not generate GITHUB_WEBHOOK_SECRET"
  printf 'GITHUB_WEBHOOK_SECRET=%s\n' "$gh_secret" >>"$ENV_FILE"
  unset gh_secret
  log "added GITHUB_WEBHOOK_SECRET to $ENV_FILE"
fi
if ! grep -q '^GITHUB_ORG=' "$ENV_FILE"; then
  printf 'GITHUB_ORG=%s\n' "ulbi-project-group-12" >>"$ENV_FILE"
  log "added GITHUB_ORG to $ENV_FILE"
fi
# --- end github env keys -------------------------------------------------------------
[ "$(stat -c '%a %U' "$ENV_FILE")" = "600 root" ] || die "$ENV_FILE must be root 0600"
mkdir -p "$DATA/attachments" "$DATA/backups" "$BASE/releases"
chmod 700 /var/lib/ulbi-tracker "$DATA"

# macOS metadata files must never reach the images.
find "$RDIR" -name '._*' -type f -delete 2>/dev/null || true

# --- build + start -------------------------------------------------------------
log "compose build (release $REL)"
RELEASE="$REL" $DC build --pull -q

# --- pre-deploy DB snapshot (WR-12) --------------------------------------------------
# `compose up` runs the one-shot `migrate` service first, which applies the new migrations
# (`alembic upgrade head`); the new api and worker start only after it exits 0. Take a restore
# point first, so a release that fails after the migration can go back to the old code with the
# matching schema (deploy/README.md "Rollback"). Runs in a throwaway, network-less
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

log "compose up (migrate, then api + worker, then ui)"
# Compose (v5, checked locally) recreates every container first, so the old api, worker and ui
# stop, then starts `migrate` and only on exit 0 the new api and worker (then the ui). When the
# migration fails, `up` stops with an error and the tracker stays down until a fix or a
# rollback; keep going just far enough to show why.
up_rc=0
RELEASE="$REL" $DC up -d --remove-orphans || up_rc=$?

mig="$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' ulbi-tracker-migrate-1 2>/dev/null || echo missing)"
if [ "$mig" != "exited 0" ]; then
  $DC logs --tail 60 migrate >&2 || true
  die "migrate did not exit 0 ($mig): the api, worker and ui are down. Roll back per deploy/README.md \"Rollback\" (snapshot pre-deploy-$REL.sqlite)"
fi
log "migrate exited 0"
[ "$up_rc" = 0 ] || die "compose up failed (exit $up_rc) after a successful migration"

st=starting
for _ in $(seq 1 45); do
  st="$(docker inspect -f '{{.State.Health.Status}}' ulbi-tracker-api-1 2>/dev/null || echo starting)"
  [ "$st" = "healthy" ] && break
  sleep 2
done
[ "$st" = "healthy" ] || { $DC logs --tail 60 api >&2 || true; die "api did not become healthy"; }

# The worker is healthy once its heartbeat file is fresh (first check ~30 s after start).
st=starting
for _ in $(seq 1 60); do
  st="$(docker inspect -f '{{.State.Health.Status}}' ulbi-tracker-worker-1 2>/dev/null || echo starting)"
  [ "$st" = "healthy" ] && break
  sleep 2
done
[ "$st" = "healthy" ] || { $DC logs --tail 60 worker >&2 || true; die "worker did not become healthy"; }
log "worker healthy"

# --- origin smoke through the UI's nginx (what the edge talks to) ------------------
health="$($DC exec -T ui wget -qO- http://127.0.0.1/api/v1/health)" || die "origin smoke failed: nginx -> api"
log "origin: /api/v1/health -> $health"
$DC exec -T ui wget -qO- http://127.0.0.1/ | grep -q '<div id="root">' || die "origin smoke failed: UI index"
code="$($DC exec -T ui sh -c "wget -S -qO- --header='Host: $PUBLIC_HOST' --post-data='{}' --header='Content-Type: application/json' http://127.0.0.1/mcp/ 2>&1 | awk '/HTTP\//{print \$2; exit}'" || true)"
[ "$code" = "401" ] || die "origin smoke failed: /mcp/ without a token should answer 401 (got '${code:-nothing}')"
log "origin: /mcp/ without a token -> 401 (auth gate on)"
# The public GitHub webhook must refuse an unsigned delivery (fail-closed). 503 means the
# receiver has no secret: GITHUB_WEBHOOK_SECRET is missing or empty in the env file.
code="$($DC exec -T ui sh -c "wget -S -qO- --post-data='{}' --header='Content-Type: application/json' http://127.0.0.1/api/v1/github/webhook 2>&1 | awk '/HTTP\//{print \$2; exit}'" || true)"
case "$code" in
  401) log "origin: /api/v1/github/webhook unsigned -> 401 (fail-closed)" ;;
  503) die "origin smoke failed: /api/v1/github/webhook answered 503: GITHUB_WEBHOOK_SECRET missing in $ENV_FILE" ;;
  *) die "origin smoke failed: /api/v1/github/webhook unsigned should answer 401 (got '${code:-nothing}')" ;;
esac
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
