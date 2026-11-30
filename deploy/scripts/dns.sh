#!/usr/bin/env bash
# ============================================================================
# dns.sh - create or update the proxied A record for the project tracker in the Cloudflare zone,
# or (record mode) one DNS-only TXT, MX or CNAME record, such as the ones Resend needs for mail
#
#   CLOUDFLARE_API_TOKEN=<token> deploy/scripts/dns.sh [--host tracker.planktonic.app] [--ip 77.216.159.10] [--check]
#   CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh ...   (Global API Key from ~/.cloudflare/globalApiKey)
#   --check only prints the zone's records for the host and changes nothing.
#
# Record mode (Phase 5.1, D-16):
#   deploy/scripts/dns.sh --type TXT|MX|CNAME --name <name> --content <value> [--priority n] [--zone planktonic.app] [--replace]
#   Record mode is DNS-only and never proxied: TXT and MX bodies carry no `proxied` field, a CNAME
#   is sent with `proxied: false`. MX takes --priority (default 10). --zone defaults to the last two
#   labels of the A-mode host (planktonic.app). A name relative to the zone (`resend._domainkey.tracker`, as
#   Resend's domain API returns it) is joined to the zone; a name already ending in the zone is kept.
#   --name and --zone must be plain DNS names (letters, digits, `-`, `_`, dots) and go into the
#   API queries URL-encoded; anything else exits 2 before any request.
#   Upsert by exact type + name: none -> create, one with the same content -> unchanged (TXT values
#   compare without Cloudflare's surrounding quotes), one that differs -> update, more than one ->
#   refuse and write nothing. A TXT name often carries records of several owners, so a differing
#   TXT is updated only when both values have the same leading tag (`v=spf1`, DKIM `p=`/`v=DKIM1`,
#   `v=DMARC1`); otherwise the script refuses with exit 1 and writes nothing, unless --replace is
#   given. A record Cloudflare returns with another type or name is refused too. Only the type and
#   the name are printed, never the content.
#   No DMARC record is ever written here (A7): DMARC belongs to the zone's owner.
#
# The token is read from the environment only (never from a file, never printed) and sent only
# to api.cloudflare.com. It needs Zone:Read and DNS:Edit on the zone. Idempotent.
# ============================================================================
set -euo pipefail
HOST="${TRACKER_PUBLIC_HOST:-tracker.planktonic.app}"; IP="${TRACKER_DEPLOY_IP:-77.216.159.10}"; CHECK=0
TYPE=""; NAME=""; CONTENT=""; PRIORITY=""; ZONE_ARG=""; RECORD=0; REPLACE=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --host) HOST="$2"; shift 2 ;;
    --ip) IP="$2"; shift 2 ;;
    --check) CHECK=1; shift ;;
    --type) TYPE="${2:-}"; RECORD=1; shift 2 ;;
    --name) NAME="${2:-}"; shift 2 ;;
    --content) CONTENT="${2:-}"; shift 2 ;;
    --priority) PRIORITY="${2:-}"; shift 2 ;;
    --zone) ZONE_ARG="${2:-}"; shift 2 ;;
    --replace) REPLACE=1; shift ;;
    *) echo "usage: CLOUDFLARE_API_TOKEN=... dns.sh [--host h] [--ip a.b.c.d]" >&2; exit 2 ;;
  esac
done
# record mode: every argument is checked before any credential is read or any request is made
record_usage() {
  echo "dns: $1" >&2
  echo "usage: CLOUDFLARE_API_TOKEN=... dns.sh --type TXT|MX|CNAME --name <name> --content <value> [--priority n] [--zone z] [--replace]" >&2
  exit 2
}
[ "$REPLACE" -eq 0 ] || [ "$RECORD" -eq 1 ] || record_usage "--replace applies to record mode (--type) only"
# Plain DNS names only (WR-04): a `&`, `?`, `#` or space would otherwise rewrite the API query.
DNS_LABEL='[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?'
if [ "$RECORD" -eq 1 ]; then
  TYPE="$(printf '%s' "$TYPE" | tr '[:lower:]' '[:upper:]')"
  case "$TYPE" in TXT|MX|CNAME) ;; *) record_usage "--type must be TXT, MX or CNAME" ;; esac
  [ -n "$NAME" ] || record_usage "--name is required with --type"
  [ -n "$CONTENT" ] || record_usage "--content is required with --type"
  [ "$CHECK" -eq 0 ] || record_usage "--check lists the A host only; it does not combine with --type"
  if [ "$TYPE" = MX ]; then
    PRIORITY="${PRIORITY:-10}"
    [[ "$PRIORITY" =~ ^[0-9]{1,5}$ ]] && [ "$PRIORITY" -le 65535 ] || record_usage "--priority must be a number from 0 to 65535"
  elif [ -n "$PRIORITY" ]; then
    record_usage "--priority applies to MX records only"
  fi
  if [ -n "$ZONE_ARG" ]; then ZONE="$ZONE_ARG"
  else h="${HOST%.*}"; ZONE="${h##*.}.${HOST##*.}"; fi
  ZONE="$(printf '%s' "${ZONE%.}" | tr '[:upper:]' '[:lower:]')"
  NAME="$(printf '%s' "${NAME%.}" | tr '[:upper:]' '[:lower:]')"
  [[ "$ZONE" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]] || record_usage "--zone must be a DNS zone such as planktonic.app"
  [[ "$NAME" =~ ^$DNS_LABEL(\.$DNS_LABEL)*$ ]] || record_usage "--name must be a DNS name (letters, digits, -, _ and dots)"
  case "$NAME" in
    "$ZONE"|*".$ZONE") FQDN="$NAME" ;;
    *) FQDN="$NAME.$ZONE" ;;
  esac
  [ "${#FQDN}" -le 253 ] || record_usage "--name is longer than a DNS name may be"
