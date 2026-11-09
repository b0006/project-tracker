---
phase: 06-telegram-notifications
plan: 15
subsystem: docs
status: complete
tags: [telegram, adr, architecture, claude-md, migrations, changelog, runbook, ci-gates]

requires:
  - phase: 06-01..06-14
    provides: "the shipped Telegram names (migration 0016_telegram, telegram_service, telegram_outbox_service, telegram_client, telegram_format, worker/telegram.py + telegram_outbox.py, the /telegram routes, POST /reports/team/telegram, MCP post_team_report, CLI telegram-test, the /github Telegram line, telegram_linked) and every hand-off addressed to the docs/runbook/ADR plan"
provides:
  - "docs/adr/0022-telegram-notifications.md (status accepted), its docs/adr/README.md row and its docAnchor.cases.json case"
  - "docs/ARCHITECTURE.md: Telegram components, data model (four users columns, telegram_link_tokens, telegram_state, outbound_telegram, AUTOINCREMENT notifications), flows 20-22, prune, topology keys, rules 26-28, security model, known gaps, Deviations row"
  - "CLAUDE.md: 30 MCP tools with post_team_report (lead-only, confirm), the reworded team-report sentence, the worker's Telegram step, a Telegram bullet, three Telegram invariants, telegram-test, the keys by name, migrations 0001..0016 (next 0017), key file rows"
  - "_docs/MIGRATIONS.md 0016 row, count and batch-mode note; CHANGELOG.md Phase 6 Unreleased entry"
  - "deploy/README.md '## Telegram' (between Email and Rollback and removal)"
