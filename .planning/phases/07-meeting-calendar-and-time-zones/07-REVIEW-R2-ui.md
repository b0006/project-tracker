---
phase: 07-meeting-calendar-and-time-zones
round: 2
scope: ui fix commits (Fixer B), git diff 28637f18..HEAD -- ui
reviewed: 2026-11-10T22:30:00Z
depth: deep
files_reviewed: 25
files_reviewed_list:
  - ui/src/app/providers/StoreProvider/devTools.ts
  - ui/src/entities/Meeting/api/cacheTags.ts
  - ui/src/entities/Meeting/index.ts
  - ui/src/entities/Meeting/lib/formatMeetingTime.ts
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts
  - ui/src/features/EditMeeting/MeetingFormDrawer.tsx
  - ui/src/features/EditMeeting/meetingForm.ts
  - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
  - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
  - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
  - ui/src/features/ManageOccurrence/index.ts
  - ui/src/features/ManageOccurrence/lib/occurrenceActions.ts
  - ui/src/features/RsvpMeeting/RsvpControl.tsx
  - ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx
  - ui/src/pages/MeetingsPage/MeetingsPage.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/lib/codePoints.ts
  - ui/src/shared/lib/timeZone.ts
  - ui/src/widgets/MeetingList/MeetingList.tsx
  - ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
  - ui/src/pages/MeetingsPage/MeetingsPage.test.tsx (and the other changed *.test.* files, for test reliability only)
findings:
  critical: 0
  warning: 6
  info: 7
  total: 13
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report, Round 2 (ui fix commits)

**Reviewed:** 2026-11-10
**Depth:** deep (cross-file: UI ↔ the API contract in `api/src/services/meeting_service.py`, `api/src/api/v1/notifications.py`, and the antd 6.3.6 / `@rc-component/drawer` 1.4.2 / `@rc-component/input` sources in `ui/node_modules`)
**Files Reviewed:** 25 (24 source files, plus the changed tests for reliability)
**Status:** issues_found

Severity: no Critical findings. Each WR- item is tagged **High** or **Medium**. IN- items are Info.

## Summary

All 23 R1 FIX items from Fixer B are in the code, and the targeted suites pass:
- `NotificationsPanel ManageOccurrence RsvpMeeting OccurrenceDrawer formatMeetingTime codePoints`: 6 files, 198 tests.
- `MeetingsPage EditMeeting SettingsPage TimeZoneSelect SubscribeCalendar devTools cacheTags timeZone getErrorCode MyWork`: 13 files, 460 tests.

Most fixes are sound:
- The RSVP reason semantics match the API. Maybe sends no `reason` key, Going sends `reason: null`, and Can't with an emptied field sends `reason: null`, which the route reads through `model_fields_set`.
- The antd 6 `focusable={{ focusTriggerAfterClose: false }}` is a real prop in 6.3.6. `useFocusable` merges it over the default `trap`, and rc-drawer releases the trap when `open` turns false, before `afterOpenChange(false)`.
- `count.exceedFormatter` is skipped while an IME composition runs and applied on `compositionEnd`, in both `@rc-component/input` and `@rc-component/textarea`.
- The week bounds match the server's `_bounded` dates.
- No XSS was introduced, and the FSD import direction holds in the diff.

The fixes did introduce new defects, and two hand-off items were missed:
1. **WR-01:** the bell's Join fallback treats `occurrence: null` as "no data", but the server uses it for "the date is gone".
2. **WR-02:** the new client-side past check in the Move modal uses `Intl` in exactly the unknown-zone case that WR-03 was fixed for.
3. **WR-03:** the WR-03 regrouping and the IN-02 `+1 day` marker combine into a wrong time line under Today.
4. **WR-04:** hiding Restore leaves a lead with no way to skip a moved occurrence.
5. **WR-05:** the in-progress occurrence of a cancelled series still shows an RSVP group that always gets a 409.
6. **WR-06:** hand-off item 2 (word the time from `occurrence.start`) was dropped, and the fix report does not say so.

