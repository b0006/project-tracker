---
phase: 03-friday-report-and-team-dashboard
reviewed: 2026-11-07T21:22:33Z
depth: standard
files_reviewed: 30
files_reviewed_list:
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/app/providers/router/RequireLead.tsx
  - ui/src/entities/Cycle/api/cacheTags.ts
  - ui/src/entities/Team/api/cacheTags.ts
  - ui/src/entities/Team/index.ts
  - ui/src/entities/Team/lib/progressFill.ts
  - ui/src/entities/Team/model/types.ts
  - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
  - ui/src/entities/Team/ui/CycleProgressCard/index.ts
  - ui/src/entities/Team/ui/StuckTag/StuckTag.tsx
  - ui/src/entities/Team/ui/StuckTag/index.ts
  - ui/src/pages/MyWorkPage/MyWorkPage.tsx
  - ui/src/pages/MyWorkPage/index.ts
  - ui/src/pages/TeamPage/TeamPage.tsx
  - ui/src/pages/TeamPage/index.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/formatTeamDay.ts
  - ui/src/shared/lib/formatTimestamp.ts
  - ui/src/widgets/AppShell/AppShell.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/MyWork/MyCycleTicketsPanel.tsx
  - ui/src/widgets/MyWork/ReportStatusCard.tsx
  - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
  - ui/src/widgets/MyWork/index.ts
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/src/widgets/TeamView/PersonCard.tsx
  - ui/src/widgets/TeamView/SpecProgressPanel.tsx
  - ui/src/widgets/TeamView/StuckPanel.tsx
  - ui/src/widgets/TeamView/TeamTicketRow.tsx
  - ui/src/widgets/TeamView/index.ts
findings:
  critical: 1
  warning: 5
  info: 7
  total: 13
status: issues_found
---

# Phase 03: Code Review Report (UI part 2: Team, My work, phone shell, routing)

**Reviewed:** 2026-11-07T21:22:33Z
**Depth:** standard
**Files Reviewed:** 30
**Status:** issues_found

## Summary

I reviewed the Team page and person cards, My work and its three cards, the `entities/Team` slice, `formatTeamDay` / `formatTimestamp`, the phone app shell (AppShell / Header / Sidebar Drawer), the router and `RequireLead`, and the RTK cache tags. To check the cache and a11y claims I also read the code these files call: `entities/Ticket/api/ticketApi.ts`, `entities/Notification/api/notificationApi.ts`, `features/TakeTicket/TakeButton.tsx`, `shared/api/rtkApi.ts`, `AuthGuard.tsx`, AntD 6.3.6 `Progress`/`Drawer`, and RTK Query 2.11.2 defaults.

These parts are sound:
- **D-14:** no per-person counts, percentages, sorting or "idle". The server order is kept, and "Free" is a calm lime tag.
- **Take:** it appears only on my own card (`renderTake` is passed only when `isMe`), and `onConflict` is awaited before the warning.
- **`formatTeamDay`:** it uses pure UTC math on `YYYY-MM-DD` strings, never the browser time zone, rejects rolled-over dates, and handles month and year boundaries.
- **Routing:** `/` is an exact match. `/dashboard` redirects with `replace`. `/report/team` sits behind `RequireLead` with its own copy.
- **Sidebar highlight:** exact match for `/`, prefix match for the rest.
- **FSD direction:** imports only go app → pages → widgets → features → entities → shared.
- **People-written text:** names, titles and excerpts render as React text only.

The main defect is cache freshness on the Team page. Ticket writes never invalidate the `team` tag, and refetch-on-focus is not enabled anywhere. Interaction Contract 4 and the TeamPage comment both assume it is. So `/team` shows the old state after your own edits. There are also smaller a11y and robustness issues.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: Team page shows stale data after the user's own ticket edits (ticket writes never invalidate `team`)

