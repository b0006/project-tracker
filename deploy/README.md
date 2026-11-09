# Deploying the project tracker: https://ulbi.soadap.com

It runs on the shared DigitalOcean droplet (`164.90.135.230`), behind its shared Caddy edge. This is the same pattern as kopkocrm and os-crm: one site file on the edge, one alias on the `edge` network, no host ports, and Cloudflare in front (proxied, with the origin certificate on the edge).

```
browser / MCP client --https--> Cloudflare (proxied) --https--> edge (caddy, /srv/edge/caddy/sites/ulbi.caddy)
   --http, docker network `edge`, alias ulbi-web--> ulbi-tracker-ui-1 (nginx: SPA, /api + /mcp -> api)
   --http, project network--> ulbi-tracker-api-1 (FastAPI + SQLite in /var/lib/ulbi-tracker/data)

ulbi-tracker-migrate-1  one-shot `alembic upgrade head`, runs on every deploy before api and worker start
                        (remote-install.sh first runs it on its own, while the old release still serves)
ulbi-tracker-worker-1   background worker: GitHub inbox, mail outbox, weekly cycle, Friday drafts (same image, same DB)
```

| What | Where |
|---|---|
| Compose file | `deploy/compose.yml`, project `ulbi-tracker` |
| Settings and secrets | `/etc/ulbi-tracker/ulbi-tracker.env` (root 0600). Written once by `remote-install.sh`; `JWT_SECRET` is generated on the box. Later deploys only add missing keys (`GITHUB_WEBHOOK_SECRET`, generated on the box, and `GITHUB_ORG`) and never change a key that is already there |
| Releases | `/opt/ulbi-tracker/releases/<stamp>-<sha>`, `/opt/ulbi-tracker/current` |
| Data | `/var/lib/ulbi-tracker/data/tracker.db`, `attachments/`, `backups/` |
| Edge site | `deploy/edge/ulbi.caddy` → `/srv/edge/caddy/sites/ulbi.caddy` via `install-edge-site.sh` |
| First admin password | `../_secrets/tracker-admin.md` on the Mac (0600, outside the repo). Move it to a password manager |

## Deploy

DNS, zone `soadap.com`: `A  ulbi  164.90.135.230  Proxied`. It was created 2026-11-06 with `CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh`, which reads the Global API Key from `~/.cloudflare/globalApiKey` and is idempotent (`--check` only lists). The zone's SSL/TLS mode stays Full (strict).

```bash
deploy/scripts/deploy.sh --dry-run   # the plan, no ssh
deploy/scripts/deploy.sh             # ssh key to root@164.90.135.230
```

The first run writes the env file, starts the stack, installs the edge site and creates the admin user. Later runs ship a new release and keep the env file and the data.

## Notes

- MCP URL: use `/mcp/` with the trailing slash. `/mcp` answers 307 to `/mcp/`.
- The 401 advertises `/.well-known/oauth-protected-resource/mcp`, but the SDK serves it under `/mcp/.well-known/…`, so the advertised path is 404. This is harmless: auth is a personal token, not OAuth, and the client configs send the `Authorization` header.

## Day to day

- Logs: `ssh root@164.90.135.230 docker logs --tail 100 ulbi-tracker-api-1` (or `ulbi-tracker-ui-1`, `ulbi-tracker-worker-1`, `ulbi-tracker-migrate-1`).
- Health: `curl https://ulbi.soadap.com/api/v1/health`.
- Create a user: Users page in the UI, or
  `docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec api python -m src.cli create-user -u <login> -n "<Name>" --role member` (prints a one-time temporary password; `reset-password -u <login>` issues a new one). For an operational smoke test without anyone's password, `create-api-token -u <login> -n <label>` prints a `skut_` token once (only its hash is stored); revoke it afterwards with `revoke-api-token --id <n>`
- Backups: `/etc/cron.d/ulbi-tracker-backup` runs at 04:40. It makes a SQLite online backup and an attachments tarball, and keeps 14 days in `/var/lib/ulbi-tracker/data/backups`.
- Pre-deploy snapshots: before the migration (the one-shot `migrate` service, `alembic upgrade head`), `remote-install.sh` writes `/var/lib/ulbi-tracker/data/backups/pre-deploy-<release>.sqlite`. It uses the SQLite online backup in a throwaway container from the new api image, checks integrity, and keeps the last 5. The deploy log prints the alembic revision of each snapshot. If the snapshot fails, the deploy stops before anything changed.

