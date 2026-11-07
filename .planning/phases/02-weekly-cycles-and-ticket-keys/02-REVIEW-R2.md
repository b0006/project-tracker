---
phase: 02-weekly-cycles-and-ticket-keys
iteration: 2
reviewed: 2026-11-07T00:00:00Z
depth: standard
diff_base: 05672cb
scope: files changed by the iteration-1 code-review fix commits (05672cb..HEAD)
files_reviewed: 71
files_reviewed_list:
  - CHANGELOG.md
  - CLAUDE.md
  - _docs/MCP-SETUP.md
  - api/alembic/versions/0010_ticket_key_watermark.py
  - api/src/api/v1/comments.py
  - api/src/api/v1/cycles.py
  - api/src/api/v1/tickets.py
  - api/src/core/errors.py
  - api/src/export_openapi.py
  - api/src/main.py
  - api/src/mcp_server/serializers.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/cycles.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/models/__init__.py
  - api/src/models/ticket_key_watermark.py
  - api/src/schemas/cycle.py
  - api/src/schemas/ticket.py
  - api/src/services/ticket_service.py
  - api/src/tests/conftest.py
  - api/src/tests/test_cycles_plan.py
  - api/src/tests/test_label_caps.py
  - api/src/tests/test_mcp_untrusted.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_ticket_key_watermark.py
  - api/src/tests/test_ticket_keys.py
  - api/src/tests/test_ticket_patch_nulls.py
  - api/src/tests/test_ticket_ref_strict.py
  - api/src/tests/test_validation_errors.py
  - docs/ARCHITECTURE.md
  - ui/src/App.tsx
  - ui/src/app/providers/ErrorBoundary/AppErrorBoundary.test.tsx
  - ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx
  - ui/src/app/providers/ErrorBoundary/index.ts
  - ui/src/entities/Cycle/index.ts
  - ui/src/entities/Cycle/lib/parseCycleRef.ts
  - ui/src/entities/Cycle/lib/useCycleLabels.ts
  - ui/src/entities/Ticket/api/ticketApi.test.ts
  - ui/src/entities/Ticket/api/ticketApi.ts
  - ui/src/features/CreateTicket/CreateTicketModal.test.tsx
  - ui/src/features/CreateTicket/CreateTicketModal.tsx
  - ui/src/features/PlanCycle/PlanBar.tsx
  - ui/src/features/PlanCycle/PlanCycle.test.tsx
  - ui/src/features/PlanCycle/PlanReviewModal.tsx
  - ui/src/features/PlanCycle/index.ts
  - ui/src/features/PlanCycle/usePlanMode.ts
  - ui/src/pages/BoardPage/BoardPage.test.tsx
  - ui/src/pages/BoardPage/BoardPage.tsx
  - ui/src/pages/CyclesPage/CyclesPage.test.tsx
  - ui/src/pages/CyclesPage/CyclesPage.tsx
  - ui/src/pages/MyBacklogPage/MyBacklogPage.test.tsx
  - ui/src/pages/MyBacklogPage/MyBacklogPage.tsx
  - ui/src/pages/TicketPage/TicketPage.test.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/ui/ErrorBoundary/ErrorBoundary.tsx
  - ui/src/shared/ui/ErrorBoundary/index.ts
  - ui/src/widgets/CycleHistory/CycleHistory.test.tsx
  - ui/src/widgets/CycleHistory/CycleHistory.tsx
  - ui/src/widgets/QuickOpen/QuickOpen.test.tsx
  - ui/src/widgets/QuickOpen/QuickOpen.tsx
  - ui/src/widgets/QuickOpen/useQuickOpenShortcut.test.tsx
  - ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts
  - ui/src/widgets/TicketFilterBar/TicketLoadAlert.test.tsx
  - ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx
  - ui/src/widgets/TicketList/TicketList.test.tsx
  - ui/src/widgets/TicketList/TicketList.tsx
  - ui/src/widgets/TicketListView/TicketListView.test.tsx
  - ui/src/widgets/TicketListView/TicketListView.tsx
findings:
  critical: 1
  warning: 4
  info: 10
  total: 15
status: issues_found
---

# Phase 02: Code Review Report, iteration 2 (fix verification)