**File:** `ui/src/pages/TeamPage/TeamPage.tsx:45`, `ui/src/widgets/TeamView/SpecProgressPanel.tsx:50` (cause: `ui/src/entities/Ticket/api/ticketApi.ts:44-77`)
**Issue:** `useTeamStatusQuery()` and `useSpecProgressQuery()` use the RTK defaults: `keepUnusedDataFor: 60`, no `refetchOnMountOrArgChange`, `refetchOnFocus: false`. Only `takeTicket`, `planCycle`, `closeCycle`, `markRead`, `markAllRead` and the report mutations invalidate `'team'`. `createTicket`, `patchTicket`, `deleteTicket` and `bulkPatchTickets` invalidate `'cycles'`, `'TicketList'` and `'Dashboard'`, but not `'team'`.

Concrete path:
1. On `/team`, open my in-progress UL-5 and set it to DONE (or IN_REVIEW, or BLOCKED, or reassign it).
2. Press Back within 60 s.
3. The cached team status renders with no new request.

Result:
- UL-5 is still under "In progress".
- I don't get the Free tag or the suggested ticket.
- Cycle progress and Specs are stale.
- The Stuck panel still lists the ticket.

`entities/Cycle/api/cacheTags.ts:3-8` says outright that what changes who runs what must invalidate `'team'`, but the plain ticket writes, which change exactly that, were missed. My work hides the problem because it opts into `refetchOnMountOrArgChange: true` (`MyWorkPage.tsx:54-56`); the Team page has nothing similar. Per D-14, comments also move `last_active_on`, and comment mutations don't invalidate `'team'` either.

**Fix:** Add `'team'` to the ticket writes (and to the comment create/edit), and/or make the team page refetch on mount like My work:
```ts
// entities/Ticket/api/ticketApi.ts — createTicket, patchTicket, deleteTicket, bulkPatchTickets
invalidatesTags: [ { type: 'TicketList', id: 'LIST' }, { type: 'Dashboard', id: 'ME' }, 'cycles', 'team' ],

// pages/TeamPage/TeamPage.tsx (belt and braces, same rationale as MyWorkPage)
const { currentData: status, isError, refetch } = useTeamStatusQuery(undefined, { refetchOnMountOrArgChange: true })
```
Add a TeamPage test: patch a ticket, then remount, and the person card reflects the new status.

## Warnings

### WR-01: Refetch-on-focus is assumed by the contract and comments but never enabled

**File:** `ui/src/pages/TeamPage/TeamPage.tsx:44`, `ui/src/pages/MyWorkPage/MyWorkPage.tsx:51` (config: `ui/src/shared/api/rtkApi.ts:133-156`)
**Issue:** Interaction Contract 4 says "No polling on these pages … RTK refetch-on-focus is enough at this scale". The TeamPage comment says `currentData` keeps the cards "during a refetch (after Take, on focus)", and the MyWorkPage comment says "(after a mark-read, on focus)". But `refetchOnFocus` is not set in `createApi` or on any hook (grep finds no `refetchOnFocus` in `ui/src`), and the RTK default is `false`. `setupListeners(store.dispatch)` alone does not turn it on.

Teammates mostly change tickets over MCP. So a Team page left open in a tab never shows their changes until the user navigates away for more than 60 s or reloads. The documented way to stay fresh does not exist.

**Fix:** Pass `{ refetchOnFocus: true }` to `useTeamStatusQuery`, `useSpecProgressQuery` and `useGetMyWorkQuery`, or set `refetchOnFocus: true` in `createApi` if the whole app should behave this way. Add a test that dispatches `onFocus()` and expects a refetch.

### WR-02: Mark-read guard is released before the row leaves, so the row comes back clickable and can send a second request

**File:** `ui/src/widgets/MyWork/WaitingOnYouPanel.tsx:38-53`
**Issue:** `finally` clears both `inFlight` and `pending` as soon as the POST resolves. The row disappears only after the `'team'`-triggered `/me/work` refetch finishes, and `currentData` keeps the old list during that refetch. In that window:
- The spinner stops and the check button is enabled again on a row the user just marked.
- The row looks like the mark failed.
- A second click (or a click on the title link) sends another `POST /notifications/read` for the same id.

This contradicts the comment ("One request per row: … during a pending mark sends nothing more") and the spec's "the row leaves the list". On success, the guard should stay set until the item is gone from `items`.

