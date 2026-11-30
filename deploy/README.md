# Deploying the project tracker: https://tracker.planktonic.app

It runs on the Planktonic VPS (`77.216.159.10`, Ubuntu 24.04), next to the Planktonic stacks and behind that box's Traefik edge, with Cloudflare in front (proxied, Full strict). The old address **https://ulbi.soadap.com redirects here** (a Cloudflare redirect rule in the `soadap.com` zone, 308, path and query kept). Until 2026-11-30 the tracker ran on the shared DigitalOcean droplet `164.90.135.230` behind its Caddy edge; that path stays in the scripts (`--edge caddy`) only for a rollback until the droplet is retired (see "Migration 2026-11-30").

```
browser / MCP client --https--> Cloudflare (proxied) --https--> edge-traefik-1 (/opt/app/edge, Let's Encrypt, route TRACKER_HOSTS)
   --http, docker network `edge`, alias tracker-web--> ulbi-tracker-ui-1 (nginx: SPA, /api + /mcp -> api)
   --http, project network--> ulbi-tracker-api-1 (FastAPI + SQLite in /var/lib/ulbi-tracker/data)

ulbi-tracker-migrate-1  one-shot `alembic upgrade head`, runs on every deploy before api and worker start
                        (remote-install.sh first runs it on its own, while the old release still serves)
ulbi-tracker-worker-1   background worker: GitHub inbox, mail outbox, Telegram, weekly cycle, Friday drafts (same image, same DB)
```

