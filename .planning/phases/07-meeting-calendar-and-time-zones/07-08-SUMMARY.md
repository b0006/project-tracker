---
phase: 07-meeting-calendar-and-time-zones
plan: 08
subsystem: api
tags: [fastapi, sqlalchemy, alembic, meetings, rsvp, prefs, visibility, openapi, rtk-query]

requires:
  - phase: 07-07
    provides: "_not_cancelled, _record, _unknown_occurrence, the exception routes, Pattern 3 write order"
  - phase: 07-06
    provides: "meeting tables (meeting_rsvps, meeting_changes with kind rsvp in its CHECK), visible_clause, get_occurrence, _shown_path"
provides:
  - "meeting_service.set_rsvp / clear_rsvp (own answer only) + RSVP_RESPONSES, REASON_MAX"
  - "meeting_service.get_prefs / set_prefs + MeetingPrefsView, PREF_COLUMNS"
  - "users.meeting_remind_24h, meeting_remind_15m, meeting_15m_quiet_bypass (0020 _meeting_prefs_up/_down)"
  - "PUT and DELETE /meetings/{id}/occurrences/{date}/rsvp; GET and PUT /meetings/prefs"
  - "schemas RsvpPut, MeetingPrefs, MeetingPrefsPut, prefs_out; UserResponse.meeting_prefs"
  - "meeting_changes kind rsvp written, payload {user_id, from, to}"
  - "api/src/tests/test_meetings_visibility.py: the D-09 sweep later plans extend"
affects: [07-09, 07-11, 07-12, 07-13, 07-15, 07-16, 07-17]

actuals:
  tokens: 11150
  tasks: 3
  commits: 4

plan_head_before: d8e3fd6d03ad24290437f0ac361e28360fadf88e
plan_head_after: 2e9e6ddd6329fce496933aad2189cb74bda06776
commits: 4

tech-stack:
  added: []
  patterns:
    - "RSVP write order: visibility (404) -> cancelled (409) -> attendee (409 not_an_attendee) -> occurrence (422 unknown_occurrence, skipped too) -> end <= now (409 occurrence_past) -> body (422 invalid_rsvp) -> upsert + change row -> flush"
    - "A schema that needs a service value imports the service inside the function (self_view -> meeting_service.get_prefs): schemas import services for types only at the top"

key-files:
  created:
    - api/src/tests/test_meeting_rsvp.py
    - api/src/tests/test_meetings_visibility.py
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/user.py
    - api/src/services/meeting_service.py
    - api/src/schemas/meeting.py
    - api/src/schemas/auth.py
    - api/src/api/v1/meetings.py
    - api/src/tests/test_migrations.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "RSVP_RESPONSES aliases the existing RESPONSES tuple (07-06), so the counts and the write share one list"
  - "Attendee = in the audience now: any active non-system user for team, a listed person for selected. The organizer is not an attendee of a selected meeting that does not list them (409 not_an_attendee). The CLI is never an attendee"
  - "The past check uses the occurrence as it stands: a moved call is over at its new end, not its original one. An in-progress call may still be answered"
  - "A skipped occurrence is 422 unknown_occurrence for everyone, leads included (the lead still sees it in reads)"
  - "Change rows: one per changed response ({from: null, to} first time; {from, to: null} on a clear); none for a reason-only edit, the same answer again, or a clear with nothing stored. A reason-only edit does update the row (reason, updated_at)"
  - "Reason: trimmed, blank = null, at most 300 code points after trimming (422 invalid_rsvp), schema cap 1000; a non-string reason is pydantic's invalid_input"
  - "Prefs PUT: model_dump(exclude_unset=True); a key sent as null is 422 invalid_input like a non-boolean (StrictBool refuses 'no' and 1)"
  - "quiet_hours is TELEGRAM_QUIET_HOURS stripped, null when blank (quiet hours off), so the Settings copy never hard-codes 22-09 (U41)"
  - "UserResponse.meeting_prefs is filled only by self_view (/auth/me and every LoginResponse); 'meeting_prefs' is in _NOT_COPIED so no ORM attribute is ever copied into it"

