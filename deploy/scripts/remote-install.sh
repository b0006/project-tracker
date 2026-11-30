#!/usr/bin/env bash
# Remote half of deploy.sh. Runs as root on the droplet from the shipped release:
#   remote-install.sh <release> <public-host> [caddy|traefik]
# The edge kind (default caddy, the old shared droplet): `caddy` installs this project's Caddy site
# file; `traefik` (the Planktonic VPS) only checks that /opt/app/edge/.env routes the public host to
# the ui's alias `tracker-web` and never edits the edge.
# Changes nothing host-wide (no ufw, sshd, Docker daemon or prune changes).
# Never run it with `bash -x` to debug: the env-file checks would trace secrets (they switch
# xtrace off for themselves, see "no xtrace" below; keep it that way).
set -euo pipefail
REL="${1:?release}"; PUBLIC_HOST="${2:?public host}"; EDGE_KIND="${3:-caddy}"
BASE=/opt/ulbi-tracker; RDIR="$BASE/releases/$REL"
ENV_DIR=/etc/ulbi-tracker; ENV_FILE=$ENV_DIR/ulbi-tracker.env
DATA=/var/lib/ulbi-tracker/data
DC="docker compose -p ulbi-tracker -f $RDIR/deploy/compose.yml --env-file $ENV_FILE"
log() { printf 'remote: %s\n' "$*"; }
die() { printf 'remote: ERROR: %s\n' "$*" >&2; exit 1; }

# --- preflight ---------------------------------------------------------------
case "$EDGE_KIND" in caddy) EDGE_CONTAINER=edge ;; traefik) EDGE_CONTAINER=edge-traefik-1 ;; *) die "edge kind must be caddy or traefik" ;; esac
[ "$(docker inspect -f '{{.State.Running}}' "$EDGE_CONTAINER" 2>/dev/null || true)" = "true" ] || die "the edge container $EDGE_CONTAINER is not running"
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

# --- no xtrace over the env-file checks (deploy review IN-02) -----------------------------
# Do not debug this script with `bash -x`: the blocks below read the webhook secret, the Resend
# key and the Telegram token into variables, and xtrace would print every assignment. Tracing is
# switched off here (silently) and switched back on after the last check if it was on.
{ xtrace_was="$-"; set +x; } 2>/dev/null

# --- github env keys (Phase 4, D-24): added once, never rotated, never printed ------
# A key that is already there (even empty) is kept byte for byte: rotating the webhook secret
# would silently break the live GitHub hook. The check right after this block then refuses an
# empty or short value before anything is replaced. The secret is generated on the box straight
# into the env file; only the key name is ever logged. GITHUB_TOKEN, GITHUB_HOOK_ID and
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

# --- github secret check (WR-01 surface): before the build, the snapshot or any container change
# An empty secret makes the webhook smoke check below answer 503, and one under 32 characters makes
# the production guard stop `migrate` and the api; either would only show after the stack was
# replaced. The value is read into one variable, measured and dropped; it is never printed. It
# is measured the way compose's env-file parser reads it (IN-07 R2): the last line wins, leading
# whitespace goes, a quoted value is what lies between its quotes (a comment after the closing
# quote is ignored), and an unquoted value ends at the first " #" with trailing whitespace
# trimmed. Not modelled: `$VAR` expansion in unquoted or double-quoted values and backslash
# escapes inside double quotes (a generated hex secret has neither; keep it a plain KEY=value).
gh_value="$(sed -n 's/^GITHUB_WEBHOOK_SECRET=//p' "$ENV_FILE" | tail -n 1)"
gh_value="${gh_value%$'\r'}"
gh_value="${gh_value#"${gh_value%%[![:space:]]*}"}"
gh_quote="${gh_value:0:1}"
if [ "$gh_quote" = '"' ] || [ "$gh_quote" = "'" ]; then
  gh_value="${gh_value:1}"
  case "$gh_value" in
    *"$gh_quote"*) gh_value="${gh_value%%"$gh_quote"*}" ;;
    *) gh_value="$gh_quote$gh_value" ;;  # no closing quote: measured as written
  esac
