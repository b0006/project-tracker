---
phase: 04-github-automation-and-background-worker
plan: 17
subsystem: ui
tags: [ui, github, team-page, my-work, pr-row, dash-01, dash-03, d-26]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-09: generated TeamPr on TeamPerson.open_prs, TeamStatusResponse.prs_waiting_review, MyWorkResponse.reviews and UserResponse.github_login; 04-13/04-15: entities/GitHub barrel (PrStateTag, ReviewTag, CiTag, PrBadge, safeGithubUrl, types)"
provides:
  - "entities/GitHub `PrRow({pr, leading?, keySlot?, trailing?, first?})`: one PR row (safe GitHub title link in a new tab, `repo_name#number` with the full `owner/name#n` in title, caller key slot, author, trailing slot)"
  - "entities/Ticket `TicketKeyLinks({keys})`: one linked TicketKey per ticket key (the PrRow key slot for Team and My work)"
  - "PersonCard Open PRs group after Blocked, only when non-empty, server order, compact Open/Draft, Changes requested / CI failing only"
  - "widgets/TeamView `WaitingForReviewPanel({items})` under Stuck on the Team page"
  - "widgets/MyWork `ReviewsRequestedPanel({items?, hasHandle, today?})` under Waiting on you on My work"
affects: [04-verify, team-page, my-work]

actuals:
  tokens: 11600
  tasks: 3
  commits: 6
plan_head_before: f6699426416e4216bd3c7ddc454a10d0a4f70d08
plan_head_after: 12db8cf35b75ee09741429421090ffd9bc72c399

tech-stack:
  added: []
  patterns:
    - "Entity rows take caller-rendered slots (keySlot / leading / trailing) so entities/GitHub never imports entities/Team, entities/Ticket or the router"
    - "Server-computed ages only: waiting_days and requested_on render as words, the browser does no date math"
    - "PR list lengths gate rendering (`=== 0`, `> 0`) and are never shown as numbers"

key-files:
  created:
    - ui/src/entities/GitHub/ui/PrRow.tsx
    - ui/src/entities/Ticket/ui/TicketKey/TicketKeyLinks.tsx
    - ui/src/widgets/TeamView/WaitingForReviewPanel.tsx
    - ui/src/widgets/MyWork/ReviewsRequestedPanel.tsx
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/GitHub/GitHub.test.tsx
    - ui/src/entities/Ticket/index.ts
    - ui/src/entities/Ticket/ui/TicketKey/index.ts
    - ui/src/widgets/TeamView/PersonCard.tsx
    - ui/src/widgets/TeamView/TeamView.test.tsx
    - ui/src/widgets/TeamView/index.ts
    - ui/src/pages/TeamPage/TeamPage.tsx
    - ui/src/pages/TeamPage/TeamPage.test.tsx
    - ui/src/widgets/MyWork/MyWork.test.tsx
    - ui/src/widgets/MyWork/index.ts
    - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
    - ui/src/pages/MyWorkPage/MyWorkPage.tsx
    - ui/src/pages/MyWorkPage/MyWorkPage.test.tsx

key-decisions:
  - "PrRow gained an optional `leading` slot (beyond the plan's keySlot/trailing) so the person card can put the compact PrStateTag before the title, as the UI-SPEC Open PR row orders it"
  - "PrRow always shows repo#number and the author, on person cards too: an open PR on someone's ticket may be by someone else, and the plan's PrRow behaviour lists both"
  - "The linked-ticket key slot lives in entities/Ticket as TicketKeyLinks (one copy for widgets/TeamView and widgets/MyWork, which cannot import each other); each key links to /tickets/UL-n"
  - "The PR title link's title attribute is `{title} (opens GitHub in a new tab)` (UI-SPEC accessibility note 9, same as the Development panel); the full title is still in it"
  - "A missing PR title falls back to `PR #n`; a non-github.com URL renders the title as plain text (safeGithubUrl)"
  - "waiting_days <= 0 reads `Waiting since today`; a null waiting_days or requested_on renders no age (the server sets them only on their own list)"
  - "A loaded /me/work without `reviews` renders the empty card (not a skeleton); while /me/work loads the card shows a skeleton like Waiting on you; on failure it is not rendered"
  - "The Team page skeleton adds a Waiting for review skeleton card under Stuck so the layout does not jump when the status lands"