Two findings were confirmed by running the real modules in the scratchpad (`vitest` with a scratch config, `TZ=Asia/Yekaterinburg`):
- `formatMeetingTime` of Sun 23:30 to Mon 00:30 Moscow with `range, weekday:false` gives `"23:30–00:30 +1 day"`.
- `wallToUtc('2026-11-09','10:00','Mars/Olympus')` gives `05:00Z`, which is the browser's zone, not the organizer's.

## R1 FIX verification

| R1 item | Fixed in code | Test proves it | Note |
|---|---|---|---|
| core WR-01 week bounds | yes (`isShownWeek`, `shiftDayKey` from UTC parts, buttons disabled) | yes | `FIRST_WEEK`/`LAST_WEEK` checked against `meeting_service._bounded` (it bounds the UTC date of the instant): correct for UTC−12 to UTC+14 |
| core WR-02 zonedMidnight | yes (`wallToUtc(key,'00:00')`) | yes | |
| core WR-03 cross-midnight grouping | yes | yes | but see **WR-03** and **IN-01** |
| core WR-04 Drawer focus | yes (`focusable`, `afterOpenChange`) | partly | the Edit series path is a guard that passes either way (the fixer says so); UAT 1 stays needed |
| core WR-05 renamed zones | yes | yes | |
| core IN-01..IN-06 | yes | yes, or a removal | |
| features WR-01 RSVP reason | yes | yes | matches `set_rsvp`'s `KEEP_REASON` |
| features WR-02 `webcal_url` | yes | yes | |
| features WR-03 Move prefill | yes (`start_local`) | yes | the server's `start_local` is `wall(start, tz)`, so it holds for a moved occurrence too; the past check added for WR-04 undoes part of this, see **WR-02** |
| features WR-04 move refusal wording | yes | yes | see **WR-02** and **IN-04** |
| features WR-05 bell Join | yes | yes | the `occurrence: null` branch is wrong, see **WR-01** |
| features IN-01, IN-03..IN-06, IN-08 | yes | yes, or a removal | IN-03 edge case in **IN-05**, IN-05 edge case in **IN-03**, IN-06 race in **IN-02** |
| Contract follow-ups (notes / restore / back_on / my_reason) | yes | yes | Restore gating causes **WR-04**; a cancelled-series RSVP was not handled (**WR-05**); the `occurrence.start` wording was not done (**WR-06**) |

## Narrative Findings (AI reviewer)

## Warnings

### WR-01 (Medium): The bell shows Join for a call the series no longer has (`occurrence: null` is read as "no data")

**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:149-155` (used at 233); test `NotificationsPanel.test.tsx` "with no occurrence, Join lasts the series length"
**Issue:** `joinOpen` has a fallback for `meeting.occurrence === null`: Join stays while `!meeting.cancelled && now < start + duration_min`. The server defines `null` differently (`api/src/schemas/event.py` `NotificationMeeting` docstring; `api/v1/notifications.py:_occurrence`): it means "the payload names none, **or a date the series no longer has**". It also returns `null` when expansion raises.
- A 15-minute reminder always carries `occurrence_date` (the test helper `fifteen()` sets `occurrence_date: '2026-11-12'`). So for a reminder, `null` in practice means the occurrence is gone. For example, the lead retimed the series to another weekday, or moved Ends earlier, within the reminder window.
- The bell still offers **Join** to a call that will not happen. That is the stale-Join problem WR-05 set out to remove.
- The new test "with no occurrence, Join lasts the series length (90 minutes)" uses a payload with `occurrence_date` and pins the wrong behaviour.

**Fix:**
```ts
const joinOpen = (meeting: NotificationMeeting, p: NotificationMeetingPayload, start: string, now: number) => {
  const occ = meeting.occurrence
  // The server sends null for "names no date" or "a date the series no longer has".
  if (!occ) return !isDayKey(p.occurrence_date) && !meeting.cancelled && now < Date.parse(start) + meeting.duration_min * 60_000
  ...
}
```
Change the test so that a payload with `occurrence_date` and `occurrence: null` shows no Join.

### WR-02 (Medium): The Move modal's new past check reads the wall time in the browser's zone when this browser does not know `occ.tz`

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:58-64` (and `100`)
**Issue:** The R1 WR-03 fix stopped prefilling through `Intl`, because `Intl` may not know `occ.tz`. The R1 WR-04 fix then added `wallToUtc(v.date, v.time, tz)`. For an unknown zone that falls back to the browser's zone (`safeZone`). Running it in the scratchpad gave `wallToUtc('2026-11-09','10:00','Mars/Olympus')` = `05:00Z` with a Yekaterinburg browser.