## Worker and migrations

The api image runs three ways (`deploy/compose.yml`):

- **`migrate`** runs `alembic upgrade head` and exits. The api and the worker start only after it exits 0 (`service_completed_successfully`). Compose v5.6.1 stops the old api, worker and ui *before* it starts `migrate` inside `up`, so `remote-install.sh` does not let `up` do the migration: after the snapshot it runs `compose run --rm --no-deps migrate` on its own, **while the old release keeps serving**. If that fails, the script prints the last 60 lines of its output and stops; nothing was replaced and the old release keeps running (on whatever revisions did apply: each revision is its own transaction). After it exited 0 the script switches `current` and `release.env` to the new release (see "Deploy checks, in order") and, still with the old containers serving, runs `compose run --rm --no-deps migrate python -m src.cli docs-sync` (this release's image and docs bundle): the docs sync runs on **every** deploy, so a release whose bundle key already has a `done` `docs_sync` run (a redeploy after a rollback) still gets its docs back. It is idempotent (unchanged pages get no version) and also rebuilds the team pages' sections; a broken bundle prints the reason and stops the deploy before `up`, with the old containers still serving and "release <rel> is current" in the error (so a later `$DC up` starts the new release, whose `migrate` matches the schema, never the old one). Only after both exit 0 does `up -d --remove-orphans` replace the containers: a few seconds without the api, and `up`'s own `migrate` re-runs as a no-op (its log: `docker logs ulbi-tracker-migrate-1`). Because the old release runs on the new schema until then, every migration must work with the previous release's code (`_docs/MIGRATIONS.md`).
- **`api`** is uvicorn with one process. It no longer migrates on start.
- **`worker`** (`python -m src.worker`) is the background loop: it drains the GitHub delivery inbox, closes due weeks and carries tickets over, writes the Friday drafts at 15:00 Moscow time with a bell reminder, puts a bell reminder in front of members who have not posted their daily by 13:00 Moscow time on weekdays, sends queued mail (see "Email"), prunes old inbox rows, links and mail and, with `GITHUB_TOKEN`, runs the nightly reconcile and the 30-minute delivery sweep. There is **exactly one worker**: the scheduler and the inbox assume a single consumer, so never `--scale worker=2`.

The `$DC` commands in this section and the next assume these two lines (the image tag is the current release):

```bash
DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
$DC ps                                   # api and worker "healthy", migrate "Exited (0)"
$DC logs --tail 100 worker               # one line per job run; failures with their error
$DC exec worker python -m src.worker.health && echo alive   # exit 0 = heartbeat under 60 s old
$DC restart worker                       # finishes its current unit of work, exits 0, starts again
$DC up -d --force-recreate api && $DC restart ui   # new env for the api: always restart the ui too
```

- **Recreated the api? Restart the ui.** nginx in the ui container resolves `api` once, when it starts (`proxy_pass http://api:8100`, no resolver). A recreated api container can come back with another address on the project network, and nginx keeps sending `/api` and `/mcp` to the old one: every request is 502 until the ui restarts (reproduced locally with Compose v5.6.1). So every recipe here that recreates `api` ends with `$DC restart ui`. A full deploy needs nothing extra: it replaces the ui after the api every time.

- **Heartbeat:** after every tick the worker writes `/data/worker.heartbeat` (`/var/lib/ulbi-tracker/data/worker.heartbeat` on the host) with the time and whether the last tick was ok. The compose healthcheck (`python -m src.worker.health`) is healthy while that file is under 60 s old. The lead's GitHub page in the UI shows the same thing.
- **Deploy checks, in order:** before anything changes, the env file must be root 0600 and `GITHUB_WEBHOOK_SECRET` at least 32 characters (an empty or short value stops the deploy; the value is never printed). Then build, snapshot, the separate migration (above). After it exited 0 the script points `/opt/ulbi-tracker/current` and `release.env` at the new release, because the DB now has its schema; a later failure therefore leaves `current` naming the release whose schema the DB has, and the `$DC` recipes here never start the old image on the new schema. Then the deploy-time `docs-sync` (above; a failure stops the deploy before `up`, the old containers keep serving), then `up` (a failed `up` prints the migrate, api and worker logs), a check that `ulbi-tracker-migrate-1` is this release's image and exited 0, up to 90 s for the api and up to 120 s for the worker to be healthy (dying with the last 60 log lines of the one that did not make it), and the origin smoke checks. Every failure from here on says "release <rel> is current"; the edge site, the backup cron and the old-release cleanup run only when everything passed.

- **Docs bundle and sync (05-02):** the api image is built from the release root (`context: ..`, `dockerfile: api/Dockerfile`, filtered by the allow-list in the root `.dockerignore`, which admits only the api sources and the docs bundle and never an env file, `_secrets`, `.git` or `.planning`). It carries `docs/ARCHITECTURE.md`, `docs/pattern-library/`, `docs/adr/` and `_docs/MCP-SETUP.md` in `/app/repo-docs` (`DOCS_SOURCE_DIR=/app/repo-docs`); `deploy.sh` ships those paths and the `.dockerignore` with `api ui deploy`. The worker's `docs_sync` job syncs them into the Docs section once per bundle hash (its period key: the first 12 hex of a sha256 over the bundled files plus the outline version), so the first tick after a release that changed the docs syncs and every later tick is a no-op. A `failed` `docs_sync` run means the bundle is broken (a fixed file is missing, or no ADR file is left while the tracker has ADR pages): the run changes nothing and archives no page; the error names the missing files (`$DC logs --tail 100 worker`). Repo pages are read-only in the app: change them in the repo and deploy. Every deploy also runs `docs-sync` once, after the migration and the `current` switch and before `up` (see `migrate` above). Force a sync (also rebuilds the team pages' sections) with `$DC exec worker python -m src.cli docs-sync`, which prints `docs-sync: N created, N updated, N unchanged, N archived (bundle <key>)` and exits 1 on a broken bundle.