**Fix:** Release the guard on failure only. On success, keep the id in `inFlight`/`pending` and prune ids no longer in `items`:
```ts
void markRead([id]).unwrap()
  .catch(() => { inFlight.current.delete(id); setPending((s) => { const n = new Set(s); n.delete(id); return n }) })
// and, when `items` changes, drop ids that are no longer present:
useEffect(() => { const live = new Set(items?.map((m) => m.notification_id)); /* delete ids not in live */ }, [items])
```

### WR-03: The phone Drawer only closes on menu navigation; Back/Forward leaves it open, and `navOpen` survives a breakpoint flip

**File:** `ui/src/widgets/AppShell/AppShell.tsx:31,44-59`
**Issue:**
- **Back/Forward:** the Drawer closes only through `Sidebar`'s `onNavigate`/`onClose` and Esc/mask. Any other navigation leaves it open over the new page, most often the Android hardware/gesture Back button while the Drawer is open, but also browser Forward or a programmatic `navigate()`. The contract says "closes on navigation", not "closes on menu click".
- **Breakpoint flip:** `navOpen` is never reset when `isPhone` turns false. Open the Drawer, rotate a tablet or phone to landscape (at or above `md`, which unmounts the Drawer), rotate back, and the Drawer pops open by itself.

**Fix:** Close on every location change and when leaving phone width:
```ts
const { pathname } = useLocation()
useEffect(() => { setNavOpen(false) }, [pathname, isPhone])
```
(or `open={isPhone && navOpen}` plus the pathname effect). Add a test: open the Drawer, `history.back()` / navigate programmatically, and expect the Drawer closed.

### WR-04: `StuckTag`'s aria-label sits on a generic `<span>` and is not reliably announced

**File:** `ui/src/entities/Team/ui/StuckTag/StuckTag.tsx:19-27`
**Issue:** AntD `Tag` renders a plain `<span>` (generic role). ARIA 1.2 prohibits naming the generic role, so screen readers widely ignore `aria-label` there. They read the content instead: the icon's own `role="img" aria-label="hourglass"`, then "Stuck · 5 days". The meaning that UI-SPEC §6 requires ("No status change for 5 days", because the tag is not focusable and the tooltip is unreachable) is lost for AT users. Tests that use `getByLabelText` still pass, because testing-library does not apply the ARIA prohibition, so the gap is invisible in CI.

**Fix:** Give the tag a role that can be named, or put the meaning in visually hidden text:
```tsx
<Tag role="img" aria-label={meaning} ...>{`Stuck · ${plural(days, 'day')}`}</Tag>
// or keep the tag aria-hidden and add <span className="sr-only">{meaning}</span>
```

### WR-05: Progress bars expose a percentage to assistive tech, against the "never a percentage" rule

**File:** `ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx:44-50`, `ui/src/widgets/TeamView/SpecProgressPanel.tsx:27-35`
**Issue:** AntD 6.3.6 `Progress` renders `role="progressbar" aria-valuenow={percent} aria-valuemin=0 aria-valuemax=100` (`antd/es/progress/progress.js:180-183`). Screen readers announce the value, e.g. "This week: 12 of 30 tickets done, progress bar, 40%". `progressFill.ts:3-7` and D-16/D-17/U15 say the done-of-total figure is never shown as a percentage because "a percentage reads like a score". Sighted users never see one, but AT users hear one on every bar.

**Fix:** Pass `aria-valuetext` so AT reads the count instead of the percent. Extra `aria-*` props are spread onto the root:
```tsx
<Progress {...progressFill(done, total)} aria-label={`This week: ${line}`} aria-valuetext={line} ... />
<Progress ... aria-valuetext={`${row.closed} of ${row.total} closed`} />
```

## Info

### IN-01: Post-login, change-password and error-boundary navigations still target `/dashboard`