| What | Where |
|---|---|
| Compose file | `deploy/compose.yml`, project `ulbi-tracker` |
| Settings and secrets | `/etc/ulbi-tracker/ulbi-tracker.env` (root 0600). Written once by `remote-install.sh` on a fresh box (on this box it was carried over from the droplet, see "Migration 2026-11-30"); later deploys only add missing keys (`GITHUB_WEBHOOK_SECRET`, generated on the box, and `GITHUB_ORG`) and never change a key that is already there |
| Releases | `/opt/ulbi-tracker/releases/<stamp>-<sha>`, `/opt/ulbi-tracker/current` |
| Data | `/var/lib/ulbi-tracker/data/tracker.db`, `attachments/`, `backups/` |
| Edge route | Three lines in `/opt/app/edge/.env` (the Planktonic repo's edge): `EDGE_STACKS=…,tracker`, `TRACKER_HOSTS=tracker.planktonic.app`, `TRACKER_UPSTREAM=http://tracker-web:80` |

## Box access

`deploy` is the only login (key `~/.planktonic/id_ed25519`, no root login, no passwords); it has passwordless sudo and is in the `docker` group. Add this to `~/.ssh/config` on the Mac once; every recipe in this file uses the alias:

```
Host tracker-box
  HostName 77.216.159.10
  User deploy
  IdentityFile ~/.planktonic/id_ed25519
  IdentitiesOnly yes
```

- **The box shell** (a root shell, what the `$DC` recipes below assume): `ssh -t tracker-box sudo -i`.
- **One-line recipes** run a root command as `ssh tracker-box "sudo -n bash -c $(printf %q '<command>')"`: `printf %q` quotes the command on the Mac, so it reaches root's bash exactly as written.
- **Never poll ssh in a loop:** `ufw limit` locks out an address that opens 6 connections in 30 s (wait a minute). `deploy.sh` opens about four connections per run, minutes apart.
- **Ports:** only the edge publishes 80/443, and only Cloudflare's ranges reach them (`DOCKER-USER`). A `ports:` entry in a compose file would be open to the internet: never add one.

## Deploy

DNS, zone `planktonic.app`: `A  tracker  77.216.159.10  Proxied`, created 2026-11-30 with `CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh --host tracker.planktonic.app --ip 77.216.159.10`, which reads the Global API Key from `~/.cloudflare/globalApiKey` and is idempotent (`--check` only lists). The zone's SSL/TLS mode stays Full (strict); Always Use HTTPS stays off (Let's Encrypt's HTTP-01 check needs port 80).

```bash
deploy/scripts/deploy.sh --dry-run   # the plan, no ssh
deploy/scripts/deploy.sh             # deploy@77.216.159.10, root through sudo, Traefik edge
```

The edge route is set once by hand in `/opt/app/edge/.env` (the three lines above), then `cd /opt/app/edge && docker compose -f compose.edge.yml up -d`; recreating the edge cuts the Planktonic stacks off for a few seconds. `deploy.sh` never edits the edge: it only warns when the route is missing. Never change the edge's code or the Planktonic stacks (`/opt/app/staging`, `/opt/app/prod`).

## Notes

- MCP URL: use `/mcp/` with the trailing slash. `/mcp` answers 307 to `/mcp/`.
- **Cloudflare Web Analytics never reaches the tracker (done 2026-11-09, in code).** With Web Analytics' automatic setup on, Cloudflare injects its beacon (`static.cloudflareinsights.com`) into every proxied HTML page, and since Phase 6 the CSP blocks it (its timing report keeps the URL fragment, which carries sign-in link tokens), so each load would POST a violation to `/api/v1/csp-report`. The `soadap.com` zone's Web Analytics ruleset is a *lite* one (exactly one rule, the catch-all `*`; a second rule is refused with `maxRulesError`), so the host cannot be excluded there without turning analytics off for every site in the zone. Instead the SPA shell (`location /` in `ui/nginx.conf`) sends `Cache-Control: no-store, no-transform`, and Cloudflare injects nothing into a `no-transform` response; `test_nginx_csp.py` pins it. The same holds in the `planktonic.app` zone. Nothing changed in Cloudflare. Check after a deploy: `curl -sS -H 'Accept: text/html' https://tracker.planktonic.app/ | grep -c cloudflareinsights` prints `0`, and after loading the site once `ssh tracker-box "sudo -n bash -c $(printf %q 'docker logs --since 5m ulbi-tracker-api-1 2>&1 | grep -c "csp violation"')"` prints `0`.
- The 401 advertises `/.well-known/oauth-protected-resource/mcp`, but the SDK serves it under `/mcp/.well-known/…`, so the advertised path is 404. This is harmless: auth is a personal token, not OAuth, and the client configs send the `Authorization` header.

## Day to day

- Logs: `ssh tracker-box docker logs --tail 100 ulbi-tracker-api-1` (or `ulbi-tracker-ui-1`, `ulbi-tracker-worker-1`, `ulbi-tracker-migrate-1`).
- Health: `curl https://tracker.planktonic.app/api/v1/health`.
- Create a user: Users page in the UI, or
  `docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec api python -m src.cli create-user -u <login> -n "<Name>" --role member` (prints a one-time temporary password; `reset-password -u <login>` issues a new one). For an operational smoke test without anyone's password, `create-api-token -u <login> -n <label>` prints a `skut_` token once (only its hash is stored); revoke it afterwards with `revoke-api-token --id <n>`
- Backups: `/etc/cron.d/ulbi-tracker-backup` runs at 04:40. It makes a SQLite online backup and an attachments tarball, and keeps 14 days in `/var/lib/ulbi-tracker/data/backups`.
- Pre-deploy snapshots: before the migration (the one-shot `migrate` service, `alembic upgrade head`), `remote-install.sh` writes `/var/lib/ulbi-tracker/data/backups/pre-deploy-<release>.sqlite`. It uses the SQLite online backup in a throwaway container from the new api image, checks integrity, and keeps the last 5. The deploy log prints the alembic revision of each snapshot. If the snapshot fails, the deploy stops before anything changed.
- ТЗ import: see "ТЗ import" below.
- Dependency backfill (Phase 9, once, only after the lead's yes): see "Dependency backfill" below.

### ТЗ import

The lead can import the ТЗ from the ТЗ page (**Import ТЗ**), or from a shell with the CLI. The CLI runs inside the api container and reads the roadmap file from stdin (`--file -`), so the file never has to be copied to the box and no API token is needed. `exec -T` turns off the TTY, so stdin reaches the command. **`RELEASE` must be exported first**, as for every compose command on the box (see the warning in "Email"): without it compose falls back to an older image tag. Replace `<lead>` with the lead's username (any letter case; it must be an active lead, never the `github` account).

On the box, with the file in the current directory:

```bash
export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec -T api python -m src.cli import-tz --file - --as <lead> < slack-analog-roadmap.json
```

From the lead's machine, in the folder that holds the file (the repo copy is `api/src/tests/fixtures/slack-analog-roadmap.json`), the same two commands over ssh, with the file piped in after the quote:

```bash
ssh tracker-box "sudo -n bash -c $(printf %q 'export RELEASE="$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env)"; docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec -T api python -m src.cli import-tz --file - --as <lead>')" < slack-analog-roadmap.json
```

Don't forget the `< slack-analog-roadmap.json` at the end: without it the command waits for input. After 2 seconds without any it says so on stderr ("Reading the ТЗ file from stdin ... If you forgot the redirect, press Ctrl-C and run it again with it."); press Ctrl-C and run it again with the redirect. Don't press Ctrl-D: it ends the empty input, and the import fails with `invalid_tz_file`.

Run it three times, in this order:

1. **Preview** (the commands above): prints the items to create, the links to add and the warnings, and writes nothing.
2. **Apply:** the same command with `--apply` after `--as <lead>`. It writes everything in one transaction and notifies nobody.
3. **Preview again:** every item should read unchanged and every link already linked (`0 to create`, `0 to add`).

What to expect for the current file after the roadmap import: 191 items in 16 sections (8 optional), all Not started, and one link for every (ticket, ref) pair of the imported roadmap tickets, 283 links on 110 tickets; the ТЗ page then reads Covered 0 %, Planned 100 % and nothing uncovered. Run before the roadmap import, it creates the 191 items with no links: run it again after the roadmap import to add them. The import only creates, so running it again is always safe: a status or text the lead changed stays, and a link someone removed is not put back. A malformed file prints its first 10 problems and changes nothing.

### Dependency backfill

Phase 9 turns the dependency lines written in the ticket bodies (`**Зависимости.** Нужны: UL-141, UL-142 …`) into real ticket links with the `backfill-dependencies` CLI. Only the plain `UL-n` items of the Нужны clause become links; every other shape (keys after a `;`, keys inside prose or parentheses, hedged items, `Разблокирует` claims that disagree) is listed in the report and never linked. It runs inside the api container, reads the database directly and needs no API token. **It is applied on production only after the lead says yes.** Export `RELEASE` first, as for every compose command on the box, and replace `<lead>` with the lead's username (an active lead; without `--as` the links are credited to the system actor).

1. **Snapshot** the database first (the nightly script, run by hand; it writes today's `tracker-<date>.sqlite` under `/var/lib/ulbi-tracker/data/backups` and checks its integrity):

   ```bash
   ssh tracker-box sudo -n /opt/ulbi-tracker/current/deploy/scripts/backup.sh
   ```

2. **Preview** (the default; writes nothing). `--report -` prints the full Markdown report:

   ```bash
   ssh tracker-box "sudo -n bash -c $(printf %q 'export RELEASE="$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env)"; docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec -T api python -m src.cli backfill-dependencies --as <lead> --report -')" > backfill-preview.md
   ```

   Compare it with the reviewed dry run, `.planning/phases/09-ticket-dependencies/09-BACKFILL-DRYRUN.md` (made from a copy of the live tickets on 2026-11-12: 423 links on 163 tickets, 0 self links, 0 missing targets, 0 loops). Tickets edited since then change the counts; read every new finding before going on. The links the lead adds by hand in the meantime show as `already_linked`.

3. **Apply**, only after the lead's yes: the same command with `--apply` after `--as <lead>` (keep `--report -` to print what was written). Each ticket is written in its own savepoint through `ticket_service.update_ticket(..., notify=False)`, and everything is committed once. It notifies nobody (no bell, no Telegram), never edits a body and never removes a link; a need that would close a loop or go over 30 is skipped and reported.

4. **Preview again:** every link should now read `already_linked` and `0` to add. A second `--apply` adds nothing, and a re-run never brings back a link someone removed: a pair whose ticket's Activity has a `DEPENDENCY_CHANGE` that listed the key as removed is skipped as `previously_removed`, whoever removed it and whenever.

Each written ticket gets one `DEPENDENCY_CHANGE` line in its Activity. To undo the whole backfill, restore the snapshot from step 1 (`_docs/MIGRATIONS.md`, "Backup + restore"); to undo one link, a lead or a sub-lead removes it on the ticket page, and later runs leave it removed. To bring such a link back, add it on the ticket page by hand; the backfill never will.

## Worker and migrations

The api image runs three ways (`deploy/compose.yml`):

- **`migrate`** runs `alembic upgrade head` and exits. The api and the worker start only after it exits 0 (`service_completed_successfully`). Compose v5.6.1 stops the old api, worker and ui *before* it starts `migrate` inside `up`, so `remote-install.sh` does not let `up` do the migration: after the snapshot it runs `compose run --rm --no-deps migrate` on its own, **while the old release keeps serving**. If that fails, the script prints the last 60 lines of its output and stops; nothing was replaced and the old release keeps running (on whatever revisions did apply: each revision is its own transaction). After it exited 0 the script switches `current` and `release.env` to the new release (see "Deploy checks, in order") and, still with the old containers serving, runs `compose run --rm --no-deps migrate python -m src.cli docs-sync` (this release's image and docs bundle): the docs sync runs on **every** deploy, so a release whose bundle key already has a `done` `docs_sync` run (a redeploy after a rollback) still gets its docs back. It is idempotent (unchanged pages get no version) and also rebuilds the team pages' sections; a broken bundle prints the reason and stops the deploy before `up`, with the old containers still serving and "release <rel> is current" in the error (so a later `$DC up` starts the new release, whose `migrate` matches the schema, never the old one). Only after both exit 0 does `up -d --remove-orphans` replace the containers: a few seconds without the api, and `up`'s own `migrate` re-runs as a no-op (its log: `docker logs ulbi-tracker-migrate-1`). Because the old release runs on the new schema until then, every migration must work with the previous release's code (`_docs/MIGRATIONS.md`).
- **`api`** is uvicorn with one process. It no longer migrates on start.
- **`worker`** (`python -m src.worker`) is the background loop: it drains the GitHub delivery inbox, closes due weeks and carries tickets over, writes the Friday drafts at 15:00 Moscow time with a bell reminder, puts a bell reminder in front of members who have not posted their daily by 13:00 Moscow time on weekdays, keeps the read-only DB schema page in step with the product repository's Prisma schema (nightly, after a push that touches it and on the lead's Resync; see "GitHub", "DB schema page"), every minute sends the meeting notices and reminders to the bell (see "Meetings"), once an hour sends each lead a Telegram digest of the team's new PRs and PRs waiting for review when something is new (see "Telegram", "PR digest"), sends queued mail (see "Email"), polls the Telegram bot and sends Telegram messages (see "Telegram"; the only Telegram poller), prunes old inbox rows, links, mail and Telegram rows and, with `GITHUB_TOKEN`, runs the nightly reconcile and the 30-minute delivery sweep. There is **exactly one worker**: the scheduler and the inbox assume a single consumer, so never `--scale worker=2`.

**The box shell.** Every `$DC` recipe in this file runs in a root shell on the box (`ssh -t tracker-box sudo -i`, see "Box access") that first ran these two lines. They export `RELEASE`, the image tag of the current release, from `release.env`, and they define `$DC` only on the line that checked it:

```bash
unset DC; export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
: "${RELEASE:?release.env names no release, stop}"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
$DC ps                                   # api and worker "healthy", migrate "Exited (0)"
$DC logs --tail 100 worker               # one line per job run; failures with their error
$DC exec worker python -m src.worker.health && echo alive   # exit 0 = heartbeat under 60 s old
$DC restart worker                       # finishes its current unit of work, exits 0, starts again
$DC run --rm --no-deps -T migrate python -c "import src.core.config" && $DC up -d --no-build --force-recreate api worker && $DC restart ui   # after an env edit
```

- **After any hand edit of the env file, use the last line.** It loads the settings from the edited file in a throwaway `migrate` container while the running api and worker keep serving, and recreates them (then restarts the ui) only if the settings load. A malformed value, for example a `GITHUB_HOOK_ID` that is not a number, prints the setting's name and changes nothing; a recreate without the check would swap a healthy api for one that cannot start, and stop migrate, api and worker on the next deploy.
- **`RELEASE` first, always.** Compose names the images `ulbi-tracker-api:${RELEASE:-latest}`. Without `RELEASE`, a `$DC up` or `$DC run` starts `ulbi-tracker-api:latest`, an older image the deploy keeps, whose `migrate` cannot find the current revision: migrate, api and worker stay down and every `/api` request is 502 (this happened once, on the 5.1 deploy, for about 3 minutes). The two lines above guard against it. When `release.env` is missing or names no release, `${RELEASE:?}` stops the second line, `$DC` stays unset, and a later `$DC up …` fails as `up: command not found` instead of starting the old image. The pipe recipes below (tokens and keys) check `RELEASE` the same way before they touch the env file. `deploy/compose.yml` itself keeps the `:-latest` fallback, because `backup.sh` (the nightly cron) and the deploy's own `$DC logs` and `$DC exec` calls run without `RELEASE`; `test_deploy_worker.py` checks that every README recipe that runs `up` or `run` sets it first.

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

## Meetings

Phase 7 adds the meeting calendar (`/meetings`), per-person time zones, the bell and Telegram meeting notices and a calendar subscription per person. It needs no new secret.

Optional keys in `/etc/ulbi-tracker/ulbi-tracker.env` (names and defaults only). Leave them all unset; a change needs the new env in the api and the worker (the last line of the box shell recipe in "Worker and migrations").

| Key | Default | What it does |
|---|---|---|
| `CALENDAR_FEED_RATE_LIMIT` | `60/hour` | Requests to the public calendar feed (`/api/v1/calendar/<token>.ics`) per client address. Google fetches every subscriber's feed from shared addresses, so this is far above real use. Leave it unset. |
| `CALENDAR_FEED_TOKEN_RATE_LIMIT` | `30/hour` | Requests per feed link (keyed by a hash of the link, never the link itself), so a leaked link cannot be polled faster than a calendar app would. Leave it unset. |
| `MEETING_NOTIFY_ENABLED` | `true` | `false` switches the worker's minute `meeting_notify` job off: no meeting notices or reminders in the bell (and so none in Telegram); `/system/jobs` then shows the job as off, `turned_off`. |

**After the deploy, once:** in the box shell (the two lines in "Worker and migrations"), run

```bash
$DC exec api python -m src.cli meetings-doc-note --as <lead>
```

Replace `<lead>` with an active lead's username. It adds the short «Созвоны» note at the top of the production Docs page `meetings` (pointing the team at `/meetings`, where times show in each reader's zone) and creates the page `meetings/template` when it is missing, so a lead's **Create notes** works; both are new versions attributed to that lead. Run it again and it changes nothing. It refuses, and changes nothing, when the page `meetings` does not exist ("The Docs page 'meetings' does not exist. Create it first, then run this again."): create the page in Docs first, then run it again.

**The edge logs request paths.** The Traefik edge (`/opt/app/edge`, owned by the Planktonic repo) writes a JSON access log with every path, and a calendar feed link carries its token in the path. Dropping `/api/v1/calendar/` there is a change to the edge's code, so it is a request to the Planktonic repo (the old Caddy edge also redacted only `/mcp/t/`). Never edit the edge from this repo (box contract). Inside this repo the path is already kept out of the logs: the api's access log drops it and the ui's nginx serves it with `access_log off`. Until the edge drops it too, a link can appear in the edge's access log; this is an accepted risk (a person can regenerate or revoke their link in Settings → Meetings, and a lead password reset revokes it).

**A meeting whose notices are stuck.** The `meeting_notify` job runs every meeting's changes in its own savepoint, so one meeting that raises (a hand-repaired row, a zone a tzdata update dropped) is skipped and the others go on. Its cursor stays put, so it fails again every minute; the worker log names it at most once an hour per meeting and step (sooner again once the meeting has worked in between), by exception class and code only, never the exception's text; the first line of a run adds the traceback's frames:

```
meeting_notify: meeting 7 skipped (changes): KeyError
```

One bad meeting alone never fails the run: the minute stays `done` and only the line above shows it, so use the steps below. When two or more meetings fail in the same minute and nothing succeeds (a code fault, not one bad row), the run itself is `failed`, and `GET /system/jobs` (lead only; the `/github` Scheduled jobs card shows it as **Meeting notices**) shows `meeting_notify` failing, with `MeetingNotifyError: meeting_notify: all N unit(s) of M meetings failed, first <Class>`; that needs a code fix, not the steps below. A failed minute is not retried: the next minute's run picks the same work up. A `(reminders)` line means the meeting's own time cannot be read (usually a zone the tzdata dropped): moving the cursor does not help there, the series needs a zone it knows (Edit series). For a `(changes)` line, first look at the meeting's waiting changes (ids, kinds and dates only, no text) in the box shell:

```bash
$DC exec -T worker python - <<'PY'
import sqlite3
from src.core.config import settings
db = sqlite3.connect(settings.DATABASE_URL.split("///", 1)[1])
MEETING = 7  # the id from the log line
cursor = db.execute("SELECT last_change_id FROM meeting_notify_cursors WHERE meeting_id = ?", (MEETING,)).fetchone()
print("cursor:", cursor[0] if cursor else None)
for row in db.execute("SELECT id, kind, occurrence_date, created_at FROM meeting_changes WHERE meeting_id = ? AND id > ? ORDER BY id", (MEETING, cursor[0] if cursor else 0)):
    print(row)
PY
```

Then move the cursor past the waiting changes: set `NEWEST` to the last id printed and run

```bash
$DC exec -T worker python - <<'PY'
import sqlite3
from src.core.config import settings
db = sqlite3.connect(settings.DATABASE_URL.split("///", 1)[1])
MEETING, NEWEST = 7, 1234  # the meeting id and the last change id printed above
db.execute("INSERT INTO meeting_notify_cursors (meeting_id, last_change_id) VALUES (?, ?) ON CONFLICT (meeting_id) DO UPDATE SET last_change_id = excluded.last_change_id", (MEETING, NEWEST))
db.commit()
PY
```

The notices those changes would have sent are never sent (the meeting page, the calendar feed and the reminders are still right); the meeting's later changes are announced again from the next minute. Only ever move the cursor: **never edit or delete `meeting_changes` rows** (they are append-only, and the database refuses it).

**Calendar apps refresh on their own schedule.** The feed asks for an hourly refresh, but Google Calendar can take hours to a day to show a new, moved or cancelled meeting. The tracker, the bell and Telegram are always current.

## GitHub

GitHub moves tickets by sending webhook deliveries to `https://tracker.planktonic.app/api/v1/github/webhook`. The receiver trusts only the HMAC signature made with `GITHUB_WEBHOOK_SECRET`. Without that key it answers every request 503 (off); with it, an unsigned or wrongly signed request is 401. Every deploy refuses an empty or shorter-than-32 value in the env file before it changes anything, and checks the result through nginx: an unsigned POST must answer 401 (a 503 stops the deploy as "GITHUB_WEBHOOK_SECRET missing"). Turning the receiver off on the box is therefore not a deployable state; to stop deliveries, disable the hook on GitHub instead.

**The secret** is `GITHUB_WEBHOOK_SECRET` in `/etc/ulbi-tracker/ulbi-tracker.env`. The first deploy after Phase 4 generates it on the box (`openssl rand -hex 32`) and logs only "added GITHUB_WEBHOOK_SECRET". No deploy ever changes it once it is there, because a new value would silently break the hook. Never print it, paste it into chat or commit it. To rotate it on purpose, edit the env file, run the box shell's env-edit line (the last line of the block in "Worker and migrations": settings check, then the recreate) and set the new value on the hook the same way as below.

**Live check done (2026-11-08).** The whole path was verified in production with a repo hook on the private sandbox `ulbi-project-group-12/tracker-webhook-sandbox` and two temporary tickets (push, draft, ready, multi-PR, merge, close, revert, BLOCKED, failing CI, redelivery, forged signature, unmapped → mapped). Afterwards the tickets were deleted (so real tickets start at UL-3), the sandbox hook and branches were deleted and the sandbox repo was **archived**. Since 2026-11-08 the **org hook** below is live (id `708979257`, ping 202). If you ever reuse a sandbox repo, delete its old `UL-*` branches first: a delivery from them moves the real tickets with those keys.

**Setting up the hook.** It is a repo hook today (it needs no new token scope). Settings → Webhooks → Add webhook, or `gh api`:

- Payload URL `https://tracker.planktonic.app/api/v1/github/webhook`, content type **`application/json`** (form encoding is refused with 415), SSL verification on.
- Events: **Pull requests**, **Pull request reviews**, **Pushes**, **Branch or tag creation**, **Branch or tag deletion**, **Check suites**, **Statuses** (`pull_request`, `pull_request_review`, `push`, `create`, `delete`, `check_suite`, `status`).
- Secret: set it without ever showing it, straight from the box into GitHub:
  ```bash
  ssh tracker-box "sudo -n bash -c $(printf %q "sed -n 's/^GITHUB_WEBHOOK_SECRET=//p' /etc/ulbi-tracker/ulbi-tracker.env")" | tr -d '\n' \
    | gh api -X PATCH repos/<owner>/<repo>/hooks/<hook-id>/config -F 'secret=@-' \
        -f url=https://tracker.planktonic.app/api/v1/github/webhook -f content_type=json -f insecure_ssl=0 >/dev/null
  ```
  (`gh api repos/<owner>/<repo>/hooks` lists the hooks and their ids.)
- Then **Redeliver** the `ping` under Recent Deliveries: it must show **202**. 401 means the secret on the hook and on the box differ; 503 means the box has no secret.

**Org hook (recommended: one hook for every repo in the org).** **Live since 2026-11-08: hook id `708979257`, created with the server's `GITHUB_TOKEN`, ping 202.**

**Create the org hook with the server's token, never with `gh`.** GitHub hides a hook created through an OAuth app (the `gh` CLI is one) from every other credential: the server token then sees no hook, and the delivery sweep fails with 404. That happened on 2026-11-08: the first hook, `708974591`, made with `gh`, was deleted and recreated as below. The flip side is that `gh` cannot see this hook either, so manage it on the org's Settings → Webhooks page or through the server token. Two org hooks with the same URL are refused (422 "Hook already exists"), so delete the old one first; deliveries in the few seconds in between are lost and come back only through **Resync**.

The fine-grained token needs the **organization** permission Webhooks (read and write). This runs inside the api container, so neither the token nor the secret is printed:

```bash
ssh tracker-box "sudo -n bash -c $(printf %q 'docker exec -i ulbi-tracker-api-1 python -')" <<'EOF'
import httpx
from src.core.config import settings as s
h = {"Authorization": f"Bearer {s.GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
body = {"name": "web", "active": True,
        "events": ["pull_request", "pull_request_review", "push", "create", "delete", "check_suite", "status"],
        "config": {"url": "https://tracker.planktonic.app/api/v1/github/webhook", "content_type": "json",
                   "insecure_ssl": "0", "secret": s.GITHUB_WEBHOOK_SECRET}}
r = httpx.post(f"https://api.github.com/orgs/{s.GITHUB_ORG}/hooks", headers=h, json=body)
print(r.status_code, r.json().get("id"))
EOF
```

Then set `GITHUB_HOOK_ID=<the printed id>` in the env file and run the box shell's env-edit line (the last line of the block in "Worker and migrations": a malformed id prints the setting's name and changes nothing). Check the ping (it must show `ping 202`):

```bash
ssh tracker-box "sudo -n bash -c $(printf %q 'docker exec -i ulbi-tracker-api-1 python -')" <<'EOF'
import httpx
from src.core.config import settings as s
h = {"Authorization": f"Bearer {s.GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
r = httpx.get(f"https://api.github.com/orgs/{s.GITHUB_ORG}/hooks/{s.GITHUB_HOOK_ID}/deliveries", headers=h)
print([(d["event"], d["status_code"]) for d in r.json()][:5])
EOF
```

Without a server token, the `gh` route works for the webhook alone. It needs `gh auth refresh -h github.com -s admin:org_hook`, then the repo-hook recipe above with `orgs/ulbi-project-group-12/hooks`, `-f name=web` and `config[...]` field names. Recreate the hook with the token as soon as you add one.

If a repo hook also exists, delete it so each event does not arrive twice (a duplicate delivery is harmless, it is just noise). The server env has `GITHUB_HOOK_SCOPE=org` and `GITHUB_HOOK_ID=708979257` for the delivery sweep.

**Optional `GITHUB_TOKEN`.** The core (webhook → ticket status) needs only the secret. A token lets **Resync** (one ticket or all) refetch PRs and branches from GitHub (without one it only recomputes from what the webhooks stored), and turns on the nightly reconcile, the delivery sweep and the org invite when a lead records a teammate's GitHub handle. Use a **fine-grained personal access token** with resource owner = the org `ulbi-project-group-12`, and add it to the env file by hand as `GITHUB_TOKEN=` (then the box shell's env-edit line, the last line of the block in "Worker and migrations"), or use the pipe recipe below. Permissions:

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
pbpaste | tr -d '[:space:]' | ssh tracker-box "sudo -n bash -c $(printf %q 'set -e; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); : "${RELEASE:?release.env names no release; nothing was changed}"; f=/etc/ulbi-tracker/ulbi-tracker.env; t=$(cat); case "$t" in github_pat_*) ;; *) echo "Clipboard is not a fine-grained token"; exit 1;; esac; sed -i "/^GITHUB_TOKEN=/d" "$f"; [ -z "$(tail -c 1 "$f")" ] || printf "\n" >> "$f"; printf "GITHUB_TOKEN=%s\n" "$t" >> "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Token installed, services restarted"')"
```

When the token expires, the sweep, the nightly reconcile and invites stop (the `/github` page shows the job errors); the webhook itself keeps working.

**Delivery sweep.** With a token, also set `GITHUB_HOOK_ID=<the hook's numeric id>` and `GITHUB_HOOK_SCOPE=repo:<owner>/<name>` (a repo hook) or `GITHUB_HOOK_SCOPE=org` (the org hook of `GITHUB_ORG`). Every 30 minutes the worker then asks GitHub for that hook's failed deliveries of the last 3 days and requests a redelivery of the ones it never stored. Without both keys the sweep is off and missed deliveries come back only through **Resync**. The api refuses to start when either key has the wrong shape, so after setting them run the box shell's env-edit line, which catches that before it recreates anything.