## WIP limits and the daily

Optional keys in `/etc/ulbi-tracker/ulbi-tracker.env` (names and defaults only). Leave them all unset: the WIP limits only warn, and the lead changes them at runtime on the Team page (**WIP limits**, with History), which wins over these defaults. A change needs the new env in the api and the worker (recreate both, then restart the ui).

| Key | Default | What it does |
|---|---|---|
| `WIP_PERSON_LIMIT` | `1` | Tickets one person may hold in IN_PROGRESS plus BLOCKED before a warning (1-5). Leave it unset. |
| `WIP_BLOCKED_EXTRA` | `1` | One more slot while one of the person's tickets is BLOCKED (0-3). Leave it unset. |
| `WIP_REVIEW_LIMIT` | `5` | IN_REVIEW tickets team-wide before the review queue is full (1-20). Leave it unset. |
| `DAILY_DUE_TIME` | `13:00` | The Moscow (`TEAM_TZ`) time a day's daily is due by, and when the reminder runs (HH:MM). Leave it unset. |
| `DAILY_BLOCKER_WINDOW_DAYS` | `2` | Team days a ticket named in a daily's Blocker stays flagged as stuck (1-14; 2 = today and yesterday). Leave it unset. |
| `DAILY_REMINDER_ENABLED` | `true` | `false` switches the weekday daily reminder bell off (`/system/jobs` then shows the job as off, `turned_off`). |

## GitHub

GitHub moves tickets by sending webhook deliveries to `https://ulbi.soadap.com/api/v1/github/webhook`. The receiver trusts only the HMAC signature made with `GITHUB_WEBHOOK_SECRET`. Without that key it answers every request 503 (off); with it, an unsigned or wrongly signed request is 401. Every deploy refuses an empty or shorter-than-32 value in the env file before it changes anything, and checks the result through nginx: an unsigned POST must answer 401 (a 503 stops the deploy as "GITHUB_WEBHOOK_SECRET missing"). Turning the receiver off on the box is therefore not a deployable state; to stop deliveries, disable the hook on GitHub instead.

