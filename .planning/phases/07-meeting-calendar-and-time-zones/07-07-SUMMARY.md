---
phase: 07-meeting-calendar-and-time-zones
plan: 07
subsystem: api
tags: [fastapi, sqlalchemy, meetings, recurrence, revision, authz, openapi, rtk-query]

requires:
  - phase: 07-06
    provides: "meeting tables, meeting_service (create, reads, visibility, per-field validators), routes, schemas"
  - phase: 07-02
    provides: "core/recurrence (is_original_date, occurrence_on, expand, parse_local, to_utc)"
provides:
  - "meeting_service.update_meeting (revision, per-field diff, re-key orphaned counts) + EditResult"
  - "meeting_service.cancel_meeting (soft cancel)"
  - "meeting_service.set_exception (skip / move) and clear_exception (restore)"
  - "meeting_service._validate_fields(current=...) shared by create and edit"
  - "PATCH /meetings/{id}, POST /meetings/{id}/cancel, PUT and DELETE /meetings/{id}/occurrences/{date}/exception"
  - "schemas MeetingPatch, Orphaned, MeetingEditResult, ExceptionPut"
  - "meeting_changes kinds edit, cancel, skip, move, restore written (the 07-11 notify job's source)"
affects: [07-08, 07-09, 07-11, 07-14, 07-15, 07-17]

actuals:
  tokens: 18929
  tasks: 3
  commits: 5

plan_head_before: e8c46d57dcf074bc20af0b5c1451a5ffe6000862
plan_head_after: a0841e1b
commits: 5

tech-stack:
  added: []
  patterns:
    - "A PATCH validates only the keys the client sent (model_dump(exclude_unset=True)); a field nobody touched is never re-checked"
    - "Orphaned rows = stored rows whose date the old SeriesRule has and the new one does not (recurrence.is_original_date twice)"
    - "An exception write that repeats the stored state writes nothing (no second meeting_changes row)"

key-files:
  created:
    - api/src/tests/test_meeting_edits.py
  modified:
    - api/src/services/meeting_service.py
    - api/src/schemas/meeting.py
    - api/src/api/v1/meetings.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "_check_fields became _validate_fields(db, actor=, data=, current=None): create checks every field as before; an edit checks only the sent keys and keeps the rest. A deactivated listed person does not block a title edit"
  - "In an edit, null on a required field (title, kind, tz, start_local, duration_min, recurrence, audience) is that field's code; null clears until_date, call_url, doc_path; agenda_md null or '' clears the agenda"
  - "The end date is re-checked whenever start_local, recurrence or until_date is sent, so recurrence: once with a stored end date needs until_date: null in the same PATCH (invalid_recurrence otherwise)"
  - "A new audience without attendee_ids: team clears the list, selected must name people (invalid_attendees). An attendee_ids change deletes and rewrites meeting_attendees rows (not one of the no-hard-delete tables)"
  - "edit payload is {fields: {name: [before, after]}}, until_date as ISO and attendee_ids as sorted lists; a PATCH equal to the stored values writes nothing and keeps the revision"
  - "A tz-only change keeps every date key (the series is stored as wall time), so it orphans nothing; a tz change that moves start_local to another date counts like a date change (A17)"
  - "Exception order: require_lead, load, cancelled, date (422 unknown_occurrence, malformed included), current start <= now (409 occurrence_past, an in-progress occurrence included), action, body. A skip with start_local or duration_min is 422 invalid_occurrence_move"
  - "Collision: another non-skipped occurrence (moves included) starting at the same instant; a skipped occurrence frees its start"
  - "Move back to the original instant with the series duration = restore (deletes the exception, restore row); with no exception it writes nothing. The original time with another duration stays a move"
  - "clear_exception checks the row before the past check: nothing to restore is 404 not_found even for a started occurrence. Its past check is on the current start, per the plan"
  - "cancel payload is {cancelled_at: ISO}; cancel bumps the revision once and sets updated_by"
  - "Payload instants are YYYY-MM-DDTHH:MM:SSZ; skip payload {from_start, to_start: null, duration_min}; restore {from_start, to_start, was}"
  - "A SystemActor (CLI) cannot write an exception (created_by is NOT NULL): 422 invalid_input, the create_meeting precedent"

