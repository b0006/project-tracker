---
phase: 03-friday-report-and-team-dashboard
plan: 02
subsystem: ui
tags: [react, antd, rtk-query, autosave, optimistic-concurrency, fsd, friday-report]
status: complete

requires:
  - phase: 03-friday-report-and-team-dashboard
    plan: 01
    provides: REST report routes (GET /reports/me, PUT /reports/{id}, regenerate, submit with confirm), generated report hooks, error codes stale_draft / unknown_ticket_keys (body keys) / problems_required / report_too_long
provides:
  - entities/Report (types, generated hooks re-exported, cache tags, ReportStatusTag, reportStatusCopy, parseReportCycleRef)
  - shared/ui/ChannelText (read-only pre-wrap text block)
  - shared/lib/formatTimestamp
  - getErrorKeys and the four report error copies in shared/api
  - features/EditReport (ReportEditor, useReportAutosave, SubmitReportModal, ReportAlerts)
  - widgets/ReportWeekSelector (This week / Last week + Past weeks)
  - pages/ReportPage at /report; RoutePaths.report, getRouteReport(cycle?); sidebar item Report
affects: [03-03 team report (reuses ChannelText, ReportWeekSelector, entities/Report, adds the lead link), 03-06 sidebar order, 03-07 My work report card (reuses ReportStatusTag, reportStatusCopy)]

actuals:
  tokens: 29052
  tasks: 3
  commits: 5
plan_head_before: 0a023693a8348f4966a09d90bed2ea01bd9fa86f
plan_head_after: 6a90ca5ab66f888dfa08d1c2936bbcf58a50f297

tech-stack:
  added: []
  patterns:
    - "Debounced single-flight autosave: a drain loop saves until the server holds the text, one follow-up per batch of edits made during a save, stops on the first failure"
    - "Editor owns its text between loads: the report prop is only the initial state; reload, regenerate and an applied submit replace it explicitly"
    - "Imperative handle (React 19 ref prop + useImperativeHandle) to let the page await the editor's flush before switching weeks"
    - "enhanceEndpoints with a result-dependent invalidatesTags (submit invalidates only when applied)"

key-files:
  created:
    - ui/src/entities/Report/index.ts
    - ui/src/entities/Report/api/cacheTags.ts
    - ui/src/entities/Report/model/types.ts
    - ui/src/entities/Report/lib/parseReportCycleRef.ts
    - ui/src/entities/Report/lib/parseReportCycleRef.test.ts
    - ui/src/entities/Report/lib/reportStatusCopy.ts
    - ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx
    - ui/src/entities/Report/ui/ReportStatusTag/index.ts
    - ui/src/shared/ui/ChannelText/ChannelText.tsx
    - ui/src/shared/ui/ChannelText/index.ts
    - ui/src/shared/lib/formatTimestamp.ts
    - ui/src/shared/lib/formatTimestamp.test.ts
    - ui/src/features/EditReport/ReportEditor.tsx
    - ui/src/features/EditReport/useReportAutosave.ts
    - ui/src/features/EditReport/SubmitReportModal.tsx
    - ui/src/features/EditReport/ReportAlerts.tsx
    - ui/src/features/EditReport/index.ts
    - ui/src/features/EditReport/EditReport.test.tsx
    - ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx
    - ui/src/widgets/ReportWeekSelector/ReportWeekSelector.test.tsx
    - ui/src/widgets/ReportWeekSelector/index.ts
    - ui/src/pages/ReportPage/ReportPage.tsx
    - ui/src/pages/ReportPage/ReportPage.test.tsx
    - ui/src/pages/ReportPage/index.ts
  modified:
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/api/index.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - CHANGELOG.md

