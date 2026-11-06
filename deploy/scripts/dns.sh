#!/usr/bin/env bash
# ============================================================================
# dns.sh - create or update the proxied A record for the project tracker in the Cloudflare zone
#
#   CLOUDFLARE_API_TOKEN=<token> deploy/scripts/dns.sh [--host ulbi.soadap.com] [--ip 164.90.135.230] [--check]
#   CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh ...   (Global API Key from ~/.cloudflare/globalApiKey)
#   --check only prints the zone's records for the host and changes nothing.
#
# The token is read from the environment only (never from a file, never printed) and sent only
# to api.cloudflare.com. It needs Zone:Read and DNS:Edit on the zone. Idempotent.
# ============================================================================
set -euo pipefail
HOST="${TRACKER_PUBLIC_HOST:-ulbi.soadap.com}"; IP="${TRACKER_DEPLOY_IP:-164.90.135.230}"; CHECK=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --host) HOST="$2"; shift 2 ;;
    --ip) IP="$2"; shift 2 ;;
    --check) CHECK=1; shift ;;
    *) echo "usage: CLOUDFLARE_API_TOKEN=... dns.sh [--host h] [--ip a.b.c.d]" >&2; exit 2 ;;
  esac
done
# Auth: a scoped token (CLOUDFLARE_API_TOKEN) or the account's Global API Key (CLOUDFLARE_API_KEY, or
# CLOUDFLARE_API_KEY_FILE pointing at a file holding only the key; default ~/.cloudflare/globalApiKey)
# together with CLOUDFLARE_EMAIL. Values are read into this process only and sent only to api.cloudflare.com.
TOKEN="${CLOUDFLARE_API_TOKEN:-}"; KEY="${CLOUDFLARE_API_KEY:-}"; EMAIL="${CLOUDFLARE_EMAIL:-}"
KEY_FILE="${CLOUDFLARE_API_KEY_FILE:-$HOME/.cloudflare/globalApiKey}"
case "$TOKEN" in paste-token-here|*token*here*|'<'*) echo "dns: replace the placeholder with your real Cloudflare API token" >&2; exit 2 ;; esac
if [ -z "$TOKEN" ] && [ -z "$KEY" ] && [ -r "$KEY_FILE" ]; then KEY="$(tr -d '[:space:]' <"$KEY_FILE")"; fi
if [ -n "$TOKEN" ]; then AUTH=(-H "Authorization: Bearer $TOKEN")
elif [ -n "$KEY" ] && [ -n "$EMAIL" ]; then AUTH=(-H "X-Auth-Email: $EMAIL" -H "X-Auth-Key: $KEY")
elif [ -n "$KEY" ]; then echo "dns: the Global API Key needs CLOUDFLARE_EMAIL (the Cloudflare account e-mail) as well" >&2; exit 2
else echo "dns: set CLOUDFLARE_API_TOKEN, or CLOUDFLARE_API_KEY / CLOUDFLARE_API_KEY_FILE + CLOUDFLARE_EMAIL" >&2; exit 2; fi
ZONE="${HOST#*.}"
API=https://api.cloudflare.com/client/v4
# cf: call the API and fail loudly with Cloudflare's own error text (never a traceback).
cf() {
  local body
  body="$(curl -sS "${AUTH[@]}" -H "Content-Type: application/json" "$@")" || { echo "dns: request to api.cloudflare.com failed" >&2; exit 1; }
  printf '%s' "$body" | python3 -c 'import json,sys
raw = sys.stdin.read()
try: d = json.loads(raw)
except Exception: print("dns: unexpected reply from Cloudflare:", raw[:300], file=sys.stderr); sys.exit(1)
if not d.get("success", False):
    errs = d.get("errors") or [{"message": "unknown error"}]
    for e in errs: print("dns: Cloudflare error %s: %s" % (e.get("code", "?"), e.get("message", "")), file=sys.stderr)
    if any(e.get("code") in (6003, 9103, 9109, 10000) for e in errs): print("dns: credentials rejected: wrong token/key, wrong CLOUDFLARE_EMAIL for a Global API Key, or missing Zone:Read + DNS:Edit", file=sys.stderr)
    sys.exit(1)
print(raw)'
}
jget() { python3 -c 'import json,sys
raw = sys.stdin.read()
if not raw.strip(): sys.exit(1)
r = json.loads(raw).get("result") or []
print((r[0] if isinstance(r, list) else r).get(sys.argv[1], "") if r else "")' "$1"; }

ZID="$(cf "$API/zones?name=$ZONE&status=active" | jget id)"
[ -n "$ZID" ] || { echo "dns: zone $ZONE not found with this token" >&2; exit 1; }
if [ "$CHECK" -eq 1 ]; then
  echo "dns: zone $ZONE id $ZID"
  cf "$API/zones/$ZID/dns_records?name=$HOST" | python3 -c 'import json,sys
r = json.load(sys.stdin)["result"]
if not r: print("dns: no records for", sys.argv[1])
for x in r: print("dns: %s %s -> %s proxied=%s ttl=%s" % (x["type"], x["name"], x["content"], x["proxied"], x["ttl"]))' "$HOST"
  exit 0
fi
RID="$(cf "$API/zones/$ZID/dns_records?type=A&name=$HOST" | jget id)"
BODY="$(python3 -c 'import json,sys; print(json.dumps({"type":"A","name":sys.argv[1],"content":sys.argv[2],"proxied":True,"ttl":1,"comment":"project tracker (ulbi-tracker) on the shared edge"}))' "$HOST" "$IP")"
if [ -n "$RID" ]; then
  cf -X PUT "$API/zones/$ZID/dns_records/$RID" --data "$BODY" >/dev/null && echo "dns: updated A $HOST -> $IP (proxied)"
else
  cf -X POST "$API/zones/$ZID/dns_records" --data "$BODY" >/dev/null && echo "dns: created A $HOST -> $IP (proxied)"
fi
echo "dns: resolves to: $(dig +short "$HOST" | tr '\n' ' ')(Cloudflare proxy addresses are expected)"