**Reviewed:** 2026-11-07
**Depth:** standard, plus runtime probes on a scratch SQLite file (migrated with `alembic upgrade head`) and a timing probe of `untrusted()`
**Files Reviewed:** 71 (the full list in the fix-diff file; also read for context: `core/db.py`, `core/ticket_keys.py`, `core/cycle_calendar.py`, `services/cycle_service.py` (plan path), `cli.py` (seed), `features/EditTicket/TicketSidebar.tsx`, `widgets/BulkActions`, the RTK Query rejected-refetch reducer)
**Status:** issues_found

## Summary

I re-ran the gates. Backend: 778 passed. UI: 387 passed, plus `tsc -b` and ESLint, both clean.

I probed these paths and they behave as the fix report claims:
- **Watermark.** Deleting the newest ticket and creating again gives a new key. 20 parallel REST creates on a file DB under BEGIN IMMEDIATE all return 201 with unique ids. Afterwards `high_water = MAX(id)` and FTS stays in sync. `cli seed` on a fresh DB seeds 5 tickets with the watermark at 5.
- **Patch nulls.** Explicit nulls in a PATCH are 422 `invalid_input`, and `due_date: null` still clears the date.
- **Long refs.** A 5000-digit ticket ref and a 3000-character cycle ref, in the path and in `?cycle=`, reach the parsers and get their domain codes.
- **Authz order.** A member gets 403 for a 300k-ref plan and for a bodyless close. A bodyless close by a lead previews. `[true]` is `invalid_ticket_key`.
- **UI field codes.** `username_invalid` and `password_too_short` still reach the UI. FastAPI's `msg` text never echoes the submitted value.

Every one of the 17 critical and warning findings is fixed for the defect as it was reported, and each has a regression test. The fixes did leave new problems:
- **CR-R2-01 (blocker).** The marker regex in `untrusted()`, which this fix rewrote, takes quadratic time. One ticket or comment body can freeze the single-process API for about 20 s every time an AI client reads it.
- **WR-R2-01.** The new label caps lock existing over-cap tickets out of label edits in the UI.
- **WR-R2-02.** The CR-API-01 fix has no data repair, so a `labels: null` row written before the deploy still causes a 500.
- **WR-R2-03.** The new error boundary never resets and has no exit except a reload.
- **WR-R2-04.** The `currentData` switch on the lists now hides valid rows when a background refetch fails.

## Verdicts on the iteration-1 findings

