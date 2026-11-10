---
phase: 07-meeting-calendar-and-time-zones
plan: 20
subsystem: docs
tags: [docs, architecture, claude-md, migrations, changelog, runbook, env, d-40, renumber, uat, schema-gate]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01..07-19: the zone rule and GET /meta/timezones, create-user --timezone, whoami's timezone/team_timezone, the meeting service and routes, the meeting_notify job with its cursors and ledger, the five meeting reasons and the notifications rebuild, the Telegram expires_at / quiet_bypass columns, the calendar feed and its log filters, upcoming_meetings and ADR 0025 (MCP 37 of 37), the UI slices"
provides:
  - "docs/ARCHITECTURE.md as built for Phase 7: Components rows Time zones, Meetings, Meeting notices, Calendar feed; MCP 37 of 37 (ADR 0025); migrations 0001..0020, next 0021; data model rows; flows 27-29; rules 31-33; security bullets; the edge log gap; Phase 7 in Extended by and Deviations"
  - "The ARCHITECTURE docAnchor case with 27-time-zones, 28-a-lead-creates-a-meeting-notice-reminder-dm, 29-calendar-subscription-ics"
  - "CLAUDE.md: Time zones line, Meetings bullet, MCP 37/37, the two public routes, eight event-less reasons, meeting_notify in JOBS, meeting DMs, a Meetings hard invariant, migrations 0001..0020 / next 0021_<slug>.py, the commands, 14 key-file rows"
  - "_docs/MIGRATIONS.md (twenty migrations, the 0020_calendar row, next 0021), CHANGELOG Unreleased Phase 7 entry, .env.example and the deploy/README.md 'Meetings' section"
  - "core/errors.py docstring lists every meeting code of D-35"
  - "07-UI-SPEC.md DST backstop lines amended to A1"
  - "The rebase-and-renumber checklist and the post-deploy UAT list (below)"
affects: [merge, rebase, deploy, 07-UAT]

actuals:
  tokens: 27000
  tasks: 3
  commits: 2
plan_head_before: b9f817e0e935e6fe348831ecbdc0f21b74277c72
plan_head_after: 05e91ae609c1b96adc0faf23aaa80d859f3a6702

tech-stack:
  added: []
  patterns:
    - "Docs edits by an exact-match replace script (each anchor must match exactly once, else the script stops), so a moved line fails loudly instead of editing the wrong place"

key-files:
  created: []
  modified:
    - docs/ARCHITECTURE.md
    - ui/src/shared/lib/docAnchor.cases.json
    - CLAUDE.md
    - _docs/MIGRATIONS.md
    - CHANGELOG.md
    - .env.example
    - deploy/README.md
    - api/src/core/errors.py
    - api/src/tests/test_mcp.py
    - .planning/phases/07-meeting-calendar-and-time-zones/07-UI-SPEC.md

key-decisions:
  - "The three optional keys are named in deploy/README.md only in the new Meetings section's table (3 lines), so the plan's grep -c = 3 holds; the worker paragraph mentions the job without key names"
  - "Data model rows name no migration number (they say 'Phase 7'), so the D-40 renumber touches only the range, the Data model 'last' line and the Models row"
  - "ARCHITECTURE rule 19 (the notify_user rule) was stale at 'two event-less reasons'; it now names all eight"
  - "test_mcp.py's docstring said '36 of 36' (history), which the D-40 stale-string gate forbids; reworded to 'reached the cap of 36' with no meaning change"

patterns-established: []

requirements-completed: [PROF-TZ-01, PROF-TZ-02, CAL-01, CAL-02, CAL-03, CAL-04, CAL-05, CAL-06, CAL-07]