**The secret** is `GITHUB_WEBHOOK_SECRET` in `/etc/ulbi-tracker/ulbi-tracker.env`. The first deploy after Phase 4 generates it on the box (`openssl rand -hex 32`) and logs only "added GITHUB_WEBHOOK_SECRET". No deploy ever changes it once it is there, because a new value would silently break the hook. Never print it, paste it into chat or commit it. To rotate it on purpose, edit the env file, run `$DC up -d --force-recreate api && $DC restart ui` and set the new value on the hook the same way as below.

**Live check done (2026-11-08).** The whole path was verified in production with a repo hook on the private sandbox `ulbi-project-group-12/tracker-webhook-sandbox` and two temporary tickets (push, draft, ready, multi-PR, merge, close, revert, BLOCKED, failing CI, redelivery, forged signature, unmapped → mapped). Afterwards the tickets were deleted (so real tickets start at UL-3), the sandbox hook and branches were deleted and the sandbox repo was **archived**. Since 2026-11-08 the **org hook** below is live (id `708979257`, ping 202). If you ever reuse a sandbox repo, delete its old `UL-*` branches first: a delivery from them moves the real tickets with those keys.

**Setting up the hook.** It is a repo hook today (it needs no new token scope). Settings → Webhooks → Add webhook, or `gh api`:

- Payload URL `https://ulbi.soadap.com/api/v1/github/webhook`, content type **`application/json`** (form encoding is refused with 415), SSL verification on.
- Events: **Pull requests**, **Pull request reviews**, **Pushes**, **Branch or tag creation**, **Branch or tag deletion**, **Check suites**, **Statuses** (`pull_request`, `pull_request_review`, `push`, `create`, `delete`, `check_suite`, `status`).
- Secret: set it without ever showing it, straight from the box into GitHub:
  ```bash
  ssh root@164.90.135.230 "sed -n 's/^GITHUB_WEBHOOK_SECRET=//p' /etc/ulbi-tracker/ulbi-tracker.env" | tr -d '\n' \
    | gh api -X PATCH repos/<owner>/<repo>/hooks/<hook-id>/config -F 'secret=@-' \
        -f url=https://ulbi.soadap.com/api/v1/github/webhook -f content_type=json -f insecure_ssl=0 >/dev/null
  ```
  (`gh api repos/<owner>/<repo>/hooks` lists the hooks and their ids.)
- Then **Redeliver** the `ping` under Recent Deliveries: it must show **202**. 401 means the secret on the hook and on the box differ; 503 means the box has no secret.

**Org hook (recommended: one hook for every repo in the org).** **Live since 2026-11-08: hook id `708979257`, created with the server's `GITHUB_TOKEN`, ping 202.**

**Create the org hook with the server's token, never with `gh`.** GitHub hides a hook created through an OAuth app (the `gh` CLI is one) from every other credential: the server token then sees no hook, and the delivery sweep fails with 404. That happened on 2026-11-08: the first hook, `708974591`, made with `gh`, was deleted and recreated as below. The flip side is that `gh` cannot see this hook either, so manage it on the org's Settings → Webhooks page or through the server token. Two org hooks with the same URL are refused (422 "Hook already exists"), so delete the old one first; deliveries in the few seconds in between are lost and come back only through **Resync**.

The fine-grained token needs the **organization** permission Webhooks (read and write). This runs inside the api container, so neither the token nor the secret is printed:

```bash
ssh root@164.90.135.230 'docker exec -i ulbi-tracker-api-1 python -' <<'EOF'
import httpx
from src.core.config import settings as s
h = {"Authorization": f"Bearer {s.GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
body = {"name": "web", "active": True,
        "events": ["pull_request", "pull_request_review", "push", "create", "delete", "check_suite", "status"],
        "config": {"url": "https://ulbi.soadap.com/api/v1/github/webhook", "content_type": "json",
                   "insecure_ssl": "0", "secret": s.GITHUB_WEBHOOK_SECRET}}
r = httpx.post(f"https://api.github.com/orgs/{s.GITHUB_ORG}/hooks", headers=h, json=body)
print(r.status_code, r.json().get("id"))
EOF
```

