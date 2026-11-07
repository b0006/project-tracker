---
phase: 03-friday-report-and-team-dashboard
reviewed: 2026-11-07T00:00:00Z
depth: standard
iteration: 2
diff_base: 4aeaf62
files_reviewed: 53
files_reviewed_list:
  - api/src/api/v1/reports.py
  - api/src/core/report_format.py
  - api/src/mcp_server/tools/reports.py
  - api/src/mcp_server/tools/team.py
  - api/src/schemas/__init__.py
  - api/src/schemas/report.py
  - api/src/services/cycle_service.py
  - api/src/services/report_service.py
  - api/src/tests/test_mcp.py
  - api/src/tests/test_mcp_reports.py
  - api/src/tests/test_report_format.py
  - api/src/tests/test_reports.py
  - api/src/tests/test_reports_draft.py
  - ui/src/app/providers/ErrorBoundary/AppErrorBoundary.test.tsx
  - ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx
  - ui/src/app/providers/router/AuthGuard.test.tsx
  - ui/src/app/providers/router/AuthGuard.tsx
  - ui/src/entities/Comment/api/commentApi.test.ts
  - ui/src/entities/Comment/api/commentApi.ts
  - ui/src/entities/Report/api/cacheTags.ts
  - ui/src/entities/Report/lib/reportStatusCopy.ts
  - ui/src/entities/Team/Team.test.tsx
  - ui/src/entities/Team/api/cacheTags.ts
  - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
  - ui/src/entities/Team/ui/StuckTag/StuckTag.tsx
  - ui/src/entities/Ticket/api/ticketApi.test.ts
  - ui/src/entities/Ticket/api/ticketApi.ts
  - ui/src/features/AuthByCredentials/LoginForm.tsx
  - ui/src/features/EditReport/EditReport.test.tsx
  - ui/src/features/EditReport/ReportEditor.tsx
  - ui/src/features/EditReport/SubmitReportModal.tsx
  - ui/src/features/EditReport/useReportAutosave.ts
  - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
  - ui/src/pages/LoginPage/LoginPage.tsx
  - ui/src/pages/MyWorkPage/MyWorkPage.test.tsx
  - ui/src/pages/MyWorkPage/MyWorkPage.tsx
  - ui/src/pages/ReportPage/ReportPage.test.tsx
  - ui/src/pages/ReportPage/ReportPage.tsx
  - ui/src/pages/TeamPage/TeamPage.test.tsx
  - ui/src/pages/TeamPage/TeamPage.tsx
  - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx
  - ui/src/pages/TeamReportPage/TeamReportPage.tsx
  - ui/src/widgets/AppShell/AppShell.test.tsx
  - ui/src/widgets/AppShell/AppShell.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx
  - ui/src/widgets/MyTicketsPanel/index.ts
  - ui/src/widgets/MyWork/MyWork.test.tsx
  - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
  - ui/src/widgets/TeamView/SpecProgressPanel.tsx
  - ui/src/widgets/TeamView/TeamView.test.tsx
findings:
  critical: 0
  warning: 4
  info: 4
  total: 8
status: issues_found
---

# Phase 3: Code Review Report, iteration 2 (the review fixes)

**Reviewed:** 2026-11-07
**Depth:** standard. I checked the fix diff `4aeaf62..HEAD`, followed the call paths across REST, MCP and the UI, and read the RTK Query 2.11.2 hook source. I also ran one RTK experiment outside the repo; see WR-01.
**Files Reviewed:** 53
**Status:** issues_found

## Summary

I re-checked every critical and warning finding from `03-REVIEW-api.md`, `03-REVIEW-ui1.md` and `03-REVIEW-ui2.md` against the code at HEAD:
- **Resolved:** 12 of the 14 entries in the table below.
- **Partly resolved:** 2.
  - **UI1-CR-01:** the reported repro is fixed by the cache patch. The second guard, "wait for the fresh copy on mount", does not work (WR-01).
  - **UI2-WR-03:** Back now closes the Drawer, but Back then Forward reopens it (WR-02).

The fixes did not add any blocker. I found four new warnings. Two are in the parts of the fixes listed above. The other two are gaps the fixes left open:
- the Regenerate button is not part of the submit freeze (WR-03);
- the new API 422 for future weeks is not mapped in the UI (WR-04).

