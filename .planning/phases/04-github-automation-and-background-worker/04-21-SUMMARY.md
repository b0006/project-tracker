---
phase: 04-github-automation-and-background-worker
plan: 21
subsystem: ui
tags: [github, worker, jobs, deliveries, resync, d-07, d-09, d-22, gh-06, u25, u26, u30, u31]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-18: generated useListSystemJobsQuery (JobState), useListGithubDeliveriesQuery (DeliveryRow), useResyncGithubMutation (ResyncResponse); 04-13: entities/GitHub barrel, cacheTags.ts, features/ResyncGitHub; 04-19: widgets/GitHubStatus StatusCard, pages/GitHubPage"
provides:
  - "widgets/GitHubStatus JobsCard + JOB_COPY (jobCopy.ts): Friday drafts, Nightly GitHub resync, Missed delivery sweep with schedule text and last run"
  - "widgets/GitHubStatus DeliveriesCard: last 20 deliveries, read-only"
  - "widgets/GitHubStatus ResyncCard: body copy, Resync all tickets, closable result Alert"
  - "features/ResyncGitHub ResyncAllButton: the only primary on /github, modal.confirm, POST /github/resync {}"
  - "entities/GitHub exports useListSystemJobsQuery, useListGithubDeliveriesQuery, JobState, JobRun, DeliveryRow; cache tags GitHubJobs, GitHubDeliveries; resyncGithub also invalidates GitHubStatus and GitHubJobs"
  - "GitHubPage final layout: Status | Resync at lg, Scheduled jobs and Recent deliveries full width below"
affects: [04-23, 04-24, architecture-doc, claude-md]

actuals:
  tokens: 10600
  tasks: 2
  commits: 4
plan_head_before: fbfab68a07adb047c99dc102ee02c024cba51a51
plan_head_after: c67d0454e69e2cdbd951a66bc52e219042bf27f6

tech-stack:
  added: []
  patterns:
    - "Client copy map for server registry names (JOB_COPY) in its own .ts file, so the component file exports components only (react-refresh lint)"
    - "Confirm with a pending OK: modal.confirm onOk returns the mutation promise with its own catch, so OK loads until the answer and the confirm closes on success and on error"
    - "In jsdom a closed AntD confirm stays in its ant-zoom-leave state; tests read the visible .ant-modal-confirm-title and treat the leave class as closed"
    - "CSS line clamp is invisible to jsdom (it drops -webkit-line-clamp), so the clamped node carries data-clamp=\"2\" for the test and the look is a by-hand backstop"

key-files:
  created:
    - ui/src/widgets/GitHubStatus/JobsCard.tsx
    - ui/src/widgets/GitHubStatus/jobCopy.ts
    - ui/src/widgets/GitHubStatus/DeliveriesCard.tsx
    - ui/src/widgets/GitHubStatus/ResyncCard.tsx
    - ui/src/features/ResyncGitHub/ResyncAllButton.tsx
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/GitHub/api/cacheTags.ts
    - ui/src/widgets/GitHubStatus/index.ts
    - ui/src/pages/GitHubPage/GitHubPage.tsx
    - ui/src/pages/GitHubPage/GitHubPage.test.tsx
    - ui/src/features/ResyncGitHub/index.ts
    - ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx

key-decisions:
  - "Jobs and deliveries cards get their own load-error copy, which the UI-SPEC does not give: 'Couldn't load the scheduled jobs.' / Reload scheduled jobs, and 'Couldn't load recent deliveries.' / Reload recent deliveries, following the Status card pattern"
  - "A job whose prerequisite is missing shows Off even if an older run exists; Done shows finished_at (started_at if null); Failed shows finished_at (started_at if null) and 'attempt n of 3' (MAX_ATTEMPTS = 3 as in worker/scheduler.py)"
  - "Tags: Done / Processed success + CheckCircleOutlined; Failed error + CloseCircleOutlined; Running / Queued default + ClockCircleOutlined; Off / Ignored default + MinusCircleOutlined"
  - "A delivery with no action shows the event alone in code (ping, push); a null repo is omitted"
  - "Already up to date = checked - moved - failed (never below 0); held tickets count as up to date. 'No open tickets have GitHub links yet.' wins when checked is 0, with no recompute prefix"
  - "A failed Resync all shows the error toast and the confirm still closes (the onOk promise resolves), so the lead is never stuck in a loading confirm"
  - "incomplete: true gets no extra copy; the Alert shows the counts the server returned (plan's flagged assumption, U32)"

