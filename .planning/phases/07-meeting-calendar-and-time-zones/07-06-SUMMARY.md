---
phase: 07-meeting-calendar-and-time-zones
plan: 06
subsystem: api
tags: [meetings, recurrence, dst, visibility, alembic, fastapi, sqlalchemy, append-only, tdd]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01 users.timezone, core/timezones (normalise_zone, effective), 0020_calendar helper layout, test_migrations HEAD/CAL_PREV; 07-05 core/recurrence (SeriesRule, ExceptionRule, expand, occurrence_on, next_occurrences, parse_local, format_local)"
provides:
  - "0020_calendar _meetings_up/_meetings_down: meetings, meeting_attendees, meeting_exceptions, meeting_rsvps, meeting_occurrence_notes, meeting_changes + triggers meeting_changes_no_update / meeting_changes_no_delete"
  - "models/meeting.py: Meeting, MeetingAttendee, MeetingException, MeetingRsvp, MeetingOccurrenceNote, MeetingChange"
  - "services/meeting_service.py: KINDS, AUDIENCES, RESPONSES, TITLE_MAX, AGENDA_MAX, CALL_URL_MAX, ATTENDEES_MAX, LIST_MAX_DAYS, CANCELLED_SHOWN, PersonView, RsvpCountsView, OccurrenceView, AttendeeView, OccurrenceDetailView, SeriesView, visible_clause, rule_of, create_meeting, parse_window, list_occurrences, series_view, get_series, get_occurrence"
  - "schemas/meeting.py: MeetingCreate, MeetingPerson, RsvpCounts, MeetingOccurrence, OccurrenceAttendee, MeetingOccurrenceDetail, MeetingSeries, occurrence_out, occurrence_detail_out, series_out"
  - "REST (tag meetings): POST /meetings, GET /meetings, GET /meetings/{meeting_id}, GET /meetings/{meeting_id}/occurrences/{occurrence_date}; hooks useCreateMeetingMutation, useListMeetingsQuery, useGetMeetingQuery, useGetMeetingOccurrenceQuery"
  - "test sets CAL_TABLES / CAL_TRIGGERS in test_migrations.py; authz matrix row for POST /meetings"
affects: [07-07, 07-08, 07-09, 07-10, 07-11, 07-13, 07-14, 07-15, 07-16, 07-17, meeting-ui, calendar-feed, mcp-meetings, notify-job]

actuals:
  tokens: 32346
  tasks: 3
  commits: 5
plan_head_before: ef616def4e7f7d1ecf0d6513ed4ae16013eb6802
plan_head_after: 4c7c016d8693501be5fee06d72f23056a227b40d

tech-stack:
  added: []
  patterns:
    - "One meeting visibility clause (lead/CLI: true(); member: audience = 'team' OR an attendee row) in the WHERE of every read; hidden and unknown ids both raise NotFoundError"
    - "A list read loads meetings, exceptions, attendees, the roster, RSVPs, notes and Docs paths in one batched query each, so the query count does not depend on the number of meetings (tested with a before_cursor_execute counter)"
    - "doc_path / notes_path go through one batched docs_service.visible_clause lookup; docs_service is imported inside the function (no service imports at the top)"
    - "List window bounds: a plain date is midnight in the caller's effective zone (an end date includes that day); the 92-day cap is measured on the caller's wall clock so a DST change does not count"

key-files:
  created:
    - api/src/models/meeting.py
    - api/src/services/meeting_service.py
    - api/src/schemas/meeting.py
    - api/src/api/v1/meetings.py
    - api/src/tests/test_meetings.py
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/__init__.py
    - api/src/api/v1/__init__.py
    - api/src/core/errors.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "A create body without `recurrence` is `once` and without `audience` is `team`; `tz` left out is the lead's effective zone. A missing title, kind, start_local or duration gets that field's own code"
  - "`call_url` and `doc_path` sent as \"\" mean none. A call link must start with https://, have a host, be at most 500 characters, and contain no whitespace and no Unicode C* character (the same guard as core/ics._safe_url, so every stored link is also exported)"
  - "start_local and until_date must fall between 2000-01-01 and 9999-01-01, and so must list window dates, so a zone shift never overflows (422 invalid_input with field start_local / invalid_recurrence / invalid_range)"
  - "invalid_attendees carries `ids`: the refused ids, sorted, for unknown, inactive or system users; an empty list for a wrong audience, a wrong count (0 or more than 50 after removing duplicates) or ids on a team meeting"
  - "Window defaults: neither end given means from yesterday to today + 14 days in the caller's zone, both days included. If only one end is given, the other is 16 wall-clock days away"
  - "doc_path and notes_path are null on reads when no Docs page the caller can open has that path. A lead also gets null for a path with no page"
  - "The series read returns next_occurrences = [] once the series is cancelled. The organizer is not added to a selected meeting's attendees automatically"
  - "Huge path ids (above 2^63 - 1) are 404 not_found, not a database overflow"
  - "The meeting schemas are imported from schemas.meeting directly and not re-exported from schemas/__init__.py (that file is not in the plan's list)"

