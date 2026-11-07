# Phase 02 Review Fix Report (merged)

Iteration 1. Scope: all 17 critical + warning findings in 02-REVIEW.md (3 critical, 14 warning), plus IN-UI-09. Result: 17/17 fixed (+1 info), each with a regression test. Backend 673→778 tests, UI 335→387 tests.

## Backend fixer


## UI fixer

---
phase: 02-weekly-cycles-and-ticket-keys
fixed_at: 2026-11-07T00:00:00Z
review_path: .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW.md
iteration: 1
findings_in_scope: 10
fixed: 10
skipped: 0
status: all_fixed
---

# Phase 02: Code Review Fix Report (UI pass + gap-pass UI warnings)

**Fixed at:** 2026-11-07
**Source review:** .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW.md
**Iteration:** 1
**Scope:** CR-UI-01, WR-UI-01..06, WR-GAP-01..03 (as assigned by the orchestrator), plus IN-UI-09 (cheap, same bug class as WR-GAP-01)

**Summary:**
- Findings in scope: 10, plus IN-UI-09 as an extra
- Fixed: 10 (+ IN-UI-09)
- Skipped: 0
- Tests: 335 at the start, 387 at the end, all passing. Lint has 0 problems, and the build passes.
- Every fix has a vitest regression test. For each one, I copied the fixed source files aside, restored the `HEAD` version, ran the new tests and saw them fail, then put the fixed files back. No stash, reset or checkout was used. The exceptions are listed under "Lock tests" below.

**Where verification ran:** in the main checkout. `workflow.use_worktrees` is `false`, so no worktree was created. Before every commit I ran the root-pin guard, `npm test`, `npm run build` and `npm run lint` in `ui/`. The backend was not touched, so pytest and ruff were not needed.

## Fixed Issues

### CR-UI-01: `/cycles/:key` path traversal and whole-app crash

**Files modified:** `ui/src/entities/Cycle/lib/parseCycleRef.ts` (new), `ui/src/entities/Cycle/index.ts`, `ui/src/pages/CyclesPage/CyclesPage.tsx`, `ui/src/shared/ui/ErrorBoundary/` (new), `ui/src/app/providers/ErrorBoundary/` (new), `ui/src/App.tsx`, `ui/src/shared/const/router.ts`, tests in `CyclesPage.test.tsx`, `TicketPage.test.tsx` and `AppErrorBoundary.test.tsx` (new)
**Commit:** 66a6a7e
**Applied fix:**
- **Key check before any request.** `parseCycleRef` accepts `^(current|next|\d{4}-W\d{2})$` in any case. It returns `current` or `next` in lower case, or the key with an upper-case `W`, and null for anything else. `CyclesPage` is now a thin wrapper: an invalid param renders the existing **Cycle not found** Result with **Go to this week**. The week view, and with it every query, mounts only for a valid ref, so `/cycles/..%2Fhealth` sends no request at all.
- **Response shape guard.** A 200 body without `cycle` shows the "Couldn't load this cycle." Alert instead of being destructured.
- **App error boundary.** `shared/ui/ErrorBoundary` is a small generic class boundary. `app/providers/ErrorBoundary/AppErrorBoundary` wraps it with the recovery screen: "Something went wrong on this page.", then "Reload the page to try again. Your saved work is not affected.", and the button **Reload page**. `App.tsx` mounts it inside `ThemeProvider` and around `AppRouter`.
- **Route builder.** `getRouteCycle` now applies `encodeURIComponent` to its key. Real keys are unchanged.
- **Ticket route.** `/tickets/:ref` already ran `parseTicketRef` before any query. I added a test that locks this in.
- **Tests:**
  - `/cycles/..%2Fhealth`, `..%2F..%2Fmcp%2F`, `abc` and `2026-W4` each show Not found and record zero requests.
  - A lowercase key is sent with an upper-case `W`.
  - A malformed 200 body shows the Alert.
  - A thrown render error shows the boundary, and **Reload page** reloads.
  - `/tickets/..%2Fhealth` (and two variants) sends no request.

### WR-UI-01: Apply not bound to the previewed request; stale preview survives a week switch

