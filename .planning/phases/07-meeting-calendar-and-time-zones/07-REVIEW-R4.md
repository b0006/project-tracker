---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-10T11:10:00Z
depth: deep
round: 4 (R3 fix commits 83d335ca..4db197bb, api + ui)
files_reviewed: 24
files_reviewed_list:
  - CLAUDE.md
  - deploy/README.md
  - docs/ARCHITECTURE.md
  - api/alembic/versions/0020_calendar.py
  - api/src/core/errors.py
  - api/src/core/recurrence.py
  - api/src/models/meeting.py
  - api/src/mcp_server/tools/meetings.py
  - api/src/services/meeting_service.py
  - api/src/services/meeting_notify_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/services/calendar_feed_service.py
  - api/src/worker/scheduler.py
  - api/src/worker/errors.py
  - ui/src/features/EditMeeting/MeetingFormDrawer.tsx
  - ui/src/features/EditMeeting/meetingForm.ts
  - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
  - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
  - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
  - ui/src/features/ManageOccurrence/lib/occurrenceActions.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/lib/timeZone.ts
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
findings:
  critical: 0
  warning: 1
  info: 5
  total: 6
  necessity: 0
status: issues_found
---

# Phase 7: Code Review Report, Round 4 (R3 fixes, api + ui)

**Reviewed:** 2026-11-10
**Depth:** deep. I traced the exception row through `recurrence._build`/`expand`, `_current_occurrence`, `_collides`, `set_exception`/`clear_exception`, `meeting_notify._occurrence_notice`, the Telegram re-check, the ICS `_cancelled`/`_stamp` and the bell/Drawer gating. I also traced the failure path through `_skipped`, `_Failures.check`, `scheduler._run_db_job` and `describe_error`.
**Files Reviewed:** 24 (the R3 diff and the callers it touches; tests read, not counted)
**Status:** issues_found

Severity labels: **High** = a Warning that should block the merge; **Medium** = a Warning; **Info**. Nothing is Critical or High.

## Summary

**All 12 R3 items are fixed, and each behavioural fix has a passing test.** Targeted runs:

- pytest: `test_meeting_edits`, `test_recurrence`, `test_meeting_notify`, `test_telegram_fanout`, `test_mcp_meetings`, `test_meetings`: **370 passed**.
- vitest: ManageOccurrence, OccurrenceDrawer, EditMeeting, SettingsPage, getErrorCode, NotificationsPanel: **376 passed**.

What I checked for each regression area:

- **Skip of a moved occurrence (api/ui WR-01).**
  - The skip keeps `start_local` and `duration_min`, and `_build` places it at the moved time with status `skipped`.
  - `expand` adds it as a candidate from outside the window.
  - Restore turns it back into the move, with a collision check. That check is tested.
  - `_current_occurrence` judges every write by the effective start.
  - `meeting_notify` words each case correctly:
    - a skip with `was: move` → `meeting_cancelled` at the moved start;
    - its restore (`was: skip`) → `back_on`;
    - a skip and a restore in one burst → nothing.
  - Reminders skip the skipped move. A queued reminder DM for the moved time is stale while skipped and valid again after the restore (`meeting_start == occ.start`).
  - In ICS it is `STATUS:CANCELLED` at the moved time, and the `restore` row bumps SEQUENCE.
  - REST gives `moved_from: null` for it. `canRestoreOccurrence` and the server agree for scheduled, moved, skipped and skipped-move occurrences.
  - `_last_instant`, `first_starting_after` and `next_occurrences` look only at `action == "move"`. That is correct, because they never return a skipped occurrence.
- **The 0020 CHECK changed in place.** The migration is not on `main` (`git branch --contains` lists only `lane-7/calendar`), so editing it in place is safe. The draft's claim that the new CHECK "now admits a skip with `duration_min` and no `start_local`" is **dropped**: the old CHECK `(action='move') = (start_local IS NOT NULL)` already admitted that row. The only thing newly admitted is a skip with a `start_local`, which is intended.
- **Failure logging (WR-02).**
  - `_skipped` logs only `describe_failure` (the class, plus the `AppError` code or the `StatementError.orig` class) and `traceback.format_tb` frames, with no `exc_info`.
  - `check()` runs outside any `except` block and raises `from None`, so the scheduler's `log.exception` prints only the `MeetingNotifyError` frames.
  - `scheduled_runs.error` is `describe_error(MeetingNotifyError)`, which holds counts and a class name only.
  - The Telegram re-check logs the class only.
  - No path that leaks a title remains.
- **The ≥2-meetings rule (WR-03)** is implemented as the disposition worded it. See IN-04 for what that trade-off costs.
- **Held series DM (WR-04).** It is stale only when the named occurrence is not skipped and has started at its current time. A moved-later or not-yet-started named call is still sent. This matches the disposition.
- **Title deny-list (WR-05).** The server's `_TITLE_HIDDEN` and the client's `HIDDEN_IN_TITLE` hold the same code points, and both refuse Cc, Cs, Zl and Zp. The client sends `title.trim()`, so a leading BOM is trimmed before the request leaves. The only disagreement left is at the ends of a title (IN-01).
- **Drawer held-call line (WR-06).** It is hidden on skipped and cancelled occurrences and worded as the disposition says.
- **Unknown-zone Move preview (IN-04).**
  - `wallToUtc` never returns null for an unknown zone (it falls back through `safeZone`), so the new branch is reachable.
  - The preview repeats the typed date and time with the zone name and has no "Your time" part.
  - One leftover copy problem: IN-05.