patterns-established:
  - "Each GitHub page card owns its query, its Skeleton and its error Alert with a reload button; the page only lays them out"

requirements-completed: []

duration: 9min
completed: 2026-11-08
---

# Phase 4 Plan 21: GitHub page jobs, deliveries and Resync all Summary

**The lead's `/github` page is now complete. A Scheduled jobs card shows whether Friday drafts, the nightly GitHub resync and the missed-delivery sweep ran: Done, Running, Failed with the attempt count and a two-line error, Not run yet, or Off with the missing prerequisite. A read-only Recent deliveries card lists GitHub's last 20 deliveries and their status. A Resync card holds the page's only primary button. Resync all tickets asks for confirmation first, keeps OK loading until `POST /github/resync {}` answers, and then shows a closable result in plain words. Every count in that result is a count of tickets.**

## Performance

- **Duration:** about 9 min (07:05Z to 07:14Z)
- **Tasks:** 2 (both TDD, RED then GREEN; Task 1 is the tracer)
- **Files:** 12 (5 created, 7 modified)

## Accomplishments

- **JobsCard** (`JOB_COPY` client map): the three jobs in the UI-SPEC order, each with its fixed schedule text in `token.fontSizeSM` secondary. The server's own order does not matter, and `prune` (and any other unknown job) is not rendered. Last-run states:
  - `Done` + `2026-W45 · {finished}`
  - `Running` + `started {time}`
  - `Failed` + `{finished} · attempt n of 3`, plus the error as React text, clamped to 2 lines, with the full text in `title`
  - `Not run yet`
  - `Off` + `Needs a GitHub token.` / `Needs a GitHub token and GITHUB_HOOK_ID.`
- **DeliveriesCard**: asks for `limit=20`. Each row shows the time (12px secondary), `event.action` in `Text code`, the repo (12px secondary) and a tag: `Processed` / `Ignored` / `Queued` / `Failed`. A failed row adds its error on one line with an ellipsis and the full text in `title`. Below `md` a row is two lines (time + status, then event + repo). The empty state is the UI-SPEC sentence. There is no button of any kind in the card.
- **Card isolation**: each card shows its own Skeleton on first load (3 skeletons on a cold page) and fails on its own with its own reload button. The Status card stays usable when jobs or deliveries fail.
- **ResyncAllButton**: primary with `CloudSyncOutlined`, using `modal.confirm` from `App.useApp()`:
  - Copy: title `Resync every ticket with GitHub links?`, the UI-SPEC content, OK **Resync all**, Cancel **Not now**.
  - `onOk` returns the promise, so OK stays loading until the server answers.
  - Not now sends nothing.
  - An error shows `errorMessage(getErrorCode(e))` as a toast.
- **ResyncCard** result Alert, closable:
  - success: `Checked 3 tickets: 1 moved, 2 already up to date.`
  - warning: adds ` 1 couldn't be fetched; try again later.`
  - no token: `Recomputed from stored data.` before the sentence
  - info: `No open tickets have GitHub links yet.`
- **Cache**: jobs provide `GitHubJobs` and deliveries provide `GitHubDeliveries`. A successful resync invalidates `TicketDevelopment`, `Ticket`, `TicketList`, `team`, `GitHubStatus` and `GitHubJobs`. A failed one invalidates nothing.
- **Layout**: `Row gutter={[16,16]}` with Status and Resync at `Col xs={24} lg={12}` and jobs and deliveries at `Col span={24}`. Card order is Status, Resync, Scheduled jobs, Recent deliveries. The page offers no switches, inputs or selects (anti-Jira prohibition, tested).

## Task Commits

1. **Task 1: the lead sees each scheduled job's last run and the recent deliveries** (tracer)
   - RED `8e7e056` (test)
   - GREEN `0847891` (feat)
   - Tracer gate: the automated verify (vitest paths, build, lint) passed on re-run in end-of-phase mode, so the plan moved on to Task 2.
2. **Task 2: the lead resyncs every ticket from the GitHub page with one confirmed action**
   - RED `45915a6` (test)
   - GREEN `c67d045` (feat)

## Verification

