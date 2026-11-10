---
phase: 07-meeting-calendar-and-time-zones
plan: 16
subsystem: ui
tags: [meetings, timezones, intl, antd, fsd, react-router, vitest, fake-timers]

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-03 shared/lib/timeZone (wallParts, zoneLabel, zoneOffsetLabel, zoneOffsetMinutes, browserZone, teamZoneLabel, formatClock); 07-06..07-09 generated useListMeetingsQuery / useGetMeetingQuery / useGetMeetingOccurrenceQuery and MeetingOccurrence (status, moved_from, rsvp_counts, call_url); entities/Daily useMinuteClock"
provides:
  - "entities/Meeting: barrel re-exports of the meeting reads and types; formatMeetingTime (D-07 rule, returns {viewer, when, hint}), meetingTimeText, formatMeetingDate, formatDayKey, formatDuration, describeRepeat, KIND_LABELS/kindLabel, mondayOf, weekRange, agendaRange (AGENDA_DAYS 30), zonedMidnight, formatWeekLabel, isDayKey, shiftDayKey, dayKeyOf; meetingState (JOIN_EARLY_MS, isSafeCallUrl, isPastOccurrence, isInProgress, isOffStatus); KindTag, MeetingStatusTag, RsvpCounts, JoinButton"
  - "widgets/MeetingList: WeekList, AgendaList, WeekNavigator, MeetingRow (href + onOpen + actionsSlot; data-meeting-row, data-past)"
  - "pages/MeetingsPage: /meetings with Week/Agenda tabs, ?view/?week normalised with replace before any request, ?occ push with { fromList: true }, the device-zone hint (U47)"
  - "Routing: RoutePaths.meetings, getRouteMeetings({ view, week, occ }), getRouteSettings('timezone' | 'meetings'); lazy /meetings route inside AuthGuard; Meetings sidebar item (CalendarOutlined) after Daily"
affects: [07-17, 07-18, 07-19, 07-20, occurrence-drawer, rsvp-control, meeting-form, my-work-card, bell]

actuals:
  tokens: 21700
  tasks: 3
  commits: 6
plan_head_before: 763baa116871c7aedc0bb3dbd2d3224260e9af4e
plan_head_after: c946cfadf82a7387a6bc530fc873eae0c72b654e

tech-stack:
  added: []
  patterns:
    - "Zone-local midnight to UTC: Date.UTC of the wall date minus the zone offset, read twice (at the guess, then at the first answer), so a change between UTC midnight and local midnight lands right (Auckland 4 Apr 2027)"
    - "Day keys (YYYY-MM-DD) are zone-free calendar values; weekdays and months come from fixed English arrays"
    - "The page owns the URL and the minute clock; the widget gets now, hrefOf, onOpen and renderActions and imports no feature"
    - "A page test that fakes setInterval also sets shouldAdvanceTime, because Testing Library's waitFor polls on setInterval"

key-files:
  created:
    - ui/src/entities/Meeting/index.ts
    - ui/src/entities/Meeting/lib/formatMeetingTime.ts
    - ui/src/entities/Meeting/lib/formatMeetingTime.test.ts
    - ui/src/entities/Meeting/lib/meetingState.ts
    - ui/src/entities/Meeting/ui/MeetingTags.tsx
    - ui/src/widgets/MeetingList/index.ts
    - ui/src/widgets/MeetingList/MeetingList.tsx
    - ui/src/widgets/MeetingList/MeetingRow.tsx
    - ui/src/pages/MeetingsPage/index.ts
    - ui/src/pages/MeetingsPage/MeetingsPage.tsx
    - ui/src/pages/MeetingsPage/MeetingsPage.test.tsx
  modified:
    - ui/src/shared/const/router.ts
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/app/providers/router/AppRouter.test.tsx
    - ui/src/widgets/AppShell/AppShell.test.tsx