affects: [merge-time renumbering, verify-work UAT, the next phases' docs]

actuals:
  tokens: 22900
  tasks: 3
  commits: 2
plan_head_before: 8308154d52ab193cda8dc54cf30909e7b55f5e0c
plan_head_after: d3161c739d8d407231012206fe041e2efdb08e0f

tech-stack:
  added: []
  patterns:
    - "A phase's docs plan writes only shipped names, taken from the plan SUMMARYs and checked against the code (log lines, constants, codes)"

key-files:
  created:
    - docs/adr/0022-telegram-notifications.md
  modified:
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - _docs/MIGRATIONS.md
    - CHANGELOG.md
    - deploy/README.md

key-decisions:
  - "ADR 0022 uses the plan's exact title (12 words), although the ADR index asks for titles under 10 words; the index row repeats it"
  - "The ARCHITECTURE.md docAnchor case is left as it is: the fixture is static by design (test_doc_outline docstring), and only new bundled files need a case"
  - "The runbook pipes ~/.ulbi/telegram-key with `tr -d '[:space:]' < file | ssh …` (the Resend pattern); the remote side checks the `<digits>:<secret>` shape before replacing the line, and the token never appears on a command line"
  - "BotFather command list documented as start / stop / help only; bindchat stays off the list because the team-chat modal hands the lead the exact command"
  - "The ARCHITECTURE worker row now lists the real tick order (inbox, mail outbox, Telegram, ensure_current, jobs); it had ensure_current before the mail outbox"

requirements-completed: [TG-01, TG-02, TG-03, TG-04]

coverage:
  - id: D1
    description: "ADR 0022 (accepted, five headings) is indexed and has its anchor case, so the in-app docs bundle stays valid"
    requirement: TG-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py, test_docs_bundle.py, test_docs_sync.py (133 passed); ui src/shared/lib/docAnchor (73 passed)"
        status: pass
    human_judgment: false
  - id: D2
    description: "ARCHITECTURE.md, CLAUDE.md, MIGRATIONS.md, CHANGELOG.md and deploy/README.md describe Telegram as shipped; every repo-doc link resolves; the README slices and recreate recipes still hold"
    requirement: TG-04
    verification:
      - kind: unit
        ref: "test_doc_outline.py, test_docs_bundle.py, test_deploy_worker.py, test_mcp_setup_doc.py (176 passed)"
        status: pass
    human_judgment: true
    rationale: "Whether the prose is accurate and complete for a new teammate or an operator is a reading judgment; the tests prove links, slices and structure only"
  - id: D3
    description: "The whole phase passes every CI gate on the final docs commit"
    requirement: TG-04
    verification:
      - kind: other
        ref: "api pytest 3172 passed / 3 deselected; ruff check + format clean; alembic upgrade/check/one head on a temp DB; load test 3 passed; vitest 1728 passed; eslint clean; tsc -b + vite build green; contract export + codegen no drift"
        status: pass
    human_judgment: false
  - id: D4
    description: "Live behaviour with @ulbi12_bot (link, DM, bind, post, A11 probe, log grep)"
    requirement: TG-01
    human_judgment: true
    rationale: "Needs the real bot, the lead's Telegram and the box; see the UAT checklist"

duration: 17min
completed: 2026-11-09
---

# Phase 6 Plan 15: Telegram docs, ADR 0022, runbook and the full gate run Summary

**ADR 0022 records the Telegram design (the bell as the source via a watermark fan-out, long polling in the one worker, the lead-only team-chat bind, `blocked_on_you` and the diff-based `review_requested` producer, `post_team_report` taking MCP to 30). ARCHITECTURE.md, CLAUDE.md, MIGRATIONS.md, the CHANGELOG and a new `deploy/README.md` "Telegram" runbook describe what shipped. Every CI gate is green on the finished phase.**

## Performance
- **Duration:** about 17 min (2026-11-09T06:03Z to 06:20Z)
- **Tasks:** 3 (2 task commits; Task 3 is the gate run and this SUMMARY)
- **Files:** 1 created, 7 modified

## Accomplishments
- **ADR 0022** (`docs/adr/0022-telegram-notifications.md`): Context, Options considered (an outbox insert in `log_event` vs the watermark fan-out; webhook vs long polling; a bot framework vs four Bot API methods over httpx 0.28; MarkdownV2 vs HTML; channel vs group), Decision (every must-have point: A1 assigned filter, A2 AUTOINCREMENT, `deleteWebhook` at start, hashed single-use tokens, the bind rule, privacy mode, `blocked_on_you` and `REASON_RANK`, the `review_requested` diff producer, 29 → 30 tools, the sender policy and token hygiene), Consequences with the three accepted risks, Follow-ups (A20 httpx `<1` cap, channels, the A11 probe, the unbind gap). It links ADR 0016, 0017, 0019 and `../ARCHITECTURE.md`. Index row and anchor case added.
- **ARCHITECTURE.md:** intro now "State as of Phase 6"; REST, services, MCP (30 tools), CLI, migrations (0001..0016, next 0017), worker (the real tick order and the three Telegram sub-steps), integrations (`telegram_client`, `telegram_format`), UI slices and generated-client rows; the users columns and three new tables plus the third `notifications` rebuild; `REASON_RANK` with `blocked_on_you` in flows 2 and 6; the review-request producer (first link counts every reviewer as new, re-request after removal notifies again); flow 9 no longer says the tracker never posts; the prune additions; new flows **20** (linking), **21** (DMs from the bell: dedupe keys `n:<id>` and `t:<hex>`, watermark jump without a token, `TELEGRAM_DM_MAX_AGE`, quiet hours 22-09 `TEAM_TZ`, 60 s interval, outcomes and their log lines, isolation) and **22** (team chat bind and posting: `r:<cycle>:<sha256>:<K>`, `team_last_error` `bot_removed` / `http_403`, the `/github` Telegram line and what each count means); the topology keys and the API-base guard; rules 26-28; four security bullets; seven known gaps (sent is not seen, a rare duplicate DM, updates lost after 24 h, parts queued before an unbind go to the next chat, channels, the UTF-16 budget awaiting A11, the test DM following quiet hours); the Deviations row.
- **CLAUDE.md:** every point of the must-have truth, plus `telegram_linked` in the Contacts line, "over MCP or Telegram" in the no-secrets-over-MCP invariant and ten Key file path rows.
- **MIGRATIONS.md / CHANGELOG.md:** the 0016 row, "Sixteen migrations exist today (`0001..0016`); the next one is `0017_<slug>.py`", the batch-mode note; the "Unreleased — Phase 6: Telegram Notifications (migration 0016; 30 MCP tools)" entry.
- **deploy/README.md "## Telegram":** BotFather (@ulbi12_bot, groups allowed, privacy mode stays on, `/setcommands`), a separate dev bot for local runs, the keys table (never set `TELEGRAM_API_BASE` on the box), piping `~/.ulbi/telegram-key` into the env file as `TELEGRAM_BOT_TOKEN` without echoing, recreating api and worker (plus the ui), the checks (`telegram: on`, `grep -c "api.telegram.org/bot"` = 0, the Status line), linking the lead's own Telegram first, `telegram-test` with its codes and the quiet-hours caveat, the team-chat bind with the startgroup link or `/bindchat@ulbi12_bot <token>` sent as yourself (not as an anonymous admin) in the chat or topic, the operator log lines (409 second poller, 401 hold, 429, 403), turning it off, rotating the token, the Russia note. The worker lines in the diagram and in "Worker and migrations" mention Telegram.

## Test counts (final docs commit d3161c7)
- api: **3172 passed, 3 deselected** (was 3169; +3 from the new `docAnchor` case and the bundle-wide checks picking up ADR 0022). 8 warnings are the known `uq_users_telegram_lower` reflection warnings.
- ruff 0.17.2 check: all checks passed; format --check: 242 files already formatted.
- alembic on an empty temp DB: `upgrade head` ran 0015 → 0016, `alembic check` "No new upgrade operations detected", `heads` = `0016 (head)` (one head).
- load test: 3 passed (27.8 s).
- ui: vitest **1728 passed** (108 files; +1, the new fixture case); ESLint clean; `tsc -b` + `vite build` green (the usual chunk-size note only).
- contract: export + codegen, `git diff --exit-code api/openapi.json ui/src/shared/api/generated` clean.
- Task-level: Task 1 docs tests 133 passed + docAnchor 73 passed; Task 2 docs/deploy/MCP-setup tests 176 passed.

## Tracer feedback gate
Interactive, `human_verify_mode: end-of-phase`, automated-only `<verify>`. Task 1's verify passed before Task 2 started; no checkpoint.

## Decisions Made
See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] ADR 0022 said "a second notifications rebuild"**
- **Found during:** Task 2 (while collecting the renumbering grep).
- **Issue:** 0016 is the third batch rebuild of `notifications` (0012, 0015, 0016).
- **Fix:** reworded to "a third batch rebuild of `notifications` (0016)".
- **Files modified:** docs/adr/0022-telegram-notifications.md
- **Commit:** d3161c7

