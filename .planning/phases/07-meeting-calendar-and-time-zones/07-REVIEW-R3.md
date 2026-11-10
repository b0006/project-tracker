---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-10T06:20:00Z
depth: deep
round: 3 (R2 fix commits e5f22a5e..74688293, api + ui together)
files_reviewed: 33
files_reviewed_list:
  - CLAUDE.md
  - deploy/README.md
  - docs/ARCHITECTURE.md
  - api/openapi.json
  - api/src/core/errors.py
  - api/src/core/ics.py
  - api/src/core/recurrence.py
  - api/src/integrations/telegram_format.py
  - api/src/schemas/meeting.py
  - api/src/services/calendar_feed_service.py
  - api/src/services/meeting_notify_service.py
  - api/src/services/meeting_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/tests/conftest.py
  - api/src/tests/test_ics.py
  - api/src/tests/test_meeting_notify.py
  - api/src/tests/test_meetings.py
  - api/src/tests/test_recurrence.py
  - api/src/tests/test_telegram_fanout.py
  - ui/src/entities/Meeting/lib/formatMeetingTime.ts
  - ui/src/features/EditMeeting/meetingForm.ts
  - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
  - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
  - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
  - ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx
  - ui/src/features/RsvpMeeting/RsvpControl.tsx
  - ui/src/features/RsvpMeeting/lib/pastAnswer.ts
  - ui/src/shared/lib/codePoints.ts
  - ui/src/widgets/MeetingList/MeetingList.tsx
  - ui/src/widgets/MeetingList/MeetingRow.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
  - ui/src/shared/api/getErrorCode.ts
findings:
  critical: 0
  warning: 6
  info: 6
  total: 12
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report, Round 3 (R2 fixes, api + ui)

**Reviewed:** 2026-11-10
**Depth:** deep (cross-file: the outbox claim path, the scheduler, the read model, the bell, the Drawer)
**Files Reviewed:** 33 (the R2 diff, plus the callers it touches: `worker/scheduler.py`, `worker/errors.py`, `api/v1/notifications.py`, `mcp_server/tools/meetings.py`, `meeting_service.set_exception/clear_exception/_answerable`)
**Status:** issues_found

Severity labels used below: **High** = Warning that should block the merge; **Medium** = Warning; **Info**. Nothing is Critical.

## Summary

**Are the R2 items fixed?** Yes, all of them. Each one has a regression test that passes. I ran these targeted suites:

- pytest: `test_recurrence`, `test_ics`, `test_meeting_notify`, `test_telegram_fanout`, `test_meetings` (326 passed).
- vitest: NotificationsPanel, ManageOccurrence, OccurrenceDrawer, codePoints, formatMeetingTime, RsvpMeeting, SettingsPage, MeetingsPage, EditMeeting (367 passed).

What I checked per item:

- **api WR-01 is fixed.** The heading regex is linear. I probed `## T ##`, `# x # # …` and runs of 10,000 characters: each took under 1 ms, with the same meaning as before.
- **api WR-02 is fixed** as the disposition worded it. It has a side effect (WR-04 below).
- **api WR-03 is fixed** as worded. Two defects come with it (WR-02, WR-03 below).
- **api IN-02 and IN-03 are fixed.** IN-02 refuses a little more than it should (WR-05).
- **api IN-06 is fixed.** `first_starting_after` is bounded: at most two `expand` windows (366 + 34 days), and it stops at the series' end and at `_CEILING`. The cost per burst is small. `cap_occurrences` handles `room > len(past)` correctly: a negative slice start keeps every past row.
- **`series_cancelled` is fixed for REST and ICS.** The read model computes it once, and `_cancelled` in the feed follows `cancelled_by_series`. MCP does not carry it (IN-02 below).
- **ui WR-01 and WR-06 are fixed.** The Join rules are right. One guard is now redundant (IN-06).
- **ui WR-02 is fixed** (IN-04 is a leftover).
- **ui WR-03 and IN-01 are fixed.** The `carried` logic is correct for calls up to 8 h, which cannot span two midnights.
- **ui WR-04 is fixed as the UI rule, but the skip of a moved occurrence is a new trap (WR-01 below).**
- **ui WR-05 is fixed.** `answerView`'s order matches `_answerable` (cancelled series → 409 `meeting_cancelled`).
- **ui IN-06 is fixed, with a wording defect (WR-06).**
- **ui IN-02 is fixed** for the case it tests. A narrower flip-back remains (IN-05).
- **ui IN-03, IN-04, IN-05 and IN-07 are fixed.**
- **FSD holds:** the diff adds no import across layers.
- **No XSS sink was added.** The new strings (`occ.tz` in the Alert, the Drawer line, the bell "is off") reach React text only.