**Files modified:** `ui/src/features/PlanCycle/PlanReviewModal.tsx`, `ui/src/features/PlanCycle/index.ts`, `ui/src/pages/CyclesPage/CyclesPage.tsx`, tests
**Commit:** 96711b4
**Applied fix:**
- **Stored request.** The new exported type `PlanPreview` is `{cycleKey, add, remove, result}`. `review()` saves the exact request it sent together with the result. The modal no longer takes `cycle`, `add` or `remove` props: Apply sends `preview.cycleKey`, `preview.add` and `preview.remove` with `apply: true`, and the title uses `preview.cycleKey`.
- **Clearing.** The preview is dropped when the shown cycle key or `plan.active` changes. This uses the "adjust state during render" pattern, because the lint rule `react-hooks/set-state-in-effect` is on. The modal also opens only while `preview.cycleKey === cycle.key`.
- **Close animation.** The modal keeps the last preview on screen while it animates out.
- **Toast.** I did not add the reviewer's optional toast on a week change, because the clear happens during render. The modal simply closes and the picks stay in the URL.
- **Tests:**
  - A role flip away and back with the modal open does not reopen it.
  - When `current` rolls over to W47 on the refetch that the preview triggers, the preview is dropped, and no plan request goes to W47.

### WR-UI-02: Enter in Quick open while a search is pending opens "New ticket “query”"

**Files modified:** `ui/src/widgets/QuickOpen/QuickOpen.tsx`, `QuickOpen.test.tsx`
**Commit:** 01c63c7
**Applied fix:** A capture-phase `onKeyDownCapture` on the palette container swallows Enter while the search is pending, meaning inside the debounce or with the request in flight. The New-ticket row stays visible, as UI-SPEC requires ("the New-ticket row always present"), and a click on it still opens the create modal.

I did not take the reviewer's "disabled row" option. With every row disabled, rc-select's active index goes to -1, and it re-picks only when the row count changes. A no-hit result has the same two rows as the pending state, so Enter would then stop creating the ticket in the no-hit case.

Tests:
- Typing and then Enter, both inside the debounce and with the request in flight, opens nothing. After the results land, Enter opens the first hit.
- A click on the row while pending still works.

Note: UI-SPEC §7 says "no custom key handling beyond the global shortcut". This is the one exception.

### WR-UI-03: Invalid or conflicting URL picks dead-end Plan mode; `invalid_plan` has no copy

**Files modified:** `ui/src/features/PlanCycle/usePlanMode.ts`, `PlanBar.tsx`, `index.ts`, `ui/src/pages/CyclesPage/CyclesPage.tsx`, `ui/src/shared/api/getErrorCode.ts`, tests
**Commit:** 70e0bc3
**Applied fix:**
- **What is left out.** `usePlanMode` resolves the URL before anything is sent. Refs that `parseTicketRef` rejects are left out, and so is a key that appears in both `add` and `remove`, from both lists, because the link does not say which was meant. The hook returns `ignored: {invalid, conflicts}`.
- **Warning.** `PlanBar` shows a warning Alert titled "Some picks from the link were left out.", with one plain line per kind, for example `“foo” isn't a ticket key.` and `UL-5 was in both the add and the remove list. Pick it again to add or remove it.` Values are clipped to 40 characters, at most 5 are listed, and they render as text only.
- **Edits.** Every edit writes both lists back cleaned, so the warning goes away. The latest action wins: adding a key takes it off the remove list, and the other way round.
- **Copy.**
  - `invalid_plan`: "That plan can't be applied. A ticket can't be both added and removed, and each list takes at most 200 tickets."
  - `invalid_input`: "Some of the values sent aren't valid. Check them and try again."
- **Tests:** hook-level tests for invalid refs, conflicts and latest-wins; a page test showing the warning and a preview body with only the clean picks; the `invalid_plan` toast; and two new entries in the copy table.

### WR-UI-04: Cmd+K inside the create modal can wipe the ticket being written

