---
phase: 02-weekly-cycles-and-ticket-keys
scope: gap (the 35 files the api and ui passes did not cover; merged later with 02-REVIEW-api.md and 02-REVIEW-ui.md)
reviewed: 2026-11-07T14:00:00Z
depth: standard
files_reviewed: 35
files_reviewed_list:
  - api/alembic/versions/0009_weekly_cycles.py
  - api/src/api/v1/__init__.py
  - api/src/core/ticket_keys.py
  - api/src/models/__init__.py
  - api/src/models/cycle.py
  - api/src/models/ticket.py
  - api/src/tests/test_cycles_take.py
  - api/src/tests/test_migrations.py
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/entities/Cycle/lib/formatCycleRange.test.ts
  - ui/src/entities/Cycle/lib/formatCycleRange.ts
  - ui/src/entities/Cycle/lib/useCycleLabels.ts
  - ui/src/entities/Cycle/model/types.ts
  - ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx
  - ui/src/entities/Ticket/ui/TicketKey/index.ts
  - ui/src/features/CopyBranch/CopyBranchButton.test.tsx
  - ui/src/features/CopyBranch/CopyBranchButton.tsx
  - ui/src/features/CopyBranch/index.ts
  - ui/src/pages/BoardPage/BoardPage.test.tsx
  - ui/src/pages/BoardPage/BoardPage.tsx
  - ui/src/pages/CyclesPage/index.ts
  - ui/src/pages/MyBacklogPage/MyBacklogPage.tsx
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/plural.ts
  - ui/src/shared/lib/tickets/ticketKey.test.ts
  - ui/src/shared/lib/tickets/ticketKey.ts
  - ui/src/widgets/CycleTicketTable/index.ts
  - ui/src/widgets/Sidebar/Sidebar.test.tsx
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx
  - ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx
  - ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx
  - ui/src/widgets/TicketFilterBar/cycleFilter.ts
  - ui/src/widgets/TicketFilterBar/index.ts
  - ui/src/widgets/TicketListView/TicketListView.tsx
findings:
  critical: 1
  warning: 3
  info: 8
  total: 12
status: issues_found
---

# Phase 2: Code Review Report (gap pass)

**Reviewed:** 2026-11-07T14:00:00Z
**Depth:** standard, plus runtime probes on a scratch SQLite file (scratchpad only; no source modified)
**Files Reviewed:** 35
**Status:** issues_found

## Summary

This pass covers the 35 phase-02 files that the api and ui passes did not review. I read each file in full, and the phase-02 diff (`git diff bf513af`) for the ones that already existed. To avoid duplicates I read `02-REVIEW-api.md` and `02-REVIEW-ui.md`; related findings cite their IDs.

**Probe results (run against a fresh `alembic upgrade head` on a scratchpad DB, SQLite 3.54.0):**
- **0009 upgrade:** adds `cycle_id INTEGER REFERENCES cycles (id)` in place. All six FTS triggers survive. `alembic check` reports "No new upgrade operations detected" (the only warning is the existing `uq_users_username_lower` expression index), so the model and the migration match.
- **0009 downgrade with live cycle data:** I set an active cycle, pointed a ticket's `cycle_id` at it and added a `cycle_tickets` row, then ran the downgrade. It succeeds (`DROP COLUMN` in place). The triggers are intact, `integrity_check` is ok, and a new ticket is still indexed in `tickets_fts`. The re-upgrade works too. The raw `ALTER TABLE … REFERENCES` and the downgrade are therefore safe on production data. Each revision runs in its own `BEGIN IMMEDIATE`, so a partial failure rolls back.
- **`parse_ticket_ref`:** I probed the bool, int, NBSP, BOM, trailing-newline, leading-zero, `İL-` and 10-digit cases. All of them behave as documented, apart from the minor trim divergence in IN-GAP-03.
- **CopyBranch:** `writeText` is the first statement inside the `try`, so a missing `navigator.clipboard` (insecure context) is caught too, and user activation is preserved. The fallback copy names the sidebar **Branch** row, which exists (`TicketSidebar.tsx:139`). I found no defect.
- **Routes and Sidebar:** `/cycles`, `/cycles/:key` and `/tickets/:ref` are wired correctly. The Sidebar **Cycles** item is placed and highlighted as U5 and line 423 of the UI spec require. The param-validation hole on `/cycles/:key` is already CR-UI-01.
- **FSD:** no layer-direction violations and no deep imports in production code. One test imports upward (IN-GAP-08).

