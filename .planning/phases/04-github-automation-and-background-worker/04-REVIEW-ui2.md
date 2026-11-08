---
phase: 04-github-automation-and-background-worker
lane: ui2 (ui/src/widgets + ui/src/pages)
reviewed: 2026-11-08T08:01:16Z
depth: standard
diff_base: 9d1378d
files_reviewed: 26
files_reviewed_list:
  - ui/src/pages/GitHubPage/GitHubPage.tsx
  - ui/src/pages/GitHubPage/index.ts
  - ui/src/pages/MyWorkPage/MyWorkPage.tsx
  - ui/src/pages/TeamPage/TeamPage.tsx
  - ui/src/pages/TicketPage/TicketPage.tsx
  - ui/src/pages/UsersPage/UsersPage.tsx
  - ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx
  - ui/src/widgets/DevelopmentPanel/index.ts
  - ui/src/widgets/GitHubStatus/DeliveriesCard.tsx
  - ui/src/widgets/GitHubStatus/JobsCard.tsx
  - ui/src/widgets/GitHubStatus/ResyncCard.tsx
  - ui/src/widgets/GitHubStatus/StatusCard.tsx
  - ui/src/widgets/GitHubStatus/index.ts
  - ui/src/widgets/GitHubStatus/jobCopy.ts
  - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
  - ui/src/widgets/MyWork/ReviewsRequestedPanel.tsx
  - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
  - ui/src/widgets/MyWork/index.ts
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/src/widgets/TeamView/PersonCard.tsx
  - ui/src/widgets/TeamView/WaitingForReviewPanel.tsx
  - ui/src/widgets/TeamView/index.ts
  - ui/src/widgets/TicketList/TicketList.tsx
  - ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx
  - ui/src/widgets/UnmappedAccountsPanel/index.ts
findings:
  critical: 0
  warning: 5
  info: 9
  total: 14
status: issues_found
---

# Phase 4: Code Review Report (lane ui2: widgets + pages)

**Reviewed:** 2026-11-08T08:01:16Z
**Depth:** standard (pre-existing files read through `git diff 9d1378d..HEAD`, new files read in full; callees in `entities/GitHub`, `features/ResyncGitHub`, `shared/lib/safeGithubUrl`, the generated types and the API `ResyncResponse` / `worker_health` read for context)
**Files Reviewed:** 26
**Status:** issues_found

## Summary

I found no Critical issues in this lane. Every focus area was checked:

- **XSS and unsafe links: clean.** PR titles, branch names, logins, delivery errors and job errors are rendered only as React text or `title` attributes. There is no `dangerouslySetInnerHTML` or `innerHTML` anywhere in scope. Every `href` comes from `safeGithubUrl` (https, exactly `github.com`, no credentials) or from `githubProfileUrl` (the handle regex, then the same guard). Every external link has `rel="noopener noreferrer"`.
- **FSD import direction in production code: clean.** Pages import widgets, widgets import features and entities, and everything goes through barrels.
- **Lead-only gating: correct.**
  - `/github` is wrapped in `RequireLead`.
  - The Sidebar item is lead-only.
  - `ResyncTicketButton` returns null unless `selectIsLead`.
  - `UnmappedAccountsPanel` lives only on the lead-only Users page.
- **Anti-surveillance rule: holds.** There are no per-person counts or rankings. The only counts are tickets, the queue and unmapped accounts.
- **Polling: correctly scoped.** Only `StatusCard` passes `pollingInterval: 15000, skipPollingIfUnfocused: true`. `setupListeners` is wired, and the subscription ends when the page unmounts.
- **Drag-and-drop: not broken by the PR badge.** `PrBadge` is a plain span inside the draggable node, with no pointer handlers.
- **Bell click-through: works, with a loose guard (see IN-02).** An event-less row goes to `/report`.

The real defects are in the GitHub page and the Development panel:

- The Resync result reports a partial run as a full success (WR-01).
- The worker line shows "healthy" while every tick fails (WR-02).
- The worker line's live region re-announces every 15 s (WR-03).
- Recent deliveries never refresh, so it contradicts the polled Status card during the ping setup check (WR-04).
- The branch-name ellipsis in the Development panel is defeated by the `Text code` wrapper. That is a likely horizontal overflow at 320 px, which is the UI-SPEC backstop case (WR-05).

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: Resync all reports a time-boxed partial run as a plain success

