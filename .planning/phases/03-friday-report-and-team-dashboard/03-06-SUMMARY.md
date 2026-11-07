---
phase: 03-friday-report-and-team-dashboard
plan: 06
subsystem: ui
tags: [react, antd, rtk-query, fsd, team-dashboard]

requires:
  - phase: 03-05
    provides: GET /team/status and /specs/progress, generated useTeamStatusQuery / useSpecProgressQuery / useGetMyWorkQuery (tag `team`)
  - phase: 02
    provides: TakeButton (features/TakeTicket), TicketKey, UnassignedPanel row pattern, Cycle cache-tag enhancements
provides:
  - entities/Team slice (types, hooks, StuckTag, CycleProgressCard, progressFill)
  - shared/lib/formatTeamDay (pure day labels from server TEAM_TZ dates)
  - widgets/TeamView (PersonCard, TeamTicketRow, StuckPanel, SpecProgressPanel)
  - pages/TeamPage at /team, RoutePaths.team + getRouteTeam(), sidebar item Team (Users -> IdcardOutlined)
  - takeTicket / planCycle / closeCycle invalidate the 'team' tag
affects: [03-07 My work page (reuses CycleProgressCard, StuckTag, formatTeamDay, TeamTicketRow pattern), phase 4 (open_prs, prs_waiting_review slots)]

actuals:
  tokens: 13600
  tasks: 3
  commits: 5
plan_head_before: 7c630ef17e73b1cdad6e61a8ad0ec69a73e856f3
plan_head_after: 09e8d28110290e26d8dd6b1a645b35a70b1d66c3

tech-stack:
  added: []
  patterns:
    - "Take through a slot: the page passes renderTake only to the current user's PersonCard, so widgets never import features"
    - "A card that owns its own query (SpecProgressPanel) loads and fails on its own, beside the page's main query"
    - "progressFill(done, total) is the only place a bar's fill is computed; panels render 'X of Y' text only"

key-files:
  created:
    - ui/src/entities/Team/index.ts
    - ui/src/entities/Team/model/types.ts
    - ui/src/entities/Team/api/cacheTags.ts
    - ui/src/entities/Team/lib/progressFill.ts
    - ui/src/entities/Team/ui/StuckTag/StuckTag.tsx
    - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
    - ui/src/entities/Team/Team.test.tsx
    - ui/src/shared/lib/formatTeamDay.ts
    - ui/src/shared/lib/formatTeamDay.test.ts
    - ui/src/widgets/TeamView/PersonCard.tsx
    - ui/src/widgets/TeamView/TeamTicketRow.tsx
    - ui/src/widgets/TeamView/StuckPanel.tsx
    - ui/src/widgets/TeamView/SpecProgressPanel.tsx
    - ui/src/widgets/TeamView/TeamView.test.tsx
    - ui/src/pages/TeamPage/TeamPage.tsx
    - ui/src/pages/TeamPage/TeamPage.test.tsx
  modified:
    - ui/src/entities/Cycle/api/cacheTags.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - CHANGELOG.md

key-decisions:
  - "The Progress fill lives in entities/Team/lib/progressFill.ts (spread into Progress), so the two progress components contain no percentage token at all and can never render one as text"
  - "CycleProgressCard takes progress: CycleProgress | undefined and draws its own skeleton, so My work (03-07) gets the loading state for free"
  - "On a team-status failure the Specs card still renders (full width); on success Stuck (lg 14) and Specs (lg 10) sit side by side"
  - "TakeButton on my card gets onConflict={refetch} on top of the 'team' invalidation, so already_taken refreshes before the warning"
  - "RequireLead's default action still uses getRouteDashboard: this plan adds no root route helper change; 03-07 owns the / -> My work move"

patterns-established:
  - "Team ticket row: TicketKey · one-line title link with title attribute (flex 1 1 120px) · trailing slot, wrapping under on narrow cards"

requirements-completed: [DASH-01, DASH-03, DASH-04, DASH-05]