patterns-established:
  - "A meeting write: require_lead(actor) first, then the D-10 field checks (each a small validator reusable by the 07-07 PATCH), then the rows plus one MeetingChange in the same flush"

requirements-completed: [CAL-01, CAL-02, CAL-03]

coverage:
  - id: D1
    description: "A lead creates a weekly Berlin meeting (201, revision 1). A member's list for 2026-10-14..2026-11-01 has 18:00Z, 18:00Z, 19:00Z with start_local 20:00 Europe/Berlin and none = the active non-system user count. One create row is written to meeting_changes, and no activity event or notification"
    requirement: CAL-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_tracer_lead_creates_weekly_meeting_member_lists_occurrences"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_series_is_stored_as_the_organizers_wall_time"
        status: pass
    human_judgment: false
  - id: D2
    description: "Only a lead creates: a member gets 403 forbidden, even with an invalid body (the authz matrix row is included). Every invalid field gets its own D-35 code with its extra, and a refused create writes nothing"
    requirement: CAL-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_a_member_never_creates_a_meeting"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_each_invalid_field_has_its_own_code"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_the_selected_people_must_be_active_humans"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "Visibility (D-09): a selected meeting does not exist for a non-attendee (absent from the list, 404 on the series and on the occurrence). Attendees and the lead see it, and an unknown id is 404 for everyone. Lead-only Docs paths are null for members (A20). A skipped occurrence is shown only to leads"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_a_meeting_outside_your_audience_does_not_exist_for_you"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_a_lead_only_docs_page_is_hidden_from_members"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_a_skipped_occurrence_is_shown_only_to_leads"
        status: pass
    human_judgment: false
  - id: D4
    description: "List window (D-16, A22): the default range is in the caller's zone, a plain date covers whole days, instants are accepted, and an empty, over-92-day, naive or malformed window is 422 invalid_range. Rows sort by start, then meeting id. A cancelled series stays listed for 7 days. The query count is bounded"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_the_default_window_is_yesterday_to_two_weeks_in_your_zone"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_a_bad_window_is_invalid_range"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_the_list_runs_a_bounded_number_of_queries"
        status: pass
    human_judgment: false
  - id: D5
    description: "Series read (revision, the selected attendees, organizer, the next 10 occurrences, none for a past one-off) and occurrence read (agenda, organizer, every attendee with response and reason; a non-series or malformed date is 404)"
    requirement: CAL-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_the_series_read"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_one_occurrence_with_every_attendee"
        status: pass
    human_judgment: false
  - id: D6
    description: "Migration: alembic upgrade head creates the six meeting tables and two append-only triggers, and a downgrade to the previous revision removes exactly those. alembic check is clean with one head. UPDATE and DELETE on meeting_changes abort in both the migrated DB and the test DB"
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_creates_and_drops_the_meeting_tables"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings.py#test_meeting_changes_is_append_only"
        status: pass
      - kind: other
        ref: "alembic upgrade head && alembic check && alembic heads (fresh DB)"
        status: pass
    human_judgment: false

duration: 56min
completed: 2026-11-09
---

# Phase 7 Plan 06: Meeting tables, the meeting service and the read/create REST routes Summary

**Leads can now create meetings: once, weekly or every two weeks, for the team or for selected people. A meeting is stored as the organizer's wall time in their zone (`start_local` + `tz`), and each create is recorded in an append-only `meeting_changes` row. Attendees read the occurrences in UTC through `core/recurrence`, so a 20:00 Berlin weekly reads 18:00Z and then 19:00Z after the October change. One visibility clause hides a 1:1 from everyone else with the same 404 as a meeting that does not exist.**

## Performance