patterns-established:
  - "test_meetings_visibility.py is the meeting read-path sweep: a hidden 1:1 compared byte-for-byte against a never-created id on each path"

requirements-completed: [CAL-04, CAL-05]

coverage:
  - id: D1
    description: "alice PUTs going on 2026-11-12 -> 200, my_rsvp going, counts.going 1; the lead's occurrence GET lists alice going; one rsvp row {user_id, from: null, to: going}; DELETE clears it with {from: going, to: null}"
    requirement: CAL-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_tracer_attendee_answers_going_lead_sees_who_is_coming"
        status: pass
    human_judgment: false
  - id: D2
    description: "RSVP refusals: 404 not_found for a stranger and a missing id (PUT and DELETE), 409 not_an_attendee for the uninvited lead, 409 meeting_cancelled (before the body and date), 422 unknown_occurrence (skipped, non-series, malformed), 409 occurrence_past (ended, ending now; before the body), 200 in progress, 422 invalid_rsvp (bad answers, reasons over 300), 422 invalid_input for a user_id field"
    requirement: CAL-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_stranger_gets_not_found_and_an_uninvited_lead_not_an_attendee"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_cancelled_series_refuses_answers"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_only_a_date_of_the_series_can_be_answered"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_an_ended_occurrence_refuses_and_an_in_progress_one_answers"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_an_answer_outside_the_rules_is_invalid_rsvp"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_nobody_answers_for_someone_else"
        status: pass
    human_judgment: false
  - id: D3
    description: "Change rows only for a changed answer (cant, cant with a new reason -> 1 row; going, cant, going -> 3 rows in order); reasons trimmed, blank stored null, 300 kept; a moved occurrence keeps its answers under the original date and is over at its new end"
    requirement: CAL-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_only_a_changed_answer_writes_a_change_row"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_the_reason_is_trimmed_and_capped"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_moved_occurrence_keeps_its_answers"
        status: pass
    human_judgment: false
  - id: D4
    description: "Prefs: defaults true/true/true with quiet_hours 22-09 (null when blank); a partial PUT changes only its keys and only the caller's; {} / 'no' / 1 / null / unknown key / a list -> 422 invalid_input; /auth/me meeting_prefs equals the prefs, GET /users rows carry null; /meetings/prefs is never read as an id"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_fresh_user_has_every_reminder_on"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_user_turns_one_reminder_off"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_a_prefs_change_outside_the_rules_is_invalid_input"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_auth_me_carries_the_prefs_and_other_rows_do_not"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_rsvp.py#test_prefs_is_never_read_as_a_meeting_id"
        status: pass
    human_judgment: false
  - id: D5
    description: "Migration: the three columns BOOLEAN NOT NULL default true, an existing user row reads (1, 1, 1), the downgrade to 0019 drops them, a re-upgrade restores the defaults; alembic check clean, one head"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_adds_and_drops_the_meeting_prefs"
        status: pass
    human_judgment: false
  - id: D6
    description: "D-09 sweep: for alice the hidden 1:1 is absent from the list and its series, occurrence, RSVP PUT and DELETE answer the same 404 body as a missing id, and her answer writes nothing; the lead-only doc_path is null for members on the team meeting; bob and the lead see the 1:1 everywhere; the lead sees both doc_paths"
    requirement: CAL-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py"
        status: pass
    human_judgment: false

duration: 32min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 08: RSVP, the meeting reminder switches and the visibility sweep Summary

**Attendees now answer Going, Maybe or Can't for one occurrence, with an optional reason of up to 300 characters. They can do this until the call ends. Everyone who sees the meeting sees who is coming, and every changed answer leaves one `rsvp` row in `meeting_changes` for the organizer's alert. Each user has three reminder switches on `users`, read and written through `GET`/`PUT /meetings/prefs` and mirrored in `/auth/me` as `meeting_prefs`. A new sweep test proves that a 1:1 leaves no trace for anyone outside it.**