key-decisions:
  - "The editor owns its text between loads: refetches (an applied submit, regenerate) never overwrite typing; Reload draft, Regenerate and a submit replace the text and revision explicitly"
  - "The page title's ReportStatusTag follows the editor's newest ReportResponse (initial GET, each save, regenerate, submit), so an edit after a submission flips it to edited-after-submit without a refetch"
  - "SubmitReportModal renders the primary Submit button too and owns both calls (confirm false for the preview, confirm true from the modal); errors are handed back to the editor"
  - "cycle_read_only on an autosave pauses saving, toasts the existing copy and refetches the page so it re-renders read-only"
  - "A not_found on an older ?cycle=<key> shows Empty 'No report for <key>.' (copy not in the UI-SPEC; mirrors the last-week case)"
  - "Past weeks: the previous week's key is computed from GET /cycles/current with ISO-week math in the widget; closed cycles are listed with limit 22, filtered to keys older than last week, at most 20"

patterns-established:
  - "Report pages parse ?cycle= with parseReportCycleRef before any request; null renders the invalid-week warning"

requirements-completed: [REP-01, REP-02]

coverage:
  - id: D1
    description: "Sidebar Report item (FileTextOutlined) at the top, highlighted on /report and /report/team; Board → Cycles → Active order unchanged; /report route"
    requirement: REP-02
    verification:
      - kind: unit
        ref: "ui/src/widgets/Sidebar/Sidebar.test.tsx (Report item, highlight on /report, /report/team, /report?cycle=previous, order)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Editor shows the server draft in three labelled sections; empty sections get the Russian placeholders; «Сложности» starts empty with problems_hint as helper; BLOCKED hints as new-tab links never inserted into the text"
    requirement: REP-01
    verification:
      - kind: component
        ref: "ui/src/pages/ReportPage/ReportPage.test.tsx#opens this week / shows the Russian format placeholders"
        status: pass
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#lists BLOCKED tickets as hints / shows no blocked hints block"
        status: pass
    human_judgment: false
  - id: D3
    description: "Autosave: 1500 ms debounce and blur, revision from each response, single flight with one follow-up, network failure keeps text and retries on the next keystroke, beforeunload only while pending or failed"
    requirement: REP-02
    verification:
      - kind: component
        ref: "ui/src/pages/ReportPage/ReportPage.test.tsx#autosaves once after 1500 ms with the revision"
        status: pass
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#one save in flight / a network failure keeps the text"
        status: pass
    human_judgment: false
  - id: D4
    description: "Submit preview (confirm false) shows rendered_text in ChannelText; the modal sends confirm true; toast, modal closes, Submit again, version line, updated-report copy; status tag flips to Submitted"
    requirement: REP-02
    verification:
      - kind: component
        ref: "ui/src/pages/ReportPage/ReportPage.test.tsx#submits through the preview"
        status: pass
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#after a submission / edited after submit"
        status: pass
    human_judgment: false
  - id: D5
    description: "Validation and conflict errors in the editor: unknown_ticket_keys (keys as code, only affected sections error), problems_required (field error + focus), report_too_long (alert, 4,500-char paste kept whole with red counter), stale_draft (pause, Copy my text, Reload draft with bumped revision), cycle_read_only toast"
    requirement: REP-02
    verification:
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx (submit validation errors + conflicts describe blocks)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts#report codes and getErrorKeys"
        status: pass
    human_judgment: false
  - id: D6
    description: "Regenerate behind modal.confirm with danger Rebuild draft / Keep my text; success replaces sections and revision and toasts"
    requirement: REP-02
    verification:
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#Regenerate asks first"
        status: pass
    human_judgment: false
  - id: D7
    description: "Weeks: Last week editable with notice, current key renders This week, older weeks read-only (submission or never-submitted Empty, no writes), missing last week Empty, invalid ?cycle= warning never sent, Past weeks list, flush before switching"
    requirement: REP-02
    verification:
      - kind: component
        ref: "ui/src/pages/ReportPage/ReportPage.test.tsx (last week, older weeks and the week link describe block)"
        status: pass
      - kind: component
        ref: "ui/src/widgets/ReportWeekSelector/ReportWeekSelector.test.tsx"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Report/lib/parseReportCycleRef.test.ts"
        status: pass
    human_judgment: false
  - id: D8
    description: "Textarea autoSize grows to 16 rows then scrolls; phone action row stacks Submit first; visual polish of the editor"
    requirement: REP-02
    human_judgment: true
    rationale: "jsdom does not lay out text, so row growth and the phone layout can only be checked in a browser"