fi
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
# A mode only: record mode set ZONE from --zone (or the host) above, and must keep it (a --zone other
# than the host's once landed every record in the host's zone, as <name>.<zone>.<host zone>).
[ "$RECORD" -eq 1 ] || ZONE="${HOST#*.}"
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
# urlq: build a URL-encoded query string from key value pairs (values travel as argv, never code).
urlq() { python3 -c 'import sys, urllib.parse as u
a = sys.argv[1:]
print(u.urlencode(list(zip(a[0::2], a[1::2]))))' "$@"; }
jget() { python3 -c 'import json,sys
raw = sys.stdin.read()
if not raw.strip(): sys.exit(1)
r = json.loads(raw).get("result") or []
print((r[0] if isinstance(r, list) else r).get(sys.argv[1], "") if r else "")' "$1"; }

# --- record mode (D-16, A8): one DNS-only TXT / MX / CNAME record, upserted by type + name -------
if [ "$RECORD" -eq 1 ]; then
  ZID="$(cf "$API/zones?$(urlq name "$ZONE" status active)" | jget id)"
  [ -n "$ZID" ] || { echo "dns: zone $ZONE not found with this token" >&2; exit 1; }
  # The decision is made in python: "none", "same <id>", "diff <id>", "many", "foreign" (a TXT of
  # another family, WR-05) or "mismatch" (Cloudflare returned another type or name, WR-04). TXT
  # content is compared without the quotes Cloudflare stores around it (a value split into
  # several quoted strings is joined first); MX and CNAME targets compare case-insensitively
  # without a final dot.
  DECISION="$(cf "$API/zones/$ZID/dns_records?$(urlq type "$TYPE" name "$FQDN")" | python3 -c 'import json,re,sys
t, want, prio, fqdn, replace = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] == "1"
QS = "\"(?:[^\"\\\\]|\\\\.)*\""
def norm(s):
    s = (s or "").strip()
    if t == "TXT":
        if re.fullmatch(QS + r"(?:\s+" + QS + r")*", s):
            return "".join(m[1:-1] for m in re.findall(QS, s))
        return s
    return s.rstrip(".").lower()
recs = json.loads(sys.stdin.read()).get("result") or []
if not recs: print("none"); sys.exit(0)
if len(recs) > 1: print("many"); sys.exit(0)
r = recs[0]
rid = str(r.get("id", ""))
if not re.fullmatch(r"[A-Za-z0-9]+", rid): print("dns: unexpected record id from Cloudflare", file=sys.stderr); sys.exit(1)
if r.get("type") != t or str(r.get("name") or "").rstrip(".").lower() != fqdn: print("mismatch"); sys.exit(0)
same = norm(r.get("content")) == norm(want)
if t == "MX": same = same and str(r.get("priority")) == prio
if t == "CNAME": same = same and r.get("proxied") is False
def fam(v):
    v = v.strip()
    if v.startswith("v=spf1"): return "spf"
    if v.startswith("v=DMARC1"): return "dmarc"
    if v.startswith(("p=", "v=DKIM1", "k=")): return "dkim"
    return None
if t == "TXT" and not same and not replace:
    have = fam(norm(r.get("content")))
    if have is None or have != fam(norm(want)): print("foreign"); sys.exit(0)
print(("same " if same else "diff ") + rid)' "$TYPE" "$CONTENT" "$PRIORITY" "$FQDN" "$REPLACE")"
  BODY="$(python3 -c 'import json,sys
t, n, c, p = sys.argv[1:5]
d = {"type": t, "name": n, "content": c, "ttl": 1, "comment": "project tracker (ulbi-tracker), DNS only"}
if t == "CNAME": d["proxied"] = False
if t == "MX": d["priority"] = int(p or 10)
print(json.dumps(d))' "$TYPE" "$FQDN" "$CONTENT" "$PRIORITY")"
  case "$DECISION" in
    none) cf -X POST "$API/zones/$ZID/dns_records" --data "$BODY" >/dev/null && echo "dns: created $TYPE $FQDN (DNS only)" ;;
    "same "*) echo "dns: unchanged $TYPE $FQDN" ;;
    "diff "*) cf -X PUT "$API/zones/$ZID/dns_records/${DECISION#diff }" --data "$BODY" >/dev/null && echo "dns: updated $TYPE $FQDN (DNS only)" ;;
    many) echo "dns: more than one $TYPE record named $FQDN; refusing to guess" >&2; exit 1 ;;
    foreign) echo "dns: the $TYPE record named $FQDN is of another kind (not the same v=spf1, DKIM or v=DMARC1 tag); refusing to overwrite it. Pass --replace to overwrite it on purpose" >&2; exit 1 ;;
    mismatch) echo "dns: Cloudflare returned a record that is not $TYPE $FQDN; refusing to touch it" >&2; exit 1 ;;
    *) echo "dns: could not read the existing $TYPE records for $FQDN" >&2; exit 1 ;;
  esac
  exit 0
fi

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
