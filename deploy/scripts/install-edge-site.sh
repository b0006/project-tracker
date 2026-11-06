#!/usr/bin/env bash
# ============================================================================
# install-edge-site.sh - install the project tracker's ONE site file on the shared Caddy edge
# (same contract and safety steps as kopkocrm/deploy/scripts/install-edge-site.sh)
#
#   install-edge-site.sh --host <host> [--dry-run]
#
# Run as root on the box with the shared edge. It refuses unless the edge folder,
# the running edge container and the external edge network exist; renders
# deploy/edge/ulbi.caddy (@HOST@ must be one label under the edge certificate's
# domain); leaves an unchanged file alone; under the edge lock validates a
# candidate copy of the whole edge folder with the edge container's own image,
# installs the file atomically, reloads the edge, and rolls back if the reload
# fails. Never restarts the edge, never touches another project's file.
#
# Overridable: EDGE_DIR=/srv/edge EDGE_CONTAINER=edge EDGE_NETWORK=edge
#   EDGE_LOCK=/run/lock/edge-reload.lock EDGE_CERT_DOMAIN=soadap.com EDGE_CERTS_DIR EDGE_LOCK_WAIT=120
# Exit 0 installed or unchanged, 1 refused or failed, 2 bad usage.
# ============================================================================
set -euo pipefail

usage() { echo "usage: install-edge-site.sh --host <host> [--dry-run]" >&2; exit 2; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="$SCRIPT_DIR/../edge/ulbi.caddy"
EDGE_DIR="${EDGE_DIR:-/srv/edge}"
EDGE_CONTAINER="${EDGE_CONTAINER:-edge}"
EDGE_NETWORK="${EDGE_NETWORK:-edge}"
EDGE_LOCK="${EDGE_LOCK:-/run/lock/edge-reload.lock}"
EDGE_LOCK_WAIT="${EDGE_LOCK_WAIT:-120}"
EDGE_CERT_DOMAIN="${EDGE_CERT_DOMAIN:-soadap.com}"
SITE_NAME=ulbi.caddy
ALIAS=ulbi-web

HOST=""; DRY_RUN=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --host) [ "$#" -ge 2 ] || usage; HOST="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage ;;
    *) echo "install-edge-site: unknown argument $1" >&2; usage ;;
  esac
done
[ -n "$HOST" ] || usage
[[ "$EDGE_LOCK_WAIT" =~ ^[0-9]+$ ]] || { echo "install-edge-site: EDGE_LOCK_WAIT must be a number" >&2; exit 2; }

log() { printf 'edge-site: %s\n' "$*"; }
die() { printf 'edge-site: ERROR: %s\n' "$*" >&2; exit 1; }

host_ok() {
  local h="$1" label
  [ "$h" = "$EDGE_CERT_DOMAIN" ] && return 0
  case "$h" in *."$EDGE_CERT_DOMAIN") label="${h%."$EDGE_CERT_DOMAIN"}" ;; *) return 1 ;; esac
  [[ "$label" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]]
}
host_ok "$HOST" || die "host '$HOST' must be one lowercase label under $EDGE_CERT_DOMAIN (the edge certificate covers $EDGE_CERT_DOMAIN and *.$EDGE_CERT_DOMAIN)"

# 1. The shared edge must be there; never create or start it.
command -v docker >/dev/null 2>&1 || die "docker is not installed"
[ -f "$TEMPLATE" ] || die "template $TEMPLATE is missing"
[ -d "$EDGE_DIR" ] || die "$EDGE_DIR does not exist: this box has no shared edge"
[ -f "$EDGE_DIR/caddy/Caddyfile" ] || die "$EDGE_DIR/caddy/Caddyfile is missing"
[ -d "$EDGE_DIR/caddy/sites" ] || die "$EDGE_DIR/caddy/sites/ is missing"
grep -Eq '^[[:space:]]*import[[:space:]]+sites/\*\.caddy[[:space:]]*$' "$EDGE_DIR/caddy/Caddyfile" \
  || die "$EDGE_DIR/caddy/Caddyfile does not 'import sites/*.caddy'"
[ "$(docker inspect -f '{{.State.Running}}' "$EDGE_CONTAINER" 2>/dev/null || true)" = "true" ] \
  || die "the edge container '$EDGE_CONTAINER' is not running (never started from here)"
docker network inspect "$EDGE_NETWORK" >/dev/null 2>&1 || die "the docker network '$EDGE_NETWORK' does not exist"
EDGE_IMAGE="$(docker inspect -f '{{.Image}}' "$EDGE_CONTAINER")"
[ -n "$EDGE_IMAGE" ] || die "could not read the image of '$EDGE_CONTAINER'"
if [ -z "${EDGE_CERTS_DIR:-}" ]; then
  EDGE_CERTS_DIR="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/certs"}}{{.Source}}{{end}}{{end}}' "$EDGE_CONTAINER" 2>/dev/null || true)"
  [ -n "$EDGE_CERTS_DIR" ] || EDGE_CERTS_DIR="$EDGE_DIR/certs"
