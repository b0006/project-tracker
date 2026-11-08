---
phase: 04-github-automation-and-background-worker
lanes: [ui1, ui2]
fixed_at: 2026-11-08
review_paths:
  - .planning/phases/04-github-automation-and-background-worker/04-REVIEW-ui1.md
  - .planning/phases/04-github-automation-and-background-worker/04-REVIEW-ui2.md
iteration: 1
findings_in_scope: 13
fixed: 13
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report (UI lanes ui1 + ui2)

**Scope:** every Warning in both UI lanes (ui1 WR-01..WR-03, ui2 WR-01..WR-05; neither lane had a Critical), plus the Info items asked for: ui1 IN-01 and IN-05, ui2 IN-01, IN-02 and IN-04. Only `ui/src` was changed. There are no generated-client edits and no `api/` edits.

**Where verification ran:** in the main checkout on `main`. No worktree was used, per the orchestrator's instruction to commit on main. Before the report commit, all three gates passed:
- `npm --prefix ui test`: 81 files, 925 tests.
- `npm --prefix ui run build`: `tsc -b` and `vite build`.
- `npm --prefix ui run lint`: clean.

Each regression test that reads a cache or response contract was also run once against the pre-fix source, and it failed there (ui1 WR-01, ui1 WR-02).

## Fixed: Warnings

### ui1 WR-01: `resyncGithub` left the cycle views, Dashboard, bell and report hints stale
- **How:** `entities/GitHub/api/cacheTags.ts`. A successful resync now also invalidates:
  - `'cycles'`
  - `{Dashboard, ME}`
  - `{Notification, LIST}` and `{Notification, UNREAD_COUNT}`
  - `'reports'`

  These sit next to the existing development, ticket, list, team, status and jobs tags. This is the same set every other ticket-moving write invalidates. A failed resync still refetches nothing.
- **Commit:** `9d785a9`
- **Test:** `features/ResyncGitHub/ResyncGitHub.test.tsx`. "refetches the cycle views, the Dashboard, the bell and the report after a resync (ui1 WR-01)", plus "refetches none of them after a failed resync". The first test fails on the old tags.
- **Not done:** the optional `TICKET_TAGS` constant shared across entities. It would need a cross-entity import or a new shared constant, so the list stays local, with a comment that names the other writers.

### ui1 WR-02 (and ui2 IN-04): a map or handle save did not refetch PR authors, Reviews requested or `me`
- **How:**
  - `mapUnmappedAccount` now also invalidates `'auth'`, `'team'` and `'TicketDevelopment'`.
  - `createUser` and `patchUser` (`entities/User/api/cacheTags.ts`) now also invalidate `'team'` and `'TicketDevelopment'`. `patchUser` already invalidated `'auth'`.
- **Commit:** `728ea0d`
- **Test:** new `entities/GitHub/api/cacheTags.test.ts`, with three cases:
  - a map refetches `/auth/me`, `/me/work`, `/team/status` and `/tickets/UL-42/development`;
  - a patch refetches the same four;
  - a create refetches all of them except `me`.

  All three fail on the old tags.

### ui1 WR-03: aria-labels on role-less tag spans; tooltips unreachable by keyboard
- **How:**
  - New shared primitive `shared/ui/VisuallyHidden`.
  - `GhTag` (`entities/GitHub/ui/GitHubTags.tsx`) no longer puts `aria-label` on the AntD Tag span. It renders the full meaning as visually hidden text. The short visible word and the icon are `aria-hidden`, so the meaning is read once.
  - `PrBadge` now uses `GhTag`, so its "Pull request: open, review needed, CI failing" text is real text too.
  - `CiTag` now reads `CI checks: failing` and so on, so its hidden text never duplicates the visible word.
  - **Linked only**, **Revert** and **Merged into X** put their tooltip sentence into the hidden text. They also sit in a focusable wrapper (`tabIndex=0`) with a hover + focus tooltip. These three appear only in the Development panel, which is not draggable.
  - The PR badge on draggable board cards stays unfocusable, as its existing "not focusable" test requires.
- **Commit:** `22a8eb0`
- **Test:** `GitHubTags.test.tsx` was rewritten. A `spoken()` helper reads the text without the `aria-hidden` subtrees. The tests check that:
  - the read text equals the full meaning;
  - there is no `aria-label`;
  - the visible word is `aria-hidden`;
  - the explained tags are focusable, and the tooltip opens on focus;
  - the icon is `aria-hidden`.

  `GitHub.test.tsx` gained "reads the full meaning as text, not as an aria-label". The `getByLabelText('Pull request: …')` queries in the DevelopmentPanel, TicketList, KanbanBoard, TeamView and GitHub tests now query the hidden text (`tagNamed`), so they check what assistive tech actually gets.

