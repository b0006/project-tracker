---
phase: 07-meeting-calendar-and-time-zones
plan: 17
subsystem: ui
tags: [meetings, rsvp, drawer, rtk-query, cache-tags, antd, fsd, vitest, error-copy]

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-06..07-09 generated meeting hooks and MeetingOccurrenceDetail (attendees, organizer, agenda_md, cancelled_at/by, moved_from, notes_path, doc_path); 07-16 entities/Meeting (formatMeetingTime, formatMeetingDate, describeRepeat, isDayKey, MeetingStatusTag, JoinButton, KindTag, isSafeCallUrl), widgets/MeetingList renderActions → actionsSlot and onOpen(occ, link), the page's ?occ push with { fromList: true }"
provides:
  - "Cache tags: Meetings, Meeting:{id}, Occurrence:{id}:{date}, MeetingPrefs, CalendarFeed on every meeting endpoint (entities/Meeting/api/cacheTags.ts); only successful writes invalidate; every meeting mutation hook re-exported from the entity barrel"
  - "features/RsvpMeeting: RsvpControl (Going / Maybe / Can't, pending shown, group disabled, toasts, revert on failure, keyboard commit rule, Drawer extras), CantModal, MeetingAnswer (control / Not invited / past wording), answerView, pastAnswerText"
  - "widgets/OccurrenceDrawer: every member-facing section in UI-SPEC order, 6-row skeleton, reload Alert, 404 Result with Back to meetings; props occ, open, onClose, isLead, viewerZone, now, onEditSeries (unused until 07-18)"
  - "pages/MeetingsPage: ?occ parsed (shape + real date) and dropped with replace when malformed, the Drawer on either tab, close by navigate(-1) or replace, focus back to the title link or the active tab; rows' answer slot"
  - "getErrorCode.ts: the 17 D-35 meeting codes with the UI-SPEC lines"
affects: [07-18, 07-19, 07-20, my-work-card, bell, settings-meetings]

actuals:
  tokens: 22248
  tasks: 3
  commits: 5
plan_head_before: 3e4aa41fb8259b9055fc35fd9a85b3caf4e79bef
plan_head_after: 54ffe2cf1424ebaea3e4faabdd8cc2324ffaa410

tech-stack:
  added: []
  patterns:
    - "Derived 'confirmed' state instead of an effect: the last save's answer is kept against the props it was saved over, so the group shows the saved answer until the refetch lands and any newer server answer wins"
    - "Pointer vs keyboard selection on an AntD Radio.Group: a wrapper's pointerdown/mousedown flags the change a click causes; an unflagged change is a draft committed by Space/Enter or focusout"
    - "Success-only invalidation keyed on `result` for JSON writes, on `error` for the 204 feed revoke (its success has a null result)"
    - "An occurrence query provides its series' Meeting:{id} too, so a series edit refreshes an open Drawer without knowing the cached dates"

key-files:
  created:
    - ui/src/entities/Meeting/api/cacheTags.ts
    - ui/src/features/RsvpMeeting/index.ts
    - ui/src/features/RsvpMeeting/RsvpControl.tsx
    - ui/src/features/RsvpMeeting/lib/pastAnswer.ts
    - ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx
    - ui/src/widgets/OccurrenceDrawer/index.ts
    - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
    - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.test.tsx
  modified:
    - ui/src/shared/api/rtkApi.ts
    - ui/src/entities/Meeting/index.ts
    - ui/src/pages/MeetingsPage/MeetingsPage.tsx
    - ui/src/pages/MeetingsPage/MeetingsPage.test.tsx
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts

key-decisions:
  - "Rows carry no reason (MeetingOccurrence has my_rsvp only), so Maybe from a row sends {response: 'maybe'} and the server drops a saved reason; the Drawer has the reason (from attendees) and re-sends it"
  - "occurrence_past toasts the UI-SPEC line ('This meeting is already over, so it can't be changed.'), not the 07-08 hand-off's 'This occurrence is over' wording: the UI-SPEC is the approved contract and members never see the word occurrence"
  - "A keyboard arrow onto Can't only drafts it; Space or Enter opens the Can't modal, so arrowing past Can't never pops a dialog"
  - "Can't from Maybe-with-a-reason prefills the modal with that reason; Edit reason prefills the saved one"
  - "The Can't modal is mounted per opening with a fresh key (so the field starts from the right reason) and unmounted on Keep or Send"
  - "The repeat line of a moved occurrence is built from moved_from's wall time in the meeting zone, so it keeps the series' weekday and time"
  - "A lead without notes sees 'No notes yet.' until 07-18 adds Create notes"

