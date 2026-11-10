---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-10T05:37:06Z
depth: standard
files_reviewed: 24
files_reviewed_list:
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/features/EditMeeting/MeetingFormDrawer.tsx
  - ui/src/features/EditMeeting/index.ts
  - ui/src/features/EditMeeting/meetingForm.ts
  - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
  - ui/src/features/EditMeetingPrefs/index.ts
  - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
  - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
  - ui/src/features/ManageOccurrence/index.ts
  - ui/src/features/ManageOccurrence/lib/occurrenceActions.ts
  - ui/src/features/RsvpMeeting/RsvpControl.tsx
  - ui/src/features/RsvpMeeting/index.ts
  - ui/src/features/RsvpMeeting/lib/pastAnswer.ts
  - ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx
  - ui/src/features/SubscribeCalendar/index.ts
  - ui/src/pages/MyWorkPage/MyWorkPage.tsx
  - ui/src/pages/SettingsPage/SettingsPage.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx
  - ui/src/widgets/MyWork/index.ts
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
  - ui/src/widgets/OccurrenceDrawer/index.ts
findings:
  critical: 0
  warning: 5
  info: 8
  total: 13
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report (lane: UI features, widgets, pages)

**Reviewed:** 2026-11-10T05:37:06Z
**Depth:** standard (cross-file where an invariant spans files)
**Files Reviewed:** 24
**Status:** issues_found

## Summary

I reviewed the Phase 7 diff (`6443ee7d..HEAD`) of the lead's meeting form, the RSVP control, the occurrence Drawer and its lead actions, the reminder switches, the calendar link reveal, the My work card, the bell's meeting rows, the Settings and My work pages and the error copy map. Where an invariant spans files I followed it into the server and shared code: `meeting_service.set_rsvp`, the move validation, `shared/lib/timeZone.wallToUtc`, `entities/Meeting/api/cacheTags`, the generated types and `app/providers/StoreProvider/devTools.ts`. I ran `npm test -- --run` on EditMeeting, RsvpMeeting, SubscribeCalendar, ManageOccurrence and NotificationsPanel: 5 files, 157 tests, all passing.

**Checked and correct (no finding):**
- `wallToUtc` matches research A1 for both cases I worked through. A gap time (Berlin 2027-03-28 02:30) maps to 01:30Z, which reads 03:30. An overlap time (Berlin 2026-10-25 02:30) maps to the first instant, 00:30Z.
- The edit PATCH carries only the changed keys plus `revision`, and an unchanged form sends nothing. Switching to Once sends `until_date: null`.
- On `stale_meeting` the form stays open with the Alert, and **Reload meeting** refetches the series and resets the form to it (after the Discard confirm when the form is dirty).
- Server field codes land under their fields, including `invalid_input` with `field: start_local`.
- Every D-35 code has copy.
- The occ allow-list regex is anchored, and the link is used only while `n.meeting` is non-null.
- Join appears only for `https://` links, everywhere.
- Every person-written string reaches the page as React text or sanitised Markdown. I found no XSS path.
- The reveal modal is `destroyOnHidden`, has no exit except its button, calls `req.reset()` at once and drops the URLs on `afterClose`.
- Form, Move, Restore and Notes guard against double submits with a ref. The confirms use async `onOk`.
- No FSD direction violation and no deep import. `features/EditMeeting` importing `@/features/MarkdownEditor` follows existing precedent (EditTicket, EditDoc, DocComments).

**Main concerns:**
- The known RSVP item is confirmed. The fix belongs on the server and in the RSVP control, not in the rows (WR-01).
- In development builds, the calendar credential leaks into the Redux DevTools history through `webcal_url` (WR-02).
- The Move modal can silently shift an occurrence when the browser does not know the meeting's zone (WR-03).
- The Move error copy is wrong for a past time (WR-04).
- The bell's 60-minute Join window does not fit the form's own 90-minute retro or 15-minute 1:1 presets (WR-05).

Severity labels: Critical findings would appear under Critical Issues (there are none). WR- findings are tagged **High** or **Medium**. IN- findings are Info.

## Warnings

