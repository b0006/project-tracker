---
phase: 04-github-automation-and-background-worker
plan: 13
subsystem: ui-github
tags: [github, ui, development-panel, resync, entities-github, gh-05, gh-06, d-22, d-25]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-07: GET /tickets/{ref}/development, generated useGetTicketDevelopmentQuery, DevelopmentResponse / DevPullRequest / DevBranch / GitAuthor / PrSummary (tag github)"
  - phase: 04-github-automation-and-background-worker
    provides: "04-10: ui/src/shared/lib/safeGithubUrl.ts"
  - phase: 04-github-automation-and-background-worker
    provides: "04-11: POST /github/resync {ticket}, generated useResyncGithubMutation, ResyncResponse; 502 codes github_unavailable / github_token_rejected / github_rate_limited"
provides:
  - "entities/GitHub barrel: types PullRequestRow, BranchRow, DevelopmentResponse, GitAuthor, PrSummary, ResyncResponse, TeamPr, PrState, ReviewState, CiState; hooks useGetTicketDevelopmentQuery, useResyncGithubMutation; PrStateTag, ReviewTag, CiTag, LinkedOnlyTag, RevertTag; safeGithubUrl re-export"
  - "rtkApi.tagTypes: github, TicketDevelopment, GitHubStatus, GitHubJobs, GitHubDeliveries, GitHubUnmapped"
  - "entities/GitHub/api/cacheTags.ts: getTicketDevelopment provides {TicketDevelopment, id: ticketRef}; resyncGithub invalidates TicketDevelopment, Ticket, TicketList LIST, team on success only"
  - "widgets/DevelopmentPanel (ticketRef, ticketKey, branchName): second card on the ticket page"
  - "features/ResyncGitHub ResyncTicketButton (ticketKey): lead-only per-ticket resync with outcome toasts"
  - "getErrorCode copy: github_unavailable, github_token_rejected, github_rate_limited, invalid_pr_url"
affects: [04-15, 04-17, 04-21, pr-badge, pr-row, resync-all, github-page]

actuals:
  tokens: 13200
  tasks: 2
  commits: 3
plan_head_before: aa767fa91998d2468d92d5da2d31a06969c329a6
plan_head_after: ac2b5877fa1add93196681d373e5d0c69b8ec424

tech-stack:
  added: []
  patterns:
    - "GitHub tags: one internal GhTag (Tag variant=outlined + preset + icon + aria-label); tooltip tags wrap the Tag in a span"
    - "External GitHub text: ExternalText renders an <a target=_blank rel=noopener noreferrer> only when safeGithubUrl passes, else the same text in an ellipsis span"
    - "Card widget with its own query: currentData (never stale data from the previous ticket), skeleton only while there is no currentData, error Alert only with no data"
    - "Mutation that changes server state elsewhere: invalidatesTags as a function of result so a failure refetches nothing"

key-files:
  created:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/GitHub/api/cacheTags.ts
    - ui/src/entities/GitHub/model/types.ts
    - ui/src/entities/GitHub/ui/GitHubTags.tsx
    - ui/src/entities/GitHub/ui/GitHubTags.test.tsx
    - ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx
    - ui/src/widgets/DevelopmentPanel/index.ts
    - ui/src/widgets/DevelopmentPanel/DevelopmentPanel.test.tsx
    - ui/src/features/ResyncGitHub/ResyncTicketButton.tsx
    - ui/src/features/ResyncGitHub/index.ts
    - ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx
  modified:
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/pages/TicketPage/TicketPage.tsx
    - ui/src/pages/TicketPage/TicketPage.test.tsx