**File:** `ui/src/widgets/GitHubStatus/ResyncCard.tsx:16-23`

**Issue:** `ResyncResponse.incomplete` is ignored. The server sets it when the 40 s budget behind the proxy runs out before every ticket was checked (`api/src/schemas/github.py:136`, `api/src/worker/runners.py:237,320`). In that case the card still shows a green `success` Alert, such as "Checked 12 tickets: 3 moved, 9 already up to date." The lead then believes every linked ticket was reconciled when some were never looked at.

**Fix:**
```ts
let text = `Checked ${plural(r.tickets_checked, 'ticket')}: ${r.tickets_moved} moved, ${upToDate} already up to date.`
if (r.tickets_failed > 0) text = `${text} ${r.tickets_failed} couldn't be fetched; try again later.`
if (r.incomplete) text = `${text} It stopped before checking every ticket; the nightly resync finishes the rest, or run it again.`
if (r.mode === 'recompute_only') text = `Recomputed from stored data. ${text}`
return { type: r.tickets_failed > 0 || r.incomplete ? 'warning' : 'success', text }
```
Add a test with `incomplete: true`.

### WR-02: Worker line shows "healthy" while every tick fails (`last_tick_ok` ignored)

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:46-69`

**Issue:** The worker writes its heartbeat on every tick with `last_tick_ok` (`api/src/worker/health.py:28-30`), and the status API returns it (`WorkerHealth.last_tick_ok`). The card reads only `age_seconds`. A worker that is alive but failing every tick (a DB lock storm, a crashing job, a broken inbox drain) shows a green check: "Worker: last seen 4 s ago". The one signal the page exists to give ("is the automation alive", U23/U24) then says the opposite of the truth.

**Fix:** Add a degraded branch between healthy and stale:
```tsx
} else if (age <= HEALTHY_MAX_SECONDS && status.worker.last_tick_ok === false) {
  worker = (
    <Line icon={WarningOutlined} color={token.colorWarning}>
      Worker: last seen {formatAge(age)}, but its last run hit an error. GitHub updates may be delayed.
    </Line>
  )
} else if (age <= HEALTHY_MAX_SECONDS) { /* healthy */ }
```
Add this copy to the UI-SPEC, or record a decision if leaving it out was deliberate.

### WR-03: The worker line's `aria-live` region re-announces on every 15 s poll

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:96-97`

**Issue:** The live region wraps the whole worker sentence, including the age. That text changes on every poll ("last seen 4 s ago" becomes "last seen 9 s ago"). A screen reader user on `/github` therefore hears the worker line every 15 s, indefinitely. UI-SPEC Contract 9 requires that "a stale/healthy change is announced once".

**Fix:** Keep the visible line out of the live region. Announce only the state word, from a visually hidden span:
```tsx
const state = age === null ? 'not running' : age <= HEALTHY_MAX_SECONDS ? 'healthy' : 'stale'
...
<span aria-live="polite" style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)' }}>
  {`Worker ${state}`}
