---
phase: 06-telegram-notifications
lane: ui-deploy-docs
round: 2
reviewed: 2026-11-09T12:00:00Z
depth: standard
diff_base: 5a255b6
files_reviewed: 29
files_reviewed_list:
  - .env.example
  - CHANGELOG.md
  - CLAUDE.md
  - _docs/MCP-SETUP.md
  - _docs/MIGRATIONS.md
  - api/src/tests/test_deploy_worker.py
  - deploy/README.md
  - deploy/scripts/remote-install.sh
  - docs/ARCHITECTURE.md
  - docs/adr/0022-telegram-notifications.md
  - docs/adr/README.md
  - ui/src/app/providers/StoreProvider/devTools.test.ts
  - ui/src/app/providers/StoreProvider/devTools.ts
  - ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx
  - ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx
  - ui/src/features/ConnectTeamChat/TeamChatLine.tsx
  - ui/src/features/ConnectTeamChat/index.ts
  - ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx
  - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
  - ui/src/features/PostTeamReport/PostTeamReport.test.tsx
  - ui/src/features/PostTeamReport/PostTeamReportButton.tsx
  - ui/src/features/PostTeamReport/PostTeamReportModal.tsx
  - ui/src/features/PostTeamReport/index.ts
  - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/lib/linkExpiry.test.ts
  - ui/src/shared/lib/linkExpiry.ts
  - .planning/phases/06-telegram-notifications/06-15-SUMMARY.md
findings:
  critical: 0
  high: 0
  warning: 3
  info: 7
  total: 10
  necessity: 0
status: issues_found
---

# Phase 6: Code Review Report, round 2 (lane ui-deploy-docs)

**Reviewed:** 2026-11-09
**Depth:** standard. I read the round 1 fix diff `5a255b6..HEAD` for ui (except the generated client), deploy, docs, `_docs`, CLAUDE.md, CHANGELOG.md, `.env.example` and `test_deploy_worker.py`, each in the context of its full file. I traced the doc claims into `api/src/services/telegram_outbox_service.py`, `telegram_service.py`, `cli.py`, `core/config.py`, `mcp_server/tools/reports.py` and `worker/*`.
**Files Reviewed:** 29 (28 source files and the 06-15 renumbering checklist)
**Status:** issues_found

## Summary

Every round 1 High and Warning in `06-REVIEW-ui.md` and `06-REVIEW-deploy-docs.md` is fixed, or its deferral is justified (table below). I found no Critical or High regression.

**Checks I ran in this worktree:**
- `vitest` on ConnectTelegram, ConnectTeamChat, PostTeamReport, TeamReportPage, linkExpiry, StoreProvider and shared/api: 9 files, 238 passed.
- `eslint` on the touched slices: clean. `tsc -b`: clean.
- `pytest src/tests/test_deploy_worker.py`: 93 passed.
- A real interactive-bash run of the leak-check recipe with `release.env` missing a release (this is the R2-WR-01 reproduction).

**Regression hunt, UI (clean):**
- **No `report_changed` refetch loop.** A 409 starts one preview refresh (guarded by `inFlight`). The re-keyed modal posts only on a new press. The server fingerprint is `sha256(team_text)`, which is deterministic for a fixed cycle, so a fresh preview always matches.
- **`team_chat_broken`** closes the modal, shows the toast and refetches the line, on both preview and confirm.
- **The confirm** sends `preview.cycle_key` and `preview.text_sha256` from the same preview object the modal renders.
- **`posted.chat_title`** feeds both the Alert and the Posted line, with "the team chat" as the fallback.
- **DevTools** redact `url`, `startgroup_url` and `command` in both actions and state, and a test proves it.
- **Barrels** export only `TeamChatLine`, `TeamChatQuery` and `PostTeamReportButton`. No outside importer depends on the removed exports.
- **Error copy** exists for the three new codes, and the `getErrorCode` test covers them.
- **Expiry timers** are cleared in effect cleanups, and the click-time check covers a laptop that wakes after the deadline.
- **IN-04 gating** (`fulfilledTimeStamp >= openedAt`) compares two browser-clock values, so it is not affected by clock skew.