key-decisions:
  - "04-13: github_rate_limited copy is 'GitHub is rate-limiting the tracker. Try again in a few minutes.' (UI-SPEC had no line for it; orchestrator handoff wording)"
  - "04-13: a linked-only branch gets its own tooltip ('{key} is only mentioned in this branch's commits, so it doesn't move the ticket. Put {key} in the branch name to let it move the ticket.'); the UI-SPEC tooltip names a PR's description, which is wrong for a branch"
  - "04-13: PrStateTag shows 'Closed' for a closed PR (UI-SPEC Color table); the board badge's 'PR closed' wording is 04-15's PrBadge. A PR in state unknown shows a neutral 'PR' tag (aria 'Pull request: state not known yet')"
  - "04-13: 'Merged into {base}' tooltip falls back to 'the default branch' when default_branch is null; a merged PR with no base_ref shows plain 'Merged'"
  - "04-13: a deleted branch keeps its name without a link (its GitHub page is gone); a PR without a title shows 'PR #{number}'"
  - "04-13: the panel also filters out a branch that is the head of a listed PR (same repo + ref), on top of the server's own de-dup"
  - "04-13: resyncGithub invalidates every TicketDevelopment entry (not just one id), since the page may cache the ref as UL-42 or 42, and resync all (04-21) reuses the mutation"
  - "04-13: Resync is size small in the card header and middle (32px) below md via Grid.useBreakpoint"
  - "04-13: the held sentence is appended to whichever toast applies (up to date or recompute only)"

requirements-completed: []

duration: 8min
completed: 2026-11-08
---

# Phase 4 Plan 13: Development panel and per-ticket Resync Summary

**Every ticket page now has a Development card as its second card. It lists the ticket's PRs (state, title link, `repo#n · head → base · author · updated`, plus review, CI, Linked only and Revert tags) and its branches (Deleted, Linked only) in the server's order, with skeleton, error-with-reload and empty-with-Copy-branch states. A lead gets a Resync button in the card header that toasts what happened and refetches the ticket, the lists and the team views.**

## Performance

- Duration: about 8 min
- Tasks: 2 (1 tracer, 1 TDD)
- Files: 16 (11 created, 5 modified)

## Accomplishments

- `entities/GitHub` slice: short type aliases over the generated types, five outlined GitHub tags with the UI-SPEC presets, icons and aria-labels, the `TicketDevelopment` cache tag, and a re-export of `safeGithubUrl` (no second copy).
- `rtkApi.tagTypes` gains `github` (the 04-07 handoff) and the five per-surface GitHub tags the later plans use.
- `widgets/DevelopmentPanel`: `Card size="small" title="Development"` with `refetchOnFocus` and `refetchOnMountOrArgChange` and no polling. It has these states:
  - **Loading:** a 2-row Skeleton.
  - **Error:** the Alert "Couldn't load the development status." with **Reload development status**.
  - **Empty:** the heading, the body with the ticket key, and Copy branch (only when there is a branch name).
  - **Populated:** a Pull requests group and a Branches group, each shown only when it has rows. The rows use `Flex`, and the card grows with no inner scroll.
- Untrusted text (titles, refs, logins) is React text only. Links go through `safeGithubUrl` with `target="_blank" rel="noopener noreferrer"` and a "(opens GitHub in a new tab)" title. Authors show as `UserAvatar` initials; no `<img>` is rendered.
- `ResyncTicketButton`:
  - Lead only: `selectIsLead`, and the server still enforces `require_lead`.
  - `CloudSyncOutlined` icon, `aria-label="Resync UL-42 with GitHub"`.
  - A ref guard stops double clicks; the button shows `loading` and is disabled until the answer.
  - Toasts: moved, up to date, or recompute only (info), with the held sentence appended when `held` is non-empty.
  - Errors go through `errorMessage(getErrorCode(e))`.

## Task Commits

1. **Task 1 (tracer): a teammate opens a ticket and sees its branches and pull requests.** `b7dd334` feat(04-13). Tracer gate: the verify command (vitest for the GitHub entity, DevelopmentPanel, TicketPage and shared/lib, then build and lint) was re-run green before expanding.
2. **Task 2 (TDD): a lead resyncs the ticket from its Development card and reads what happened.**
   - RED `f5f9f69` test(04-13). Before the GREEN commit, 4 copy-map cases and the lead-sees-Resync case failed, and the ResyncGitHub suite failed to import the missing module.
   - GREEN `ac2b587` feat(04-13).

