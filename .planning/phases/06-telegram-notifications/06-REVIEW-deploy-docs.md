---
phase: 06-telegram-notifications
lane: deploy-docs
reviewed: 2026-11-09T12:00:00Z
depth: standard
diff_base: 840f6a0
files_reviewed: 20
files_reviewed_list:
  - deploy/scripts/remote-install.sh
  - deploy/README.md
  - .env.example
  - ui/nginx.conf
  - CLAUDE.md
  - CHANGELOG.md
  - docs/ARCHITECTURE.md
  - docs/adr/0022-telegram-notifications.md
  - docs/adr/README.md
  - _docs/MCP-SETUP.md
  - _docs/MIGRATIONS.md
  - ui/src/shared/lib/docAnchor.cases.json
  - api/src/tests/test_deploy_worker.py
  - api/src/tests/test_compose_worker.py
  - api/src/tests/test_nginx_csp.py
  - api/src/tests/test_telegram_secrets.py
  - api/src/tests/test_cli.py
  - api/src/tests/test_layering.py
  - api/src/tests/test_user_contacts.py
  - api/src/tests/test_worker_loop.py
findings:
  critical: 0
  high: 1
  warning: 10
  info: 9
  total: 20
  necessity: 1
status: issues_found
---

# Phase 6: Code Review Report (lane deploy-docs)

**Reviewed:** 2026-11-09
**Depth:** standard (doc claims checked against `api/src`, `deploy/compose.yml`, and `main`)
**Files Reviewed:** 20
**Status:** issues_found

## Summary

The token recipe keeps the token out of argv, shell history, and the terminal. The value travels over stdin, `printf` is a builtin, and the remote side prints only fixed strings. GNU `sed -i` keeps the env file at root 0600. The warn-only check in `remote-install.sh` is clean: no `set -x`, no trap, and no `log` line touches `tg_value`. I also checked that a pydantic `Settings` failure does not echo the token. `hide_input_in_errors=True` holds: I ran a production `Settings()` with a fake token and a refused `TELEGRAM_API_BASE`, and the error names only the setting.

The CSP change is correct and pinned by `test_nginx_csp.py`. Most doc claims I spot-checked match the code: tick order, sub-steps, `FANOUT_BATCH` 200, lease 60 s, digest 10 lines, `TEAM_PART_GAP` 3 s, 10 tokens/hour, 6-day offset reset, the log strings the runbook quotes, the codes, the settings defaults, the dedupe keys, the quiet-hours semantics, and 30 tools in `test_mcp.py`. The Russian MCP guide is accurate (10+6+4+2+2+4+2 = 30, and the field names match the tool).

The problems are in the operational edges:
- **The 5.1 outage class (image falls back to `:latest`) is still reachable.** The GitHub-token pipe recipe has no `RELEASE` export (HI-01). The Telegram recipe exports `RELEASE` but never checks that it is non-empty (WR-01). No test guards the runbook recipes.
- **Several runbook claims are false or incomplete:**
  - "Off" says nothing old is sent on re-enable, but pending rows are sent at any age (WR-03).
  - The leak-check grep can both miss a real leak and raise a false alarm (WR-04).
  - The team-chat bind does not cover the case where «Еженедельные отчёты» is a channel, which is what PROJECT.md calls it (WR-07).
- **Setup mistakes can take the whole tracker down.** A malformed or empty Telegram tuning key stops api, worker and migrate (WR-05).
- **`main` has already taken migration 0016, ADR 0022 and the MCP cap/count**, so this branch's docs will be wrong after the merge in more than numbering (WR-08).

## High Issues

### HI-01: The GitHub token pipe recipe recreates api and worker without exporting RELEASE (the 5.1 outage recipe)

