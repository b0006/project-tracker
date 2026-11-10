---
phase: 07-meeting-calendar-and-time-zones
fixer: B (ui)
fixed_at: 2026-11-10
review_paths:
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-ui-core.md
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-ui-features.md
disposition: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R1-DISPOSITION.md
api_contract: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-FIX-api.md
iteration: 1
findings_in_scope: 23
fixed: 23
accepted: 2
skipped: 0
status: all_fixed
---

# Phase 7: Code Review R1 Fix Report (ui, Fixer B)

**Sources:** the two UI review reports, with `07-REVIEW-R1-DISPOSITION.md` as the binding list, plus the contract hand-offs in Fixer A's `07-REVIEW-FIX-api.md`.
**Branch:** `lane-7/calendar`. The base was `28637f18`, a clean tree. Everything ran in the main checkout, as the orchestrator asked. No worktree was used.

## Summary

- **In scope: 23 items.**
  - ui-core: 5 Warnings and 6 Infos.
  - ui-features: 5 Warnings and the 6 Infos marked FIX.
  - One item that follows from Fixer A's contract: Create notes on a cancelled series, and Restore after the original start.
- **Results:** 23 fixed, 2 accepted as the disposition says (ui-features IN-02 and IN-07), none skipped.
- **The test check:**
  - Every behavioural fix has a regression test.
  - Each test was shown to fail against the code as it was before the fix. The fix's files were copied back from `HEAD` through the scratchpad, the test was run, and the files were restored. Git was never used for this (`scratchpad/fixb/prove.sh`).
  - Two items remove code that can never run (ui-core IN-01 and ui-features IN-08). A removal like that cannot have a test that fails without it. The existing suites cover them, along with `tsc` and lint.
- **Two fixes need a human to confirm the product rule (confirm):**
  - ui-core WR-03 decides which day a call that crosses midnight is listed under.
  - ui-features WR-05 decides when the bell's Join stays open.