**Key concerns:**

1. A lead can now Skip a moved occurrence whose original start has passed. The skip cannot be undone, even though the confirm says "you can restore it before it starts" (WR-01).
2. The new traceback logging prints SQLAlchemy `[parameters: …]` into the worker log, and those carry meeting titles. The `from self.first` chain also brings that traceback into the scheduler's `log.exception` (WR-02).
3. One poison meeting turns `meeting_notify` into `failed` whenever no other meeting has something due. In those minutes it logs a full ERROR traceback every minute, and the runbook then tells the operator it is a code fault (WR-03).

## Warnings

### WR-01 (High): Skip on a moved occurrence can't be undone once the original start has passed, but the confirm promises a restore

**File:** `ui/src/features/ManageOccurrence/ManageOccurrence.tsx:165-170`, `:216-220`. Server: `api/src/services/meeting_service.py:1135-1152` (`_current_occurrence`), `:1229-1236` (skip), `:1337-1355` (restore). Also `api/src/core/recurrence.py:164-182` (`_build`).

**Issue:**

The R2 WR-04 fix shows **Skip this occurrence** on a moved occurrence whose original start has passed. The test covers that case (`ManageOccurrence.test.tsx` "a moved occurrence whose original start has passed offers Move and Skip").

What happens on the server:

- The skip replaces the move row with `action='skip', start_local=None`. `_build` then gives the skipped occurrence `start = original_start`, which is in the past.
- From then on, every lead write on that date goes through `_current_occurrence`, which checks `occ.start <= at` and answers 409 `occurrence_past`. That covers a move back to the moved time and a restore.
- The UI agrees and hides every action, because `canChangeOccurrence` reads the skipped `start`.

So the skip is permanent. The lead cannot put the call back at its moved time, even though that time is still ahead. The confirm still reads "…and you can restore it before it starts."

There is a second, smaller trap when the original start is still ahead. Restore then brings the occurrence back to the **original** time, not to the moved time it had before the skip. Nothing in the confirm or in the "Occurrence restored." toast says so.

The R2 fix report lists WR-04 under "confirm". This is the case that needs confirming.

**Fix:** Word the confirm by the case. Better still, make the server keep the moved time on a skip of a moved occurrence. Minimal UI fix:

```tsx
const originalPassed = occ.status === 'moved' && occ.moved_from !== null && Date.parse(occ.moved_from) <= now
content: originalPassed
  ? "Attendees get a notice that this one is off. The rest of the series stays. This can't be undone: its original time has passed."
  : occ.status === 'moved'
    ? 'Attendees get a notice that this one is off. The rest of the series stays. Restoring it later puts it back at its original time, not the moved one.'
    : 'Attendees get a notice that this one is off. The rest of the series stays, and you can restore it before it starts.',
```

Add a test that, after this skip, the Drawer offers no Restore and no Move.

There is a server-side alternative that keeps the skip reversible. On a skip of a moved occurrence, keep `start_local` on the row (`action='skip'`, `start_local=<moved>`). Then `_build` uses the moved instant as the start of the skipped occurrence, and a later move or restore is judged against that time. This would need `ExceptionRule.__post_init__` to allow it, and a migration note.

### WR-02 (High): The traceback logging puts user text (meeting titles) in the worker log, every minute when the run fails

**File:** `api/src/services/meeting_notify_service.py:609-616` (`raise … from self.first`) and `:634-641` (`exc_info=… exc`). The scheduler logs at `api/src/worker/scheduler.py:407`.

**Issue:**

R2 WR-03 says the first line of each run "carries the traceback (DB-only code: no token, no call link in it)", and the disposition requires "no user text in the message". That holds for the class name. It does not hold for the traceback text.

- **What leaks.** A failure inside a burst or a reminder savepoint is usually a SQLAlchemy `StatementError`, for example an `IntegrityError` or `OperationalError` from the `notify_user` flush or the ledger insert. Its `str()` carries `[SQL: …] [parameters: (…)]`, and those parameters include `payload_json` with `"title": <meeting title>`. The engine has no `hide_parameters=True` (`core/db.py:38`).
- **Reproduced.** A unique-violation INSERT logged with `exc_info=exc` printed `[parameters: ('{"title":"Secret retro"}',)]`.
- **The project's own rule.** `worker/errors.py` exists exactly for this ("a SQLAlchemy error's repr carries `[SQL: …] [parameters: …]` (report text, payload values)"), and the scheduler stores `describe_error(exc)` for that reason.
- **The scheduler path.** `MeetingNotifyError` is raised `from self.first`, so `scheduler._run_db_job`'s `log.exception(...)` prints the chained cause's full text at ERROR. The hourly throttle does not apply there. Every failed minute writes it again (see WR-03).
- **Tokens.** No token was found. The Telegram bot token is redacted by `TokenRedactingFilter`, and the payload holds no `call_url` (`_payload`). The titles are the user text in question.

