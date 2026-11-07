---
phase: 03-friday-report-and-team-dashboard
plan: 07
subsystem: ui
tags: [react, antd, rtk-query, fsd, my-work, mentions, responsive, docs]

requires:
  - phase: 03-05
    provides: GET /me/work (this_week, waiting_on_you, report, cycle_progress, reviews) and the generated useGetMyWorkQuery (tag `team`)
  - phase: 03-06
    provides: entities/Team (CycleProgressCard, StuckTag, progressFill), formatTeamDay, the Team/Report sidebar items
  - phase: 03-02
    provides: ReportStatusTag, reportStatusCopy, getRouteReport, formatTimestamp
  - phase: 03-03
    provides: RequireLead subTitle/action props
  - phase: 03-04
    provides: notifications.reason = mention and the mention excerpt
provides:
  - pages/MyWorkPage at / (Home); /dashboard redirects to / (replace); DashboardPage removed
  - widgets/MyWork (MyCycleTicketsPanel, ReportStatusCard, WaitingOnYouPanel)
  - final sidebar order with My work (HomeOutlined) on top; RequireLead default action Go to my work
  - 'team' invalidation from markRead/markAllRead and the applied submit, regenerate, created drafts
  - phone-width app shell (Drawer nav below md, Header isPhone/onOpenNav, Sidebar variant/onNavigate)
  - phase-final docs (ARCHITECTURE, CLAUDE.md, CHANGELOG) and the closed phone-width backlog todo
affects: [phase 4 (reviews / open_prs / prs_waiting_review slots render nothing until filled), phase 6 (team text split at member blocks)]

actuals:
  tokens: 26000
  tasks: 3
  commits: 6
plan_head_before: 9adccfbd35ba6b66a0ee0074a065904843bbf180
plan_head_after: f66ada7d140662d1b1d2ff50bf61a052ae7d46a6

tech-stack:
  added: []
  patterns:
    - "Breakpoint-chosen layout (Grid.useBreakpoint, `=== false` decides) when CSS order cannot give both a stacked right column and the required DOM order"
    - "One Sidebar component with a `drawer` variant, so the phone Drawer reuses the role-filtered item list and selectedKey"
    - "Per-row in-flight guard with a ref (synchronous) plus state (spinner) for icon-button mutations"

key-files:
  created:
    - ui/src/widgets/MyWork/MyCycleTicketsPanel.tsx
    - ui/src/widgets/MyWork/ReportStatusCard.tsx
    - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
    - ui/src/widgets/MyWork/index.ts
    - ui/src/widgets/MyWork/MyWork.test.tsx
    - ui/src/pages/MyWorkPage/MyWorkPage.tsx
    - ui/src/pages/MyWorkPage/index.ts
    - ui/src/pages/MyWorkPage/MyWorkPage.test.tsx
    - ui/src/widgets/AppShell/AppShell.test.tsx
    - .planning/todos/done/2026-11-07-responsive-app-shell.md
  modified:
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/app/providers/router/RequireLead.tsx
    - ui/src/app/providers/router/RequireLead.test.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - ui/src/widgets/Header/Header.tsx
    - ui/src/widgets/Header/Header.test.tsx
    - ui/src/widgets/AppShell/AppShell.tsx
    - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
    - ui/src/entities/Notification/api/notificationApi.ts
    - ui/src/entities/Report/api/cacheTags.ts
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md
  deleted:
    - ui/src/pages/DashboardPage/DashboardPage.tsx
    - ui/src/pages/DashboardPage/index.ts

key-decisions:
  - "My work picks its arrangement with Grid.useBreakpoint (screens.lg === false → one column My report, This week, Waiting on you, Cycle progress); CSS Col order cannot give both the stacked right column at lg and the report-first DOM order below lg"
  - "CycleProgressCard gains an optional title (default This week); My work passes Cycle progress so the page does not show two cards titled This week"
  - "useGetMyWorkQuery runs with refetchOnMountOrArgChange: opening /report creates the draft and autosaves change the status without touching the 'team' tag, so coming back to Home always asks again"
  - "When /me/work fails, This week and My report show their error Alerts and reload buttons; Waiting on you and Cycle progress (no error copy in the UI-SPEC) step aside instead of loading forever"
  - "The phone Drawer has no AntD header (closable false); the drawer variant's logo row carries a Close navigation button, because the default 378 px Drawer covers a 320 px screen whole (maxWidth 100vw), leaving no mask to tap"
  - "RequireLead's default action is Go to my work → getRouteRoot(); AuthGuard and the login/change-password navigations keep targeting /dashboard and reach My work through the replace redirect"