</span>
{worker}
```
The hidden text then changes only when the state changes.

### WR-04: Recent deliveries (and Scheduled jobs) never refresh while `/github` is open, so they contradict the polled Status card

**File:** `ui/src/widgets/GitHubStatus/DeliveriesCard.tsx:97`, `ui/src/widgets/GitHubStatus/JobsCard.tsx:116`

**Issue:** Neither query sets `refetchOnFocus`, and nothing invalidates `GitHubDeliveries` (cacheTags only invalidates `GitHubJobs` on a resync). `rtkApi` has no global refetch-on-focus. This breaks the D-09 setup check:
1. The lead opens `/github`.
2. They switch to GitHub and press "ping".
3. They come back. The polled Status card now says "Webhook: on. Last delivery 16:20 (ping)." The Recent deliveries card still says "No deliveries yet. Once the webhook is set up, GitHub's ping shows up here."

The same happens for the failed-delivery list and the queue line. The page contradicts itself until a manual reload. A remount within `keepUnusedDataFor` (60 s) does not refetch either.

**Fix:** Add focus refetch to both cards. It is not polling, so U24 still holds:
```ts
useListGithubDeliveriesQuery({ limit: LIMIT }, { refetchOnFocus: true, refetchOnMountOrArgChange: true })
useListSystemJobsQuery(undefined, { refetchOnFocus: true, refetchOnMountOrArgChange: true })
```
Optionally, also refetch deliveries when `status.last_delivery?.received_at` changes.

### WR-05: Long branch names (and a long merge-target tag) overflow the Development panel at 320 px

**File:** `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx:156-160` (also `:125-132`, `:93-104`)

**Issue:**
- **Branch row:** `ExternalText`'s ellipsis span is nested inside `<Text code>`. AntD renders that as `span.ant-typography > code`, and the inline-flex/min-width styles land on the outer span. The inner `<code>` is a flex item with `min-width: auto`, and its min-content width is the whole `nowrap` branch name. So it never shrinks, nothing clips it, and a 120-character branch spills past the card. This is the exact UI-SPEC long-text backstop ("Verify visually at 320px with … a 120-character branch name in the Development panel"). jsdom does no layout, so the tests cannot catch it.
- **PR state tag:** line 1 wraps the state tag in `flex: 'none'`, and AntD tags are `nowrap`. A "Merged into release/2026-q4-login-hotfix" tag therefore pushes the row past the card.
- **Meta line:** a long `head_ref → base_ref` ref has no `overflowWrap`.

**Fix:** Put the code styling inside the clipping span, and let the tag shrink or ellipsize:
```tsx
<span style={{ minWidth: 0, maxWidth: '100%', display: 'inline-flex' }}>
  <ExternalText url={branch.exists ? branch.url : null} title={branch.ref}>
    <Text code>{branch.ref}</Text>
  </ExternalText>
</span>
```
- On the state tag wrapper, use `style={{ flex: '0 1 auto', minWidth: 0, maxWidth: '60%' }}`. Give the tag text `overflow: hidden; text-overflow: ellipsis`, with the full text kept in the existing tooltip.
- Add `overflowWrap: 'anywhere'` to `MetaLine`'s style.
- Verify by hand at 320 px with a 120-character branch.

## Info

### IN-01: The page test imports `app/` (an upward and deep import). Judgement: move it

**File:** `ui/src/pages/GitHubPage/GitHubPage.test.tsx:10`

**Issue:** `import { AppRouter } from '@/app/providers/router/AppRouter'` breaks two rules from a `pages/` file:
- The hard invariant `app → pages → …`: this import goes the other way.
- Barrel-only imports: it is a deep import.

It does not affect the shipped bundle. There is precedent (`BoardPage.test.tsx` and `KanbanBoard.test.tsx` import `@/app/providers/ThemeProvider`), and FSD lint is deferred (`eslint.config`), so nothing flags it. Still, the `/github route` describe block tests the router's `RequireLead` wiring, not `GitHubPage`. It also needs `vi.mock` stubs for `AppShell` and `MyWorkPage` to work at all.

**Fix:** Move the `describe('/github route')` block to `ui/src/app/providers/router/AppRouter.test.tsx` (or next to `RequireLead`), where importing `app/` is legal. Keep the page test on the page. Once moved, it is fine for that test to import `@/pages/GitHubPage`.

### IN-02: The bell's report-link guard accepts any `/report…` path, not just the report

**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:28-31`

**Issue:** `/^\/report(?:[?/]|$)/` accepts `/report/team` (lead-only, a 403 Result for members) and dot-segment paths like `/report/../users`. The browser normalises the latter to `/users` on `pushState`. Navigation stays in-app (`navigate` with an absolute path cannot leave the origin), and `link` is written only by the server. So this is not an open redirect. It is still looser than the lane rule (report_reminder → `/report` only).

**Fix:** Allow only the report route with an optional cycle key:
```ts
const REPORT_LINK = /^\/report(?:\?cycle=(?:current|previous|\d{4}-W\d{2}))?$/
const reportLinkOf = (n: Notification) =>
  typeof n.link === 'string' && REPORT_LINK.test(n.link) ? n.link : getRouteReport()
```

