---
phase: 07-meeting-calendar-and-time-zones
plan: 18
subsystem: ui
tags: [meetings, meeting-form, occurrence-actions, time-zones, dst, antd, fsd, vitest]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-06..07-09 meeting write routes (create, PATCH with revision and orphaned, cancel, exception PUT/DELETE, notes); 07-03 shared/lib/timeZone (wallParts, zoneLabel, zoneOffsetMinutes, teamZoneLabel); 07-04 TimeZoneSelect; 07-16 entities/Meeting helpers and the page's title row and emptyAction slot; 07-17 cache tags, the mutation hooks in the entity barrel, OccurrenceDrawer with onEditSeries, getErrorCode meeting lines"
provides:
  - "shared/lib/timeZone wallToUtc(date, time, tz): the server's fold=0 rule (A1), null on malformed input, no throw on an unknown zone"
  - "features/EditMeeting: MeetingFormDrawer (create and edit) and meetingForm (TYPE_PRESETS, DURATION_PRESETS, presetValues, validateMeeting, pastWarning, previewLine, toCreateBody, formValuesOf, toPatchBody, rekeyChanged, orphanedNotice, TIME_FIELDS)"
  - "features/ManageOccurrence: ManageOccurrence, MoveOccurrenceModal, RestoreOccurrenceButton, CreateNotesButton, canChangeOccurrence, isCancelledSeries, movePreview"
  - "OccurrenceDrawer: for leads, Manage as the last section, Create notes in Notes, Restore in the skipped Alert"
  - "MeetingsPage: New meeting (lead) in the title row and the empty state; Edit series closes the Drawer and opens the form in edit mode"
  - "entities/Meeting: MEETING_DURATIONS, refreshOccurrence(meetingId, date), and the write types (MeetingCreate, MeetingPatch, MeetingEditResult, ExceptionPut, NotesResult) in the barrel"
affects: [07-19, 07-20, meetings-page, occurrence-drawer]

actuals:
  tokens: 29630
  tasks: 3
  commits: 5
plan_head_before: 993374fb55508f69304e028a147198a8d7e7a3b3
plan_head_after: 963bdd37cdb813a6a713a28b8107f5be7c05564f

tech-stack:
  added: []
  patterns:
    - "Wall time to UTC without a library: try the zone offsets a day before and a day after, keep the candidates that read back as the same wall time, take the earliest (fold=0), and with none (a gap) use the offset from before the gap"
    - "Type presets fill only fields the lead has not changed: onValuesChange (lead edits only, never setFieldsValue) feeds a touched set"
    - "A past date is an AntD warningOnly rule: it shows a warning line and never blocks the submit"
    - "A modal that must start fresh and leave the DOM at once is mounted only while open (the 07-17 Can't modal pattern), so the jsdom tests see it go"

key-files:
  created:
    - ui/src/features/EditMeeting/index.ts
    - ui/src/features/EditMeeting/MeetingFormDrawer.tsx
    - ui/src/features/EditMeeting/meetingForm.ts
    - ui/src/features/EditMeeting/EditMeeting.test.tsx
    - ui/src/features/ManageOccurrence/index.ts
    - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
    - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
    - ui/src/features/ManageOccurrence/lib/occurrenceActions.ts
    - ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx
  modified:
    - ui/src/shared/lib/timeZone.ts
    - ui/src/shared/lib/timeZone.test.ts
    - ui/src/entities/Meeting/index.ts
    - ui/src/entities/Meeting/api/cacheTags.ts
    - ui/src/entities/Meeting/lib/formatMeetingTime.ts
    - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
    - ui/src/pages/MeetingsPage/MeetingsPage.tsx
    - ui/src/pages/MeetingsPage/MeetingsPage.test.tsx