patterns-established:
  - "Home is My work: the personal week view, no statistic tiles, no per-person numbers"

requirements-completed: [DASH-02, DASH-04, MENT-01]

coverage:
  - id: D1
    description: "Home (/) is My work; /dashboard redirects to / with replace; DashboardPage removed; RequireLead default Go to my work"
    requirement: DASH-02
    verification:
      - kind: unit
        ref: "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx#an old /dashboard link lands on My work"
        status: pass
      - kind: unit
        ref: "ui/src/app/providers/router/RequireLead.test.tsx#a member opening /users sees \"Leads only\" in place and can go to My work"
        status: pass
    human_judgment: false
  - id: D2
    description: "Final sidebar order My work · Team · Report · Board · Cycles · Active · My Backlog · Backlog · Archive · Users · Settings; My work lit only on /; no Dashboard item"
    verification:
      - kind: unit
        ref: "ui/src/widgets/Sidebar/Sidebar.test.tsx (orders the whole menu, highlights My work on exactly /, does not highlight My work on %s, has no Dashboard item)"
        status: pass
    human_judgment: false
  - id: D3
    description: "This week card: groups in server order with word labels and no counts, key · ellipsized title link · priority · StuckTag, Done rows secondary, empty state with Open this week, error Alert with Reload my work"
    requirement: DASH-02
    verification:
      - kind: unit
        ref: "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx (groups…, shows the key…, flags a stuck ticket…, draws done rows…, shows the empty state…, shows both error Alerts…)"
        status: pass
    human_judgment: false
  - id: D4
    description: "My report card: one sentence and one button per status (primary for not_started/draft), opens /report; My work never requests /reports on load"
    requirement: DASH-02
    verification:
      - kind: unit
        ref: "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx (the report card for %s…, the report button opens /report, never asks for the report itself on load)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Waiting on you: rows per unread mention, mark read once by notification id (button or link click), no toast, empty state, reviews slot renders nothing, HTML excerpt rendered as text"
    requirement: MENT-01
    verification:
      - kind: unit
        ref: "ui/src/widgets/MyWork/MyWork.test.tsx (10 tests incl. renders an HTML excerpt as literal text, never as markup (backstop))"
        status: pass
      - kind: unit
        ref: "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx#a mark-read on My work drops the row after the refetch"
        status: pass
    human_judgment: false
  - id: D6
    description: "Cycle progress on Home (DASH-04) and the 'team' refetch after an applied submit, regenerate, created drafts and a bell mark-read (not after a submit preview)"
    requirement: DASH-04
    verification:
      - kind: unit
        ref: "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx (reuses the cycle progress card…, asks for /me/work again after %s, does not refetch My work after a submit preview)"
        status: pass
    human_judgment: false
  - id: D7
    description: "Phone-width shell: below md no Sider, Drawer nav (role-filtered) closing on navigation, marginLeft 0, padding 16, header title hidden below sm; md+ unchanged incl. stored collapsed state"
    verification:
      - kind: unit
        ref: "ui/src/widgets/AppShell/AppShell.test.tsx, ui/src/widgets/Header/Header.test.tsx, ui/src/widgets/Sidebar/Sidebar.test.tsx (drawer variant)"
        status: pass
    human_judgment: false
  - id: D8
    description: "Visual backstop at 375 px and 320 px: no horizontal scroll on /, /team, /report, /report/team, /users; the password reveal modal fits"
    verification: []
    human_judgment: true
    rationale: "Layout overflow at real phone widths is visual; jsdom has no layout. Not run in this autonomous session; recorded in .planning/WINDOWS.md as unrun-verify."
  - id: D9
    description: "Docs at the phase's final state: ARCHITECTURE (slices, routes, phone shell, known gaps), CLAUDE.md (services, key paths), CHANGELOG (My work, Phone-width, heading)"
    verification:
      - kind: other
        ref: "grep -n /report/team docs/ARCHITECTURE.md; grep -n MyWorkPage CLAUDE.md; grep -n Phone-width CHANGELOG.md"
        status: pass
    human_judgment: true
    rationale: "Whether the prose describes the finished phase well is a reader's judgment; the greps only prove presence."

duration: 16min
completed: 2026-11-07
status: complete
---

# Phase 3 Plan 07: My work Home, phone shell and phase-final docs Summary