### IN-03: GitHub page and unmapped-panel error Alerts lack the spec body line

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:143-149`, `JobsCard.tsx:120-126`, `DeliveriesCard.tsx:103-109`, `ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx:110-122`

**Issue:** The UI-SPEC Core elements say "Error state (each surface) … body: Check your connection and try again." `DevelopmentPanel` and `TeamPage` include that `description`; these four Alerts show only the title.

**Fix:** Add `description="Check your connection and try again."` to each.

### IN-04: "Reviews requested" empty copy can be stale after a handle is set

**File:** `ui/src/pages/MyWorkPage/MyWorkPage.tsx:80`

**Issue:** `hasHandle` reads `auth.user.github_login`. That is refreshed only at boot or login, or when the `auth` tag is invalidated. `patchUser` invalidates `auth`, but `mapUnmappedAccount` does not (`entities/GitHub/api/cacheTags.ts:37-39`). A lead who maps an unmapped account to themselves keeps seeing "…once your lead adds your GitHub handle." The same goes for any member whose handle the lead sets mid-session, until they reload.

**Fix:** Add `'auth'` to `mapUnmappedAccount.invalidatesTags`. Or derive the flag from `/me/work`, for example by having the server return `has_github_handle`.

### IN-05: The Kanban badge row adds an empty Space item (stray 4 px gap) on PR-only cards

**File:** `ui/src/widgets/KanbanBoard/KanbanBoard.tsx:123-126`

**Issue:** `<Space size={4} wrap><TicketBadges/><PrBadge/></Space>`: `TicketBadges` returns null for a card that is neither mid-cycle nor carried. AntD's Space still wraps the element in a `.ant-space-item`, so the PR badge is offset by one gap. The nested Space also makes the cycle badges wrap as one block.

**Fix:** `{(t.added_mid_cycle || t.carry_count > 0) && <TicketBadges ticket={t} />}` inside the Space. Or use `Flex gap={4} wrap` with the same conditional.

### IN-06: The unmapped row's "last seen" day uses the browser's zone, not TEAM_TZ

**File:** `ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx:17-29`

**Issue:** Every other day label in the app is `formatTeamDay(serverDay, serverToday)` in TEAM_TZ. `seenDay` formats the timestamp in the browser's zone, so the same account can read "today" for one person and "yesterday" for another near midnight Moscow time. That is minor but inconsistent with the U-spec day rule.

**Fix:** Have the server return `last_seen_day` (TEAM_TZ) and `today`, or use `formatTimestamp(account.last_seen)`, which is an honest browser-local time.

### IN-07: The Scheduled jobs card can render an empty body, and its off-reason fallback guesses

**File:** `ui/src/widgets/GitHubStatus/JobsCard.tsx:33, 86-107`

**Issue:**
- If the server returns none of the three known jobs (a renamed job key, or a server/UI version skew during a deploy), `Rows` renders an empty card with no message.
- `state.off_reason ?? 'needs_token'` reports "Needs a GitHub token." for any disabled job that has no reason.

**Fix:** Render `<Text type="secondary">No scheduled jobs reported.</Text>` when no row matched. Use a neutral "Off." line when `off_reason` is null.

### IN-08: Resync all counts held tickets as "already up to date"

**File:** `ui/src/widgets/GitHubStatus/ResyncCard.tsx:18-19`

**Issue:** `ResyncResponse.held` lists tickets whose links point at a different status but were left alone (BLOCKED, WONTFIX, IDEA, DONE). They fall into `upToDate`. The single-ticket toast appends "GitHub doesn't move BLOCKED, WONTFIX, IDEA or DONE tickets." (`ResyncTicketButton.tsx:28`); the team result does not.

**Fix:** When `r.held.length > 0`, append `${plural(r.held.length, 'ticket')} left alone: GitHub doesn't move BLOCKED, WONTFIX, IDEA or DONE tickets.` and subtract them from `upToDate`.

### IN-09: The widget barrel exports internal copy that nothing outside the slice uses

**File:** `ui/src/widgets/GitHubStatus/index.ts:3`

**Issue:** `JOB_COPY` is exported from the slice's public surface but is not imported anywhere outside `widgets/GitHubStatus/`.

**Fix:** Drop the export. Tests inside the slice can import `./jobCopy` directly.

---

_Reviewed: 2026-11-08T08:01:16Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
