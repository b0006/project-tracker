---
phase: 02-weekly-cycles-and-ticket-keys
fixed_at: 2026-11-07T00:00:00Z
review_path: .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW-R2.md
iteration: 2
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 02: Code Review Fix Report, iteration 2

**Fixed at:** 2026-11-07
**Source review:** .planning/phases/02-weekly-cycles-and-ticket-keys/02-REVIEW-R2.md
**Iteration:** 2
**Scope:** CR-R2-01, WR-R2-01, WR-R2-02, WR-R2-03, WR-R2-04, as assigned by the orchestrator. IN-R2-01 was partly fixed with CR-R2-01, and IN-R2-09 was addressed with WR-R2-01; details under each.

**Summary:**
- Findings in scope: 5
- Fixed: 5
- Skipped: 0
- Tests:
  - Backend went from 778 to 808, all passing.
  - UI went from 387 to 399, all passing. Lint has 0 problems, and the build passes.
- **Pre-fix check:** every fix has regression tests that fail without it. For each one, I copied the fixed source files to the scratchpad, wrote the `HEAD` version in their place with `git show`, ran the new tests and saw them fail, then copied the fixed files back. No stash, reset or checkout was used.

**Where verification ran:** in the main checkout. `workflow.use_worktrees` is `false`, so no worktree was created. Before every commit I ran these gates:
- the root-pin guard;
- `pytest -q` and `ruff@0.17.2 check` plus `format --check`;
- `npm test`, `npm run build` and `npm run lint` in `ui/`;
- the OpenAPI export plus `npm --prefix ui run codegen`, leaving a clean tree.

The numbers reproduce from the main checkout as it is now. Finally, I ran the reviewer's `probe_r2.py` on the fixed code. Removing one of 25 legacy labels now returns 200, and so does the bulk edit; both were 422 before. `<UntrustedDataView/>` is now left as written.

## Fixed Issues

### CR-R2-01: `untrusted()` runs a quadratic regex on whole bodies