key-decisions:
  - "DST: a time inside a spring-forward gap previews the instant the server stores (RESEARCH A1: 02:30 Berlin on 2027-03-28 becomes 01:30Z, shown 03:30), not the UI-SPEC backstop's 'first valid minute' wording (D-13 before the gate). Both the form's Once preview and the Move preview read the stored wall time back from that instant"
  - "Type presets apply in create mode only: in an edit, the loaded values are the lead's own earlier choices, and a type change must not quietly re-key a live series"
  - "A preset sets the audience too while Who's invited is untouched: a 1:1 is Selected people with the lead, every other type the whole team. Otherwise 1:1 followed by Sync would keep a one-person audience"
  - "orphanedNotice is grammatical when only one item is hidden ('1 answer no longer matches a date, so it's hidden.'). The UI-SPEC wording is kept for every plural case"
  - "In the preview, a last date drops the until part ('next: Thu 12 Nov (last one)', not '… (last one) · until Thu 15 Nov'): the end adds nothing there"
  - "The edit toast says 'Attendees get a notice about the new time.' only when the PATCH carries start_local, tz or recurrence, the same fields the 07-11 notify job treats as a time change (_TIME_FIELDS)"
  - "Save with nothing changed answers 'No changes to save.' and closes with no request (the PhaseEditor precedent)"
  - "The Move toast 'Moved to {Fri 13 Nov 20:00}' is in the lead's zone, from the answer's start, like the Moved tooltip"
  - "The Custom minutes InputNumber has no min/max: AntD drops an out-of-range value as you type, which hid the 'Use 5 to 480 minutes.' line. The client check and the server refuse it instead"
  - "invalid_input with extra.field start_local lands under Start time; any other code toasts (an unknown code gets the form's own 'Couldn't save the meeting…' fallback)"

patterns-established:
  - "A page hands the occurrence Drawer off to another surface with closeDrawer(false) (no focus return) and returns focus to the row's title link when that surface closes"
  - "Lead occurrence writes refused because the schedule moved (occurrence_past, meeting_cancelled, unknown_occurrence) toast and dispatch refreshOccurrence, because refused writes invalidate nothing"

requirements-completed: [CAL-01, CAL-02, CAL-03]

coverage:
  - id: D1
    description: "A Moscow lead creates a weekly sync: one POST with {title, kind: 'sync', tz: 'Europe/Moscow', start_local: '2026-11-12T20:00', duration_min: 60, recurrence: 'weekly', audience: 'team'}, the created toast, the form closes; from the page, the Meetings tag refetches the week and the new row appears; a member sees no New meeting"
    requirement: CAL-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#tracer: a Moscow lead creates a weekly sync with one POST of the wall time as typed"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#a lead gets New meeting in the title row and the empty state; creating refetches the week with the new row"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#a member sees no New meeting, in the title row or the empty state"
        status: pass
    human_judgment: false
  - id: D2
    description: "wallToUtc matches the server: Moscow, Berlin summer and winter, Kolkata, Vladivostok; a gap takes the pre-gap offset (Berlin 02:30 → 01:30Z shown 03:30, New York 02:30 → 07:30Z); an ambiguous time is its first instant; an unknown zone falls back, malformed input is null"
    requirement: CAL-02
    verification:
      - kind: automated_ui
        ref: "ui/src/shared/lib/timeZone.test.ts#wallToUtc (the server's fold=0 rule, RESEARCH A1)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Preview line: weekly, every 2 weeks, once, with an end, last one, past start, next year, incomplete; For you for a Yekaterinburg lead, none for Minsk; a weekly Berlin series reads 'Thu 20:00 Berlin' on both sides of 2026-10-25; a one-off 02:30 spring-forward previews 03:30; the line is a polite live region that follows the fields"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#meetingForm: previewLine (D-17, U24)"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#the preview line is a polite live region that follows the fields"
        status: pass
    human_judgment: false
  - id: D4
    description: "Presets: Retro 1 h 30 min + Every 2 weeks; after the lead changed Duration, Demo changes only Repeat; 1:1 is 15 min, Once, Selected people with the lead; inactive people not offered"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#Retro fills 1 h 30 min and Every 2 weeks; after the lead changed Duration, Demo changes only Repeat"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#1:1 sets 15 min, Once and Selected people with the lead prefilled; inactive people are not offered"
        status: pass
    human_judgment: false
  - id: D5
    description: "Client checks and D-35 field codes: Custom 4 and 481, the end before the date, an http link, 0 and 51 people, a 10,001-character agenda; a past date is a warning, not an error; the counter from 9,000; eight server codes land under their fields; invalid_attendees under People and nobody removed; other codes toast; a double click sends one POST; the Discard confirm"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#MeetingFormDrawer: presets, preview and checks"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#validateMeeting mirrors the server limits"
        status: pass
    human_judgment: false
  - id: D6
    description: "Edit: Skeleton until GET /meetings/{id}; Edit {title} with the loaded values; the re-key Alert after a start-time change; PATCH carries only the changed keys plus revision (until_date null on Once over an end); the orphaned info toast with zero parts left out, none for {0, 0}; stale_meeting keeps the Drawer and the edits, and Reload meeting (after the Discard confirm) resets to the new version and revision"
    requirement: CAL-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#MeetingFormDrawer: edit mode"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/EditMeeting/EditMeeting.test.tsx#toPatchBody sends only the changed fields plus the revision"
        status: pass
    human_judgment: false
  - id: D7
    description: "Manage: Edit series, Move, Skip / Restore, Cancel meeting, stacked block below sm; no Move/Skip/Restore once started; nothing on a cancelled series; Skip and Cancel danger confirms with the UI-SPEC copy, onOk always resolves and a refused write refetches; Restore without confirm"
    requirement: CAL-02
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx#ManageOccurrence: what the lead sees"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx#ManageOccurrence: Skip, Restore and Cancel"
        status: pass
    human_judgment: false
  - id: D8
    description: "Move modal: prefilled in the meeting zone, 'In Moscow time', the preview 'New time: Fri 13 Nov 20:00 MSK. Your time: Fri 13 Nov 22:00' for a Yekaterinburg lead, a spring-forward 02:30 previews 03:30; Keep current time sends nothing; Move occurrence sends {action: 'move', start_local, duration_min} once on a double click; invalid_occurrence_move under Start time; occurrence_past, meeting_cancelled, unknown_occurrence close with the toast and a refetch; Custom 4 refused"
    requirement: CAL-02
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx#MoveOccurrenceModal"
        status: pass
    human_judgment: false
  - id: D9
    description: "Create notes: helper line, one POST on a double click, 'Notes page {path} is ready.', 'A notes page already existed at {path}. It's linked now.', the notes_template_missing copy; in the Drawer the link appears after the refetch; members see no Manage, no Restore and no Create notes; Restore sits in the skipped Alert; Edit series closes the Drawer and opens Edit {title}"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx#CreateNotesButton"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: the lead tools in the Drawer (07-18)"
        status: pass
    human_judgment: false
  - id: D10
    description: "At 320px: the form's three date fields stack, the Manage buttons stack block, the Move modal fits, nothing scrolls sideways"
    requirement: CAL-03
    verification:
      - kind: backstop
        ref: "07-20 UAT list (must_haves backstop)"
        status: pending
    human_judgment: true