coverage:
  - id: D1
    description: "ARCHITECTURE describes the phase as built, and its docAnchor case equals the live outline"
    verification:
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py, test_docs_bundle.py; ui src/shared/lib vitest; the plan's outline one-liner over ARCHITECTURE, MCP-SETUP and ADR 0025"
        status: pass
    human_judgment: false
  - id: D2
    description: "D-40 number gates: 0025 only in the six allowed files, \"0020\" under api/ only in the migration, 0021_ in the three docs, no stale 0019/36-tool strings"
    verification:
      - kind: other
        ref: "Task 2 verify commands 2 and 3"
        status: pass
    human_judgment: false
  - id: D3
    description: "[BLOCKING] schema and contract gate plus every suite"
    verification:
      - kind: integration
        ref: "fresh-DB alembic upgrade/check/one head/downgrade 0019/upgrade/check; export_openapi + codegen no diff; pytest 5287 passed; load 3 passed; ruff clean; vitest 2951 passed; build; lint"
        status: pass
    human_judgment: false
  - id: D4
    description: "Post-deploy UAT list (real calendar clients, 320/375 px layouts, Telegram bypass, AI client, keyboard RSVP, edge request)"
    verification: []
    human_judgment: true
    rationale: "Needs the deployed app, real Google/Apple/Outlook accounts, a phone-width real browser, a linked Telegram and an AI client"

duration: 25min
completed: 2026-11-10
---

# Phase 7 Plan 20: Docs close-out, D-40 gates and the final [BLOCKING] gate Summary

**ARCHITECTURE, CLAUDE.md, MIGRATIONS, the CHANGELOG, the env docs and a new deploy "Meetings" runbook now describe time zones, the meeting calendar, the minute notify job, Telegram meeting DMs and the tokenized ICS feed as built (MCP 37 of 37, migrations 0001..0020, next 0021). The numbers sit only where D-40 allows, and the whole phase passes the fresh-DB schema gate, the contract check and every suite.**

## Performance

- **Duration:** about 25 min (the api suite took 8 min 11 s of it)
- **Started:** 2026-11-10T05:02:20Z
- **Completed:** 2026-11-10T05:25:24Z
- **Tasks:** 3 (Task 3 is gates only, with no file change)
- **Files modified:** 10

## Accomplishments

- **docs/ARCHITECTURE.md:**
  - The intro now says "State as of Phase 7".
  - Components: REST rows for `meta.py`, `meetings.py` and `calendar_feed.py`. The core kernel gains `timezones`, `recurrence`, `meeting_time` and `ics`, and the services row the three new services.
  - MCP row: `tools/meetings.py`, whoami's `timezone`, and "37 MCP tools in total, the whole cap of 37 set by ADR 0025". The CLI row gains `--timezone` and `meetings-doc-note`. The Models row covers `0001`..`0020` ("Phase 7: `0020_calendar`", next `0021_<slug>.py`).
  - Four new rows: Time zones, Meetings, Meeting notices and Calendar feed. The generated client gains the `meta` and `meetings` tags and the meeting cache tags; the UI nginx row gains the calendar location; the worker row gains `meeting_notify`. "Extended by" names Phase 7.
  - Data model: the users, notifications, scheduled_runs and outbound_telegram rows are extended, and nine new table rows are added.
  - Flows 11 and 22 are updated, and flows 27-29 are new.
  - Deploy topology gains a Meetings bullet, rule 19 is fixed, and rules 31-33 are new. The security model gains three bullets and Known gaps five, including the edge log filter (A12). Deviations links ADR 0025.
- **docAnchor case:** the three flow headings and their anchors now sit between flow 26 and `deploy-topology`.
- **CLAUDE.md:**
  - Every item of the plan's truth is in.
  - It also has a Meetings hard invariant (T-07-67) and the deploy section's meeting keys and edge request.
  - The lead-reset and deactivation lines now include the calendar feed.
- **_docs/MIGRATIONS.md:** "Twenty migrations", the `0020_calendar` row and next `0021` in both places.
- **CHANGELOG:** the `## Unreleased — Phase 7: Meeting Calendar and Time Zones (migration 0020; MCP 37 of 37)` entry, above Phase 5.4's. It names the ADR by its title only.
- **.env.example and deploy/README.md:** the three keys with their defaults (no values). The README gets a `## Meetings` section with:
  - the keys table;
  - `$DC exec api python -m src.cli meetings-doc-note --as <lead>`, which also creates `meetings/template`, does nothing on a second run, and refuses if `meetings` is missing;
  - the request to the edge owner to redact `/api/v1/calendar/` (never edit the edge);
  - the note on calendar refresh.