- **Prefs switch state (IN-05).** The answer is now kept against `loadedRef.current`. The draft said a refetch read before the effect runs could still flip a switch back. I **dropped** that: the store update renders at sync priority and flushes its passive effects before another fetch response can resolve, so I could not show that the window is reachable.
- **MCP `series_cancelled` (IN-02), the throttle reset (IN-03) and the `joinOpen` removal (IN-06)** are correct.
- **FSD and XSS:** no new cross-layer import, and no new HTML sink. The new strings reach React text only.

**Key concern:** the R3 fix added a collision check to one restore branch only. The plain restore (DELETE) of a move or of a plain skip still puts two calls on the same start, even though the PUT "move back" path refuses exactly that (WR-01 below). It is older than R3 (the gap dates from R1), and R3 made the asymmetry visible.

## Warnings

### WR-01 (Medium): A plain restore can put two occurrences at the same start; only the skipped-move restore and the PUT move-back check for a collision

**File:** `api/src/services/meeting_service.py:1392-1415` (`clear_exception`, the delete branch). Compare `:1283-1286` (`set_exception` checks `_collides` before a move back to the original) and `:1371-1376` (the R3 skipped-move branch, which checks it).

**Issue:** `_collides` ignores skipped occurrences, and a moved occurrence leaves its original slot free. So another occurrence may legitimately be moved onto either slot. The delete branch of `clear_exception` then restores the first occurrence to its original start with no collision check. I reproduced both cases against this tree with a scratch test run on the project's conftest, weekly Thu 20:00 MSK:

1. **Restore of a move.**
   - Move 12 Nov to Sat 14 Nov.
   - Move 19 Nov to 12 Nov 20:00 (allowed).
   - `PUT …/2026-11-12/exception {move, 2026-11-12T20:00}` is refused: **422 `invalid_occurrence_move` `collision`**.
   - `DELETE …/2026-11-12/exception` succeeds: **200**.
   - `GET /meetings` then lists `('2026-11-12','scheduled','2026-11-12T17:00:00Z'), ('2026-11-19','moved','2026-11-12T17:00:00Z')`.
2. **Restore of a plain skip.**
   - Skip 12 Nov.
   - Move 19 Nov onto 12 Nov 20:00 (200).
   - `DELETE` 12 Nov succeeds: **200**, with the same two calls at 17:00Z.

What follows from two calls at one start:

- The calendar gets two events at the same time, and attendees get two 15-minute reminders for the same minute.
- Each occurrence collects its own RSVPs and notes.
- The lead reaches this through **Restore this occurrence**, which has no confirm. The same intent through Move is refused, so the two paths disagree about the same end state.

**Fix:** Check the collision before the delete, the same way the R3 branch does:

```python
    if occ.original_start <= at:
        raise ConflictError("occurrence_past", ...)
    if _collides(meeting, exceptions, day, occ.original_start):
        raise _invalid_move(
            "Another occurrence of this meeting starts at that time.", MOVE_COLLISION
        )
    was = row.action
    await db.delete(row)
```

`_collides` already leaves out the row being cleared (`ex.occurrence_date != day`), so the occurrence never collides with itself. Add both repros above as tests, and update the CLAUDE.md "Meetings" line and the `clear_exception` docstring so that every restore is described as refused on a collision.

## Info

### IN-01: Server `str.strip()` and client `trim()` disagree at the ends of a title

**File:** `api/src/services/meeting_service.py:296` (`raw.strip()`); `ui/src/features/EditMeeting/meetingForm.ts:164-167` (`v.title.trim()` then `hasHiddenCharacter`)

**Issue:** I verified both trims in this repo's Python and in Node:

- **Server strips, client keeps:** Python's `strip()` removes U+001C..U+001F and U+0085 (`isspace()` is True for them), and JS `trim()` keeps them.
- **Result:** a title such as `"Retro\u0085"` (NEL, which appears in some pasted text) is refused client-side with "This title has a hidden character…", while the server would accept it as `"Retro"`.
- **The other direction:** JS trims U+FEFF and Python does not. That is harmless from the form, because the client sends the trimmed title. A raw REST client sending a leading BOM gets `characters`, which is the intended outcome.

It is an edge case, but the stated goal is that the client and the server agree.

**Fix:** Before checking, strip the server's extra whitespace on the client too, or drop the Cc ends: `v.title.replace(/^[\s\x1c-\x1f\x85]+|[\s\x1c-\x1f\x85]+$/g, '')`. Use it both for the check and for the sent value.