**Fix:**

```python
# _skipped: log a sanitised cause plus the frames only, never str(exc)
import traceback
from ..worker.errors import describe_error  # or move describe_error to core
...
log.warning(
    "meeting_notify: meeting %s skipped (%s): %s%s",
    meeting_id, step, describe_error(exc),
    "" if failures.traced else "\n" + "".join(traceback.format_tb(exc.__traceback__)),
)

# _Failures.check: no chained cause reaches the scheduler's log.exception
raise MeetingNotifyError(...) from None
```

Alternatively, set `hide_parameters=True` on the engine. That is a broader change and needs an ADR. Add a test that a `notify_user` raising `sqlalchemy.exc.IntegrityError("INSERT …", {"payload_json": '{"title": "Secret"}'}, Exception("x"))` leaves no "Secret" in `caplog.text`, scheduler records included.

### WR-03 (High): One poison meeting makes `meeting_notify` fail and log an ERROR traceback every minute, and the runbook calls that a code fault

**File:** `api/src/services/meeting_notify_service.py:606-617`, `:703`, `:770`, `:822`, `:903`. Runbook: `deploy/README.md:149`. The test that hides it: `api/src/tests/test_meeting_notify.py` `test_a_meeting_that_keeps_failing_is_logged_once_an_hour`.

**Issue:**

A unit is "a ready burst, a meeting's due-reminder group, or a failed expansion". A healthy meeting counts as a unit only in a minute where it has a ready burst or an occurrence starting within 24 h (`due_lead`).

Take one meeting whose zone the tzdata dropped, or one hand-repaired change row. In every minute where no other meeting starts within 24 h, the poison meeting's 1–2 failing units are the only units. `check()` raises, and the minute is `failed`. For a team with a weekly sync that is most of the week (nights, weekends, the days between calls).

Consequences:

- **Status.** `GET /system/jobs` shows `meeting_notify` flapping between `failed` and `done` depending on the calendar.
- **Log flood.** `scheduler._run_db_job` calls `log.exception` at ERROR with the chained traceback once per failed minute, up to 1,440 a day. The new hourly throttle (`STUCK_LOG_EVERY`) only covers the warning line, so its purpose is defeated, and each traceback carries the WR-02 text.
- **Wrong runbook advice.** `deploy/README.md:149` says "When every meeting of a minute fails (a code fault, not one bad row) … that needs a code fix, not the steps below". That steers the operator away from the cursor procedure, which is the right fix here.
- **The test hides the case.** `test_a_meeting_that_keeps_failing_is_logged_once_an_hour` puts a healthy meeting with due reminders next to the poison one "all along", so the case where the poison meeting is alone is never exercised.

**Starvation and re-send: none (verified).**

- A healthy unit that has work makes the minute `done` and commits.
- The all-failed rollback discards nothing: every unit failed inside its own savepoint.
- A failed minute is never re-run. `RETRY_AFTER` is 60 s, and `_run_meeting_notify` only runs the current minute's period (see IN-01). So there is no double send, and the ledger dedupes anyway.

**Fix:** Count the distinct meetings that failed. Raise only when at least two different meetings failed and none succeeded, or when every ready burst failed while at least two existed. Tell a single failing meeting apart from a systemic fault:

```python
@dataclass
class _Failures:
    attempted: int = 0
    failed: int = 0
    failed_meetings: set[int] = field(default_factory=set)
    ...
    def check(self) -> None:
        if self.attempted and self.failed == self.attempted and len(self.failed_meetings) >= 2:
            raise MeetingNotifyError(...) from None
```

Then:

- Put `failed_meetings.add(meeting_id)` in `_skipped`.
- Fix the runbook sentence to match ("when two or more meetings fail in the same minute and none succeeds").
- Add a test with the poison meeting alone: the minute is `done` and nothing is logged at ERROR.

### WR-04 (Medium): A queued series DM is now sent after its named call was moved earlier and has already happened