- **Hand-offs from 07-08 and 07-09, done here:** the `core/errors.py` docstring now lists `stale_meeting`, `meeting_cancelled`, `occurrence_past`, `not_an_attendee`, `notes_template_missing`, `unknown_occurrence`, `invalid_occurrence_move`, `invalid_rsvp`, and `revision_required` for meetings.
- **07-UI-SPEC.md:** both DST lines (the Move preview rule and the backstop row) now use A1's wording ("the time the server stores", 02:30 → 03:30 Berlin) instead of D-13's "first valid minute".

## Task Commits

1. **Task 1 (tracer): ARCHITECTURE and its anchor case.** `2d841222` (docs). Tracer gate: auto-advance was off, `human_verify_mode` was end-of-phase and the verify was automated only. I re-ran it after the commit (123 pytest, 216 vitest, the outline one-liner) and it passed, so I went on to the next tasks without a checkpoint.
2. **Task 2: CLAUDE.md, MIGRATIONS, CHANGELOG, env docs, runbook, errors docstring, test_mcp docstring, UI-SPEC.** `05e91ae6` (docs).
3. **Task 3: [BLOCKING] final gates.** No commit: no file changed, and the contract had no diff.

## Verification (Task 3, on the committed tree at 05e91ae6)

- **Schema:** on a fresh file DB:
  - `alembic upgrade head` ran;
  - `alembic check` said "No new upgrade operations detected.";
  - there is exactly one head;
  - `downgrade 0019`, then `upgrade head`, then `alembic check` were clean again.
- **Contract:** `export_openapi` plus `npm run codegen`, then `git diff --exit-code` on `api/openapi.json` and `ui/src/shared/api/generated`: no diff.
- **Full api suite:** **5287 passed**, 3 deselected, in 8 min 11 s. That is above the 4226 required.
- **Load test:** 3 passed in 28 s.
- **Ruff 0.17.2:** `check` is clean and `format --check` reports 317 files already formatted.
- **Full UI suite** (run after the api suite, not at the same time): 144 files, **2951 passed**. That is above the 2580 required, and the TzPage flake did not show up.
- **`npm run build`:** clean, no `error TS`.
- **`npm run lint`:** clean.
- **Task 2 gates:**
  - the word 0025 appears in exactly the six allowed files;
  - `"0020"` under `api/` appears only in `0020_calendar.py`;
  - `0021_` appears in exactly the three docs;
  - the stale-string grep is empty.
- **Task 2 pytest:** `test_doc_outline`, `test_docs_bundle`, `test_mcp_setup_doc` and `test_mcp`: 149 passed. These also pass: `test_deploy_worker`, `test_layering`, `test_compose_worker`, `test_settings_guard`, `test_docs_sync`, `test_docs_read` and `test_tz_import`.
- **Acceptance greps:** all hit.
  - CLAUDE.md:
    - `0021_<slug>.py`;
    - `0001..0020` ×2;
    - latest `0020_calendar.py`;
    - ADR 0025;
    - `meeting_reminder`;
    - both public routes;
    - `meetings-doc-note`, also in the README.
  - The two MIGRATIONS lines.
  - The CHANGELOG title, above Phase 5.4's.
  - The key count of 3 in both `.env.example` and `deploy/README.md`.

## Decisions Made

