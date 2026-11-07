---
phase: 02-weekly-cycles-and-ticket-keys
reviewed: 2026-11-07T10:04:28Z
depth: standard
scope: ui (UI half of the phase 02 file scope; merged with the backend review by the orchestrator)
files_reviewed: 66
files_reviewed_list:
  - ui/openapi-config.mjs
  - ui/src/entities/Cycle/api/cacheTags.ts
  - ui/src/entities/Cycle/index.ts
  - ui/src/entities/Cycle/lib/planSkipReasonCopy.ts
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/lib/describeEvent.test.ts
  - ui/src/entities/Notification/lib/describeEvent.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Ticket/api/ticketApi.ts
  - ui/src/entities/Ticket/index.ts
  - ui/src/entities/Ticket/model/types.ts
  - ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.test.tsx
  - ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.tsx
  - ui/src/entities/Ticket/ui/TicketBadges/index.ts
  - ui/src/features/CloseCycle/CloseCycleButton.test.tsx
  - ui/src/features/CloseCycle/CloseCycleButton.tsx
  - ui/src/features/CloseCycle/index.ts
  - ui/src/features/CreateTicket/CreateTicketModal.tsx
  - ui/src/features/EditTicket/TicketSidebar.tsx
  - ui/src/features/EditTicket/TitleAndBody.tsx
  - ui/src/features/PlanCycle/PlanBar.tsx
  - ui/src/features/PlanCycle/PlanCandidates.tsx
  - ui/src/features/PlanCycle/PlanCycle.test.tsx
  - ui/src/features/PlanCycle/PlanReviewModal.tsx
  - ui/src/features/PlanCycle/index.ts
  - ui/src/features/PlanCycle/usePlanMode.ts
  - ui/src/features/TakeTicket/TakeButton.test.tsx
  - ui/src/features/TakeTicket/TakeButton.tsx
  - ui/src/features/TakeTicket/index.ts
  - ui/src/pages/CyclesPage/CyclesPage.test.tsx
  - ui/src/pages/CyclesPage/CyclesPage.tsx
  - ui/src/pages/TicketPage/TicketPage.test.tsx
  - ui/src/pages/TicketPage/TicketPage.tsx
  - ui/src/pages/TicketPage/ui/TicketCycleRow.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/ui/Markdown/Markdown.test.tsx
  - ui/src/shared/ui/Markdown/Markdown.tsx
  - ui/src/widgets/ActivityTimeline/ActivityTimeline.test.tsx
  - ui/src/widgets/ActivityTimeline/ActivityTimeline.tsx
  - ui/src/widgets/AppShell/AppShell.tsx
  - ui/src/widgets/CycleHistory/CycleHistory.test.tsx
  - ui/src/widgets/CycleHistory/CycleHistory.tsx
  - ui/src/widgets/CycleHistory/index.ts
  - ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx
  - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
  - ui/src/widgets/CycleTicketTable/sortTickets.ts
  - ui/src/widgets/Header/Header.test.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
  - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
  - ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/QuickOpen/QuickOpen.test.tsx
  - ui/src/widgets/QuickOpen/QuickOpen.tsx
  - ui/src/widgets/QuickOpen/index.ts
  - ui/src/widgets/QuickOpen/useQuickOpenShortcut.test.tsx
  - ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts
  - ui/src/widgets/RecentActivityPanel/RecentActivityPanel.test.tsx
  - ui/src/widgets/RecentActivityPanel/RecentActivityPanel.tsx
  - ui/src/widgets/TicketList/TicketList.test.tsx
  - ui/src/widgets/TicketList/TicketList.tsx
  - ui/src/widgets/UnassignedPanel/UnassignedPanel.tsx
  - ui/src/widgets/UnassignedPanel/index.ts
findings:
  critical: 1
  warning: 6
  info: 10
  total: 17
status: issues_found
---

# Phase 2: Code Review Report (UI)

**Reviewed:** 2026-11-07T10:04:28Z
**Depth:** standard
**Files Reviewed:** 66
**Status:** issues_found

## Summary

I reviewed the 66 UI files in the phase 02 scope against `CLAUDE.md` (FSD direction, barrels only, no feature-to-feature imports, generated client never hand-edited), `02-UI-SPEC.md` and `02-CONTEXT.md`. I read `ui/src/shared/api/generated/trackerApi.ts` only for API shapes. I checked library behaviour where a finding depends on it: react-router 7.14.2 param decoding, `@rc-component/select` active-option selection, the AntD 6.3.6 Button loading state, and how RTK Query invalidates tags on a rejected mutation.