**Regression hunt, deploy (clean apart from R2-WR-01):**
- **The recipes work on the box.** They assume GNU `sed -i` (which keeps root 0600), root, and the `/etc/ulbi-tracker` paths. They read `RELEASE` from `release.env`, and `$DC` is defined only on the line that checked it. A bare `$DC up` without a release is `up: command not found`.
- **No recipe prints the token** or puts it on argv or in history.
- **The xtrace guard** in `remote-install.sh` is correct:
  - The capture and `set +x` are silenced by the group's `2>/dev/null`.
  - When the script is not under `-x`, nothing changes: `set +x` is a no-op and the `case` does not match.
  - With `BASH_XTRACEFD` set, only the harmless `xtrace_was="$-"` and `set +x` lines would be traced.
  - The first-deploy heredoc that runs before the guard traces `openssl rand` but not its output.
- **The new tests are sound on Linux CI.** The BSD shim is created only when `sed --version` fails, so on GNU there is no shim. The interactive-bash test relies on bash discarding the rest of an interactive line after a `${VAR:?}` error, which works on both 3.2 and 5.x. R2-IN-03 covers one local-only flaw in the shim detection.

**Regression hunt, docs (clean apart from R2-IN-01 and R2-IN-02):** these claims match the code:
- `team_binding_gen` is bumped on every bind and unbind, and kept on a supergroup migration.
- The dedupe key is `r:<gen>:<cycle>:<sha256>:<K>`.
- Expiry happens at claim. For a DM it is `not_before < now - TELEGRAM_DM_MAX_AGE`. The fan-out stores the quiet-hours end in `not_before`, so the night hold never expires a DM. Team parts expire after 24 h.
- The deadline rules: 12..28 s, and `STEP_BUDGETS_MAX_SECONDS` = 40.
- The new codes and their extras.
- MCP `text_sha256`: the Russian guide matches `tools/reports.py`.
- The CLI's three `telegram-test` answers.
- Every log line the runbook quotes exists in `worker/` or `services/`.
- ADR front matter: the title has no inner colon and is 8 words.
- The 06-15 checklist's 0017 / ADR 0023 / 33-under-36 targets match `origin/main` (cd4455f): `0016_roadmap`, `0022-mcp-tool-budget-36`, 32 tools, cap 36.

**New findings:**
- **R2-WR-01 (deploy):** the new leak check passes vacuously, printing all zeros, when `$DC` is unset or compose fails.
- **R2-WR-02 (ui):** `linkDeadline` trusts a skewed server clock whenever the browser runs fast by less than 30 minutes.
- **R2-WR-03 (docs):** the checklist's "quick filter for leftovers" hides the very Telegram lines it is meant to catch.

## R1 finding → status