**File:** `deploy/README.md:148` (the cause is `deploy/compose.yml:17`, `image: ulbi-tracker-api:${RELEASE:-latest}`)
**Issue:** The remote half of the `pbpaste | … | ssh …` GitHub-token recipe builds its own `DC=` and runs `$DC up -d --no-build --force-recreate api worker` with no `export RELEASE=…`. Compose then resolves `ulbi-tracker-api:latest`. `remote-install.sh:302` deliberately keeps `:latest` images (`grep -v -E ":($REL|latest)$"`), so an old image is present and gets started. This is the exact recipe shape behind the 5.1 incident, and the Resend and Telegram recipes were fixed for it in this phase. This one was not, and it sits in a file this phase edited. Nothing tests the runbook recipes: `test_deploy_worker.py` asserts `RELEASE` only for `remote-install.sh` and the rollback recipe.
**Failure scenario:** The GitHub PAT expires (it is fine-grained, so it has an expiry). The lead follows "To install or rotate the token…" and runs the recipe. `migrate` from the old `:latest` image cannot find revision 0016 and exits non-zero. api and worker stay down, and every `/api` request gets a 502 until someone notices and exports `RELEASE` by hand.
**Fix:** Add the export, and make compose refuse an unset tag so the whole class goes away:
```bash
# README.md:148, remote half, after the printf:
export RELEASE=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); [ -n "$RELEASE" ] || { echo "release.env names no RELEASE"; exit 1; };
```
```yaml
# deploy/compose.yml (api-base and ui): no silent fallback
image: ulbi-tracker-api:${RELEASE:?export RELEASE from /etc/ulbi-tracker/release.env}
```
Add a test that every fenced `bash` block in `deploy/README.md` containing `$DC up` either defines `RELEASE` in the same block or is one of the blocks documented as running after the "two lines" of "Worker and migrations". If you add the `:?` guard, check that local dev and `deploy.sh` always pass `RELEASE` (they do: `remote-install.sh:169,199,232,242`).

## Warnings

### WR-01: The Telegram recipe edits the env file, then exports a RELEASE it never checks

**File:** `deploy/README.md:240` (also `:180`, the Resend recipe)
**Issue:** `set -e` does not catch a failed command substitution inside `export RELEASE=$(sed …)`, because the exit status is that of `export`, which is 0. If `release.env` is missing, unreadable, or lacks the key, `RELEASE` is empty and compose falls back to `:latest`, as in HI-01. The env file has already been rewritten by then. The follow-up bare recipes (`:246-248`, and the "Off" bullet at `:283`) only say "with RELEASE exported first". They depend on the reader having run the two lines at `:60-61` in the same ssh session.
**Failure scenario:** `release.env` was hand-edited or lost (for example after a restore from a backup that does not cover `/etc/ulbi-tracker/release.env`). The lead installs the token, the api and worker come up on the old `:latest` image, migrate fails, and the tracker is down.
**Fix:** Resolve and check `RELEASE` before touching the file, and put the "Off" recipe in the same self-contained ssh form:
```bash
… | ssh root@164.90.135.230 'set -e; R=$(sed -n "s/^RELEASE=//p" /etc/ulbi-tracker/release.env); [ -n "$R" ] || { echo "no RELEASE"; exit 1; }; export RELEASE=$R; f=…; t=$(cat); case …; …'
```
The `${RELEASE:?}` compose guard from HI-01 also covers this.

### WR-02: The pipe recipes can glue the token onto the previous line