- `npm --prefix ui test`: **77 files, 827 tests passed** (800 before this plan, +27)
- `npm --prefix ui run build`: passed, no `error TS`
- `npm --prefix ui run lint`: clean
- `cd api && .venv/bin/python -m pytest -q`: **1938 passed, 3 deselected** (the backend was not touched)
- Acceptance greps:
  - PASS: `JobsCard` and `DeliveriesCard` are in `widgets/GitHubStatus/index.ts` and `GitHubPage.tsx`.
  - PASS: `grep -rn "Redeliver\|redeliver" ui/src/widgets/GitHubStatus` prints nothing.
  - PASS: `JOB_COPY` is in `JobsCard.tsx` (imported from `./jobCopy` and mapped there).
  - PASS: the confirm title is in `ResyncAllButton.tsx`, and `Modal.confirm` is not.
  - PASS: the `type="primary"` count across `widgets/GitHubStatus/*.tsx` and `ResyncAllButton.tsx` is 1.
- Backstop (by hand at verify time): a 2,000-character job error renders in two lines with the full text in `title`. The test checks `title`, `overflow: hidden` and the `data-clamp="2"` marker. jsdom cannot render the clamp itself.
- No package was added and `package-lock.json` is unchanged (T-04-SC).

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- The jobs and deliveries cards have their own load-error copy, written in the Status card's pattern because the UI-SPEC gives none.
- Off wins over an older run, and the fallbacks for a missing timestamp are set.
- Tag colors and icons follow the UI-SPEC color table.
- "Already up to date" is checked − moved − failed.
- A failed Resync all still closes the confirm.
- `incomplete` gets no extra copy.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `JOB_COPY` moved to `widgets/GitHubStatus/jobCopy.ts`**
- **Found during:** Task 1
- **Issue:** ESLint `react-refresh/only-export-components` fails when `JobsCard.tsx` exports a constant next to the component.
- **Fix:** the map lives in `jobCopy.ts`. `JobsCard.tsx` imports and uses it, and the widget barrel re-exports it. The acceptance grep for `JOB_COPY` in `JobsCard.tsx` still matches.
- **Files modified:** `ui/src/widgets/GitHubStatus/jobCopy.ts` (new; it was not in `files_modified`), `JobsCard.tsx`, `index.ts`
- **Commit:** `0847891`

**2. [Rule 3 - Blocking] The line-clamp test asserts a marker, not the computed clamp**
- **Found during:** Task 1 GREEN
- **Issue:** jsdom drops `-webkit-line-clamp` from inline styles, so `toHaveStyle({ WebkitLineClamp })` can never pass.
- **Fix:** the clamped error carries `data-clamp="2"` (next to the real CSS clamp). The test asserts the marker, `title` and `overflow: hidden`. The plan already marks the visual check as a by-hand backstop.
- **Files modified:** `JobsCard.tsx`, `GitHubPage.test.tsx`
- **Commit:** `0847891`

**3. [Rule 1 - Test bug] The confirm tests read AntD's visible title and its leave state**
- **Found during:** Task 2 GREEN
- **Issue:** AntD renders the confirm title twice (once in a hidden `aria-labelledby` node). Also, jsdom fires no `transitionend`, so a closed confirm stays in the DOM with `ant-zoom-leave`.
- **Fix:** the RED tests now query `.ant-modal-confirm-title` and treat the leave class as closed. While the request is pending they assert the confirm is not closing.
- **Files modified:** `ResyncGitHub.test.tsx`
- **Commit:** `c67d045`

**4. [Rule 3 - Blocking] The Alert close button needed an explicit `closeIcon`**
- **Found during:** Task 2 GREEN
- **Issue:** in antd 6.3.6 a `closable` object with only `onClose` (+ aria) renders no close button. This is fixed upstream in 6.5.4.
- **Fix:** `closable={{ closeIcon: <CloseOutlined />, onClose, 'aria-label': 'Close the resync result' }}`.
- **Files modified:** `ResyncCard.tsx`
- **Commit:** `c67d045`

**Total deviations:** 4 auto-fixed (3 blocking, 1 test bug). **Impact:** none on behavior or copy. One extra file (`jobCopy.ts`) was added to satisfy the lint rule.

## Issues Encountered

None.

## Known Stubs

None. Every card reads live data from its generated endpoint.

## Next Phase Readiness

Ready for the remaining Phase 4 plans (04-22 runs alongside in wave 15; then 04-23, 04-24). The GitHub page UI for GH-06 is complete. GH-06 stays unticked until the phase closes, because other plans also declare it.

## Self-Check: PASSED

- FOUND: ui/src/widgets/GitHubStatus/JobsCard.tsx, jobCopy.ts, DeliveriesCard.tsx, ResyncCard.tsx, ui/src/features/ResyncGitHub/ResyncAllButton.tsx
- FOUND commits: 8e7e056, 0847891, 45915a6, c67d045 (all ancestors of HEAD)