Take an organizer zone west of the browser, for example a UTC−5 zone with a UTC+5 browser:
- A start later today in the organizer's zone is refused with "That time has passed. Pick a later one." The server would accept it, and the client never sends it.
- The opposite error, a past time passing the check, is harmless, because the server answers `reason: past`.

So the lead cannot move an occurrence to a slot that is valid, in the exact case WR-03 targeted. R1 also asked for a warning, or a disabled Move, when `!canFormatZone(occ.tz)`, because `movePreview` is wrong too. That part was not done.
**Fix:**
```ts
if (canFormatZone(tz)) {
  const at = wallToUtc(v.date, v.time, tz)
  if (at !== null && Date.parse(at) <= now) errors.time = COPY.past
}
// …and, when !canFormatZone(occ.tz), show an inline Alert above the fields:
// "This browser doesn't know {occ.tz}; the preview may be off. The server checks the time."
```
Add a test with `Mars/Olympus` and a time that is in the future for the organizer but in the past in the browser's zone.

### WR-03 (Medium): A call carried over to Today reads as tonight to tomorrow (`23:30–00:30 +1 day` under "Today · Mon 9 Nov")

**File:** `ui/src/widgets/MeetingList/MeetingList.tsx:54` together with `ui/src/entities/Meeting/lib/formatMeetingTime.ts:151-156` (rendered by `MeetingRow.tsx:48-54`)
**Issue:** R1 WR-03 moves an occurrence that started yesterday and is still on to **today's** group. R1 IN-02 appends ` +1 day` when the end falls after the **start's** viewer date. The row passes `weekday: false`, and `sameDate` compares the viewer and organizer dates of the start, not the heading's date, so no weekday is shown.

Run on the real module, the row under "Today · Mon 9 Nov" reads `23:30–00:30 +1 day`. That means "today 23:30 to tomorrow 00:30", when the call is actually ending in 20 minutes. The Week tab has the same problem, under "Mon 9 Nov". The **Now** tag softens it, but the time line is wrong for the one row the WR-03 fix exists to show. The new tests do not check that row's time line.
**Fix:** In the lists, show the start's weekday when the row is grouped under a different day than its start. For example, pass a `groupDay` to `MeetingRow` and call `formatMeetingTime(..., { weekday: dayKeyOf(occ.start, viewerZone) !== groupDay })`. The line then reads `Sun 23:30–00:30`, and ` +1 day` is not needed. Alternatively, drop ` +1 day` when the end's date equals the heading's date. Add a `timeLines()` assertion to "a call still on from yesterday sits first under Today".

### WR-04 (High): A moved occurrence whose original start has passed cannot be skipped from the UI

**File:** `ui/src/features/ManageOccurrence/ManageOccurrence.tsx:161,215-222`; `lib/occurrenceActions.ts:26-27`
**Issue:** For `changed` (skipped or moved), the Manage row renders Restore **instead of** Skip. The contract follow-up now hides Restore when `moved_from` has passed, and puts nothing in its place.