key-decisions:
  - "formatMeetingTime returns { viewer, when, hint }: `when` is the viewer's time alone, so a row sets it in 600 and '(your time)' in body text; viewer + ' · ' + hint is the plain line"
  - "The row's time line is one span with two nowrap parts (the viewer side with '(your time)', then '· hint'), so at 320px it can only break between them (U7)"
  - "The title link carries a real href (the page's ?occ URL); a plain left click calls onOpen and pushes with { fromList: true }, a modified click keeps the browser's new-tab handling"
  - "An unknown ?view is dropped with replace too (T-07-55), not only a bad ?week"
  - "The week label carries the year on both ends when shown; a same-month week not in the current year reads '4–10 Jan 2027'"
  - "describeRepeat takes the snake_case series fields (start_local, tz, recurrence, duration_min, until_date), so a MeetingSeries or an occurrence fits; the zone label is taken at the start's instant (EST vs EDT); the until year compares to the current year in the organizer's zone"
  - "Members never see a skipped row even if one arrives (the list drops it for non-leads); the server already leaves them out (D-16)"
  - "The agenda range is today 00:00 to the same time 30 days later (Contract 2)"

patterns-established:
  - "07-17 composes the RSVP control through WeekList/AgendaList renderActions(occ) → MeetingRow actionsSlot"
  - "07-17's Drawer reads ?occ with params.get('occ') (URLSearchParams writes ':' as %3A) and closes with navigate(-1) when location.state.fromList is set"

requirements-completed: [CAL-03, PROF-TZ-02]

coverage:
  - id: D1
    description: "Every user has the Meetings item (CalendarOutlined) right after Daily; /meetings is lazy inside AuthGuard and shows the title, 'Times in your zone: {city} (UTC+n)' and the Week / Agenda tabs"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/Sidebar/Sidebar.test.tsx#orders the whole menu for a member: Daily after Team, Meetings after Daily; Roadmap, ТЗ and Docs follow Archive, no lead items"
        status: pass
      - kind: automated_ui
        ref: "ui/src/app/providers/router/AppRouter.test.tsx#loads the lazy Meetings page for a member, inside the shell, with no lead gate"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#tracer: a Yekaterinburg teammate sees this week's Moscow sync at their own time, asked for their own week"
        status: pass
    human_judgment: false
  - id: D2
    description: "The time display rule matches all twelve UI-SPEC pinned rows with explicit zones; Mars/Olympus falls back to the browser zone without a throw"
    requirement: PROF-TZ-02
    verification:
      - kind: unit
        ref: "ui/src/entities/Meeting/lib/formatMeetingTime.test.ts#formatMeetingTime: the pinned table (D-07, U3, U5)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Week tab: seven day blocks in the viewer's zone (Today tag), 'No meetings' on an empty day with no box, Empty on a fully empty week with the member or lead body, many rows in one box sorted by start; week query Monday 00:00 → next Monday 00:00 as UTC ISO"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: empty, one empty day and many"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Meeting/lib/formatMeetingTime.test.ts#mondayOf, weekRange and agendaRange"
        status: pass
    human_judgment: false
  - id: D4
    description: "Agenda tab: the intro, only dates with meetings headed Today · / Tomorrow · / plain date, empty copy, today 00:00 → +30 days"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: Agenda"
        status: pass
    human_judgment: false
  - id: D5
    description: "URL state: ?week snapped to its Monday or dropped with replace before any request, unknown ?view dropped, Previous/Next push, This week removes week, live week labels, ?occ pushed with fromList"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: ?week and the navigator"
        status: pass
    human_judgment: false
  - id: D6
    description: "Rows: Moved tag + tooltip in the viewer's zone, skipped (lead) and cancelled struck with their tags and no counts or Join, no Join without an https link, the counts copy, markup titles as text, loading skeleton and the reload Alert"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: row states"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: loading and errors"
        status: pass
    human_judgment: false
  - id: D7
    description: "A page left open: Join → Join now (primary) at start − 15 min → Now at the start → past at the end, with no refetch (fake timers)"
    requirement: CAL-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#a page left open turns Join into Join now at start − 15 min, shows Now at the start and turns past at the end, with no refetch"
        status: pass
    human_judgment: false
  - id: D8
    description: "Device-zone hint (U47): info Alert with Change in Settings → /settings#timezone, closable for the visit, only when offsets differ"
    requirement: PROF-TZ-02
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/MeetingsPage/MeetingsPage.test.tsx#MeetingsPage: the device zone hint (U47)"
        status: pass
    human_judgment: false
  - id: D9
    description: "320px and 375px: a week with many meetings and long case-4 time lines and a 120-character unbroken title has no side scroll; time lines break only between parts; Join / Join now look right at the start window"
    verification: []
    human_judgment: true
    rationale: "Layout and wrapping need a real browser at phone widths (the plan's backstop, the 07-20 UAT list); jsdom does no layout"