**File:** `api/src/services/telegram_outbox_service.py:595-598`. Expiry: `:459`, `:546-551`. The DM text: `api/src/integrations/telegram_format.py:203-218`.

**Issue:**

After R2 WR-02, a series notice (`meeting_created`, or a series `meeting_changed`) is stale only for a cancel or a reader taken off. Its row still expires at the payload `start`, the named next call's start *as it was at fan-out*, and its DM still prints that time plus **Join**.

The case: the invite is queued at 23:00 and held for the quiet hours until 09:00. At 07:00 the lead moves Thursday's 10:00 call to 08:00.

- The move notice is queued with `expires_at = 08:00` and still held. It fails `expired` at 08:00.
- At 09:00 the invite is not stale and not expired (10:00), so it goes out: "New meeting · Retro · Thu 12 Nov 10:00 · Join".
- The call already took place at 08:00, and no correcting message ever arrives.

Before R2 this row failed `meeting_changed`. The same happens with a second series retime whose own DM expires first.

**Fix:** Keep the series rule, but drop a series DM whose named call has already started at its current position:

```python
if note.reason == "meeting_created" or (note.reason == "meeting_changed" and payload.get("scope") == "series"):
    if note.user_id not in attendees:
        return True
    occ = recurrence.occurrence_on(meeting_service.rule_of(meeting), exceptions, day)
    return occ is not None and occ.status != "skipped" and occ.start <= now  # the named call already began
```

This needs `now` passed into `_meeting_dm_stale`. Add a parametrized case "anchor moved earlier, already started → failed".

### WR-05 (Medium): IN-02 refuses legitimate emoji, and the UI words the refusal as a length problem

**File:** `api/src/services/meeting_service.py:279-297`. UI: `ui/src/shared/api/getErrorCode.ts:176`, `ui/src/features/EditMeeting/meetingForm.ts:86-87, 150-151`, `ui/src/features/EditMeeting/MeetingFormDrawer.tsx:219-220`.

**Issue:**

`_TITLE_REFUSED` now includes `Cf`, with only ZWJ and ZWNJ exempt. That refuses two kinds of text that users really type or paste:

- **Emoji tag sequences.** The England, Scotland and Wales flags (🏴 + U+E0067… + U+E007F). I verified that the tag characters are all `Cf` in this Python.
- **The soft hyphen U+00AD**, which comes along when text is pasted from web pages and Word.

Leading BOMs and LRM/RLM marks are also refused. That part is intended, but `strip()` does not remove U+FEFF, so a title pasted with a BOM fails.

Every refusal maps to the field line "Give the meeting a title of up to 120 characters." That is wrong for a title of 10 characters with a hidden mark in it, and the lead can't see what to fix. A pasted tab (Cc) hits the same line.

**Fix:**

1. **Server:** also keep the tag characters U+E0020..U+E007F when they follow U+1F3F4 (or keep the whole tag block). Optionally add `extra.reason` on `invalid_meeting_title` (`length` | `characters`), the same pattern as `invalid_occurrence_move`.
2. **Client:** mirror the rule in `checkValues` so the lead learns before sending:

   ```ts
   const HIDDEN = /[\p{Cc}\p{Cs}\p{Zl}\p{Zp}\p{Cf}]/u
   const hasHidden = (s: string) => [...s].some((ch) => ch !== '\u200c' && ch !== '\u200d' && HIDDEN.test(ch))
   // after the length checks:
   else if (hasHidden(title)) errors.title = COPY.titleHidden
   ```

3. **Exact copy (proposed, for 07-UI-SPEC):**
   - `COPY.titleHidden` (the client check): **"This title has a hidden character, often from pasted text. Retype the title to remove it."**
   - `invalid_meeting_title` in `getErrorCode.ts` (the server fallback, which covers both causes): **"Give the meeting a title of up to 120 characters, on one line, with no hidden characters."**
   - If `extra.reason` is added: `length` → "Give the meeting a title of up to 120 characters."; `characters` → the `titleHidden` line above.

### WR-06 (Medium): The Drawer's "this call was already on" line shows on a skipped occurrence of a cancelled series

**File:** `ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx:241-246`

**Issue:**

The line is gated on `occ.status !== 'cancelled' && occ.cancelled_at`, which is also true for:

- **A skipped occurrence from before the cancel.** `occurrence_status` keeps it `skipped`, and leads see skipped rows. The Drawer then shows the "This occurrence is skipped." Alert and, right under it, "This meeting was cancelled on …; this call was already on." The two lines contradict each other.
- **Any past held occurrence from weeks before the cancel.** "Already on" reads as "was under way", which is true only for the call that was running at the cancel.