### WR-01 (High): A row's Maybe (and a row's Can't) wipes a saved reason — known item confirmed

**File:** `ui/src/features/RsvpMeeting/RsvpControl.tsx:170-177, 186-192`; callers `ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx:70-76` (and `pages/MeetingsPage/MeetingsPage.tsx:264`, outside this lane); server `api/src/services/meeting_service.py:1546-1561`
**Issue:** The list row and the My work card call `MeetingAnswer` without a `reason`, so `RsvpControl` gets `reason = null`. That is all they can do: the list type `MeetingOccurrence` (`generated` around line 2038) has `my_rsvp` but no reason field. Here is what each click does from a row:
- `commit('maybe')` calls `put('maybe', saved.reason)` with `saved.reason === null`, so the body is `{ response: 'maybe' }`.
- On the server, `set_rsvp` runs `text = _reason(reason)`, which turns `None` into `None`. Then `elif row.response != response or row.reason != text: row.reason = text`. The stored reason is overwritten with NULL.

So a teammate who said "Can't — at work until 21:00" and then clicks **Maybe** on a row or in the My work card loses the reason, and the lead's Who's coming no longer shows it. That breaks UI-SPEC Contract 7 ("an existing reason is kept: the UI re-sends it unchanged for Maybe"). A row's **Can't** after a Maybe-with-reason has a related problem: the modal opens empty (`openCant(saved.reason ?? '', true)`), and **Send answer** clears the reason too. Going dropping the reason is by design. The Drawer is correct because it passes `myReason` from `attendees`.
**Fix:** This belongs on the server, with a small change in the RSVP control. Rows cannot be fixed on their own.
1. Server: make a missing `reason` key keep the stored reason, and let only an explicit `null` or blank clear it. In the route, pass a sentinel when `"reason" not in body.model_fields_set`:
   ```python
   # api/v1/meetings.py put_meeting_rsvp
   reason = body.reason if "reason" in body.model_fields_set else meeting_service.KEEP
   # meeting_service.set_rsvp
   text = row.reason if (reason is KEEP and row is not None) else _reason(None if reason is KEEP else reason)
   ```
2. UI: Going must then clear the reason explicitly, and Maybe sends no key:
   ```ts
   // RsvpControl.put
   rsvpPut: response === 'going' ? { response, reason: null }
          : nextReason !== undefined ? { response, reason: nextReason } : { response }
   // commit: maybe -> put('maybe', undefined) when the caller has no reason (rows)
   ```