patterns-established:
  - "07-18 composes features/ManageOccurrence into OccurrenceBody (a Manage section last, Create notes in Notes, Restore in the skipped Alert); Edit series goes up through onEditSeries"
  - "Any surface that shows an answer uses MeetingAnswer (or answerView to decide whether to render a slot at all, so an empty slot never adds a gap)"

requirements-completed: [CAL-04, CAL-03]

coverage:
  - id: D1
    description: "An attendee answers Going from a row: one PUT {response: 'going'}, Going shown and the group disabled while saving, 'You're going', the list refetches through the Meetings tag to '1 going'; Maybe toasts 'Marked as maybe'; a failure reverts and toasts the fallback with no refetch"
    requirement: CAL-04
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#tracer: Alice answers Going from a row; one PUT, Going shown while saving, a toast, and the counts refetch"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#a failed save returns to the saved answer and toasts the fallback"
        status: pass
    human_judgment: false
  - id: D2
    description: "Not invited for a lead who is not an attendee, nothing for a member; past wording (You went / You said maybe / You couldn't make it); no control on skipped or cancelled occurrences"
    requirement: CAL-04
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#a lead who is not invited sees \"Not invited\" instead of the group"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#a past occurrence shows the past wording of the answer, and no group"
        status: pass
    human_judgment: false
  - id: D3
    description: "Can't modal: title, optional 300-character field focused with counter and placeholder; Send answer trims (spaces → no reason) and toasts; Keep my answer keeps the previous answer or none; Can't again does nothing; Edit reason prefills; Clear my answer sends DELETE and toasts 'Answer cleared'"
    requirement: CAL-04
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#RsvpMeeting: Can't, clear, failures and the keyboard"
        status: pass
    human_judgment: false
  - id: D4
    description: "Keyboard rule: arrows send nothing, Space or Enter commits the focused option, leaving the group commits the draft, a click sends exactly one"
    requirement: CAL-04
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#arrowing through the group sends nothing; Space sends one PUT for the focused option"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx#leaving the group after arrowing sends one PUT"
        status: pass
    human_judgment: false
  - id: D5
    description: "Occurrence Drawer: header (kind and status tags, date, time line, repeat, organizer, moved line, skipped and cancelled Alerts), Join + Copy link, Your answer with 'Your reason: …', sanitised agenda or 'No agenda.', notes link or 'No notes yet.', Meeting page link, Who's coming groups with counts and reasons, empty groups hidden; markup as text and agenda script stripped"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.test.tsx#OccurrenceDrawer"
        status: pass
    human_judgment: false
  - id: D6
    description: "Drawer states: 6-row skeleton, 'Couldn't load this meeting.' with Reload meeting, the 404 Result with Back to meetings (never a toast)"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.test.tsx#a 404 explains itself in the Drawer (never a toast); Back to meetings closes it"
        status: pass
    human_judgment: false
  - id: D7
    description: "?occ deep links: opens on either tab and requests that occurrence; malformed or impossible values (13th month, Feb 30, 19-digit id, junk) are removed with replace and nothing is requested; closing from a row goes back, a deep link replaces; focus returns to the title link or the active tab"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: the occurrence Drawer (?occ, U10, U11)"
        status: pass
    human_judgment: false
  - id: D8
    description: "getErrorCode carries the 17 D-35 meeting codes with the UI-SPEC copy; revision_required and not_found keep their lines"
    verification:
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts#meeting codes (Phase 7, D-35, U52)"
        status: pass
    human_judgment: false
  - id: D9
    description: "Long text at 320px (120-character unbroken title, 300-character reason, long Docs paths and names wrap; the Drawer is full width with no side scroll)"
    verification: []
    human_judgment: true
    rationale: "Layout needs a real browser at phone widths (the plan's backstop, the 07-20 UAT list); jsdom does no layout"

duration: 18min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 17: RSVP control and the occurrence Drawer Summary

**Attendees answer Going, Maybe or Can't (with an optional reason) from a row or the occurrence Drawer, with success-only cache tags, no optimistic patches, an arrow-safe keyboard rule, and a `?occ` Drawer that shows the call, the agenda and who is coming, or a 404 Result for a meeting that is gone.**

## Performance

- **Duration:** 18 min
- **Started:** 2026-11-10T03:34:06Z
- **Completed:** 2026-11-10T03:52:32Z
- **Tasks:** 3
- **Files modified:** 14 (8 created, 6 modified)

## Accomplishments