### ui2 WR-01: Resync all reported a time-boxed partial run as a plain success
- **How:** `widgets/GitHubStatus/ResyncCard.tsx`. When `incomplete` is set, the card appends "It stopped before checking every ticket; the nightly resync finishes the rest, or run it again." and the Alert becomes a `warning`. An incomplete run that checked 0 tickets shows that sentence as a warning, not "No open tickets have GitHub links yet."
- **Commit:** `2db5d45`
- **Test:** `pages/GitHubPage/GitHubPage.test.tsx`. "warns when the run stopped before checking every ticket" and "warns, not 'no links yet', when the run stopped before checking any ticket".
- **Copy note:** this sentence is the reviewer's wording and is not in 04-UI-SPEC yet. Add it to the spec's Resync result row.

### ui2 WR-02: the worker line showed "healthy" while every tick failed
- **How:** `widgets/GitHubStatus/StatusCard.tsx`. A fresh heartbeat (≤ 60 s) with `worker.last_tick_ok === false` now shows `WarningOutlined` and "Worker: last seen 4 s ago, but its last run hit an error. GitHub updates may be delayed." A `null` value (unknown) stays healthy.
- **API:** no change was needed. `GET /github/status` already returns `worker.last_tick_ok` (04-18), and the generated type has it.
- **Commit:** `c9fe39b`
- **Test:** `GitHubPage.test.tsx`. "warns when the worker is alive but its last tick failed" and "keeps a fresh heartbeat with an unknown tick result healthy".
- **Copy note:** this degraded line is new copy and is not in 04-UI-SPEC yet. Add it to the worker-line row.

### ui2 WR-03: the worker live region re-announced on every 15 s poll
- **How:** `StatusCard.tsx`. The visible worker line (which carries the age) is now outside any live region. A `VisuallyHidden aria-live="polite"` span holds only one of:
  - "Worker healthy"
  - "Worker running with errors"
  - "Worker may have stopped"
  - "Worker not running"

  Its text changes, and is announced, only when the state changes.
- **Commit:** `c37c8ce`
- **Test:** `GitHubPage.test.tsx`. "keeps the live text unchanged when only the age changes, and changes it with the state" checks three refetches: 4 s, then 9 s with the live text unchanged, then 180 s with it changed. The healthy-line test also asserts that the visible line is not inside `[aria-live]`.

### ui2 WR-04: Recent deliveries and Scheduled jobs never refreshed while /github was open
- **How:** `DeliveriesCard.tsx` and `JobsCard.tsx` now pass `refetchOnFocus`, `refetchOnReconnect` and `refetchOnMountOrArgChange`. There is still no polling, so U24 holds.
- **Commit:** `ff7f1d2`
- **Test:** `GitHubPage.test.tsx`:
  - "refetches the jobs and deliveries when the window regains focus or goes online";
  - "shows the ping in Recent deliveries after the lead comes back from GitHub". This is the D-09 setup-check scenario: first "No deliveries yet", then a focus event, then the `ping` row.

### ui2 WR-05: long branch names and merge-target tags overflowed the Development panel at 320 px
- **How:** CSS only, in `widgets/DevelopmentPanel/DevelopmentPanel.tsx` and `entities/GitHub/ui/GitHubTags.tsx`:
  - **Branch row:** the clipping span (`min-width: 0; max-width: 100%; inline-flex`) is now the flex item, and `<Text code>` is inside `ExternalText`'s ellipsis span. Before, `<Text code>` wrapped the ellipsis span, and its inner `<code>` kept `min-width: auto`, so it never shrank.
  - **PR state tag:** the slot is now `flex: 0 1 auto; min-width: 0; max-width: 60%` instead of `flex: none`. The "Merged into <branch>" tag is truncating (`max-width: 100%; overflow: hidden; text-overflow: ellipsis`). The full text stays in its tooltip and in the screen-reader text.
  - **Meta line:** gains `overflow-wrap: anywhere`, so a long `head_ref → base_ref` wraps.
- **Commit:** `d4b02ff`
- **Test:** `DevelopmentPanel.test.tsx`. "nests the branch code inside the clipping span, and lets a long merge-target tag shrink" uses a 120-character branch and `release/2026-q4-login-hotfix`. jsdom does no layout, so the test only locks the structure and the styles.
- **Still to do:** the visual check at 320 px, with a 120-character branch and a long merge target, has to happen at verify time in a real browser (UI-SPEC long-text backstop).