See key-decisions in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical docs] The meeting codes in `core/errors.py`**
- **Found during:** Task 2.
- **Issue:** the 07-08 and 07-09 SUMMARYs, and the dispatch, flagged that the 07-07..07-09 codes were missing from the `core/errors.py` code catalog (the contract's docstring).
- **Fix:** I added those codes to the docstring. No code changed.
- **Files:** `api/src/core/errors.py`.
- **Commit:** `05e91ae6`.

**2. [Rule 1 - Bug, docs] A blank line broke the ARCHITECTURE data model table**
- **Found during:** Task 1.
- **Issue:** a stray blank line between `daily_post_tickets` and `telegram_link_tokens` ended the table early. The three Telegram rows, and now the new meeting rows, rendered as plain text.
- **Fix:** I removed the blank line.
- **Files:** `docs/ARCHITECTURE.md`.
- **Commit:** `2d841222`.

**3. [Rule 3 - Gate named the file] The `test_mcp.py` docstring**
- **Found during:** Task 2.
- **Issue:** the Task 2 stale-string gate matched "36 of 36" in this docstring, so I reworded it there. That file is not in the plan's `files_modified`, but the gate names it.
- **Commit:** `05e91ae6`.

**4. [Scope, dispatch] The 07-UI-SPEC DST lines**
- **Found during:** Task 2.
- **Issue:** the dispatch asked me to amend 07-UI-SPEC.md's DST backstop line to A1's wording. I amended that line and the Move-preview rule line, which had the same D-13 wording. The plan's `files_modified` does not list it.
- **Commit:** `05e91ae6`.

No other deviations. STATE.md, ROADMAP.md and REQUIREMENTS.md are untouched, as is `deploy/edge/`. No secrets, tokens or values are in any doc; feed URLs appear only as `/api/v1/calendar/<token>.ics` or `{token}`.

## Known Stubs

None.

## Threat Flags

None. The plan's threat register covers this plan:
- **T-07-66:** key names and defaults only, and no token-shaped URL.
- **T-07-67:** CLAUDE.md states `require_lead` first, the 404 rule, that there are no MCP writes, and what the feed carries and how it is revoked.
- **T-07-68:** the number gates and the checklist below.
- **T-07-SC:** no package was added.

## Rebase and renumber checklist (Lane 7, for the orchestrator, D-40)

These are the current numbers on `lane-7/calendar`. The branch is based on `origin/main` 6443ee7d, where the migration head is `0019_daily`, the ADR head is 0024, and MCP has 36 tools with a cap of 36.
- Migration **0020** (`0020_calendar.py`, `revision = "0020"`, `down_revision = "0019"`).
- ADR **0025**.
- Request flows **27-29** and rules **31-33** in `docs/ARCHITECTURE.md`.
- MCP **37** tools with a cap of **37**.

If main moved, rebase onto it and walk this list. Then rerun this plan's Task 2 and Task 3 gates with the new numbers substituted.

- **Migration number and parent:**
  - In `api/alembic/versions/0020_calendar.py`: the file name, `revision`, and `down_revision` (the head it lands on).
  - Tests find it by slug, so their globs need no renumber:
    - `test_migrations.py` `_calendar_migration()` globs `*_calendar.py`, and `test_layering.py` `_check_migration_path()` does too;
    - `test_migrations.py` pins the 0019 flow tests through `FLOW_REV` / `FLOW_PREV`, read from `*_daily.py` (they stay).
  - CHECK texts:
    - `_CHECK_PREV` in 0020 must equal the CHECK text at the new `down_revision`;
    - `_CHECK_CALENDAR` must keep every reason that text allows, plus the five meeting reasons;
    - the model's CHECK text must equal `_CHECK_CALENDAR`.
  - Docs:
    - `CLAUDE.md`: the file-map range `0001..NNNN`, the migrations bullet ("Migrations `0001..NNNN` exist", "0020 `calendar`: …", "0019 and 0020 rebuilt it", "Next revision is `NNNN+1_<slug>.py`") and "Migrations (latest `NNNN_calendar.py`)";
    - `docs/ARCHITECTURE.md`: the Models + migrations row ("`0001`..`0020`", "Phase 7: `0020_calendar`", "Next revision `0021_<slug>.py`") and the Data model line ("last `api/alembic/versions/0020_calendar.py` (next `0021_<slug>.py`)");
    - `_docs/MIGRATIONS.md`: the count word ("Twenty"), the range, the `0020_calendar` row (it also says "the 0019 release's code" and "restores 0019's CHECK text"), and the next revision in both places;
    - the CHANGELOG entry title ("migration 0020").
  - The final gates' `downgrade 0019` becomes the new parent.
- **Notifications rebuild:** if another lane rebuilt `notifications` after 0019 (new reasons or columns):
  - keep its columns and reasons in 0020's `_CHECK_PREV` / `_CHECK_CALENDAR` and in `models/notification.py`;
  - make the `test_layering.py` reasons set the union;
  - update the "eight event-less reasons" count in CLAUDE.md (the `notify_user` invariant) and in ARCHITECTURE (rule 19, the notifications row).
- **Test infrastructure merges (keep both sides):**
  - `api/src/tests/conftest.py` `_truncate`: this phase adds `calendar_feeds`, `meeting_notices`, `meeting_notify_cursors`, `meeting_changes`, `meeting_occurrence_notes`, `meeting_rsvps`, `meeting_exceptions`, `meeting_attendees` and `meetings`, before `users`;
  - `_APPEND_ONLY_TRIGGERS` / `_APPEND_ONLY_DDL` (`meeting_changes_no_update`, `_no_delete`);
  - `test_migrations.py` (`CAL_TABLES`, `CAL_TRIGGERS`, `HEAD` from `*_calendar.py`);
  - `test_layering.py` (the reasons set).
- **ADR number:**
  - `docs/adr/0025-meeting-calendar.md` (file name and `id`);
  - `docs/adr/README.md` (the index row);
  - `ui/src/shared/lib/docAnchor.cases.json` (the case name);
  - `CLAUDE.md` (the MCP bullet "ADR 0025 raised…" and the Meetings bullet "ADR 0025");
  - `docs/ARCHITECTURE.md`: the MCP row (two links) and the Deviations link;
  - the `api/src/tests/test_mcp.py` docstring.
  - Another lane's ADRs take the numbers before this one. A duplicate number makes the docs sync fail closed.
- **MCP count and cap:**
  - `api/src/tests/test_mcp.py`: `ALL_TOOLS` is the union of every lane's tools, `len(names) == N`, `<= cap`.
  - ADR 0025's cap: 37 = 36 + this phase's one tool. If another lane also raised the cap, re-decide the number in one ADR and keep both reasons.
  - `_docs/MCP-SETUP.md`: the total line "Всего N инструментов — это весь предел в N", every section, the union of the auto-approve arrays, and its docAnchor case.
  - `test_mcp_setup_doc.py` `AUTO_APPROVE_OK`: every read tool of every lane.
  - The counts in `CLAUDE.md` ("37 tools with a cap of 37"), `docs/ARCHITECTURE.md` ("37 MCP tools in total, the whole cap of 37") and the CHANGELOG (title "MCP 37 of 37", body "from 36 to 37").
- **Request flows and rules:**
  - `### 27.`–`### 29.` in `docs/ARCHITECTURE.md` follow flow 26. If another lane adds flows, renumber these three, their anchors in the ARCHITECTURE docAnchor case, and the in-doc links `#27-time-zones`, `#28-a-lead-creates-a-meeting-notice-reminder-dm` and `#29-calendar-subscription-ics` (Components rows). Task 1's outline gate and `test_doc_outline` check them.
  - The CLAUDE.md Meetings bullet ("flows 28-29") and Time zones line ("flow 27") cite the numbers too, as do the ARCHITECTURE Components rows, flow 22 ("flow 28") and the CHANGELOG ("request flows 27 to 29").
  - Rules 31-33 follow rule 30.
- **Worker jobs:**
  - `api/src/tests/test_github_status.py`: the expected list is the union in registry order, with `meeting_notify` right after `daily_reminder`.
  - `docs_sync` stays last (`test_docs_sync.py`).
  - The CLAUDE.md worker bullet lists every job.
- **Public routes:**
  - `api/src/tests/test_forced_change.py` `ALLOWED_FOR_PENDING` keeps every lane's rows (`/api/v1/meta/timezones` and `/api/v1/calendar/{token}.ics` here);
  - CLAUDE.md's public list (its intro now says "plus the two Phase 7 routes");
  - `api/src/main.py` `_TOKEN_PATHS` / `_DropTokenPaths` and `ui/nginx.conf` keep every secret-path rule.
- **Contract:**
  - Re-export `api/openapi.json` and rerun `npm --prefix ui run codegen` after the rebase. Never merge the generated client by hand.
  - `ui/openapi-config.mjs` keeps every lane's tags (`meta` and `meetings` here).
  - `ui/src/shared/api/rtkApi.ts` `tagTypes` is the union (`Meetings`, `Meeting`, `Occurrence`, `MeetingPrefs` and `CalendarFeed` here).
- **Env and deploy docs:**
  - `.env.example` and `deploy/README.md` keep every lane's keys and sections.
  - The README's `## Meetings` sits between "WIP limits and the daily" and "GitHub".
  - CLAUDE.md's Deploy paragraph names the meeting keys.
- **errors.py docstring:** keep both lanes' code lists in `api/src/core/errors.py` (409 and 422 sections).
- **Planning files** (a hand edit at merge time by the orchestrator):
  - `.planning/STATE.md`;
  - `.planning/ROADMAP.md` (the Phase 7 plans list and status);
  - `.planning/REQUIREMENTS.md`: the status of PROF-TZ-01..02 and CAL-01..07, and the MCP note (Phase 7 adds `upcoming_meetings`, ADR 0025).

## Post-deploy UAT (human, for 07-UAT.md)

1. **Docs note:** run `python -m src.cli meetings-doc-note --as <lead>` in the api container (the `$DC exec api …` form is in `deploy/README.md` "Meetings").
   - Docs `meetings` shows the note at the top, and `meetings/template` exists.
   - Run it again: there is no new version.
2. **Real calendar clients:** subscribe a real Google Calendar, Apple Calendar and Outlook account to a teammate's feed (D-28). Settings → Meetings → Subscribe; the Google button uses `/calendar/r?cid=`.
   - Wait for each client's refresh (Google: hours to a day, A16).
   - Check the times, a moved occurrence and a cancelled one (A11).
   - Check that a lead password reset or a deactivation turns the card back to "Create link" (`active: false`), and that the old URL is 404.
3. **At 320 px and 375 px:** no screen scrolls sideways, and long titles and reasons wrap.
   - **`/meetings` (07-16):**
     - Week with many meetings and many case-4 lines;
     - a 120-character unbroken title;
     - Agenda;
     - Join and Join now at the start window;
     - closing the device-zone hint.
   - **The Drawer (07-17):** a 120-character title and a 300-character reason, in the Drawer and in rows; markup in a title or reason inside toasts.
   - **The lead's form and the Move modal (07-18):**
     - the form Drawer is full width, with Date, Start time and Time zone stacked;
     - the Manage buttons stack full width;
     - the Move modal fits.
   - **My work card (07-19):** rows with a 120-character unbroken title.
   - **Settings → Meetings (07-19):**
     - the buttons stack full width;
     - the reveal's quick buttons stack and its URL wraps;
     - the reveal puts focus on **Copy link**, and AntD's Modal does not take it back.
   - **Bell (07-19):** rows with a 300-character reason and a long name.
   - **Zone fields (07-04):** `/group12` with the zone field, and the Users page Time zone modal, including focus and Esc in a real browser.
4. **Zone picker in real browsers (07-03):** real Chrome and Safari `Intl` lists and short names match the server list (the picker shows no unknown zone).
5. **DST in a real browser (07-18):**
   - A weekly 20:00 Europe/Berlin series previews "Thu 20:00 Berlin" on both sides of 2026-10-25.
   - A move to 02:30 on 2027-03-28 previews "New time: Sun 28 Mar 2027 03:30 Berlin." (A1).
   - The orphaned toast for a single hidden item reads "1 answer no longer matches a date, so it's hidden.".
   - Opening the form focuses Title. After Edit series, closing the form returns focus to the row's title link.
6. **Telegram:**
   - A linked teammate receives a meeting DM in their own zone.
   - With the bypass on, the 15-minute reminder arrives during quiet hours; with it off, it does not.
   - A DM that is still waiting at the start never arrives.
7. **Edge request:** ask the edge owner to add `/api/v1/calendar/` to the edge's log redaction. Until then this is an accepted risk (A12).
8. **AI client:**
   - It calls `upcoming_meetings` and `whoami` for a teammate outside MSK.
   - It answers "what calls do I have this week?" with the tool auto-approved (07-15).
9. **Keyboard RSVP and a page left open:**
   - Arrows send nothing until Space, Enter or blur. Check in Chrome that arrow selection fires the unflagged click the rule relies on (07-17).
   - Leave the page open across a call's start and end: Join → Join now → Now → past.
10. **Bell Join window (07-19):** for a 15-minute reminder of a meeting longer than an hour, Join leaves the bell an hour after the start. Decide whether that is acceptable. The optional server follow-up is to add `duration_min` to `NotificationMeeting`; it is listed in ARCHITECTURE Known gaps.

## Next Phase Readiness

Phase 7's code, docs and gates are complete. Before the merge, rebase onto `origin/main` and walk the checklist above. Deploy only when the lead asks. After the deploy, run the UAT list.

## Self-Check: PASSED

- All 10 modified files exist on disk.
- Commits `2d841222` and `05e91ae6` are ancestors of HEAD.
- Task 3's gates were re-run on the committed tree, and all pass.