### IN-02: A restore refused as `collision` toasts "Pick a different time." on a button that takes no time, and refreshes nothing

**File:** `ui/src/features/ManageOccurrence/ManageOccurrence.tsx:35-43, 63-74`; copy at `ui/src/shared/api/getErrorCode.ts:188-189`; refresh set `lib/occurrenceActions.ts:31-35`

**Issue:** `RestoreOccurrenceButton` maps every failure through `errorMessage(code)`. For the new R3 refusal (a skipped move whose slot another call took), the toast reads "Another occurrence of this meeting already starts then. Pick a different time." Restore takes no time; the lead's way out is **Move this occurrence**.

`invalid_occurrence_move` is also not in `REFRESH_CODES`, so a Drawer that was opened before the other call moved keeps its stale view. No UI test covers this path. If WR-01 is fixed, every restore can hit it.

**Fix:** In the Restore handler, word `invalid_occurrence_move` with reason `collision` as "Another occurrence of this meeting now starts at that time. Move this one instead." Refresh the occurrence, and add a test.

### IN-03: `exception_rules` runs outside the per-meeting savepoints, so one malformed exception row fails every meeting (pre-existing)

**File:** `api/src/services/meeting_notify_service.py:743` (`change_notices`) and `:800` (`reminders`); `api/src/services/telegram_outbox_service.py:646` (`_stale_meeting_dms`)

**Issue:** `meeting_service.exception_rules(db, ids)` parses every row (`recurrence.parse_local(row.start_local)`) for all meetings at once, before the per-meeting `try`.

- **What can break it.** `start_local` is `String(16)` and has no format CHECK. A hand-repaired row that does not parse raises a `ValueError` outside every savepoint.
- **`meeting_notify`.** The whole run fails every minute: no notices or reminders for any meeting. The scheduler's `log.exception` prints the `ValueError`, whose message carries the bad `start_local` but no title.
- **The Telegram re-check** raises out of the claim step in the same way.

This is older than R3, but it contradicts the WR-03 runbook line "one bad meeting alone never fails the run" for exactly the "hand-repaired row" case that the runbook names.

**Fix:** Build the rules per meeting inside the guarded section. Alternatively, have `exception_rules` skip a row it cannot parse and log the meeting id with `describe_failure`. Or narrow the runbook sentence to change rows.

### IN-04: The ≥2-meetings rule means a systemic fault seen by only one meeting never shows as `failed`

**File:** `api/src/services/meeting_notify_service.py:638-654` (`_Failures.check`)

**Issue:** This is the trade-off the disposition chose (WR-03, marked "confirm"). It has a concrete cost:

- In a minute, only meetings with a ready burst or a due reminder are units.
- So when a regression in `notify_user` or a schema drift is hit by just one meeting in a minute, the minute stays `done`. That is the usual case for a small team: one meeting starts within 24 h, or one lead edits one meeting.
- A team that has only one series can never produce a `failed` minute at all.
- The only signal is one WARNING line per meeting and step each hour. `GET /system/jobs` stays green.

**Fix:** None is required if this was accepted. Otherwise, also raise when a single meeting fails in two different steps in one run, or after the same meeting has failed for N consecutive hours. Or surface the throttled count in `GET /system/jobs`.

### IN-05: The unknown-zone warning still says "the preview may be off" although the preview now only repeats the typed time

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:40-41, 208-209`; `lib/occurrenceActions.ts:55-57`

**Issue:** After R3 IN-04, the preview for an unknown zone is "New time: Fri 13 Nov 13:00 (Mars/Olympus, as typed)." It computes no instant, so it cannot be "off". The Alert above it still reads "This browser doesn't know the time zone {tz}, so the preview may be off. The server checks the time."

**Fix:** Change the Alert to "This browser doesn't know the time zone {tz}, so the preview shows the time as typed. The server checks it." Update the UI-SPEC Unknown-zone row to match.

---

_Reviewed: 2026-11-10_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_

## Disposition (orchestrator, 2026-11-10)

- WR-01 FIXED in 7a0e27c7: a plain restore onto a slot another occurrence has taken is 422 `invalid_occurrence_move` `collision` (both the move and the skip case; test fails without the fix).
- IN-02 FIXED in ca26a846: a refused Restore toasts "Another occurrence now starts at that time, so this one can't be restored. Move it instead." and refetches (UI-SPEC row updated).
- IN-05 FIXED in ca26a846: the unknown-zone Alert says the preview shows the time as typed.
- IN-01 ACCEPT: the end-of-title trim difference (server `strip()` vs JS `trim()`) only affects U+001C..U+001F/U+0085 at a title's ends; the client refuses, the user retypes.
- IN-03 ACCEPT: exception rows are written only through `meeting_service` (validated), never by hand; the runbook says never to edit meeting tables by hand.
- IN-04 ACCEPT: the trade-off R3 chose (a single poison meeting is logged, the run stays `done`).

**Code review closed:** R1 1C/25W → R2 0C/9W (2 High) → R3 0C/3H/3M → R4 0C/0H/1M (fixed). No Critical or High open.