fi
[ -d "$EDGE_CERTS_DIR" ] || die "certificate directory $EDGE_CERTS_DIR is missing"

# 2. Render.
WORK="$(mktemp -d "${TMPDIR:-/tmp}/ulbi-edge-site.XXXXXX")"; chmod 0700 "$WORK"
PENDING=""
cleanup() { [ -z "$PENDING" ] || rm -f "$PENDING"; rm -rf "$WORK"; }
trap cleanup EXIT
RENDERED="$WORK/$SITE_NAME"
sed -e "s/@HOST@/$HOST/g" "$TEMPLATE" >"$RENDERED"
if grep -v '^[[:space:]]*#' "$RENDERED" | grep -Eq '@[A-Z_]+@|\{\$'; then
  die "the rendered file still holds a placeholder"
fi
LIVE="$EDGE_DIR/caddy/sites/$SITE_NAME"
if [ -f "$LIVE" ] && cmp -s "$RENDERED" "$LIVE"; then
  log "$LIVE is already up to date ($HOST -> $ALIAS:80); nothing to do"; exit 0
fi

# 3-6. Under the edge lock: candidate, validate, install, reload, roll back.
if command -v flock >/dev/null 2>&1; then
  mkdir -p "$(dirname "$EDGE_LOCK")"
  if [ ! -e "$EDGE_LOCK" ]; then
    owner="$(stat -c '%u:%g' "$EDGE_DIR/caddy/sites" 2>/dev/null || echo 0:0)"
    install -m 0664 -o "${owner%%:*}" -g "${owner##*:}" /dev/null "$EDGE_LOCK"
  fi
  exec 9<"$EDGE_LOCK"
  flock -w "$EDGE_LOCK_WAIT" 9 || die "another project holds $EDGE_LOCK for more than ${EDGE_LOCK_WAIT}s"
else
  [ "${EDGE_ALLOW_NO_FLOCK:-0}" = 1 ] || die "flock is not installed (util-linux)"
  log "WARNING: no flock on this host; running without the edge lock (tests only)"
fi

CANDIDATE="$WORK/candidate"; mkdir -p "$CANDIDATE"
cp -a "$EDGE_DIR/caddy" "$CANDIDATE/caddy"
cp "$RENDERED" "$CANDIDATE/caddy/sites/$SITE_NAME"
log "validating a candidate copy of $EDGE_DIR/caddy with the edge's image"
if ! out="$(docker run --rm --network none --cap-drop ALL --cap-add NET_BIND_SERVICE \
  -v "$CANDIDATE/caddy:/etc/caddy:ro" -v "$EDGE_CERTS_DIR:/certs:ro" \
  "$EDGE_IMAGE" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile 2>&1)"; then
  printf '%s\n' "$out" | grep -vE '"level":"(info|debug)"' >&2 || true
  die "the candidate edge configuration does not validate; nothing was changed"
fi
grep -q 'Valid configuration' <<<"$out" || die "caddy validate did not report a valid configuration; nothing was changed"
if [ "$DRY_RUN" -eq 1 ]; then
  log "dry run: the candidate validates; would install $LIVE ($HOST -> $ALIAS:80) and reload '$EDGE_CONTAINER'"; exit 0
fi

PREV=""
if [ -f "$LIVE" ]; then PREV="$WORK/$SITE_NAME.previous"; cp -p "$LIVE" "$PREV"; fi
install_file() { PENDING="$EDGE_DIR/caddy/sites/.$SITE_NAME.new"; cp "$1" "$PENDING"; chmod 0644 "$PENDING"; mv -f "$PENDING" "$LIVE"; PENDING=""; }
reload_edge() { docker exec "$EDGE_CONTAINER" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile >"$WORK/reload.log" 2>&1; }

install_file "$RENDERED"
log "installed $LIVE; reloading '$EDGE_CONTAINER'"
if reload_edge; then log "edge reloaded: $HOST -> $ALIAS:80"; exit 0; fi
grep -vE '"level":"(info|debug)"' "$WORK/reload.log" >&2 || true
if [ -n "$PREV" ]; then install_file "$PREV"; log "reload failed: restored the previous $LIVE"
else rm -f "$LIVE"; log "reload failed: removed the new $LIVE (there was none before)"; fi
if reload_edge; then die "the edge rejected the new site file; rolled back and reloaded the previous configuration"; fi
grep -vE '"level":"(info|debug)"' "$WORK/reload.log" >&2 || true
die "the edge rejected the new site file, and reloading after the rollback failed too; check 'docker logs $EDGE_CONTAINER'"