patterns-established:
  - "Lead write order (Pattern 3) in every meeting write: require_lead -> _visible_meeting (404) -> _not_cancelled (409, restore excepted) -> revision (PATCH only) -> fields -> write + _record(...) -> flush"

requirements-completed: [CAL-01, CAL-02]

coverage:
  - id: D1
    description: "A lead moves one occurrence (PUT .../occurrences/2026-11-12/exception move 2026-11-13T20:00); a member's list shows it moved (start 2026-11-13T17:00Z, moved_from 2026-11-12T17:00Z, key 2026-11-12), 11-19 unchanged, one move row; DELETE restores it with a restore row"
    requirement: CAL-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_tracer_lead_moves_one_occurrence_attendees_see_it_moved"
        status: pass
    human_judgment: false
  - id: D2
    description: "Skip hides the call from members and shows it skipped to leads (occurrence 404 for a member, 200 for the lead); a repeated skip writes nothing; a skipped occurrence frees its start; a move back to the original time is a restore; a Berlin move across the DST change reads 19:00Z"
    requirement: CAL-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_skipped_call_disappears_for_members_and_stays_for_leads"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_skipped_occurrence_frees_its_start_for_a_move"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_move_back_to_the_original_time_is_a_restore"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_move_across_the_dst_change_keeps_the_wall_time"
        status: pass
    human_judgment: false
  - id: D3
    description: "Exception guards: 422 unknown_occurrence (non-series, before the first, malformed dates), 422 invalid_occurrence_move (bad action, missing or junk or past start, collision, skip with a start), 422 invalid_meeting_duration, 409 occurrence_past (started 5 minutes ago, restore after the start), 404 not_found with nothing to restore; refusals write nothing"
    requirement: CAL-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_an_exception_is_refused_with_its_code"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_started_occurrence_can_no_longer_change"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_restore_needs_an_exception_on_a_series_date"
        status: pass
    human_judgment: false
  - id: D4
    description: "PATCH with the loaded revision: 422 revision_required, 409 stale_meeting with revision, 200 with revision + 1, updated_by and one edit row {fields: {title: [old, new]}}; a no-op writes nothing; each sent field gets its create code; unsent fields are not re-checked; null/'' clear the optional fields; audience and attendee lists recorded before and after"
    requirement: CAL-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_an_edit_needs_the_loaded_revision"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_an_edit_that_changes_nothing_writes_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_an_edit_checks_each_field_it_sends"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_null_and_empty_clear_the_optional_fields"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_the_audience_change_records_both_lists"
        status: pass
    human_judgment: false
  - id: D5
    description: "Re-key orphaned counts: Fridays {2, 1}, a Vladivostok zone shift to Friday {2, 1}, biweekly {1, 1}, until 11-12 {1, 1}, time-only and zone-only {0, 0}; rows kept, hidden from the list and the occurrence read"
    requirement: CAL-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_re_key_counts_what_it_hides"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_re_keyed_series_hides_the_old_answers_and_skips"
        status: pass
    human_judgment: false
  - id: D6
    description: "Cancel: 200 with cancelled_at/by, revision 2, one cancel row; then 409 meeting_cancelled on cancel, PATCH and exception PUT, while restoring a skip still works; listed as cancelled for 7 days, then gone; the meeting row is kept"
    requirement: CAL-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_lead_cancels_a_meeting_and_it_can_no_longer_change"
        status: pass
    human_judgment: false
  - id: D7
    description: "Authz: a member is 403 forbidden on PATCH, cancel, exception PUT and DELETE (existing and missing meetings, invalid bodies too); a lead gets 404 not_found for a missing meeting (four LEAD_ONLY_REST_BY_ID rows); the forced-change matrix picks the routes up"
    requirement: CAL-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_missing_row_is_404_for_a_lead_and_403_for_a_member"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_member_never_edits_a_meeting"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_edits.py#test_a_member_never_cancels_skips_or_restores"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_forced_change.py"
        status: pass
    human_judgment: false