- **Cache tags** (`entities/Meeting/api/cacheTags.ts`). They cover every meeting endpoint:
  - Reads provide `Meetings`, `Meeting:{id}`, `Occurrence:{id}:{date}` (plus its series' `Meeting:{id}`), `MeetingPrefs` and `CalendarFeed`.
  - Writes invalidate only on success. An answer refreshes `Meetings` and its `Occurrence`. Prefs also refresh `auth`. The feed revoke is keyed on `error`, because its 204 success has a null result.
- **RSVP control** (`features/RsvpMeeting`):
  - **Going / Maybe:** one PUT. The chosen answer shows and the group stays disabled until the server answers. The toast follows the spec.
  - **Failure:** the group goes back to the saved answer and the toast uses the mapped copy, or the fallback for network errors and unmapped codes.
  - **Can't:** opens the modal (title, optional 300-character field with a counter, focused). **Send answer** trims the reason; **Keep my answer** sends nothing.
  - **Drawer extras:** **Edit reason**, **Clear my answer** (DELETE) and "Your reason: …".
  - **Keyboard:** arrows only draft a choice. Space, Enter or leaving the group commits it, while a pointer click commits at once.
- **`MeetingAnswer` / `answerView`** decide what each row and the Drawer show: the control, "Not invited" (a lead who is not an attendee), the past wording, or nothing.
- **Occurrence Drawer** (`widgets/OccurrenceDrawer`):
  - Width: 480px from `sm`, 100% below; destroyed when hidden.
  - Sections: each is a `section aria-labelledby`, in the UI-SPEC order.
  - Agenda: rendered through the sanitised `Markdown` with `ticketHashRefs={false}`.
  - Notes and Meeting page: links through `getRouteDoc`.
  - Who's coming: names and reasons are React text with `overflowWrap: anywhere`.
  - Load states: skeleton, reload Alert, and the 404 Result.
- **The page:**
  - `?occ` is checked against `^\d{1,18}:\d{4}-\d{2}-\d{2}$` plus a real-date check, inside the existing normaliser. A bad value goes with `replace`, before any request.
  - Close goes back in history when the state has `fromList`, otherwise it replaces `occ`.
  - Focus returns to the stored title link, or to the active tab on a deep link.
- **Error copy:** the 17 D-35 meeting codes are in a "Phase 7: meetings" block.

## Task Commits

1. **Task 1 (tracer): cache tags, the RSVP control, row composition**: `e89129fd` (feat)
2. **Task 2 RED: the Drawer's sections and states, and the ?occ deep links**: `f5618962` (test)
3. **Task 2 GREEN: OccurrenceDrawer and the page wiring**: `b6122c18` (feat)
4. **Task 3 RED: Can't, Edit reason, clear, failures, keyboard, error copy**: `3cb74c5c` (test)
5. **Task 3 GREEN: CantModal, the extras, the keyboard rule, the 17 copy lines**: `54ffe2cf` (feat)

## Tracer feedback gate

Task 1's verify command was green after its commit:
- `npm --prefix ui test -- --run src/features/RsvpMeeting src/pages/MeetingsPage` passed: 2 files, 33 tests.
- Lint was clean, and the build had no `error TS`.

I then went on to Task 2.

## TDD Gate Compliance

**Task 2:**
- **RED** `f5618962`: 25 of 51 tests failed (15 Drawer cases, 10 page cases), all on their assertions (`findBy…` timeouts). The widget was a typed stub that returned `null`, and the page did not parse `occ` yet.
- **GREEN** `b6122c18`: 51 of 51 passed. One test was fixed along the way. AntD puts a polite live copy of the label inside a focused tab, so the focus check matches the selected tab element, not its accessible name.

**Task 3:**
- **RED** `3cb74c5c`: 45 failed.
  - 34 were copy cases: 17 in the `errorMessage` table and 17 body-to-line cases.
  - 11 were RSVP cases, each failing on its planned assertion.
  - Before the commit, the "nothing sent" checks got a short `settle()`, because RTK reaches `fetch` a few microtasks later. Without it, the arrow test passed for the wrong reason.
- **GREEN** `54ffe2cf`: 21 of 21 RSVP tests and 175 of 175 `shared/api` tests passed.

**Tests that passed on their first run.** Each was proved to catch a fault with a temporary mutation. Before each one the file was copied to the scratchpad, then copied back.

| Mutation | Fails |
|---|---|
| Show the extras without an answer (`true \|\| answered`) | "no extras at all without an answer" |
| Maybe sends two PUTs | "a click sends exactly one PUT" |
| Every change commits (`byPointer \|\| true`) | the 3 arrow, Enter and leaving-the-group tests |
| An answer invalidates even on failure | "a failed save returns to the saved answer…" (2 list requests) |
| An answer does not invalidate `Meetings` | the tracer (the counts never refetch) |

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The tag helpers took `(result, arg)`, but RTK passes `(result, error, arg)`**
- **Found during:** Task 1 (the tracer failed with "Cannot read properties of undefined (reading 'meetingId')", which turned into the fallback toast).
- **Fix:** both helpers now take `(result, _error, arg)`.
- **Commit:** `e89129fd`

**2. [Rule 1 - Bug] `DELETE /calendar/feed` answers 204, so its success has a null `result`**
- **Issue:** a `result ?` check would never invalidate `CalendarFeed` after a revoke.
- **Fix:** that one endpoint keys on `error` instead.
- **Commit:** `e89129fd`

### Plan details

- **New files outside the plan's list:**
  - `features/RsvpMeeting/lib/pastAnswer.ts` holds `pastAnswerText`, `savedToast` and `answerView`. `RsvpControl.tsx` then exports only components, as the react-refresh lint wants; the barrel re-exports them. The plan put `pastAnswerText` in `RsvpControl.tsx`.
  - `MeetingAnswer` and `answerView` were added, so the rows and the Drawer share one rule. The page returns `null` for a `none` slot, so a cancelled row gets no empty action gap.
- **Where the tests sit:** the `?occ` page cases (parse, drop, close, focus) are in `MeetingsPage.test.tsx`, not in `OccurrenceDrawer.test.tsx`. That keeps the widget test free of a page import. The Drawer file still has 15 `it(` cases, against the 8 asked for.
- **The widget reads `selectUser`** to find the viewer's own reason among the attendees.
- **`onEditSeries`** is in the props type but not used yet. 07-18 wires it.

**Total deviations:** 2 bugs fixed, plus small structure choices. **Impact:** no scope change and no package added.

## Issues Encountered

- **Full UI suite:** 141 files and 2825 tests. 3 failed, all in `TzPage.test.tsx`: the known timing flake under CPU load. The file passes alone (63/63). It is out of scope and not fixed.
- **API suite:** not run. This plan touched no `api/` code, routes or schemas, so there was no contract or codegen change.

## Threat Flags

None. The surfaces match the threat model:
- **T-07-56:**
  - The agenda goes only through the sanitised `Markdown`. The `<script>` case is pinned.
  - Titles, names and reasons render as React text. The `<img onerror>` case is pinned.
  - Join stays https-only, through `JoinButton`.
- **T-07-57:** `?occ` gets the regex plus a real-date check before any request.
- **T-07-SC:** no package was added.

## Known Stubs

- **Notes, for a lead:** with no notes, a lead sees "No notes yet." for now. 07-18 adds **Create notes** there.
- **Skipped Alert:** it has no **Restore this occurrence** action yet (07-18).
- **Manage section:** not rendered yet (07-18).

These are slots the plan assigns to 07-18 by design. They do not block this plan's goal (CAL-04 answers, the CAL-03 occurrence view).

## Hand-offs for Later Plans

**07-18 (Manage, Create notes, form):**
- Compose `features/ManageOccurrence` into `OccurrenceBody` in `widgets/OccurrenceDrawer/OccurrenceDrawer.tsx`:
  - the Manage section goes last;
  - **Create notes** goes in Notes for a lead when `notes_path` is null;
  - **Restore** goes in the skipped Alert's `action`.
- Pass `onEditSeries` from the page. It should close the Drawer, with the same `closeDrawer`, and then open the form.
- The mutations are re-exported from `@/entities/Meeting`. Their tags already invalidate `Meetings`, `Meeting:{id}` and `Occurrence:{id}:{date}` on success.
- **Form errors:** the field codes have copy in `getErrorCode.ts`. Map them under their fields (Contract 6).

**07-19 (My work card, Settings Meetings, feed):**
- Use `MeetingAnswer` for the card's answer slot, and `answerView` to skip an empty slot.
- `usePutMeetingPrefsMutation` invalidates `MeetingPrefs` and `auth`. The feed hooks use `CalendarFeed`.

**07-20 UAT (backstops):**
- At 320px: a 120-character unbroken title and a 300-character reason in the Drawer and in rows.
- Markup in a title or reason in the toasts.
- Keyboard RSVP in a real browser. Check that Chrome's arrow selection fires the unflagged click this rule relies on.

**Docs plan:** rows cannot re-send a saved reason on Maybe, because the list has no `my_reason`. If that matters, add `my_reason` to `MeetingOccurrence` server-side.

## Next Phase Readiness

07-18 can plug its lead actions into the Drawer. Nothing blocks it.

## Self-Check: PASSED

- All 8 created files exist on disk.
- All 5 task commits are ancestors of HEAD: `e89129fd`, `f5618962`, `b6122c18`, `3cb74c5c`, `54ffe2cf`.
- STATE.md, ROADMAP.md and REQUIREMENTS.md are untouched.