What holds up:
- **XSS.** Quick-open snippets are split on the literal `<b>` / `</b>` markers into React text and `<Text strong>`. No HTML is parsed, and the `<img onerror>` held-out test covers it. `describeEvent`, the Markdown autolinks, the 404/invalid-ref copy and every title or snippet render as React text. I found no `dangerouslySetInnerHTML`.
- **Lead gating.** It holds. `usePlanMode().active` requires `selectIsLead`. Plan, Close, the review modal and the ticket-page Add/Remove links are all gated on `isLead`. A member with `?plan=1` gets nothing.
- **Take race.** `already_taken` refetches through `onConflict` before it warns. RTK also invalidates the array-form tags on a rejected mutation, so the ticket page refreshes as well.
- **Error codes.** Every code maps 1:1 to the UI-SPEC copy, apart from the gap in WR-UI-03.
- **`/tickets/:ref`.** The ref is parsed before any request, the URL is rewritten to the canonical key with `replace`, and `currentData` prevents a wrong-key rewrite.
- **FSD.** No new FSD violations or deep imports. The new features talk to each other through slots.

Main concerns:
1. `/cycles/:key` sends the decoded route param straight into the request path. A crafted link traverses to any API GET, and with no error boundary it blanks the whole SPA (CR-UI-01).
2. Apply is not bound to the request that was previewed, and a stale preview survives a week switch on the same page instance (WR-UI-01).
3. Pressing Enter in Quick open while a search is pending picks **New ticket “query”** (WR-UI-02).
4. An invalid or conflicting pick in the URL dead-ends Plan mode, and the `invalid_plan` code has no copy (WR-UI-03).

Scope note: the cycle filter's URL round-trip lives in `widgets/TicketFilterBar/*`, `pages/BoardPage` and `widgets/TicketListView`, which are not in this file list. I looked at them only for context and filed no findings against them.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-UI-01: `/cycles/:key` is a client-side path traversal and can crash the whole app

**File:** `ui/src/pages/CyclesPage/CyclesPage.tsx:127-133, 179-180` (with `ui/src/shared/const/router.ts:28` and the generated `getCycle` query `url: /cycles/${queryArg.cycle}`)
**Issue:** `const ref = param ?? 'current'` goes unvalidated into `useGetCycleQuery({ cycle: ref })`, and the generated query interpolates it into the path without encoding. React Router 7 decodes `%2F` in params (`memo2[paramName] = value.replace(/%2F/g, "/")`), so `/cycles/..%2Fhealth` yields `param = "../health"`. The request URL becomes `/api/v1/cycles/../health`, which `new Request()` normalizes to `GET /api/v1/health`. The same works for `..%2Ftickets`, `..%2F..%2F..%2Fmcp%2F` and any other same-origin GET, all sent with the victim's bearer token. The 200 JSON body is then treated as a `CycleDetailResponse`: `const { cycle, tickets, counts } = currentData` gives `cycle === undefined`, and `kindOf(cycle)` throws `TypeError: Cannot read properties of undefined (reading 'is_current')`. `ui/src` has no error boundary (no `ErrorBoundary` or `errorElement`), so the React root unmounts and the tab goes blank. Anyone can put such a link in a ticket body or comment (`[week](/cycles/..%2Fhealth)` passes rehype-sanitize). The traversal only reaches GETs, but it is still an unvalidated path built from user input, plus a one-click crash.
**Fix:** Validate the param before it reaches the API, and guard the response shape:
```tsx
const CYCLE_REF_RE = /^(current|next|\d{4}-W\d{2})$/i
const { key: param } = useParams<{ key?: string }>()
const ref = param ?? 'current'
const validRef = CYCLE_REF_RE.test(ref)
const { currentData, error, isError, refetch } = useGetCycleQuery({ cycle: ref }, { skip: !validRef })
if (!validRef) return <CycleNotFound refKey={ref} />   // the existing 404 Result
// ...
if (!currentData?.cycle) return <Spin />                // never destructure an unexpected body
```
Also wrap `getRouteCycle` / every generated path argument with `encodeURIComponent` where the caller can't vouch for the value. A top-level error boundary in `app/` would also stop one bad render from blanking the SPA.

## Warnings

### WR-UI-01: Apply is not bound to the previewed request, and a stale preview survives a week switch