duration: 42min
completed: 2026-11-09
status: complete
---

# Phase 7 Plan 07: Edit, cancel, skip, move and restore meetings Summary

**A lead now keeps the calendar true over REST. They move or skip one call, keyed by its original date, and restore it. They edit the whole series against the loaded `revision`, and the answer says how many RSVPs and exceptions the new rhythm hides (`orphaned`). They soft-cancel a series. Every write is lead-only and checked in the Pattern 3 order, and each one leaves exactly one `meeting_changes` row (`edit`, `cancel`, `skip`, `move`, `restore`) for the 07-11 notices.**

## Performance

- **Duration:** about 42 min. Most of it was three full api suite runs of 12 to 18 min each, under shared CPU load.
- **Started:** 2026-11-09T22:44:03Z
- **Completed:** 2026-11-09T23:26Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 1 created, 6 modified

## Accomplishments

- **`set_exception` / `clear_exception` (D-14):**
  - **Skip:** a skip of the same date again writes nothing.
  - **Move:** a move goes to a new wall time in the meeting's zone, which may fall on another date.
    - It must start in the future and must not collide with another non-skipped occurrence. The collision check expands ±1 day with the other exceptions applied.
    - A move back to the original instant and duration is stored as a restore.
  - **Restore:** allowed on a cancelled series.
  - Every write records one change row. The from/to instants are written as UTC ISO.
- **`update_meeting` (D-10, D-12, A17):**
  - The loaded revision is required (`revision_required`, or `stale_meeting` with the current `revision`). Only the sent keys are validated, through the shared `_validate_fields`.
  - The diff is recorded as `[before, after]` per field. A change bumps the revision once and sets `updated_by`. A no-op writes nothing.
  - The `orphaned {rsvps, exceptions}` counts cover the rows the new rule newly drops. Those rows are kept, but inactive.
- **`cancel_meeting`:** a soft cancel. It sets `cancelled_at` / `cancelled_by`, bumps the revision once and writes one `cancel` row. After that, every write but a restore gets 409 `meeting_cancelled`.
- **Routes (tag `meetings`):**
  - `PATCH /meetings/{meeting_id}` → `MeetingEditResult`
  - `POST /meetings/{meeting_id}/cancel` → `MeetingSeries`
  - `PUT` / `DELETE /meetings/{meeting_id}/occurrences/{occurrence_date}/exception` → `MeetingOccurrenceDetail`
  - New hooks: `useUpdateMeetingMutation`, `useCancelMeetingMutation`, `usePutMeetingExceptionMutation`, `useDeleteMeetingExceptionMutation`.
- **Tests:**
  - `test_meeting_edits.py`: 19 test functions, 62 cases.
  - Four by-id authz matrix rows.

## Task Commits

1. **Task 1 (tracer): the lead moves one occurrence and every attendee sees it moved; restore puts it back:** `f5eb0cc1` (feat)
2. **Task 2 (TDD): series edit with the loaded revision and the re-key counts:** RED `32dc07e9` (test), GREEN `b507d40f` (feat)
3. **Task 3 (TDD): cancel, skip and every exception guard:** RED `821233cd` (test), GREEN `a0841e1b` (feat)

## TDD Gate Compliance

- **Task 1 (tracer gate):**
  - After the commit I re-ran its `<verify>`: 65 targeted tests passed, then the full api suite passed (4968 passed, 3 deselected).
  - Ruff was clean.
  - The export and codegen left no diff, the hook was present and the UI build passed.
  - I logged "Tracer verified end-to-end — expanding" and only then committed Task 2.