- **Duration:** about 56 min, of which about 30 min were three full api suite runs
- **Started:** 2026-11-09T21:43:37Z
- **Completed:** 2026-11-09T22:40Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 5 created, 9 modified

## Accomplishments

- **The schema.** `0020_calendar.py` gains `_meetings_up` / `_meetings_down`:
  - six tables with named CHECKs (title length, kind, duration 5..480, recurrence, audience, exception action and duration, move-has-start, RSVP response, change kind with `rsvp` per A6);
  - CASCADE on the child tables;
  - `uq_meeting_occurrence_notes_doc_path`, `ix_meeting_attendees_user_id` and `ix_meeting_changes_meeting_id_id`;
  - AUTOINCREMENT on `meetings` and `meeting_changes`;
  - the two triggers in the 0019 form.

  `downgrade()` runs `_meetings_down` before `_users_timezone_down`. The models mirror the DDL, and `alembic check` is clean.
- **`meeting_service`**, the read model and write path for later surfaces:
  - `create_meeting` calls `require_lead` first, then checks the fields in the D-10 order with the D-35 codes. It writes the attendee rows and one `create` change (payload = the created fields) in the same flush. There is no `log_event`, no activity event and no notification.
  - `list_occurrences` loads everything in batches and expands each meeting through `recurrence.expand`. It includes skipped occurrences for leads only and keeps a cancelled series for 7 days with status `cancelled`. It sorts by (start, meeting_id). `rsvp_counts` is computed over the current audience (team = every active non-system user).
  - `get_series` and `get_occurrence` check visibility first. They key an occurrence strictly by its original date, and a skipped occurrence is 404 for members.
- **REST under the `meetings` tag**, as four thin handlers. The adapters commit. The OpenAPI schema is exported and the client regenerated, giving four new hooks.
- **Tests:**
  - `test_meetings.py`: 22 test functions, 64 cases.
  - `test_migrations.py`: `CAL_TABLES` / `CAL_TRIGGERS`, one up/down/up test (the append-only triggers and the move CHECK checked on the migrated DB), and six older downgrade assertions that now subtract `CAL_TRIGGERS`.
  - The authz matrix has a new row for `POST /meetings`. The forced-change matrix picks the four new routes up automatically.

## Task Commits

1. **Task 1 (tracer): a lead creates a weekly meeting and a member lists its occurrences in UTC across DST:** `0c276f15` (feat)
2. **Task 2 (TDD): only a lead creates, and every invalid field has its own code:** RED `3fea0035` (test), GREEN `67ebdc61` (feat)
3. **Task 3 (TDD): the series and occurrence reads; outsiders never see a meeting:** RED `37d9ff68` (test), GREEN `4c7c016d` (feat)

## TDD Gate Compliance

- **Task 1** is a tracer. I ran its gate: after the commit I re-ran all three `<verify>` commands and they passed:
  - 630 targeted tests passed;
  - ruff was clean;
  - `alembic upgrade head` / `check` gave no drift, with one head;
  - the export and codegen produced no diff, both hooks were present, and the UI build passed.
- **Task 2:** RED `3fea0035` comes before GREEN `67ebdc61`.
  - Record: `api/.pytest_cache/red/07-06-t2.json`, report `07-06-t2.xml`. Both are gitignored and kept locally.
  - Target: `test_each_invalid_field_has_its_own_code[changes25-invalid_call_url-extra25]`.
  - `gsd-tools check tdd-red-evidence` returned `RED_EVIDENCE_OK` / `target_test_failed` (45 tests: 33 failed, 12 passed).
  - **semanticAssessment:** the target ran and failed on `assert r.status_code == 422`. The answer was 201 because `http://meet.example.com/x` was stored, which is the intended reason: there was no call-link check yet.
  - The other failures were refusals that hit the DB CHECKs or the FK (an IntegrityError) because no service validation existed yet.
  - The 12 passes were already true from Task 1:
    - the 3 tracer tests;
    - the 2 member-forbidden cases (`require_lead` was already first);
    - the 2 `invalid_timezone` cases (`normalise_zone`);
    - the valid create, the tz default, and the 3 Docs-page acceptance cases.