**Cloudflare.** GitHub's deliveries reach the origin through Cloudflare unchallenged today (Free plan, no custom WAF rules), so no rule is needed. Keep **Bot Fight Mode off**: on the Free plan a skip rule cannot exempt a path from it, and it would challenge GitHub. If a ping ever shows a Cloudflare challenge page instead of 202, add a WAF custom rule that skips only the path `/api/v1/github/webhook` (POST), nothing broader.

### DB schema page

The worker keeps the read-only Docs page **`generated/db-schema`** ("Database schema (planktonic)") in step with the product repository's Prisma schema. The page holds the source commit, one mermaid ER diagram and a table per model and enum. Design: ADR 0029 and flow 32 in `docs/ARCHITECTURE.md`.

**The review draft is a separate page.** The lead's hand-written schema review lives as the ordinary team page `product/db-schema`: the lead creates it in Docs (**New page**, path `product/db-schema`) and pastes the draft. Its ` ```mermaid ` blocks render, and it has comments and versions like any team page. Nothing on the box is involved, and the generated page never touches it.

**Keys** (optional, in `/etc/ulbi-tracker/ulbi-tracker.env`; names and defaults only). Leave them all unset:

| Key | Default | Meaning |
|---|---|---|
| `DB_SCHEMA_REPO` | `ulbi-project-group-12/planktonic` | The repository (`owner/name`). **Empty turns the page off:** no job runs, Resync answers 409 `db_schema_off`, and the last page stays as it is. |
| `DB_SCHEMA_BRANCH` | empty | The branch to read. Empty means the repository's default branch. |
| `DB_SCHEMA_PATH` | `apps/api/prisma/schema` | The schema, a relative path: a `.prisma` file, or a folder of them (Prisma's multi-file schema: the `.prisma` files directly in it, in name order, at most 50). |

The stack checks them at start: a malformed repo, branch or path stops it with the setting's name. A changed key needs the new env in the worker (the env-edit line in "Worker and migrations"), and the next check then refetches.

**Token or anonymous.** The repository is public, so no token is needed: without `GITHUB_TOKEN` the worker reads it anonymously, with GitHub's quota of 60 requests an hour per IP. With the token it uses the token, which needs only the Contents and Metadata read the table above already lists. A check costs one request when the schema is unchanged (the newest commit of the file) and two when it changed (plus the file). The api never calls GitHub for the page.

**When it refreshes:**
- every night after 03:00 Moscow time, and on the first tick after a deploy;
- after a push to the configured branch that touches the file, or whose payload cannot tell (a forced push, a cut commit list). The org hook already delivers planktonic's pushes, so nothing is set up per repo. With a repo hook only, planktonic's pushes never arrive, and the page waits for the nightly check or a Resync;
- when the lead presses **Resync schema** on `/github`. It only asks the worker. A press while a check is pending changes nothing, and a press within 30 s of the last request gets "Resync was asked for less than 30 seconds ago" (429 `rate_limited`).

**Reading the status.** The `/github` Status card has a `DB schema page:` line:
- `checking for changes…` (a request is waiting for the worker)
- up to date, with the short commit, its time, the check time and **Open the page**
- the last check failed, with the reason
- off

The Scheduled jobs card lists `DB schema page` with each run.

**Run a check by hand** (the box shell from "Worker and migrations"):

```bash
$DC exec worker python -m src.cli db-schema-refresh    # updated | unchanged | failed: <code> (exit 1) | off (DB_SCHEMA_REPO is empty)
```

It prints the outcome or the code only, never the token, a URL or GitHub's text. `db-schema-refresh --file <path>` writes the page from a local file for development and UAT. **It is refused in production** (`ENVIRONMENT=production`). `db-schema-preview --file <path>` prints a page for a local file with no database and no network.

**Failure codes.** Every failure keeps the last good page and records one code. The job and the CLI log the code only.

| Code | Meaning | What to do |
|---|---|---|
| `schema_not_found` | No such repo, branch or file (a schema folder lands here too) | Check `DB_SCHEMA_REPO`, `DB_SCHEMA_BRANCH` and `DB_SCHEMA_PATH` against the repository; fix the env and recreate the worker. |
| `schema_too_large` | The file is over 512 KB | Nothing on the box; the page keeps its last version. Raise it with the product team if the schema really grew that large. |
| `schema_not_text` | Not a file, or not UTF-8 text | Check that the path names the `.prisma` file itself. |
| `github_rate_limited` | GitHub's quota is used up (anonymous: 60 an hour per IP) | The run is not retried (a retry inside the same hour would only spend more quota). The next push, a Resync after the hour or the nightly check tries again; set `GITHUB_TOKEN` if it repeats. |
| `github_token_rejected` | GitHub refused `GITHUB_TOKEN` (401) or refused access (403) | Rotate the token ("Optional `GITHUB_TOKEN`" above), or remove the line to read anonymously; anonymous and still 403: check the repository is still public. |
| `github_unavailable` | GitHub answered 5xx, timed out or could not be reached | Nothing; the next push, the nightly check or a Resync tries again. |
| `page_path_taken` | A team or repo page already sits at `generated/db-schema` | Should not happen (the root is reserved); look at the page in Docs and tell the maintainer. The generator never overwrites it. |
| `schema_page_too_long` | The file is under 512 KB, but the page generated from it is over 1,000,000 characters (long doc comments, many `&` and `<`) | Nothing on the box; the page keeps its last version. Tell the maintainer: the generator's output would need trimming. |
| `internal_error` | The check failed with no code of its own (a locked database, a bug in the generator) | Read the worker log's traceback for `db_schema_refresh`. The request is spent, so a push or a Resync asks again; tell the maintainer if it repeats. |

## Email

The tracker sends two kinds of mail, both through Resend from `noreply@tracker.planktonic.app` (before 2026-11-30 `noreply@ulbi.soadap.com`): sign-in links with a 6-digit code (**Sign in by email link** on the login page, which also replaces "forgot password") and email confirmations (after registering at `/group12` or changing your own address). The api never sends: it queues rows in `outbound_emails`, and the worker's outbox step sends them with no transaction open, retries with backoff, nulls the bodies afterwards and sends at most 95 a day (Resend's free tier is 100).