Then set `GITHUB_HOOK_ID=<the printed id>` in the env file and run `$DC up -d --no-build --force-recreate api worker && $DC restart ui`. Check the ping (it must show `ping 202`):

```bash
ssh root@164.90.135.230 'docker exec -i ulbi-tracker-api-1 python -' <<'EOF'
import httpx
from src.core.config import settings as s
h = {"Authorization": f"Bearer {s.GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
r = httpx.get(f"https://api.github.com/orgs/{s.GITHUB_ORG}/hooks/{s.GITHUB_HOOK_ID}/deliveries", headers=h)
print([(d["event"], d["status_code"]) for d in r.json()][:5])
EOF
```

Without a server token, the `gh` route works for the webhook alone. It needs `gh auth refresh -h github.com -s admin:org_hook`, then the repo-hook recipe above with `orgs/ulbi-project-group-12/hooks`, `-f name=web` and `config[...]` field names. Recreate the hook with the token as soon as you add one.

If a repo hook also exists, delete it so each event does not arrive twice (a duplicate delivery is harmless, it is just noise). The server env has `GITHUB_HOOK_SCOPE=org` and `GITHUB_HOOK_ID=708979257` for the delivery sweep.

**Optional `GITHUB_TOKEN`.** The core (webhook → ticket status) needs only the secret. A token lets **Resync** (one ticket or all) refetch PRs and branches from GitHub (without one it only recomputes from what the webhooks stored), and turns on the nightly reconcile, the delivery sweep and the org invite when a lead records a teammate's GitHub handle. Use a **fine-grained personal access token** with resource owner = the org `ulbi-project-group-12`, and add it to the env file by hand as `GITHUB_TOKEN=` (then `$DC up -d --force-recreate api worker && $DC restart ui`). Permissions:

| Permission | Access | For |
|---|---|---|
| Contents, Metadata | read | branches, repositories |
| Pull requests | read | PRs and reviews (resync, reconcile) |
| Commit statuses | read | CI state |
| Webhooks (organization) | read and write | create the org hook, and the delivery sweep: list its deliveries and redeliver failed ones |
| Members (organization) | read and write | the org invite |

Check suites may not be readable with a fine-grained token (GitHub does not list a Checks permission for them); then the resync keeps the CI state the webhooks delivered, which still arrives live. **Never put the lead's personal `gh` token on the box**: it can do far more than this.

**Installed 2026-11-08.** To install or rotate the token without it ever being shown, copy it, then run this on the Mac. It refuses anything that is not a `github_pat_` token and replaces the old line:

```bash
pbpaste | tr -d '[:space:]' | ssh root@164.90.135.230 'set -e; f=/etc/ulbi-tracker/ulbi-tracker.env; t=$(cat); case "$t" in github_pat_*) ;; *) echo "Clipboard is not a fine-grained token"; exit 1;; esac; sed -i "/^GITHUB_TOKEN=/d" "$f"; printf "GITHUB_TOKEN=%s\n" "$t" >> "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Token installed, services restarted"'
```

When the token expires, the sweep, the nightly reconcile and invites stop (the `/github` page shows the job errors); the webhook itself keeps working.

**Delivery sweep.** With a token, also set `GITHUB_HOOK_ID=<the hook's numeric id>` and `GITHUB_HOOK_SCOPE=repo:<owner>/<name>` (a repo hook) or `GITHUB_HOOK_SCOPE=org` (the org hook of `GITHUB_ORG`). Every 30 minutes the worker then asks GitHub for that hook's failed deliveries of the last 3 days and requests a redelivery of the ones it never stored. Without both keys the sweep is off and missed deliveries come back only through **Resync**. The api refuses to start when either key has the wrong shape.

**Cloudflare.** GitHub's deliveries reach the origin through Cloudflare unchallenged today (Free plan, no custom WAF rules), so no rule is needed. Keep **Bot Fight Mode off**: on the Free plan a skip rule cannot exempt a path from it, and it would challenge GitHub. If a ping ever shows a Cloudflare challenge page instead of 202, add a WAF custom rule that skips only the path `/api/v1/github/webhook` (POST), nothing broader.