| R1 finding | Status | Evidence |
|---|---|---|
| ui HI-01 quiet_hours null → fallback copy | verified fixed | `ConnectTelegram.tsx:85-95`: `quietBetween`/`quietHelper` return `''` for null; the literal fallbacks are gone; tests assert the sentence is absent |
| ui HI-02 "already in" names the current chat | verified fixed (UI). The backend key is per binding gen, so the case cannot recur | `PostTeamReportModal.tsx:142,197`, `PostTeamReportButton.tsx:76` use `posted.chat_title` / the 409 `chat_title` extra; `telegram_outbox_service.py:669` key `r:{gen}:…` |
| ui WR-01 "between X–Y … until morning" | verified fixed | `ConnectTelegram.tsx:85-89` builds from `start`/`end`/`tz` ("between 22:00 and 09:00 Moscow time wait until the quiet hours end"), matching UI-SPEC:195 |
| ui WR-02 confirm uses the live cycle | verified fixed | `PostTeamReportModal.tsx:124` `cycle: preview.cycle_key`; the `cycleKey` prop was removed |
| ui WR-03 confirm not tied to the preview | verified fixed | `PostTeamReportModal.tsx:125` sends `preview.text_sha256`; server `:797` answers 409 `report_changed`; the UI refreshes the same week (`PostTeamReportButton.tsx:128`) |
| ui WR-04 expired link stays live | verified fixed (see R2-WR-02 for the skew edge) | timer plus click check in `ConnectTelegram.tsx:178-214` and `ConnectTeamChatModal.tsx:223-236,365-370`; `expired` state with **Get a new link** |
| ui WR-05 DevTools record the one-time credentials | verified fixed | `devTools.ts:17-19`; test `devTools.test.ts:36-61` covers action and state |
| deploy HI-01 GitHub recipe without RELEASE | verified fixed | `README.md:151` checks `${RELEASE:?}` before `sed -i`; `test_every_readme_recipe_that_runs_compose_up_or_run_sets_release_first` |
| deploy HI-01 compose `${RELEASE:?}` | deferral ok | `backup.sh` cron and remote-install's `$DC logs`/`exec` run without RELEASE; documented at `README.md:67` |
| deploy WR-01 RELEASE checked after the env edit | verified fixed | every pipe recipe and "Off" checks RELEASE first; `test_a_pipe_recipe_without_a_release_changes_nothing` |
| deploy WR-02 newline glue | verified fixed | `tail -c 1` guard before each of the three appends; real-run test |
| deploy WR-03 "Off … sends nothing old" | verified fixed (code by Fixer A, doc matches) | `_expire_dms` `telegram_outbox_service.py:380-389`, `_expire_team_parts` `:948-966`; `README.md:357` |
| deploy WR-04 leak check misses / false alarm | fixed, with a new flaw | it now counts the secret from a 0600 temp file in worker, api and migrate, and `bot[redacted]` separately. But see **R2-WR-01** (all zeros when `$DC`/compose fails) |
| deploy WR-05 malformed key stops the stack | verified fixed for the Telegram and Resend keys | blank-is-default validators (`config.py:260-275`); pre-check `migrate python -c "import src.core.config" &&`. GitHub key edits lack it (R2-IN-07) |
| deploy WR-06 api holds the token | deferral ok (core IN-06) | `.env.example:94-98`, runbook key row, ARCHITECTURE:338, ADR accepted risk and follow-up |
| deploy WR-07 channel branch, silent bind failure | verified fixed | `README.md:312` chat-type check; reasons table; code `telegram_service.py:707-750` logs the five reasons |
| deploy WR-08 main took 0016/0022/the cap | fixed, with a verification gap | `06-15-SUMMARY.md:142-178` targets are correct and Lane B's references are protected; see **R2-WR-03** (the leftover filter hides Telegram lines) |
| deploy WR-09 telegram-test "within a few seconds" | verified fixed | `cli.py:175-189` and `README.md:305-308` match word for word |
| deploy WR-10 docs overstate the secrets test | verified fixed | ADR:41, CLAUDE.md "bot token is never logged" invariant, ARCHITECTURE security bullet |

R1 Infos: ui IN-01, IN-02, IN-04, IN-06 and IN-07 are fixed. IN-03 was accepted as is, and IN-05 is recorded as a lead step. deploy IN-01, IN-02, IN-04, IN-06 and IN-07 are fixed. IN-03 and IN-05 are fixed by Fixer A, IN-08 is recorded, and IN-09 is kept with blank handling.

## Warnings

### R2-WR-01: The token leak check prints all zeros when `$DC` is unset or compose fails, so a failed check reads as "no leak"