duration: 14 min
completed: 2026-11-07
---

# Phase 3 Plan 02: My report editor (web UI) Summary

**`/report` page with a three-section Friday report editor: debounced single-flight autosave keyed on `revision`, Submit through the server's rendered preview, Regenerate behind a danger confirm, every validation and conflict error shown in the editor without losing text, and This week / Last week / read-only Past weeks.**

## Performance

- **Duration:** about 14 min
- **Started:** 2026-11-07T19:33Z
- **Completed:** 2026-11-07T19:47Z
- **Tasks:** 3
- **Files modified:** 32 (24 created, 8 modified)

## Accomplishments

- Members who work in the browser get the same Friday loop the AI clients got in 03-01. They open the draft, edit it with autosave, preview the exact block, submit it, and can come back to last week's report on Monday.
- No error path loses text. A failed save keeps the text and retries on the next keystroke. A `stale_draft` conflict pauses saving and offers **Copy my text** before **Reload draft**. The 4,000 and 10,000 character limits are shown but never enforced by truncating.
- Older weeks only read: the page calls the read view and shows no editor, so it never creates a draft. An invalid `?cycle=` value never reaches a request.
- 03-03 and 03-07 can reuse `ChannelText`, `ReportWeekSelector`, `ReportStatusTag`, `reportStatusCopy` and `entities/Report`.

## Task Commits

1. **Task 1 (tracer): Report sidebar item, /report editor with autosave and submit preview**: `63e7b59` (feat)
2. **Task 2: editor errors, conflicts, regenerate and status tags**: RED `a725aa2` (test), GREEN `bf65074` (feat)
3. **Task 3: week selector, last week editable, older weeks read-only**: RED `da4d9ae` (test), GREEN `6a90ca5` (feat)

## TDD Gate Compliance

- Task 2: RED `a725aa2`. 22 new tests failed on behaviour (no error alerts, no regenerate, missing `formatTimestamp`/`getErrorKeys`/`ReportStatusTag`). GREEN `bf65074`: all pass. No refactor commit.
- Task 3: RED `da4d9ae`. 9 page tests failed on behaviour, and the selector and `parseReportCycleRef` suites failed because their modules did not exist yet. GREEN `6a90ca5`: all pass. No refactor commit.

## Files Created/Modified

See the `key-files` frontmatter. Main pieces:
- `ui/src/features/EditReport/useReportAutosave.ts`: debounce, drain loop, revision, stale and error states, the leave guard
- `ui/src/features/EditReport/ReportEditor.tsx`: sections, hints, counters, total line, alerts, regenerate, submitted line
- `ui/src/features/EditReport/SubmitReportModal.tsx`: the Submit button, preview with `confirm: false`, then `confirm: true` from the modal
- `ui/src/pages/ReportPage/ReportPage.tsx`: `?cycle=` parsing, week views, read-only view, flushing before a week switch

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The `useReportAutosave` API is wider than planned**
- **Found during:** Task 1
- **Issue:** the React Compiler ESLint rules (`react-hooks/refs`, `set-state-in-effect`) forbid reading refs during render or syncing props in effects. With them on, the planned return shape `{status, savedAt, revision, flush, setRevision}` could not report dirtiness or conflicts to the editor and its handlers.
- **Fix:** the hook also takes `onSaved` / `onReadOnly` and returns `dirty`, `getRevision()`, `reset(sections, revision)`, `markStale()` and `isStale()`. Saved texts are kept both as state (for render) and as a ref (for the save loop).
- **Files:** `ui/src/features/EditReport/useReportAutosave.ts`
- **Commit:** `63e7b59`, `bf65074`