duration: 22min
completed: 2026-11-10
---

# Phase 7 Plan 18: The lead's meeting form and occurrence actions Summary

**The lead now runs the calendar from the browser. They create and edit series in a Drawer form whose live preview says exactly when meetings happen ("Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov. For you: Thu 22:00."). They move, skip, restore or cancel from the occurrence Drawer, and make the notes page in one click. Dates and times go to the server as typed (`start_local` + `tz`). Every DST preview uses `wallToUtc`, which follows the server's own rule.**

## Performance

- **Duration:** about 22 min
- **Started:** 2026-11-10T03:58:44Z
- **Completed:** 2026-11-10T04:21Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 9 created, 8 modified

## Accomplishments

- **`wallToUtc(date, time, tz)`** in `shared/lib/timeZone.ts` follows the server's `zoneinfo` fold=0 rule (A1):
  - an ambiguous time gives its first instant;
  - a gap time takes the offset from before the gap (Berlin 02:30 → 01:30Z, shown 03:30);
  - malformed input gives `null`, and an unknown zone falls back without throwing.
- **Meeting form** (`features/EditMeeting`), a Drawer that is 640px from `md` and 100% below:
  - **Fields:** Title (120, counter), Type, then Date / Start time / Time zone (native inputs, one row from `md`), Duration (presets plus Custom…), Repeat, Ends, the live preview line, Who's invited / People, Call link, Agenda (MarkdownEditor with no uploads or mentions, and a counter from 9,000) and Meeting page (Docs Select).
  - **Presets** fill only the fields the lead has not touched.
  - **Checks:** the client checks mirror D-10. A past date only warns. The D-35 field codes land under their fields; other codes toast.
  - **Edit mode:**
    - the form waits behind a Skeleton;
    - the PATCH sends only the changed keys plus `revision`;
    - the re-key Alert appears before saving, and the `orphaned` info toast after;
    - on `stale_meeting`, the warning Alert offers **Reload meeting**, which asks the Discard confirm first;
    - a double submit is guarded.
