---
phase: 04-github-automation-and-background-worker
plan: 19
subsystem: ui
tags: [github, worker, status, polling, sidebar, routing, d-07, d-23, d-24, gh-06, plat-06, u23, u24]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-18: GET /github/status + generated useGetGithubStatusQuery / GithubStatusResponse; 04-13..04-17: entities/GitHub barrel, api/cacheTags.ts, rtkApi tag GitHubStatus"
provides:
  - "shared/lib/formatAge: pure seconds → '4 s ago' / '3 min ago' / '2 h ago' / '3 days ago'"
  - "widgets/GitHubStatus StatusCard: worker, webhook, token, sweep, queue and unmapped lines; polls every 15 s while mounted and focused"
  - "pages/GitHubPage: Title 'GitHub' + org meta, Row gutter [16,16] with Status at Col xs=24 lg=12"
  - "RoutePaths.github = '/github', getRouteGitHub(); RequireLead-wrapped /github route with the GitHub 403 copy and 'Go to My work'"
  - "Sidebar: lead-only GitHub item (GithubOutlined) after Users"
  - "entities/GitHub exports useGetGithubStatusQuery and GithubStatusResponse; getGithubStatus provides GitHubStatus"
affects: [04-21, 04-23, architecture-doc, claude-md]

actuals:
  tokens: 8300
  tasks: 2
  commits: 4
plan_head_before: 75332e8bcf113287a453e0e3a188e17dba1af885
plan_head_after: 93f3620a6afc499aa1ded94573fc1f3d6cabf532

tech-stack:
  added: []
  patterns:
    - "Status line = icon component (aria-hidden, token color) + words; only the worker line sits in an aria-live=polite wrapper"
    - "Polling scoped to one widget: the page subscribes without options for the org meta, the card subscribes with { pollingInterval: 15000, skipPollingIfUnfocused: true }; RTK runs one poll for the shared cache entry"
    - "Route test through the real AppRouter with AppShell mocked to <Outlet /> and the Home page stubbed, so the RequireLead copy is asserted where it is declared"
    - "Spy on a generated hook by vi.mock(barrel, importOriginal) wrapping it in vi.fn(actual) to assert subscription options without faking timers"

key-files:
  created:
    - ui/src/shared/lib/formatAge.ts
    - ui/src/shared/lib/formatAge.test.ts
    - ui/src/widgets/GitHubStatus/StatusCard.tsx
    - ui/src/widgets/GitHubStatus/index.ts
    - ui/src/pages/GitHubPage/GitHubPage.tsx
    - ui/src/pages/GitHubPage/index.ts
    - ui/src/pages/GitHubPage/GitHubPage.test.tsx
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/GitHub/api/cacheTags.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx

key-decisions:
  - "formatAge: a negative age reads '0 s ago' (the server already clamps a future heartbeat to 0); NaN / ±Infinity read 'a while ago'; every unit rounds down, so 60 s is '1 min ago' and still healthy (<= 60 s)"
  - "The Status card shows its error Alert whenever the latest status request failed, even if older data is cached: a failed 15 s poll must not leave a frozen 'last seen 4 s ago' on screen"
  - "Webhook line shows the delivery's event only, '(pull_request)', as the UI-SPEC example does; the action is not appended"
  - "Line icons (no color rule in the spec for these rows): webhook on with a delivery ApiOutlined success, on without deliveries ApiOutlined secondary, off DisconnectOutlined error; token KeyOutlined success/secondary; sweep ScheduleOutlined success/secondary; queue ClockCircleOutlined, error color only when failed > 0; unmapped UserSwitchOutlined secondary"
  - "worker.last_tick_ok is not shown: the UI-SPEC has no copy for it; health is the age alone (U24)"

patterns-established:
  - "Lead-only page = RoutePaths entry + getRoute…() + RequireLead with its own subTitle/action + the sidebar item in the isLead spread after Users"

requirements-completed: []

duration: 6min
completed: 2026-11-08
---

# Phase 4 Plan 19: Lead-only GitHub page with the live Status card Summary

**A lead-only `/github` page, reached from the sidebar's GitHub item after Users. Its Status card polls `GET /github/status` every 15 s while the page is open and the tab has focus, and shows whether the worker is healthy, stale or not running (using the server's age). It also shows whether the webhook, token and missed-delivery sweep are configured, plus the queue and unmapped-account lines. Members who open `/github` get the 403 "Leads only" Result with the GitHub copy and a button back to My work.**

## Performance

- **Duration:** about 6 min of wall time (the clock started after the context reads)
- **Completed:** 2026-11-08T06:35Z
- **Tasks:** 2 (both TDD, RED then GREEN)
- **Files:** 13 (7 created, 6 modified)

## Accomplishments