**2. [Rule 2 - Missing critical] The editor never takes refetched text**
- **Found during:** Task 1
- **Issue:** an applied submit or a regenerate invalidates `reports`, and the page refetches. If the editor re-seeded its text from props, a background refetch could overwrite the member's typing.
- **Fix:** the `report` prop is only the initial state. Text and revision are replaced explicitly: Reload draft (`useLazyGetMyReportQuery` with the page's `cycle`), Regenerate, and an applied submit. The editor reports each newer server copy upward (`onReportChange`) for the title row tag.
- **Files:** `ReportEditor.tsx`, `ReportPage.tsx`
- **Commit:** `63e7b59`, `bf65074`

**3. [Rule 2 - Missing critical] A pending edit is saved on unmount**
- **Found during:** Task 1
- **Issue:** the app has no data router, so leaving `/report` through the sidebar cannot be blocked. An edit still inside its 1500 ms debounce would be lost.
- **Fix:** when the hook unmounts with a timer pending, it sends that save.
- **Files:** `useReportAutosave.ts`
- **Commit:** `63e7b59`

**4. [Rule 1 - Bug] Past weeks showed only 10 options**
- **Found during:** Task 3
- **Issue:** AntD Select's virtual list renders only the rows it measures (about 10 in jsdom).
- **Fix:** `virtual={false}`, since the list has at most 20 rows.
- **Files:** `ReportWeekSelector.tsx`
- **Commit:** `6a90ca5`

### Other adjustments (YOLO, recommended option)

- `ReportEditor` takes a `cycle` prop (the page's query arg, for Reload draft) and a React 19 `ref` prop exposing `flush()`. The page awaits that before switching weeks.
- `formatTimestamp` has an optional third `timeZone` argument so tests can pin a zone. The default is the browser's zone.
- The save status line sits at the top of the editor, under the week selector, not directly under the title row. The page title row stays page-owned.
- The phone action row (below `md`) stacks full-width buttons with Submit report first, using `Grid.useBreakpoint()`.
- The UI-SPEC's lead-only **See the team report** link is not added: `/report/team` does not exist until 03-03, which adds the link with the route.
- A `not_found` for an older `?cycle=<key>` shows Empty "No report for <key>." This copy is not in the UI-SPEC. It mirrors "No report for last week.".

## Issues Encountered

None beyond the deviations above.

## Verification

- `npm --prefix ui test`: 56 files, 465 tests passed. `npm --prefix ui run build` is clean. `npm --prefix ui run lint` reports 0 problems.
- Backend `cd api && .venv/bin/python -m pytest -q`: 865 passed. The backend was not touched.
- `git diff --exit-code -- ui/src/shared/api/generated/` is clean. `ui/package-lock.json` is unchanged and no packages were added (T-03-SC).
- Acceptance greps:
  - generated hooks are reached only through `@/entities/Report` and `@/entities/Cycle`;
  - no `dangerouslySetInnerHTML` in ChannelText (T-03-08);
  - no `.detail` in `features/EditReport`;
  - no `maxLength` or truncation;
  - `confirm: false` and `confirm: true` are both in `SubmitReportModal`;
  - `beforeunload` is in the autosave hook.
- Threat mitigations:
  - T-03-08: everything is React text, and hint links are built with `getRouteTicket`.
  - T-03-09: `parseReportCycleRef`, and the test asserts that no request carries `sprint` or `next`.
  - T-03-10: single-flight autosave with `revision`; on `stale_draft` the editor pauses saving and offers Copy my text first.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

- 03-03 (team report) can reuse `ChannelText`, `ReportWeekSelector` (the same `week` / `cycleKey` / `onSelect` contract), `parseReportCycleRef` and `getRouteReport`. It should add `getRouteTeamReport` and the **See the team report** link in the My report title row.
- 03-07 (My work) can use `reportStatusCopy(status)` (tag, note, icon, sentence, button, primary) and `ReportStatusTag`. It should add the `team` / my-work tags to the `submitReport` / `regenerateReport` invalidations in `entities/Report/api/cacheTags.ts`.

## Self-Check: PASSED