**Files modified:** `ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts`, `ui/src/features/CreateTicket/CreateTicketModal.tsx`, tests (`CreateTicketModal.test.tsx` is new)
**Commit:** f1e0e69
**Applied fix:**
- **Shortcut.** While the palette is closed, the shortcut is ignored, and the key's default is left alone, if focus is inside `.ant-modal-wrap`, `.ant-modal`, `.ant-drawer` or `[role="dialog"]`. AntD traps focus inside its modals and drawers. Inside the palette itself, Cmd+K still closes it.
- **Form reset.** `CreateTicketModal` fills its defaults only on the closed-to-open transition, tracked with a ref inside the effect. A `defaultTitle` that changes while the modal is open no longer resets the form.
- **Not used.** I chose a focus check over a DOM query for open modals, because AntD keeps closing modal wraps in the DOM during the leave animation, and that would block the palette from reopening.
- **Tests:**
  - Cmd+K with focus in a modal or a drawer does nothing.
  - Cmd+K inside the palette still closes it.
  - A typed title survives a `defaultTitle` change.
  - Reopening the modal starts from the defaults again.

### WR-UI-05: No in-flight guard on Apply plan and Review changes

**Files modified:** `ui/src/features/PlanCycle/PlanReviewModal.tsx`, `ui/src/pages/CyclesPage/CyclesPage.tsx`, tests
**Commit:** 73b8587
**Applied fix:**
- **Guards.** Both actions now use a `useRef` guard plus their own loading state, the same pattern as TakeButton and CloseCycleButton.
- **Apply.** `apply()` is a no-op when there is no preview, while a request is in flight, or when this exact preview has already been applied. Apply plan is disabled when `preview` is null, which is the case while the modal animates out after a success.
- **Tests:** two clicks inside one `act()`, before the loading state renders, send exactly one preview, or exactly one apply. A click after a success sends nothing.

### WR-UI-06: Deleting a ticket leaves the Cycles page, Unassigned card and dashboard stale

**Files modified:** `ui/src/entities/Ticket/api/ticketApi.ts`, `ui/src/entities/Ticket/api/ticketApi.test.ts` (new)
**Commit:** 60295cd
**Applied fix:** `deleteTicket` now also invalidates `'cycles'` and `{type: 'Dashboard', id: 'ME'}`. Deviation from the orchestrator's note: `deleteTicket` is hand-written in `ticketApi.ts`, not generated, so the tags went there rather than into an `enhanceEndpoints` cache-tag file. I checked the other ticket mutations: create, patch and bulk patch already had these tags, and watch, unwatch and comments cannot change cycle membership. The test subscribes to `getCycle`, `cycleUnassigned` and a stand-in query with the Dashboard tag, then dispatches a delete and asserts all three refetch.

### WR-GAP-01: Board and lists render the previous filter's rows under the new error alert and while loading

**Files modified:** `ui/src/pages/BoardPage/BoardPage.tsx`, `ui/src/widgets/TicketListView/TicketListView.tsx`, `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx`, `ui/src/widgets/TicketList/TicketList.tsx`, tests (`TicketListView.test.tsx` and `MyBacklogPage.test.tsx` are new)
**Commit:** 37b1289
**Applied fix:**
- **Rows from `currentData` only.** All three pages render `currentData`. The board shows a Spin until the new args resolve.
- **Error state.** On the lists, an error renders the alert in place of the table, so there are no stale rows, total, pagination or selection.
- **Empty text.** The cycle empty text appears only once a result for these args has arrived.
- **Bulk selection.** `TicketList` keeps a selection only for rows on screen, so bulk actions cannot reach a previous query's tickets.
- **Paginator.** Only the paginator keeps the last total while the next page loads, so it doesn't collapse to page 1 during the fetch.
- **Tests:**
  - A failing filter shows the alert with no rows, checkboxes or match text (lists).
  - A failing first load with `?cycle=current` claims no empty result.
  - A pending filter shows no old rows (board and lists).
  - A selection disappears when the rows change.

### WR-GAP-02: Every 422 without a `code` dead-ends as "Check your connection"