duration: 22min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 16: Meetings page (Week, Agenda, time display rule) Summary

**/meetings shows this week's calls and the next 30 days in the viewer's own zone, with the organizer's time as a hint ("22:00–23:00 (your time) · 20:00 MSK"), from a pinned Intl-only formatter, URL-validated week and tab state, and a minute clock that turns Join into Join now, Now and past without a refetch.**

## Performance

- **Duration:** 22 min
- **Started:** 2026-11-10T03:07:19Z
- **Completed:** 2026-11-10T03:29:30Z
- **Tasks:** 3
- **Files modified:** 17 (11 created, 6 modified)

## Accomplishments

- **`entities/Meeting`** holds the D-07 display rule and its helpers. It imports only `shared/lib/timeZone` and the generated client, with no entity → entity import.
- **The time display rule** passes all twelve pinned rows. Same wall clock gives "Thu 20:00", for Minsk too. Other times give "Thu 22:00 (your time) · 20:00 MSK", and other dates "Fri 03:00 (your time) · Thu 20:00 MSK". Ranges, relative words, Berlin, EST and the Mars/Olympus fallback are covered.
- **Week tab:** seven days in the viewer's zone, with a Today tag. Each day's rows sit in one bordered box. "No meetings" shows on an empty day, and the Empty state with the role's body on an empty week. The navigator has a polite live label ("9–15 Nov", "30 Nov – 6 Dec", "28 Dec 2026 – 3 Jan 2027").
- **Agenda tab:** today plus 30 days, with only the dates that have meetings, headed "Today · Thu 12 Nov" / "Tomorrow · Fri 13 Nov".
- **Rows:**
  - The time line is in tabular figures, split into nowrap parts.
  - Status tags: Now (success), Moved (warning, outlined, with the original time in a tooltip), Skipped, and Cancelled with `StopOutlined`. Skipped and cancelled titles are struck through.
  - The counts copy follows the spec.
  - Join is an anchor for `https://` links only (`noopener noreferrer`, "(opens in a new tab)"). It turns primary **Join now** 15 minutes before the start.
  - Past rows are secondary.
- **URL state:**
  - `?week` is snapped to its Monday, or dropped with `replace` before any request. An unknown `?view` is dropped too.
  - Previous and Next push; This week removes `week`.
  - A tab change pushes. Opening a row pushes `?occ=<id>:<date>` with `{ fromList: true }`.
- **Device-zone hint (U47)** compares offsets. It links **Change in Settings** to `/settings#timezone` and can be closed for the visit.
- **Routing:** the lazy `/meetings` route inside `AuthGuard`, the Meetings sidebar item after Daily, `getRouteMeetings`, and `getRouteSettings('timezone' | 'meetings')`. The last one was the 07-03 hand-off.

## Task Commits

1. **Task 1 (tracer): sidebar → /meetings → this week in the viewer's zone**: `a236bd06` (feat)
2. **Task 2 RED: pinned table, dates, ranges, repeat line**: `5a61a3df` (test)
3. **Task 2 GREEN: describeRepeat, plus the Auckland midnight case**: `87b1b611` (feat)
4. **Task 3 RED: list states, URL values, row states, the start of a call, device hint**: `7209ed87` (test)
5. **Task 3 GREEN: device-zone hint, data-past, sharper ?week test**: `a837da9b` (feat)
6. **Rule 1 fix: AppShell phone-menu order includes Meetings**: `c946cfad` (fix)

## Tracer feedback gate

After Task 1, I re-ran the verify command (`npm --prefix ui test -- --run src/pages/MeetingsPage src/widgets/Sidebar src/app/providers/router`, then lint, then build). It was green: 5 files and 71 tests passed, lint was clean, and the build had no `error TS`. So I went on to the expansion tasks.

## TDD Gate Compliance

**Task 2:**
- **RED** `5a61a3df`: 5 of 39 tests failed, all `describeRepeat` cases, each on its `toBe` (`expected '' to be 'Every Thu at 20:00 MSK · 1 h'`). The function was a typed stub returning `''`, so the run failed on assertions, not on an import error. `gsd-tools check tdd-red-evidence` returned `RED_EVIDENCE_OK` (target "describeRepeat … > weekly"). One test bug showed up before the commit: the instant `2026-11-15T22:00Z` is already Monday in Moscow. I moved it to 19:00Z; the code was right.
- **GREEN** `87b1b611`: 40/40 pass.

