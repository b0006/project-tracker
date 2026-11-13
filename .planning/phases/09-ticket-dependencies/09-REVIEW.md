---
phase: 09-ticket-dependencies
reviewed: 2026-11-13T04:27:06Z
depth: standard
files_reviewed: 61
files_reviewed_list:
  - api/alembic/versions/0022_ticket_links.py
  - api/src/api/v1/roadmap.py
  - api/src/api/v1/ticket_responses.py
  - api/src/api/v1/tickets.py
  - api/src/cli.py
  - api/src/core/dep_graph.py
  - api/src/core/dependency_backfill.py
  - api/src/core/dependency_lines.py
  - api/src/core/enums.py
  - api/src/core/errors.py
  - api/src/main.py
  - api/src/mcp_server/serializers.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/roadmap.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/models/__init__.py
  - api/src/models/ticket_link.py
  - api/src/schemas/__init__.py
  - api/src/schemas/phase.py
  - api/src/schemas/ticket.py
  - api/src/services/authz.py
  - api/src/services/dependency_service.py
  - api/src/services/roadmap_service.py
  - api/src/services/ticket_service.py
  - api/src/tests/conftest.py
  - api/src/tests/test_authz_matrix.py
  - api/src/tests/test_dep_graph.py
  - api/src/tests/test_dependency_backfill.py
  - api/src/tests/test_dependency_lines.py
  - api/src/tests/test_layering.py
  - api/src/tests/test_mcp_dependencies.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_ticket_dependencies.py
  - api/src/tests/test_ticket_dependency_reads.py
  - deploy/README.md
  - ui/src/entities/Notification/lib/describeEvent.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Phase/api/cacheTags.ts
  - ui/src/entities/Phase/index.ts
  - ui/src/entities/Phase/model/types.ts
  - ui/src/entities/Ticket/api/ticketApi.ts
  - ui/src/entities/Ticket/index.ts
  - ui/src/entities/Ticket/lib/dependencies.ts
  - ui/src/entities/Ticket/lib/readiness.ts
  - ui/src/entities/Ticket/model/types.ts
  - ui/src/entities/Ticket/ui/DependencyMarks/DependencyMarks.tsx
  - ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx
  - ui/src/entities/Ticket/ui/DependencyTree/treeData.ts
  - ui/src/entities/Ticket/ui/ReadinessTag/ReadinessTag.tsx
  - ui/src/features/EditTicketDependencies/DependencyPicker.tsx
  - ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx
  - ui/src/features/EditTicketDependencies/pickerOptions.ts
  - ui/src/features/EditTicketDependencies/useDebouncedValue.ts
  - ui/src/pages/PhasePage/PhasePage.tsx
  - ui/src/pages/TicketPage/TicketPage.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
  - ui/src/widgets/CycleTicketTable/sortTickets.ts
  - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.tsx
  - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.css
findings:
  critical: 1
  warning: 4
  info: 4
  total: 9
  necessity: 1
status: issues_found
---

# Phase 9: Code Review Report

**Reviewed:** 2026-11-13T04:27:06Z
**Depth:** standard
**Files Reviewed:** 61
**Status:** issues_found

## Summary

I reviewed the Phase 9 ticket-dependency work at standard depth: the migration and model, the write rule in `ticket_service`, the read model, the REST, MCP and CLI adapters, the backfill parser and planner, and the UI card, tree, readiness tag, phase graph and cache tags. I read the tests to look for coverage gaps.

The server write rule is mostly sound:

- **Concurrency:** every session starts `BEGIN IMMEDIATE` on its first statement (`core/db.py`), so two link writes that would form a loop are serialised. The second one sees the first one's flushed or committed edge in `dependency_edges`.
- **Bulk:** bulk is all-or-nothing. Earlier items are flushed before later loop checks, and an `AppError` rolls back the whole request (`test_bulk_is_all_or_nothing`).
- **Loop check:** `find_cycle` is correct for an acyclic stored graph.
- **Read model:** `row_summaries` and `phase_graph` run a fixed number of statements, so there is no N+1.
- **Tree caps:** `capped_tree` is bounded.
- **Migration:** 0022 is create-table only, so it is safe to deploy under the 0021 release.
- **MCP:** titles are wrapped in `untrusted()`.
- **UI single-link writes:** these invalidate both tickets.