**Main concerns:**
1. Ticket ids, and with them the "permanent" `UL-n` keys, are reused after the newest ticket is deleted (CR-GAP-01, verified).
2. The new error and empty states on the board and the lists show the previous filter's data, and the bulk actions can act on it (WR-GAP-01).
3. Any 422 without a `code` dead-ends in "Check your connection" (WR-GAP-02).
4. The board's cycle Empty state says the week is empty when it is not (WR-GAP-03).

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-GAP-01: Ticket keys are not stable. Deleting the newest ticket hands its `UL-n` to the next ticket created

**File:** `api/src/models/ticket.py:29`, `api/alembic/versions/0002_tickets_and_friends.py:22-24` (the live schema), with `api/src/core/ticket_keys.py:1-6` (D-01), `api/src/api/v1/tickets.py:237`
**Issue:** `tickets.id` is `INTEGER NOT NULL … PRIMARY KEY (id)`, **without `AUTOINCREMENT`**. SQLAlchemy's `autoincrement=True` does not emit the SQLite keyword; that needs `sqlite_autoincrement=True`. SQLite then assigns `max(rowid)+1`, so the id of a deleted top row is handed out again.

Verified on a scratch DB at head: insert UL-1 and UL-2, `DELETE` UL-2, insert again, and the new ticket is **UL-2**.

Before this phase, a reused id was invisible. Phase 02 made `UL-{id}` the public, never-stored identity of a ticket (D-01: "no renumbering"). It appears in:
- branch names that the team pushes to git (D-06, `feat/UL-2-…`);
- `UL-2` / `#2` autolinks in other tickets' bodies and comments;
- bookmarks and AI-client memory.

Phase 4 "matches on `UL-42` anywhere in the branch" (D-06). All of those references silently re-point to an unrelated ticket. Any member can trigger this with `DELETE /tickets/{ref}`, which IN-API-07 notes is unrestricted and unlogged. Deleting a ticket you just created, or the most recent one, is the common case. The DB side is consistent, because every child table cascades. The wrong references are the external ones, which no cascade can fix.
**Fix:** Pick one and record it in an ADR. A table rebuild to add `AUTOINCREMENT` is off the table, because batch mode drops the FTS triggers (CLAUDE.md).
1. **Never hard-delete tickets.** Make delete lead-only and turn it into a status or archive change. This also closes IN-API-07.
2. **Keep a high-water mark.** Add migration `0010` with a one-row table, then assign the id explicitly inside the existing `BEGIN IMMEDIATE` create transaction:
   ```python
   # migration 0010
   op.create_table("ticket_id_hwm", sa.Column("id", sa.Integer, primary_key=True), sa.Column("last_id", sa.Integer, nullable=False))
   op.execute("INSERT INTO ticket_id_hwm (id, last_id) SELECT 1, COALESCE(MAX(id), 0) FROM tickets")
   ```
   ```python
   # ticket_service.create_ticket, before db.add(ticket)
   last = (await db.execute(text("UPDATE ticket_id_hwm SET last_id = MAX(last_id, (SELECT COALESCE(MAX(id),0) FROM tickets)) + 1 WHERE id = 1 RETURNING last_id"))).scalar_one()
   ticket.id = last
   ```
   Add a regression test that deletes the newest ticket, creates one, and asserts a new key.

## Warnings

### WR-GAP-01: The board and the lists render the previous filter's tickets under the new error alert, and while a new filter loads