**Classification:** WARNING
**File:** `deploy/README.md:287-291`
**Evidence:**
```bash
: "${RELEASE:?release.env names no release, stop}"; DC="docker compose …"
k=$(mktemp); sed -n 's/^TELEGRAM_BOT_TOKEN=[^:]*://p' … > "$k"
if [ … -ge 30 ]; then for c in worker api migrate; do printf '%s: ' "$c"; $DC logs --no-color "$c" 2>&1 | grep -cF -f "$k"; done; …
printf 'redacted: '; $DC logs --no-color worker api 2>&1 | grep -c 'bot\[redacted\]'
```
The recipe is pasted into the interactive box shell. When `release.env` names no release, line 2 is discarded (by design), but lines 3-5 still run with `$DC` unset. `$DC logs …` then becomes `logs --no-color worker`, which fails with "command not found". `2>&1` sends that error into `grep -c`, which counts 0. I reproduced this in interactive bash 3.2: the output was `worker: 0`, `api: 0`, `migrate: 0`, `redacted: 0`. Any other compose failure gives the same zeros, because its error text goes into the count: a broken `/opt/ulbi-tracker/current` symlink, a docker daemon problem, or a typo in the service name. `logs` does not even need `RELEASE`, so the gate adds a failure mode without protecting anything. The test's docker stub exits 9 without `RELEASE` but still prints nothing to grep, and the test never runs the missing-release path, so the vacuous pass is not covered.
**Failure scenario:** after a restore, `release.env` is missing. The lead runs the "token is in no log" check, sees the `release.env names no release` line scroll past, then four `0`s, which the runbook says is the passing result ("Every count must be `0`"). A real leak, for example a future `str(exc)` carrying `bot<id>:<secret>`, goes unnoticed and the token is not rotated. This is the exact gap R1 WR-04 asked to close.
**Fix:** do not gate `logs` on `RELEASE`, and make a failed `logs` call fail loudly instead of counting its own error:
```bash
DCL="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
k=$(mktemp); …
for c in worker api migrate; do
  if out=$($DCL logs --no-color "$c" 2>/dev/null); then printf '%s: %s\n' "$c" "$(printf %s "$out" | grep -cF -f "$k")"
  else echo "$c: LOGS FAILED (not a pass)"; fi
done; rm -f "$k"
```
The same applies to the `redacted:` line. Alternatively, keep the box-shell lines but start with `[ -n "${DC-}" ] || { echo "box shell not set up: not a pass"; }`. Add a test that runs the block with a release-less `release.env` (or a failing `docker` stub) and asserts that the output is not the all-zero pass.

### R2-WR-02: `linkDeadline` trusts the server's remaining time whenever the browser clock is fast by less than 30 minutes, so the UI drops a valid link early

**Classification:** WARNING
**File:** `ui/src/shared/lib/linkExpiry.ts:5-18` (callers `ConnectTelegram.tsx:224`, `ConnectTeamChatModal.tsx:199`)
**Evidence:**
```ts
const remaining = Date.parse(expiresAt) - now
return now + (Number.isFinite(remaining) && remaining > 0 && remaining <= ttlMs ? remaining : ttlMs)
```
The server always issues a fresh token, at `expires_at = server_now + 30 min` (`telegram_service.py:168`, with `_supersede` first). If the browser clock is ahead of the server by k minutes (0 < k < 30), then `remaining = 30 − k`. That passes the "plausible" test, so the deadline is k minutes too early in real time. The fallback to `now + TTL` only triggers when k ≥ 30. The docstring's promise that "a skewed clock then never makes a new link look expired at once" is false for k close to 30. The test "browser clock is ahead" only covers a 60-minute skew.
**Failure scenario:** a teammate's laptop clock is set 25 minutes fast by hand (common when NTP is blocked or the user fixed the time zone by moving the clock). They press **Connect Telegram** and the card gives the link a 5-minute life. They open Telegram, get sidetracked, and after 5 minutes the card switches to "The link expired" and stops polling. The server would still accept the link for another 25 minutes. With k = 29, the team-chat modal drops the startgroup link and command about a minute after issuing them, so the lead can hardly finish picking the group. Each **Get a new link** repeats this, and each one burns one of the 10 tokens an hour.
**Fix:** a fresh link's only reliable lifetime is the TTL measured from receipt. Use the server value only to make the deadline shorter by network latency, never by skew:
```ts
export const linkDeadline = (expiresAt: string, now = Date.now(), ttlMs = ONE_TIME_LINK_TTL_MS, slackMs = 30_000) => {
  const remaining = Date.parse(expiresAt) - now
  // A fresh link: trust the TTL from receipt; the server value can only shave latency (≤ slack).
  const r = Number.isFinite(remaining) && remaining <= ttlMs && remaining >= ttlMs - slackMs ? remaining : ttlMs - slackMs
  return now + r
}
```
Add a test with a browser clock 25 minutes fast, which must give a deadline at least TTL − slack from now. Then fix the docstring.