- **Task 2:** RED `32dc07e9` comes before GREEN `b507d40f`.
  - Record: `api/.pytest_cache/red/07-07-t2.json` (report `07-07-t2.xml`, gitignored, kept locally).
  - Target: `test_an_edit_needs_the_loaded_revision`.
  - The checker returned `RED_EVIDENCE_OK` / `target_test_failed` (37 tests: 36 failed, 1 passed).
  - **semanticAssessment:** the target failed on its first planned assertion (`assert r.status_code == 422`) with 405 Method Not Allowed. The PATCH route did not exist yet, which is the intended reason. The one pass is the Task 1 tracer.
- **Task 3:** RED `821233cd` comes before GREEN `a0841e1b`.
  - Record: `api/.pytest_cache/red/07-07-t3.json`.
  - Target: `test_a_lead_cancels_a_meeting_and_it_can_no_longer_change`.
  - The checker returned `RED_EVIDENCE_OK` (161 tests: 3 failed, 158 passed).
  - **semanticAssessment:** the target failed on `assert 404 == 200` from the router (no cancel route yet), which is the intended reason. The other two failures are the same missing route: the member cancel and the authz row.
  - The skip, guard, restore and DST cases passed at RED because Task 1's `set_exception` / `clear_exception` already built them. I did not fake RED for them. I proved they bite with mutants instead.
- **Mutation checks:** each mutant was applied to `meeting_service.py`, and the file was restored from a scratchpad copy, never with git. All 9 mutants were killed:

  | Mutant | Result |
  |---|---|
  | an in-progress occurrence may change (`occ.end <= at`) | killed |
  | no collision check | killed |
  | skipped occurrences count as collisions | killed |
  | no restore on a move back to the original | killed |
  | a repeated skip writes again | killed |
  | restore skips the series-date check | killed |
  | a past new start allowed | killed |
  | restore without the past check | killed |
  | `clear_exception` looks the meeting up before `require_lead` | killed (authz row) |

- **REFACTOR:** nothing needed a separate commit.

## Files Created/Modified

- `api/src/services/meeting_service.py`:
  - `_validate_fields` (was `_check_fields`, now edit-aware);
  - the exception section (`set_exception`, `clear_exception`, `_current_occurrence`, `_collides`, `_record`, `_iso`, `_not_cancelled`);
  - the edit section (`EDITABLE`, `EditResult`, `update_meeting`, `_orphaned`);
  - `cancel_meeting`.
- `api/src/schemas/meeting.py`: `MeetingPatch` (extends `MeetingCreate` with `revision`), `Orphaned`, `MeetingEditResult`, `ExceptionPut`, `edit_result_out`.
- `api/src/api/v1/meetings.py`: the four routes, and the docstring now names every lead write.
- `api/src/tests/test_meeting_edits.py` (new) and `api/src/tests/test_authz_matrix.py` (four rows).
- `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`: regenerated.

## Decisions Made

See `key-decisions` in the frontmatter. The ones later plans depend on:
- the payload shapes of the change rows;
- a tz-only edit orphans nothing;
- a restore of nothing is 404 even after the start;
- `recurrence: once` over a stored end date needs `until_date: null` in the same PATCH.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] An edit does not re-check fields it was not sent**
- **Found during:** Task 2
- **Issue:** Running the whole create validation over the merged fields would refuse a title edit on a `selected` meeting whose listed person was deactivated since.
- **Fix:** `_validate_fields(current=...)` checks only the sent keys. The cross-field checks (end date, people) run when one of the fields they depend on is sent.
- **Commit:** `b507d40f`. Test: `test_an_unchanged_field_is_not_checked_again`.

**2. [Rule 2 - Correctness] Repeated identical exceptions write nothing**
- **Found during:** Task 1
- **Issue:** The plan asked for this for a repeated skip. I applied the same rule to an identical repeated move, so the notify job never sees a phantom second move.
- **Commit:** `f5eb0cc1`.

**3. [Rule 2 - Correctness] Exception author for the CLI actor**
- **Issue:** `meeting_exceptions.created_by` is NOT NULL, and a `SystemActor` passes `require_lead`. Without a guard, the CLI actor would hit an IntegrityError (a 500).
- **Fix:** 422 `invalid_input`, the same guard `create_meeting` uses.
- **Commit:** `f5eb0cc1`.