Key concerns:

1. **CR-01:** the backfill parser checks for hedges only on items that are not plain. A plain item with a hedging parenthetical, such as `UL-7 (или UL-9)` or `UL-7 (опционально)`, is linked. This breaks the locked "never guess / either-or never linked" rule (D-11, D-13), and the report does not show it.
2. **WR-01:** the UI never invalidates *other* tickets' cached pages when a ticket's status changes or the ticket is deleted. The flow "open the blocker, close it, press Back" shows stale readiness.
3. **WR-02:** on update, the dependency 403 comes after the 422s for labels, phase and ТЗ. This contradicts D-01 (D-13 ordering) and the ordering `create_ticket` uses.
4. **WR-03:** a backfill re-run brings back links a lead removed, yet the runbook calls it "always safe".
5. **WR-04:** `blocks_count` counts closed dependants. The UI type comment and the card fallback say "open".

## Critical Issues

### CR-01: Backfill links plain items whose parenthetical hedges them (either/or, optional, negation)

**File:** `api/src/core/dependency_lines.py:172-190` (with `is_plain` at 160-164)
**Issue:** `_classify_item` runs `HEDGES.search(item)` only when `is_plain(item)` is false. `is_plain` removes the parentheticals first, so any item shaped `UL-n (…)` counts as plain and its key becomes a link, whatever the parentheses say. Verified against the module:

```
Нужны: UL-7 (опционально), UL-8.   -> needs [7, 8], ambiguous []
Нужны: UL-7 (или UL-9), UL-8.      -> needs [7, 8], only info key_in_parentheses [9]
Нужен UL-7 (не обязательно).       -> needs [7], ambiguous []
```

D-11 says "never guess … a key inside an obvious negation [is] reported, not applied", and D-13 says "either/or items … never linked". The `HEDGES` vocabulary (`или`, `опционально`, `не`, `желател…`, `лучше`, `по роадмапу`) was built to catch exactly these words, but it can never fire on the most common item shape. The "Will link" table in the report shows only keys, never the item text, so a lead who approves the apply after reading the report cannot see these links. The production apply would then write links the rule says must never be written. The live dry run cannot rule this out: parentheticals without keys produce no finding at all.

**Fix:** run the hedge check on the whole item, parentheticals included, before accepting it as plain:

```python
def _classify_item(item, needs, ambiguous, info):
    bare, removed = strip_parentheticals(item)
    keys = keys_in(bare)
    if is_plain(item) and not HEDGES.search(item) and not RANGE.search(item):
        needs.extend(keys)
    elif not keys:
        ambiguous.append(Finding("no_key_item", [], excerpt(item)))
    elif HEDGES.search(item) or RANGE.search(item):
        ambiguous.append(Finding("hedged_item", keys, excerpt(item)))
    else:
        ambiguous.append(Finding("prose_item", keys, excerpt(item)))
    ...
```

Add `test_dependency_lines` cases for `(опционально)`, `(или UL-9)` and `(не обязательно)`. Then re-run the dry run and diff it against `09-BACKFILL-DRYRUN.md` before the lead's yes.

## Warnings

### WR-01: A status change or delete leaves dependent tickets' cached pages stale (readiness and Needs)

**File:** `ui/src/entities/Ticket/api/ticketApi.ts:107-109` (getTicket `providesTags`), `:170-210` (patchTicket), `:213-228` (deleteTicket)
**Issue:** The ticket page's Dependencies card and its readiness tag come from `getTicket(id).dependencies` and `.readiness`. These embed the *other* tickets' status and `closed` flag. `getTicket` provides only `{type: 'Ticket', id}`. `patchTicket` and `deleteTicket` invalidate only their own id plus `'TicketDeps'`, and `getTicket` does not provide `'TicketDeps'`. The comment at 142-147 says a write "can change other tickets' readiness … so every write also invalidates 'TicketDeps'", but no ticket-page query listens to that tag. That comment is therefore wrong for the ticket page.