## Performance

- **Duration:** about 32 min. About 21 min of that was two full api suite runs.
- **Started:** 2026-11-09T23:28:54Z
- **Completed:** 2026-11-10T00:01Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 2 created, 9 modified

## Accomplishments

- **`set_rsvp` / `clear_rsvp` (D-18, D-35, A6):**
  - The caller only ever answers for themselves. The row's `user_id` is always the actor's, and the body has `extra: forbid`.
  - Checks run in the Pattern 3 order. An in-progress occurrence can still be answered, because the check is `end <= now` on the occurrence as it stands now.
  - The answer is upserted. One change row is written per changed response.
- **Reminder switches (D-23, D-36):**
  - Three `users` columns are added by plain `add_column` with server default true, in a new `_meeting_prefs_up` / `_meeting_prefs_down` section of 0020.
  - `get_prefs` / `set_prefs` act on the caller only.
  - `quiet_hours` is included in the answer for the Settings copy (U41).
- **Routes (tag `meetings`):**
  - `GET` / `PUT /meetings/prefs` are declared before every id route.
  - `PUT` / `DELETE /meetings/{meeting_id}/occurrences/{occurrence_date}/rsvp`.
  - New hooks: `useGetMeetingPrefsQuery`, `usePutMeetingPrefsMutation`, `usePutMeetingRsvpMutation`, `useDeleteMeetingRsvpMutation`. `UserResponse` gained `meeting_prefs` (null except on the caller's own view).
- **Tests:**
  - `test_meeting_rsvp.py`: 15 functions, 31 cases.
  - `test_meetings_visibility.py`: 6 functions, 9 cases.
  - One migration test.

## Task Commits

1. **Task 1 (tracer): an attendee answers Going and the lead sees them:** `adaa1eb3` (feat)
2. **Task 2 (TDD): the RSVP refusals:** `19e86503` (test; no GREEN change needed, see TDD Gate Compliance)
3. **Task 3 (TDD): reminder switches, `/auth/me`, the sweep:** RED `d1c14768` (test), GREEN `2e9e6ddd` (feat)

## TDD Gate Compliance

- **Task 1 (tracer gate):**
  - After the commit I re-ran its `<verify>`. The targeted test passed, then the full api suite passed (5038 passed, 3 deselected).
  - Ruff was clean.
  - The export and codegen left no diff, `usePutMeetingRsvpMutation` was present and the UI build passed.
  - I logged "Tracer verified end-to-end — expanding" and only then started Task 2.
- **Task 2:**
  - All 21 new cases passed on their first run. Task 1's `set_rsvp` / `clear_rsvp` already implemented the full order the plan gives in its executor rules.
  - I did not fake RED. I proved the tests bite with 12 mutants instead. Each mutant was applied to `meeting_service.py`, and the file was restored from a scratchpad copy, never with git; `cmp` confirmed it was byte-identical afterwards.
  - All 12 were killed:

  | Mutant | Result |
  |---|---|
  | in-progress refused (`occ.start <= at`) | killed |
  | past judged on the original (pre-move) end | killed |
  | skipped occurrence answerable | killed |
  | no attendee check | killed |
  | no cancelled check | killed |
  | reason not trimmed | killed |
  | `REASON_MAX = 301` | killed |
  | change row on every PUT | killed |
  | reason-only edit not saved | killed |
  | body checked before the occurrence | killed |
  | clear writes a row with nothing to clear | killed |
  | case-insensitive response | killed |

- **Task 3:**
  - RED `d1c14768` comes before GREEN `2e9e6ddd`.
  - Record: `api/.pytest_cache/red/07-08-t3.json` (report `07-08-t3.xml`, gitignored, kept locally).
  - Target: `test_a_user_turns_one_reminder_off`.
  - The checker returned `RED_EVIDENCE_OK` / `target_test_failed` (80 tests: 11 failed, 69 passed).
  - **semanticAssessment:** the target failed on `assert 405 == 200`. `PUT /meetings/prefs` matched `/meetings/{meeting_id}`, which has no PUT, so the route did not exist yet, which is the intended reason. The other prefs failures were the same missing route: GET answered 422 because `prefs` was parsed as an int id. The migration test failed because the column did not exist.
  - The 9 sweep cases passed at RED, because 07-06 had already built the visibility. I proved they bite with 3 mutants (`_visible_meeting` without `visible_clause`, the list without it, `_shown_path` unfiltered). All 3 were killed.
  - GREEN mutants were all killed:

  | Mutant | Result |
  |---|---|
  | blank quiet hours returned as `""` | killed |
  | empty body accepted | killed |
  | null accepted as a switch | killed |
  | `quiet_bypass` mapped to the 15m column | killed |
  | `self_view` without `meeting_prefs` | killed |
  | prefs routes declared after the id routes | killed |

- **REFACTOR:** nothing needed a separate commit.

## Files Created/Modified

- `api/src/services/meeting_service.py`:
  - the RSVP section (`RSVP_RESPONSES`, `REASON_MAX`, `_is_attendee`, `_answerable`, `_rsvp_row`, `_reason`, `set_rsvp`, `clear_rsvp`);
  - the prefs section (`PREF_COLUMNS`, `MeetingPrefsView`, `get_prefs`, `set_prefs`).
- `api/src/schemas/meeting.py`: `RsvpPut`, `MeetingPrefs`, `MeetingPrefsPut`, `prefs_out`.
- `api/src/schemas/auth.py`:
  - `UserResponse.meeting_prefs`;
  - `self_view` fills it through a function-local service import;
  - `meeting_prefs` added to `_NOT_COPIED`.
- `api/src/api/v1/meetings.py`: the four routes, plus docstring updates.
- `api/src/models/user.py`: the three columns.
- `api/alembic/versions/0020_calendar.py`: the docstring entry and `_meeting_prefs_up` / `_meeting_prefs_down`. `upgrade` runs them last and `downgrade` first.
- Tests:
  - `api/src/tests/test_meeting_rsvp.py` (new);
  - `api/src/tests/test_meetings_visibility.py` (new);
  - `api/src/tests/test_migrations.py` (`test_calendar_migration_adds_and_drops_the_meeting_prefs`).
- `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`: regenerated.

## Decisions Made

See `key-decisions` in the frontmatter. The ones later plans depend on:
- the `rsvp` payload `{user_id, from, to}` (a clear is `to: null`);
- the attendee rule (a selected meeting's organizer is not automatically an attendee);
- the past check runs on the moved end;
- `quiet_hours: null` means quiet hours off.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] The past check uses the occurrence's current end**
- **Found during:** Task 2
- **Issue:** The plan says only "over = `end <= now`". A moved call could be over long before its original date.
- **Fix:** `_answerable` checks the end of the occurrence after its exception. The test is `test_a_moved_occurrence_keeps_its_answers`, and the "past judged on the original end" mutant is killed.
- **Commit:** `adaa1eb3`.

**2. [Rule 2 - Correctness] A prefs key sent as `null` is refused**
- **Issue:** `StrictBool | None` lets `null` through pydantic. Saving it would write NULL into a NOT NULL column (a 500).
- **Fix:** `set_prefs` refuses any non-boolean with 422 `invalid_input`.
- **Commit:** `2e9e6ddd`.

**3. [Rule 2 - Correctness] The CLI actor has no RSVP and no prefs**
- **Fix:** `_is_attendee` refuses a `SystemActor` (409 `not_an_attendee`), and `set_prefs` refuses it with 422 `invalid_input`. `get_prefs` is typed `User`.
- **Commit:** `adaa1eb3`, `2e9e6ddd`.

**4. [Plan clarity] The migration assertions are a new function**
- **Issue:** The plan said to extend "the calendar test".
- **Fix:** I added `test_calendar_migration_adds_and_drops_the_meeting_prefs` in the calendar section instead of growing the existing tests. The assertions are the ones the plan listed.

---

**Total deviations:** 3 correctness additions and 1 test-layout choice. **Impact:** no scope change, no new dependency.

## Issues Encountered

- `core/errors.py`'s code catalog still lists only the 07-06 create codes. 07-07's codes and this plan's `invalid_rsvp` / `not_an_attendee` are not in it. It was not in this plan's files, so it is left for a docs plan (see hand-offs).

## Verification

- **Full api suite:**
  - after Task 1: 5038 passed, 3 deselected;
  - after Task 3, before its commit, with exactly the committed code: 5083 passed, 3 deselected, 0 failed.
- **UI:** the full vitest run passed 137/137 files and 2670/2670 tests. `lint` and `build` are clean.
- **Ruff 0.17.2:** `check` and `format --check` are clean.
- **Migration:** on a fresh file DB, `upgrade head`, `alembic check` ("No new upgrade operations detected"), `downgrade 0019` and `upgrade head` all pass. There is one head (`0020`).
- **Contract:** re-exporting the schema and running codegen at HEAD leaves no diff. `useGetMeetingPrefsQuery`, `usePutMeetingRsvpMutation` and `meeting_prefs` are present.
- **Acceptance greps:**
  - `set_rsvp` / `clear_rsvp` and `kind="rsvp"` are present;
  - `not_an_attendee` and `invalid_rsvp` are in the service;
  - `def test_` count in `test_meeting_rsvp.py`: 15 (8 or more needed);
  - `meeting_15m_quiet_bypass` is in both the migration and the model;
  - `meeting_prefs` is in `auth.py` (the field and the `self_view` fill);
  - `def test_` count in `test_meetings_visibility.py`: 6 (5 or more needed).
- **Prohibitions:**
  - There is no attendance history, statistic or streak: the counts are on the occurrence only.
  - Nobody can answer for another user: a `user_id` in the body is 422 `invalid_input`.
  - There is no MCP RSVP tool.

## Hand-offs for Later Plans

- **07-11 / 07-12 (notify job):**
  - `rsvp` rows carry `{user_id, from, to}` with the occurrence date. "Can't" or "going → can't within 24 h" is `to == "cant"`, with `from` being the earlier answer (null on a first answer). A clear is `to: null`.
  - Reminder switches: read `users.meeting_remind_24h` / `meeting_remind_15m` / `meeting_15m_quiet_bypass` directly, or call `meeting_service.get_prefs(user)`.
  - Skip RSVP `cant` through `meeting_rsvps.response`.
- **07-13 (Telegram):** `quiet_bypass` applies only to the 15-minute reminder (D-23).
- **07-15 (MCP) / ICS / bell / notes plans:** add a case to `api/src/tests/test_meetings_visibility.py` for every new meeting read path. The `hidden` fixture gives the 1:1 id, the team id and the three sign-ins.
- **07-17 (UI):**
  - `getErrorCode.ts` needs `invalid_rsvp`, `not_an_attendee`, `occurrence_past` (the RSVP wording: "This occurrence is over"), `meeting_cancelled` and `unknown_occurrence`.
  - The Settings Meetings card saves on toggle with one key per PUT.
  - `meeting_prefs` is on `/auth/me`. `quiet_hours` null means "quiet hours are off".
- **Docs plan:** add the 07-07 and 07-08 codes to the `core/errors.py` catalog and to `CLAUDE.md`'s meeting section.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

07-09 (notes) can reuse `_record` and the sweep file. Nothing blocks it.

## Self-Check: PASSED

- The created files `api/src/tests/test_meeting_rsvp.py` and `api/src/tests/test_meetings_visibility.py` exist.
- All four task commits are ancestors of HEAD: `adaa1eb3`, `19e86503`, `d1c14768`, `2e9e6ddd`.