| ID | Verdict | Regression test |
|---|---|---|
| CR-API-01 | **resolved**. Null is rejected at the schema for PATCH, bulk and MCP. Rows stored before the fix are not repaired (WR-R2-02). | yes: `test_ticket_patch_nulls.py` (every field, PATCH and bulk, lists still readable), `test_validation_errors.py::test_null_patch_field_is_invalid_input` |
| CR-GAP-01 | **resolved**. The UPSERT…RETURNING runs inside the create transaction. REST, MCP and CLI all go through `ticket_service.create_ticket`, which is the only `Ticket(` construction. The FTS triggers are untouched (no batch mode). Ids deleted before 0010 are a documented limitation. | yes: `test_ticket_key_watermark.py` (4), `test_migrations.py` (0009→0010 with data, triggers, round trip). No concurrency test (my probe passed). |
| CR-UI-01 | **resolved**. `parseCycleRef` gates the week view before any query, a malformed 200 body is guarded, the app boundary is mounted, and `getRouteCycle` encodes. The only other `useParams` (TicketPage) already parsed. The boundary itself is weak (WR-R2-03). | yes: `CyclesPage.test.tsx` (traversal variants send zero requests, malformed body), `AppErrorBoundary.test.tsx`, `TicketPage.test.tsx` (lock) |
| WR-API-01 | **resolved**. Every schema 422 carries `{detail, code, errors}`. Plan list sizes and ref lengths are checked after `require_lead`. Close takes no body. Leftovers: IN-R2-03/04/05. | yes: `test_validation_errors.py` (11 tests), tightened `test_cycles_plan.py` / `test_ticket_keys.py` |
| WR-API-02 | **resolved** (residual risk accepted). The instructions now cover all people-written text, labels are capped, LABEL_CHANGE history is wrapped, and the guide is corrected. Labels and list titles are still plain, by design. The cap brought WR-R2-01. | yes: `test_mcp_untrusted.py` (instructions, label history), `test_label_caps.py` |
| WR-API-03 | **resolved for the marker bypass**: unterminated, separator and NFKC/format-character variants are all neutralised and tested. But the rewritten function is quadratic and must not ship as is (CR-R2-01). | yes: `test_mcp_untrusted.py` (variants, documented body, unchanged text, NFKC completeness). No worst-case timing test. |
| WR-API-04 | **resolved**. All three routes use `get_ticket_by_ref`, and the shared `REF_ROUTES` table drives both the 422 and the 404 tests. | yes: `test_ticket_keys.py` |
| WR-API-05 | **resolved**. `TicketRefInput = Any` passes the raw value to `parse_ticket_ref`, and the REST and MCP schemas are unchanged. | yes: `test_ticket_ref_strict.py` (REST, MCP via `call_tool` and direct) |
| WR-UI-01 | **resolved**. Apply sends the stored `PlanPreview`. The preview is dropped when the cycle key or `plan.active` changes, and the modal opens only while `preview.cycleKey === cycle.key`. I traced in-flight responses that land after a week switch or an exit: they stay hidden and are cleared on the next context change. | yes: `PlanCycle.test.tsx`, `CyclesPage.test.tsx` (role flip, rollover to W47) |
| WR-UI-02 | **resolved**. A capture-phase handler swallows Enter while the search is pending. Side effect: IN-R2-02. | yes: `QuickOpen.test.tsx` (debounce and in-flight, click still works) |
| WR-UI-03 | **resolved**. Invalid and conflicting picks are left out and reported, every edit cleans the URL, the latest action wins, and `invalid_plan` / `invalid_input` have copy. | yes: hook, page and copy-table tests |
| WR-UI-04 | **resolved**. Focus inside an overlay suppresses the shortcut, and the create form resets only on the closed-to-open transition (which also covers focus on `body`). | yes: `useQuickOpenShortcut.test.tsx`, `CreateTicketModal.test.tsx` |
| WR-UI-05 | **resolved**. Ref guards cover Review and Apply, Apply is a no-op once the preview is gone or already applied, and the button is disabled when `preview` is null. | yes: double-click-in-one-`act()` tests |
| WR-UI-06 | **resolved**. `deleteTicket` invalidates `'cycles'` and `Dashboard/ME`. | yes: `ticketApi.test.ts` |
| WR-GAP-01 | **resolved**. Every view renders `currentData`, an error replaces the table, and the selection is filtered to visible rows. Over-correction: WR-R2-04. | yes: `TicketListView.test.tsx`, `MyBacklogPage.test.tsx`, `BoardPage.test.tsx`, `TicketList.test.tsx` |
| WR-GAP-02 | **resolved**. Any 400/422 is an invalid filter whose **Show all tickets** clears every param. Reload is offered only for network errors and 5xx. The optional `intParam` sanitising was skipped, which is acceptable because the escape covers it. | yes: `TicketLoadAlert.test.tsx`, board escape test |
| WR-GAP-03 | **resolved**. The plan link appears only when no other filter is set and `counts.tickets === 0`; otherwise the board shows the "no open tickets" or "match these filters" copy. | yes: `BoardPage.test.tsx` (all-closed week, other filter, next week) |

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-R2-01: `untrusted()` runs a quadratic regex on whole bodies, so one ticket or comment freezes the API for every user

**File:** `api/src/mcp_server/serializers.py:41,58-61`
**Issue:** `_MARKER_RE = r"<\s*/?\s*untrusted[\s_-]*data"` has two `\s*` runs separated only by an optional `/`. When no marker follows, the backtracking is O(n²) in the length of the whitespace run after a `<`. `_is_opener` runs this regex on the **full text** from every `<` (`_MARKER_RE.match(text, i)`). Only the NFKC fallback is windowed to `_WINDOW` characters.

Measured on this code:

| Input | Time for one `untrusted()` call |
|---|---|
| `"<" + " " * 10_000` | 0.23 s |
| `"<" + " " * 20_000` | 0.93 s |
| `"<" + " " * 40_000` | 3.7 s |
| `"<" + "　" * 40_000` | 4.3 s |

`body_md` allows 100,000 characters for tickets and comments, so one call takes about 23 s. The call is synchronous inside async MCP tools, on the same event loop as REST. It also runs while the tool's session holds the BEGIN IMMEDIATE write lock.

Any member can therefore create such a ticket or comment over REST. Each `get_ticket` (auto-approved in `_docs/MCP-SETUP.md`), `create_ticket`, `update_ticket` or `take_ticket` result that includes it then freezes every REST and MCP request for every user for about 20 s per wrapped body. A ticket with several such comments multiplies that.