The API side is clean:
- **Regenerate `revision` contract:** consistent across REST, MCP, the service, the generated client and the editor. REST requires the body. The MCP adapter refuses `regenerate=true` without `revision`. The service checks ownership, then the editable week, then the revision.
- **`resolve_report_cycle`:** the 422 check runs after the current and previous checks, so the "previous after an early close" case still works. Tuple order on `(iso_year, iso_week)` is correct.

## Verification of the original findings

| Finding | Verdict | Evidence |
|---|---|---|
| API-WR-01 IN_REVIEW lines for non-assignees | RESOLVED | `report_service.py:193-201`: the review query now has `Ticket.id.in_(_mine(user))`; `_moved_into` lost its actor branch. The test asserts that bob's draft is empty. |
| API-WR-02 regenerate without a revision check | RESOLVED | `regenerate_report` calls `_check_revision` after `_ensure_editable` (`report_service.py:512-516`). `draft_for` checks it before `_regenerate` (`:445-447`). The REST body `ReportRegenerateRequest` is required (`reports.py:181`). The MCP adapter refuses a missing revision (`tools/reports.py:74-78`). The UI reads `getRevision()` at confirm time (`ReportEditor.tsx:288`). |
| API-WR-03 next week labelled `past` | RESOLVED (UI side incomplete, see WR-04) | `cycle_service.py:381-384`: `parsed > (active.iso_year, active.iso_week)` gives 422 before the row lookup. Tests cover REST GETs, team drafts and MCP. |
| UI1-CR-01 remount from a stale cached draft | PARTLY RESOLVED | The repro in the review (your own edits, then the week toggle) is fixed by `saveReport.onQueryStarted`, which patches every cached `getMyReport` entry (`cacheTags.ts:17-33`). The other half, `refetchOnMountOrArgChange` plus the `settled` latch (`ReportPage.tsx:124-131`), does not wait for the fresh copy: see WR-01. The new remount test passes because of the cache patch, not the latch. |
| UI1-CR-02 submit used click-time text with the live revision | RESOLVED (gap: WR-03) | `onStart` runs synchronously before `prepare` (`SubmitReportModal.tsx:74`). `submittingRef` refuses changes before the read-only render (`ReportEditor.tsx:218-221`). `getRequest` reads `getValues()` after the flush (`:333`). `reset(..., {replaceValues:false})` no longer overwrites `valuesRef` (`useReportAutosave.ts:195-209`). The autosave timer is paused for the whole flow. |
| UI1-WR-01 unmount save bypassed single-flight and the failed-save case | RESOLVED | The cleanup now goes through `flush()`, which joins `runningRef` (`useReportAutosave.ts:155-167`). It also runs after a failed save, because the check is on `same(values, saved)`, not on `timerRef`. `onLeftUnsaved` shows a toast with Copy my text. |
| UI1-WR-02 week switch ignored a failed flush | RESOLVED | `ReportPage.tsx:139-153`: a `false` from the handle opens the danger confirm. The handle is `flush() \|\| isSaved()`, so a paused autosave with nothing unsaved does not ask. |
| UI1-WR-03 / UI2-WR-01 refetchOnFocus never enabled | RESOLVED | Added per hook: `useGetMyWorkQuery`, `useTeamStatusQuery`, `useSpecProgressQuery`, `useGetTeamReportQuery` (the last one also gets `refetchOnMountOrArgChange`). `getMyReport` is left out, correctly, because the editor ignores later copies. |
| UI2-CR-01 ticket and comment writes did not invalidate `team` | RESOLVED | `ticketApi.ts`: create, patch, delete and bulk now invalidate `'team'`; `commentApi.ts` does the same for add, edit and delete. In RTK 2.11, invalidating an entry with no subscriber removes it, so Back within 60 s refetches. |
| UI2-WR-02 mark-read guard released too early | RESOLVED (residual: IN-01) | `WaitingOnYouPanel.tsx:41-56`: the guard is released only in `.catch`, and the failure now shows a toast (also UI2-IN-02). |
| UI2-WR-03 Drawer stayed open on Back, reopened after rotation | PARTLY RESOLVED | Rotation is fixed (the `wasPhone` reset). A location change closes the Drawer. Back then Forward reopens it: see WR-02. |
| UI2-WR-04 StuckTag aria-label on a generic span | RESOLVED | `StuckTag.tsx:24`: `role="img"` with `aria-label`. |
| UI2-WR-05 progress bars announced a percentage | RESOLVED | `aria-valuetext` on both bars. AntD 6 spreads `restProps` onto the `role="progressbar"` root (`antd/es/progress/progress.js:180-184`). |

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: The "wait for the fresh copy" latch on the report page settles on the cached copy, so a remount can still start the editor from stale text