requirements-completed: []

duration: 14min
completed: 2026-11-08
---

# Phase 4 Plan 17: PR rows on the Team page and My work Summary

**`PrRow` in `entities/GitHub` (safe GitHub link, `project-tracker#12`, key slot, author) now feeds three surfaces: the Open PRs group on each person card, a Waiting for review card under Stuck with the server's waiting age, and a Reviews requested card on My work whose empty line explains a missing GitHub handle. None of them shows a PR count.**

## Performance

- **Duration:** ~14 min
- **Started:** 2026-11-08T05:55:52Z
- **Completed:** 2026-11-08T06:10Z
- **Tasks:** 3 (all TDD: RED commit, then GREEN)
- **Files modified:** 18 (4 created, 14 modified, 1 deleted, a helper moved within the plan)

## Accomplishments

- **Task 1 (tracer):** `PrRow` follows the Phase 3 row pattern (`Flex align="center" gap={8} wrap`, `8px 0` padding, `colorBorderSecondary` top border, title `flex: '1 1 120px'`, one-line ellipsis with the full title in `title`). Mapped authors show `UserAvatar` (16) and their name. Unmapped ones show `@login` with the "Not mapped to a teammate yet" tooltip. `PersonCard` renders **Open PRs** after Blocked only when `open_prs` is non-empty, in server order, with compact `Open`/`Draft`, one linked `TicketKey` per ticket key, and only `Changes requested` / `CI failing`.
- **Task 2:** `WaitingForReviewPanel` has the card title **Waiting for review**, the 12px subtitle "Ready pull requests that nobody has approved yet. Oldest first.", `PrRow` rows with `Waiting since today` / `Waiting 1 day` / `Waiting {plural(d,'day')}` taken from `waiting_days`, and the empty line "No pull requests are waiting for review." `TeamPage` puts it under Stuck in the same `Col lg={14}`, stacked below `lg`. It uses the team status call's skeleton and error.
- **Task 3:** `ReviewsRequestedPanel` shows `requested {formatTeamDay(day)}` rows and a skeleton while loading. When empty it shows "No reviews requested from you." if the user has a handle, otherwise "Review requests show up here once your lead adds your GitHub handle." `MyWorkPage` renders it under Waiting on you in both layouts, reading `hasHandle` from `selectUser().github_login`, and drops it when `/me/work` fails.

## Task Commits

1. **Task 1: A teammate's card lists the PRs on their work.** RED `b32e023`, GREEN `87dbb9f`. The tracer gate re-ran `<verify>` after GREEN (47/47) before expanding.
2. **Task 2: Waiting for review on the Team page.** RED `a53003a`, GREEN `a8018cd`.
3. **Task 3: Reviews requested on My work.** RED `e2f90a4`, GREEN `12db8cf`.

## Verification

- `npm --prefix ui test`: **75 files / 763 tests passed** (with `--testTimeout=20000`, see Deferred Issues). With the default 5 s timeout, two existing tests in files this plan does not touch timed out while the machine's load average was about 50. Both pass in isolation in about 1.9 s.
- `npm --prefix ui run build`: green (no `error TS`). `npm --prefix ui run lint`: clean.
- `cd api && .venv/bin/python -m pytest -q`: **1861 passed** (backend untouched).
- Acceptance greps:
  - `PrRow` is found in PersonCard and the barrel.
  - `from '@/entities/Team'` in `entities/GitHub` prints nothing.
  - `dangerouslySetInnerHTML|<img` in PrRow prints nothing.
  - `WaitingForReviewPanel` is found in TeamPage and the TeamView barrel, and both empty copies are in their files.
  - The `.length` grep with the `> 0 / === 0 / !== 0` filter prints nothing.