**Files modified:** `api/src/mcp_server/serializers.py`, `api/src/tests/test_mcp_untrusted.py`, `docs/ARCHITECTURE.md`
**Commit:** ab118e0
**Applied fix:**
- **Pattern.** It is now `<\s*(?:/\s*)?untrusted(?:[\s_-]+data|data(?![a-z]))`, case-insensitive. No two `\s*` runs touch, so one start position costs at most one pass over its window.
- **Window.** The raw match and the NFKC match are both bounded to the same 64-character window after the `<` (`match(text, i, end)`), so the spacing rule is the same on both paths (IN-R2-01's second point).
- **NFKC view.** It used to be rebuilt from a 64-character slice at every `<`-like character, which was linear but slow in Python: 100k `﹤` took 684 ms. It is now built once per text, with a per-character cache and an index map `starts[i]`, and each candidate is matched on `view[starts[i]:starts[i+64]]`. That is the same window the old code normalised.
- **Measured.** `"<" + " "*20_000` went from 1052 ms to 0.1 ms. The reviewer's `redos.py` now shows 0.000–0.003 s on every line. 100k `﹤` takes 30 ms.
- **Tests.** Twelve adversarial bodies must each finish in under 200 ms, best of 3: `"<" + " "*100_000`, the U+3000 variant, `"</"*50_000`, `"<untrusted"*10_000`, `"</untrusted-"*10_000`, 100×(`<` + 999 spaces), and the full-width, small-`<`, Cyrillic and zero-width variants. Five of them fail on the old code. Two more tests check that markers deep inside a 95k body are still found, and the over-matching cases below.

**IN-R2-01 (over-matching): partly fixed, on purpose.**
- `untrusteddata` with no separator now counts only when no letter follows. `<UntrustedDataView/>`, `<UntrustedDataView prop={1} />` and `</untrusteddatabase>` are kept as written; each was rewritten before.
- `</untrusteddata>`, `<UntrustedData>` and `</untrusteddata` are still neutralised.
- I did not add the reviewer's `\b` after `data`. The existing WR-API-03 test `"</untrusted-dataX"  # no word boundary needed` pins that a separated spelling has no word-boundary requirement, and the orchestrator asked me to keep every covered case. So `<untrusted_database>` and `x < untrusted-database` are still rewritten. That costs nothing as data.

**Known change:** a raw marker with more than about 60 spaces between `<` and `untrusted` is no longer caught, the same limit the NFKC path already had. The iteration-1 report already listed this as a gap.

### WR-R2-01: Label caps lock existing over-cap tickets out of label edits

**Files modified:** `api/src/services/ticket_service.py`, `api/src/schemas/ticket.py`, `api/src/main.py`, `api/src/core/errors.py`, `api/src/mcp_server/serializers.py` (docstring), `api/openapi.json`, `api/src/tests/test_label_caps.py`, `docs/ARCHITECTURE.md`, `ui/src/shared/api/getErrorCode.ts`, `ui/src/shared/api/getErrorCode.test.ts`, `ui/src/features/EditTicket/TicketSidebar.tsx`, `ui/src/pages/TicketPage/TicketPage.test.tsx`
**Commit:** b8ab8da
**Applied fix:**
- **Policy in the service.** The new `ticket_service.check_labels(new, current)` holds the rule, with `LABELS_MAX = 20` and `LABEL_MAX_LEN = 50`, which moved here from the schema.
  - **Create** checks the whole list.
  - **Patch** (REST, bulk and MCP all reach `update_ticket`) passes when `len(new) <= max(20, len(current))` and every label that is not already on the ticket is 50 characters or less. The current labels are compared trimmed, and a non-list stored value counts as none.
  - The check runs before any write. A rejected bulk changes nothing, because the handler raises before commit (tested).
- **Error code.** A violation is 422 `invalid_labels`, with a detail that states the limit, for example "A ticket can have at most 20 labels; this change would leave 21." The code is registered in `errors.py`.
- **Schema.** It still trims, drops blanks and dedupes, and keeps only a hard cap against oversized requests: at most 200 labels (`Field(max_length=200)`, so `maxItems: 200` in the contract), each at most 200 characters.
- **Validation handler.** A `labels` hard-cap failure (`too_long` or `value_error`, including bulk `items.N.labels`) maps to `invalid_labels`. A `null` or a non-list still maps to `invalid_input`; the existing test `test_null_patch_field_is_invalid_input` pins this, and the limits copy would mislead there.
- **UI.**
  - `invalid_labels` copy: "A ticket can have at most 20 labels, each up to 50 characters long."
  - The ticket sidebar's `updatePatch` now shows the mapped copy for any code that has copy. Unknown errors still show "Update failed".
- **Contract.** It now carries `maxItems` and a field description stating the caps and the keep-what-you-have rule; this covers IN-R2-09's "describe the caps". I regenerated the contract. The generated TS client did not change, because codegen emits neither.
- **Tests:**
  - 25 legacy labels: removing one, then swapping one, both pass; growing past the current count is rejected; a status patch still works.
  - A legacy 80-character label can stay while another label is added, but a new long label is rejected.
  - Bulk and MCP can trim a legacy ticket, and MCP rejects growth with `invalid_labels`.
  - A rejected bulk writes nothing, and the hard cap still applies.
  - On the UI side: the copy table, and a TicketPage test that removes a tag, gets a 422 `invalid_labels` and shows the copy.
- **Pre-fix check:** 10 backend tests and 2 UI tests fail on the old code.

### WR-R2-02: A pre-deploy `labels: null` row still 500s every list

**Files modified:** `api/src/models/ticket.py`, `api/src/api/v1/ticket_responses.py`, `api/src/mcp_server/serializers.py`, `api/src/api/v1/labels.py`, `api/src/tests/test_ticket_patch_nulls.py`
**Commit:** 6e2bf05
**Applied fix:**
- **One reader.** The new `Ticket.label_list` property returns `[]` for a stored JSON `null` or any other non-list, and skips non-string items. The REST mapper and the MCP `_ticket_brief` read it instead of `labels`.
- **Label autocomplete.** The test found that `GET /labels` had the same failure: `json_each` over an object or mixed items yielded non-strings, and the `list[str]` response raised. It now counts only string items of arrays.
- **No migration**, as the orchestrator directed, because production has 0 tickets.
- **Test.** For a stored `null`, a JSON string, an object, and `[1, "ok", null]`: `GET /tickets`, `GET /tickets/{ref}`, `/dashboard`, `/labels`, MCP `list_tickets` and `get_ticket` all answer, and a label PATCH repairs the row. A true SQL `NULL` cannot be stored, because the column is `NOT NULL`; the poisoned value from the original bug was JSON `null`, which the test writes with raw SQL. All 4 cases fail on the old code.

### WR-R2-03: The app error boundary never resets and offers only a reload

**Files modified:** `ui/src/shared/ui/ErrorBoundary/ErrorBoundary.tsx`, `ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx`, `ui/src/app/providers/ErrorBoundary/AppErrorBoundary.test.tsx`, `ui/src/App.tsx`
**Commit:** 8b8edc0
**Applied fix:**
- **Reset.** The shared `ErrorBoundary` takes a `resetKey`. In `componentDidUpdate` it resets only when the key changes and the boundary had already failed before this update, the react-error-boundary pattern. A navigation that leads to a crash therefore doesn't count as a retry of that crash, and nothing loops.
- **Key.** `AppErrorBoundary` reads `useLocation()` and passes `location.key`.
- **Placement.** The boundary was already inside `BrowserRouter`, so it didn't need to move. App.tsx now notes that it must stay there.
- **Actions.** The fallback offers **Go to the dashboard** (primary, a client-side navigate) and **Reload page**.
- **Copy.** The subtitle now warns that anything not yet saved on the page may be lost.
- **Tests:**
  - Navigating away with a link outside the boundary clears the fallback and renders the new route.
  - **Go to the dashboard** is primary and opens `/dashboard` without reloading.
  - It retries even when `/dashboard` itself was the page that failed.
  - A route that fails when navigated to shows the screen, and the next navigation recovers.
  - **Reload page** still reloads.
- **Pre-fix check:** 5 of the 6 tests fail on the old code.

**Deviation:** the orchestrator suggested `key={location.pathname}` as one option. I used a `resetKey` with `location.key` for two reasons:
- a `key` on the boundary would remount the whole app shell (sidebar, header, Quick open, open modals) on every navigation;
- a pathname key could never retry the dashboard from the dashboard.

`location.key` changes on any navigation, including one to the same path or one that only changes the query string. This is the `resetKeys` pattern the orchestrator named.

### WR-R2-04: The lists hide valid rows whenever a background refetch fails

**Files modified:** `ui/src/widgets/TicketListView/TicketListView.tsx`, `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx`, `ui/src/pages/BoardPage/BoardPage.tsx`, `ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx`, their tests and `TicketLoadAlert.test.tsx`
**Commit:** 8dc93b7
**Applied fix:**
- **When the table hides.** It is now hidden only when `error && !currentData`. Otherwise the rows stay, and `TicketLoadAlert` renders above them. `TicketList` keeps its JSX position, so it stays mounted and the selection survives (tested).
- **Alert copy.** The alert has a new `stale` prop. Its network/5xx variant then becomes a warning: "Couldn't refresh the tickets.", "What you see may be out of date. Check your connection and try again.", with **Reload tickets**. The 4xx variants are unchanged.
- **Empty text.** `emptyText` stays blank while `error` is set.
- **Board.** It keeps its cards the same way. With an error and an empty result, it shows only the alert, never the week-empty copy.
- **WR-GAP-01 guarantees kept.** Rows from other args never show, because `currentData` is only this query's result. The existing tests (a failing new filter shows no rows or checkboxes; a pending filter shows no old rows) pass unchanged. `TicketList` still filters the selection to visible rows.
- **Tests.** Each harness's `renderAt` now returns its store.
  - Lists (TicketListView and MyBacklogPage): load two rows, select one, then invalidate `TicketList`, which is the refetch an edit triggers, and make it fail. The rows, the selection and the stale alert are all shown, and **Reload tickets** clears the alert. A failed refetch of an empty `?cycle=current` result makes no empty claim.
  - Board: the same flow.
  - `TicketLoadAlert` gets a unit test for `stale`.
- **Pre-fix check:** all 6 new tests fail on the old code. The "different args" case is covered by the existing WR-GAP-01 tests, which pass both before and after.

## Other commit

- **741521c** `docs(02)`: a "Code-review fixes, round 2" group under 0.8.0 in `CHANGELOG.md`, with one line per user-visible change.

## Notes for the verifier

- **FSD:** no new cross-slice or upward imports. `features/EditTicket` imports `@/shared/api`, and `app/providers/ErrorBoundary` imports `@/shared/const/router`.
- **Contract:** only `api/openapi.json` changed, adding `maxItems: 200` and a description on `labels` in `TicketCreate`, `TicketPatch` and `BulkPatchItem`. The generated client is byte-identical.
- **Codes:** `invalid_labels` is new, in `errors.py`, ARCHITECTURE and the UI copy map. The 422 codes listed in CLAUDE.md are cycle-specific and were not touched.
- **MCP:** the hard-cap failure in MCP still surfaces as the schema's `ToolError` message, without `(code: …)`, as it did for every schema error before. The 20 × 50 policy errors come from the service and carry `(code: invalid_labels)`.
- **Tooling:** heredocs in this zsh environment turned `\uXXXX` escapes into literal characters. I re-escaped the new test literals, so ruff's RUF001 passes and the file keeps the existing escape style.

---

_Fixed: 2026-11-07_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