- **Task 3:** RED `37d9ff68` comes before GREEN `4c7c016d`.
  - Record: `api/.pytest_cache/red/07-06-t3.json`. Target: `test_one_occurrence_with_every_attendee`.
  - The checker returned `RED_EVIDENCE_OK` (64 tests: 7 failed, 57 passed).
  - **semanticAssessment:** the target failed on `assert 404 == 200` with FastAPI's `{"detail":"Not Found"}`, which is the intended reason: the occurrence route did not exist yet.
  - The 57 passes include the list-side Task 3 behaviours that Task 1's `list_occurrences` / `parse_window` already built: the window, sorting, `is_attendee`, cancelled and the query bound.
- **Mutation checks:** I proved those passing tests bite with mutants applied to a copy. Each file was restored from the scratchpad, never with `git checkout`. Every mutant was killed:

  | Mutant | Failures |
  |---|---|
  | `require_lead` after the field checks | 1 |
  | call link without the host check + attendee check that only refuses id 999999 | 2 |
  | an exceptions query per meeting (N+1) | 1 (the query-count test) |
  | default window starts today | 1 |
  | ties sorted by meeting id descending | 1 |
  | 93-day cap | 1 |
  | a plain date read as UTC midnight | 1 |
  | date floor 1900 | 2 |
  | `is_attendee` always true | 1 |
  | skipped occurrences shown to members | 1 |
  | cancelled series shown for 14 days | 1 |

- **REFACTOR:** nothing needed a separate commit.

## Files Created/Modified

- `api/alembic/versions/0020_calendar.py`: the meeting tables section (`_meetings_up` / `_meetings_down`).
- `api/src/models/meeting.py` (new): the six models. `api/src/models/__init__.py` exports them.
- `api/src/services/meeting_service.py` (new): visibility, validation, create, window, list, series, occurrence.
- `api/src/schemas/meeting.py` (new): the request and response shapes and the converters.
- `api/src/api/v1/meetings.py` (new) and `api/src/api/v1/__init__.py`: the four routes, tag `meetings`, no prefix.
- `api/src/core/errors.py`: the docstring lists `invalid_range` and the meeting create codes.
- `api/src/tests/conftest.py`: mirrors the triggers and truncates the six tables (Phase 7 comment).
- `api/src/tests/test_meetings.py` (new), `api/src/tests/test_migrations.py`, `api/src/tests/test_authz_matrix.py`.
- `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`: regenerated.

## Decisions Made

See `key-decisions` in the frontmatter. The ones later plans depend on:
- Missing `recurrence` / `audience` default to `once` / `team`.
- `""` clears `call_url` and `doc_path`.
- The `ids` semantics of `invalid_attendees`.
- The date bounds 2000..9999.
- With only one window end given, the other is 16 days away.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Hardening] Dates and ids are bounded so nothing overflows**
- **Found during:** Tasks 2 and 3
- **Issue:** A `start_local` in year 1 or 9999, a list window at the same extremes, or a path id above SQLite's int64 would raise OverflowError, which is a 500.
- **Fix:**
  - `start_local` and `until_date` must be between 2000-01-01 and 9999-01-01 (`invalid_input` / `invalid_recurrence`), and so must window dates (`invalid_range`).
  - Ids above 2^63-1 are 404 `not_found`.
- **Commits:** `67ebdc61`, `4c7c016d`

**2. [Rule 2 - Hardening] The call link refuses Unicode control and format characters**
- **Issue:** The plan named whitespace, newlines and length. I also refuse any C* character (for example U+202E), using the same guard as `core/ics._safe_url`, so every stored link also reaches the ICS feed.
- **Commit:** `67ebdc61`

**3. [Docs] `core/errors.py` docstring**
- **Issue:** Not in the plan's file list, but the 07-05 hand-off asked for it. The docstring now lists `invalid_range` (Task 1) and the meeting create codes (Task 2).

**4. [Wording] The service docstring no longer says `log_event`**
- **Issue:** Task 1's acceptance grep `log_event\|Notification\|ActivityEvent` must find nothing. I reworded the docstring to "the ticket event logger" before the Task 1 commit.

---

**Total deviations:** 2 hardening, 2 documentation or wording. **Impact:** no scope change and no new dependency.

## Issues Encountered

- **Full vitest runs on this machine have 1 to 4 timing-dependent failures in `src/pages/TzPage/TzPage.test.tsx`** (for example "shows Clear filters only with a filter set…"). The failures vary from run to run. `npm --prefix ui test -- --run src/pages/TzPage` alone passes 63/63.
  - The failing tests do not use the generated client.
  - The only UI change in this plan is the regenerated `trackerApi.ts`, which adds four endpoints. `npm --prefix ui run build` and `lint` are clean.
  - This is pre-existing load flakiness. I left it alone as out of scope.

