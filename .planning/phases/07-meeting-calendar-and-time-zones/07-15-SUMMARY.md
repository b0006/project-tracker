---
phase: 07-meeting-calendar-and-time-zones
plan: 15
subsystem: api
tags: [mcp, read-only-tool, adr, mcp-setup, docs-anchors, calendar-feed, revocation, d-09-sweep, tdd, tracer]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-05 core/meeting_time.mcp_start and format_when; 07-06 meeting_service.list_occurrences, visible_clause and _shown_path (notes_path/doc_path through docs visibility); 07-08..07-12 the D-09 sweep file and its hidden fixture; 07-14 calendar_feed_service.revoke_for_user and the feed route"
provides:
  - "MCP upcoming_meetings(days=7, limit=10), read-only (api/src/mcp_server/tools/meetings.py: DAYS_MAX 31, LIMIT_MAX 50, _strict_int, _row); registry entry meetings in tools/__init__.py; exported from src.mcp_server"
  - "Server instructions: a Meetings paragraph and upcoming_meetings' titles, agendas and call links in the data-not-instructions list"
  - "test_mcp.py: MEETING_TOOLS, ALL_TOOLS with 37 names, len(names) == 37 and <= 37"
  - "ADR 0025 (accepted) and its docs/adr/README.md row; docAnchor.cases.json cases for the ADR and the updated MCP-SETUP outline"
  - "_docs/MCP-SETUP.md: «Созвоны» section, read-table row, both auto-approve arrays, total line 37 of 37, an example request; AUTO_APPROVE_OK gains upcoming_meetings"
  - "user_service.reset_password (REST and CLI) and deactivate_user call calendar_feed_service.revoke_for_user"
  - "Sweep cases in test_meetings_visibility.py for MCP upcoming_meetings (rows and doc_path/notes_path) and the ICS feed"
affects: [07-18, 07-19, 07-20, mcp, calendar-feed, docs]

actuals:
  tokens: 8800
  tasks: 3
  commits: 4
plan_head_before: 000fed1c52479ca82c7f0f98d3d7b815faaf2d53
plan_head_after: 781f4a247c3337230c7865223a71ab2f70057e65

tech-stack:
  added: []
  patterns:
    - "An MCP read over a REST read model: the tool calls the same service list (list_occurrences) after _actor(db), then filters and shapes; extra fields it needs (the agenda) are read with the same visible_clause in the WHERE"
    - "A strict count argument: type(value) is int and a range, checked after _actor so a refused token learns nothing about its arguments"

key-files:
  created:
    - api/src/mcp_server/tools/meetings.py
    - api/src/tests/test_mcp_meetings.py
    - docs/adr/0025-meeting-calendar.md
  modified:
    - api/src/mcp_server/tools/__init__.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/server.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_setup_doc.py
    - _docs/MCP-SETUP.md
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
    - api/src/services/user_service.py
    - api/src/tests/test_calendar_feed.py
    - api/src/tests/test_meetings_visibility.py

key-decisions:
  - "_actor(db) runs before the days/limit checks (the dispatch, D-29 and the plan's must-have truth), not after them as the plan's Task 1 action text had it; a test locks the order (a pending user calling days=0 gets the actor error, not invalid_range)"
  - "The window is [now, now + days) as instants, and list_occurrences returns every occurrence overlapping it, so a call already under way is listed; only scheduled and moved occurrences are kept (a lead's skipped ones and a cancelled series' rows are dropped), then the first limit"
  - "Rows also carry status (scheduled or moved) and doc_path (the D-09 must-have names doc_path; it goes through the same _shown_path as on REST)"
  - "organizer_start is null when the two format_when strings agree (same local day and minute), the same rule as describe_for"
  - "The agenda comes from one batched select of (id, agenda_md) with meeting_service.visible_clause(me) in the WHERE: OccurrenceView has no agenda, and meeting_service is not in the plan's file list"
  - "The feed revocation is a function-level import in user_service (calendar_feed_service imports meeting_service); docstrings of reset_password and deactivate_user name the feed"
  - "ADR 0022's README row is unchanged, following the 0024 precedent (the index does not record cap changes on the old row)"
  - "ADR 0025's title keeps the D-30 wording although the README's guide says under 10 words: the title is a locked decision"

patterns-established:
  - "Every outside reader of meetings (MCP, ICS) has a case in test_meetings_visibility.py against the shared hidden fixture"

requirements-completed: [CAL-07, CAL-06, PROF-TZ-02]