**File:** `ui/src/widgets/TicketListView/TicketListView.tsx:89, 142-162`; `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx:83, 128-148`; `ui/src/pages/BoardPage/BoardPage.tsx:68-101`
**Issue:** All three pages read `data` from `useListTicketsQuery`. In RTK Query, `data` is "the latest result regardless of arg". I confirmed this in `queryStatePreSelector`: `data = currentState.isSuccess ? currentState.data : lastResult?.data`. Three consequences:
- **Lists, request fails after a filter, page or sort change.** This is a likely case behind the throttled Cloudflare path noted in `deploy/README.md`. The new `TicketLoadAlert` says "Couldn't load tickets.", while `TicketList` below it still shows the **previous** filter's rows, `total` and pagination. Those rows are selectable, and `TicketList` mounts `BulkActions` (`TicketList.tsx:134-167`), so a user can bulk-edit or bulk-delete tickets that never matched what they asked for.
- **Lists, first load fails with `?cycle=current|next`.** `tickets` is `[]`, so the table shows the cycle `emptyText` "No tickets in this week's cycle match these filters." right under the error. That states as fact a result the page never received.
- **Board.** The phase replaced `isFetching && !data` with `isLoading`, and `isLoading` is false whenever stale data exists. Switching **All → This week** therefore keeps showing the full board under the "This week" selection until the response lands, with no spinner. Switching from an empty current week to **Next week** briefly shows "Nothing planned for next week yet." even when next week has tickets, because `cycleEmpty` is computed from the stale `data`. This is the same `data`/`currentData` class as IN-UI-09, which the CyclesPage itself avoids (`CyclesPage.tsx:131-132`).

**Fix:** Use `currentData` for everything rendered, and hide rows and the empty text when there is an error:
```tsx
const { currentData, isFetching, error, refetch } = useListTicketsQuery(queryParams)
// lists
<TicketList tickets={error ? [] : currentData?.items ?? []} total={error ? 0 : currentData?.total ?? 0}
  loading={isFetching} emptyText={error ? ' ' : cycleListEmptyText(filters.cycle)} … />
// board
{error ? <TicketLoadAlert …/> : !currentData ? <Spin /> : cycleEmpty ? <Empty …/> : <KanbanBoard tickets={currentData.items} />}
const cycleEmpty = currentData && currentData.items.length === 0 ? emptyCopy : undefined
```
Add a TicketListView test: load rows, change a filter so the fetch returns 500, and assert that no rows remain and no "match these filters" text appears.

### WR-GAP-02: Every 422 without a `code` dead-ends as "Check your connection" with a Reload that can never succeed

**File:** `ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx:14-38`; `ui/src/pages/BoardPage/BoardPage.tsx:46`; `ui/src/widgets/TicketListView/TicketListView.tsx:72, 77-78`; `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx:65, 70-71`; backend `api/src/api/v1/tickets.py:81, 83-84`
**Issue:** `TicketLoadAlert` recognises only `invalid_cycle_key`. Anything else gets "Couldn't load tickets. Check your connection and try again." plus **Reload tickets**. These URL values all produce a FastAPI 422 **without** a `code` (WR-API-01):
- a `?cycle=` value longer than 16 characters (`Query(max_length=16)`), so a long or garbled cycle value never gets the **Show all tickets** escape that UI-SPEC row 236 promises;
- `?assignee_id=abc`, because `Number('abc')` is `NaN`, `toQuery` keeps `NaN`, and the request becomes `assignee_id=NaN`;
- `?page=abc` (`offset=NaN`) or `?pageSize=1000` (over `le=500`).

The page then blames the user's connection, the reload button fails every time, and the only escape is editing the URL by hand. These parse helpers predate the phase. The misleading error state on top of them is new.
**Fix:**
- In `TicketLoadAlert`, treat any 400/422 as an invalid filter: "Those filters aren't valid." with **Show all tickets**, which drops every filter param, not just `cycle`. Keep the connection copy for network errors and 5xx (check `(error as FetchBaseQueryError).status`).
- Sanitise numeric params where they are read, and share one helper across the three pages (see IN-GAP-06):
```ts
const intParam = (v: string | null, min = 1, max = Number.MAX_SAFE_INTEGER) => {
  const n = Number(v); return Number.isInteger(n) && n >= min && n <= max ? n : undefined }
assignee_id: intParam(params.get('assignee_id')),
const page = intParam(params.get('page')) ?? 1
const pageSize = intParam(params.get('pageSize'), 1, 500) ?? 50
```

### WR-GAP-03: The board says "Nothing in this week's cycle yet." (and offers **Plan this week**) for a week that has tickets