- **Occurrence actions** (`features/ManageOccurrence`):
  - **Manage section:** Edit series, Move this occurrence, Skip this occurrence (Restore on a skipped or moved one) and Cancel meeting, following the UI-SPEC rules for started and cancelled occurrences.
  - **Move modal:** a preview in the meeting zone plus the lead's own time.
  - **Other buttons:** Restore and Create notes as their own buttons.
- **Composition:**
  - the Drawer shows the lead tools (Manage last, Create notes in Notes, Restore in the skipped Alert);
  - the page has **New meeting** in the title row and the lead's empty state;
  - Edit series closes the Drawer and opens the form in edit mode.

## Task Commits

1. **Task 1 (tracer): create a weekly sync from the page:** `f147b868` (feat)
2. **Task 2 (TDD): preview, presets, checks, edit:** RED `cfd92248` (test), GREEN `145c7014` (feat)
3. **Task 3 (TDD): Move, Skip, Restore, Cancel, Create notes:** RED `9d92c931` (test), GREEN `963bdd37` (feat)

## Tracer feedback gate

Task 1's automated verify was run again end to end before any expansion:
- `npm --prefix ui test -- --run src/features/EditMeeting src/pages/MeetingsPage` passed with 39 tests;
- lint was clean and the build was green.

Interactive mode with `human_verify_mode: end-of-phase` and an automated-only `<verify>`, so there was no checkpoint.

## TDD Gate Compliance

- **Task 2:**
  - **RED `cfd92248`:** 37 of 70 tests failed, because `wallToUtc`, `previewLine`, `formValuesOf`, `toPatchBody`, `rekeyChanged` and `orphanedNotice` did not exist and the Drawer had no edit mode, presets, preview, warnings or field mapping.
  - **GREEN `145c7014`:** 70 of 70 passed.
- **Task 3:**
  - **RED `9d92c931`:** the `ManageOccurrence` suite failed to import (the feature did not exist), and the two lead Drawer cases in `MeetingsPage.test.tsx` failed.
  - **GREEN `963bdd37`:** 78 of 78 passed in the plan's three paths.
  - **Mutation check:** the member guard ("a member gets no Manage section, no Restore and no Create notes") passed at RED, since nothing rendered yet. To prove it bites, I copied `OccurrenceDrawer.tsx` to the scratchpad and showed Manage and Create notes to everyone. The test failed (`expected <strong></strong> to be null`). I copied the file back and the test passed again.
- **REFACTOR:** none was needed beyond the GREEN commits. The helpers moved to `lib/occurrenceActions.ts` inside GREEN for the `react-refresh` lint rule.

## Decisions Made