else
  gh_value="${gh_value%% #*}"
  gh_value="${gh_value%"${gh_value##*[![:space:]]}"}"
fi
gh_len="${#gh_value}"
unset gh_value gh_quote
if [ "$gh_len" -eq 0 ]; then
  die "GITHUB_WEBHOOK_SECRET is empty in $ENV_FILE. Set a random value of at least 32 characters (openssl rand -hex 32, and the same on the GitHub hook), or delete the line so this script generates one. Nothing was changed"
elif [ "$gh_len" -lt 32 ]; then
  die "GITHUB_WEBHOOK_SECRET in $ENV_FILE is shorter than 32 characters: the production guard would stop migrate and the api. Nothing was changed"
fi
unset gh_len
# --- end github secret check --------------------------------------------------------

# --- resend key check (Phase 5.1, D-16): warn, never fail, never print
# Without RESEND_API_KEY the api runs with email off (EMAIL_BACKEND disabled): password sign-in
# works, the outbox keeps the mail until a key is set. So a missing key only warns. The value is
# read into one variable the way the secret check above reads its value (last line wins, CR and
# surrounding quotes stripped, an unquoted " #" comment dropped), tested for emptiness and dropped.
# It is never logged, and nothing is written to the env file: the orchestrator pipes the key in.
rs_value="$(sed -n 's/^RESEND_API_KEY=//p' "$ENV_FILE" | tail -n 1)"
rs_value="${rs_value%$'\r'}"
rs_value="${rs_value#"${rs_value%%[![:space:]]*}"}"
# IN-10: a value that is only a comment (`RESEND_API_KEY= # later`) is empty to Compose too.
case "$rs_value" in '#'*) rs_value="" ;; esac
rs_quote="${rs_value:0:1}"
if [ "$rs_quote" = '"' ] || [ "$rs_quote" = "'" ]; then
  rs_value="${rs_value:1}"
  rs_value="${rs_value%%"$rs_quote"*}"
else
  rs_value="${rs_value%% #*}"
  rs_value="${rs_value%"${rs_value##*[![:space:]]}"}"
fi
rs_set=0
[ -z "$rs_value" ] || rs_set=1
unset rs_value rs_quote
if [ "$rs_set" -eq 0 ]; then
  log "WARNING: RESEND_API_KEY is not set in $ENV_FILE: email sign-in links and confirmation emails stay off until it is (deploy/README.md \"Email\")."
fi
unset rs_set
# --- end resend key check -------------------------------------------------------------
# --- telegram token check (Phase 6, D-26): warn, never fail, never print
# Without TELEGRAM_BOT_TOKEN the worker skips every Telegram step and the api starts anyway
# (TG-04: Telegram is never a dependency), so a missing token only warns. The value is read the
# way the resend check above reads its key (last line wins, CR and surrounding quotes stripped,
# a value that is only a comment or an unquoted " #" comment dropped), tested for emptiness and
# dropped. It is never logged (D-13), and nothing is written to the env file: the token is piped
# in from the lead's token file on the box.
tg_value="$(sed -n 's/^TELEGRAM_BOT_TOKEN=//p' "$ENV_FILE" | tail -n 1)"
tg_value="${tg_value%$'\r'}"
tg_value="${tg_value#"${tg_value%%[![:space:]]*}"}"
case "$tg_value" in '#'*) tg_value="" ;; esac
tg_quote="${tg_value:0:1}"
if [ "$tg_quote" = '"' ] || [ "$tg_quote" = "'" ]; then
  tg_value="${tg_value:1}"
  tg_value="${tg_value%%"$tg_quote"*}"
else
  tg_value="${tg_value%% #*}"
  tg_value="${tg_value%"${tg_value##*[![:space:]]}"}"
fi
tg_set=0
[ -z "$tg_value" ] || tg_set=1
unset tg_value tg_quote
if [ "$tg_set" -eq 0 ]; then
  log "WARNING: TELEGRAM_BOT_TOKEN is not set in $ENV_FILE: Telegram messages and team-chat posting stay off until it is (deploy/README.md \"Telegram\")."
fi
unset tg_set
# --- end telegram token check -----------------------------------------------------------
case "$xtrace_was" in *x*) set -x ;; esac
unset xtrace_was
[ "$(stat -c '%a %U' "$ENV_FILE")" = "600 root" ] || die "$ENV_FILE must be root 0600"
mkdir -p "$DATA/attachments" "$DATA/backups" "$BASE/releases"
chmod 700 /var/lib/ulbi-tracker "$DATA"

# macOS metadata files must never reach the images.
find "$RDIR" -name '._*' -type f -delete 2>/dev/null || true

# --- build + start -------------------------------------------------------------
# The api image is built from the release root (`context: ..`); only the shipped allow-list
# .dockerignore keeps that context to the api sources and the docs bundle (05 review IN-06).
[ -f "$RDIR/.dockerignore" ] || die "the release has no .dockerignore: the api build context would be the whole release dir; nothing was changed"
log "compose build (release $REL)"
RELEASE="$REL" $DC build --pull -q