### R2-WR-03: The renumbering checklist's "quick filter for leftovers" removes the Telegram lines it should flag, so a missed "ADR 0022" passes verification

**Classification:** WARNING
**File:** `.planning/phases/06-telegram-notifications/06-15-SUMMARY.md:168`
**Evidence:**
```
git grep -n -e "ADR 0022" -- ':!.planning' ':!api/src/tests/test_mcp.py' ':!api/src/tests/test_mcp_setup_doc.py' | grep -v -i -e "budget" -e "cap of 36" -e "tool"   # "should print nothing"
```
On this branch, `git grep -n "ADR 0022" | grep -i -e budget -e "cap of 36" -e tool` matches Telegram-lane lines that must become ADR 0023:
- `CLAUDE.md:44`: the Telegram bullet, which contains `TELEGRAM_TEXT_BUDGET`.
- `deploy/README.md:230` and `:250`: the A11 probe, "budget".
- `docs/ARCHITECTURE.md:379`: the Deviations line, which also carries the Telegram link.

The case-insensitive `budget` pattern was meant for Lane B's "MCP tool budget" lines, but it also catches every Telegram line that mentions the text budget. So the filter prints nothing even when those four Telegram mentions are left at "ADR 0022".
**Failure scenario:** at merge time the orchestrator renumbers mechanically from step 4's line list, which is stale by design ("work from the grep output, not the numbers"), and misses the A11-probe and Telegram-bullet mentions. The quick filter then prints nothing, so it looks verified. After the merge, the runbook says "record it in ADR 0022" and CLAUDE.md's Telegram bullet cites "(ADR 0022, …)". Both now point at Lane B's MCP-budget ADR. The in-app Docs bundle and every AI agent reading CLAUDE.md then cite the wrong decision record.
**Fix:** filter on Lane B's exact phrases instead of a generic word. Better, check positively:
```bash
git grep -n "ADR 0022" -- ':!.planning' | grep -v -e "ADR 0022 raised ADR 0019" -e "0022-mcp-tool-budget-36" -e "ADR 0022 says which tools carry"
# every remaining hit must be reviewed; and positively:
git grep -n -i "telegram" -- ':!.planning' | grep "ADR 0022"   # must print nothing after the renumber
```

## Info

### R2-IN-01: CLAUDE.md's Friday-report bullet still documents the confirm body as `{cycle, confirm}`

**File:** `CLAUDE.md:39`
**Issue:** "…both over `POST /reports/team/telegram {cycle, confirm}`". The Telegram bullet (`:44`), ARCHITECTURE flow 22 and the ADR all say `{cycle, confirm, text_sha256}`. An agent that follows this bullet gets 422 `text_sha256_required`.
**Fix:** change it to `{cycle, confirm, text_sha256}` ("the confirm needs the preview's `cycle_key` and `text_sha256`").

### R2-IN-02: The runbook still says held and queued messages survive a token outage, but they now expire after 6 h (DMs) and 24 h (team parts)

**File:** `deploy/README.md:337` ("Messages are held (bodies kept, no attempt spent) until a good token is installed") and `:355` ("Rotate: … Links, the team chat and queued messages survive; messages wait (401 hold) until the new token is in")
**Issue:** while the 401 hold is on, the sender never claims. The first claim after the new token runs `_expire_dms` and `_expire_team_parts` (`telegram_outbox_service.py:380-389, 948-966`), so a rotation that takes longer than 6 h drops the queued DMs as `expired`. The "Off" bullet (`:357`) gets this right; these two lines contradict it.
**Fix:** add "…; a DM due for longer than 6 h (a team part, 24 h) fails `expired` when sending resumes" to both lines.

### R2-IN-03: The BSD-sed shim checks the runner's `sed`, but the recipes run with `PATH=…:/usr/bin:/bin`