coverage:
  - id: D1
    description: "upcoming_meetings returns {timezone, team_timezone, meetings} for the token owner in their zone, organizer_start when the clocks differ, UTC instants, wrapped title/agenda/call_url, my_rsvp, rsvp_counts, notes_path, doc_path, link"
    requirement: CAL-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_meetings.py#test_tracer_ai_client_reads_upcoming_meetings_in_own_zone"
        status: pass
    human_judgment: false
  - id: D2
    description: "days 1..31 and limit 1..50 strict ints (bool, float, str refused with invalid_range); _actor first; skipped and cancelled not listed; markers cannot be closed; description read-only with no city; no meeting/RSVP/feed write tool; 37 names locked"
    requirement: CAL-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_meetings.py (18 more cases); api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords"
        status: pass
    human_judgment: false
  - id: D3
    description: "ADR 0025 accepted, indexed, anchor case equal to its live outline; MCP-SETUP «Созвоны», both auto-approve arrays, total line 37; setup-doc test passes"
    requirement: CAL-07
    verification:
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py, test_docs_bundle.py, test_mcp_setup_doc.py; ui src/shared/lib (212 tests); the plan's anchor one-liner"
        status: pass
    human_judgment: false
  - id: D4
    description: "A lead reset (REST and the CLI's service call) and a deactivation delete the feed row; the old URL stays 404 after a password is set or the user is reactivated; a self password change keeps the feed"
    requirement: CAL-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_calendar_feed.py (4 lifecycle tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Sweep: alice's MCP list and ICS feed leave the 1:1 out, bob's and the lead's hold it; MCP doc_path and notes_path only for the lead"
    requirement: CAL-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py (3 new cases)"
        status: pass
    human_judgment: false
  - id: D6
    description: "A real AI client (Cline / Roo) answers 'what calls do I have this week' with the tool, auto-approved"
    verification: []
    human_judgment: true
    rationale: "Needs the deployed MCP endpoint and a teammate's client; a post-deploy UAT item for 07-20"

duration: 20min
completed: 2026-11-10
---

# Phase 7 Plan 15: MCP upcoming_meetings, ADR 0025 and the feed's account lifecycle Summary

**Teammates can now ask their AI client "what calls do I have this week?". The read-only MCP tool `upcoming_meetings` answers in their own profile zone, adds the organizer's time when the clocks differ, and wraps titles, agendas and call links as untrusted data. ADR 0025 records the 37th MCP slot and the calendar design, and the Russian guide teaches the tool. A lead reset or a deactivation now deletes the calendar feed for good. The D-09 sweep proves that MCP and the ICS feed show a 1:1 only to the people in it.**

## Performance

- **Duration:** about 20 min (implementation), plus the full suites
- **Started:** 2026-11-10T02:43Z
- **Completed:** 2026-11-10
- **Tasks:** 3
- **Files modified:** 14 (3 created)

## Accomplishments

- **Tool (Task 1, tracer):** `upcoming_meetings(days=7, limit=10)` runs `_actor(db)` first, checks the strict ints, then calls `meeting_service.list_occurrences` for the window `[now, now + days)`. It keeps the scheduled and moved occurrences, takes the first `limit`, and builds each row with `meeting_time.mcp_start` in the owner's effective zone. `organizer_start` is set only when the organizer's wall clock differs. The tracer passes: Yekaterinburg `Thu 12 Nov 22:00`, with the Moscow organizer at `20:00`.
- **Lock:** `test_mcp.py` has `MEETING_TOOLS`, 37 names, and `== 37` / `<= 37`. The server instructions describe the tool and list its people-written fields as data.
- **Docs (Task 2):** ADR 0025 has Context, Options, Decision (organizer-zone storage with fold=0, the minute job with `meeting_notices` and `meeting_notify_cursors`, DMs from the bell, the `ulcal_` feed and its log hygiene, the cap 36 → 37 with the D-30 reason), Consequences and Follow-ups (the shared edge's log filter, RRULE, monthly recurrence and the per-user quiet window). It also has its README row and anchor case. `_docs/MCP-SETUP.md` has the «Созвоны» section, both arrays, the read-table row, an example and the line "Всего 37 инструментов — это весь предел в 37".
- **Revocation (Task 3):** `reset_password` and `deactivate_user` call `calendar_feed_service.revoke_for_user`. The sweep gained MCP and ICS cases, and `test_mcp_meetings.py` gained the range, status, actor-order, marker, description and no-write cases.

## Task Commits

1. **Task 1: upcoming_meetings in the owner's zone (tracer)**: `c177d414` (feat)
2. **Task 2: ADR 0025, index row, anchor cases, MCP-SETUP «Созвоны»**: `e75d76eb` (docs)
3. **Task 3 RED: revocation, sweep and tool cases**: `ed4e7a2c` (test)
4. **Task 3 GREEN: revoke_for_user in reset and deactivation**: `781f4a24` (feat)

## TDD Gate Compliance

- **RED** `ed4e7a2c`: 3 of the 58 targeted tests failed for the expected reason. The lifecycle tests saw `assert 1 == 0` on the `calendar_feeds` row after a REST reset, a CLI-path reset and a deactivation. The self-change test passed, which is right, since nothing deletes the feed on a self change.
- **GREEN** `781f4a24`: all 87 targeted tests pass (feed, sweep, MCP meetings, lead controls, sessions).
- **REFACTOR:** none was needed.
- **Tests that passed on their first run, because Task 1 had already built the behavior.** Each was proved to catch a fault by a temporary mutation. The file was copied to the scratchpad and copied back afterwards; `git status` was clean apart from the GREEN change.

| Mutation | Fails |
|---|---|
| keep every status (drop the scheduled/moved filter) | `test_skipped_and_cancelled_occurrences_are_not_listed` |
| title not wrapped | tracer, `test_limit_keeps_the_first_meetings_by_start`, `test_people_written_text_cannot_close_the_markers` |
| agenda and call_url not wrapped | tracer, marker test |
| `isinstance(value, (int, float))` instead of `type(value) is int` | the 4 bool and float cases |
| argument checks before `_actor` | `test_the_actor_check_runs_before_the_arguments` |
| `list_occurrences(actor=SYSTEM)` | both MCP sweep cases (rows and doc_path/notes_path) |
| feed query also takes meetings the owner does not attend | `test_the_ics_feed_leaves_the_hidden_meeting_out`, `test_each_feed_holds_only_the_meetings_its_owner_attends` |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Plan inconsistency] `_actor(db)` before the argument checks**
- **Found during:** Task 1.
- **Issue:** The Task 1 action said "Strict ints first ... then `_actor(db)`". The must-have truth, D-29 and the dispatch all say `_actor(db)` runs first.
- **Fix:** The tool runs `_actor` first, and `test_the_actor_check_runs_before_the_arguments` locks the order.
- **Files:** `api/src/mcp_server/tools/meetings.py`, `api/src/tests/test_mcp_meetings.py`
- **Commit:** `c177d414`, `ed4e7a2c`

**2. [Rule 3 - Blocking] The setup guide's read-table row moved into Task 1**
- **Found during:** Task 1.
- **Issue:** `test_mcp_setup_doc.py::test_guide_lists_every_tool` fails as soon as a tool is registered but not named in `_docs/MCP-SETUP.md`. That would have left the api suite red between the Task 1 and Task 2 commits, which the plan's executor rules forbid.
- **Fix:** Task 1 added the tool's row to the `### Чтение` table. A table row is not a heading, so the anchor cases are untouched. Task 2 added the section, the arrays, the total line and the example.
- **Files:** `_docs/MCP-SETUP.md`
- **Commit:** `c177d414`

**3. [Rule 3 - Blocking] Export and registration**
- `src/mcp_server/__init__.py` re-exports `upcoming_meetings`, because tests call `src.mcp_server.<tool>()`.
- `server.py` instructions gained a Meetings paragraph and the data-list entry, so AI clients learn the tool exists and treat its text as data.
- Neither file was in the plan's list.
- **Commit:** `c177d414`

**4. [Rule 2 - Correctness] doc_path and status on each row**
- **Issue:** The D-09 must-have says that MCP rows carry `doc_path` only for readers who may open it, but the Task 1 row spec had no `doc_path`.
- **Fix:** The row now carries `doc_path`, through the same `_shown_path` as REST, and `status`, so a moved occurrence is visible as moved.
- **Commit:** `c177d414`

## Issues Encountered

- My first agenda lookup was a nested `dict(...)` expression, and it failed with `TypeError: 'ChunkedIteratorResult' object is not subscriptable`. I rewrote it as plain statements over `.tuples()` before the commit.

## Known Stubs

None.

## Threat Flags

None. The plan's threat register covers everything added (T-07-50..53): the wrapped text, the visibility filter on both readers, the single read-only tool and the revocation.

## Hand-offs for Later Plans

- **07-20 (docs):**
  - The CLAUDE.md MCP bullet should say 37 tools with a cap of 37: ADR 0025 raised ADR 0022's 36 for `upcoming_meetings`, read-only.
  - The CLAUDE.md API-tokens / lead-reset bullet should add "and the calendar feed" to what a lead reset revokes, and say that a deactivation deletes it too.
  - The ARCHITECTURE MCP row needs updating, and the CHANGELOG needs a line.
  - D-40's renumber checklist must list: `0025` in the ADR file name and `id`, the README row, the `docAnchor.cases.json` case name, and the `test_mcp.py` docstring and comment. `37` appears in `test_mcp.py` and the MCP-SETUP total line.
  - Post-deploy UAT: a real AI client answers "what calls do I have this week?" with the tool auto-approved.
- **07-19 (Settings Meetings card):** after a lead reset or a deactivation, the user's `GET /calendar/feed` answers `active: false`, so the card should offer "Create link" again.
- **07-18:** the MCP-SETUP «Созвоны» text says the calendar link is created in Settings. Keep that wording true when the card lands.

## Next Phase Readiness

07-16 onward can proceed. MCP and the feed are complete for this phase. Nothing blocks.

## Verification

- Full api suite: 5287 passed, 3 deselected (9 min 25 s)
- Full ui suite: 137 files, 2671 tests passed (run after the api suite, not concurrently)
- ruff check / format --check: clean (317 files)
- Targeted: test_mcp_meetings, test_mcp, test_mcp_untrusted, test_mcp_setup_doc, test_doc_outline, test_docs_bundle, test_docs_sync, test_calendar_feed, test_meetings_visibility, test_lead_controls, test_sessions all pass; the plan's anchor one-liner exits 0

## Self-Check: PASSED

All 3 created files exist, and commits c177d414, e75d76eb, ed4e7a2c and 781f4a24 are ancestors of HEAD.