## Verification

- **Full api suite:** about 13 min per run (other jobs were competing for the CPU).
  - After Task 1: 4896 passed, 3 deselected.
  - After Task 2: 4940 passed.
  - After Task 3, on HEAD `4c7c016d`: 4963 passed, 3 deselected, 0 failed.
- **Ruff 0.17.2:** `check` and `format --check` are clean after every task.
- **Fresh DB:** `alembic upgrade head`, `alembic check` (no new operations) and exactly one head.
- **Contract:** re-exporting the schema and running codegen after the last commit leaves no diff. `useListMeetingsQuery`, `useCreateMeetingMutation`, `useGetMeetingQuery` and `useGetMeetingOccurrenceQuery` are present. `npm --prefix ui run build` and `lint` are clean.
- **Acceptance greps:**
  - both triggers appear in the migration and in `conftest.py`;
  - `require_lead(actor)` is in `create_meeting`;
  - `log_event|Notification|ActivityEvent` finds nothing in the service;
  - the only relative import at module top is `.authz`;
  - the D-35 code grep finds 23 lines (8 or more needed);
  - the four `def`s are present;
  - `test_meetings.py` has 22 test functions (15 or more needed);
  - the authz row is present.

## Hand-offs for Later Plans

- **07-07 (edit, cancel, skip, move, restore):**
  - Reuse the per-field validators in `meeting_service`: `_title`, `_kind`, `_start_local`, `_duration`, `_recurrence`, `_until`, `_attendees`, `_call_url`, `_agenda`, `_doc_path`. A PATCH runs only the fields it was sent, after `require_lead` → load (`_visible_meeting`) → cancelled → revision (Pattern 3).
  - `series_view(db, actor=, meeting=)` builds the answer.
  - `MeetingChange.kind` already allows `edit`, `cancel`, `skip`, `move`, `restore`, `notes` and `rsvp`.
  - For `unknown_occurrence`, use `recurrence.is_original_date(rule_of(meeting), d)`.
- **07-08 (RSVP) / 07-09 (notes):**
  - `meeting_rsvps` and `meeting_occurrence_notes` are already read by every view, so `my_rsvp`, `rsvp_counts` and `notes_path` fill in without changing the reads.
  - The RSVP order is visibility (`_visible_meeting`, 404) → attendee. For the attendee check use `_attendee_ids(meeting, ctx)` or the same rule: team = active non-system users, selected = listed and still active.
  - Add the 07-08 cross-surface sweep cases for `GET /meetings`, `/meetings/{id}` and `/occurrences/{date}`. The tests here are the model for them.
- **Routes:** `/meetings/prefs` must be declared before `/meetings/{meeting_id}` in `api/v1/meetings.py`. `meeting_id` is an `int` path parameter, so `prefs` would otherwise be a 422.
- **07-14 (ICS) / 07-15 (MCP) / notify job:**
  - Use `visible_clause(actor)` for recipients and feeds, `rule_of` plus the exception rows for expansion, and `list_occurrences(..., from_raw=<UTC ISO>, to_raw=...)`. Note that the REST window cap is 92 days: the 180-day feed window must call `recurrence.expand` directly.
- **UI (07-17):**
  - `getErrorCode.ts` needs entries for `invalid_meeting_title`, `invalid_meeting_kind`, `invalid_meeting_duration`, `invalid_recurrence`, `invalid_attendees`, `invalid_call_url`, `meeting_too_long`, `unknown_doc` and `invalid_range`.
  - `invalid_input` with `field: "start_local"` maps to the date/time field.

## Known Stubs

None. `my_rsvp`, `rsvp_counts` and `notes_path` read real tables, which are empty until 07-08 and 07-09 add their writers.

## User Setup Required

None.

## Next Phase Readiness

07-07 can build its edits on this service and schema, and nothing blocks it. The migration is still unreleased, so 07-07 and later plans keep extending `0020_calendar.py`.

## Self-Check: PASSED

- All five created files exist: `api/src/models/meeting.py`, `api/src/services/meeting_service.py`, `api/src/schemas/meeting.py`, `api/src/api/v1/meetings.py`, `api/src/tests/test_meetings.py`.
- All five task commits are ancestors of HEAD: `0c276f15`, `3fea0035`, `67ebdc61`, `37d9ff68`, `4c7c016d`.