- T-04-55 is covered by markup-title tests in PrRow, WaitingForReviewPanel and ReviewsRequestedPanel (no `<img>` in the DOM, literal text shown), and a test that a non-GitHub URL is not linked. Links use `safeGithubUrl` with `target="_blank" rel="noopener noreferrer"`. T-04-SC: no package was added and `package-lock.json` is unchanged.
- DASH-01 prohibition is covered by tests: no digits in the person header next to the name, no `N PRs`, `PRs merged` or `review time` text on the Team page, and the Reviews requested card head is exactly its title.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Phase 3 page tests asserted the Phase 4 slots stay empty**
- **Found during:** Tasks 2 and 3
- **Issue:** `TeamPage.test.tsx` "never mentions PRs before Phase 4" and `MyWorkPage.test.tsx` "renders nothing for the Phase 4 reviews slot" (which used a malformed `reviews` row), plus the narrow-screen card order test, contradicted the planned cards.
- **Fix:** I replaced them with Phase 4 assertions:
  - the card sits under Stuck and before Specs, and the page has no per-person PR counts
  - Reviews requested renders real rows and sits between Waiting on you and Cycle progress
  - each of the two empty lines follows `github_login`
  - the card steps aside on failure
  - the Team skeleton includes Waiting for review

  `renderPage` in the My work test takes optional user overrides.
- **Files modified:** `ui/src/pages/TeamPage/TeamPage.test.tsx`, `ui/src/pages/MyWorkPage/MyWorkPage.test.tsx` (not in `files_modified`)
- **Commits:** `a53003a`, `e2f90a4`

**2. [Rule 3 - Blocking] One shared key-slot component across two widgets**
- **Found during:** Task 3
- **Issue:** `widgets/MyWork` needed the same linked-key slot that Task 1 put in `widgets/TeamView/PrTicketKeys.tsx`, and widgets cannot import each other.
- **Fix:** I moved it to `entities/Ticket/ui/TicketKey/TicketKeyLinks.tsx`, exported it through the `entities/Ticket` barrel, and deleted `widgets/TeamView/PrTicketKeys.tsx` (an intentional deletion). `entities/GitHub` stays independent of tickets and the router.
- **Commit:** `12db8cf`

**3. [Rule 2 - Missing] `leading` slot on PrRow**
- **Found during:** Task 1
- **Issue:** The UI-SPEC Open PR row puts the compact state tag before the title, and the planned props had no slot for it.
- **Fix:** I added the optional `leading?: ReactNode` prop.
- **Commit:** `87dbb9f`

Also outside the file list: a one-line doc comment fix in `WaitingOnYouPanel.tsx`, which no longer says reviews are an unrendered slot.

## Deferred Issues

- Under heavy machine load (load average about 50), `MyBacklogPage.test.tsx` and `TicketListView.test.tsx` "a failed refetch of the same query keeps its rows (WR-R2-04) > rows and the selection stay…" exceed vitest's default 5 s timeout in the full run. They take about 1.9 s in isolation, and the full suite passes with `--testTimeout=20000`. This plan does not touch those files. CI runners are not under this load. Logged in `deferred-items.md`.

## Backstops (checked by hand at verify time)

- Long text at 320 px: a 200-character PR title and a 120-character branch name ellipsize on one line in the Development panel, a person card and Waiting for review. The automated tests assert `nowrap`, `ellipsis` and `title` on PrRow titles.
- Markup title `<img src=x onerror=alert(1)>` renders as literal text in the Development panel (04-13), PrRow (this plan) and the badge tooltip (04-15). All three have automated tests.

## Backend gaps

None. The UI uses only fields 04-09 already generated.

## Known Stubs

None.

## Next Phase Readiness

The Team page and My work now show every D-26 PR surface. DASH-01 and DASH-03 (PR parts) are ready for the phase verifier. The multi-plan requirement checkboxes are left for the orchestrator at phase close.

## Self-Check: PASSED

- FOUND: ui/src/entities/GitHub/ui/PrRow.tsx, ui/src/widgets/TeamView/WaitingForReviewPanel.tsx, ui/src/widgets/MyWork/ReviewsRequestedPanel.tsx, ui/src/entities/Ticket/ui/TicketKey/TicketKeyLinks.tsx
- FOUND commits: b32e023, 87dbb9f, a53003a, a8018cd, e2f90a4, 12db8cf