**File:** `deploy/README.md:240` (same pattern at `:148`, `:180`)
**Issue:** `printf "TELEGRAM_BOT_TOKEN=%s\n" "$t" >> "$f"` appends without checking that the file ends with a newline. `remote-install.sh:55-58` has exactly that guard ("never glue a new key onto a last line that has no newline"), but the recipes do not. GNU `sed -i` keeps a missing final newline as it is.
**Failure scenario:** The lead adds `GITHUB_HOOK_ID=708979257` by hand with an editor that does not insert a final newline (VS Code's default). The next token install writes `GITHUB_HOOK_ID=708979257TELEGRAM_BOT_TOKEN=123:…`. The `GITHUB_HOOK_ID` validator (`config.py:236-241`) refuses it, so migrate, api and worker all fail to start. Telegram also stays off. The token now sits in the wrong key, and anyone who greps or pastes that line to debug the outage exposes it.
**Fix:** Add the same guard before each append:
```bash
[ -z "$(tail -c 1 "$f")" ] || printf "\n" >> "$f"; printf "TELEGRAM_BOT_TOKEN=%s\n" "$t" >> "$f";
```

### WR-03: "Off … turning it on again sends nothing old" is false

**File:** `deploy/README.md:283`. The evidence is in `api/src/services/telegram_outbox_service.py:17-18` and `:328-379`, and in `api/src/worker/telegram.py:183-195`.
**Issue:** Without a token, only the fan-out runs. It moves the watermark, so new notices are not queued. But `outbound_telegram` rows that were already `pending` stay `pending`, and nothing ages them out. `TELEGRAM_DM_MAX_AGE` is "checked here only", at fan-out. `claim_next_dm` selects every `pending` row with `not_before <= now`, whatever its `created_at`. Pending team-report parts behave the same way: `claim_next_team_part` needs only a bound, unbroken chat. Prune keeps `pending` rows forever (`test_worker_loop.py`, the new prune test).
**Failure scenario:** At 23:30 the lead removes the token while the night's DMs are held for 09:00. Two weeks later they turn Telegram on again. On the first tick every linked teammate gets a digest of two-week-old "assigned to you" notices. If a team post was queued during a 429 or 401 hold when Telegram was turned off, the old Friday report is posted to the team chat. That contradicts the runbook sentence and ADR 0022's "an outage never floods anyone".
**Fix:** Either make "Off" skip the queue, or fix the doc. In code, the cleanest fix is an age check at claim time:
```python
# claim_next_dm: before claiming, skip rows older than the cap (and the same for team parts)
stale = now - settings.TELEGRAM_DM_MAX_AGE - timedelta(hours=12)  # keep the night hold
await db.execute(update(OutboundTelegram).where(_due_dm(now) & (OutboundTelegram.created_at < stale))
                 .values(status="skipped", body_html=None, last_error="stale"))
```
Alternatively, add a one-line SQL step to the "Off" recipe that marks `pending` rows `skipped` (run it through `$DC run --rm --no-deps migrate python -c …`, not a raw `sqlite3` on the live DB). At the very least, reword `:283` to say pending messages are still sent when Telegram is turned back on.

### WR-04: The "token never logged" check can miss a real leak and can raise a false alarm

**File:** `deploy/README.md:252`
**Issue:** `grep -c "api.telegram.org/bot"` checks the wrong thing:
- **It can miss a real leak.** The token can reach a log without the host prefix, for example a `repr` of a path `bot123:AA…`, the bare secret, or an exception text naming `/bot…/sendMessage` relative to `base_url`. The grep counts none of those.
- **It can raise a false alarm.** When the backstop works, `TokenRedactingFilter` writes `https://api.telegram.org/bot[redacted]/…`, which still matches. The runbook then says "rotate the token" although nothing leaked.
- **It checks only the worker.** The api and migrate containers get the token too, through the shared `env_file` (`compose.yml:18`).
**Failure scenario:** A future change logs `str(exc)` for an `httpx.InvalidURL`. The message carries `bot<id>:<secret>` without the host, so the check prints `0` while the token sits in the worker's json-file logs.
**Fix:** Grep for the secret itself, on the box, without printing it:
```bash
s=$(sed -n 's/^TELEGRAM_BOT_TOKEN=.*://p' /etc/ulbi-tracker/ulbi-tracker.env | tail -n 1); [ -n "$s" ] || { echo "no token"; exit 1; }
for c in worker api; do printf '%s: ' "$c"; $DC logs "$c" 2>&1 | grep -cF -- "$s"; done; unset s   # each must print 0
```
Separately, report `bot[redacted]` hits as "the backstop fired: find the code that logs a URL", not as "rotate".

### WR-05: An empty or malformed Telegram tuning key stops the whole tracker (TG-04 in practice)

**Files:** `.env.example:100-112`, `deploy/README.md:244-248`, `api/src/core/config.py:206-220,312-316`
**Issue:** `.env.example` lists every tuning key as a commented, empty `# KEY=` line. I checked what happens if one is uncommented as written, in production: `TELEGRAM_API_BASE=` fails the production guard, and `TELEGRAM_DM_MAX_AGE=` and `TELEGRAM_SENDS_PER_TICK=` fail parsing. Only `TELEGRAM_QUIET_HOURS=` is accepted. `EMAIL_BACKEND` has a blank-is-unset validator (`config.py:222-228`); the Telegram keys do not. Malformed values are refused by design, and `test_settings_guard.py` pins that: `22:00-09:00`, a budget of `5000`, `0`. The runbook's "after any later change to the Telegram keys, recreate…" has no pre-check, so the recreate swaps a healthy api for one that cannot start.
**Failure scenario:** The lead wants quiet hours to end at 08:00 and writes `TELEGRAM_QUIET_HOURS=22:00-08:00`. After the recreate, migrate, api and worker all exit on the validation error and the site returns 502. An optional add-on setting took the tracker down. `remote-install.sh` would have caught it, because its separate migrate step runs while the old release keeps serving, but the hot-recreate recipe does not.
**Fix:**
1. Treat blank as unset for every optional Telegram key (a `mode="before"` validator that returns the default for `""`).
2. In the runbook, validate before recreating:
```bash
$DC run --rm --no-deps -T migrate python -c "import src.core.config" && $DC up -d --no-build --force-recreate api worker && $DC restart ui
```
3. Optionally, have `remote-install.sh` run the same import in its preflight.

### WR-06: The internet-facing api holds the bot token although it needs only a boolean; `.env.example` says "worker only"

**Files:** `.env.example:94`, `deploy/compose.yml:16-18` (shared `env_file` for migrate, api, worker), `api/src/core/config.py:338-341`
**Issue:** `.env.example` says the token is "used only by the worker", and CLAUDE.md says "Only the worker talks to Telegram". But the api reads `TELEGRAM_BOT_TOKEN`, via `settings.telegram_enabled`, for `/telegram/me`, the 503s, `queue_test_dm` and `/github/status`. Compose hands the raw secret to every container through the shared `env_file`. So the comment is wrong: an operator who scoped the token to the worker would get "Telegram isn't set up" everywhere. The design also gives the token to the one process that faces the internet, and the api has no use for the value.
**Failure scenario:** A future debug route, SSRF or RCE in the api (or a `docker inspect ulbi-tracker-api-1` pasted into a support chat) exposes the bot token. With it, anyone can impersonate @ulbi12_bot to every linked teammate and the team chat, for example by sending phishing "sign-in links", which the design promises never to send.
**Fix:**
- Short term: correct `.env.example:94` to say "read by the api (on/off only) and used by the worker".
- Better: add a non-secret `TELEGRAM_ENABLED` derived on the box (or have the worker publish "enabled" in `telegram_state`). Give the token only to the worker through a worker-only `env_file`/`environment` entry, for example a second file `/etc/ulbi-tracker/telegram.env`, root 0600, piped by the same recipe.

### WR-07: The team-chat bind runbook has no channel branch, and a failed bind leaves no trace anywhere

**Files:** `deploy/README.md:264-270`, `api/src/services/telegram_service.py` (no log on a refused bind; compare `:691`)
**Issue:** `.planning/PROJECT.md:72` and REQUIREMENTS REP-03 call «Еженедельные отчёты» a **channel**, and research A26 left the type open. The runbook tells the lead to pick «Еженедельные отчёты» from the `startgroup` link, but `startgroup` does not list channels. A `/bindchat` posted in a channel arrives as `channel_post`, which is not in `ALLOWED_UPDATES` (`worker/telegram.py:61`). The bot answers nothing (by design), and `apply_updates` logs nothing for a refused bind, so the operator has nothing to go on. The runbook mentions "a channel, which is not supported" only in a list of silent failures.
**Failure scenario:** «Еженедельные отчёты» is a channel. The lead presses Connect team chat, cannot find the chat in the picker or sends the command in the channel, and sees nothing at all. They retry with new tokens and finally give up or file a bug. UAT for TG-03 stalls without a diagnosis.
**Fix:** Add a first step to the runbook: "Check the chat type: a channel shows subscribers, not members. If it is a channel, use its linked discussion group or a separate group; posting to a channel is deferred (ADR 0022)." Add one INFO log line per refused bind with a reason code and no ids or token, such as `telegram: team-chat bind refused: not_a_group | sender_mismatch | dead_token | not_lead`. That keeps the no-oracle-in-chat rule and gives the operator a diagnosis.

### WR-08: `main` already took migration 0016, ADR 0022 and the MCP cap, so the merged docs will be wrong in content, not just numbering

**Files:** `CLAUDE.md:36`, `docs/ARCHITECTURE.md:16` (MCP row) and `:381`, `_docs/MCP-SETUP.md:139`, `CHANGELOG.md:3`, `docs/adr/0022-telegram-notifications.md:13,40`, `ui/src/shared/lib/docAnchor.cases.json:384`
**Issue:** `main` now has `0016_roadmap.py` and `docs/adr/0022-mcp-tool-budget-36.md`, and `main:CLAUDE.md:35` reads "32 tools with a cap of 36". `main:api/src/tests/test_mcp.py:334` asserts `<= 36`. This branch's docs say "30 tools with a cap of 30 … Phase 6 took the last slot", "MCP goes from 29 to 30, inside ADR 0019's cap", and "Всего 30 инструментов". After the merge the count is 33 under a cap of 36, and the per-category sentence in MCP-SETUP has to absorb 5.2's three roadmap tools. The 06-15 renumbering checklist covers most of this, but its verification step is wrong. Step 5, "`git grep -n "ADR 0022"` must print nothing", fails on main's legitimate references (`CLAUDE.md:35`, `test_mcp.py:329`, `test_mcp_setup_doc.py:84-86`, `docs/adr/README.md:30`). A literal follower could "fix" main's budget-ADR references to point at the Telegram ADR. `main:test_mcp_setup_doc.py` also checks tool annotations against main's ADR 0022, and `post_team_report` has never been run against it.
**Failure scenario:** The merge goes through with a mechanical renumber. The docs then state a cap and count that `test_mcp.py` contradicts, or the renumber rewrites main's ADR 0022 links to the Telegram ADR. In both cases the in-app Docs (synced from this bundle) mislead the team about the MCP surface.
**Fix:** At merge time:
- Renumber to migration 0017 (next 0018) and ADR 0023.
- Rewrite the MCP sentences against main's ADR 0022, for example "33 tools under the cap of 36 (ADR 0022); Phase 6 used its reserved slot".
- Change checklist step 5 to `git grep -n "0022-telegram\|ADR 0022.*Telegram"`.
- Run `test_mcp_setup_doc.py` from main against `post_team_report`'s annotations.

### WR-09: `telegram-test` says "within a few seconds" even when the DM is held until 09:00; the test locks in the wrong text

**Files:** `api/src/cli.py:181-184`, `api/src/tests/test_cli.py` (`TG_QUEUED`), `docs/ARCHITECTURE.md:361`
**Issue:** `queue_test_dm` sets `not_before=now`, but `claim_next_dm` re-applies the interval and the quiet hours (`telegram_outbox_service.py:346-355`). The CLI still promises delivery "within a few seconds". ARCHITECTURE records this as a known gap instead of fixing a one-line message, and `test_cli.py` asserts the misleading string. No test covers telegram-test inside the quiet window or within 60 s of the last DM.
**Failure scenario:** The lead does the live UAT in the evening (Moscow 22:00 or later). The CLI says "within a few seconds", nothing arrives, and the lead concludes the token or the link is broken and starts rotating or re-linking.
**Fix:** Compute and print the real due time:
```python
due = await telegram_outbox_service.dm_not_before(db, user_id=found.id, now=now)
# echo: "Queued … The worker sends it within a few seconds." if due <= now + 5s
#   else "Queued …; quiet hours or the 1-minute interval hold it until HH:MM Moscow time."
```
Add a CLI test with the clock inside 22-09 that asserts the "until 09:00" wording, and drop the known-gap bullet.

### WR-10: The secrets test does not exercise httpx/httpcore DEBUG output, despite what the docs say

**Files:** `api/src/tests/test_telegram_secrets.py:56-62`, `docs/ARCHITECTURE.md` (security bullet "`test_telegram_secrets.py` greps DEBUG captures for the token"), ADR 0022 "Token hygiene"
**Issue:** `caplog.set_level(logging.DEBUG)` raises only the root level. `TelegramClient.__init__` calls `_pin_loggers()` before the first request, which sets `httpx` and `httpcore` to WARNING. Their DEBUG and INFO records, including httpx's `HTTP Request: POST https://…/bot<token>/getMe`, are dropped at the logger and never reach caplog. The flows also run on `httpx.MockTransport`, which never goes through httpcore, so httpcore's logging is never exercised at all. The test therefore proves "the pins are set" (which it also asserts directly). It does not prove that httpx's own output is redacted if a pin is lost. A later `logging.config.dictConfig`, a `LOG_LEVEL=DEBUG` knob, or uvicorn-style config applied after the client is built would undo the pin. The filter, the real backstop, is tested only on hand-built `LogRecord`s.
**Failure scenario:** Someone adds a debug switch that calls `logging.getLogger("httpx").setLevel(DEBUG)` after start, and installs it on a new handler without `TokenRedactingFilter`. Every Bot API URL, with the token, goes to the worker log, and every test stays green.
**Fix:** Add one test that removes the pin (`logging.getLogger("httpx").setLevel(logging.DEBUG)` after the client is built), attaches a handler carrying `TokenRedactingFilter`, makes one real `client.call("getMe")` over MockTransport, and asserts that the handler's formatted output contains `bot[redacted]` and not `SECRET_PART`. Reword the ARCHITECTURE and ADR sentence to say what the existing test actually covers.

## Info

### IN-01: The token shape check is loose, and the token file's mode is claimed but not checked

**File:** `deploy/README.md:239-240`
**Issue:** The glob `[0-9]*:?*` accepts any digit-led string with a colon. That includes two tokens concatenated by `tr -d '[:space:]'` (an old and a new token both left in the file during rotation) and values containing `"`, `'`, `#` or `$`, which Compose's env parser would strip or interpolate. "mode 600" for `~/.ulbi/telegram-key` is not checked.
**Fix:** On the remote side, use `printf %s "$t" | grep -Eqx '[0-9]{5,}:[A-Za-z0-9_-]{30,}' || { echo "Not a bot token"; exit 1; }`. On the Mac, add `[ "$(stat -f %Lp ~/.ulbi/telegram-key)" = 600 ] || { echo "chmod 600 ~/.ulbi/telegram-key"; exit 1; }` before the pipe.

### IN-02: The env-file checks in remote-install.sh would print the secrets under `bash -x`

**File:** `deploy/scripts/remote-install.sh:137-156` (same for the GitHub and Resend blocks)
**Issue:** No `set -x` exists today, and `deploy.sh:84` runs `bash …` without `-x`. But `bash -x remote-install.sh` is the obvious way to debug a failed deploy, and xtrace prints `+ tg_value=123456:AA…` for each assignment.
**Fix:** Wrap the three value blocks in `{ _x=$-; set +x; } 2>/dev/null` … `case $_x in *x*) set -x;; esac`, or add a comment at the top: "never run with -x: the env-file checks would trace secrets".

### IN-03: The layering rule does not see transitive imports of the Telegram client

**File:** `api/src/tests/test_layering.py` (the `test_only_the_worker_imports_the_telegram_client` rule)
**Issue:** Any `worker/` module may import `telegram_client`, and the api already imports `worker.runners`, `worker.scheduler` and `worker.health` (`api/v1/github.py:47`, `api/v1/users.py:38`, `mcp_server/tools/github.py:39`, `cli.py:59`). If someone adds `from .telegram_outbox import …` to `scheduler.py` or `jobs.py`, the client and its loggers load into the api process and the rule still passes. None of those modules import it today.
**Fix:** Add a subprocess test: `python -c "import sys, src.main, src.mcp_server.server; assert 'src.integrations.telegram_client' not in sys.modules"`.

### IN-04: The ADR 0022 front matter is invalid YAML, and the ADR index still says the next number is 0021

**Files:** `docs/adr/0022-telegram-notifications.md:3`, `docs/adr/README.md:3,5`
**Issue:** The `title:` value contains `": "`. The app's `strip_front_matter` splits on the first colon, so the in-app docs are fine, but GitHub renders the front matter as YAML and shows a parse error banner. The title is 12 words against the index's "under 10 words" rule (accepted in 06-15). `README.md:5` still reads "next number (`0021-…`)".
**Fix:** Quote the title (`title: "Telegram notifications: a worker fan-out from the bell over long polling"`) or drop the inner colon. Change `:5` to name the next free number, or remove the number from that sentence.

### IN-05: The CLI/service copy points to "Settings → Notifications", which does not exist

**File:** `api/src/services/telegram_outbox_service.py:512` (it reaches the operator through `telegram-test`)
**Issue:** The card is "Settings → Telegram" (`ui/src/pages/SettingsPage/SettingsPage.tsx:342`; the bot's own replies at `telegram_service.py:80,84` use that name).
**Fix:** Change it to `(Settings → Telegram)`.

### IN-06: CHANGELOG says the `linked` tag marks "everyone who gets Telegram messages"

**File:** `CHANGELOG.md:11`
**Issue:** `telegram_linked` means a chat is bound. A linked user with DMs off (`telegram_notify=false`) gets no messages but still shows `linked`.
**Fix:** Reword to "everyone who linked Telegram".

### IN-07: The A11 UTF-16 probe has no runbook procedure

**Files:** `docs/adr/0022-telegram-notifications.md` (Follow-ups), `docs/ARCHITECTURE.md` (known gap "Telegram's 4096 limit…"), `deploy/README.md` (Telegram section)
**Issue:** The probe is listed as a UAT step "on the dev bot", but nowhere explains how to get a single ~4000-Cyrillic-character part through the dev bot. That needs a dev team chat bound to the dev bot and a submitted report of that size, or a direct `sendMessage` from a dev shell with the dev token. There is also no guidance on what result should change `TELEGRAM_TEXT_BUDGET`.
**Fix:** Add a short "Dev bot and the A11 probe" subsection: dev token in `api/.env`, bind a throwaway group, post one oversized report or call `sendMessage` from `python -c` with the dev token, and if a 400 `message is too long` comes back, set `TELEGRAM_TEXT_BUDGET` lower.

### IN-08: The blocked Cloudflare beacon now produces a CSP report on every page load

**File:** `ui/nginx.conf:34-39`
**Issue:** The comment says the injected beacon "violation is expected in the reports". Every SPA shell load then POSTs a violation to `/api/v1/csp-report` and logs "csp violation". That buries real violations in noise and spends the per-IP report rate limit on the beacon. CSP reports strip the fragment, so this is not a leak.
**Fix:** Turn off Web Analytics/RUM auto-injection for the `ulbi.soadap.com` hostname in the Cloudflare zone. This is per-site, not host-wide, but confirm the scope before changing it. Alternatively, have the CSP sink drop reports whose `blocked-uri` is `static.cloudflareinsights.com` before logging.

### IN-09: Generality without instantiation: two tuning keys nobody sets add startup-failure surface

**Files:** `api/src/core/config.py:216-218`, `.env.example:108-110`, `deploy/README.md:233`
**Category:** necessity
**Issue:** The runbook says to leave `TELEGRAM_SENDS_PER_TICK` and `TELEGRAM_STEP_DEADLINE_SECONDS` unset. Both have one value in every environment, and only tests override them through `monkeypatch`, not through env. Each is a range-validated env key that can stop the whole stack (see WR-05). This rests on judgment: a future operator might tune them. `TELEGRAM_TEXT_BUDGET` is excluded, because A11 deliberately keeps it a setting.
**Fix:** Make them module constants, the way `FANOUT_BATCH` and `CLAIM_LEASE` already are, and drop them from `.env.example` and the runbook table. Or keep them, with the blank-is-unset handling from WR-05.

---

_Reviewed: 2026-11-09_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