3. Optionally, add `my_reason` to `MeetingOccurrence`, so a row's Can't modal opens with the saved reason (the reason is the viewer's own and already team-visible, D-16).
4. Add a test: Can't with a reason, then Maybe from a row, then the occurrence still has that reason.

### WR-02 (High): The calendar feed URL is kept in the dev Redux DevTools history (`webcal_url` is not redacted)

**File:** `ui/src/app/providers/StoreProvider/devTools.ts:10-20` (cross-file); trigger `ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx:184-188`
**Issue:** `POST /calendar/feed` answers `{ url, webcal_url, created_at }` (`CalendarFeedCreated`). `req.reset()` empties the RTK mutation cache, but the `fulfilled` action has already gone through the store. In development builds the DevTools `actionSanitizer` redacts only the keys in `SECRET_KEYS`: `url` is there, `webcal_url` is not. The `webcal://…/calendar/ulcal_<token>.ics` credential therefore sits in plain text in the DevTools action history (and in any exported session). UI-SPEC says it must never be in "Redux … or logs" (T-07-62). Production builds have no DevTools connection, so this is dev-only. It is still a long-lived read credential for a real account whenever a developer tests against a shared or staging API.
**Fix:** Add the key, and add a test that sanitises a `createCalendarFeed` fulfilled action:
```ts
const SECRET_KEYS = new Set([..., 'url', 'webcal_url', 'startgroup_url', 'command'])
```

### WR-03 (Medium): The Move modal prefills the wall time through `Intl`, so an unknown zone silently shifts the occurrence

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:74-83, 121-125`
**Issue:** The prefill is `wallParts(Date.parse(occ.start), occ.tz)`. If this browser cannot format `occ.tz` (an older ICU, or a newer tzdata name saved by another lead in another browser), `safeZone` falls back to the browser's zone, and the prefilled date and time are the browser's wall clock. The submit then sends that string as `start_local`, and the server reads it in `meeting.tz`. Say the lead opens Move only to change the length and presses **Move occurrence**: the occurrence moves by the offset difference between the two zones, without warning, and every attendee gets a "moved" notice. The server already sends the organizer's wall time for this occurrence as `occ.start_local` (A1 round-trip value), so `Intl` is not needed here.
**Fix:**
```ts
const [initial] = useState<MoveValues>(() => ({
  date: occ.start_local.slice(0, 10),
  time: occ.start_local.slice(11, 16),
  ...
}))
```
Also show a warning in the modal (or disable Move) when `!canFormatZone(occ.tz)`, because the preview would be wrong as well.

### WR-04 (Medium): `invalid_occurrence_move` shows "another occurrence already starts then" for a past or malformed start

**File:** `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx:40-49, 136-138`; `ui/src/shared/api/getErrorCode.ts` (`invalid_occurrence_move`); server `api/src/services/meeting_service.py:1143-1153`
**Issue:** The server raises `invalid_occurrence_move` for three different problems:
- a malformed start;
- "The new start is in the past.";
- a collision with another occurrence.

The modal puts the one static line "Another occurrence of this meeting already starts then. Pick a different time." under Start time for all three. `checkMove` does not check for a past time, so a lead who picks yesterday, or an earlier time today, is told about a collision that does not exist. The form already has the right copy for this case (`COPY.pastOnce` style), but the Move modal does not use it.
**Fix:** Before sending, check on the client with the same wall-time rule:
```ts
const at = wallToUtc(v.date, v.time, tz)
if (at !== null && Date.parse(at) <= Date.now()) errors.time = 'That time has passed. Pick a later one.'
```
Better still, have the server add `extra.reason: "past" | "collision" | "format"`, and pick the line from it.

### WR-05 (Medium): The bell's 60-minute Join window does not fit the form's own presets

**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:128-131, 199-203`
**Issue:** `NotificationMeeting` carries no end or duration, so the 15-minute reminder's **Join** shows while `now < start + 60 min`. UI-SPEC's rule is "while the meeting has not ended", and the form's own presets break the 60-minute guess:
- `retro` is 90 min (TYPE_PRESETS): Join disappears from the bell 30 minutes into every retro.
- `one_on_one` is 15 min: Join stays for 45 minutes after the 1:1 has ended.
- A moved occurrence with a custom duration, or a meeting up to 480 min, is wrong in the same ways.

`p.start` is also the start when the notice was written, so a later move is not reflected. None of this is a security problem: the link is the live, https-only `meeting.call_url`. But the window is approximate, and the code comment presents a guess as "the default meeting length".
**Fix:** The fix belongs on the server. Add `end` (UTC) to the `meeting_reminder` payload, which involves no call link and so stays within the "no call link in the payload" invariant, or add `duration_min` to `NotificationMeeting`. Then:
```ts
const end = isInstant(p.end) ? Date.parse(p.end) : Date.parse(start) + BELL_JOIN_WINDOW_MS // fallback for old rows
const open = now < end
```

## Info

### IN-01: The Subscribe and Regenerate POST has no in-flight ref guard

**File:** `ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx:181-195`
**Issue:** `issue()` relies only on the `issuing` state and the Button's `loading`. AntD's `loading` swallows clicks once the component re-renders, and React flushes after each discrete event, so a real double-click is guarded. But two POSTs would be harmful: the second revokes the first, and if the answers arrive out of order the reveal shows a dead link. Every other write in this lane (form, Move, Restore, Notes) uses a `busy` ref.
**Fix:** `const busy = useRef(false); if (busy.current) return; busy.current = true; … finally { busy.current = false }`.

### IN-02: The edit form can start from a cached, stale series

**File:** `ui/src/features/EditMeeting/MeetingFormDrawer.tsx:118-133`
**Issue:** `useGetMeetingQuery` has no `refetchOnMountOrArgChange`, and `base` is set from the first `loaded`. Suppose a lead opens Edit, closes it without saving, and another lead edits the meeting: reopening within `keepUnusedDataFor` (60 s) shows the old values. The lead then finds out only at save time, through `stale_meeting`. The server is the backstop, so nothing is lost, but the lead's edits were made against old values.
**Fix:** Pass `{ refetchOnMountOrArgChange: true }`, and set `base` only from a response fetched after mount (`!isFetching`).

### IN-03: Preview line edge cases

**File:** `ui/src/features/EditMeeting/meetingForm.ts:343-363`
**Issue:**
- "next:" starts from today's date even when today's occurrence time has already passed. Today being Thursday 23:00 still lists "Thu 12 Nov" first.
- A series whose Ends is before today reads "Every Thu 20:00 MSK · until Thu 1 Oct", with no sign that it is over.
- For a repeat, the rule shows the typed `v.time`, while Once shows the A1-normalised time. On a gap date the two differ.

**Fix:** Compare instants rather than day keys when finding the next date (`wallToUtc(key) > now`), and add "(ended)" when `next.length === 0 && until !== null`.

### IN-04: The `occurrence_past` copy says "already over" for an occurrence that has only started

**File:** `ui/src/shared/api/getErrorCode.ts` (`occurrence_past`); server `meeting_service.py:1040-1042`
**Issue:** Move, Skip and Restore are refused once the occurrence starts, but the copy reads "This meeting is already over, so it can't be changed." You can only reach this through the minute clock's lag of up to 60 s, so the impact is small.
**Fix:** Change the copy to "This meeting has already started, so it can't be changed." This also reads correctly for RSVP after the end.

### IN-05: Client length checks count UTF-16 code units; the server counts code points

**File:** `ui/src/features/EditMeeting/meetingForm.ts:147-149, 171`; `MeetingFormDrawer.tsx:403` (`maxLength={120}`); `RsvpControl.tsx:80`
**Issue:** Python's `len` counts code points, JavaScript's `.length` and `maxLength` count UTF-16 units. A title, agenda or reason with emoji can be refused or cut short on the client although the server would accept it. Cyrillic text is not affected.
**Fix:** Use `[...text].length` in `validateMeeting`, and `count={{ max, strategy: (t) => [...t].length }}` on the inputs.

### IN-06: Reminder switches briefly flip back after a successful save

**File:** `ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx:75-86, 91`
**Issue:** `checked={prefs[key]}` reads the GET cache. After the PUT resolves, `saving` turns false while the `MeetingPrefs` refetch is still in flight, so the switch shows its old value with the "on" toast, then jumps to the new value. This is not optimistic, but it reads as a failed save.
**Fix:** Keep `loading` until the refetch lands, or write the PUT's answer (it returns `MeetingPrefs`) with `updateQueryData('getMeetingPrefs', …)`. That is the server's answer, so the never-optimistic rule still holds.

### IN-07: Screen-reader activation of an RSVP option commits only on blur

**File:** `ui/src/features/RsvpMeeting/RsvpControl.tsx:194-200, 231-232`
**Issue:** A commit happens at once only after `onPointerDown`/`onMouseDown`. VoiceOver and TalkBack activate an option with a synthetic click that has no pointerdown, so the choice is held as a draft. Nothing is saved until focus leaves the group, and no toast arrives meanwhile.
**Fix:** Treat a `click` event whose `detail === 0` (keyboard or assistive tech) on the radio input as a commit, or commit on the input's `onClick`, which keyboard arrows do not fire.

### IN-08: Already-defended-elsewhere: UpcomingRow repeats MeetingAnswer's own `answerView` check

**File:** `ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx:69-77`
**Category:** necessity
**Issue:** `answerView(occ, isLead, now) !== 'none' && <MeetingAnswer …/>`: `MeetingAnswer` already returns `null` when `answerView(...) === 'none'` (`RsvpControl.tsx:346-347`). The outer check guards a state the component already handles. In the Drawer, by contrast, the same outer check is needed, because it also hides the section heading.
**Fix:** Render `<MeetingAnswer …/>` directly.

---

_Reviewed: 2026-11-10T05:37:06Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