coverage:
  - id: D1
    description: "Team sidebar item and /team route; Users uses IdcardOutlined; Team, Report, Board, Cycles, Active order"
    requirement: DASH-01
    verification:
      - kind: unit
        ref: "ui/src/widgets/Sidebar/Sidebar.test.tsx (Team/Report top, highlight on /team, Users icon, order)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Person cards in server order with You, day-level last activity, non-empty groups without counts, no PR mentions"
    requirement: DASH-01
    verification:
      - kind: unit
        ref: "ui/src/pages/TeamPage/TeamPage.test.tsx (order, You, Active today/yesterday/Last active Tue, Nov 3/No activity yet, groups, PRs)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/lib/formatTeamDay.test.ts (8 cases)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Free tag (lime outlined), Suggested next, Take on my own card only, success and already_taken refetch the team"
    requirement: DASH-05
    verification:
      - kind: unit
        ref: "ui/src/widgets/TeamView/TeamView.test.tsx#PersonCard"
        status: pass
      - kind: integration
        ref: "ui/src/pages/TeamPage/TeamPage.test.tsx (offers Take only on my own Free card; takes ... refetches; already_taken)"
        status: pass
    human_judgment: false
  - id: D4
    description: "StuckTag on ticket rows only and the Stuck panel (server order, status, owners/Unassigned, quiet time, empty copy with N)"
    requirement: DASH-03
    verification:
      - kind: unit
        ref: "ui/src/entities/Team/Team.test.tsx#StuckTag; ui/src/widgets/TeamView/TeamView.test.tsx#StuckPanel"
        status: pass
    human_judgment: false
  - id: D5
    description: "Cycle progress card and Specs card ('X of Y', no percentages, board label links, All closed, empty, own error and skeleton); page layout and independent failure"
    requirement: DASH-04
    verification:
      - kind: unit
        ref: "ui/src/entities/Team/Team.test.tsx#CycleProgressCard; ui/src/widgets/TeamView/TeamView.test.tsx#SpecProgressPanel"
        status: pass
      - kind: integration
        ref: "ui/src/pages/TeamPage/TeamPage.test.tsx (spec failure keeps people; order This week -> people -> Stuck -> Specs; skeletons)"
        status: pass
    human_judgment: false
  - id: D6
    description: "Backstop: long Russian names at ~330px card width (1280px, 768px) and nine tall cards with 8+ in-progress tickets"
    requirement: DASH-01
    verification: []
    human_judgment: true
    rationale: "Visual layout checks with seeded data; jsdom cannot measure wrapping or scroll. Not run in this autonomous session (recorded in .planning/WINDOWS.md as unrun-verify)"

duration: 10min
completed: 2026-11-07
status: complete
---

# Phase 3 Plan 06: Team page Summary

**`/team` for everyone: a green "12 of 30 tickets done" week bar, one card per teammate in server name order with day-level last activity, In progress / In review / Blocked without counts, a lime Free tag with the suggested next ticket (Take on my own card only), `Stuck · N days` on ticket rows plus a Stuck panel, and a self-loading Specs card linking each `spec:*` label to the board filter.**

## Performance

- **Duration:** about 10 min
- **Started:** 2026-11-07T20:42:16Z
- **Completed:** 2026-11-07T20:53:00Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files modified:** 26

## Accomplishments

- `entities/Team`: generated team types renamed (`TeamStatus`, `TeamPerson`, `TeamTicket`, `StuckTicket`, `CycleProgress`, `SpecProgressRow`, `MyWork`, `MentionRow`, …), the three hooks behind one barrel, `StuckTag` (volcano outlined, `HourglassOutlined`, `aria-label="No status change for N days"`, tooltip, not focusable), the presentational `CycleProgressCard` (shared with My work in 03-07) and `progressFill`.
- `shared/lib/formatTeamDay(date, today)`: `today` / `yesterday` / `Tue, Nov 3` (`, 2025` only for another year), parsed by hand and formatted in UTC, rejecting malformed and impossible dates.
- `widgets/TeamView`: `PersonCard` (avatar, ellipsized name, `@username`, You, Free, activity line, non-empty groups, StuckTag on rows, Suggested next with a take slot or "Nothing unassigned in this cycle right now."), `TeamTicketRow`, `StuckPanel`, `SpecProgressPanel` (own query, skeleton, error with Reload specs, empty copy, open then closed rows, "All closed").
- `TeamPage`: title + `2026-W46 · Nov 9–13`, This week full width, person grid `xs 24 / md 12 / xxl 8`, Stuck `lg 14` + Specs `lg 10`; skeletons in every card on first load; "Couldn't load the team." with Reload team; the Specs card survives a team-status failure and vice versa.
- Route `/team` (`RoutePaths.team`, `getRouteTeam()`), sidebar **Team** above Report, Users now `IdcardOutlined`; `takeTicket`, `planCycle`, `closeCycle` invalidate `'team'`.
- CHANGELOG 0.9.0 "Team page (web UI)" bullet.

## Task Commits

1. **Task 1 (tracer): Team in the sidebar, one card per person** - `3ff1a2a` (feat). Tracer gate: `<verify>` re-ran green (tests, build, lint) before expansion.
2. **Task 2: Free + suggested next, Take on my card, stuck flags** - `d0f2126` (test, RED), `8fe2d55` (feat, GREEN)
3. **Task 3: Week and spec progress, independent card states** - `18ff535` (test, RED), `09e8d28` (feat, GREEN)

## Files Created/Modified

- `ui/src/entities/Team/*` - slice barrel, types, cache-tag module, `progressFill`, `StuckTag`, `CycleProgressCard`, tests
- `ui/src/shared/lib/formatTeamDay.ts` (+ test) - pure day labels
- `ui/src/widgets/TeamView/*` - PersonCard, TeamTicketRow, StuckPanel, SpecProgressPanel, tests
- `ui/src/pages/TeamPage/*` - the page and its integration tests
- `ui/src/entities/Cycle/api/cacheTags.ts` - `'team'` added to the take/plan/close invalidations
- `ui/src/shared/const/router.ts`, `ui/src/app/providers/router/AppRouter.tsx`, `ui/src/widgets/Sidebar/Sidebar.tsx` (+ test) - route and nav
- `CHANGELOG.md`