**File:** `ui/src/app/providers/router/AuthGuard.tsx:101`, `ui/src/features/AuthByCredentials/LoginForm.tsx:50`, `ui/src/pages/LoginPage/LoginPage.tsx:43`, `ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx:31`, `ui/src/features/UserAdminActions/UserAdminActions.tsx:126`, `ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx:35`
**Issue:** Interaction Contract 1 says the `getRouteDashboard` callers move to `getRouteRoot`. Only `RequireLead` moved. The rest still work through the `/dashboard` → `/` redirect (`AppRouter.tsx:63`), but every default landing now takes an extra hop through a route that exists only for old bookmarks.
**Fix:** Replace these with `getRouteRoot()` and keep `getRouteDashboard` only for the redirect route.

### IN-02: A failed mark-read is swallowed silently

**File:** `ui/src/widgets/MyWork/WaitingOnYouPanel.tsx:44`
**Issue:** `.catch(() => {})` drops every error, including a network failure. The spinner stops and the row stays, with nothing telling the user it failed. The spec only asks for no toast on success.
**Fix:** On failure, show `message.error(errorMessage(getErrorCode(e)))` (the TakeButton pattern).

### IN-03: `entities/Team/api/cacheTags.ts` is a no-op module

**File:** `ui/src/entities/Team/api/cacheTags.ts:8`
**Issue:** `trackerApi.enhanceEndpoints({ endpoints: {} })` does nothing, and it is imported for side effects from `entities/Team/index.ts:1`. Its comment says no enhancement is needed. CR-01 shows the actual gap is on the write side.
**Fix:** Delete it, or make it the place that documents which writes must invalidate `'team'`, including the ticket writes from CR-01.

### IN-04: Duplicate ticket row in `MyCycleTicketsPanel`

**File:** `ui/src/widgets/MyWork/MyCycleTicketsPanel.tsx:29-65`
**Issue:** `TicketRow` re-implements `widgets/TeamView/TeamTicketRow` with the same flex, border, key, link and ellipsis, plus a priority tag and a done colour. The two will drift, for example if Interaction Contract 8 changes. Same-layer widget imports are banned by the UI-SPEC FSD table, which is why it was copied.
**Fix:** Move `TeamTicketRow` to `entities/Team/ui` (presentational, like `CycleProgressCard`) with a `muted` prop, and use it in both widgets.

### IN-05: `already_taken` refetches the team twice

**File:** `ui/src/pages/TeamPage/TeamPage.tsx:48`
**Issue:** RTK Query 2.11 invalidates a mutation's tags on `rejectedWithValue` as well as on success (`invalidationByTags.ts:35-37`). So a 409 from `takeTicket` already refetches `'team'` (plus the ticket, list, dashboard and notification tags), and `onConflict={refetch}` starts a second request. It is harmless but wasteful, and the comment "a successful take invalidates the 'team' tag" understates it.
**Fix:** Keep `onConflict` (it orders the refetch before the warning), but note that the invalidation also fires on error, or make the Cycle `takeTicket` tags a function that returns `[]` on error.

### IN-06: The phone nav trigger and Drawer have no state and no accessible name

**File:** `ui/src/widgets/Header/Header.tsx:66`, `ui/src/widgets/AppShell/AppShell.tsx:50-57`
**Issue:** The "Open navigation" button has no `aria-expanded`/`aria-controls`. The Drawer has `title={null}`, so its `role="dialog"` has no name. The inner `<nav aria-label="Navigation">` only partly makes up for that.
**Fix:** Pass `aria-expanded={navOpen}` to the button, and add `aria-label="Navigation"` to the Drawer (or a visually hidden title).

### IN-07: An entity imports another entity at runtime

**File:** `ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx:3`
**Issue:** `entities/Team` imports `formatCycleRange` from `@/entities/Cycle`. The import goes through the slice's index, so it is consistent with existing type-only cross-imports (`entities/Dashboard`, `entities/Ticket`). Strict FSD still discourages same-layer runtime cross-imports, and ESLint boundary rules are deferred, so nothing stops this pattern from growing.
**Fix:** Move the pure `formatCycleRange` to `shared/lib`, or record the entity-to-entity allowance in the pattern library.

---

_Reviewed: 2026-11-07T21:22:33Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