**Fix:**

```tsx
{occ.status !== 'cancelled' && occ.status !== 'skipped' && occ.cancelled_at && (
  <Text type="secondary" style={small}>
    {Date.parse(occ.start) < Date.parse(occ.cancelled_at) && Date.parse(occ.end) > Date.parse(occ.cancelled_at)
      ? `This meeting was cancelled on ${d}; this call was already on.`
      : `This meeting was cancelled on ${d}, after this call.`}
  </Text>
)}
```

Here `d` is the formatted date. Add a test for a skipped occurrence on a cancelled series.

## Info

### IN-01: The `MeetingNotifyError` docstring promises retries that never happen

**File:** `api/src/services/meeting_notify_service.py:594-597` (and the disposition's "at most 3 attempts per period")

**Issue:** A `failed` minute is re-claimable only `RETRY_AFTER` (60 s) after it finished. By then the period is no longer the current minute, so `_minute_keys` never offers it again, and `_run_meeting_notify` would skip it anyway. A failed minute is therefore never retried: the next minute's own run is the retry. That behaviour is correct (no double send), but "retried, at most 3 attempts a minute" is false.

**Fix:** Change the docstring to "…is `failed` in `scheduled_runs`; it is not retried, since the next minute's run picks the same work up (the ledger dedupes)."

### IN-02: MCP `upcoming_meetings` doesn't say a series is cancelled

**File:** `api/src/mcp_server/tools/meetings.py:59-93`

**Issue:** REST rows now carry `series_cancelled`. The MCP row gives a call that was under way when its series was cancelled as `status: "scheduled"` with no flag, so an AI client reads the series as alive. REST, MCP and ICS are meant to agree (CLAUDE.md "one read model").

**Fix:** Add `"series_cancelled": view.series_cancelled` to `_row` and to the tool docstring.

### IN-03: The hourly throttle never resets when a meeting recovers

**File:** `api/src/services/meeting_notify_service.py:630-633`

**Issue:** `_stuck_logged[(meeting, step)]` is never cleared when the meeting succeeds. Say a meeting fails, recovers after a cursor fix, then fails again within the hour with a different cause: that new failure is not logged at all, and its traceback is lost.

**Fix:** In `change_notices` and `reminders`, `_stuck_logged.pop((meeting_id, step), None)` after a unit succeeds.

### IN-04: For an unknown zone, the Move preview still states a confident time with the browser's zone label

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:209, 247`. Helpers: `ui/src/features/ManageOccurrence/lib/occurrenceActions.ts` (`movePreview`).

**Issue:** When `!canFormatZone(occ.tz)`, `movePreview` falls back through `safeZone` to the browser's zone. It prints, for example, "New time: Mon 9 Nov 13:00 YEKT.", labelled with the browser's zone rather than the meeting's, and the "Your time" comparison is computed from that wrong instant. The new warning hedges this, but the line still looks authoritative.

**Fix:** For an unknown zone, show only "New time: {date} {time} ({occ.tz}, as typed)." with no zone label and no "Your time" part.

### IN-05: The prefs can still flip back when another switch's refetch lands mid-flight

**File:** `ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx:57, 89, 98-101`

**Issue:** `over` is captured when a switch is toggled. The sequence:

1. Toggle A, then B.
2. A answers, and its invalidation refetch (L1) is read before B's PUT commits.
3. B answers and is stored against L0.
4. `confirmed.over` (L0) is not `loaded` (L1), so B shows its old value until B's own refetch lands.

That is the R1 IN-06 flicker, still reachable. It is cosmetic.

**Fix:** Read the current `loaded` at answer time through a ref (`loadedRef.current`). Store `over: loadedRef.current`, and keep the existing `values` when `c.over === loadedRef.current`.

### IN-06: Already-defended-elsewhere: the start comparison in `joinOpen` is redundant

**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:152-156` (called only at `:243`)

**Category:** necessity

**Issue:** `joinOpen` has one caller, and that caller runs only when `!moved`. `moved` is `Date.parse(occurrence.start) !== Date.parse(start)` whenever the occurrence is present with a valid instant (`:239-240`). So `Date.parse(occ.start) !== Date.parse(start)` inside `joinOpen` can never be true. The grep shows no other caller.

**Fix:** Drop the line, or keep it with a comment that it guards future callers. Either way it is a scope decision, not a defect.

---

_Reviewed: 2026-11-10_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