# --- pre-deploy DB snapshot (WR-12) --------------------------------------------------
# The migration below runs right after this, while the current release keeps serving. Take a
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

# --- migrate first, as its own step (04-20 follow-up, ADR 0016) ----------------------------
# Compose (v5.6.1, checked locally) recreates and stops the old api, worker and ui *before* it
# starts `migrate`, so letting `up` run the migration made every deploy an outage and left the
# whole stack down when the migration failed. Instead, run the release's `migrate` service once
# as a one-off container (`run --rm`: its exit code is the migration's, and nothing is left
# behind to be misread later) while the current release keeps serving. Each revision is its own
# transaction, so a failure leaves the DB at the last revision that succeeded; migrations must
# therefore keep working with the previous release's code (_docs/MIGRATIONS.md).
log "migrate (release $REL) while the current release keeps serving"
mig_rc=0
mig_out="$(RELEASE="$REL" $DC run --rm -T --no-deps migrate 2>&1)" || mig_rc=$?
if [ "$mig_rc" != 0 ]; then
  printf '%s\n' "$mig_out" | tail -n 60 >&2
  die "migrate failed (exit $mig_rc); nothing was replaced and the current release keeps serving. A release that ships several revisions may have applied the first ones (see the log above); fix the migration and deploy again (deploy/README.md \"Rollback\" if the old code cannot run on them)"
fi
printf '%s\n' "$mig_out" | tail -n 20 | sed 's/^/remote: migrate: /'
unset mig_out
log "migrate exited 0"

