---
phase: 07-meeting-calendar-and-time-zones
plan: 05
subsystem: api
tags: [recurrence, dst, zoneinfo, ics, rfc5545, wording, pure-core, tdd, golden-file]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01 core/timezones (ACCEPTED, normalise_zone): the only zone names recurrence and wording ever receive"
provides:
  - "core/recurrence: RECURRENCES, STEP_DAYS, MAX_OCCURRENCES, MAX_WINDOW, LOCAL_RE, SeriesRule, ExceptionRule, Occurrence, parse_local, format_local, to_utc, wall, original_dates, is_original_date, expand, occurrence_on, next_occurrences"
  - "core/meeting_time: WEEKDAYS, MONTHS, ZONE_ABBREVIATIONS, _LETTER_NAMES, zone_label, format_day, format_when, describe_for, mcp_start"
  - "core/ics: PRODID, CAL_NAME, UID_DOMAIN, DESCRIPTION_MAX, IcsEvent, escape_text, fold, format_utc, plain_text, event_uid, render_calendar"
  - "tests/fixtures/calendar_golden.ics (CRLF golden) and tests/fixtures/intl_zone_short_names.json (en-US Intl short names, ICU 79.1, for every accepted zone)"
affects: [07-06, 07-07, 07-13, 07-14, 07-15, meeting-service, telegram-format, calendar-feed, mcp-meetings]

actuals:
  tokens: 23000
  tasks: 3
  commits: 5
plan_head_before: 0cede3650e0da03de6b7cc9486bed6fb819193c1
plan_head_after: fc99779ff67bc9dc12064714bdb9b065a65d8c21

tech-stack:
  added: []
  patterns:
    - "Expansion jumps to the window with one division (k = max(0, (lo - first).days // step)); a sys.settrace line counter proves it for a series from year 1"
    - "Overlap window rule: an occurrence is inside when end > window start and start < window end"
    - "Server wording cross-checked against a committed probe of the browser's Intl output, so tzdata or ICU drift fails a test"
    - "ICS golden fixture written in binary from the renderer and compared as bytes; a strict hand parser in the test stands in for an ICS library"

key-files:
  created:
    - api/src/core/recurrence.py
    - api/src/core/meeting_time.py
    - api/src/core/ics.py
    - api/src/tests/test_recurrence.py
    - api/src/tests/test_meeting_time.py
    - api/src/tests/test_ics.py
    - api/src/tests/fixtures/calendar_golden.ics
    - api/src/tests/fixtures/intl_zone_short_names.json
  modified: []

key-decisions:
  - "Occurrence status values are scheduled, moved and skipped; start_local on every occurrence is the round-trip wall time (wall(start, tz)), so a gap occurrence reads 03:30, not 02:30"
  - "An exception for a date the series does not have (after an edit) is inactive and ignored by expand and occurrence_on, never an error (D-12)"
  - "ExceptionRule validates itself: action is skip or move, and a move has a start_local while a skip has none (the DB CHECK of 07-06 mirrors it)"
  - "expand also refuses a naive window with 422 invalid_range; the left local-date pad grows by the duration's whole days, so a long meeting that is still running is found"
  - "next_occurrences walks 366-day windows from max(after, earliest start - 1 day) and stops at the series' last instant (until_date, once, or the latest move), so a far-future once and a move past until_date are both found"
  - "zone_label: Python's tzname is used only when it is an en-US Intl letter name (the plan's set plus AST/ADT) and the zone is not in _INTL_NUMERIC; the Aleutians are HAST/HADT. That makes the label equal the UI's for all 519 accepted zones, both seasons"
  - "render_calendar adds the 'Cancelled: ' prefix itself for STATUS:CANCELLED (A11); callers pass the plain title"
  - "escape_text also drops C0 controls other than tab and newline, and DEL (TSAFE-CHAR allows none)"

patterns-established:
  - "Pure core modules for time math raise core.errors.UnprocessableError('invalid_range') for window errors; malformed local strings raise ValueError, which callers turn into invalid_input with field"

requirements-completed: [CAL-02, CAL-06, PROF-TZ-02]

duration: 10min
completed: 2026-11-09
---

