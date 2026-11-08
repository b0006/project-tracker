---
phase: 04-github-automation-and-background-worker
plan: 23
subsystem: ui
tags: [github, users, unmapped, mapping, d-21, gh-07, u20, u21, u22]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-18: GET /github/unmapped, POST /github/unmapped/{id}/map {user_id}, POST /github/unmapped/{id}/dismiss and their generated hooks; 04-21: GitHubUnmapped in rtkApi.tagTypes, entities/GitHub cacheTags; 04-22: Users page GitHub column, githubProfileUrl, error copy for unmapped_account_not_found and github_login_taken"
provides:
  - "widgets/UnmappedAccountsPanel: the Unmapped GitHub accounts card above the users table, only with rows; load-error Alert with Reload unmapped accounts"
  - "features/MapGitHubAccount: MapToButtons, MapToSelect, DismissAccountButton, with the shared replace-handle confirm"
  - "entities/GitHub: useListUnmappedAccountsQuery, useMapUnmappedAccountMutation, useDismissUnmappedAccountMutation and the UnmappedAccountRow / UnmappedSuggestion types in the barrel; GitHubUnmapped provided and invalidated"
  - "entities/User: createUser and patchUser also refetch GitHubUnmapped and GitHubStatus (04-22 handoff)"
affects: [04-24, architecture-doc, claude-md]

actuals:
  tokens: 10400
  tasks: 2
  commits: 4
plan_head_before: 9b66a8775f0737520f3820be739892f3869548e5
plan_head_after: 1e5ee7898f69d3eaaa103621196fa6cc31be9320

tech-stack:
  added: []
  patterns:
    - "Per-row in-flight state lives in the row; each control reports its request through onBusyChange, so only that row's controls disable"
    - "A Select that acts on change remounts (key bump) after each choice, so it shows its placeholder again without a controlled null value"
    - "Cache tags a user save must refresh across entities are listed once on the user mutation (entities/User cacheTags); the GitHub entity never re-enhances patchUser, so the two enhanceEndpoints calls cannot override each other"

key-files:
  created:
    - ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx
    - ui/src/widgets/UnmappedAccountsPanel/index.ts
    - ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.test.tsx
    - ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx
    - ui/src/features/MapGitHubAccount/index.ts
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/GitHub/api/cacheTags.ts
    - ui/src/entities/User/api/cacheTags.ts
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/pages/UsersPage/UsersPage.test.tsx

key-decisions:
  - "A saved handle can bind an unmapped account on the server, so createUser and patchUser now also invalidate GitHubUnmapped and GitHubStatus (in entities/User cacheTags, where those mutations are already enhanced)"
  - "Map and dismiss invalidate their tags on failure too: unmapped_account_not_found means the cached row is stale, so the refetch removes it"
  - "last seen {day} uses the browser's local day for both the timestamp and today (formatTeamDay over en-CA dates); the unmapped endpoint carries no TEAM_TZ today"
  - "The load-error Alert shows only when the list never loaded; a failed refetch keeps the last rows (the Users page pattern)"
  - "Someone else… lists active teammates sorted by name, leaving out anyone whose handle already equals this login (case-insensitive); a same-login target maps without the confirm"
  - "The clicked Map to button shows loading and stays enabled-looking while the rest of the row disables; the Select shows loading while its own request runs"

patterns-established:
  - "Unmapped rows are a plain ul/li list (one listitem per account), like the other GitHub rows that avoid the deprecated AntD List"

requirements-completed: [GH-07]

duration: 8min
completed: 2026-11-08
---

# Phase 4 Plan 23: Unmapped GitHub accounts on the Users page Summary

**The Users page now shows an Unmapped GitHub accounts card above the table whenever GitHub accounts moved tickets without matching a teammate. Each row shows the login's initials, a guarded `@login` profile link and `last seen {day} · {sample_ref}`. It offers up to three one-click Map to {Name} buttons (or "No likely match."), a searchable Someone else… select of active teammates, and a Dismiss account text button. Mapping a teammate who already has a different handle asks first: "Replace {Name}'s GitHub handle?" with Replace handle / Keep @old-login. Only the row with a running request disables. Saving a handle anywhere on the page now refetches the card and the GitHub status too.**

## Performance

- **Duration:** about 8 min (07:33Z to 07:41Z)
- **Tasks:** 2 (both TDD, RED then GREEN; Task 1 is the tracer)
- **Files:** 10 (5 created, 5 modified)

## Accomplishments

- **Cache tags** (`entities/GitHub/api/cacheTags.ts`):
  - `listUnmappedAccounts` provides `GitHubUnmapped`.
  - `mapUnmappedAccount` invalidates `GitHubUnmapped`, `users` and `GitHubStatus`.
  - `dismissUnmappedAccount` invalidates `GitHubUnmapped` and `GitHubStatus`.
  - The three hooks and the two row types are exported from the GitHub barrel.
- **Handle save refetch (04-22 handoff):** `createUser` and `patchUser` also invalidate `GitHubUnmapped` and `GitHubStatus`. When a saved handle matches an unmapped account, the server binds it and deletes the row, and now the card and the status count refetch with it.
- **UnmappedAccountsPanel** (`widgets/`):
  - Card **Unmapped GitHub accounts** with the UI-SPEC helper. It renders nothing while loading and nothing with zero rows.
  - Rows come in server order. Each has a `UserAvatar` with the login's initials (no `<img>`), and the `@login` link (`target=_blank`, `rel=noopener noreferrer`) only through `githubProfileUrl`. A login that fails GitHub's rule is plain text.
  - The meta line is `last seen {today|yesterday|Tue, Nov 3} · {sample_ref}`, with the ref left out when null.
  - Below `md` the actions stack under the login line, and the Select is full width.
  - A first load that fails shows the error Alert **Couldn't load unmapped GitHub accounts.** with **Reload unmapped accounts**.