**A refused key or an unverified domain holds the mail, it does not lose it.** When Resend answers 401 or 403 (a missing, revoked or wrongly scoped key, or a sender domain whose DKIM has not verified yet) or `invalid_from_address`, the worker keeps the row and its body, does not count the attempt, tries again 5 minutes later and logs one `outbox: Resend refused the key or the sender domain (<code>)` WARNING per tick. Fix the key or the domain and the queue goes out on its own; rows whose link expires meanwhile are failed as `expired`. Expired mail is failed this way under every backend, `disabled` included, so the pending count on `/github` never just climbs. An outage, Resend's rate limit or the quota ends the tick after one row, so they do not burn the attempts of the rest of the queue.

**Keys in `/etc/ulbi-tracker/ulbi-tracker.env`** (names only; never print, paste or commit a value):

| Key | Default | What it does |
|---|---|---|
| `RESEND_API_KEY` | empty | Required for mail. Without it the backend resolves to `disabled`: password sign-in and registration still work, the login page hides the email-link option (`GET /api/v1/auth/options` says `email_login: false`), and confirmation mail waits in the outbox until a key is set. `remote-install.sh` then logs `WARNING: RESEND_API_KEY is not set …` and still deploys; it never writes or prints the key. |
| `EMAIL_FROM` | `Ulbi Tracker <noreply@tracker.planktonic.app>` | The sender. Leave it unset. |
| `EMAIL_BACKEND` | unset | Unset resolves to `resend` with a key and `disabled` without one. `disabled` turns mail off on purpose. Production refuses `console` (it would print live sign-in links into the worker log). |