The old `_TAG_RE` had the same `\s*/?\s*` shape, so the quadratic path is not new. But WR-API-03 rewrote this function and published a timing claim ("90k characters … about 25 ms") that never tested the worst case.
**Fix:** Make the pattern unambiguous, and bound the raw match to the same window as the fallback:
```python
_MARKER_RE = re.compile(r"<\s*(?:/\s*)?untrusted[\s_-]*data", re.IGNORECASE)

def _is_opener(text: str, i: int) -> bool:
    if text[i] == "<" and _MARKER_RE.match(text, i, i + _WINDOW):
        return True
    return _MARKER_RE.match(_nfkc_view(text[i : i + _WINDOW])) is not None
```
With these two changes, the 40k case drops to well under 1 ms. Add a test that wraps `"<" + " " * 100_000` (and the U+3000 variant) and asserts it takes under about 50 ms.

## Warnings

### WR-R2-01: The new label caps lock existing over-cap tickets out of label edits, and bulk edits that touch them

**File:** `api/src/schemas/ticket.py:24-31,140-143`; UI `ui/src/features/EditTicket/TicketSidebar.tsx:153-158`
**Issue:** `TicketPatch._labels` applies `_clean_labels` to the whole submitted list, and there is no migration or check for data that already exceeds the caps.

Verified: a ticket with 25 stored labels still reads fine, but `PATCH {"labels": <24 of them>}` returns 422 `invalid_input` "labels: Value error, at most 20 labels".

The UI's label `Select mode="tags"` sends the full list on every single add or remove and has no clear-all. A user can therefore never bring such a ticket under the cap from the UI: each one-tag removal is rejected and the control snaps back. A legacy label over 50 characters likewise blocks every **add** until that label is removed.

A `PATCH /tickets/bulk` or MCP `update_ticket` that includes such a ticket's labels fails as a whole. The UI shows only the generic `invalid_input` copy ("Some of the values sent aren't valid"), so the user is not told what the limit is.
**Fix:** Pick one:
1. Add a data migration (0011) that trims, dedupes and caps `tickets.labels` before the caps go live. A plain `UPDATE` keeps the FTS triggers; never use batch mode.
2. In `update_ticket`, accept a patch that doesn't grow past the cap: allow it when `len(new) <= max(LABELS_MAX, len(old))` and every label over 50 characters was already stored.

Also give label violations their own code (for example `invalid_labels`, with copy that states 20 × 50) instead of the generic `invalid_input`. Add a test that seeds 25 labels and removes one.

### WR-R2-02: CR-API-01 stops new `labels: null` writes but repairs none, so a row poisoned before the deploy still 500s every list

**File:** `api/src/api/v1/ticket_responses.py:34`; `api/alembic/versions/0010_ticket_key_watermark.py` (no data step)
**Issue:** The original finding says any member could already store `labels = null` with one request, and that every read of that row then raises in `ticket_to_response`. The fix closes the schema hole. But no migration rewrites existing JSON `null` labels, and the serializer still passes `t.labels` straight into `TicketResponse.labels: list[str]`. If production has such a row, it keeps breaking `GET /tickets`, the dashboard and the cycle views after this release, and the only repair is a hand-written SQL statement.
**Fix:** Add a defensive serializer, a one-time repair, or both:
```python
labels=t.labels if isinstance(t.labels, list) else [],
```
```sql
-- 0011 data step (plain UPDATE keeps the FTS triggers)
UPDATE tickets SET labels = '[]' WHERE labels IS NULL OR labels = 'null';
```
Add a test that writes `labels = 'null'` through SQL and then GETs `/tickets`.

### WR-R2-03: The app error boundary never resets and offers only a reload, so a render error at a URL is a dead end

**File:** `ui/src/shared/ui/ErrorBoundary/ErrorBoundary.tsx:18-27`; `ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx:17-35`; `ui/src/App.tsx:13-15`
**Issue:**
- **No reset.** `failed` is set once and never cleared. The boundary sits inside `BrowserRouter` but outside `AppRouter`, so the fallback replaces the whole shell: sidebar, header and Quick open. Client-side navigation (browser Back, a link) keeps showing the fallback.
- **Reload fails for a deterministic crash.** The only action is **Reload page**, which reloads the same URL. If the crash comes from that URL's data (the class CR-UI-01 was about: an unexpected response shape), the reload crashes again.
- **Misleading copy.** "Your saved work is not affected" is right, but nothing warns that unsaved input (an open create form) was lost.