## Verification

- UI: vitest **696 passed** (74 files, up from 652/71 at 04-11). `npm --prefix ui run build` passes and ESLint is clean.
- Backend (untouched): pytest **1716 passed**.
- Acceptance greps all pass:
  - `DevelopmentPanel` comes before `AttachmentsPanel` in `TicketPage.tsx`.
  - There is no hex, no `fontSize: 12`, no `dangerouslySetInnerHTML` and no `<img` in `entities/GitHub` or `widgets/DevelopmentPanel`.
  - `TicketDevelopment` is in both `rtkApi.ts` and `cacheTags.ts`.
  - `entities/GitHub` has no import from `entities/Team`.
  - `useResyncGithubMutation`, `selectIsLead` and the held sentence are in `ResyncTicketButton.tsx`.
  - All four codes are in `getErrorCode.ts`.
- `package-lock.json` is unchanged; no package was added.
- The backstop truth (8 PRs + 5 branches with no inner scroll) has a jsdom test that checks the rows render and no element sets overflow auto/scroll. The visual check at 320 px is still for `/gsd-verify-work`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] TicketPage test: two Copy branch buttons**
- **Found during:** Task 1
- **Issue:** The empty Development card adds its own Copy branch button (UI-SPEC empty state). The existing TicketPage test's `getByRole('button', {name: /Copy branch/})` then finds two buttons.
- **Fix:** That assertion now uses `getAllByRole`. A new test checks that the Development card comes before Attachments and that the page has both Copy branch buttons.
- **Files modified:** ui/src/pages/TicketPage/TicketPage.test.tsx (not in the plan's file list)
- **Commit:** b7dd334

**2. [Rule 2 - Missing coverage] GitHubTags unit test**
- **Found during:** Task 1
- **Issue:** The verify path `src/entities/GitHub` had no test file.
- **Fix:** Added `GitHubTags.test.tsx` (15 cases: every state, compact text, outlined variant, aria-labels, `none` renders nothing).
- **Commit:** b7dd334

**3. [Rule 1 - Robustness] Defensive arrays in the panel**
- **Issue:** Other page tests answer unknown URLs with `[]`, so the development response may lack `pull_requests` or `branches`.
- **Fix:** The panel reads `currentData?.pull_requests ?? []` and `currentData?.branches ?? []`.
- **Commit:** b7dd334

The copy choices not covered by the UI-SPEC (github_rate_limited, the linked-only branch tooltip, the unknown-state tag, untitled PRs) are listed under key-decisions.

## Known Stubs

None.

## Threat Flags

None. T-04-30 (React text only, markup-title test), T-04-31 (`safeGithubUrl` plus look-alike-host and `javascript:` tests in the panel), T-04-32 (no `<img>`: test and grep), T-04-33 (lead gate with the member test) and T-04-SC (no package added) are implemented as planned.

## Next Phase Readiness

- 04-15 (PrBadge): use `PrStateTag compact`, `CiTag compact` and `ReviewTag compact` from `@/entities/GitHub`. The badge's closed wording ("PR closed") lives in PrBadge.
- 04-17 (PrRow): reuse the tags and `safeGithubUrl` from the barrel. The `ExternalText` / `Author` helpers are local to the DevelopmentPanel widget today; move them into `entities/GitHub/ui` if PrRow needs them.
- 04-21 (ResyncAllButton): add it to `features/ResyncGitHub/index.ts`. `resyncGithub` already invalidates the right tags on success.

## Self-Check: PASSED

- All 11 created files exist on disk.
- Commits b7dd334, f5f9f69 and ac2b587 are ancestors of HEAD.