**File:** `ui/src/pages/CyclesPage/CyclesPage.tsx:138, 196-206, 302-313`; `ui/src/features/PlanCycle/PlanReviewModal.tsx:79-84`
**Issue:** The preview is sent with `cycle.key`, `plan.add` and `plan.remove` as they were at that moment. Apply then sends the live props again (`cycle.key`, `add`, `remove`), not the previewed request. Two paths make them differ:
1. The preview mutation itself invalidates `'cycles'` (cacheTags.ts), so `getCycle({cycle:'current'|'next'})` refetches right after the preview. If the lazy close runs at that point (the Monday 00:00 MSK rollover, which `ensure_current` performs on that very GET), `current` / `next` resolve to the following week. The modal title switches to the new key over a list of items previewed for the old week, and **Apply plan** writes the picks into a week the lead never previewed.
2. `preview` is page state and is never cleared when the cycle or plan mode changes. `/cycles` and `/cycles/:key` are sibling routes with the same element type, so `CyclesPage` keeps its state across week switches. If the lead leaves while the modal is open (browser back, or `forbidden` flipping `selectIsLead` off), `open={planning && preview !== null}` hides the modal but keeps the preview. The next **Plan cycle**, on any week, pops the old preview open immediately. Apply then sends the new, empty picks to the new week and toasts "Plan applied." for changes that were never made.
**Fix:** Snapshot the request with the preview and apply exactly that snapshot. Drop it when the context changes:
```tsx
const [preview, setPreview] = useState<{ cycleKey: string; add: string[]; remove: string[]; result: PlanResult } | null>(null)
// review():
const body = { add: plan.add, remove: plan.remove }
const result = await previewPlan({ cycle: cycle.key, planRequest: { ...body, apply: false } }).unwrap()
setPreview({ cycleKey: result.cycle.key, ...body, result })
// PlanReviewModal apply(): planCycle({ cycle: preview.cycleKey, planRequest: { add: preview.add, remove: preview.remove, apply: true } })
useEffect(() => { setPreview(null) }, [cycle?.key, plan.active])
```
Also close the modal, with a toast, if `currentData.cycle.key !== preview.cycleKey`.

### WR-UI-02: Enter in Quick open while a search is pending opens "New ticket “query”"

**File:** `ui/src/widgets/QuickOpen/QuickOpen.tsx:170-173, 207`
**Issue:** While the 250 ms debounce or the request is pending, the options are `[statusRow(<Spin/>) (disabled), newQueryRow]`. With `defaultActiveFirstOption`, rc-select's `getEnabledActiveIndex(0)` skips disabled rows and re-picks the active row on every keystroke (effect deps `[memoFlattenOptions.length, searchValue]`). So the active row is always **New ticket “{query}”** until the results arrive. A user who types `login` and presses Enter, expecting the first hit, gets the create modal prefilled with "login" instead. Fast typists hit this every time, and the create modal is one more Enter or click away from an unintended ticket. No test covers it (`QuickOpen.test.tsx` always waits for results). The ref branch (lines 164-168) already avoids the same trap by rendering no rows while loading.
**Fix:** Make the New-ticket row inert while pending, so Enter does nothing until the results arrive:
```tsx
} else if (debounced !== text || (!search.currentData && !search.isError)) {
  options = [statusRow(<Spin size="small" />), { ...newQueryRow, disabled: true }]
```
Or render `options = []` with the Spin in `notFoundContent`, as the ref branch does. Add a test that types, presses Enter before the fetch resolves, and asserts no create modal opens.

### WR-UI-03: An invalid or conflicting pick in the URL dead-ends Plan mode, and `invalid_plan` has no copy

**File:** `ui/src/features/PlanCycle/usePlanMode.ts:8-18`; `ui/src/shared/api/getErrorCode.ts:15-38`
**Issue:** `parseKeys` keeps an unparseable ref "as typed" (`add=UL-42,foo`). The backend's `_plan_ids` rejects the whole request with 422 `invalid_ticket_key`, so every **Review changes** fails. The bad pick appears in no table, yet it counts in "{a} to add". The only way out is **Exit plan mode**, which discards every valid pick too. The same happens when a key is in both lists (`add=UL-5&remove=UL-5`): the server's `plan_cycle` raises 422 `invalid_plan`. `ERROR_COPY` has no `invalid_plan` entry (CLAUDE.md lists it as a contract code), so the lead sees "Something went wrong. Try again." and can't recover. Both states come from a pasted or edited link, which UI-SPEC U7 explicitly supports ("a pasted link keeps the pending picks").
**Fix:** In `parseKeys`, drop refs that `parseTicketRef` rejects. In `usePlanMode`, remove from `remove` any key that is also in `add`, so the "disjoint" rule holds for URL input too. Add copy for `invalid_plan` to `ERROR_COPY` and its test, for example: `"That plan can't be applied. A ticket can't be both added and removed, and each list takes at most 200 tickets."`

### WR-UI-04: Cmd+K inside the create modal can wipe the ticket being written