**Fix:** Reset on navigation and add an exit:
```tsx
// AppErrorBoundary
const location = useLocation()
<ErrorBoundary key={location.pathname} fallback={…}>
// fallback extra:
<Button type="primary" onClick={onReload}>Reload page</Button>
<Button onClick={() => window.location.assign('/')}>Go to the dashboard</Button>
```
Alternatively, give `ErrorBoundary` a `resetKey` prop that it compares in `componentDidUpdate`. Add a test: throw, navigate, and assert the route renders again.

### WR-R2-04: The lists now hide valid rows whenever a background refetch fails

**File:** `ui/src/widgets/TicketListView/TicketListView.tsx:146-168`; `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx:132-154`
**Issue:** `{error ? <TicketLoadAlert/> : <TicketList/>}` drops the table whenever `error` is set. RTK Query's `queryThunk.rejected` reducer keeps `substate.data`, so after a **refetch of the same args** fails, `currentData` still holds rows that belong to this exact query. That refetch can be the invalidation after an inline edit or bulk action, the `onChanged={() => refetch()}`, or a **Reload tickets** that fails again.

Before WR-GAP-01, the alert sat above those rows. Now one transient failure behind the throttled Cloudflare path replaces a valid list with an alert. It also unmounts `TicketList`, which drops its selection state. This over-corrects: WR-GAP-01 was about `data` from **other** args, which `currentData` already excludes.
**Fix:** Hide the table only when there is nothing for these args:
```tsx
{error && <TicketLoadAlert … />}
{!(error && !currentData) && <TicketList tickets={currentData?.items ?? []} … />}
```
Keep `emptyText` blank when `error` is set. Add a test: load the rows, make the refetch fail, and assert that the rows and the alert are both shown.

## Info

### IN-R2-01: `untrusted()` also rewrites legitimate text that only looks like a marker
**File:** `api/src/mcp_server/serializers.py:41`
**Issue:**
- **Over-matching.** The pattern needs no `-` and no word boundary, so `<UntrustedDataView/>`, `<untrusted_database>`, `x < untrusted-database` and `a < untrusted data` all become `&lt;…`. That is harmless as data, but an AI client that copies code out of a ticket body gets `&lt;UntrustedDataView/>`.
- **Inconsistent spacing rule.** The raw path accepts unbounded whitespace, while the NFKC path accepts only 64 characters.

**Fix:** Require a separator or the exact word end (`untrusted[\s_-]+data\b` or `untrusted-?data(?![\w-])`), and use one window for both paths (see CR-R2-01).

### IN-R2-02: Quick open swallows Enter even on a row the user chose with the arrow keys
**File:** `ui/src/widgets/QuickOpen/QuickOpen.tsx:211-216`
**Issue:** While the search is pending, Enter is dropped whatever the active row is. A user who presses ↓ to reach **New ticket “…”** and then Enter gets nothing until the results land. A click still works.
**Fix:** Optional. Track whether the user moved the active row (`onActiveChange` / a keydown flag for Arrow keys) and let Enter through in that case.

### IN-R2-03: The validation-code map is keyed by field name for every route, and two of its entries are now dead
**File:** `api/src/main.py:130-147`
**Issue:**
- **Login.** A login body without `username` answers `username_invalid` (probe), whose copy describes the username format.
- **Long passwords.** A 5000-character `new_password` answers `password_too_short` ("Use at least 10 characters"). This mirrors the UI's old mapping, so it is not new.
- **Dead entries.** With every schema constraint on `ticket_ref` and `cycle` removed, those two entries can no longer fire.

**Fix:** Key the map by `(route, field)`, or map only the error `type`s that mean what the code says (for example `string_too_short` → `password_too_short`). Drop the dead entries or note why they stay.

### IN-R2-04: Plan lists have no upper bound before the role check
**File:** `api/src/schemas/cycle.py:102-105`
**Issue:** A member can post an `add` list of any length up to nginx's 26 MB body limit. A 300k list is parsed and copied by Pydantic before the 403. The JSON parse cost existed before, but the list validation copy is new. The original fix suggestion was a loose cap of about 2000.
**Fix:** Add `Field(max_length=2000)`. The handler already maps `add`/`remove` to `invalid_plan`.