## ui-core (07-REVIEW-ui-core.md)

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 | fixed | `f66e46c7` | A `?week` whose Monday is outside **Mon 3 Jan 2000 .. Mon 21 Dec 2099** is dropped with `replace`. Those are the weeks the server answers: dates run up to 2100-01-01, so the week starting 2099-12-28 would end past that date and get a 422. `shiftDayKey` now builds keys from UTC parts, never `toISOString`. **Previous week** and **Next week** are disabled at the bounds. | `MeetingsPage.test.tsx` "?week=%s, outside the weeks the server answers, is removed and the page still renders" (5 values, including `9999-12-27`) and "Next week is disabled on the last week and Previous week on the first". `formatMeetingTime.test.ts` "the weeks the page can show" (a pure guard) |
| WR-02 | fixed | `b503a9c0` | `zonedMidnight` = `wallToUtc(key, '00:00', zone)`. | `formatMeetingTime.test.ts` "zonedMidnight when a DST gap swallows midnight west of UTC". It covers Santiago 2026-09-06 → 04:00Z, Havana 2027-03-14 → **05:00Z** (Havana is −5, so 04:00Z, as the review gave it, is still the day before), Beirut, and the Agenda's `from` |
| WR-03 **(confirm)** | fixed | `dc9cd0ae` | `groupByDay` keys each occurrence by its start day in the viewer's zone. One exception: an occurrence that started on an earlier day and has not ended goes on **today**, where it sorts first and shows Now and Join now. The Agenda renders no heading for a day before today, so a call that crossed midnight and has ended is not shown. | `MeetingsPage.test.tsx` "a call still on from yesterday sits first under Today with Join now…" and "the Week puts the same call still on at Monday 00:10 on Monday…" |
| WR-04 | fixed | `37995d6e` | The Drawer sets `focusable={{ focusTriggerAfterClose: false }}` and reports its close through `afterOpenChange(false)` as `onAfterClose`. The page focuses the title link, or the active tab after a deep link, from there. That is after the close animation, once history has updated and the focus trap is gone. Edit series leaves focus to the form. `focusTriggerAfterClose` is not a top-level prop in antd 6.3.6, which is why it goes through `focusable`. | `OccurrenceDrawer.test.tsx` "the Drawer never refocuses the element active when it opened, and calls onAfterClose once it has closed". The page tests for the focus return now run with `motion: false`, since jsdom never ends a CSS motion. "Edit series … leaves focus on the form Title" is a regression guard: `MemoryRouter` cannot reproduce the async-history race, so it passes either way. |
| WR-05 | fixed | `fef54be3` | A server name that the picker leaves out because this browser lists it under another spelling is added to that option's search words. The other spelling comes from the name `Intl` resolves it to, or from a small map of renamed zones (13 pairs) for engines that keep the given name. | `TimeZoneSelect.test.tsx` "renamed cities stay searchable under either spelling". A Chromium-like list finds `kyiv`/`kiev`/`kolkata`/`ho chi minh`; a Firefox-like list finds `kiev`/`calcutta`/`saigon`. The left-out spelling is never offered as a second option. |
| IN-01 | fixed (removal) | `fef54be3` | The fallback for engines without `Intl.supportedValuesOf` is removed, and `supported` is now a required `Set`. The tests now pass explicit sets. | None possible for a removal. The existing picker tests and `tsc` cover it. |
| IN-02 | fixed | `96f5e093` | With `range`, when the end falls on the viewer's next day, ` +1 day` follows the end: `23:30–00:30 +1 day`. An end at 00:00 sharp does not count. | `formatMeetingTime.test.ts` "a range across the viewer's midnight" (4 cases) |
| IN-03 | fixed | `bd75c0f7` | The subtitle names the zone the times actually use. When the profile zone cannot be formatted here, that is the browser's zone. | `MeetingsPage.test.tsx` "a profile zone this browser cannot format: the subtitle names the zone the times use" |
| IN-04 | fixed | `6b31d094` | `?occ` and the bell's link allow-list accept ids of 1 to 15 digits. | `MeetingsPage.test.tsx`: the malformed list gains a 16-digit and an 18-digit id, plus "the longest id kept (15 digits) is asked for exactly as written". `NotificationsPanel.test.tsx`: a 16-digit link opens `/meetings` |
| IN-05 | fixed | `95244a2e` | A successful Create notes also invalidates `{type: 'Doc', id: notes_path}`, and `DocTree` when `created`. | New `entities/Meeting/api/cacheTags.test.ts`, 3 cases: a new page refetches the tree and the page; an existing page refetches only the page; a refused write refetches nothing |
| IN-06 | fixed | `4653aeef` | `WEEKDAYS` and `MONTHS` are exported once from `shared/lib/timeZone`, and `entities/Meeting` imports them. | `timeZone.test.ts` "the one fixed weekday and month table every meeting surface shares" |