**4. [Strictness] A skip that carries `start_local` or `duration_min` is 422 `invalid_occurrence_move`**
- **Issue:** The plan was silent on this case. I refuse the body instead of ignoring the fields silently.
- **Commit:** `f5eb0cc1`.

---

**Total deviations:** 3 correctness additions and 1 strictness choice. **Impact:** no scope change, no new dependency, no migration change.

## Issues Encountered

- **UI tests:** a full vitest run made while two api suites were loading the CPU had 4 `TzPage.test.tsx` timing failures. This is the known flake, and it is out of scope. A full rerun once the load dropped passed 137/137 files and 2670/2670 tests.
- **The DST move** is covered by the read-path assertion only. I did not mutate the zone conversion in `core/recurrence`, which 07-02 owns and tests.

## Verification

- **Full api suite:**
  - after Task 1: 4968 passed;
  - after Task 2: 5006 passed;
  - after Task 3, on HEAD `a0841e1b`: 5033 passed, 3 deselected, 0 failed.
- **Ruff 0.17.2:** `check` and `format --check` are clean.
- **Contract:** re-exporting the schema and running codegen at HEAD leaves no diff. `usePutMeetingExceptionMutation`, `useDeleteMeetingExceptionMutation`, `useUpdateMeetingMutation` and `useCancelMeetingMutation` are present.
- **UI:** `npm --prefix ui run build` and `lint` are clean. The full vitest run passed 2670/2670.
- **Acceptance greps:**
  - both `set_exception` / `clear_exception` defs are present;
  - the PUT and DELETE `/exception"` routes are present;
  - `stale_meeting` and `revision_required` are in the service;
  - `orphaned` is in the schemas;
  - the `"/api/v1/meetings/999999` count is 4;
  - the four codes appear on 15 lines;
  - `def test_` count: 19 (14 or more needed).
- **Prohibitions:**
  - No meeting, RSVP or note is ever deleted. Only `meeting_exceptions` (on a restore) and `meeting_attendees` (on a people change) rows are deleted.
  - No notification or activity event is written.

## Hand-offs for Later Plans

- **07-08 (RSVP) / 07-09 (notes):**
  - Reuse `_not_cancelled`, `_current_occurrence` (it gives 422 `unknown_occurrence` and 409 `occurrence_past`; for RSVP, D-18 allows an in-progress occurrence, so use `occ.end <= at` there rather than this helper as is) and `_record(...)` for the `rsvp` / `notes` change rows.
  - Declare `/meetings/prefs` before `/meetings/{meeting_id}`, which now has GET and PATCH.
- **07-11 (notify job):**
  - The change kinds and payloads are fixed here:
    - `edit {fields: {name: [before, after]}}`: a time or date change is visible as `start_local`, `tz`, `recurrence` or `until_date` in `fields`. Title, agenda and link edits notify nobody.
    - `cancel {cancelled_at}`
    - `skip {from_start, to_start: null, duration_min}`
    - `move {from_start, to_start, duration_min}`
    - `restore {from_start, to_start, was}`
  - Instants are `YYYY-MM-DDTHH:MM:SSZ`. Attendee removals appear as `fields.attendee_ids` / `fields.audience` before and after lists (A19).
- **07-15 (MCP):** there is no MCP write for meetings (D-29). Nothing to add.
- **07-17 (UI):**
  - `getErrorCode.ts` needs `unknown_occurrence`, `invalid_occurrence_move`, `occurrence_past`, `meeting_cancelled`, `stale_meeting` (body `revision`) and `revision_required`.
  - The edit dialog should send only the changed keys plus `revision`, and show `orphaned` ("N answers and M exceptions no longer match").
  - With `recurrence: once` it must send `until_date: null`.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

07-08 can build RSVP on these helpers, and nothing blocks it.

## Self-Check: PASSED

- The created file `api/src/tests/test_meeting_edits.py` exists.
- All five task commits are ancestors of HEAD: `f5eb0cc1`, `32dc07e9`, `b507d40f`, `821233cd`, `a0841e1b`.