**Task 3:**
- **RED** `7209ed87`: 1 of 25 tests failed, the target device-hint test (`expected null not to be null` on the Alert title). The page had no hint yet.
  - `check tdd-red-evidence` answered `INVALID_RED (invalid_record)`, with "Non-TAP data / Malformed TAP". The cause is Vitest's TAP reporter: it writes Testing Library's multi-line DOM dump without indenting it inside the YAML block. That happened with `NO_COLOR=1` and `DEBUG_PRINT_LIMIT=0` too.
  - The classifier itself counted `tests 25, pass 24, fail 1` with the failing test equal to the target.
  - Semantic check by hand: the target ran and failed on its planned assertion. Nothing else failed, and there was no load or fixture fault.
  - `workflow.tdd_mode` is not enabled in `.planning/config.json`, so the gate was advisory here. I record it rather than claim `RED_EVIDENCE_OK`.
- **GREEN** `a837da9b`: 26/26 pass.

**REFACTOR:** none was needed.

**Tests that passed on their first run because Task 1 had already built the behavior.** Each was proved to catch a fault by a temporary mutation. Before each mutation, the file was copied to the scratchpad, then copied back; `git status` showed only the intended changes afterwards.

| Mutation | Fails |
|---|---|
| Compare zone names instead of wall clocks | Minsk pinned row, Mars/Olympus, the bare-range case |
| Case-4 hint without the organizer weekday | Vladivostok ×3, New York, U7 parts |
| `weekday: false` also drops the case-4 weekday | Vladivostok range row, U7 parts |
| `zonedMidnight` single offset pass | the Auckland agenda case (added for this; the Berlin case alone did not catch it) |
| Never a year in dates | `Fri 8 Jan 2027`, describeRepeat until 2027 |
| `relative` ignored | Today and Tomorrow rows |
| `range` ignored | both range rows, U7, bare range |
| No "(your time)" | 8 pinned rows |
| No Monday snap / week query not skipped while fixing / push instead of replace | `?week=2026-11-18` test (plus the junk cases for push) |
| `?week` checked by regex only (no real-date check) | `?week=2026-02-30` |
| Unknown `?view` kept | the `?view=grid` test |
| `JOIN_EARLY_MS = 0` / no Now tag | the fake-timer test |
| Never past | the fake-timer test (after `data-past` was added; the first form survived, because JoinButton hides itself at the end anyway) |
| Zero parts kept in counts / any non-empty link joins | the counts and Join test |
| Members get skipped rows | "a member never sees a skipped row" |
| One empty body for both roles | "a lead gets the lead body" |
| No Today word in the Agenda | the Agenda test |
| Week label not live | the navigator test |
| Empty day silent / rows not sorted | the one-empty-day-and-many test |
| Moved tooltip in a fixed zone | the Moved test (22:00 Yekaterinburg vs 20:00) |
| No strike | the skipped/cancelled test |
| No `fromList` state | the `?occ` push test |

One mutation survived: adding `pollingInterval: 60_000` to the list query. RTK's polling timer is a real `setTimeout`, and the test fakes only `Date` and `setInterval`. The no-polling rule rests on code review: the query has `refetchOnFocus` and `refetchOnMountOrArgChange` and nothing else.

## Decisions Made