# Phase 7 Plan 05: Pure recurrence, meeting time wording and ICS renderer Summary

**Three pure, stdlib-only modules, each pinned by tables or a golden file. `core/recurrence` expands a meeting in the organizer's zone to UTC with fold=0 (Berlin 2027-03-28 02:30 becomes 01:30Z and reads 03:30). `core/meeting_time` words a time like the UI ("Fri 13 Nov 03:00 (your time) · Thu 20:00 MSK"), with a U3 zone label that matches the browser for all 519 accepted zones. `core/ics` writes an RFC 5545 calendar that matches a CRLF golden file byte for byte.**

## Performance

- **Duration:** about 10 min
- **Started:** 2026-11-09T21:21:42Z
- **Completed:** 2026-11-09
- **Tasks:** 3
- **Files created:** 8 (3 modules, 3 test modules, 2 fixtures)

## Accomplishments

- **CAL-02, recurrence across DST.** The whole RESEARCH Q2 table is pinned, weekly and biweekly: Berlin, New York and Sydney across both changes, Kolkata at 14:30Z every week, and Moscow (2026-11-12 is 17:00Z). The gap series (Berlin 02:30 becomes 01:30Z with `start_local` 03:30) and the overlap series (New York 01:30 takes the first instant, 05:30Z) are pinned too.
- **Rules and limits.** `until_date` is inclusive. Skips are removed, or kept with status `skipped` when asked. A move keeps the original date as its key, may change its duration and lands on the right side of a DST change. A move into the window from a date outside it is found. Occurrences that only touch the window edge are outside, and one still running is inside. Three windows are 422 `invalid_range`: an empty one, one over 366 days, and one with more than 500 results.
- **PROF-TZ-02, the server says times like the UI.** It uses fixed English names, never locale formatting; the tests switch the process to `ru_RU.UTF-8` and get the same strings. `describe_for` compares wall clocks (U5), so a Minsk reader of a Moscow meeting sees no hint. `zone_label` gives `MSK`, `EST`/`EDT`, `Berlin`, `London` and `Buenos Aires`.
- **CAL-06, the ICS file.** It has CRLF line ends, 75-octet folding that never splits a UTF-8 character (the Cyrillic title folds cleanly) and TEXT escaping, so a title cannot inject a property. Times are written in UTC `Z` form, with the D-27 header and a stable `meeting-<id>-<date>@ulbi.soadap.com` UID. `URL`/`LOCATION` appear only for a clean link. The golden file covers three events (a Cyrillic weekly sync, a move with `SEQUENCE:2`, and a cancelled `Cancelled: Retro`), and the strict parser reads it back to the original values.

## Task Commits

1. **Task 1 (tracer): weekly Berlin meeting expands to the right UTC instants across both DST changes:** `5aa183aa` (feat)
2. **Task 2 (TDD): server-side meeting times read like the UI:** RED `61ee030e` (test), GREEN `21a3967a` (feat)
3. **Task 3 (TDD): ICS renderer pinned by a golden file:** RED `a4b33ba0` (test), GREEN `fc99779f` (feat)

## TDD Gate Compliance

- **Task 2.** RED `61ee030e` comes before GREEN `21a3967a`.
  - For the RED run, `meeting_time.py` was a skeleton whose functions return `""`, so the tests import and fail on their assertions rather than on an ImportError.
  - JUnit record: `api/.pytest_cache/red/07-05-t2.json`, report `07-05-t2.xml`. Both are gitignored and kept locally.
  - Target `test_describe_for[other-date]`. `gsd-tools check tdd-red-evidence` returned `RED_EVIDENCE_OK` / `target_test_failed` (42 tests: 39 failed, 3 passed).
  - semanticAssessment: the target ran and failed on `'' == 'Fri 13 Nov 03:00 (your time) · Thu 20:00 MSK'`, which is the intended reason. The 3 passes were the constants check, the locale check (`'' == ''`) and the source check.