Take an occurrence moved from Monday to Thursday. On Tuesday the lead sees only **Edit series**, **Move this occurrence** and **Cancel meeting**, so there is no way to call off just Thursday's occurrence. The server allows it: `put_exception` with `action: 'skip'` on a moved occurrence is accepted, and it records `was: 'move'` (`meeting_service.py`, the skip branch). The only workarounds are a fake Move or cancelling the whole series. This is a common case, since moves usually go to a later date. UI-SPEC row 374 only says that Restore is hidden there. It does not say that Skip goes away.
**Fix:**
```tsx
{changeable &&
  (changed && canRestoreOccurrence(occ, now) ? (
    <RestoreOccurrenceButton occurrence={occ} block={block} />
  ) : occ.status !== 'skipped' ? (
    <Button icon={<StopOutlined aria-hidden />} danger block={block} onClick={skip}>Skip this occurrence</Button>
  ) : null)}
```
Update UI-SPEC row 374 ("…Restore not on a moved one whose original start has passed; Skip is offered there instead"), and extend the test "a moved occurrence whose original start has passed offers Move but no Restore" so that it expects Skip.

### WR-05 (Medium): The in-progress occurrence of a cancelled series still shows the answer group, and every answer gets a 409

**File:** `ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx:161,252-262`; `ui/src/features/RsvpMeeting/lib/pastAnswer.ts:34-45`; rows in `pages/MeetingsPage/MeetingsPage.tsx` `renderActions`
**Issue:** After API WR-02, an occurrence that was under way when the series was cancelled keeps `status: 'scheduled'`. `answerView` checks only `status`, `is_attendee` and `end`, so it returns `'control'` for that occurrence:
- The Drawer and the row show **Going / Maybe / Can't** and **Clear my answer**.
- `set_rsvp` and `clear_rsvp` both go through `_answerable` → `_not_cancelled(meeting)` (`meeting_service.py:1625`), so every click answers 409 `meeting_cancelled` with the toast "This meeting is cancelled, so it can't be changed."
- Hand-off item 6 asked the UI to keep each row's own status. Nothing gates the answer group on the series being cancelled.

Rows cannot tell: `MeetingOccurrence` has no `cancelled_at`. The Drawer can, because `MeetingOccurrenceDetail.cancelled_at` is there. The window is narrow (the series was cancelled during the call), but the control is broken for its whole duration.
**Fix:** In the Drawer, treat `occ.cancelled_at !== null` as `'none'` for the answer, and keep Join. For rows, either ask the API for a `series_cancelled` flag on `MeetingOccurrence`, or ask it to let `set_rsvp` accept an answer for an in-progress held occurrence. Record the choice in the disposition.

### WR-06 (Medium): Hand-off item 2 was dropped: bell reminders still word the time from the notice, not from `occurrence.start`