See `key-decisions` in the frontmatter. The main ones:
- **The return shape** `{ viewer, when, hint }`, so a row can set the time in 600.
- **A real `href` on the title link**: a plain click opens the Drawer, a modified click opens a new tab.
- **Unknown `?view` values are dropped** as well as bad weeks.
- **`describeRepeat` takes the snake_case series fields**, so a series or an occurrence fits.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The AppShell phone-menu order test expected Report right after Daily**
- **Found during:** Task 3 (the widgets run in the verify command)
- **Issue:** `AppShell.test.tsx` pins the first five Drawer items. The new Meetings item (Task 1) moved Report down one place.
- **Fix:** the test now expects `['My work', 'Team', 'Daily', 'Meetings', 'Report', 'Board']`.
- **Files modified:** `ui/src/widgets/AppShell/AppShell.test.tsx` (not in the plan's file list)
- **Commit:** `c946cfad`

**2. [Rule 2 - Missing check] antd 6 `Alert` with an object `closable` and no `closeIcon` renders no close button**
- **Found during:** Task 3 GREEN
- **Fix:** I pass `closeIcon: <CloseOutlined aria-hidden />` and `'aria-label': 'Close'`, so the hint really is closable and has an accessible name.
- **Commit:** `a837da9b`

**3. [Plan detail] New files and props beyond the plan's list**
- **`entities/Meeting/lib/meetingState.ts`:** the Join, past and status predicates live here, so `MeetingTags.tsx` exports only components (react-refresh lint).
- **`MeetingRow`:** takes `href` (a real link, focusable). The plan's `isLead` prop moved to the lists, which use it to drop skipped rows for members.
- **`WeekNavigator`:** takes `now` for the this-week check and the current year.
- **`AppRouter.test.tsx`:** gains a `/meetings` route case.

**Total deviations:** 1 test regression fixed, 1 accessibility/correctness fix, plus small structure choices. **Impact:** no scope change and no new dependency (no dayjs, no npm package).

## Issues Encountered

- **Fake `setInterval` stalls Testing Library.** The first fake-timer test faked `setInterval`, and Testing Library's `waitFor` polls on it, so `findBy*` timed out under load. One run also failed a later test this way. With `shouldAdvanceTime: true` it is stable: 3 runs, then the full suite.
- **The full UI suite passed:** 139 files, 2743 tests, including `TzPage.test.tsx` (no flake this run). The api suite was not run, since this plan touched no api code.

## Threat Flags

None. The new surfaces match the plan's threat model:
- **T-07-54:** titles render as React text, which the markup case pins. Join takes only an `https://` `href`, with `noopener noreferrer`.
- **T-07-55:** `?week` / `?view` are validated and normalised with `replace` before any request.
- **T-07-SC:** no package was added.

## Known Stubs

None. `emptyAction` (**New meeting**) and `renderActions` (the RSVP control) are optional slots. The plan assigns their content to 07-18 and 07-17.

## Hand-offs for Later Plans

**07-17 (Drawer, RSVP):**
- **Opening a row:** it pushes `?occ=<id>:<date>`, which URLSearchParams writes as `occ=3%3A2026-11-12`, with `state { fromList: true }`. Read it with `params.get('occ')` and validate it against `^\d{1,18}:\d{4}-\d{2}-\d{2}$` plus a real date (`isDayKey` from `@/entities/Meeting`). Drop a bad value with `replace`.
- **Focus return:** `onOpen(occ, linkElement)` passes the title anchor, ready for the stored ref.
- **RSVP control:** compose it through `renderActions` on `WeekList` / `AgendaList`. The page has `isLead`, `now` and `viewerZone` in hand.
- **Repeat line:** `describeRepeat(series, now)`.
- **Moved line:** `formatMeetingDate` plus `formatClock` (see `MeetingStatusTag`).
- **Cache tags:** add the `Meetings`, `Meeting:{id}` and `Occurrence:{id}:{date}` tags with the first writes. The lists still rely on the generated `meetings` tag, plus refetch on focus and mount.
- **Error copy:** the `getErrorCode` entries listed in the 07-06 and 07-08 hand-offs are still to add.

**07-18 (form):**
- **New meeting:** the button goes in the page's title row; that `Flex` already has `justify="space-between"`.
- **Empty state:** the lead action goes into `emptyAction` on both lists.

**My work card / bell:** use `formatMeetingTime(start, { viewerZone, organizerZone, relative: true, now })` and `meetingTimeText` for the plain line.

**07-20 UAT:** check at 320px and 375px:
- a week with many case-4 lines and a 120-character unbroken title;
- Join and Join now at the start window;
- closing the device hint.

## Next Phase Readiness

The page is ready for the Drawer and RSVP (07-17) and the form (07-18), and nothing blocks them.

## Self-Check: PASSED

- All 11 created files exist on disk.
- All 6 commits are ancestors of HEAD: `a236bd06`, `5a61a3df`, `87b1b611`, `7209ed87`, `a837da9b`, `c946cfad`.
- STATE.md, ROADMAP.md and REQUIREMENTS.md are untouched.