**File:** `ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts:31-40`; `ui/src/widgets/QuickOpen/QuickOpen.tsx:276-287`; `ui/src/features/CreateTicket/CreateTicketModal.tsx:52-65`
**Issue:** The global listener toggles Quick open no matter what has focus, including the open `CreateTicketModal`. Before this phase, Cmd+K meant "new ticket", so pressing it there is a likely habit. Quick open then opens on top. Picking either New-ticket row calls `setCreate({ open: true, title })`. If `title` differs from the current `defaultTitle` (for example, the modal was opened from **New ticket “foo”** and now from the plain **New ticket** row), the effect `[open, form, defaultArea, defaultStatus, defaultTitle]` re-runs with `open === true` and calls `form.resetFields()`. The title, description and assignees the user had entered are lost.
**Fix:** Ignore the shortcut while the create modal is open. Either pass `create.open` into the hook and skip toggling, or check `document.querySelector('.ant-modal-wrap:not(.quick-open)')`. Also reset the form only on the closed-to-open transition:
```tsx
const wasOpen = useRef(false)
useEffect(() => {
  if (open && !wasOpen.current) { form.resetFields(); form.setFieldsValue({ title: defaultTitle, ... }) }
  wasOpen.current = open
}, [open, defaultTitle, ...])
```

### WR-UI-05: **Apply plan** and **Review changes** have no in-flight guard, unlike Take and Close

**File:** `ui/src/features/PlanCycle/PlanReviewModal.tsx:79-92, 103-108`; `ui/src/pages/CyclesPage/CyclesPage.tsx:196-206`; `ui/src/features/PlanCycle/PlanBar.tsx:55`
**Issue:** `TakeButton` and `CloseCycleButton` deliberately use a `useRef` guard ("stops a double click before the loading state renders", the 01-UI-REVIEW lesson). `apply()` and `review()` rely only on the mutation's `isLoading` reaching the AntD Button. There is a worse window too: after a successful apply, `onApplied` sets `preview` to null, and the modal plays its close animation with **Apply plan** still mounted, enabled and `applying === false`. A second click in that window sends `planCycle({ add: [], remove: [], apply: true })`, because `plan.exit()` has already cleared the URL. A quick double click before the re-render resends the full body. The server is idempotent, but the lead sees a second "Plan applied." toast, and on a resend a false "N changes were skipped because those tickets changed in the meantime." warning. A double **Review changes** fires two previews.
**Fix:** Add the same ref guard the other features use, and make apply a no-op once the preview is gone:
```tsx
const inFlight = useRef(false)
const apply = async () => {
  if (inFlight.current || !preview) return
  inFlight.current = true
  try { /* ... */ } finally { inFlight.current = false }
}
```

### WR-UI-06: Deleting a ticket leaves the Cycles page, the Unassigned card and the dashboard stale

**File:** `ui/src/entities/Ticket/api/ticketApi.ts:60-66`
**Issue:** This phase added `'cycles'` (and `Dashboard`) invalidation to `createTicket`, `patchTicket` and `bulkPatchTickets`, but not to `deleteTicket`, which `widgets/BulkActions` exposes. After a bulk delete on a list page, a cached `getCycle` / `cycleUnassigned` result (kept 60 s) is served when the user opens `/cycles`. It still shows the deleted ticket in the table, counts it in the count line, and offers **Take** on it. Take then fails with `not_found` ("We couldn't find that. It may have been deleted.").
**Fix:**
```ts
invalidatesTags: (_r, _e, id) => [
  { type: 'Ticket', id },
  { type: 'TicketList', id: 'LIST' },
  { type: 'Dashboard', id: 'ME' },
  'cycles',
],
```

## Info

### IN-UI-01: Previews invalidate every ticket and cycle cache

**File:** `ui/src/entities/Cycle/api/cacheTags.ts:14-20`
**Issue:** The array-form `invalidatesTags` fires for `planCycle({ apply: false })` and `closeCycle({ confirm: false })` too, even though a preview writes nothing. Each preview refetches the 200-row candidates list, the cycle detail, both label cycles, the dashboard and every cached `getTicket`. This is also what makes WR-UI-01 (1) possible.
**Fix:** Use the function form: `invalidatesTags: (_r, _e, arg) => (arg.planRequest.apply ? [...TICKET_TAGS] : [])`, and the same with `arg.closeCycleRequest.confirm` for close.

### IN-UI-02: The Markdown autolink rewrites the user's `#42` into `UL-42`

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:66-69`
**Issue:** Linking `#42` predates this phase, but the link text is now `formatTicketKey(id)`. So "fixed in #42", which may be a GitHub PR number (Phase 4 integrates GitHub), displays as "UL-42", and the text the author wrote silently changes.
**Fix:** Render the matched text (`m[0]`) as the link label and keep the canonical href. Or autolink only `UL-n`.