**File:** `ui/src/pages/ReportPage/ReportPage.tsx:124-131, 179, 196-203`
**Issue:** The latch is `if (!settled && currentData && !isFetching) setSettled(true)`. RTK Query 2.11.2 starts the mount request in a `useEffect`: `usePossiblyImmediateEffect` is `useEffect` unless `unstable__sideEffectsInRender` is set (`rtk-query-react.modern.mjs:121, 250-266`). So on the first render after a remount, a cached fulfilled entry has `isFetching === false` (`isFetching = currentState.isLoading`, `:149`). The latch settles during that render, and the editor mounts from the cached copy. The `refetchOnMountOrArgChange` answer then arrives at an editor that ignores later `report` props.

I confirmed this with a minimal RTK 2.11.2 + React 19 harness that uses the same latch: mount, fetch (server value 1), unmount, remount while the server is at 2. The latch mounted from **1**.

The comment at `:121-123` says the editor "waits for this fresh copy instead of a cached one that another writer (an AI client, another tab) may have moved on from". That is the case this does not cover. Within the 60 s `keepUnusedDataFor`, these paths still mount the old text and revision:
- the member edits or submits through `draft_weekly_report`/`submit_weekly_report`, or in another tab, then comes back to `/report`;
- the unmount save from a sidebar navigation is still on the wire when the member returns.

The first keystroke then gets 409 `stale_draft`, the text on screen is out of date, and the member has to use Reload draft. Nothing is lost, because the server's revision check holds, but the stated guarantee is not met, and the regression test does not tell the latch apart from the cache patch.
**Fix:** Settle only on an answer that this mount requested, for example by comparing the fulfilled timestamp with the mount time:
```tsx
const [mountedAt] = useState(() => Date.now())
const { currentData, fulfilledTimeStamp, ... } = useGetMyReportQuery({ cycle: cycleRef }, { refetchOnMountOrArgChange: true })
if (!settled && currentData && fulfilledTimeStamp !== undefined && fulfilledTimeStamp >= mountedAt) setSettled(true)
```
Add a test where the server's copy changes between the unmount and the remount without any editor save, for example a second `held` bump. It should expect the editor to show the server's new text and revision.

### WR-02: The phone Drawer reopens by itself on Back then Forward

**File:** `ui/src/widgets/AppShell/AppShell.tsx:35, 46, 52, 78`
**Issue:** `navOpen = isPhone && navOpenAt === location.key`. Back closes the Drawer only because the key differs; `navOpenAt` stays set. In `createBrowserHistory` (react-router 7), each entry's `key` is stored in `history.state` and restored on `popstate`. So the sequence open the Drawer at entry k1, Back (closes), Forward (back on k1) makes `navOpenAt === location.key` true again, and the Drawer pops open by itself. That contradicts the fix's own comment ("it never reopens by itself afterwards") and UI2-WR-03. An edge swipe back and forward on iOS Safari, or the browser buttons on a narrow desktop window, trigger it. The new test uses `MemoryRouter` and a forward link only, so it cannot catch this.
**Fix:** Clear the stored key when the location moves away, using the same render-phase pattern as `wasPhone`:
```tsx
const [seenKey, setSeenKey] = useState(location.key)
if (seenKey !== location.key) {
  setSeenKey(location.key)
  setNavOpenAt(null)
}
```
Add a test with `MemoryRouter initialEntries` and `navigate(-1)` / `navigate(1)` that expects the Drawer to stay closed.

### WR-03: Regenerate is not part of the submit freeze, so it can rewrite the frozen textareas and cause a self-made `stale_draft`

**File:** `ui/src/features/EditReport/ReportEditor.tsx:211-216, 274-296, 340-344`
**Issue:** During the submit flow the textareas are read-only and `setField` is refused, but the Regenerate button stays enabled and `replaceWith` calls `setValues` directly, which bypasses `submittingRef`. The window runs from the Submit click until the preview modal's mask covers the page (the flush plus the `confirm:false` round trip).

What happens in that window:
1. The member clicks Regenerate. Its `flush()` joins the running drain, and the confirm dialog opens next to the submit preview.
2. **Rebuild draft** sends revision R, succeeds, and moves the draft to R+1. The textareas now show the regenerated text while the submit preview still shows the old text.
3. **Submit report** in the preview sends the frozen `request.revision = R`, gets 409 `stale_draft`, and the editor shows "This draft changed somewhere else" for a conflict it caused itself.