- **Task 3.** RED `a4b33ba0` comes before GREEN `fc99779f`.
  - `ics.py` was a skeleton, and `calendar_golden.ics` was a two-line placeholder that GREEN replaced with the renderer's output.
  - Record: `api/.pytest_cache/red/07-05-t3.json`, report `07-05-t3.xml`. Target `test_event_lines`. The checker returned `RED_EVIDENCE_OK` / `target_test_failed` (42 tests: 38 failed, 4 passed).
  - semanticAssessment: the target failed on `'BEGIN:VEVENT\r\nUID:…' in ''`, which is the intended reason. The 4 passes did not depend on the stub: the placeholder's own CRLF check, two fold cases that need no folding, and one plain-text identity case.
- **REFACTOR:** nothing needed a separate commit.
- **Task 1** is a tracer, not TDD. The tracer gate was run: the verify command was re-run after the commit and passed.

### Mutation checks (each mutant killed, file restored from the scratchpad copy)

| Module | Mutant | Failures |
|--------|--------|----------|
| recurrence | no jump (`k = 0`) | 1 (the settrace line counter) |
| recurrence | `fold=1` | 3 (gap, overlap, probe) |
| recurrence | inclusive window edges | 2 |
| recurrence | cap off by one | 1 |
| recurrence | no `d >= lo` filter | 1 |
| meeting_time | no `_INTL_NUMERIC` exclusion | 5 |
| meeting_time | no Aleutian rule | 3 |
| meeting_time | zone names compared instead of wall clocks | 1 |
| meeting_time | year from `now` in UTC, not the reader's zone | 1 |
| meeting_time | no organizer weekday on another date | 2 |
| ics | 76-octet limit | 6 |
| ics | control characters kept | 1 |
| ics | URL guard only for CR/LF | 6 |
| ics | no `Cancelled: ` prefix | 2 |
| ics | characters counted instead of octets | 4 |

## Files Created/Modified

- `api/src/core/recurrence.py`: series rule, exceptions, `expand` / `occurrence_on` / `next_occurrences`, strict `parse_local`.
- `api/src/core/meeting_time.py`: wording and the U3 zone label (stdlib only).
- `api/src/core/ics.py`: TEXT escaping, folding, `plain_text`, `render_calendar`.
- `api/src/tests/test_recurrence.py`: 53 tests.
- `api/src/tests/test_meeting_time.py`: 42 tests.
- `api/src/tests/test_ics.py`: 42 tests, including the strict parser.
- `api/src/tests/fixtures/calendar_golden.ics`: the golden calendar (CRLF bytes).
- `api/src/tests/fixtures/intl_zone_short_names.json`: the Intl probe used by the zone-label cross-check.

## Decisions Made

See `key-decisions` in the frontmatter. The ones that are hardest to change later:
- Occurrences are keyed by their original local date.
- Gaps and overlaps follow fold=0 (A1).
- Windows use the overlap rule.
- Status values are `scheduled`, `moved` and `skipped`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The plan's `_LETTER_NAMES` rule gave wrong labels for 98 of the 1,038 zone/season pairs**
- **Found during:** Task 2. Before writing the tests, I ran Node 26.13 (ICU 79.1) over all 519 accepted zones in January and July and compared the UI's U3 rule with the planned tzdata rule.
- **Issue:** tzdata uses US-style letters where `Intl` en-US shows `GMT±h`. `Asia/Manila` would read `PST`, `Asia/Shanghai` and `Asia/Taipei` `CST`, and `America/Hermosillo` `MST`. In the other direction, the Caribbean, Atlantic Canada and Bermuda read `AST`/`ADT` in the browser but would read as the city on the server. The Aleutians are `HAST`/`HADT` in `Intl` and `HST`/`HDT` in tzdata.
- **Fix:**
  - `_LETTER_NAMES` now also holds `AST` and `ADT`.
  - New `_INTL_NUMERIC` lists 15 zones that fall back to the city.
  - `_ALEUTIAN` gives `HAST`/`HADT` by `dst()`.
  - The committed probe `fixtures/intl_zone_short_names.json` lets a test assert that server label == UI label for every accepted zone in both seasons. That fixture file is new and not in the plan's file list.
