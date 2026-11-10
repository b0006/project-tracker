---
phase: 07-meeting-calendar-and-time-zones
fixer: R3 (api, then ui)
fixed_at: 2026-11-10
review_path: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R3.md
disposition: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R3-DISPOSITION.md
iteration: 3
findings_in_scope: 12
fixed: 12
skipped: 0
status: all_fixed
---

# Phase 7: Code Review R3 Fix Report

**Source:** `07-REVIEW-R3.md` (0 Critical, 3 High, 3 Medium, 6 Info), with `07-REVIEW-R3-DISPOSITION.md` as the binding list.
**Branch:** `lane-7/calendar`, base `83d335ca`.
**Where it ran:** everything ran in the main checkout (`/Users/soadap/worktrees/ulbi-tracker-lane-7`), with no worktree, as the orchestrator asked.

## Summary

- **In scope:** 12 items: WR-01 to WR-06 and IN-01 to IN-06. WR-01 and WR-05 have both an api part and a ui part.
- **Results:** all 12 fixed, none skipped, none accepted.
- **The test check:**
  - Every behavioural fix has a regression test.
  - Each test was shown to fail against the code before its fix. The fix's source files were swapped back to their `HEAD` versions through the scratchpad (`scratchpad/fixr3/prove.sh`), the test was run, then the working copies were copied back. No git write command was used for this.
  - Three items have no test that fails without their change:
    - IN-01 is a docstring.
    - IN-06 is a removal, covered by the existing bell suite.
    - The new ui WR-01 gating test. The UI's Restore gating was already right once the server keeps the moved time, so this test locks the gating in place. The ui WR-01 copy test does fail without its fix.
- **Logic fixes a human should confirm (confirm):**
  - api WR-01: the skip and restore semantics, plus the CHECK change in `0020`.
  - api WR-03: when a run counts as failed.
  - api WR-04: which held series DMs are dropped.

## api

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 **(confirm)** | fixed | `cc19e4be` | A skip of a moved occurrence keeps the move's `start_local` and `duration_min` on the exception row (`action='skip'`). `ExceptionRule` allows a skip with a start. `recurrence._build` places such a skip at the moved time (status `skipped`), and `expand` finds it from outside the window. Skip, move and restore are judged by the effective (moved) start (`_current_occurrence`). A restore of that skip turns the row back into the move: one `restore` change row (`was: skip`, `from_start` = `to_start` = the moved start). It answers 422 `invalid_occurrence_move` with reason `collision` if another call has taken the slot in the meantime. Any other restore deletes the row and still needs the original start ahead. The CHECK `ck_meeting_exceptions_move_start` is now `action = 'skip' OR start_local IS NOT NULL`, edited in place in the unreleased `0020` and in the model. CLAUDE.md and ARCHITECTURE were updated. | `test_meeting_edits.py`: `test_a_skipped_move_restores_to_the_moved_time`, `test_a_moved_occurrence_is_judged_by_its_moved_start` (original start passed and moved start ahead: skip, restore and move all work; moved start passed: 409 `occurrence_past` for each), `test_a_skipped_move_restored_onto_another_call_is_refused`. `test_recurrence.py::test_a_skipped_move_sits_at_the_moved_time`. |
| WR-02 | fixed | `764c4d0e` | The new `describe_failure(exc)` gives the class plus a code: an `AppError`'s `code`, or a `StatementError`'s driver class. It never gives the exception's text or arguments. `_skipped` logs that, and the first line of a run adds `Traceback (frames only):` from `traceback.format_tb`. No `exc_info` is attached, so no exception line and no chained cause. `MeetingNotifyError` is raised `from None`, so the scheduler's `log.exception` prints no cause. | `test_meeting_notify.py::test_a_failing_statement_never_puts_a_title_in_the_log`. `notify_user` raises `IntegrityError` with `{"payload_json": '{"title": "Secret retro"}'}` for two meetings titled "Secret …". Then "Secret" is absent from every record of the `tracker` loggers (scheduler included) and from the stored run error. |
| WR-03 **(confirm)** | fixed | `764c4d0e` | `_Failures` tracks `failed_meetings`. `check()` raises only when every unit failed and the failures span at least two meetings. The message reads `meeting_notify: all N unit(s) of M meetings failed, first <Class>`. One poison meeting alone stays `done` and is only logged, throttled. The runbook (deploy/README "Meetings"), CLAUDE.md and ARCHITECTURE flow 28 were corrected. | `test_one_poison_meeting_alone_keeps_the_minute_done`: three minutes, all `done`, nothing at ERROR. `test_two_meetings_failing_with_nothing_else_fail_the_run`. The old single-meeting crash test now expects `done`. |
| WR-04 **(confirm)** | fixed | `876c9057` | `_meeting_dm_stale` takes `now`. A series notice (`meeting_created`, or a series `meeting_changed`) is also stale once its named occurrence, not skipped, has started at its current time. CLAUDE.md and ARCHITECTURE were updated. | `test_telegram_fanout.py::test_a_series_dm_whose_named_call_already_started_is_dropped`, 4 cases: moved earlier and started fails `meeting_changed` (created and changed); moved earlier but not started is sent; moved later is sent. |
| WR-05 (api part) | fixed | `913152b0` | The blanket `Cf` refusal is replaced by a deny-list `_TITLE_HIDDEN` covering U+061C, U+200B, U+200E/F, U+202A..U+202E, U+2060..U+2064, U+2066..U+2069 and U+FEFF. `Cc`, `Cs`, `Zl` and `Zp` are still refused. Tag characters (flags), the soft hyphen, ZWJ and ZWNJ are allowed. `invalid_meeting_title` gains `extra.reason`: `length` or `characters`. The `core/errors.py` docstring and CLAUDE.md were updated. | `test_meetings.py::test_a_lead_body_is_checked_strictly_with_each_fields_code` asserts `reason` on every title case, with new cases for U+202B/D, U+2067/8, U+200F, U+061C, U+2060, U+2064 and a leading BOM. `test_a_title_keeps_emoji_and_inner_spaces` now also keeps the England flag and a soft hyphen. |
| IN-01 | fixed (docstring) | `764c4d0e` | The `MeetingNotifyError` docstring now says a failed minute is not retried, because the next minute's run picks the work up and the ledger dedupes. | — |
| IN-02 | fixed | `2cb5f951` | MCP `upcoming_meetings` rows carry `series_cancelled`, and the tool docstring names it. CLAUDE.md was updated. | `test_mcp_meetings.py::test_a_call_under_way_when_its_series_was_cancelled_says_so`, and the tracer asserts `False` |
| IN-03 | fixed | `764c4d0e` | `_recovered(meeting, step)` clears the hourly throttle after a successful burst, after a successful reminder group, or after a clean expansion with nothing due. | `test_meeting_notify.py::test_a_meeting_that_recovers_is_logged_again_at_its_next_failure` |