## Decisions Made

See `key-decisions` in the frontmatter. About the RequireLead hint from 03-03: this plan adds `getRouteTeam` only, not a root route helper change, so `RequireLead`'s default action stays on `getRouteDashboard` for 03-07, which owns the `/` → My work move.

## Deviations from Plan

### Auto-adjusted

**1. [Rule 3 - Blocking] Progress fill moved into `entities/Team/lib/progressFill.ts`**
- **Found during:** Task 3
- **Issue:** The acceptance grep `grep -nE "[0-9}] ?%|percent"` must print nothing for `CycleProgressCard.tsx` and `SpecProgressPanel.tsx`, but antd `Progress` needs its `percent` prop to draw a fill.
- **Fix:** `progressFill(done, total)` returns `{ percent }` (clamped, 0 for an empty total) and is spread into both bars. It is exported from `@/entities/Team` so 03-07 uses the same helper. The two comments that used the word "percentage" were reworded.
- **Commit:** 09e8d28

**2. [Rule 3] Sidebar test updated in Task 1**
- **Found during:** Task 1
- **Issue:** The existing test "Report at the top" broke as soon as Team was inserted above Report; `Sidebar.test.tsx` was listed only for Task 3.
- **Fix:** Task 1 rewrote that test (Team then Report at the top, Team highlighted on `/team`, Users with `IdcardOutlined`); Task 3 added the full order test.
- **Commit:** 3ff1a2a

**3. [Rule 2] `onConflict={refetch}` on my card's Take**
- Besides the `'team'` invalidation (which RTK also applies on a rejected mutation), the page refetches on `already_taken` before the warning shows, like `UnassignedPanel`.
- **Commit:** 8fe2d55

**4. [Interpretation] `idle` wording**
- The acceptance grep `grep -rni "idle" ui/src/widgets/TeamView ui/src/pages/TeamPage` also covers comments and tests, so the PersonCard comment says "a calm lime Free tag" and the test checks that the only tag on a free person's card is `Free` and that no inactivity wording appears.

**Total deviations:** 4 (2 blocking, 1 missing-critical, 1 interpretation). **Impact:** none on behaviour; all keep the plan's intent and greps.

## Issues Encountered

- The title meta and the This week card both show `2026-W46 · Nov 9–13` (as specified), so the Task 1 title test scopes its query to the heading row.

## Known Stubs

None. `open_prs` and `prs_waiting_review` are Phase 4 contract slots that intentionally render nothing (D-24); tested ("never mentions PRs before Phase 4").

## Backstop checks (visual)

Not run in this autonomous session. Both are recorded in `.planning/WINDOWS.md` as `unrun-verify`:
- Long Russian names and long usernames on person cards at ~330 px card width, at 1280 px and 768 px. Built for it: the name and `@username` ellipsize (`minWidth: 0`, `title` attribute) and the header `Flex wrap` with a 160 px basis drops the activity line under the name.
- Nine cards with one person holding 8+ in-progress tickets. Built for it: cards have no max height and no inner scroll; ticket titles are one-line ellipsis, trailing items wrap under the title.

## Verification

- UI: `npm --prefix ui test` → **547 passed (65 files)**, 43 new tests in this plan; `npm --prefix ui run build` ok; `npm --prefix ui run lint` clean.
- Backend (untouched by this plan): `.venv/bin/python -m pytest -q` → **979 passed**.
- `git diff --exit-code -- ui/src/shared/api/generated/` clean (no route or schema changes, no codegen needed).
- Acceptance greps of all three tasks pass: hooks in barrel and page; `formatTeamDay` exported without `getTimezoneOffset` / `toLocaleDateString()`; `team: '/team'`; `IdcardOutlined`; no `.sort(` in TeamPage or TeamView; `color="volcano"` and `color="lime"`; `renderTake` in PersonCard and TeamPage and no `@/features/` in PersonCard; `'team'` in the Cycle cache tags; no "idle"; `showInfo={false}` in both progress components; no `trailColor` / `width=` / percent tokens there; `useSpecProgressQuery` in SpecProgressPanel; "Team page" in CHANGELOG.

## Next Phase Readiness

Ready for 03-07 (My work): `CycleProgressCard`, `StuckTag`, `formatTeamDay`, `progressFill` and `useGetMyWorkQuery` are exported from `@/entities/Team` / `@/shared/lib`.

## Self-Check: PASSED

- Created files exist: entities/Team (index, types, cacheTags, progressFill, StuckTag, CycleProgressCard, Team.test), formatTeamDay (+test), TeamView (4 components + test), TeamPage (+test).
- Commits 3ff1a2a, d0f2126, 8fe2d55, 18ff535, 09e8d28 are ancestors of HEAD.