### IN-R2-05: Some malformed plan and close bodies are still 422 before 403
**File:** `api/src/schemas/cycle.py:94-106`; `api/src/api/v1/cycles.py:155`
**Issue:** A member who sends a non-list `add` gets 422 `invalid_plan`, `apply: "maybe"` gets 422 `invalid_input`, and a JSON `null` close body gets 422 `invalid_input`, all before 403. The fixer acknowledged this; it is listed so the authz-before-validation rule is not read as absolute.
**Fix:** Document it in ARCHITECTURE's authz bullet, or accept `Any` and validate in the service.

### IN-R2-06: `assignees: null` changed from "clear" to 422, and the service still handles null
**File:** `api/src/schemas/ticket.py:107`; `api/src/services/ticket_service.py:217`
**Issue:** Before CR-API-01, `{"assignees": null}` cleared the assignees (`patch["assignees"] or []`). It is now 422, which breaks external scripts that relied on it, and the `or []` is dead. The non-null annotations with `default=None` also publish `"default": null` on non-nullable `type: string` and `type: array` fields in OpenAPI.
**Fix:** Name the `assignees` change explicitly in the CHANGELOG, and drop `or []`. Optionally, use `Field(default=PydanticUndefined)`-style sentinels or `json_schema_extra` to keep the schema self-consistent.

### IN-R2-07: A hidden selection comes back when a cached query returns
**File:** `ui/src/widgets/TicketList/TicketList.tsx:136`
**Issue:** `visibleSelected` filters what is shown and sent, but `selectedIds` still holds the off-screen ids. Select rows under filter A, switch to B, switch back to A (cached, so `currentData` arrives at once), and the old checkboxes and the bulk bar are back without the user selecting anything. The rows are visible, so this is not unsafe, but it is surprising.
**Fix:** Clear `selectedIds` when the `tickets` identity changes for a new query (for example, key it on the query args).

### IN-R2-08: Plan-mode edge cases with no feedback
**File:** `ui/src/pages/CyclesPage/CyclesPage.tsx:175-183,229-247`
**Issue:**
- **Silent rollover.** When `current` rolls over on the refetch the preview triggers, the preview is dropped silently, and the URL picks now apply to the new week shown in the bar. The reviewer's toast was deliberately skipped.
- **Picks lost during a review.** A pick toggled while a review is in flight is not in the stored request, and `plan.exit()` after Apply discards it.
- **Wrong copy for a bad body.** A malformed 200 cycle body shows "Check your connection and try again." (`:199`), which does not describe what happened.

**Fix:** Toast "This week changed; review again" when the dropped preview's key differs from the new key. Disable the candidates while `reviewing`. Use neutral copy for `malformed`.

### IN-R2-09: The label caps are invisible in the contract
**File:** `api/src/schemas/ticket.py:24-31`
**Issue:** The caps are enforced in a validator, so `openapi.json` has no `maxItems` or `maxLength` for `labels`, and clients can't discover them.
**Fix:** Use `Annotated[list[Annotated[str, StringConstraints(max_length=50)]], Field(max_length=20)]`, applied after normalisation, or describe the caps in the field `description`.

### IN-R2-10: Test gaps around the new mechanisms
**File:** `api/src/tests/test_ticket_key_watermark.py`, `api/src/tests/test_mcp_untrusted.py`, `api/src/tests/test_label_caps.py`
**Issue:** These cases are untested:
- concurrent creates against the watermark (passed in my probe);
- a worst-case timing test for `untrusted()` (CR-R2-01);
- legacy over-cap labels (WR-R2-01);
- a stored `labels = 'null'` row (WR-R2-02).

**Fix:** Add one test for each case.

## Still open from iteration 1 (not in the fix scope)

All 29 info items except IN-UI-09 (fixed) remain open as written in 02-REVIEW.md. The fixers also carried forward these known gaps:
- **Lookalikes outside NFKC.** `‹`, `〈` and Cyrillic letters inside the marker name are not neutralised.
- **Labels are still plain** in `_ticket_full`.
- **The generated client** still requires a `closeCycleRequest` argument.
- **Dead code in `getErrorCode`.** The `Array.isArray(data.detail)` branch can no longer run.
- **`intParam` sanitising** of `assignee_id`, `page` and `pageSize` was not done (IN-GAP-06).

---

_Reviewed: 2026-11-07_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