- `formatAge(seconds)`: 0 → `0 s ago`, 59 → `59 s ago`, 60 → `1 min ago`, 3599 → `59 min ago`, 3600 → `1 h ago`, 86400 → `1 day ago`, 3 days → `3 days ago`. Negative and non-finite input returns a safe value and never throws.
- The Status card uses the UI-SPEC copy word for word:
  - Worker line: healthy up to 60 s with CheckCircleOutlined in `colorSuccess`, stale after that with WarningOutlined in `colorWarning`, and not running when there is no heartbeat, with DisconnectOutlined in `colorError`. The line sits in an `aria-live="polite"` wrapper and its icons are `aria-hidden`.
  - The three webhook lines, the token set / not set lines and the sweep on / off lines (D-23, D-24).
  - Queue line: `Queue: empty.` or `Queue: {n} waiting, {plural failed}`.
  - Unmapped line: shown only when the count is above 0, with a **Map them on Users** link.
  - Loading and errors: a Skeleton on first load, and the card's own error Alert with **Reload GitHub status**.
- Polling is `pollingInterval: 15000` with `skipPollingIfUnfocused: true`, and only in `StatusCard`. No other page gains polling.
- The `/github` route is wrapped in RequireLead with the UI-SPEC subTitle and **Go to My work** (primary, to `/`). The sidebar shows the GitHub item to leads only, right after Users, highlighted by prefix match, with the same list in the phone drawer.
- `getGithubStatus` provides the `GitHubStatus` tag, so 04-21 can invalidate it after a resync or a mapping.

## Task Commits

1. **Task 1: the GitHub page tells the lead whether the worker is alive and the webhook is on** (tracer)
   - RED `9e013c7` (test)
   - GREEN `262f710` (feat)
   - Tracer gate: the automated verify passed on re-run (end-of-phase mode), so the plan moved on to Task 2.
2. **Task 2: a lead reaches the GitHub page from the sidebar, and members are politely kept out**
   - RED `5ac38ff` (test)
   - GREEN `93f3620` (feat)

## Verification

- `npm --prefix ui test`: **77 files, 800 tests passed**
- `npm --prefix ui run build`: passed, no `error TS`
- `npm --prefix ui run lint`: clean
- `cd api && .venv/bin/python -m pytest -q`: **1928 passed** (the backend was not touched)
- Acceptance greps: `pollingInterval: 15000` and `aria-live="polite"` are in StatusCard.tsx. `export const formatAge` is in formatAge.ts. `getRouteGitHub` is in router.ts, AppRouter.tsx and Sidebar.tsx. The 403 subTitle is in AppRouter.tsx. `GitHubStatus` is in cacheTags.ts.
- No package was added and `package-lock.json` is unchanged (T-04-SC).

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- `formatAge` has a defined answer for negative and non-finite input.
- The card shows the error whenever the latest poll failed, even if older data is cached.
- The webhook line shows the event only, as in the UI-SPEC example.
- Icon and color choices for the rows the UI-SPEC does not color.
- `last_tick_ok` is not shown.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] Error Alert shown even when stale data is cached**
- **Found during:** Task 1
- **Issue:** RTK Query keeps the last data when a later poll fails. The card would then keep showing "last seen 4 s ago" while the API is unreachable.
- **Fix:** the card renders the error Alert whenever `isError` is true, whether or not data is cached.
- **Files:** `ui/src/widgets/GitHubStatus/StatusCard.tsx`
- **Commit:** `262f710`

### Notes (not deviations)

- **Route test reaches into `app`:** `GitHubPage.test.tsx` imports `@/app/providers/router/AppRouter` for the member-403 case, which the plan places in this file. It is a test-only import against the FSD direction, and the only way to assert the route copy where it is declared. AppShell and MyWorkPage are mocked.
- **One `pollingInterval` outside GitHubStatus:** `widgets/NotificationBell/NotificationBell.tsx` already polls every 30 s (an earlier phase). The acceptance grep `grep -rn "pollingInterval" ui/src --include=*.tsx | grep -v GitHubStatus | grep -v test` therefore prints that one line. This plan added no other polling.

## Known Stubs

None. The Resync column and the full-width Scheduled jobs and Recent deliveries rows are left for 04-21 by design; the page comment says so.

## Threat Flags

None. The page adds no new endpoint or trust-boundary surface: it reads the lead-only `GET /github/status` from 04-18. T-04-36 is mitigated: polling runs only on this lead page and only while the tab has focus.

## Backstop (verify time)

The plan's backstop is checked by hand at verify time: on a local stack, stopping the worker container should turn the worker line stale after about 60 s, and "not running" once the heartbeat file is gone, on the 15 s poll. It was not run here, since this is a UI-only run with no stack up.

## Self-Check: PASSED

- All 13 files above exist.
- Commits 9e013c7, 262f710, 5ac38ff and 93f3620 are ancestors of HEAD.