**File:** `api/src/tests/test_deploy_worker.py:658-661, 704`
**Issue:** `gnu = subprocess.run(["sed", "--version"])` and `shutil.which("sed")` look at the test runner's PATH. `_run_pipe` runs the recipe with `PATH=f"{bin_dir}:/usr/bin:/bin"`. On a Mac whose PATH puts Homebrew's gnubin `sed` first, detection says GNU and no shim is written. The recipe then runs BSD `/usr/bin/sed -i "/^KEY=/d" file`, which treats the expression as the backup suffix, and the pipe-recipe tests fail. Linux CI is unaffected (GNU in `/usr/bin`). This one is local-only.
**Fix:** probe the sed the recipe will use: `subprocess.run(["sed", "--version"], env={"PATH": "/usr/bin:/bin"})`, and `real = shutil.which("sed", path="/usr/bin:/bin")`.

### R2-IN-04: After `report_changed`, the stale modal's OK is live again while the refresh is in flight

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:145-157`, `PostTeamReportButton.tsx:66-68`
**Issue:** the `finally` clears `inFlight` and `confirming` right after `onReportChanged()` starts the refresh. Until the new preview re-keys the modal, the old preview, with the old `text_sha256`, can be confirmed again. The server refuses it again (409), so nothing wrong is posted. The lead does see a second warning toast, and the second `start()` call is silently dropped by the button's guard.
**Fix:** keep OK disabled after `report_changed`, for example with a `refreshing` state set before `onReportChanged()` and passed to `okButtonProps.disabled`, until the re-keyed modal mounts.

### R2-IN-05: On a re-post after a partial failure, the preview promises every part ("exactly what the chat gets, in N messages", "Post N messages"), but only the parts that surely failed are sent, from the stored split (cross-lane)

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:169, 181-183`. Contract: `telegram_outbox_service.py:767-779, 821-840`
**Issue:** when an earlier posting of this text has a surely-failed part, `posted` is null. The preview then lists all N parts of the current split (`rendered`), but the confirm re-queues only the failed parts, with their stored bodies, which may differ from the current split if `TELEGRAM_TEXT_BUDGET` changed. Only `unknown_parts` is surfaced. The chat ends up complete, but the copy and the button count overstate what is sent now.
**Fix:** the API lane adds `resend_parts` (or `sent_parts`) to the preview when an earlier posting exists. The UI then says "Messages 2 and 3 didn't arrive last time; only they are sent again." and labels OK "Post 2 messages".

### R2-IN-06: `text_sha256` binds the text but not the binding, so a rebind between preview and confirm posts to a chat the modal never named (cross-lane)

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:166` (title uses `preview.chat_title`). Contract: `telegram_outbox_service.py:768-803`
**Issue:** the confirm checks `team_chat_broken`, then `report_changed` (the text only), then posts under the *current* `team_binding_gen`. If a second lead, or the same lead in another tab, rebinds while the modal says "Post the 2026-W46 report to «A»?", Post sends it to «B». The success toast does name «B» (`result.chat_title`), so the lead finds out after the fact.
**Fix:** include the binding generation in the preview and the confirm, either as `binding_gen` or by fingerprinting `gen:team_text`. Answer 409 `chat_changed` on a mismatch, and have the UI refresh the preview as it does for `report_changed`.

### R2-IN-07: The settings pre-check guards only the Telegram and Resend key edits, not the GitHub ones R1 used as the outage example

**File:** `deploy/README.md:83, 120, 140` (inline `$DC up -d … --force-recreate api worker && $DC restart ui` after hand-editing `GITHUB_WEBHOOK_SECRET`, `GITHUB_HOOK_ID` or `GITHUB_TOKEN`)
**Issue:** R1 WR-02's failure scenario was a malformed `GITHUB_HOOK_ID` stopping migrate, api and worker. The hand-edit recipes for the GitHub keys still recreate with no `migrate python -c "import src.core.config" &&` gate.
**Fix:** point those three sentences at the same two-line box-shell block with the pre-check, for example "then run the key-change recipe in 'Telegram'", or add the pre-check inline.

---

_Reviewed: 2026-11-09_
_Reviewer: Claude (gsd-code-reviewer), round 2_
_Depth: standard_