This is the CR-02 failure class, reached through a second entry point.
**Fix:** Disable Regenerate for the whole submit flow, and refuse it in the handler as well:
```tsx
<Button key="regenerate" disabled={submitting} ... onClick={() => void regenerate()}>
// and in regenerate():
if (submittingRef.current) return
```

### WR-04: The new 422 for a future week shows as "Check your connection and try again", with a retry that can never work

**File:** `ui/src/pages/ReportPage/ReportPage.tsx:158-170`; `ui/src/pages/TeamReportPage/TeamReportPage.tsx:142, 155-172`; `ui/src/entities/Report/lib/parseReportCycleRef.ts:5-8`
**Issue:** API-WR-03 made any well-formed key after the active week (for example `/report?cycle=2026-W47`, or an old link to a planned week) return 422 `invalid_cycle_key`. `parseReportCycleRef` lets those keys through. Both pages handle only `not_found` specially, so they show the network-failure alert ("Couldn't load your report. Check your connection and try again.") with a Reload button that returns the same 422 every time.

The `parseReportCycleRef` comment ("`2026-W99` passes here and is a 404 there") is also out of date now: any key after the active week is 422. The API contract changed, but the UI copy was not updated.
**Fix:** Map `invalid_cycle_key` in both pages to the existing invalid-week state, without a retry:
```tsx
const invalid = isError && !currentData && getErrorCode(error) === 'invalid_cycle_key'
// render: <Alert type="warning" title="Reports exist only for this week and earlier."
//          action={<Button onClick={() => navigate(getRouteReport())}>Show this week</Button>} />
```
Use the same pattern on the team report page with `getRouteTeamReport()`, and update the `parseReportCycleRef` comment.

## Info

### IN-01: The mark-read guard is never released on success, so a failed `/me/work` refetch leaves a row spinning forever

**File:** `ui/src/widgets/MyWork/WaitingOnYouPanel.tsx:38-56`
**Issue:** After a successful POST, the id stays in `inFlight` and `pending` until the row leaves. If the `'team'` refetch fails (offline right after the mark), `currentData` keeps the row, and its button spins with no way to clear it until a remount. The suggested pruning of ids no longer in `items` was not added, so the sets also only grow.
**Fix:** Prune on `items` change, and release the guard when the refetch settles without removing the row, or simply after the mutation plus a refetch:
```ts
useEffect(() => { const live = new Set(items?.map((m) => m.notification_id)); for (const id of inFlight.current) if (!live.has(id)) inFlight.current.delete(id); setPending((s) => new Set([...s].filter((id) => live.has(id)))) }, [items])
```

### IN-02: `draft_weekly_report` is still annotated `idempotent_hint=True`, but `regenerate=true` is destructive and not idempotent

**File:** `api/src/mcp_server/tools/reports.py:50`
**Issue:** `regenerate=true` clears «Сложности» and bumps `revision`, so a repeat call with the same arguments now fails with `stale_draft`. An MCP client that trusts the hint may retry it, or approve it without asking. The annotation predates the fix, but the fix made the destructive mode explicit.
**Fix:** Drop `idempotent_hint`, or set `destructive_hint=True` to match what the tool can do.

### IN-03: The Team page does not refetch on mount, so teammates' MCP changes stay hidden on an in-app return within 60 s

**File:** `ui/src/pages/TeamPage/TeamPage.tsx:47-50`; `ui/src/widgets/TeamView/SpecProgressPanel.tsx:53-56`
**Issue:** Refetch on focus does not fire on in-app navigation, because the window never lost focus. Your own writes now invalidate `'team'`, but MCP writes by others do not. If you go to a ticket and come back within `keepUnusedDataFor`, the cached status renders with no request. My work and the team report opt into `refetchOnMountOrArgChange`; the Team page does not.
**Fix:** Add `refetchOnMountOrArgChange: true` to both team queries, as on `MyWorkPage`.

### IN-04: `draft_for` raises a bare `ValueError` for a missing revision

**File:** `api/src/services/report_service.py:435-436`
**Issue:** The guard is unreachable through the MCP adapter today. But a future caller (the CLI, Phase 4 workers) would get an unmapped exception, a 500 or a generic tool error, instead of an `AppError` code. The contract is that services raise `AppError`.
**Fix:** Raise `UnprocessableError("invalid_revision", "regenerate needs `revision`.")`, or make `revision` a required keyword when `regenerate=True` through an overload.

---

_Reviewed: 2026-11-07_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