**The key reaches the box piped, never echoed.** Prefer a **sending-only key restricted to the `tracker.planktonic.app` domain** over the lead's full-access key: mint it with the lead's key once the domain exists (below), and pipe the returned token straight into the env file. On the Mac (the lead's key file stays outside the repo, here `~/.ulbi/resend-api-key`; `printf` is a shell builtin, so the key never appears in a process list):

```bash
DOMAIN_ID=<the domain id recorded below>
curl -s -X POST https://api.resend.com/api-keys \
    -H @<(printf 'Authorization: Bearer %s\n' "$(tr -d '[:space:]' < ~/.ulbi/resend-api-key)") \
    -H 'Content-Type: application/json' \
    -d "{\"name\":\"ulbi-tracker-box\",\"permission\":\"sending_access\",\"domain_id\":\"$DOMAIN_ID\"}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"], end="")' \
  | ssh tracker-box "sudo -n bash -c $(printf %q 'set -e; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); : "${RELEASE:?release.env names no release; nothing was changed}"; f=/etc/ulbi-tracker/ulbi-tracker.env; t=$(cat); case "$t" in re_*) ;; *) echo "Not a Resend key"; exit 1;; esac; sed -i "/^RESEND_API_KEY=/d" "$f"; [ -z "$(tail -c 1 "$f")" ] || printf "\n" >> "$f"; printf "RESEND_API_KEY=%s\n" "$t" >> "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Key installed, services restarted"')"
```

If minting is not possible, pipe the file key the same way (`tr -d '[:space:]' < ~/.ulbi/resend-api-key | ssh …`, the same remote command) and note it here. After any change to these keys, the api (options, the outbox counts) and the worker (the sender) need the new env, and the ui must follow a recreated api (see "Worker and migrations"). Run it in the box shell, whose two lines export and check `RELEASE` first (see "`RELEASE` first, always"); the settings check before the recreate is the same as in "Telegram":

```bash
unset DC; export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
: "${RELEASE:?release.env names no release, stop}"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
$DC run --rm --no-deps -T migrate python -c "import src.core.config" && $DC up -d --no-build --force-recreate api worker && $DC restart ui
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
5. Record the setup here (ids and names only, never a key). Set up 2026-11-08: domain `ulbi.soadap.com`, id `d36d4c07-feeb-4578-be6c-82bcd284f04a`, region eu-west-1, open and click tracking off, verified. Records (Cloudflare, DNS-only): TXT `resend._domainkey.ulbi`, MX `send.ulbi` (priority 10, `feedback-smtp.eu-west-1.amazonses.com`), TXT `send.ulbi` (SPF), CNAME `rsend.ulbi`. No `_dmarc.ulbi`. This domain is the old sender: keep its records until nothing sends from it.
   **Set up 2026-11-30: domain `tracker.planktonic.app`** (the sender since the move), id `fdb60f00-be34-4687-aa8b-0b0846262399`, region eu-west-1, open and click tracking off. Records in the `planktonic.app` zone (DNS-only, written with dns.sh record mode and `--zone planktonic.app`): TXT `resend._domainkey.tracker`, MX `send.tracker` (priority 10), TXT `send.tracker` (SPF), CNAME `rsend.tracker`. The `planktonic.app` zone has no DMARC record at all (neither apex nor subdomain), so step 3's rule does not apply there; adding one is the Planktonic domain owner's decision. Box key: **the file key `~/.ulbi/resend-api-key`, which has full access** (minting a restricted key was not done). The lead should replace it with a sending-only key restricted to this domain: mint it in the Resend dashboard and pipe it with the recipe above.

**Checks after deploy:**

- `https://tracker.planktonic.app/group12` renders the registration form.
- `curl -s https://tracker.planktonic.app/api/v1/auth/options` shows `"registration": true` (it needs `GITHUB_TOKEN` and `GITHUB_ORG`), and `"email_login": true` once the key is set.
- The lead's `/github` page shows the Email line: off, console only, failures in the last 24 h, or on.
- Test mail goes only to the lead's own address (put it on the lead's account first). Check SPF and DKIM `pass` in the message headers.
- Create no teammate accounts and send nothing to teammates: they register themselves.

## Telegram

Telegram is an optional add-on channel ([ADR 0023](../docs/adr/0023-telegram-notifications.md)): linked teammates get a Telegram message for the bell notices that need them (assigned, mentioned, review requested, blocked on you, the Friday reminder), the lead posts the Friday team report to the team chat, and since Phase 10 teammates ask the bot short read-only questions in the team chat or their own linked chat ([ADR 0028](../docs/adr/0028-read-only-bot-queries.md), "Asking the bot" below). The bell stays the guaranteed channel. Only the worker talks to Telegram, by long polling (`getUpdates` once per tick, never a webhook) and `sendMessage`, from the droplet straight to `api.telegram.org`. The api never calls Telegram: it queues rows in `outbound_telegram` and builds the `t.me` links from the bot username the worker cached.

**The bot.** Production is **@ulbi12_bot** ("Ulbi Project Team 12 Bot"), created in BotFather by the lead, with groups allowed (`/setjoingroups` enabled). Keep **group privacy mode on** (BotFather `/setprivacy` → Enable, the default): the bot then sees only commands addressed to it, never the team's conversation, and every command the tracker needs works under it. If someone turns it off the worker logs `telegram: privacy mode is off for the bot`; turn it back on.

**The command menu is published by the worker** (Phase 10): after every successful `getMe` (at start and then daily) it calls `setMyCommands` for the `default` scope (private chats: the 15 query commands plus `stop` - Disconnect this chat) and for `all_group_chats` (the 15 query commands), with English descriptions from `api/src/core/bot_commands.py`. BotFather `/setcommands` is no longer needed, and anything set there is overwritten at the next start or daily refresh. `start` and `bindchat` stay off the menu: the Connect link and the team-chat modal give the exact commands. A failed publish logs `telegram: setMyCommands failed: <code>` (INFO) and is tried again at the next refresh; polling goes on. To check the menu: in a private chat with the bot, press the menu button (or type `/`); in the team chat, type `/`. Both list `t`, `who`, `me`, `week` and the rest. **For local runs create a separate dev bot** in BotFather and put its token only in your local `api/.env`. Never run anything with the production token on a laptop: a second poller makes `getUpdates` answer 409 and the two take each other's updates.

**The A11 probe (once, on the dev bot).** The team report is cut at `TELEGRAM_TEXT_BUDGET` (4000) UTF-16 units of visible text, on the assumption that Telegram's 4096 limit counts characters, not bytes (ADR 0023 follow-ups). Check it once with the dev bot, never the production one:

1. Put the dev bot's token in your local `api/.env` as `TELEGRAM_BOT_TOKEN=` and stop any local worker (it would take the updates the probe reads).
2. In Telegram, send the dev bot any message from your own account, so it has a chat with you.
3. From `api/`, run the probe. It sends three messages to that chat in HTML mode, the way the worker sends a team part, and prints only Telegram's answer for each (the token stays in the URL, and nothing prints a URL):
   ```bash
   .venv/bin/python - <<'EOF'
   import logging, httpx
   from src.core.config import settings as s
   logging.getLogger("httpx").setLevel(logging.WARNING)
   base = f"{s.TELEGRAM_API_BASE}/bot{s.TELEGRAM_BOT_TOKEN}"
   try:
       chat = httpx.post(f"{base}/getUpdates", json={"timeout": 0}).json()["result"][-1]["message"]["chat"]["id"]
       for name, text in [("4000 Cyrillic", "<b>Я</b>" + "Я" * 3999), ("4097 Cyrillic", "Я" * 4097), ("2049 emoji", "😀" * 2049)]:
           r = httpx.post(f"{base}/sendMessage", json={"chat_id": chat, "text": text, "parse_mode": "HTML"}).json()
           print(name, "->", "ok" if r.get("ok") else r.get("description"))
   except Exception as e:
       print("probe failed:", type(e).__name__)
   EOF
   ```
4. Read the answers. Expected: `4000 Cyrillic -> ok` and `4097 Cyrillic -> Bad Request: message is too long` (the limit counts characters of the visible text, not UTF-8 bytes, and not the `<b>` tags). `2049 emoji` is 4098 UTF-16 units but 2049 characters: `too long` means Telegram counts UTF-16 units (what the splitter assumes), `ok` means it counts code points (the budget is then merely cautious). Change nothing in either case. Only if `4000 Cyrillic` is refused set `TELEGRAM_TEXT_BUDGET` lower on the box (for example `2000`, then the key-change recipe below) and record it in ADR 0023.
5. Record the result in the phase's UAT notes, and remove the dev token from `api/.env` if you do not need it any more.

**The D-24 entity probe (once, on the dev bot).** Bot answers neutralise people-written text with `telegram_cards.safe` (`@` → the full-width `＠`, a `/` that starts a word → `／`), on the assumption that Telegram makes no mention or command entity of them ([ADR 0028](../docs/adr/0028-read-only-bot-queries.md) follow-ups). Check it once with the dev bot, **never the production one**, and only with the lead's yes:

1. Put the dev bot's token in your local `api/.env` as `TELEGRAM_BOT_TOKEN=` and stop any local worker.
2. In Telegram, send the dev bot any message from your own account.
3. From `api/`, run the probe. It sends two plain-text messages (no parse mode, like a bot answer) to that chat and prints only the `type` of each entity Telegram found (the token stays in the URL, and nothing prints a URL, the text or an id):
   ```bash
   .venv/bin/python - <<'EOF'
   import logging, httpx
   from src.core.config import settings as s
   from src.integrations.telegram_cards import safe
   logging.getLogger("httpx").setLevel(logging.WARNING)
   base = f"{s.TELEGRAM_API_BASE}/bot{s.TELEGRAM_BOT_TOKEN}"
   raw = "ask @ivan to run /stop"
   try:
       chat = httpx.post(f"{base}/getUpdates", json={"timeout": 0}).json()["result"][-1]["message"]["chat"]["id"]
       for name, text in [("safe", safe(raw)), ("raw", raw)]:
           r = httpx.post(f"{base}/sendMessage", json={"chat_id": chat, "text": text}).json()
           print(name, "->", sorted(e["type"] for e in r["result"].get("entities", [])) if r.get("ok") else "not ok")
   except Exception as e:
       print("probe failed:", type(e).__name__)
   EOF
   ```
4. Expected: `safe -> []` (no `mention`, no `bot_command`) and `raw -> ['bot_command', 'mention']`. If `safe` shows either type, do not deploy: the neutraliser needs its fallback (Plan 10-07).
5. Record the result in the phase's UAT notes and ADR 0028's follow-ups, and remove the dev token from `api/.env` if you do not need it any more.

**Keys in `/etc/ulbi-tracker/ulbi-tracker.env`** (names only; never print, paste or commit a value):

| Key | Default | What it does |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | empty | Turns Telegram on. Without it the worker makes no Telegram request (`telegram: off (no TELEGRAM_BOT_TOKEN)` in its log), Settings says "Telegram isn't set up on this server yet", the Post button is hidden, and `remote-install.sh` logs `WARNING: TELEGRAM_BOT_TOKEN is not set …` and still deploys; it never writes or prints the token. Compose gives this env file to migrate, the api and the worker alike, so all three containers hold the token: only the worker calls Telegram, the api only checks that the key is set. Treat `docker inspect` output of any of them as secret. |
| `TELEGRAM_API_BASE` | `https://api.telegram.org` | The test seam. **Never set it on the box:** production refuses to start with any other value (`TELEGRAM_API_BASE must be https://api.telegram.org when ENVIRONMENT=production`). |
| `TELEGRAM_QUIET_HOURS` | `22-09` | Whole hours in `TEAM_TZ` (Moscow) when DMs wait for the morning, written `start-end` (`22-08`, never `22:00-08:00`). An empty value (`TELEGRAM_QUIET_HOURS=`) turns the quiet hours **off**. The team report is never held. |
| `TELEGRAM_DM_MIN_INTERVAL_SECONDS` | `60` | At most one DM per chat in this window (1..3600); the rest join the next digest. |
| `TELEGRAM_DM_MAX_AGE` | 6 h | Bell notices older than this are not sent, and a queued DM that has been due for longer than this fails `expired` (so an outage, or turning Telegram back on, never floods anyone). Seconds or ISO 8601. |
| `TELEGRAM_SENDS_PER_TICK`, `TELEGRAM_STEP_DEADLINE_SECONDS`, `TELEGRAM_TEXT_BUDGET` | `10`, `15`, `4000` | Sends per tick (1..50), the Telegram step's time budget per tick (12..28 s: a send needs 10 s; with `OUTBOX_STEP_DEADLINE_SECONDS`, default 20 and at most 28, at most 40 s together, because the worker heartbeat goes stale after 60 s), and the message size in UTF-16 units (500..4096). Leave them unset. |

**A blank value means the default.** `KEY=` with nothing after it gives the default for every key above except two: `TELEGRAM_QUIET_HOURS=` turns the quiet hours off, and `TELEGRAM_BOT_TOKEN=` turns Telegram off. A **malformed** value (`TELEGRAM_QUIET_HOURS=22:00-08:00`, a budget of `5000`, a deadline of `30`) is still refused at start: migrate, the api and the worker exit and the site answers 502. The error names the setting, never its value. So check the env file before you recreate (below).

**The token reaches the box piped, never echoed.** The lead keeps the production token in `~/.ulbi/telegram-key` on the Mac (one line, mode 600, outside the repo). Pipe it into the env file the same way as the Resend key, so it is never on a command line, in a process list or in a terminal. The Mac side refuses a token file that is not mode 600 (`chmod 600 ~/.ulbi/telegram-key`); the remote side checks `RELEASE`, then the token's shape (digits, a colon, 30 or more of `A-Z a-z 0-9 _ -`: two tokens glued together during a rotation, or a value with `"`, `'`, `#` or `$` that Compose would strip or expand, is refused), replaces the line and recreates the api and the worker (the ui follows a recreated api, see "Worker and migrations"):

```bash
if [ "$(stat -f %Lp ~/.ulbi/telegram-key)" = 600 ]; then tr -d '[:space:]' < ~/.ulbi/telegram-key \
  | ssh tracker-box "sudo -n bash -c $(printf %q 'set -e; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); : "${RELEASE:?release.env names no release; nothing was changed}"; f=/etc/ulbi-tracker/ulbi-tracker.env; t=$(cat); printf %s "$t" | grep -Eqx "[0-9]{5,}:[A-Za-z0-9_-]{30,}" || { echo "Not a bot token"; exit 1; }; sed -i "/^TELEGRAM_BOT_TOKEN=/d" "$f"; [ -z "$(tail -c 1 "$f")" ] || printf "\n" >> "$f"; printf "TELEGRAM_BOT_TOKEN=%s\n" "$t" >> "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Token installed, services restarted"')"
else echo "First: chmod 600 ~/.ulbi/telegram-key"; fi
```

After any later change to the Telegram keys, recreate the same two services in the box shell. The first command loads the settings from the edited env file in a throwaway container while the running api and worker keep serving; only if they load does the recreate run (a refused value prints the setting's name and changes nothing):

```bash
unset DC; export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
: "${RELEASE:?release.env names no release, stop}"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
$DC run --rm --no-deps -T migrate python -c "import src.core.config" && $DC up -d --no-build --force-recreate api worker && $DC restart ui
```

**Checks after the token is in:**

- `$DC logs worker 2>&1 | grep "telegram: on"` finds the start line.
- **The token is in no log.** In the box shell, count the token's secret part (after the colon) in the worker, api and migrate logs, without ever printing it. The pattern goes from the env file into a root-only temp file (`mktemp` makes it 0600) and `grep -F -f` reads it from there, so the secret is never on a command line, in a process list or on the screen. Matching the secret part catches the whole token, the bare secret and any URL or path that carries it, with or without the `api.telegram.org` host. Run it in **bash** (the box's root shell): it reads docker's exit status through `PIPESTATUS`, which zsh spells differently, so under zsh a failed `logs` call would read as a pass:
  ```bash
  DCL="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
  k=$(mktemp); sed -n 's/^TELEGRAM_BOT_TOKEN=[^:]*://p' /etc/ulbi-tracker/ulbi-tracker.env | tail -n 1 | tr -d '\r"' > "$k"
  if [ "$(tr -d '\n' < "$k" | wc -c)" -ge 30 ]; then for c in worker api migrate; do if n=$($DCL logs --no-color "$c" 2>&1 | grep -cF -f "$k"; exit "${PIPESTATUS[0]}"); then printf '%s: %s\n' "$c" "$n"; else printf '%s: LOGS FAILED (not a pass)\n' "$c"; fi; done; else echo "no token in the env file"; fi; rm -f "$k"
  if n=$($DCL logs --no-color worker api 2>&1 | grep -c 'bot\[redacted\]'; exit "${PIPESTATUS[0]}"); then printf 'redacted: %s\n' "$n"; else printf 'redacted: LOGS FAILED (not a pass)\n'; fi
  ```
  `logs` needs no release, so the block does not read `release.env`, and each count comes from Docker's own exit status: when `docker compose logs` fails (a broken `current` symlink, the Docker daemon, a typo), the line says `LOGS FAILED (not a pass)` instead of counting the error text as `0`. Fix that first and run the check again. Every count must be `0`. A count above 0 on the first three lines means the token reached a log: rotate it (below) and find the code that logged it. A `redacted:` count above 0 means the `TokenRedactingFilter` backstop fired: some code logged a Bot API URL, the token itself was replaced by `[redacted]`, so no rotation is needed, but find and fix that log line. The logs cover what Docker keeps (3 files of 10 MB per container).
- The lead's `/github` Status card shows the Telegram line: "Telegram: on. N linked, team chat connected / not connected. …" (counts only). "Telegram: off …" means the token is missing; "N messages failed in the last 24 h" means look at the worker log.
- Settings → Telegram shows **Connect Telegram** (a minute after the first start the worker has cached the bot name; before that Connect answers "Telegram isn't ready yet").

**Link the lead's own Telegram first.** Settings → Telegram → **Connect Telegram** → **Open Telegram** → **Start** in the bot chat. The card turns to "Connected as @…" within a few seconds, and the bot replies "Connected to Ulbi Tracker as …". The link works once, for 30 minutes; after that the card offers **Get a new link**. Then send yourself one test message:

```bash
unset DC; export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
: "${RELEASE:?release.env names no release, stop}"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
$DC exec api python -m src.cli telegram-test --username <your username>
```