Repro: on UL-12 (Blocked by UL-7), click UL-7 in the readiness tag, set UL-7 to DONE and press Back. UL-12 is served from the cache (default `keepUnusedDataFor` 60 s, no `refetchOnMountOrArgChange` in `TicketPage.tsx:48-52`). It still shows "Blocked by UL-7" and ✗ open. A deleted need also stays listed with a link that answers 404. The single-link PUT and DELETE pair does this correctly (`dependencyLinkTags`), but the status edit, which is the main way a ticket becomes ready, does not.
**Fix:** in `patchTicket.invalidatesTags`, use the answer to also invalidate every neighbour:

```ts
invalidatesTags: (r, _e, { id }) => [
  { type: 'Ticket', id },
  ...[...(r?.dependencies?.needs ?? []), ...(r?.dependencies?.blocks ?? [])]
    .map((d) => ({ type: 'Ticket' as const, id: d.id })),
  ...
]
```

For `deleteTicket` (no answer body), read the cached ticket's `dependencies` in `onQueryStarted` before the request and invalidate those ids, or have `getTicket` provide `'TicketDeps'` as well. That is coarser, but correct. Add a test that the readiness of UL-12 refetches after UL-7's PATCH.

### WR-02: On update, the dependency 403 comes after the label, phase and ТЗ 422s (create checks it first)

**File:** `api/src/services/ticket_service.py:561-590`; MCP adapter `api/src/mcp_server/tools/tickets.py:699`
**Issue:** D-01 says the rights check runs with "the same ordering as Phase 8 D-13". `create_ticket` follows it: `ensure_dependency_change_allowed` runs before `_check_assignable`, `check_labels`, `_check_phase_exists` and `_resolve_tz_refs`. `update_ticket` checks labels (565), phase (567) and `tz_refs` (570) first, and only then runs the dependency rights check (582). So a plain member who sends `{depends_on: [5], phase_id: 9999}` gets 422 `unknown_phases` rather than 403 `forbidden`. With an over-long label list, the error is `invalid_labels`. MCP `update_ticket` resolves `phase` in the adapter (`_resolve_phase`, line 699), even before the service runs. Codes are a contract (CLAUDE.md "Errors"). `test_the_order_of_checks` even asserts "refused for the right first", but only with a dependency-only patch, so the cross-field order is not tested. This causes no data damage, but the refusal a member sees depends on unrelated fields, and create and update disagree.
**Fix:** move the dependency block, parse included, to sit directly after the assignment block in `update_ticket`. Keep `_check_dependencies` after the rights check, and keep the loop check last. Add a test: a member's PATCH with a changed `depends_on` plus an unknown `phase_id` returns 403. MCP still resolves `phase` first. Either document that, or have the tool parse and compare `depends_on` before `_resolve_phase`.

### WR-03: A backfill re-run brings back links a lead removed; the runbook calls re-runs "always safe"

**File:** `api/src/core/dependency_backfill.py:121-172`, `api/src/cli.py` `_backfill_dependencies`, `deploy/README.md:99`
**Issue:** `plan_backfill` skips only links that are *currently stored* (`already_linked`). Nothing records which links the backfill made. So if the lead removes a wrong backfilled link, which is the README's own undo for one link, the next `--apply` adds it again from the unchanged body text. The ТЗ importer solves the same problem with a ledger (`tz_link_imports`: "never re-adds a link someone removed", CLAUDE.md). README line 99 says "Running it again is always safe: a second `--apply` adds nothing", which is true only if nobody edited the links in between.
**Fix:** the light fix is to state in the README and the CLI help that a re-apply re-adds removed links, and that the backfill is meant to be applied once. The robust fix is to record backfilled pairs in a small ledger table (a 0023 migration). Another option is to skip pairs that a later `DEPENDENCY_CHANGE.removed` payload on that ticket names, for example by scanning `activity_events` for `removed` keys before planning.