## ui

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 (ui part) | fixed | `0f2cb92e`, `09238dbe` | On a moved occurrence, the skip confirm adds "Restore brings it back at {Thu 12 Nov 20:00}." (the moved time in the lead's zone). Restore and Move are offered while the occurrence's own `start` is ahead. A skipped occurrence now sits at the moved time, and its `moved_from` is null. The `canRestoreOccurrence` and Restore comments were updated, as were the UI-SPEC Skip-confirm and Manage rows. | `ManageOccurrence.test.tsx`: "the skip confirm of a moved occurrence says Restore brings it back at the moved time" fails without the fix. "a skipped move whose original start has passed but whose moved start is ahead offers Move and Restore" is the gating lock. |
| WR-05 (ui part) | fixed | `2003facf` | `hasHiddenCharacter` mirrors the server's deny-list. `validateMeeting` sets `COPY.titleHidden` on a hit. `MeetingFormDrawer` words `invalid_meeting_title` by `extra.reason`. The `getErrorCode` fallback copy is new. The UI-SPEC Title row, the code-map row and the validation note were updated. | `EditMeeting.test.tsx`: "a title with a hidden character is refused like the server does, emoji flags and soft hyphens are not", plus the server-code cases for reason `length` and reason `characters`. `getErrorCode.test.ts` checks the fallback copy. |
| WR-06 | fixed | `a160fbdd` | The held-call line shows only when status is neither `cancelled` nor `skipped` and `start < cancelled_at`. It reads "This series was cancelled on {date}; this call took place before that." The UI-SPEC row was updated. | `OccurrenceDrawer.test.tsx`: "a skipped occurrence of a cancelled series shows the skipped Alert and no held line", plus the new wording in the under-way test |
| IN-04 | fixed | `ed8bc046` | When the browser can't format the meeting's zone, `movePreview` reads "New time: {Fri 13 Nov} {13:00} ({tz}, as typed)." with no zone label and no "Your time". The UI-SPEC Unknown-zone row was updated. | `ManageOccurrence.test.tsx`: "a zone this browser does not know: the preview repeats the typed time with the meeting zone name, no Your time" |
| IN-05 | fixed | `05bbb0d7` | The answer is stored against `loadedRef.current` (the prefs on screen when the answer lands, kept current by an effect), not against the prefs captured at the toggle. | `SettingsPage.test.tsx`: "another switch's refetch landing mid-flight never flips the second switch back" |
| IN-06 | fixed (removal) | `7d699749` | `joinOpen(occ, now)` drops the start comparison, because its one caller already runs only when the occurrence has not moved. A malformed `occurrence.start` with a valid `end` would now show Join. The server never sends one. | None possible for a removal; the bell suite (78 tests) passes. |

## Contract changes

- **OpenAPI and generated client:** no change. The export and codegen were rerun after the last commit, with no diff. `extra.reason` is an additive error field (ADR 0015), not a schema field.
- **Error extras:** `invalid_meeting_title` now carries `reason` (`length` | `characters`). The `characters` detail now reads "Keep the title on one line, with no control or hidden characters."
- **Validation:** the title rule is narrower than R2. The flag tag characters U+E0020..U+E007F, the soft hyphen U+00AD and every other `Cf` not on the deny-list are accepted again.
- **MCP:** `upcoming_meetings` rows gain `series_cancelled`.
- **Schema:**
  - The `0020` CHECK changed in place, to `action = 'skip' OR start_local IS NOT NULL` (unreleased, as in earlier fix rounds).
  - A skip row may now hold a `start_local` and a `duration_min`, but only when it replaced a move.
- **Behaviour:**
  - Restore of a skipped move goes back to the moved time.
  - Skip, move and restore are judged by the effective start.
  - A held series DM whose named call has started fails `meeting_changed`.
  - `meeting_notify` fails only for a multi-meeting all-failed minute. Its message is now `all N unit(s) of M meetings failed, first <Class>`.
  - Skip log lines are `<Class>` or `<Class> (<code>)`, and the first line of a run carries frames only.

## New copy (in 07-UI-SPEC.md, same commits)

- **Skip confirm**, on a moved occurrence, adds: "Restore brings it back at {Sat 14 Nov 20:00}."
- **Title, hidden character:** "This title has a hidden character, often from pasted text. Retype the title to remove it."
- **`invalid_meeting_title` fallback:** "Give the meeting a title of up to 120 characters, on one line, with no hidden characters."
  - With reason `length`, the form shows "Give the meeting a title of up to 120 characters."
  - With reason `characters`, it shows the hidden-character line.
- **Drawer held-call line:** "This series was cancelled on {Thu 19 Nov}; this call took place before that."
- **Move preview, unknown zone:** "New time: {Fri 13 Nov 13:00} ({Mars/Olympus}, as typed)."
- **Runbook (not UI):** a single bad meeting keeps the minute `done`. A `failed` minute means two or more meetings failed and nothing succeeded, and it is not retried.

## Verification

Every gate ran in the main checkout, one at a time, with nothing else heavy running. The results can be reproduced from this tree.

- **Ruff 0.17.2** (`api/`): `check .` reports "All checks passed!"; `format --check .` reports 318 files already formatted.
- **Alembic on a fresh scratchpad DB:**
  - `upgrade head` runs 0001 → 0020; `check` reports "No new upgrade operations detected"; `heads` is `0020 (head)`.
  - `downgrade 0019` exits 0 and brings `current` to `0019`.
  - `upgrade head` again exits 0, `check` is clean, and `current` is `0020 (head)`.
  - The stored CHECK reads `action = 'skip' OR start_local IS NOT NULL`.
  - Only the expected expression-index reflection warnings were printed.
- **Full api suite** (`.venv/bin/python -m pytest -q`): **5476 passed**, 3 deselected (the load tests), 8 warnings that were already there, in 8 min 19 s. R2 ended at 5458.
- **Load test** (`pytest -m load -q src/tests/load`): **3 passed** in 28.1 s.
- **Full ui suite** (`npm --prefix ui test -- --run`): **146 files, 3049 tests passed**. R2 ended at 3041. The known `TzPage.test.tsx` flake did not show up.
- **Lint** (`npm --prefix ui run lint`): clean.
- **Build** (`npm --prefix ui run build`, `tsc -b` + `vite build`): passes, with only the chunk-size warning that was already there.
- **Contract:** re-exporting `api/openapi.json` and rerunning codegen leaves no diff.
- **Untouched:**
  - STATE.md, ROADMAP.md, REQUIREMENTS.md and `deploy/edge/`.
  - `ui/src/shared/api/generated/`, which only codegen writes and which did not change.
  - The FSD direction holds: no new cross-layer import.
  - `meeting_notify_service` imports no worker module; it has its own `describe_failure`.

## Follow-ups and UAT backstops

1. **api WR-01 / ui WR-01:** move Thursday's call to Saturday. On Friday, skip it: the confirm should name Saturday's time. Restore it: the call should be back on Saturday, the bell should read "back on", and the ICS event should not be cancelled. After Saturday's start, the Drawer should offer nothing.
2. **api WR-04:** queue an invite in the evening, so it is held for the quiet hours. Before 09:00, move the first call to 08:00. At 09:00 the invite DM should not arrive (failed `meeting_changed`); the move notice expires at 08:00 as before.
3. **api WR-02 / WR-03:** after the deploy, `GET /system/jobs` should show `meeting_notify` done every minute. Worker log skip lines should carry no titles. A tzdata-dropped zone on one meeting should leave the job `done`.
4. **ui WR-05:** paste a title copied with a bidi mark or a zero-width space: the form should refuse it with the hidden-character line before sending. An England flag emoji or a soft-hyphenated word should save.
5. **ui IN-04:** this needs a browser without the meeting's zone in `Intl`. Check it with a stubbed `Intl`, or accept the unit test.
6. **ui IN-06, noted only:** with the comparison gone, a malformed `occurrence.start` together with a valid `end` would show Join. The server never sends a malformed instant.

---

_Fixed: 2026-11-10_
_Fixer: Claude (gsd-code-fixer, R3)_
_Iteration: 3_