**File:** `ui/src/pages/BoardPage/BoardPage.tsx:23-34, 60-72, 95-98`
**Issue:** The board always queries `view: 'active'` (TODO / IN_PROGRESS / IN_REVIEW / BLOCKED), plus whatever `q`, `area`, `priority`, `type`, `assignee_id` and `label` filters are set. `cycleEmpty` fires whenever that intersection is empty. Two common situations end up there:
- On Friday, every ticket in the week is DONE.
- The week has work, but `?area=QA` matches none of it.

Either way the board tells the whole team "Nothing in this week's cycle yet.", and a lead gets **Plan this week**. Both statements are false. The list pages say "…match these filters" for exactly this reason (`cycleFilter.ts:24-27`). The board copy has no such qualifier.
**Fix:**
- Show the cycle Empty only when no other filter is set and the cycle itself is empty. `useCycleLabels` already fetches `GET /cycles/current|next`; expose `counts.tickets` from it and check it.
- Otherwise, show "No open tickets in this week's cycle match these filters." without the plan link:
```tsx
const otherFilters = ['q','area','priority','type','assignee_id','label'].some((k) => params.get(k))
const cycleCount = filters.cycle === 'current' ? labels.currentCounts?.tickets : labels.nextCounts?.tickets
const cycleEmpty = currentData?.items.length === 0 && !otherFilters && cycleCount === 0 ? emptyCopy : undefined
```

## Info

### IN-GAP-01: The cycle filter's URL value is not normalised the way the server normalises it

**File:** `ui/src/widgets/TicketFilterBar/cycleFilter.ts:10-14`; `ui/src/pages/BoardPage/BoardPage.tsx:48, 71`; `ui/src/widgets/TicketListView/TicketListView.tsx:74`; `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx:67`
**Issue:** `cycle_service.cycle_filter` does `value.strip().lower()`, so the server accepts `?cycle=Current` or `?cycle=%20next`. The UI compares exactly. With such a value, the Segmented selects nothing, a tag reads "Cycle: Current", the board's `EMPTY_COPY` lookup misses, and the list empty text falls back to the default. Every filter still works, but the round trip is lossy.
**Fix:** Normalise once when reading the param: `cycle: params.get('cycle')?.trim().toLowerCase() || undefined`. Uppercase ISO keys (`2026-w46` → `2026-W46`) can be handled in the same helper.

### IN-GAP-02: Branch-slug transliteration drops or glues text in a few realistic cases

**File:** `api/src/core/ticket_keys.py:96-104`
**Issue:** Probe results:
- `"Hello—World"` → `helloworld`. A non-ASCII separator that NFKD cannot decompose (em dash, `«»`, `№`) is deleted before `_NON_SLUG` runs, so the words around it are glued.
- An NFD title gives `"Йогурт"` → `iogurt`. `й` arrives as `и` plus a combining breve, the breve is dropped, and the result is `i` instead of `y`.
- `"Їжак і ґанок"` → `zhak-anok`: the Ukrainian letters `і ї є ґ` are not in the table.
- `"Сделать ℃ и ㎒"` → `sdelat-i-z`. `lower()` runs before NFKD, so the uppercase ASCII that NFKD produces (`C`, `MH`) becomes separators.

The output is still a valid `[a-z0-9-]` git ref, so this is cosmetic.
**Fix:**
```python
s = unicodedata.normalize("NFC", title).lower().translate(_TRANSLIT)
s = unicodedata.normalize("NFKD", s).lower()
s = "".join(c if c.isascii() else ("" if unicodedata.combining(c) else "-") for c in s)
s = _NON_SLUG.sub("-", s).strip("-")
```
Also add `і→i, ї→yi, є→ye, ґ→g` to the table.

### IN-GAP-03: The UI and backend parsers trim different characters

**File:** `api/src/core/ticket_keys.py:43`; `ui/src/shared/lib/tickets/ticketKey.ts:26`
**Issue:** Python's `str.strip()` removes `\x1c`–`\x1f` but not U+FEFF. JS `trim()` does the opposite. As a result, `"\x1c42"` is valid on the server and invalid in the UI, and `"\uFEFF42"` (a pasted BOM) is valid in the UI and a 422 on the server. The docstring says the two are mirrors. The impact is negligible, because TicketPage sends the parsed id. `_REF_RE.match` with `$` also relies on `strip()` to remove a trailing newline; `fullmatch` would not depend on that.
**Fix:** Strip an explicit set on both sides, for example `value.strip(" \t\r\n\u00a0\uFEFF")` and `.replace(/^[\s\uFEFF]+|[\s\uFEFF]+$/g, '')`, and use `_REF_RE.fullmatch`.