## Email

The tracker sends two kinds of mail, both through Resend from `noreply@ulbi.soadap.com`: sign-in links with a 6-digit code (**Sign in by email link** on the login page, which also replaces "forgot password") and email confirmations (after registering at `/group12` or changing your own address). The api never sends: it queues rows in `outbound_emails`, and the worker's outbox step sends them with no transaction open, retries with backoff, nulls the bodies afterwards and sends at most 95 a day (Resend's free tier is 100).

**A refused key or an unverified domain holds the mail, it does not lose it.** When Resend answers 401 or 403 (a missing, revoked or wrongly scoped key, or a sender domain whose DKIM has not verified yet) or `invalid_from_address`, the worker keeps the row and its body, does not count the attempt, tries again 5 minutes later and logs one `outbox: Resend refused the key or the sender domain (<code>)` WARNING per tick. Fix the key or the domain and the queue goes out on its own; rows whose link expires meanwhile are failed as `expired`. Expired mail is failed this way under every backend, `disabled` included, so the pending count on `/github` never just climbs. An outage, Resend's rate limit or the quota ends the tick after one row, so they do not burn the attempts of the rest of the queue.

**Keys in `/etc/ulbi-tracker/ulbi-tracker.env`** (names only; never print, paste or commit a value):

| Key | Default | What it does |
|---|---|---|
| `RESEND_API_KEY` | empty | Required for mail. Without it the backend resolves to `disabled`: password sign-in and registration still work, the login page hides the email-link option (`GET /api/v1/auth/options` says `email_login: false`), and confirmation mail waits in the outbox until a key is set. `remote-install.sh` then logs `WARNING: RESEND_API_KEY is not set …` and still deploys; it never writes or prints the key. |
| `EMAIL_FROM` | `Ulbi Tracker <noreply@ulbi.soadap.com>` | The sender. Leave it unset. |
| `EMAIL_BACKEND` | unset | Unset resolves to `resend` with a key and `disabled` without one. `disabled` turns mail off on purpose. Production refuses `console` (it would print live sign-in links into the worker log). |