**Home (`/`) is now My work over one `GET /me/work`: this week's tickets grouped as words without counts, a My report card with one sentence and one button per status (never creating a draft), unread @mentions in Waiting on you that leave on mark-read, and the shared Cycle progress card; `/dashboard` redirects there, the sidebar starts My work · Team · Report, the app shell turns into a Drawer nav below `md`, and the architecture doc, brief and changelog describe the finished phase.**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-07T20:57:43Z
- **Completed:** 2026-11-07T21:14:00Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files modified:** 26 (including 2 deleted and 1 moved)

## Accomplishments

- `widgets/MyWork`: `MyCycleTicketsPanel` (In progress, In review, Blocked, To do, Backlog, Done this week in server order, 12px secondary labels, no counts; rows `TicketKey` · one-line title link with `title` · priority tag · `StuckTag`; Done rows secondary; empty state with **Open this week**; "Couldn't load your work." with **Reload my work**), `ReportStatusCard` (`ReportStatusTag`, the `reportStatusCopy` sentence with `formatTimestamp`, one button, primary only for `not_started` / `draft`, navigating to `/report`; "Couldn't load your report status." with **Reload report status**), `WaitingOnYouPanel` (key, title link, "{Name} mentioned you · {day}", one-line excerpt as React text, `CheckOutlined` icon button "Mark the mention on UL-42 as read", 24px / 32px below `md`, per-row in-flight guard; opening the ticket marks it read too; "Nothing is waiting on you.").
- `pages/MyWorkPage`: title **My work** + `2026-W46 · Nov 9–13`, default **New ticket**; from `lg` This week (16) beside My report → Waiting on you → Cycle progress (8); below `lg` one column with My report first in DOM order; **Updates on tickets I watch** below; no statistic tiles.
- Routing: `/` renders `MyWorkPage`, `/dashboard` → `<Navigate to={getRouteRoot()} replace />`, `DashboardPage` deleted; `RequireLead` default action **Go to my work** → `/` (the 03-03/03-06 carry-over).
- Sidebar: `HomeOutlined` **My work** first, Dashboard item gone, My work lit only on exactly `/`, prefix match for the rest, the logo goes to `/`.
- Cache: `markRead` / `markAllRead` and the applied `submitReport`, `regenerateReport`, `createMissingDrafts` invalidate `'team'`; My work also refetches on every visit.
- Phone shell (U27): `AppShell` with `screens.md === false` renders a left `Drawer` holding `<Sidebar variant="drawer" />` instead of the fixed Sider, `marginLeft: 0`, padding 16; `Header` `isPhone` / `onOpenNav` (left 0, `MenuOutlined` **Open navigation**, title hidden below `sm`); unchanged from `md`.
- Docs: `docs/ARCHITECTURE.md` (Phase 3 UI slices and pages, routes incl. `/dashboard` redirect, sidebar order, phone shell, `team` tag invalidations, request flow 10.6, migrations `0001..0011`, known gaps: empty PR slots until Phase 4, `GET /dashboard` kept only for watched updates, team text over Telegram's 4096 characters), `CLAUDE.md` (services `team_query`, `mentions`; key-path rows for MyWorkPage, TeamPage, ReportPage, TeamReportPage, `features/EditReport`, the shell), `CHANGELOG.md` 0.9.0 (My work (web UI), Phone-width app shell; heading with migration 0011 and 23 MCP tools). Backlog todo moved to `done/` with a "Resolved in Phase 3 (03-07)" line.

## Task Commits

1. **Task 1 (tracer): Home becomes My work** - `623c6b3` (feat). Tracer gate: `<verify>` (listed tests, build, lint) re-ran green before expansion; the full UI suite (571) was green too.
2. **Task 2: Mentions wait on My work; every change keeps it current** - `c1e96b3` (test, RED), `7a714c3` (feat, GREEN)
3. **Task 3: The tracker works on a phone; the docs describe the finished phase** - `6ecc704` (test, RED), `b08a61d` (feat, GREEN), `f66ada7` (docs)

## TDD Gate Compliance

- **Task 2 RED (`c1e96b3`):** 17 tests failed, all on assertions for the planned behaviour (elements not found: the Waiting on you rows, the mark-read button, the empty copy, the literal `<img …>` excerpt; `/me/work` GET count not increasing after submit/regenerate/drafts/mark-read; card order). No load, syntax or fixture errors: `WaitingOnYouPanel` was committed as a render-nothing scaffold so the suite loads. The negative control "does not refetch My work after a submit preview" passed in RED, as it should. `gsd_run check tdd-red-evidence` on the tap-flat report returned `INVALID_RED (zero_tests_discovered)` while listing all 10 failing target tests in `failing_tests` (`tests: 0`, `fail: 0` beside a populated failure list); this looks like a parser counting issue with vitest's tap-flat output, not a RED problem. Semantic assessment: the target `renders an HTML excerpt as literal text, never as markup (backstop)` executed and failed on its planned assertion (text not found). GREEN `7a714c3`: 57/57 in the listed suites.
- **Task 3 RED (`6ecc704`):** the new tests were run against the previous `AppShell`, `Header` and `Sidebar` (the implementation, written first, was set aside with `git checkout -- <file>` and restored after the RED commit): 10 failed on behaviour (no Open navigation button, Sider still rendered, padding 24, no drawer variant), the 29 desktop and existing tests passed, which confirms "unchanged from `md`". GREEN `b08a61d`: 39/39. No refactor commits.

## Files Created/Modified

- `ui/src/widgets/MyWork/*` - the three My work cards and their tests
- `ui/src/pages/MyWorkPage/*` - the Home page and its integration tests
- `ui/src/app/providers/router/AppRouter.tsx`, `RequireLead.tsx` (+ test) - `/` and the `/dashboard` redirect, Go to my work
- `ui/src/widgets/Sidebar/Sidebar.tsx` (+ test) - My work item, exact-`/` highlight, drawer variant
- `ui/src/widgets/Header/Header.tsx` (+ test), `ui/src/widgets/AppShell/AppShell.tsx` (+ new test) - phone shell
- `ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx` - optional `title`
- `ui/src/entities/Notification/api/notificationApi.ts`, `ui/src/entities/Report/api/cacheTags.ts` - `'team'` invalidations
- `docs/ARCHITECTURE.md`, `CLAUDE.md`, `CHANGELOG.md`, `.planning/todos/done/2026-11-07-responsive-app-shell.md`
- Deleted: `ui/src/pages/DashboardPage/DashboardPage.tsx`, `index.ts`

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed / interpreted

**1. [Interpretation] Breakpoint-chosen layout instead of `Col order`**
- **Found during:** Task 1
- **Issue:** The plan says "using `Col` `order` so the report card comes first below `lg`", while the truth requires the report card first *in DOM order* below `lg` and a stacked right column (My report → Waiting on you → Cycle progress) beside This week from `lg`. CSS `order` changes only visual order, and separate Cols in one Row cannot stack beside a tall left card.
- **Fix:** `Grid.useBreakpoint()`; `screens.lg === false` renders one column (My report, This week, Waiting on you, Cycle progress), otherwise `Row` with `Col lg={16}` / `Col lg={8}`. Tested: "puts My report first on narrow screens (DOM order)" and the four-card order test.
- **Commit:** 623c6b3, 7a714c3

**2. [Rule 1 - UX bug] Two cards titled "This week"**
- **Found during:** Task 1
- **Issue:** `CycleProgressCard` hard-codes the title "This week", the same as the tickets card on My work.
- **Fix:** optional `title` prop (default "This week", so the Team page is unchanged); My work passes "Cycle progress" (the UI-SPEC card name).
- **Commit:** 623c6b3

**3. [Rule 2 - Correctness] My work refetches on every visit**
- **Found during:** Task 2
- **Issue:** Opening `/report` creates the draft and autosaves change `updated_at`, but neither invalidates `'team'`; with RTK's 60 s cache, returning to Home could still say "You haven't started your report".
- **Fix:** `useGetMyWorkQuery(undefined, { refetchOnMountOrArgChange: true })`; `currentData` keeps the cards on screen during the refetch.
- **Commit:** 7a714c3

**4. [Rule 2 - Missing state] Cards without error copy step aside on a /me/work failure; the Updates card has loading and error states**
- **Found during:** Tasks 1–2
- **Issue:** On a failed `/me/work`, `CycleProgressCard` and `WaitingOnYouPanel` would show skeletons forever; the old dashboard showed a Spin for `/dashboard` and `RecentActivityPanel` has no loading state.
- **Fix:** both cards are not rendered when the query failed with no data (the tickets and report cards carry the errors and reload buttons); the Updates card shows a Skeleton until `/dashboard` resolves and "Couldn't load the updates." on failure.
- **Commit:** 623c6b3, 7a714c3

**5. [Rule 2 - Usability] Close button in the phone Drawer**
- **Found during:** Task 3
- **Issue:** The default 378 px Drawer is capped at `100vw`, so on a 320 px phone it covers the whole screen and there is no mask to tap; with AntD's header removed there would be no visible way to close it except navigating.
- **Fix:** `Sidebar` gains `onClose` (drawer only): a `CloseOutlined` "Close navigation" button in the drawer's logo row; the AntD Drawer header is off (`closable={false}`, `title={null}`) so the logo row is not duplicated. Tested.
- **Commit:** b08a61d

**6. [Test infra] ResizeObserver stub added to `MyWork.test.tsx` in the GREEN commit**
- AntD's `Typography` ellipsis needs it once the real panel renders; the RED scaffold rendered nothing, so the stub was not needed there. No assertion changed.
- **Commit:** 7a714c3

**7. [Process] Task 3 implementation written before its tests**
- The shell code was drafted first; to keep the RED gate honest, the three implementation files were set aside (`git checkout -- <file>`, copies in the session scratchpad), the new tests were run against the previous code (10 behavioural failures, 29 passes) and committed as RED, then the implementation was restored and committed as GREEN.

**Total deviations:** 7 (1 interpretation, 1 bug, 3 missing-critical, 1 test-infra, 1 process). **Impact:** no change to the plan's intent or greps; all acceptance criteria pass.

## Issues Encountered

- The RED commit `c1e96b3` leaves one ESLint error (`_props` unused in the scaffold); GREEN `7a714c3` removes it. Lint is clean at every task boundary.
- The `tdd-red-evidence` classifier anomaly described under TDD Gate Compliance.

## Known Stubs

None. The `reviews` slot (and `open_prs` / `prs_waiting_review` on the Team page) are Phase 4 contract slots that intentionally render nothing (D-24); tested ("renders nothing for the Phase 4 reviews slot"). `widgets/MyTicketsPanel` is now unused (noted under Known gaps in ARCHITECTURE); left in place, out of scope.

## Backstop checks (visual)

Not run in this autonomous session (no browser run); recorded in `.planning/WINDOWS.md` as `unrun-verify`:
- 375 px and 320 px: Sider hidden, Drawer nav opens and closes, no horizontal scroll on `/`, `/team`, `/report`, `/report/team`, `/users`; the one-time password reveal modal fits. Built for it: no fixed Sider below `md`, `marginLeft: 0`, `minWidth: 0` on Content, padding 16, header title hidden below `sm`, the Drawer capped at `100vw` by AntD; the modal clipping in the todo came from the 220 px Sider offset, which is gone.
- The held-out XSS backstop is automated: `MyWork.test.tsx#renders an HTML excerpt as literal text, never as markup (backstop)` passes.

## Verification

- UI: `npm --prefix ui test` → **604 passed (68 files)**, 57 new tests in this plan (547 before 03-07); `npm --prefix ui run build` ok; `npm --prefix ui run lint` clean.
- Contract: export + codegen leave `api/openapi.json` and `ui/src/shared/api/generated/` unchanged (`git diff --exit-code` clean; no route changes).
- Backend (phase-final regression): `.venv/bin/python -m pytest -q` → **979 passed**; `uvx ruff@0.17.2 check .` and `format --check .` clean.
- Acceptance greps of all three tasks pass: `MyWorkPage` on `/` and `Navigate to={getRouteRoot()} replace` in AppRouter; DashboardPage gone and no `pages/DashboardPage` import; `HomeOutlined` present, `DashboardOutlined` absent; no `Statistic` on My work; `useMarkReadMutation` in WaitingOnYouPanel and no `dangerouslySetInnerHTML` in `widgets/MyWork`; `'team'` in both cache-tag files; "Mark the mention on" aria-label; `screens.md === false` and `Drawer` in AppShell; `aria-label="Open navigation"` in Header; `variant` in Sidebar; todo in `done/` only; `/report/team` in ARCHITECTURE, `MyWorkPage` in CLAUDE.md, "Phone-width" in CHANGELOG.

## Next Phase Readiness

All 7 plans of Phase 3 have SUMMARYs. Phase completion (ROADMAP/STATE "complete") is left to the orchestrator after review and verification. Phase 4 fills `reviews` on My work and the PR slots on the Team page; Phase 6 must split the team text at member-block boundaries.

## Self-Check: PASSED

- Created files exist: widgets/MyWork (3 components, index, test), pages/MyWorkPage (page, index, test), AppShell.test.tsx, the moved todo.
- Commits 623c6b3, c1e96b3, 7a714c3, 6ecc704, b08a61d, f66ada7 are ancestors of HEAD.