# --- record the release (WR-02 surface) -----------------------------------------------
# From here on the database has this release's schema, so `current` and release.env name this
# release even if a later check fails: the day-to-day `$DC` recipes (deploy/README.md) then never
# start the previous release's image on the newer schema. The checks below gate only the
# Caddy site file, the backup cron and the old-release cleanup; a failure says so (die_current).
ln -sfn "$RDIR" "$BASE/current"
echo "RELEASE=$REL" >"$ENV_DIR/release.env"
chmod +x "$RDIR"/deploy/scripts/*.sh
log "current -> $REL"
die_current() { die "$* (release $REL is current and has the new schema; deploy/README.md \"Rollback\")"; }

# --- docs sync on every deploy (05 review MCP WR-04, round 2 WR-01) -----------------------
# The worker's docs_sync job runs once per bundle key, and a key that was ever `done` never runs
# again. So after a rollback plus the manual docs-sync (deploy/README.md), redeploying a release
# whose docs were already synced once would leave the older docs in place with nothing reporting
# it. Instead every deploy syncs this release's bundle here, with this release's image. It runs
# only after `current` and release.env name this release: the DB already has the new schema, so
# a failure here must not leave `current` on the previous release (its `migrate` cannot run on
# the newer head, and the `$DC` recipes would take the api down). It runs before `up`, so on a
# failure the old containers keep serving (old code reads the same tables) and the next deploy
# or `$DC up` starts this release. It is idempotent: unchanged pages get no new version; the team
# pages' sections are rebuilt. A broken bundle refuses the sync before any write.
log "docs-sync (release $REL)"
docs_rc=0
docs_out="$(RELEASE="$REL" $DC run --rm -T --no-deps migrate python -m src.cli docs-sync 2>&1)" || docs_rc=$?
if [ "$docs_rc" != 0 ]; then
  printf '%s\n' "$docs_out" | tail -n 30 >&2
  die_current "docs-sync failed (exit $docs_rc); nothing was replaced yet and the old containers keep serving. Fix the docs bundle and deploy again"
fi
printf '%s\n' "$docs_out" | tail -n 5 | sed 's/^/remote: /'
unset docs_out

log "compose up (replaces api + worker, then ui; migrate re-runs as a no-op)"
up_rc=0
RELEASE="$REL" $DC up -d --remove-orphans || up_rc=$?
if [ "$up_rc" != 0 ]; then
  # A new api that never gets healthy fails `up` through ui's depends_on before the health
  # loop below could print anything (IN-03 surface).
  $DC logs --tail 60 migrate api worker >&2 || true
  die_current "compose up failed (exit $up_rc) after a successful migration"
fi
# `up` re-ran migrate from this release's image. Trust its exit code only if the container is
# this release's: a stale one from the previous deploy also says "exited 0" (IN-04 surface).
mig="$(docker inspect -f '{{.Config.Image}} {{.State.Status}} {{.State.ExitCode}}' ulbi-tracker-migrate-1 2>/dev/null || echo missing)"
if [ "$mig" != "ulbi-tracker-api:$REL exited 0" ]; then
  $DC logs --tail 60 migrate >&2 || true
  die_current "ulbi-tracker-migrate-1 is not this release's successful run ($mig)"
fi

st=starting
for _ in $(seq 1 45); do
  st="$(docker inspect -f '{{.State.Health.Status}}' ulbi-tracker-api-1 2>/dev/null || echo starting)"
  [ "$st" = "healthy" ] && break
  sleep 2
done
[ "$st" = "healthy" ] || { $DC logs --tail 60 api >&2 || true; die_current "api did not become healthy"; }

# The worker is healthy once its heartbeat file is fresh (first check ~30 s after start).
st=starting
for _ in $(seq 1 60); do
  st="$(docker inspect -f '{{.State.Health.Status}}' ulbi-tracker-worker-1 2>/dev/null || echo starting)"
  [ "$st" = "healthy" ] && break
  sleep 2
done
[ "$st" = "healthy" ] || { $DC logs --tail 60 worker >&2 || true; die_current "worker did not become healthy"; }
log "worker healthy"

# --- origin smoke through the UI's nginx (what the edge talks to) ------------------
health="$($DC exec -T ui wget -qO- http://127.0.0.1/api/v1/health)" || die_current "origin smoke failed: nginx -> api"
log "origin: /api/v1/health -> $health"
$DC exec -T ui wget -qO- http://127.0.0.1/ | grep -q '<div id="root">' || die_current "origin smoke failed: UI index"
code="$($DC exec -T ui sh -c "wget -S -qO- --header='Host: $PUBLIC_HOST' --post-data='{}' --header='Content-Type: application/json' http://127.0.0.1/mcp/ 2>&1 | awk '/HTTP\//{print \$2; exit}'" || true)"
[ "$code" = "401" ] || die_current "origin smoke failed: /mcp/ without a token should answer 401 (got '${code:-nothing}')"
log "origin: /mcp/ without a token -> 401 (auth gate on)"
# The public GitHub webhook must refuse an unsigned delivery (fail-closed). 503 means the
# receiver has no secret: GITHUB_WEBHOOK_SECRET is missing or empty in the env file (the
# preflight check refuses that before anything changes; this is the backstop).
code="$($DC exec -T ui sh -c "wget -S -qO- --post-data='{}' --header='Content-Type: application/json' http://127.0.0.1/api/v1/github/webhook 2>&1 | awk '/HTTP\//{print \$2; exit}'" || true)"
case "$code" in
  401) log "origin: /api/v1/github/webhook unsigned -> 401 (fail-closed)" ;;
  503) die_current "origin smoke failed: /api/v1/github/webhook answered 503: GITHUB_WEBHOOK_SECRET missing in $ENV_FILE" ;;
  *) die_current "origin smoke failed: /api/v1/github/webhook unsigned should answer 401 (got '${code:-nothing}')" ;;
esac
docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}:{{join $v.Aliases ","}} {{end}}' ulbi-tracker-ui-1 | grep -q 'ulbi-web' \
  || die_current "the ui container does not carry the ulbi-web alias on the edge network"

# --- edge site -----------------------------------------------------------------------
if [ "$EDGE_KIND" = caddy ]; then
  log "installing the edge site file"
  bash "$RDIR/deploy/scripts/install-edge-site.sh" --host "$PUBLIC_HOST"
else
  # The Traefik edge belongs to the Planktonic repo (/opt/app/edge): its .env lists the stacks
  # and hosts. This script never edits it; it only says when the route is missing.
  grep -Eq "^TRACKER_HOSTS=.*\b${PUBLIC_HOST//./\\.}\b" /opt/app/edge/.env 2>/dev/null \
    && grep -q '^TRACKER_UPSTREAM=http://tracker-web:80$' /opt/app/edge/.env 2>/dev/null \
    && grep -Eq '^EDGE_STACKS=.*\btracker\b' /opt/app/edge/.env 2>/dev/null \
    || log "WARNING: /opt/app/edge/.env does not route $PUBLIC_HOST to tracker-web:80 (deploy/README.md \"Box\")"
fi

install -m 0644 "$RDIR/deploy/cron/ulbi-tracker-backup" /etc/cron.d/ulbi-tracker-backup

# keep the last 3 releases (never volumes, never other projects' images)
ls -1dt "$BASE"/releases/*/ 2>/dev/null | tail -n +4 | while read -r old; do rm -rf "$old"; done
docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E '^ulbi-tracker-(api|ui):' | grep -v -E ":($REL|latest)$" | xargs -r docker image rm >/dev/null 2>&1 || true
log "release $REL is current"