### WR-04: `blocks_count` counts closed dependants, so "Blocks N" overcounts; the client claims "open"

**File:** `api/src/services/dependency_service.py:94-103` and `:309-312`; `ui/src/entities/Ticket/model/types.ts:62`; `ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx:233`
**Issue:** The server counts every `ticket_links` row whose `depends_on_id` is the ticket, whatever the dependant's status. An open UL-7 that is needed only by tickets already DONE or WONTFIX shows "Blocks 2" in the phase table, the cycle table and the graph, although nothing waits on it. The UI type says `blocks_count // how many open tickets need this one`, and the card's fallback computes `blocks.filter((r) => !r.closed).length`. That makes two definitions of one number. D-16's "Blocks N" is meant to flag tickets that hold others up.
**Fix:** pick one definition. The useful one is open dependants: join `Ticket` on `TicketLink.ticket_id` and filter `Ticket.status.notin_(CLOSED_STATUSES)` in `row_summaries`, and count only open dependants in `phase_graph`. If "all dependants" is intended, fix the UI comment and the fallback, and document it in the schema docstring.

## Info

### IN-01: The tree's "(see above)" note can point down; the cut notice hard-codes the caps

**File:** `ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx:89-99`; `api/src/core/dep_graph.py:57-91`
**Issue:** `capped_tree` expands each ticket at its first breadth-first occurrence, but the Tree renders depth-first. Take root → [UL-3, UL-5] with UL-3 → [UL-5]: UL-3 > UL-5 is drawn as a repeat "(see above)", but the expanded UL-5 is its next sibling, *below*. The notice also hard-codes "200 tickets, up to 30 levels" instead of using the answer's `max_nodes` and `max_depth`.
**Fix:** reword it ("shown in full elsewhere in this tree"), and interpolate `tree.max_nodes` and `tree.max_depth`.

### IN-02: A pick made while a request runs is cleared and silently dropped

**File:** `ui/src/features/EditTicketDependencies/DependencyPicker.tsx:93-99`, `EditTicketDependencies.tsx:253-254`
**Issue:** While `busy`, the picker still accepts a pick. It calls `setText('')` and `onPick`, and `run` returns early on `inFlight.current` without feedback. The user's choice disappears.
**Fix:** ignore `onChange` while `busy` (keep the text), or queue the pick and run it after the running request.

### IN-03: Impossible-state guard: the card's readiness fallback for an answer without `readiness`

**File:** `ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx:229-234`
**Category:** necessity
**Issue:** `ticket.readiness ?? {…}` rebuilds readiness from the lists for "an older cached copy". Every `TicketResponse` producer goes through `ticket_responses._responses` or `ticket_response` (`api/src/api/v1/ticket_responses.py`), and `readiness` has a `default_factory` (`schemas/ticket.py`). The RTK cache is in memory and is cleared by the bundle reload that brings this code. So the branch guards a state that is very likely unreachable, and its `blocks_count` already disagrees with the server's (WR-04). This rests on judgment: a short deploy-time version skew is not strictly ruled out.
**Fix:** drop the fallback and pass `ticket.readiness` (the tag already renders nothing for a missing readiness), or keep it and make it match the server.

### IN-04: An abbreviation ends the needs clause early, so the keys after it fall to `mentioned_elsewhere` (info)

**File:** `api/src/core/dependency_lines.py:98-115`
**Issue:** `sentence_end` treats any `.` followed by whitespace as the end of the clause. In `Нужны: UL-7, т. е. UL-8.` the clause stops at `т.`. UL-8 is then reported only as info `mentioned_elsewhere`, not as an ambiguous suggestion. The truncated item `т` also produces an empty-key `no_key_item`. This never causes a wrong link, but it hides a probable need in the info bucket.
**Fix:** skip a `.` that follows a one- or two-letter Cyrillic word (`т. е.`, `т. д.`, `см.`). Alternatively, report keys found between the cut and the next real sentence end as `keys_after_semicolon`-style ambiguous findings.

---

_Reviewed: 2026-11-13T04:27:06Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