**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:229-241`
**Issue:** Hand-off item 2 in `07-REVIEW-FIX-api.md` asked: "For a moved occurrence, word the time from `occurrence.start`." The bell still words every reminder from `p.start`.
- After a move, a 24-hour reminder reads "Weekly sync tomorrow at 20:00" with the old time.
- A skipped or cancelled occurrence is still announced as happening, even though the server now provides `occurrence.status` and `occurrence.start` for this purpose.
- `07-REVIEW-FIX-ui.md` lists the hand-offs as done and does not mention this item. The bell now hides Join for a moved call but still states the old time on the 24-hour row.

**Fix:** For `meeting_reminder`, take `start` from `n.meeting?.occurrence?.start` when it is present. When `occurrence.status` is `skipped` or `cancelled`, or the series is cancelled with no occurrence, render "{title} on {day} is off." (the existing cancelled wording) instead of the reminder line. Add one test each for a moved and a skipped occurrence.

## Info

### IN-01: The previous week loses its in-progress Sunday call after midnight

**File:** `ui/src/widgets/MeetingList/MeetingList.tsx:54,128`
**Issue:** `groupByDay` moves a still-running cross-midnight occurrence to **today** whatever week is shown. Suppose that at Mon 00:10 the viewer opens **Previous week**. The server returns Sunday's 23:30 call, because it overlaps that window. It is keyed to this Monday, which is not in that week's `inWeek`, so it disappears from Sunday.
**Fix:** Move an occurrence to today only when today is inside the rendered range: pass `inWeek` and `today`, and fall back to the start day otherwise.

### IN-02: Reminder switches: a late answer from an earlier PUT can briefly undo a later switch

**File:** `ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx:52,82-84`
**Issue:** `confirmed` holds one whole-prefs answer, and the last PUT to resolve wins. Two different switches toggled quickly both capture the same `loaded`. If the first PUT's answer arrives after the second's, it is stored last. It does not include the second change, so the second switch flips back until the `MeetingPrefs` refetch lands. This is the R1 IN-06 symptom in a narrower form.
**Fix:** Keep a per-key confirmed value (`Partial<Record<PrefKey, boolean>>`) taken from each answer's own key, or ignore an answer whose request started before the last one saved.

### IN-03: `clipCodePoints` can cut inside a grapheme (ZWJ family, skin tone, flag)

**File:** `ui/src/shared/lib/codePoints.ts:13-14`
**Issue:** The cut counts code points as the server does, so the 120th or 300th code point can fall inside `👨‍👩‍👧` or `🇷🇺` and leave a broken glyph in the saved title or reason. The server would store the same thing, so this is cosmetic.
**Fix:** When `Intl.Segmenter` exists, cut at the last whole grapheme whose end is at or below `max` code points.

### IN-04: The `malformed` move copy says "before 2100", but the server accepts 2100-01-01

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:38`
**Issue:** `put_exception` checks `MIN_DATE <= local.date() <= MAX_DATE` with `MAX_DATE = 2100-01-01` inclusive. This is minor wording drift.
**Fix:** "Pick a date up to 1 Jan 2100…", or leave it and note it in UI-SPEC.

### IN-05: The preview says "(ended)" for an Ends date before the first date

**File:** `ui/src/features/EditMeeting/meetingForm.ts:371`
**Issue:** `next.length === 0` is also true when `until < v.date` for a future series, which is the invalid-form case "an end on or after the first date". The preview then reads "until Thu 1 Oct (ended)" next to the field error. This is misleading but low impact.
**Fix:** Add "(ended)" only when `until < dayKeyOf(now, tz)`.

### IN-06: On a cancelled series, the Drawer of a held occurrence never says the series is cancelled

**File:** `ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx:227-240`
**Issue:** The cancelled Alert is gated on `occ.status === 'cancelled'`. A held or in-progress occurrence of a cancelled series shows its status tag and `describeRepeat` ("Every Thu 20:00 …"), but nothing says that the series is over. A lead also loses Manage and Create notes with no explanation.
**Fix:** When `occ.cancelled_at !== null && occ.status !== 'cancelled'`, add a secondary line: "This meeting was cancelled on {date}; this call was already on."

### IN-07: Impossible-state guard: two new guards defend states that cannot occur

**File:** `ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx:84`; `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:233`
**Category:** necessity
**Issue:**
- `if (loaded) setConfirmed(...)`: `save` is defined only after the `if (!prefs) return …` at line 62, and `prefs` is `loaded` or derived from it, so `loaded` is always truthy there.
- `n.meeting ? joinOpen(...) : false`: in `meeting_reminder`, `title` is `n.meeting?.title` (the `removed` fallback applies only to `meeting_cancelled`), and line 180 returns early when there is no `title`, so `n.meeting` is non-null at line 233.

This rests on control flow that TypeScript does not narrow, hence Info.
**Fix:** Use non-null forms with a one-line comment (for example, `const m = n.meeting!` after the title check), or leave them as they are.

---

_Reviewed: 2026-11-10_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