- **Files modified:** `api/src/core/meeting_time.py`, `api/src/tests/test_meeting_time.py`, `api/src/tests/fixtures/intl_zone_short_names.json`
- **Commits:** `61ee030e`, `21a3967a`

**2. [Rule 2 - Hardening] Stricter checks on inputs**
- **Found during:** Tasks 1 and 3.
- **Issue:** The plan's interfaces left a few inputs unchecked.
- **Fix:**
  - `parse_local` uses `re.ASCII` and `fullmatch`, so full-width digits and a trailing newline are refused. `format_local` zero-pads by hand, so a year below 1000 still has four digits.
  - `expand` refuses a naive window with `invalid_range`.
  - `ExceptionRule` checks its own shape.
  - `escape_text` drops C0 controls and DEL.
  - The URL guard also refuses Unicode format characters (category `C*`, for example U+202E) and line or paragraph separators.
  - `render_calendar` refuses an unknown status or a negative or boolean `SEQUENCE`.
- **Commits:** `5aa183aa`, `fc99779f`

**3. [Test fix] One wrong expectation in my own new test**
- `test_fold_fills_lines_to_the_limit` expected `[75, 75, 75, 2]` for a 208-octet line. The correct split is `[75, 75, 60]`, since each continuation line holds 74 octets after its leading space. I fixed it in GREEN `fc99779f`; the renderer did not change for it.

**Total deviations:** 1 bug fix, 1 set of hardening checks, 1 test correction. Scope is unchanged, and no dependency was added.

## Issues Encountered

None.

## Verification

- `pytest src/tests/test_ics.py src/tests/test_recurrence.py src/tests/test_meeting_time.py`: 137 passed.
- Full api suite (`pytest -q`): 4874 passed, 3 deselected (the load test), 0 failed, in 8 min 10 s.
- `ruff check` and `ruff format --check` (0.17.2): clean.
- The fixture check from the plan (`END:VCALENDAR` + CRLF at the end, no bare LF, at most 75 octets per line) exits 0, both on the working tree and on `git show HEAD:` (git kept the CRLF bytes).
- `grep icalendar api/pyproject.toml api/uv.lock` finds nothing. `recurrence.py` imports only the stdlib and `.errors`. `meeting_time.py` imports only the stdlib (a test checks this through `ast`) and contains no `strftime`.

## Hand-offs for Later Plans

- **07-06 (meeting service):**
  - Map a stored row to `SeriesRule(parse_local(start_local), tz, duration_min, recurrence, until_date)` and to `ExceptionRule(...)`. `parse_local` raising `ValueError` becomes 422 `invalid_input` with `field`.
  - `expand` already raises `invalid_range` for an empty window, a naive one or one over 366 days. The REST window limit of 92 days is the service's own, stricter check, made before `expand` is called.
  - `invalid_range` is not yet listed in the code docstring of `core/errors.py`. Add it there together with the route.
  - The "move may not collide with another occurrence" rule (422 `invalid_occurrence_move`) and `unknown_occurrence` belong to the service: use `is_original_date` for the second.
- **07-13 (Telegram):** use `describe_for(start, viewer_tz, organizer_tz, now=...)` for DM lines.
- **07-15 (MCP):** use `mcp_start` for MCP rows.
- **07-14 (feed):**
  - Build `IcsEvent` with `event_uid(meeting_id, occurrence_date)`.
  - `description = plain_text(agenda_md, DESCRIPTION_MAX) + "\n\n" + tracker link`.
  - Use `status="CANCELLED"` for skipped or cancelled occurrences and pass the plain title.
  - Pass a deterministic `dtstamp` and `sequence` derived from `meeting_changes`.
- **UI parity:** if the UI's `zoneLabel` rule ever changes, regenerate `intl_zone_short_names.json` with the probe described in its `source` field. `test_zone_label_equals_the_ui_rule_for_every_accepted_zone` then shows the drift.

## Next Phase Readiness

07-06 can import all three modules. There are no blockers, and no stubs were left in place (the RED skeletons were replaced in GREEN).

## Self-Check: PASSED

All 8 created files exist, and all 5 task commits (5aa183aa, 61ee030e, 21a3967a, a4b33ba0, fc99779f) are ancestors of HEAD.