## ui-features (07-REVIEW-ui-features.md)

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 | fixed | `14994e7b` | `MeetingAnswer` reads the reason from `occ.my_reason` everywhere: rows, the My work card and the Drawer. The Drawer no longer looks it up in its attendee list. **Maybe** sends no `reason` key, so the server keeps the stored reason. **Going** sends `reason: null`. **Can't** opens with the saved reason, and an emptied field sends `reason: null`. | `RsvpMeeting.test.tsx`: "a row's Can't opens the modal with the saved reason (my_reason)", "Going from a row with a saved reason sends reason: null", and "Maybe over a saved reason sends no reason key and still shows the reason after the save". The tracer, keyboard and spaces-only cases now expect `reason: null`. |
| WR-02 | fixed | `aa60a02f` | `webcal_url` is added to the DevTools `SECRET_KEYS`. | `devTools.test.ts` "redacts both calendar feed links from createCalendarFeed" (the action and the state) |
| WR-03 | fixed | `03cccfae` | The Move modal prefills the date and time from `occ.start_local`. It falls back to `wallParts` only for a malformed value. | `ManageOccurrence.test.tsx` "prefills the server's organizer wall time, even when this browser does not know the zone" (`Mars/Olympus` with a Yekaterinburg browser) |
| WR-04 | fixed | `03cccfae` | `invalid_occurrence_move` is worded by `extra.reason` (`past`, `malformed` or `collision`). A start before the page's minute clock, read by the server's wall-time rule in the meeting's zone, is refused before anything is sent. | `ManageOccurrence.test.tsx` "a refused move with reason %s says why under Start time" (3 cases) and "a start before now is refused on the client and nothing is sent" |
| WR-05 **(confirm)** | fixed | `2cb5e995` | `NotificationMeeting` gains `duration_min`, `cancelled` and `occurrence: {status, start, end} \| null`, in the hand-typed `entities/Notification/model/types.ts` together with `NotificationOccurrence` and the payload's `change`. The 15-minute Join lasts until `occurrence.end` (otherwise the start plus `duration_min`). It is hidden when the occurrence is skipped or cancelled, when it **moved after the reminder** (the occurrence's start differs from the reminder's), or when the occurrence is null and the series is cancelled. `BELL_JOIN_WINDOW_MS` is gone. "Moved" means moved after the reminder: a reminder written for an occurrence that had already moved keeps its Join. | `NotificationsPanel.test.tsx`: "Join follows the occurrence now: %s" (6 cases: a 90-minute retro at 75 min, a 15-minute 1:1 at 30 min, skipped, cancelled, moved since, moved before), "a call held when its series was cancelled keeps Join; a cancelled series with no occurrence has none", and "with no occurrence, Join lasts the series length" |
| IN-01 | fixed | `5ceed31c` | `issue()` (Subscribe and Regenerate) has a `busy` ref guard. | `SubscribeCalendar.test.tsx` "two clicks before the Button shows loading still send one POST" (both clicks land inside one `act`) |
| IN-02 | **accepted** | — | The edit form can start from the 60 s cached series. `stale_meeting` catches it, as the disposition says. | — |
| IN-03 | fixed | `7bad4f67` | The preview's next dates start at the first occurrence whose start is after now. A repeat whose Ends date has passed reads `… · until Thu 1 Oct (ended)`. | `EditMeeting.test.tsx` "today's date whose time has passed is not next" and the "an end already behind" row |
| IN-04 | fixed | `0ecdbac7` | The `occurrence_past` line is now neutral: "This meeting has started or its time has passed, so it can't be changed." The server sends the same code for a call that has started, a call that has ended, and a Restore after the original start, so the UI cannot tell them apart. | `getErrorCode.test.ts`: the copy map row. The RSVP and Manage tests use the new line. |
| IN-05 | fixed | `8d893fe3` | A new `shared/lib/codePoints` module (`codePointLength`, `clipCodePoints`, and `codePointCount` for AntD's `count`) is used by: `validateMeeting` (title, agenda, call link), the Title counter and limit, the agenda counter, and the Can't reason's counter and limit. These replace `maxLength` + `showCount`. | `EditMeeting.test.tsx` "counts code points like the server…" and "the Title field keeps 120 emoji and counts them as 120"; `RsvpMeeting.test.tsx` "the reason counts code points like the server: 300 emoji fit, the 301st is cut"; `codePoints.test.ts` |
| IN-06 | fixed | `780a5ee3` | The switches show the PUT's answer, which is the prefs, until the `MeetingPrefs` refetch lands. The answer is stored against the prefs it was saved over, so newer prefs win. | `SettingsPage.test.tsx` "a saved switch shows the server's answer at once and never flips back before the refetch" |
| IN-07 | **accepted** | — | The screen-reader commit-on-blur behaviour is accepted as the disposition says. It is a UAT item (see below). | — |
| IN-08 | fixed (removal) | `19e6d80a` | The My work card renders `<MeetingAnswer>` directly, without its own `answerView` check. | None possible for a removal. `MyWork.test.tsx` and `MyWorkPage.test.tsx` pass unchanged. |

## Contract follow-ups from Fixer A

| Item | Status | Commit | What changed | Test |
|---|---|---|---|---|
| 409 `meeting_cancelled` on Create notes; 409 `occurrence_past` on Restore; a cancelled series keeps its held occurrences | fixed | `26fada0f` | **Create notes** is shown only on a live series. A lead on a cancelled series sees "No notes yet.". Restore, in both Manage and the skipped Alert, is shown only while the original start (`moved_from`) is still ahead (the new `canRestoreOccurrence`). An occurrence held before the cancel keeps its own `status`: there is no cancelled Alert, and there are no lead actions because the series is cancelled. | `OccurrenceDrawer.test.tsx` "a lead gets no Create notes on a cancelled series…" and "an occurrence held before its series was cancelled keeps its own status…"; `ManageOccurrence.test.tsx` "a moved occurrence whose original start has passed offers Move but no Restore" |
| `payload.change` for `meeting_changed` | fixed | `2cb5e995` | `back_on` reads "**{title}** is back on, {Thu 12 Nov 20:00}.". An older notice with no `change` follows the server's rule: an occurrence notice with `old_start: null` is back on. `change` takes precedence over the payload's shape. | `NotificationsPanel.test.tsx` "meeting_changed back on: by its change, and an older notice with old_start null" |
| `invalid_timezone` with `field: "tz"`; `invalid_input` with `revision` or `agenda_md`; control characters in a title | no change needed | — | The form already puts `invalid_timezone` under Time zone whatever its `field` is. The form cannot send a non-text agenda or a non-integer revision; if one ever came back, it would get the generic save toast. A title with a newline is impossible in a one-line Input; a pasted tab gets `invalid_meeting_title` under Title, with the existing copy. | — |
| `my_reason` on the list rows and the occurrence | fixed | `14994e7b` | See ui-features WR-01 above. | as above |

## New copy (added to 07-UI-SPEC.md in the same commits)

- Time display rule 7 and its pinned table: `23:30–00:30 +1 day` (ui-core IN-02).
- The Move modal's errors, by reason:
  - `past`: "That time has passed. Pick a later one."
  - `malformed`: "That date or time can't be used. Pick a date before 2100 and a time like 20:00."
  - The Prefill row says the modal starts from `start_local` (ui-features WR-03 and WR-04).
- The Bell's `meeting_changed` back-on row: "**{title}** is back on, {Thu 12 Nov 20:00}.". The 15-minute Join rule is spelled out (WR-05).
- The meeting form preview: "… · until Thu 1 Oct (ended)", and the next dates start after now (IN-03).
- `occurrence_past`: "This meeting has started or its time has passed, so it can't be changed." (IN-04).
- The Drawer:
  - The Manage row: nothing at all on a cancelled series, and no Restore after the original start.
  - The Notes row: a lead on a cancelled series sees "No notes yet." (contract follow-up).

## Verification

Everything ran in the main checkout (`/Users/soadap/worktrees/ulbi-tracker-lane-7`, no worktree), one step at a time, with nothing else heavy running.

- **Full UI suite** (`npm --prefix ui test -- --run`): **146 files, 3019 tests passed** in 80 s. The known `TzPage.test.tsx` timing flake did not show up on this run.
- **Lint** (`npm --prefix ui run lint`): clean.
- **Build** (`npm --prefix ui run build`, `tsc -b` + `vite build`): passes. The only warning is the existing one about chunk size.
- No `api/` code and nothing under `ui/src/shared/api/generated/` was touched. STATE, ROADMAP and REQUIREMENTS are unchanged.
- The FSD import direction holds. The only new shared module is `shared/lib/codePoints`. `features/ManageOccurrence` exports `canRestoreOccurrence` through its `index.ts`.

## UAT backstops (check in a real browser)

1. **ui-core WR-04:**
   - Open a meeting from a row and close it with the X, Esc or the browser's Back: focus should return to the row's title.
   - Open a deep link and close it: focus should go to the active tab.
   - Open Edit series: Title should keep focus, and closing the form should return focus to the row title.
   - This matters because `BrowserRouter`'s history is asynchronous, which jsdom does not reproduce.
2. **ui-core WR-03:** at 00:10, a call that started at 23:30 should show under Today with Now and Join now. The Agenda should show no heading for yesterday.
3. **ui-core WR-05:** in Chrome, typing `kyiv` or `kolkata` in any zone picker should find Europe/Kiev and Asia/Calcutta. In Firefox, `kiev` should find Europe/Kyiv.
4. **ui-features WR-05:** the bell's Join on a 90-minute retro should still show 75 minutes in. It should disappear once a 15-minute 1:1 is over, and for a call skipped or moved after its reminder.
5. **ui-features IN-07 (accepted):** with VoiceOver or TalkBack, an RSVP option activated by a synthetic click is saved only when focus leaves the group.
6. **ui-features IN-05:** typing or pasting emoji into the Title and the Can't reason should count each emoji as one character and stop at 120 and 300. A Russian IME should still type normally in both fields, since `count.exceedFormatter` replaces the native `maxLength`.
7. **The Move modal (WR-03):** for a moved occurrence, the prefill should be its new wall time. This relies on the server's `start_local` for a moved occurrence.

---

_Fixed: 2026-11-10_
_Fixer: Claude (gsd-code-fixer, Fixer B)_
_Iteration: 1_
