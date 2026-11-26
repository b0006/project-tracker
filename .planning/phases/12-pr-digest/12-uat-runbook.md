# Phase 12 UAT runbook: the PR digest

The end-of-phase checks of Phase 12 (PRD-05, D-11, D-18). The rules themselves are covered by the
api suite and by the scripted smoke below, both on the fake Bot API. What is left for a person is
the `/github` Scheduled jobs row in a browser and, **only with the lead's yes**, one real digest
DM from the lead's own dev bot. The verifier copies the two checks below into `12-UAT.md` (same
numbering) and records the results there.

## Runbook

Everything here runs on your own machine against throwaway data. It never touches production, the
live API, GitHub or your usual dev database. Nothing here needs a token value: the commands only
name keys. **Never put the production bot token (`@ulbi12_bot`) on a laptop**: a second poller makes
`getUpdates` answer 409 and the two take each other's updates (`deploy/README.md` "Telegram").

### The scripted smoke (no network)

```bash
bash .planning/phases/12-pr-digest/12-uat-smoke.sh   # last line: uat smoke: ok
```

What it does, in a `mktemp -d` folder that a trap removes:

1. Migrates a fresh SQLite file with the real migrations (`alembic upgrade head`).
2. Creates `uat-lead` (lead) and `uat-member` (member) with the CLI (the one-time passwords are
   discarded), gives the lead a bound GitHub id no fixture author has, and links both to fake
   chats with `sqlite3`.
3. Runs `12-uat-smoke.py`, which drives the real worker tick (`loop.tick`) with a `TelegramClient`
   on the in-process fake Bot API, under a travelled clock one day or more ahead (never a Friday
   or a weekend in team time, so the Friday report job stays out of it). Quiet hours are off for
   the run. Steps:
   - the baseline tick subscribes the lead (not the member) and queues nothing;
   - PR 1, a stored `pull_request` delivery of an org repo naming no ticket, is drained into
     `github_pull_requests` only (no `ticket_git_links` row);
   - the next hour queues one digest and the tick after it sends exactly one message to the
     lead, with the `https://github.com/<org repo>/pull/<n>` link, and none to the member;
   - the hour after sends nothing;
   - PR 2 arrives; the next hour sends exactly one more, PR 2 under **New** and PR 1 under
     **Waiting for review**.
4. Checks the rows in SQLite: two `github_pull_requests`, one `telegram_subscriptions` (the
   lead's), two `outbound_telegram` rows with topic `pr_digest` and status `sent`, no
   `ticket_git_links`.

On a mismatch the driver prints `uat smoke: FAIL: <step>` and the script exits non-zero.
`GITHUB_TOKEN`, `RESEND_API_KEY` and `DB_SCHEMA_REPO` are set empty, so no job reaches GitHub or
Resend; the bot token is the test suite's fake one.

### A local stack for check 1

Run this in each of the three terminals before starting anything (from the repo root):

```bash
export UAT_DIR="$HOME/ulbi-uat-12"         # any folder outside the repo; delete it after the UAT
mkdir -p "$UAT_DIR"
export DATABASE_URL="sqlite+aiosqlite:///$UAT_DIR/uat.db"
export ATTACHMENTS_DIR="$UAT_DIR/attachments"
export WORKER_HEARTBEAT_PATH="$UAT_DIR/worker.heartbeat"
export ENVIRONMENT=development
export GITHUB_TOKEN= TELEGRAM_BOT_TOKEN= RESEND_API_KEY=   # empty: no GitHub token, no bot, no mail
export DB_SCHEMA_REPO=                     # empty: the worker never reads GitHub
```

`JWT_SECRET` comes from your usual dev `.env` (README "Quick start"). Then:

```bash
(cd api && .venv/bin/alembic upgrade head)
(cd api && .venv/bin/python -m src.cli create-user --username uat-lead --name "UAT Lead" --role lead)
(cd api && .venv/bin/uvicorn src.main:app --reload --port 8100)     # terminal 1
(cd api && .venv/bin/python -m src.worker)                          # terminal 2
npm --prefix ui run dev                                           # terminal 3: http://localhost:5173
```

Sign in at `http://localhost:5173/login` as `uat-lead` with the printed one-time password and set
your own password on the forced-change screen.

### The real mode (check 2, only with the lead's yes)

Preconditions, all done by the lead:

1. The lead said yes to this check (plan 12-07 Task 2, `dev-bot-now`).
2. A **dev bot** exists in @BotFather (privacy mode on; the same one as Phase 10's pending 10-07
   check, never `@ulbi12_bot`), and its token is in the local `api/.env` as `TELEGRAM_BOT_TOKEN`
   (the lead puts it there; the agent never reads the file).
3. No other local worker is running (stop terminal 2 above if it is).
4. The phone is at hand, with Telegram open.

```bash
PR_DIGEST_REAL_YES=yes bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real
```

Without `PR_DIGEST_REAL_YES=yes` the script refuses (exit 2) before anything runs. With it, on a
fresh throwaway database: it checks with `getMe` that the bot is not the production bot (and stops
if it is), prints one deep link to your terminal (open it on the phone and press **Start**), waits
up to 3 minutes for the bind, runs `pr_digest_service.run` once as the baseline, stores two PRs (one
with the hostile title `Fix <script> & "x" 'y'`, one plain), runs it again and lets the worker's
real send step deliver the one digest (up to 90 seconds). The hourly job is off for the run
(`PR_DIGEST_ENABLED=false`) and so are the quiet hours, so it works at any hour. It prints statuses
only, ending with the row's status (`sent`) and `uat smoke: ok`.

## Human checks

### 1. The `/github` Scheduled jobs row (desktop, 320 px, on and off)

On the local stack, as `uat-lead`, open `http://localhost:5173/github`.

- **Desktop:** the Scheduled jobs card lists **PR digest** right after **Meeting notices**, with
  the schedule text "hourly outside the quiet hours: new PRs and PRs waiting for review, to leads on
  Telegram".
- **320 px** (browser dev tools, responsive mode, width 320): the row wraps; the page does not
  scroll sideways.
- **Turned off:** stop the api and the worker, `export PR_DIGEST_ENABLED=false` in both terminals,
  start them again and reload `/github`. The PR digest row shows the **Off** tag and "Turned off in
  the server settings.". Unset the key and restart to turn it back on.

Expected: all three as described. Record pass or what was off in `12-UAT.md`.

### 2. The real dev-bot DM (only with the lead's yes)

Run the real mode above. In the private chat with the dev bot, read the one digest it sent.

Expected:

- One message, nothing else in the next minutes (apart from the bot's reply to **Start**).
- A bold header `PR digest · 2 new · 2 waiting for review`.
- A bold **New** section with two rows, each starting with a tappable `repo#number` that opens a
  `https://github.com/<org>/<repo>/pull/<n>` URL (the sandbox repo does not exist, so GitHub may
  show 404: the URL is what is checked), then the title, ` — `, the author and the age.
- The hostile title shows as plain text: `Fix <script> & "x" 'y'`, no formatting, no tag.
- No link preview card under the message.

Record in ADR 0030's Follow-ups one dated line: passed, failed (with what was off) or pending
(skipped by the lead), with no token, chat id, Telegram id or name. If the DM looked wrong, the fix
is a new task in 12-04's area (the renderer), then this check runs again.