## Fixed: Info items requested

### ui1 IN-01: `ReviewTag` / `CiTag` crashed on an unexpected state
- **How:** both tags now look up the state with an `undefined` guard and render nothing for a state this build does not know.
- **Commit:** `e565965`
- **Test:** `GitHubTags.test.tsx`, "ReviewTag and CiTag render nothing for a state this build does not know".

### ui1 IN-05: Resync all could open two confirms, and a failed run left the old success visible
- **How:** `features/ResyncGitHub/ResyncAllButton.tsx`.
  - A synchronous `busyRef` plus a `disabled` button ignore clicks while the confirm is open or the run is in flight. Release happens on `onCancel` and in the run's `finally`.
  - A new `onStart` prop is called when a confirmed run starts. `ResyncCard` uses it to clear the previous result, so after a failed run only the error toast shows.
- **Commit:** `cb12b47`
- **Tests:**
  - `ResyncGitHub.test.tsx`: "opens one confirm on a double click and stays disabled until it closes", and "stays disabled while a run is in flight and calls onStart before the answer".
  - `GitHubPage.test.tsx`: "clears the previous result when a new run fails".

### ui2 IN-01: the page test imported `app/`
- **How:** the `/github route` block (member kept out with the GitHub copy, lead let in) moved to the new `app/providers/router/AppRouter.test.tsx`, where importing `app/` is legal. `GitHubPage.test.tsx` no longer imports `AppRouter` or needs the `AppShell` / `MyWorkPage` mocks.
- **Commit:** `bd5423f`. Its prefix is `test(04):` rather than `fix(04):`, because it is a test-only move.
- **Test:** the moved tests themselves (2).

### ui2 IN-02: the bell report-link guard accepted any `/report…` path
- **How:** `widgets/NotificationsPanel/NotificationsPanel.tsx`. The guard is now `^/report(?:\?cycle=(?:current|previous|\d{4}-W\d{2}))?$`, which matches what `worker/jobs.reminder_link` writes (`/report` or `/report?cycle=<key>`). Anything else falls back to `/report`.
- **Commit:** `ebfef3a`
- **Test:** `NotificationsPanel.test.tsx`:
  - the fallback table gained `/report/team`, `/report/../users`, `/report?cycle=2026-W46&next=/users`, `/report?cycle=nope` and `/report#x`;
  - a new positive table checks that `/report`, `/report?cycle=current` and `/report?cycle=previous` open exactly as given.

### ui2 IN-04: "Reviews requested" copy stayed stale after a self-map
- Fixed together with ui1 WR-02. The map now invalidates `'auth'`. Commit `728ea0d`, same test.

## Deferred (Info, left alone as instructed)

- **ui1 IN-02:** `safeGithubUrl` returns the raw input rather than `parsed.href`. No bypass was found.
- **ui1 IN-03:** the single-ticket resync toast drops the recompute-only note when the ticket moved, and claims "up to date" when no links were checked.
- **ui1 IN-04:** `describeActor` labels mapped teammates "GitHub" while the users list loads or fails.
- **ui1 IN-06:** the `'github'` tag type is declared but nothing provides it.
- **ui2 IN-03:** the GitHub page and unmapped-panel error Alerts lack the "Check your connection and try again." body.
- **ui2 IN-05:** the Kanban badge row adds an empty Space item on PR-only cards.
- **ui2 IN-06:** the unmapped row's "last seen" day uses the browser's zone, not TEAM_TZ.
- **ui2 IN-07:** the Scheduled jobs card can render an empty body, and its off-reason fallback guesses.
- **ui2 IN-08:** Resync all counts held tickets as "already up to date".
- **ui2 IN-09:** the `GitHubStatus` barrel exports `JOB_COPY`, which nothing outside the slice uses.

## Follow-ups for the spec / verify

1. Add the two new copy lines to 04-UI-SPEC:
   - the incomplete-resync sentence (ui2 WR-01);
   - the "last run hit an error" worker line (ui2 WR-02).
2. At verify time, check visually at 320 px: the Development panel with a 120-character branch and a "Merged into release/2026-q4-login-hotfix" PR (ui2 WR-05).
3. At verify time, try the GitHub tags with VoiceOver or NVDA: each state tag should be read once, with its full meaning (ui1 WR-03).

---

_Fixed: 2026-11-08_
_Fixer: Claude (gsd-code-fixer), UI lanes ui1 + ui2_
_Iteration: 1_