It queues one fixed DM through the real outbox (no bell notice). It refuses an unknown name (`not_found`), the GitHub account (`system_user`), a deactivated account (`account_deactivated`), an account that has not linked Telegram (`telegram_not_linked`) or has messages off (`telegram_dms_off`), and exits 1 while Telegram is off. It follows the normal DM rules (the quiet hours and at most one DM a minute), and the CLI says when it goes out:

- `Queued a Telegram test message for <u>. The worker sends it within a few seconds.`: due now.
- `… Quiet hours are on (22:00–09:00 Moscow time): the message waits until they end and goes out at 09:00.`: the send falls in the quiet hours: it is night in Moscow, or the one-a-minute interval after a message a moment ago pushed it past 22:00 (a test at 21:59:30 after a DM at 21:59). Nothing is wrong with the token or the link. Run it in the daytime if you need it now.
- `… At most one message a minute: it goes out at HH:MM.`: you had a DM in the last minute.

**Bind the team chat** (lead, once). Your own Telegram must be linked first (above); the bot checks that the bind comes from it.

**First check what «Еженедельные отчёты» is.** Open the chat's info page in Telegram: a group lists **members**, a channel lists **subscribers**. The bot binds a group, a supergroup or a forum topic, **never a channel**: Telegram's `startgroup` picker does not offer channels, and a command posted in a channel never reaches the bot (the worker does not take channel posts), so nothing happens anywhere, not even a log line. If it is a channel, bind its linked discussion group (the channel's settings → Discussion) or a separate group for the reports, and post there; posting to a channel itself is deferred ([ADR 0023](../docs/adr/0023-telegram-notifications.md) follow-ups). Record which it was (research A26).

On `/report/team` press **Connect team chat**; the modal holds a one-time token (30 minutes, single use) in two forms:

1. **Add the bot to a chat** (the `https://t.me/ulbi12_bot?startgroup=<token>` link): pick «Еженедельные отчёты»; Telegram adds the bot and posts `/start@ulbi12_bot <token>` there for you.
2. Or add the bot yourself and send the copied command **`/bindchat@ulbi12_bot <token>`** in the chat, or inside the forum topic the reports should go to.

Send it **as yourself, not as an anonymous admin**: an anonymous admin's message carries a placeholder sender, so the bind fails. The bot answers "This chat will receive the team's Friday report." and the modal closes. A failed bind answers nothing in the chat, by design (no oracle for whoever else is in the group). The worker logs one INFO line per refused bind instead, with a reason code and the chat type only (no id, token or text): `telegram: team-chat bind refused: <reason> (<chat type>)`. Look for it in the box shell with `$DC logs --since 15m worker 2>&1 | grep "bind refused"`:

| Reason | What happened | What to do |
|---|---|---|
| `not_a_group` | The command came from a chat that is neither a group nor a supergroup (a channel). Rare: the worker does not take channel posts, so most channel attempts leave no line at all. (In the bot's private chat `/bindchat` just gets the help text.) | Bind a group (see above). |
| `anonymous_sender` | Sent as an anonymous admin, or on behalf of a channel (`sender_chat`). | Turn off "Remain anonymous" for yourself, or send it from your own account. |
| `dead_token` | The token was used, expired (30 minutes), replaced by a newer one, or mistyped. | Press **Connect team chat** again for a new token. |
| `not_lead` | The token's issuer is no longer an active lead. | A current lead connects the chat. |
| `sender_mismatch` | Sent from a Telegram account other than the one linked to the lead who pressed **Connect team chat**. | Send it from the linked account, or link this one in Settings first. |

No line at all means the command never reached the bot: it was posted in a channel, addressed to another bot, or sent while the worker was down for more than a day (Telegram keeps updates for 24 hours). Press **Connect team chat** again for a new token. A group that Telegram upgrades to a supergroup keeps its binding. If the bot is removed from the chat, or the chat refuses a message (403, or "chat not found"), the Team chat line turns to "broken" until you bind again, and **Post** answers "Connect the team chat again first." (`team_chat_broken`). **Disconnect** on the Team chat line unbinds. Binding again (even the same chat) or disconnecting cancels the report messages still waiting (`chat_changed`), so a post never lands in a chat it was not confirmed for.

**Posting:** **Post to team chat** on `/report/team` (or the MCP tool `post_team_report`, which previews unless `confirm=true` and then needs the preview's `text_sha256` and `binding_gen`) shows the exact messages, and **Post** sends them, 3 s apart, one post at a time, in the order they were confirmed (a re-post waits behind a post already on its way). If a teammate submitted after the preview, Post is refused with "The report changed since the preview. Review it again." (`report_changed`) and the preview refreshes. If the team chat was connected again after the preview (another lead, or another tab), Post is refused with "The team chat changed since the preview. Review it again." (`team_chat_changed`) and the refreshed preview names the chat it would now go to. The same text twice for a week to the same chat is refused; only the lead ever posts. After a failed post, posting again resends only the messages that surely did not arrive; one that may already be in the chat (a timeout after it was sent) is named in the modal and never sent twice, so check the chat. When only such messages are missing, Post is refused as "may already be in" the chat; to post the whole report again, connect the team chat again first (a new binding is a new posting). Messages still waiting after 24 hours (Telegram off or down) are dropped (`expired`); post again if it still matters.

**Asking the bot** (Phase 10, [ADR 0028](../docs/adr/0028-read-only-bot-queries.md)). The bot answers 15 read-only commands with a short plain-text reply to the asking message: `/t UL-123` (a ticket card, up to 3 tickets), `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase 9`, `/roadmap`, `/tz`, `/find <text>` and `/help` (the list). In the team chat address the bot: **`/t@ulbi12_bot UL-123`**. With group privacy mode on, a bare `/t UL-123` reaches the bot only when it posted last; picking a command from the `/` menu adds the `@` for you. In a linked private chat the bare commands work.

- **Who gets answers:** in the bound team chat (not broken) anyone who writes as themselves (not a bot, not an anonymous admin, not on behalf of a channel), in the topic they asked in; in a private chat only someone whose Telegram is linked to an active account (an unlinked chat gets the fixed help text). In the team chat `/me` needs a linked Telegram ("Link Telegram in Settings to use /me.") and leaves out mentions and the report status; `/meetings` lists team meetings only, in Moscow time, never a call link. A private chat gets the asker's own meetings in their own zone.
- **Off-boarding:** the team chat answers anyone in it, whatever their tracker account says, so when you deactivate someone also remove them from the team chat in Telegram; until then they can still read `/who`, `/daily` (the Blocker lines), `/t` and the rest there. Deactivating the account only stops their private chat's answers and their DMs.
- **When it stays silent, by design:** another group or channel, a team chat whose binding is broken, a command for another bot, an anonymous admin or a channel post, plain text, and questions over the limits. Nothing in the chat says why, and none of these writes a log line, except the drop count below.
- **Limits** (in the worker's memory, reset by a restart): one answer per chat per tick, the team chat at most every 3 s and a private chat every 1 s, so a quick follow-up waits a tick or two instead of being lost; at most 15 questions a minute in the team chat, 6 per person and 10 per private chat; at most 5 waiting per chat, 20 in all, each for at most 60 s. Answers are read-only: nothing in the tracker changes, nobody is notified.
- **No new env key:** the bot queries use the existing `TELEGRAM_*` keys and `PUBLIC_UI_URL` for the links. Without `TELEGRAM_BOT_TOKEN` nothing answers.
- **Log lines** (never a text, an argument, an id or a name): `telegram: queries dropped by rate limit (N)` (INFO, at most once a minute: N questions got no answer, mostly over a limit (seen often means someone floods the chat); it also counts the questions of a batch that failed and an answer whose send was cut half-way), and `telegram: query <command> failed: <Class>` (WARNING: one question hit a bug and was answered "Something went wrong. Try again later."; report the command and the class). `telegram: queries failed: <Class>` means a whole batch could not be answered (its questions are counted in the drop line); the next questions are tried again. A question the tick ran out of time for is not lost: it waits and is answered a tick later.

**PR digest** (Phase 12, [ADR 0030](../docs/adr/0030-pr-digest-publications.md)). Every active lead with a linked Telegram and DMs on gets a private DM from the bot, at most once a Moscow hour and only when something is new:

- **What it lists:** `PR digest · N new · M waiting for review`, then **New** (PRs GitHub opened since the lead's last digest that are still open, tagged `draft` or `waiting for review`; a PR already merged or closed when the digest is built is never listed, and an hour with only such PRs sends nothing) and **Waiting for review** (open, ready PRs nobody approved or asked changes on, oldest first; only PRs the store saw from their start, so a PR opened before the deploy or first found by the nightly discovery is never listed, since it may have been approved where the store never heard of it, and a PR GitHub has not touched for 30 days drops off as most likely closed), each row `repo#n title — author (age)` linking to the PR on github.com. The lead's own PRs and bot PRs (Dependabot, Renovate) are left out. At most 10 rows a section, then `…and N more`. Members get nothing.
- **When:** the worker's `pr_digest` job runs once an hour. It sends nothing when nothing changed since the last digest, so the same list never comes twice. Inside the quiet hours (`TELEGRAM_QUIET_HOURS`, `22-09` Moscow) it waits: the 09:00 run sends one digest covering the night. It shares the one-a-minute DM interval with the lead's bell DMs. A digest that could not be sent within 55 minutes is dropped and its PRs come back in the next one. A PR that leaves Waiting (approved, back to draft) and comes back sends a new digest.
- **Nothing at deploy:** the first run subscribes each lead and remembers the PRs as they are, so a deploy sends nothing. The first digest comes after the first new PR (or the first PR that starts waiting for review). The PR store starts empty at deploy and fills from new deliveries and the nightly reconcile; there is no backfill.
- **Every repo needs the org hook:** the store holds the PRs GitHub delivers, so with the org hook (above, "GitHub") it covers every repo of the org; with a repo hook only that repo's PRs.
- **No backlog:** while a lead is unlinked or has DMs off (or Telegram is off), their digest state moves on without a message, so linking again sends nothing old. A lead who is demoted or deactivated never gets a digest after that, even one already queued; promoted again, they start fresh.
- **How to check it:** `/github` → **Scheduled jobs** → `PR digest` shows the last hourly run (`h:2026-11-25T10 · <time>`) or `Turned off in the server settings.`; the **Telegram** line's counts (`pending`, `sent_24h`, `failed_24h`) include the digest messages. The worker logs one line a run with counts only, never a title, login, repo, PR number or id: `pr digest: queued N, nothing new N, held N, not deliverable N, disabled N, errors N` (INFO when something was queued, a subscription turned off or one raised, else DEBUG). `pr digest: subscription skipped: <Class>` (WARNING) means one lead's digest hit a bug and was skipped for that hour while the others went on; report the class. `pr digest: subscription state unreadable, re-baselined` (WARNING) means a lead's stored digest state was of the wrong shape and started again from the PRs as they are (nothing old is sent).
- **Turn it off** (`PR_DIGEST_ENABLED`, default true; there is no interval setting): from the Mac, in one self-contained command that checks `RELEASE` before it touches the env file:
  ```bash
  ssh tracker-box "sudo -n bash -c $(printf %q 'set -e; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); : "${RELEASE:?release.env names no release; nothing was changed}"; f=/etc/ulbi-tracker/ulbi-tracker.env; sed -i "/^PR_DIGEST_ENABLED=/d" "$f"; [ -z "$(tail -c 1 "$f")" ] || printf "\n" >> "$f"; printf "PR_DIGEST_ENABLED=false\n" >> "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "PR digest off, services restarted"')"
  ```
  The job is then skipped (the api recreate makes `/github` say so). A digest already queued still goes out within its 55 minutes. To turn it back on, run the same command with only the `sed -i "/^PR_DIGEST_ENABLED=/d" "$f"` step (no `printf`), which deletes the line so the default applies; the leads' state is kept, so the next digest lists only what is new.
- **No channel yet:** the digest goes only to leads' DMs. Posting it to the team chat or a Telegram channel needs a bind flow and a privacy rule for private repos that do not exist yet (ADR 0030 follow-ups); there is nothing to configure for it.

**What an operator sees when something is wrong:**

- `telegram: getUpdates conflict (another poller or a webhook)` (a WARNING at most hourly): a **second poller** uses the token, such as a laptop on the production token or a second worker. Stop it. A webhook someone set is cleared by the worker on start and after every 409.
- `telegram: getMe refused the bot token (http_401)` and `telegram: bot token rejected (http_401); DMs wait 5 minutes`: the token was revoked or mistyped. Messages are held (bodies kept, no attempt spent) until a good token is installed. The hold does not stop the clock: when sending resumes, a DM that has been due for longer than `TELEGRAM_DM_MAX_AGE` (6 h) fails `expired`, and so does a team-report part due for longer than 24 h, with the rest of its posting (as under **Off** below).
- `telegram: throttled (http_429); the outbox waits N s`: Telegram's rate limit; the outbox resumes on its own.
- `telegram: DM to user N refused (http_403): the user is unlinked` (or `(chat_not_found)`): that person blocked the bot or their chat is gone; they connect again from Settings.
- `telegram: N team report parts failed: <code>` (INFO): waiting report messages were cancelled because the team chat was rebound or disconnected (`chat_changed`), the bot was removed (`bot_removed`) or the chat refused a part (`http_403`, `chat_not_found`). Post again once the chat is bound.
- `telegram: team report part K/N not sent: <code> (<outcome>)`: one report message failed. `unknown_outcome` means it may be in the chat (it is never resent); `too_many_migrations` means Telegram kept moving the group (bind it again).
- `telegram: step deadline reached; messages wait for the next tick` (INFO): the Telegram step used its time budget; the rest goes out on the next tick (5 s later). Seen on every tick means a slow Telegram or too large `TELEGRAM_SENDS_PER_TICK`.
- `telegram: update <id> skipped: <Class>` or `telegram: notice <id> not fanned out: <Class>` (WARNING): one Telegram update or one bell notice could not be applied and was skipped (a bug); the others went on. The bell notice itself is unchanged.
- `telegram: sendMessage raised <Class>` (WARNING): the send crashed in the client; the message counts as `ambiguous` and is retried once.
- `telegram: DM to user <id> not rendered: <Class>` (WARNING): the worker could not build that user's message; their queued notices fail `render` (nothing was sent, the bell still has them) and the other chats go on. A bug to report with the class name; no body is logged.
- `telegram: team-chat bind refused: <reason> (<chat type>)` (INFO): a team-chat bind was refused; the table under "Bind the team chat" says why and what to do.
- `telegram <poll|fanout|send> failed: <ExceptionClass>`: a Telegram step failed and was skipped; the rest of the worker carried on.

**Turn it off or rotate the token.**

- **Off:** from the Mac, in one self-contained command that checks `RELEASE` before it touches the env file:
  ```bash
  ssh tracker-box "sudo -n bash -c $(printf %q 'set -e; export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); : "${RELEASE:?release.env names no release; nothing was changed}"; f=/etc/ulbi-tracker/ulbi-tracker.env; sed -i "/^TELEGRAM_BOT_TOKEN=/d" "$f"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file $f"; $DC up -d --no-build --force-recreate api worker && $DC restart ui && echo "Telegram off, services restarted"')"
  ```
  Bindings are kept and new bell notices are not queued for Telegram (the fan-out moves its watermark past them). Messages that were already queued stay in the outbox, and on the way back nothing old goes out: at claim, a DM that has been due for longer than `TELEGRAM_DM_MAX_AGE` (6 h) fails `expired`, and a team-report part due for longer than 24 h fails `expired` with the rest of its posting (press **Post to team chat** again if it still matters). A DM held for the night is due at 09:00, so the night hold never expires it. So after a break of more than a day, turning Telegram on sends nothing that was queued before; after a short one, the queued messages go out as usual.
- **Rotate:** BotFather `/revoke` for @ulbi12_bot gives a new token and kills the old one at once. Put the new one in `~/.ulbi/telegram-key` (mode 600) and run the pipe recipe above. Links and the team chat survive, and queued messages wait (401 hold) until the new token is in. The hold does not stop the clock: when sending resumes, a DM that has been due for longer than `TELEGRAM_DM_MAX_AGE` (6 h) fails `expired`, and so does a team-report part due for longer than 24 h, with the rest of its posting (as under **Off** above); press **Post to team chat** again if the report still matters.

**Russia:** Telegram works for the team (the lead checked). The bot's traffic goes from the droplet to Telegram, not through Cloudflare, so the throttling in "Russia" below does not apply to it; `t.me` links open in the Telegram app. If Telegram fails for someone, the bell still has every notice.

## Rollback and removal

- **Previous release** (`<older>` is a directory under `/opt/ulbi-tracker/releases`):
  ```bash
  OLD=<older>
  : "${OLD:?set OLD to an older release}" && docker stop ulbi-tracker-worker-1   # first: the newer worker must not keep running its code on the old release
  cd "/opt/ulbi-tracker/releases/$OLD" \
    && RELEASE="${OLD:?set OLD to an older release}" docker compose -p ulbi-tracker -f deploy/compose.yml \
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
- Take the site off the edge: delete the `TRACKER_*` lines and `tracker` from `EDGE_STACKS` in `/opt/app/edge/.env`, then `cd /opt/app/edge && docker compose -f compose.edge.yml up -d` (a few seconds without the Planktonic stacks too).
- The old droplet (until it is retired): `flock /run/lock/edge-reload.lock sh -c 'rm -f /srv/edge/caddy/sites/ulbi.caddy && docker exec edge caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile'` there (never restart that shared edge).

## Box contract

- The tracker owns `/opt/ulbi-tracker`, `/etc/ulbi-tracker`, `/var/lib/ulbi-tracker`, `/etc/cron.d/ulbi-tracker-backup`, the compose project `ulbi-tracker` and the `ulbi-tracker-*` images. Nothing else.
- On the edge, only the tracker's three lines in `/opt/app/edge/.env`; the edge is reached only through our own alias `tracker-web`. Never change the edge's code, `compose.edge.yml` or another stack (`/opt/app/staging`, `/opt/app/prod`), and never publish a port.
- Change nothing host-wide (no ufw, sshd, Docker daemon, prune). The firewall, fail2ban and the Cloudflare-only filter belong to the box setup (`docs/server-setup.md` in the Planktonic repo).
- The old droplet, until it is retired: only ulbi-tracker files there, never restart its shared edge.

## ⚠ Russia

Most of the team is in Russia. Since mid-2025 Russian ISPs have throttled Cloudflare-proxied sites: connections stall after about 16 KB. The tracker stays behind the Cloudflare proxy on the new box, so the path from Russia (Russia → Cloudflare) is the same as before. Check from a team member's home connection after every change of host:
1. Does the UI load?
2. Does an attachment upload work?
3. Does an MCP client stay connected?

Fallback: put the tracker on a Russian VPS, or a Russian reverse proxy, with DNS-only and Let's Encrypt. This box's 80 and 443 only accept Cloudflare, so that fallback can't run here.