- **MapGitHubAccount** (`features/`):
  - `MapToButtons`: up to 3 `UserSwitchOutlined` buttons, `aria-label="Map @login to {Name}"`. They are small on desktop and 32px below `md`.
  - `MapToSelect`: **Someone else…** placeholder, `showSearch` with `optionFilterProp="label"`, active teammates only. It maps on change and resets after each choice.
  - `DismissAccountButton`: text button with `StopOutlined`, `aria-label="Dismiss @login"`, no confirm.
  - The replace-handle confirm goes through `App.useApp().modal.confirm`. **Keep @old-login** sends nothing. **Replace handle** stays loading until the server answers.
  - Toasts: `@login is now mapped to {Name}. Their next GitHub activity is credited to them.` and `Dismissed @login. Its activity keeps moving tickets, credited to GitHub.` Errors go through `errorMessage(getErrorCode(e))`.
  - A ref guard stops double clicks. Each row keeps its own busy state, so the other rows stay usable.

## Task Commits

1. **Task 1: the lead sees unknown GitHub accounts on the Users page and maps one in one click** (tracer)
   - RED `3deb04b` (test)
   - GREEN `d8cb9a7` (feat)
   - Tracer gate: the automated verify (vitest paths, build, lint) passed again in end-of-phase mode, so the plan moved on to Task 2.
2. **Task 2: the lead can pick someone else, dismiss an account, and never overwrites a handle by accident**
   - RED `9ae90ac` (test; 9 of 19 failed, as expected)
   - GREEN `1e5ee78` (feat)

## Verification

- `npm --prefix ui test`: **79 files, 895 tests passed** (874 after 04-22, +21)
- `npm --prefix ui run build`: passed, no `error TS`
- `npm --prefix ui run lint`: clean
- `cd api && .venv/bin/python -m pytest -q`: **1938 passed, 3 deselected** (backend not touched)
- Acceptance greps:
  - PASS: `UnmappedAccountsPanel` is rendered in `UsersPage.tsx` (line 169).
  - PASS: `GitHubUnmapped` is provided and invalidated in `cacheTags.ts`.
  - PASS: the `<img` / `dangerouslySetInnerHTML` grep over the widget and the feature prints nothing.
  - PASS: `MapToSelect` and `DismissAccountButton` are in `MapGitHubAccount.tsx`, and the `Modal.confirm` grep prints nothing.
  - PASS: `Reload unmapped accounts` is in `UnmappedAccountsPanel.tsx`.
- The panel tests use a real RTK store with a routed `fetch` mock, so they check the actual refetches:
  - a map refetches the list, `/users` and `/github/status`
  - a dismiss refetches the list and the status, not `/users`
  - a `patchUser` refetches the list and the status
- No package was added (T-04-SC). No GitHub call was made.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] A handle save refetches the unmapped list and the GitHub status**
- **Found during:** Task 1 (04-22 handoff)
- **Issue:** `patchUser` / `createUser` invalidated only `users` (and `auth`). A handle that binds an unmapped account left a stale row in the card and a stale unmapped count.
- **Fix:** `entities/User/api/cacheTags.ts` adds `GitHubUnmapped` and `GitHubStatus` to both mutations. This file was not in `files_modified`. It is the one place those mutations are enhanced, and a second `enhanceEndpoints` for `patchUser` in the GitHub entity would override it depending on import order. A panel test sends the real `patchUser` and checks both refetches.
- **Files:** `ui/src/entities/User/api/cacheTags.ts`
- **Commit:** `d8cb9a7`

**2. [Rule 3 - Blocking] The Users page test mocks the new hooks**
- **Found during:** Task 1 and Task 2 GREEN
- **Issue:** `UsersPage.test.tsx` renders without an RTK store, so the panel's real list and mutation hooks could not run there.
- **Fix:** the test mocks `useListUnmappedAccountsQuery`, `useMapUnmappedAccountMutation` and `useDismissUnmappedAccountMutation` (with an `{ isLoading }` result). It also gains two tests: no card with zero rows, and the card above the table with rows.
- **Files:** `ui/src/pages/UsersPage/UsersPage.test.tsx`
- **Commits:** `d8cb9a7`, `1e5ee78`

**3. [Rule 1 - Lint] The handle-save test dispatches the mutation through the store**
- **Found during:** Task 1 GREEN
- **Issue:** assigning a hook's trigger to a module variable during render failed `react-hooks/globals`.
- **Fix:** the test dispatches `trackerApi.endpoints.patchUser.initiate(...)` on the store.
- **Files:** `UnmappedAccountsPanel.test.tsx`
- **Commit:** `d8cb9a7`

**Total deviations:** 3 auto-fixed (1 correctness, 1 blocking, 1 lint). **Impact:** none on copy or behavior. One file outside `files_modified` was touched to close the 04-22 handoff.

## Issues Encountered

None. Both suites passed on the first full run under load.

## Known Stubs

None. Every control reads live data from its generated endpoint.

## Next Phase Readiness

The UI side of GH-07 is done: unmapped accounts are listed with suggestions, can be mapped in one click or to someone else, or dismissed, and replacing an existing handle asks first. GH-07 is listed in `requirements-completed` for this plan. Per the run notes the orchestrator ticks it in REQUIREMENTS.md when the phase closes. Next is 04-24.

## Self-Check: PASSED

- FOUND: ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx, index.ts, UnmappedAccountsPanel.test.tsx; ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx, index.ts
- FOUND commits: 3deb04b, d8cb9a7, 9ae90ac, 1e5ee78 (all ancestors of HEAD)