**The key reaches the box piped, never echoed.** Prefer a **sending-only key restricted to the `ulbi.soadap.com` domain** over the lead's full-access key: mint it with the lead's key once the domain exists (below), and pipe the returned token straight into the env file. On the Mac (the lead's key file stays outside the repo, here `~/.ulbi/resend-api-key`; `printf` is a shell builtin, so the key never appears in a process list):

```bash
DOMAIN_ID=<the domain id recorded below>
curl -s -X POST https://api.resend.com/api-keys \
    -H @<(printf 'Authorization: Bearer %s\n' "$(tr -d '[:space:]' < ~/.ulbi/resend-api-key)") \
    -H 'Content-Type: application/json' \
    -d "{\"name\":\"ulbi-tracker-box\",\"permission\":\"sending_access\",\"domain_id\":\"$DOMAIN_ID\"}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"], end="")' \
  | ssh root@164.90.135.230 'set -e; f=/etc/ulbi-tracker/ulbi-tracker.env; t=$(cat); case "$t" in re_*) ;; *) echo "Not a Resend key"; exit 1;; esac; sed -i "/^RESEND_API_KEY=/d" "$f"; printf "RESEND_API_KEY=%s\n" "$t" >> "$f"; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Key installed, services restarted"'
```

If minting is not possible, pipe the file key the same way (`tr -d '[:space:]' < ~/.ulbi/resend-api-key | ssh …`, the same remote command) and note it here. After any change to these keys, the api (options, the outbox counts) and the worker (the sender) need the new env, and the ui must follow a recreated api (see "Worker and migrations"). **`RELEASE` must be exported first** (`export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"`): without it compose falls back to `ulbi-tracker-api:latest`, an older image whose `migrate` cannot find the current revision, so the api and the worker stay down (this happened once, on the 5.1 deploy, for about 3 minutes):

```bash
$DC up -d --no-build --force-recreate api worker && $DC restart ui
```

**Domain and DNS (once, before the first send).**

1. Create the Resend domain `ulbi.soadap.com` with the lead's key: `POST https://api.resend.com/domains` with `{"name": "ulbi.soadap.com", "region": "eu-west-1", "open_tracking": false, "click_tracking": false}` (no tracking: it would rewrite the sign-in link and add a pixel). Confirm with `GET /domains/<id>` that the region is `eu-west-1` and both tracking flags are false.
2. Write exactly the records that response lists, DNS-only, with `deploy/scripts/dns.sh` record mode (it reads the Cloudflare key the way the A record did, prints only the type and name, and a second run says `unchanged`):
   ```bash
   CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh --zone soadap.com --type TXT --name resend._domainkey.ulbi --content '<DKIM value from Resend>'
   CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh --zone soadap.com --type MX  --name send.ulbi --content '<MX value from Resend>' --priority <its priority>
   CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh --zone soadap.com --type TXT --name send.ulbi --content '<SPF value from Resend>'
   ```
   That is DKIM TXT on `resend._domainkey.ulbi`, SPF TXT plus MX on `send.ulbi` (the bounce domain), and, when Resend lists it (it did for this domain), a CNAME on `rsend.ulbi` (`dns.sh --type CNAME`, DNS-only). A relative name is joined to `--zone`; if Resend returns a name without `.ulbi`, pass the full name (`send.ulbi.soadap.com`), which dns.sh keeps as it is. `--name` and `--zone` must be plain DNS names (letters, digits, `-`, `_`, dots); anything else stops with exit 2 before any request. dns.sh updates an existing TXT record only when it carries the same leading tag as the new value (`v=spf1`, DKIM `p=`/`v=DKIM1`, `v=DMARC1`). A TXT of another kind on the name (someone else's verification token in the shared zone) stops it with exit 1 and nothing written; pass `--replace` only when you mean to overwrite that record.
3. **No DMARC record.** Do not create `_dmarc.ulbi.soadap.com`: the apex `_dmarc.soadap.com` (`p=quarantine`) already covers the subdomain, and a `p=none` record would weaken it. Never add one with dns.sh either.
4. `POST /domains/<id>/verify`, then `GET /domains/<id>` until the status and the DKIM record are `verified`. **Send nothing before DKIM verifies:** under the apex `p=quarantine`, unsigned mail lands in spam.
5. Record the setup here (ids and names only, never a key). Set up 2026-11-08: domain `ulbi.soadap.com`, id `d36d4c07-feeb-4578-be6c-82bcd284f04a`, region eu-west-1, open and click tracking off, verified. Records (Cloudflare, DNS-only): TXT `resend._domainkey.ulbi`, MX `send.ulbi` (priority 10, `feedback-smtp.eu-west-1.amazonses.com`), TXT `send.ulbi` (SPF), CNAME `rsend.ulbi`. No `_dmarc.ulbi`. Box key: **the file key `~/.ulbi/resend-api-key`, which has full access** (minting a restricted key was not done). The lead should replace it with a sending-only key restricted to this domain: mint it in the Resend dashboard and pipe it with the recipe above.

**Checks after deploy:**

- `https://ulbi.soadap.com/group12` renders the registration form.
- `curl -s https://ulbi.soadap.com/api/v1/auth/options` shows `"registration": true` (it needs `GITHUB_TOKEN` and `GITHUB_ORG`), and `"email_login": true` once the key is set.
- The lead's `/github` page shows the Email line: off, console only, failures in the last 24 h, or on.
- Test mail goes only to the lead's own address (put it on the lead's account first). Check SPF and DKIM `pass` in the message headers.
- Create no teammate accounts and send nothing to teammates: they register themselves.

## Rollback and removal

- **Previous release** (`<older>` is a directory under `/opt/ulbi-tracker/releases`):
  ```bash
  OLD=<older>
  docker stop ulbi-tracker-worker-1   # first: the newer worker must not keep running its code on the old release
  cd "/opt/ulbi-tracker/releases/$OLD" \
    && RELEASE="$OLD" docker compose -p ulbi-tracker -f deploy/compose.yml \
         --env-file /etc/ulbi-tracker/ulbi-tracker.env up -d --build --remove-orphans \
    && ln -sfn "/opt/ulbi-tracker/releases/$OLD" /opt/ulbi-tracker/current \
    && echo "RELEASE=$OLD" >/etc/ulbi-tracker/release.env
  ```
  `--remove-orphans` removes the containers of services the older compose file does not have: a release from before Phase 4 has no `migrate` or `worker`, so `ulbi-tracker-worker-1` and `ulbi-tracker-migrate-1` go; stopping the worker first (by container name, whichever compose file `current` names) means it never runs the newer code against the older api and schema, not even for the seconds before `up` removes it. The ui is replaced after the api as in a deploy (its image is tagged with the release), so it needs no restart. The `ln` and `echo` point `current` and `release.env` back at the older release, and they run only when `up` succeeded (one `&&` chain): the deploy points them at a new release as soon as its migration succeeded, so after a failed deploy they name the failed one, and they must keep naming it while the older release is not running. If the older release's own `migrate` fails with "Can't locate revision", the failed release migrated the schema: `current` still names the failed release, so use the next item.
- **Docs after a rollback:** the older release's bundle hash already has a `done` `docs_sync` run (it synced when that release was live), so its worker does not sync the older docs back. Once the older release is up, run:
  ```bash
  docker compose -p ulbi-tracker -f deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec worker python -m src.cli docs-sync
  ```
  (from `/opt/ulbi-tracker/releases/$OLD`, or with `$DC` once `current` names it). It syncs unconditionally, archives the pages whose files the older release lacks, and prints the counts. A release from before 05-02 has neither the bundle nor the command; its Docs section simply keeps the pages of the newer release. Rolling forward again needs no step: every deploy runs `docs-sync` after its migration and the `current` switch, so the newer docs come back even though their bundle key was synced before.
- **Previous release when the failed one migrated the schema:** the old code must also get the old schema back. Restore the snapshot taken right before the failed release (`pre-deploy-<failed-release>.sqlite`). Writes made since that deploy are lost, so check the time first. Then start the older release:
  ```bash
  D=/var/lib/ulbi-tracker/data
  docker stop ulbi-tracker-api-1 ulbi-tracker-worker-1   # nothing may write while the file is swapped
  cp -p "$D/tracker.db" "$D/backups/before-restore-$(date +%Y%m%d-%H%M%S).sqlite"
  cp "$D/backups/pre-deploy-<failed-release>.sqlite" "$D/tracker.db"
  rm -f "$D/tracker.db-wal" "$D/tracker.db-shm"  # they belong to the replaced file
  # then the "Previous release" commands above, with OLD = the release before the failed one
  ```
  The containers are stopped by name, so this works whichever release `current` names (`restart: unless-stopped` leaves a stopped container stopped; a release without a worker just reports "No such container" for it). Check with `docker ps --filter name=ulbi-tracker-` that neither runs before the copy. When the failed release's migration died, nothing was replaced and the previous release is still running: a rollback is needed only if the old code cannot run on the revisions that did apply (the deploy log shows which ran); then restore the snapshot as above.
- Take the site off the edge (never restart the edge itself):
  `flock /run/lock/edge-reload.lock sh -c 'rm -f /srv/edge/caddy/sites/ulbi.caddy && docker exec edge caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile'`

## Box contract (same as kopkocrm and os-crm)

- One file under `/srv/edge/caddy/sites/`, addressed only through our own alias `ulbi-web`. Snippet names are prefixed `ulbi-`.
- That file is validated in a candidate copy using the edge's own image before an atomic install under `/run/lock/edge-reload.lock`.
- Never restart or recreate the edge. Never touch another project's file. Change nothing host-wide.

## ⚠ Russia

Most of the team is in Russia. Since mid-2025 Russian ISPs have throttled Cloudflare-proxied sites: connections stall after about 16 KB. Some DigitalOcean ranges are also reported throttled. Check this from team members' home connections in week 1:
1. Does the UI load?
2. Does an attachment upload work?
3. Does an MCP client stay connected?

Fallback: put the tracker on a Russian VPS, or a Russian reverse proxy, with DNS-only and Let's Encrypt. This droplet's 443 only accepts Cloudflare, so that fallback can't run here.