### IN-GAP-04: `showCycle` is never set to false, and the bar fetches both cycles even when it is hidden

**File:** `ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx:36, 49, 52`
**Issue:**
- No caller passes `showCycle={false}`.
- `useCycleLabels()` runs unconditionally, so even a hidden control fires `GET /cycles/current` and `GET /cycles/next`.
- Because of IN-API-02, merely opening the Board or any list page commits a `planned` row for next week.
- Each call also downloads the full cycle detail, ticket list included, just to build two tooltips.

**Fix:** Drop the prop, or pass `skip` through: `useCycleLabels({ skip: !showCycle })`. Resolve IN-API-02 so that reading `next` does not create a row.

### IN-GAP-05: The migration tests miss two things the probes had to check by hand

**File:** `api/src/tests/test_migrations.py` (`test_0009_downgrade_drops_only_the_cycle_schema`)
**Issue:**
- The downgrade test runs on an empty `cycles` and `cycle_tickets` and checks the triggers only **by name**. I verified by hand that a populated downgrade works and that FTS still indexes afterwards. Nothing locks that in, though, and a future SQLite build that refuses `DROP COLUMN` on a FK column would pass this test.
- `alembic check` does not compare partial-index predicates, so a drift in `uq_cycles_one_active`'s `WHERE status = 'active'` would go unnoticed. The upgrade test does cover the behaviour of that index.

**Fix:** Before downgrading, insert a cycle, set `tickets.cycle_id` and add a `cycle_tickets` row. After downgrading, assert `PRAGMA integrity_check == ok` and an FTS `MATCH` on a newly inserted ticket. Optionally, assert the `sql` of `uq_cycles_one_active` from `sqlite_master`.

### IN-GAP-06: The filter URL parsing and serialising is copied into three places, and the copies already differ

**File:** `ui/src/pages/BoardPage/BoardPage.tsx:19, 41-58`; `ui/src/widgets/TicketListView/TicketListView.tsx:66-100`; `ui/src/pages/MyBacklogPage/MyBacklogPage.tsx:35-46, 59-94`
**Issue:** This phase added the `cycle` key to three hand-maintained copies:
- Board has `FILTER_KEYS`; the other two use inline arrays.
- Board does not parse `status`.
- `parseSort` and `serializeSort` are duplicated verbatim.

The fixes for WR-GAP-02 and IN-GAP-01 each have to be made three times.
**Fix:** Move a `useTicketFilters()` hook (read, write and the shared int/enum sanitising) into `widgets/TicketFilterBar` and export it from its index.

### IN-GAP-07: Naming and comment drift

**File:** `ui/src/entities/Cycle/model/types.ts:13`; `api/src/api/v1/__init__.py:30`
**Issue:**
- `TicketResponse as CycleTicket` reuses the name of the backend model `CycleTicket`, which is the membership-history row (`models/cycle.py`). This invites confusion when someone later adds a type for `cycle_tickets` history rows.
- The router comment says that `/tickets/{ticket_ref}/take` "lands here in plan 02-04". That has already happened.

**Fix:** Rename the alias to `CycleTicketRow` or `CycleBoardTicket`, and make the comment present tense.

### IN-GAP-08: Test hygiene in the new UI tests

**File:** `ui/src/pages/BoardPage/BoardPage.test.tsx:7`; `ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx:179, 192`
**Issue:**
- `BoardPage.test.tsx` imports `@/app/providers/ThemeProvider`, an upward import from `pages` (same pattern as IN-UI-10).
- `TicketFilterBar.test.tsx:179` waits a fixed 50 ms for a tooltip to appear, which can be flaky on a slow runner (IN-UI-05).
- Only `BoardPage` has tests for the error, invalid and empty states. `TicketListView` and `MyBacklogPage` have none, which is how WR-GAP-01 went unnoticed.

**Fix:** Wrap the test in a local `ConfigProvider` or a `shared` test helper. Replace the sleep with `await screen.findByRole('tooltip')`. Add list-page tests for the `invalid_cycle_key` warning, the 500 path and the empty text.

---

_Reviewed: 2026-11-07T14:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