See `key-decisions` in the frontmatter. The main ones:
- **DST previews follow A1:** a gap time shows the 03:30 the server stores.
- **Presets** apply in create mode only, and they also reset the audience.
- **The grammatical singular orphaned toast.**
- **No min/max on the Custom InputNumber:** this keeps the range line visible.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The Custom minutes field swallowed out-of-range values**
- **Found during:** Task 3 (the Move modal's Custom check). It also applied to the form.
- **Issue:** AntD `InputNumber` with `min`/`max` drops a typed 4. The field kept its old value, so the move was sent and the "Use 5 to 480 minutes." line never showed.
- **Fix:** removed `min`/`max` (with `precision={0}` kept). `validateMeeting`, `checkMove` and the server refuse the value instead.
- **Files modified:** `ui/src/features/EditMeeting/MeetingFormDrawer.tsx`, `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx`
- **Commit:** `963bdd37`

**2. [Rule 3 - Blocking] `react-hooks/purity` refused `Date.now()` in render**
- **Found during:** Task 2.
- **Issue:** the preview line read `Date.now()` during render.
- **Fix:** the preview uses `useMinuteClock()` from `entities/Daily` (the page's clock pattern), so "today" also turns over while the form stays open.
- **Commit:** `145c7014`

**3. [Rule 3 - Blocking] `react-refresh/only-export-components` on the feature's helper exports**
- **Fix:** moved `canChangeOccurrence`, `isCancelledSeries`, `REFRESH_CODES` and `movePreview` to `features/ManageOccurrence/lib/occurrenceActions.ts`, a new file the plan does not list.
- **Commit:** `963bdd37`

### Plan details

- **The `from '@/features/'` grep is not empty for `features/EditMeeting`.** The plan expected nothing there, but the Agenda field imports `@/features/MarkdownEditor`. The plan names that component itself (must-have: "Agenda (MarkdownEditor, attachments and mentions off)"; interfaces: `ui/src/features/MarkdownEditor`). `EditTicket`, `EditDoc`, `DocComments` and `CommentForm` already import it the same way. `features/ManageOccurrence` has no cross-feature import.
- **Entity barrel additions:** small, and in files the plan does not list:
  - `MEETING_DURATIONS` (so the form and the Move modal share the lengths without a feature-to-feature import);
  - `refreshOccurrence` (refused writes invalidate nothing, so the "close, toast and refetch" errors need it);
  - the write types.
- **Signature:** `ManageOccurrence({ occurrence, viewerZone, now, onEditSeries })` replaces the plan's `meeting` prop. `MeetingOccurrenceDetail` already carries every series field the actions need, so a separate series read would only add a request.
- **The Drawer's tests:** the lead cases live in `MeetingsPage.test.tsx` (the page composes the Drawer and the form) and in `ManageOccurrence.test.tsx`. `OccurrenceDrawer.test.tsx` is unchanged and still passes.
- **The system user** is not filtered in the People Select: `UserResponse` has no `is_system`, and `GET /users` already leaves the system account out (`users.py`). The Select filters `is_active`.

**Total deviations:** 1 bug and 2 lint blockers fixed, plus the details above. **Impact:** no scope change and no package added.

## Issues Encountered

- **jsdom and AntD:**
  - `maxTagCount="responsive"` renders no tags in jsdom, so the People Select now wraps its tags. That also suits 50 names at 320px.
  - A closing `modal.confirm` can stay in the DOM for a moment, so the tests pick the newest confirm button.
- **Test results:**
  - Full UI suite, run once: 143/143 files, 2895/2895 tests.
  - Full api suite, run once and on its own after the UI run (this plan touches no api code): 5287 passed, 3 deselected, in 8 min 48 s.

## Threat Flags

None. The plan's threat register covers every surface:
- **T-07-59:** the controls render only for `isLead`.
- **T-07-60:** `revision` on every PATCH, the stale Alert, the double-submit refs, and no optimistic patches.
- **T-07-61:** the client checks for `https://`, and the server refuses with 422 `invalid_call_url`.

No route, schema or package changed.

## Known Stubs

None.

## Hand-offs for Later Plans

**07-19 (My work card, Settings Meetings, feed):**
- `refreshOccurrence` from `@/entities/Meeting` refetches one occurrence and the lists after a refused write.
- `MEETING_DURATIONS` is the shared list of lengths.

**07-20 UAT (backstops):**
- **At 320px:**
  - the form Drawer is full width, with Date, Start time and Time zone stacked;
  - the Manage buttons stack full width;
  - the Move modal fits;
  - nothing scrolls sideways.
- **DST in a real browser:**
  - a weekly 20:00 Europe/Berlin series previews "Thu 20:00 Berlin" on both sides of 2026-10-25;
  - a move to 02:30 on 2027-03-28 previews "New time: Sun 28 Mar 2027 03:30 Berlin.", which is A1 and not the UI-SPEC backstop's older D-13 wording.
- **Focus:**
  - opening the form focuses Title;
  - after Edit series, closing the form returns focus to the row's title link (or the active tab).
- **Grammar:** the orphaned toast for a single hidden item reads "1 answer no longer matches a date, so it's hidden.".

**Docs plan:** the UI-SPEC DST backstop line still quotes D-13's "first valid minute after the gap". Amend it to A1 ("the time the server stores").

## Next Phase Readiness

The lead's whole calendar workflow is in the UI. 07-19 and 07-20 can build on it, and nothing blocks them.

## Self-Check: PASSED

All 9 created files exist; commits f147b868, cfd92248, 145c7014, 9d92c931 and 963bdd37 are ancestors of HEAD.