**Files modified:** `ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx`, `TicketLoadAlert.test.tsx` (new), `BoardPage.tsx`, `TicketListView.tsx`, `MyBacklogPage.tsx`, `BoardPage.test.tsx`
**Commit:** e6b0ac8
**Applied fix:**
- `invalid_cycle_key` keeps its UI-SPEC warning, whose **Show all tickets** drops only the cycle.
- Any other 400 or 422 shows a warning: "This filter isn't valid.", then "Part of the page address isn't a value the filters accept.", with **Show all tickets**. This covers `invalid_input`, `invalid_ticket_key`, a 422 with no code, and a 400. The new `onClearAll` prop clears every URL param, so a bad `page` or `pageSize` has a way out too.
- **Reload tickets** stays only for network errors and 5xx (and any other non-4xx).
- I did not add the reviewer's optional `intParam` sanitising of `assignee_id`, `page` and `pageSize`. It overlaps IN-GAP-06, and the new escape already covers it.
- **Tests:** unit cases for each kind of error, and a board test that goes from `?assignee_id=abc&area=QA` to **Show all tickets** and lands on `/board`.

### WR-GAP-03: Board says "Nothing in this week's cycle yet." for a week that has tickets

**Files modified:** `ui/src/entities/Cycle/lib/useCycleLabels.ts`, `ui/src/pages/BoardPage/BoardPage.tsx`, `BoardPage.test.tsx`
**Commit:** 9980efd
**Applied fix:**
- **Counts.** `useCycleLabels` now also returns `currentCounts` and `nextCounts`, from the cached `GET /cycles/current|next`.
- **When the board says the week is empty.** The original Empty copy, and the lead's **Plan this week** / **Plan next week** link, show only when no other filter is set and the week's `counts.tickets` is 0.
- **Otherwise,** with no plan link:
  - with no other filter: "This week's cycle has no open tickets." / "Next week's cycle has no open tickets.";
  - with other filters: "No open tickets in this week's cycle match these filters." / "No open tickets in next week's cycle match these filters."
- **Unknown counts** (still loading, or the request failed) never claim the week is empty. If the board's list lands before the counts, the "no open tickets" line can show briefly before the week-empty copy replaces it.
- **Tests:** the existing board fixture now serves the cycle details. New tests cover an all-closed week, another filter, and next week.

### IN-UI-09 (extra): `CycleHistory` reads `data`, not `currentData`

**Files modified:** `ui/src/widgets/CycleHistory/CycleHistory.tsx`, `CycleHistory.test.tsx`
**Commit:** 543e384
**Applied fix:** It reads `currentData` and shows a Spin until the week's history arrives. Test: switching from W45 to a W44 that is still loading never shows W45's tabs.

## Other commits

- **c1b5f2b** `test(02)`: the existing full plan-flow test (pick → review → apply) takes about 2 s alone. It hit the 5 s default once under the parallel full run, so I gave it the same 15 s budget its sibling "Exit plan mode" test already has. Test-only change.
- **ad07362** `docs(02)`: a "Code-review fixes (web UI)" entry under 0.8.0 in `CHANGELOG.md`. It covers the error boundary and the key check, the Quick open Enter and Cmd+K behaviour, the filter error copy and stale-row fix, the Plan mode fixes, and delete refreshing the cycle views.

## Lock tests

These tests pass without the fix, because they lock in behaviour that was already correct:
- `/tickets/..%2Fhealth` sends no request: TicketPage already parsed the ref first.
- On the board, a failing new filter shows the alert alone: the board already rendered the alert in place of the board.
- "Opening again starts from the defaults" (CreateTicketModal).

## Notes for the verifier

- **FSD:** no new cross-slice or upward imports. `features/PlanCycle` exports `PlanPreview` and `PlanIgnored` through its barrel. The page imports `parseCycleRef` from the `entities/Cycle` barrel. `app` uses `shared/ui/ErrorBoundary`. The generated client was not touched.
- **UI-SPEC copy:** "Those filters aren't valid" became "This filter isn't valid.", as the orchestrator suggested. The new copy is in the CHANGELOG entry. UI-SPEC itself was not edited.
- **Not done:** the reviewer's optional `encodeURIComponent` on every generated path argument. That would need codegen or wrapper changes. The params that reach generated paths are now either validated (`/cycles/:key`) or come from the server.
- **Left in place:** the `Array.isArray(data.detail)` branch in `getErrorCode` is dead code for this API now, as the backend fixer noted. I left it.

---

_Fixed: 2026-11-07_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