**2. [Rule 1 - Doc bug] ARCHITECTURE worker row had the wrong tick order**
- The row listed `ensure_current` before the mail outbox; `loop.tick` runs inbox, outbox, Telegram, cycle, jobs. Corrected while adding the Telegram step. Commit d3161c7.

**3. [Small] Extra doc touches beyond the plan's list of sections**
- CLAUDE.md: `telegram_linked` in the Contacts line (06-14 hand-off), the Users page row's `linked` tag, "over MCP or Telegram" in the no-secrets invariant.
- deploy/README.md: the worker line in the diagram and the "Worker and migrations" worker bullet mention Telegram.

**Total deviations:** 2 auto-fixed doc bugs, 1 small scope note. **Impact:** none on code; docs only.

## Known Stubs
None.

## Merge-time renumbering checklist

**Status after code review round 1 (2026-11-09, deploy review WR-08): Lane B has landed.** `origin/main` (cd4455f) already carries Phase 5.2: migration `0016_roadmap.py`, ADR `docs/adr/0022-mcp-tool-budget-36.md` ("MCP tool budget raised to 36 and allocated per phase"), and MCP **32 tools under a cap of 36** (`main:CLAUDE.md:35`, `main:api/src/tests/test_mcp.py:334` asserts `<= 36`). So at the merge this lane becomes:

- **migration 0017** (`0017_telegram.py`, `down_revision = "0016"`, main's `0016_roadmap`; the next free one is then `0018_<slug>.py`), so below N = 0017 and H = 0016;
- **ADR 0023** (`docs/adr/0023-telegram-notifications.md`), so below M = 0023;
- **MCP 33 tools under the cap of 36** (main's ADR 0022): Phase 6 uses the slot ADR 0022 reserved for it.

Nothing was renumbered on this branch (merge-time step only). The line numbers below are from the original 06-15 writing and moved during review round 1: re-run the `git grep` commands at merge time and work from their output, not from the numbers.

**Lane B's references are legitimate and must stay as they are.** On main, "ADR 0022" and `0022-mcp-tool-budget-36` mean the MCP budget ADR: `CLAUDE.md:35` (the MCP line), `api/src/tests/test_mcp.py:329`, `api/src/tests/test_mcp_setup_doc.py:84-86` (it reads `docs/adr/0022-mcp-tool-budget-36.md`), `docs/adr/README.md:30` (main's index row), `docs/ARCHITECTURE.md:16` (MCP row) and `:356` (Deviations), `ui/src/shared/lib/docAnchor.cases.json:393`; and "0016" in main's roadmap migration, its tests and docs means `0016_roadmap`. A mechanical search-and-replace of "0022" or "0016" would rewrite them to point at the Telegram ADR or migration: never do that. Change only the Telegram lane's references.

Whoever merges second (this lane):

**Migration 0016 → the next free number N (main's head = H):**
1. `git mv api/alembic/versions/0016_telegram.py api/alembic/versions/<N>_telegram.py`; set `revision = "<N>"`, `down_revision = "<H>"`, the docstring's `Revision ID: <N>` / `Revises: <H>`, and drop or update the "Renumbering:" paragraph (lines 37-39).
2. `api/src/tests/test_migrations.py`: `HEAD = "<N>"` (line 21), the section header comment `# ── 0016: Telegram …` (line 1188), the three test names `test_0016_upgrade_from_0015_keeps_rows_and_adds_the_telegram_schema`, `test_0016_notification_ids_are_never_reused`, `test_0016_downgrade_restores_0015` (lines 1233, 1322, 1344), `_ok(db, "upgrade", "0016")` and `_version(db) == "0016"` (lines 1243, 1245, 1336), the comment at 1335. If Lane B's revision sits between 0015 and Telegram, the seed helper `_seed_0015` and the `upgrade 0015 → Telegram` steps must upgrade to H first, and the downgrade test's target becomes H.
3. Code comments naming "migration 0016": `api/src/models/notification.py` (17, 18), `api/src/models/telegram.py` (2, 12, 21), `api/src/models/user.py` (65, 76), `api/src/services/telegram_outbox_service.py` (27), `api/src/tests/test_telegram_fanout.py` (70), `api/src/tests/test_telegram_outbox.py` (60).
4. Docs: `_docs/MIGRATIONS.md` (the count line 17 "Sixteen … `0001..0016` … `0017_<slug>.py`", the `0016_telegram` row 36, the batch-mode note 114); `CLAUDE.md` (tree line 17 `0001..0016`, the Telegram bullet line 44 "0016 rebuilt `notifications`", the migrations invariant line 78 incl. "Next revision is `0017_<slug>.py`", Key file rows 166 and 229); `CHANGELOG.md` (heading line 3 "migration 0016", line 14); `docs/ARCHITECTURE.md` (lines 18, 33, 37, 52, 64, 65, 66); `docs/adr/0022-telegram-notifications.md` (lines 23, 47).
5. Not migration references (leave them): `api/src/core/doc_outline.py:308` and `api/src/tests/test_docs_read.py` (ADR 0016 the worker ADR), every "ADR 0016" / `0016-worker-…` link.

**ADR 0022 → the next free number M:**
1. `git mv docs/adr/0022-telegram-notifications.md docs/adr/<M>-telegram-notifications.md`; set `id: <M>` in its front matter.
2. `docs/adr/README.md` line 30 (number, link text and file name).
3. `ui/src/shared/lib/docAnchor.cases.json` line 384 (the case `name`).
4. Every link and mention: `CHANGELOG.md:14`, `deploy/README.md:213`, `docs/ARCHITECTURE.md:381` (links) and "ADR 0022" in `CLAUDE.md:36`, `CLAUDE.md:44`, `_docs/MIGRATIONS.md:36`, `docs/ARCHITECTURE.md:37, 52, 115, 338, 355, 381`.
5. Afterwards `git grep -n "0022-telegram" -- ':!.planning'` must print nothing. Do **not** require `git grep -n "ADR 0022"` to print nothing: on main it finds Lane B's budget-ADR references (listed above). Instead run `git grep -n "ADR 0022" -- ':!.planning'` and check that every hit is one of Lane B's lines and is about the MCP budget; every Telegram mention must now read "ADR 0023". **The leftover check (review round 2, WR-03).** Do not filter on a generic word: an earlier version dropped every line containing "budget", "cap of 36" or "tool", which also dropped the Telegram lines that mention `TELEGRAM_TEXT_BUDGET` (the CLAUDE.md Telegram bullet, the runbook's A11 probe, twice) and the ARCHITECTURE Deviations line, so a missed "ADR 0022" there passed. Instead, blank out Lane B's exact phrases, occurrence by occurrence (a line may carry a Lane B mention and a Telegram one), and look for any "ADR 0022" left:
   ```bash
   F='s/ADR 0022 raised ADR 0019/LANE-B/g; s#\[ADR 0022\](adr/0022-mcp-tool-budget-36\.md)#LANE-B#g; s#ADR 0022 (docs/adr/0022-mcp-tool-budget-36\.md#LANE-B#g; s/ADR 0022 says which tools carry/LANE-B/g'"; s/ADR 0022's cap of 36/LANE-B/g"
   git grep -n "ADR 0022" -- ':!.planning' | sed -e "$F" | grep "ADR 0022"   # must print nothing after the renumber
   ```
   The five phrases are Lane B's on `origin/main` (cd4455f): `CLAUDE.md:35` "ADR 0022 raised ADR 0019's 30", `docs/ARCHITECTURE.md:16` and `:356` "[ADR 0022](adr/0022-mcp-tool-budget-36.md)", `test_mcp.py:329` "ADR 0022 (docs/adr/0022-mcp-tool-budget-36.md", `test_mcp_setup_doc.py:84` "ADR 0022 says which tools carry", plus "ADR 0022's cap of 36", which the MCP-count step below writes. Checked on 2026-11-09: against `origin/main` the command prints nothing; on this branch, before the renumber, it prints all 15 Telegram lines (`.env.example:97`, `CHANGELOG.md:14`, `CLAUDE.md:36, 44`, `_docs/MIGRATIONS.md:36`, `deploy/README.md` 218, 230, 250, 312, `docs/ARCHITECTURE.md` 37, 52, 115, 338, 355, 379). If main gained a new Lane B phrase after cd4455f, the command prints it: read every line it prints, and add the phrase to `F` only when it is about the MCP budget. Then, positively, `git grep -n -i "telegram" -- ':!.planning' | sed -e "$F" | grep "ADR 0022"` must print nothing as well.

**MCP count (rewrite the sentences, do not only change the numbers):** main has 32 tools under the cap of 36 (its ADR 0022 raised ADR 0019's 30). After the merge it is **33 under 36**. Set `test_mcp.py`'s count to 33 (keep main's cap 36 and its ADR 0022 docstring). Rewrite against main's wording: `CLAUDE.md`'s MCP line ("33 tools with a cap of 36 (ADR 0022 raised ADR 0019's 30 …); Phase 6 used its reserved slot"), `docs/ARCHITECTURE.md` MCP row, the CHANGELOG Phase 6 heading and its MCP bullet ("MCP goes from 32 to 33, inside ADR 0022's cap of 36"), and the Telegram ADR (now 0023): its Context ("MCP had 29 tools under the cap of 30 (ADR 0019)") and Decision ("MCP goes from 29 to 30 tools, inside ADR 0019's cap") must name 32 → 33 under ADR 0022's cap of 36. `_docs/MCP-SETUP.md`: "Всего 33 инструмента", and the per-category sentence must absorb 5.2's three roadmap tools as main lists them (count main's categories, then add `post_team_report` to the report group). Then run **main's** `api/src/tests/test_mcp_setup_doc.py` (it checks the tools' `read_only_hint` annotations against main's ADR 0022) against the merged tree: `post_team_report` is a write tool (never auto-approved, not read-only) and now takes `text_sha256`; it has never been run against that test.

**Review round 1 additions (on top of the lists above):**
- `_docs/MIGRATIONS.md`: the Naming line now says "(next: `0017`" as well as the count line: both become `0018`; the 0016 row's "Amended in place during the Phase 6 code review" sentence moves to the 0017 row unchanged.
- The Telegram ADR's title changed to "Telegram notifications from the bell over long polling" (IN-04): use it in main's index row for 0023, after main's 0022 row. The index's "next number" sentence now says "one above the last row" and needs no edit.
- New "ADR 0022" mentions of the Telegram ADR (all become ADR 0023): `.env.example` (the token comment's follow-up), `deploy/README.md` (four: the Telegram intro link, the A11 probe's "ADR 0022 follow-ups" and "record it in ADR 0022", the channel branch link), `docs/ARCHITECTURE.md` (security bullet's "ADR 0022 follow-up").
- Test docstrings in `api/src/tests/test_deploy_worker.py` name no migration or ADR number.

**Then rerun:** `alembic upgrade head && alembic check && alembic heads` (one head) on a temp DB, `pytest src/tests/test_migrations.py src/tests/test_doc_outline.py -q`, the full api suite, `npm --prefix ui test -- --run src/shared/lib/docAnchor`.

**`git grep` output at the time of the original writing (outside `.planning/`; stale line numbers, see above). After review round 1 the same commands print, for the Telegram lane only: `0022-telegram` in `CHANGELOG.md`, `deploy/README.md` (2), `docs/ARCHITECTURE.md`, `docs/adr/README.md`, `docAnchor.cases.json`; "ADR 0022" additionally in `.env.example` and `deploy/README.md` (4); "30 tools"-style counts in `CHANGELOG.md`, `CLAUDE.md`, `_docs/MCP-SETUP.md`, `api/src/tests/test_mcp.py`, `docs/ARCHITECTURE.md` (2) and the Telegram ADR (2; `docs/adr/0019-mcp-tool-budget-30.md` is history, leave it):**
```
$ git grep -n "0022-telegram"
CHANGELOG.md:14
deploy/README.md:213
docs/ARCHITECTURE.md:381
docs/adr/README.md:30
ui/src/shared/lib/docAnchor.cases.json:384

$ git grep -n "ADR 0022"
CHANGELOG.md:14
CLAUDE.md:36
CLAUDE.md:44
_docs/MIGRATIONS.md:36
deploy/README.md:213
docs/ARCHITECTURE.md:37
docs/ARCHITECTURE.md:52
docs/ARCHITECTURE.md:115
docs/ARCHITECTURE.md:338
docs/ARCHITECTURE.md:355
docs/ARCHITECTURE.md:381

$ git grep -n "0016_telegram"
CHANGELOG.md:14
CLAUDE.md:166
CLAUDE.md:229
_docs/MIGRATIONS.md:36
docs/ARCHITECTURE.md:18
docs/ARCHITECTURE.md:33

$ git grep -n -e "migration 0016" -e "0016)" -e "(0016" -e "in 0016" -e "0016 " -e '"0016"' -e "test_0016" -- api ':!api/openapi.json'
api/alembic/versions/0016_telegram.py:37
api/alembic/versions/0016_telegram.py:38
api/alembic/versions/0016_telegram.py:54
api/src/core/doc_outline.py:308          (ADR 0016 example, not the migration)
api/src/models/notification.py:17
api/src/models/notification.py:18
api/src/models/telegram.py:2
api/src/models/telegram.py:12
api/src/models/telegram.py:21
api/src/models/user.py:65
api/src/models/user.py:76
api/src/services/telegram_outbox_service.py:27
api/src/tests/test_docs_read.py:242,303,308,351,389   (ADR 0016, not the migration)
api/src/tests/test_migrations.py:21,1233,1243,1245,1322,1335,1336,1344  (+ header comment 1188)
api/src/tests/test_telegram_fanout.py:70
api/src/tests/test_telegram_outbox.py:60

$ git grep -n -e "0001..0016" -e "0017_<slug>" -e "migration 0016" -e "(0016)" -e "(0016," -e "0016 rebuil" -e "again in 0016" -e "in 0016" -- '*.md' ':!.planning'
CHANGELOG.md:3, 14
CLAUDE.md:17, 44, 78
_docs/MIGRATIONS.md:17, 114
docs/ARCHITECTURE.md:18, 33, 37, 52, 64, 65, 66
docs/adr/0022-telegram-notifications.md:23, 47
```
`.planning/` files (plans, CONTEXT, RESEARCH, PATTERNS, SUMMARYs) also name 0016 and 0022; they are history and need no change.

## UAT checklist (manual, at verify-work; live with @ulbi12_bot)
1. **Token in:** pipe `~/.ulbi/telegram-key` with the `deploy/README.md` "Telegram" recipe (never print it); the worker log shows `telegram: on`; the `/github` Status card shows "Telegram: on. …".
2. **Link the lead's own Telegram with the dev bot first** (local run, dev token in `api/.env`), then with the prod bot on the box: Settings → Telegram → Connect Telegram → Open Telegram → Start; the card shows "Connected as @…" and the bot replies "Connected to Ulbi Tracker as …".
3. **One DM:** `$DC exec api python -m src.cli telegram-test --username <the lead's username>` in the daytime (outside 22:00–09:00 Moscow); the test message arrives in the lead's Telegram. No bell notice is created.
4. **Bind «Еженедельные отчёты»:** first check its type on the chat's info page (members = a group, subscribers = a channel; `deploy/README.md` "Bind the team chat"). A channel never binds: bind its linked discussion group or a separate group instead. Then `/report/team` → Connect team chat → the startgroup link or `/bindchat@ulbi12_bot <token>` sent as the lead (not anonymous). Record whether the chat is a group, a supergroup, a forum topic or a channel (A26). A failed bind logs `telegram: team-chat bind refused: <reason> (<chat type>)` in the worker log.
5. **Preview, then post only with the lead's explicit go-ahead:** Post to team chat shows the exact parts; press Post only when the lead says so; the Posted line appears; a second Post of the same text is refused (`already_posted`).
6. **A11 probe:** on the dev bot, with the procedure in `deploy/README.md` "Telegram" ("The A11 probe"): 4000 and 4097 Cyrillic characters and 2049 emoji; record the three answers. Only a refused 4000 lowers `TELEGRAM_TEXT_BUDGET`.
7. **Token in no log:** the `deploy/README.md` "The token is in no log" recipe (counts the token's secret part in the worker, api and migrate logs from a mktemp file, never printing it): every count `0`, and `redacted: 0`.
8. **Scope:** create no teammate accounts and send no DMs to teammates; live DMs go only to the lead's own Telegram.
9. **Visual checks left by 06-06, 06-10, 06-13, 06-14** (320/375 px layouts of the Settings card, the Team chat line and modal, the Post buttons and modal, the `/users` `linked` tag, the `/github` Telegram line, dark theme): see those SUMMARYs' hand-offs.

## Hand-offs
- **Orchestrator (merge time):** the renumbering checklist above; STATE.md, ROADMAP.md and REQUIREMENTS.md were not touched (lane rule), so TG-01..TG-04 and the 06-15 progress row need the manual merge-time edit.
- **Follow-ups recorded in ADR 0022:** A20 httpx `<1` cap (needs a `pyproject`/lock change), channel posting, the A11 probe, failing queued parts on a team-chat unbind.
- **UI-SPEC owner (from 06-06):** with `TELEGRAM_QUIET_HOURS` empty, `quiet_hours` is null and the Settings card still shows the 22:00–09:00 fallback copy. Not changed here.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- Files: docs/adr/0022-telegram-notifications.md exists; the 7 modified files are in ef193dc and d3161c7.
- Commits: ef193dc and d3161c7 are ancestors of HEAD (2 commits since 8308154, measured).
- Acceptance: `^status: accepted` found; 5 `## ` headings; `0022-telegram-notifications.md` in docs/adr/README.md and docAnchor.cases.json; `^## Telegram$` and `TELEGRAM_BOT_TOKEN` in deploy/README.md; `post_team_report` in CLAUDE.md; `0001..0016` in CLAUDE.md and _docs/MIGRATIONS.md; "Phase 6: Telegram Notifications" in CHANGELOG.md; `grep -c telegram docs/ARCHITECTURE.md` 40 (baseline 4).
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched.