### IN-UI-03: Dead or unused API surface

**File:** `ui/src/features/PlanCycle/usePlanMode.ts:63-75` (`setRemove`, `toggleAdd`, `clear`: no non-test callers); `ui/src/entities/Notification/lib/describeEvent.ts:13-23, 58` (every `KIND_LABEL` key has its own `case`, so the fallback lookup is never hit for them); `ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx:15` (`AssigneeList` exported but used only in the same file).
**Fix:** Remove them, or stop exporting them.

### IN-UI-04: Stale comment in the codegen config

**File:** `ui/openapi-config.mjs:15-18`
**Issue:** It lists the cycle handler names as `getCycle, listCycles, cycleHistory, closeCycle`. Codegen also generates `planCycle`, `cycleUnassigned` and `takeTicket` under the `cycles` tag. A future hand-written `takeTicket` in `entities/Ticket` would collide.
**Fix:** Update the list.

### IN-UI-05: Negative tests rely on short fixed sleeps

**File:** `ui/src/features/PlanCycle/PlanCycle.test.tsx:253`, `ui/src/pages/CyclesPage/CyclesPage.test.tsx:501, 517`, `ui/src/pages/TicketPage/TicketPage.test.tsx:114`, `ui/src/features/CloseCycle/CloseCycleButton.test.tsx:144`
**Issue:** Each asserts "no request was sent" after `setTimeout(r, 20–30)`. On a slow CI runner the request could be sent after the wait, and the test would still pass.
**Fix:** Flush with `await act(async () => {})` plus a check of the RTK query state (`skip`, or `isUninitialized`), or use fake timers.

### IN-UI-06: The canonical ticket-URL rewrite drops the query string and hash

**File:** `ui/src/pages/TicketPage/TicketPage.tsx:48-52`
**Issue:** `navigate(getRouteTicket(data.key), { replace: true })` turns `/tickets/42?x#comment-7` into `/tickets/UL-42`, so a future deep link to a comment would lose its anchor on old-style URLs.
**Fix:** `navigate({ pathname: getRouteTicket(data.key), search: location.search, hash: location.hash }, { replace: true })`.

### IN-UI-07: Switching weeks in Plan mode silently discards the picks

**File:** `ui/src/pages/CyclesPage/CyclesPage.tsx:243-266`
**Issue:** The Segmented and the Past-cycles Select stay active in Plan mode and navigate without `?plan&add&remove`. **Exit plan mode** asks "Discard your plan changes?", but the week switch, which sits right next to it, drops the same picks without asking. UI-SPEC accepts that for leaving the page, but this is inside the page.
**Fix:** Disable the selector while `planning`, or run it through the same discard confirm.

### IN-UI-08: Plan candidates are silently truncated at 200

**File:** `ui/src/features/PlanCycle/PlanCandidates.tsx:22, 40-43`
**Issue:** `limit: 200` is never compared with `data.total`. Past 200 open tickets outside a cycle, the rest are invisible, and a key search can't find them ("No tickets match").
**Fix:** When `data.total > data.items.length`, show a secondary line ("Showing 200 of N. Search by key to find others.") or send `q` to the server.

### IN-UI-09: `CycleHistory` reads `data`, not `currentData`

**File:** `ui/src/widgets/CycleHistory/CycleHistory.tsx:42, 124`
**Issue:** The page uses `currentData` so that one week is never shown under another's title (see the comment at `CyclesPage.tsx:131-132`). `CycleHistory` uses `data`, so when the page stays mounted (the cycle detail is cached) and the key changes, the previous week's tabs and counts show under the new week until the fetch lands.
**Fix:** `const { currentData: data, isLoading, isError, refetch } = useCycleHistoryQuery(...)`. Show `loading` while `!data`.

### IN-UI-10: An existing feature-to-feature import in a file this phase touched

**File:** `ui/src/features/EditTicket/TitleAndBody.tsx:5` (`import { MarkdownEditor } from '@/features/MarkdownEditor'`); also `ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx:7` imports `@/app/providers/ThemeProvider` (a test only).
**Issue:** This phase added the `actions` / `meta` slots to `TitleAndBody` specifically because "a feature must not import another feature". The same file already breaks that rule. The import predates this phase.
**Fix:** Move `MarkdownEditor` to `shared/ui`, or pass the editor in as a slot from `pages/TicketPage`. Track it if it's out of scope for this phase.

---

_Reviewed: 2026-11-07T10:04:28Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
