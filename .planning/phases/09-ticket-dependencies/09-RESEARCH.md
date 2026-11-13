# Phase 9: Ticket Dependencies - Research

**Researched:** 2026-11-12
**Domain:** brownfield FastAPI + SQLite service/read-model extension; React 19 / AntD 6 / RTK Query UI; a one-off text backfill
**Confidence:** HIGH (every pattern below was read in this repo this session; the only external lookup is AntD 6 Tree, via Context7)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01: Rights (LOCKED, the lead: "Lead + sub-leads").** Adding or removing a dependency link needs `authz.can_assign_others(actor)` (an active lead, an active member with `can_assign`, or SYSTEM). A plain member gets 403 `forbidden` and nothing is written; everyone reads links. Same ordering as Phase 8 D-13: on update the check runs after the adapter loaded the ticket and before any write or `ensure_current`; on create it runs first, before an id is taken, and only when the create carries a non-empty dependency list. A patch whose dependency list equals the stored set is never refused (set comparison), so a plain member's ordinary edit with an unchanged list passes.
- **D-02: Closed (LOCKED, the lead: "DONE or WONTFIX").** A dependency is closed when its status is in `CLOSED_STATUSES`. A ticket is **ready** when every ticket it needs is closed (a ticket with no dependencies is ready). A WONTFIX dependency counts as closed but is shown with a distinct "won't fix" tag so it is noticed. The ready/blocked state of a ticket that is itself closed is not shown as "blocked" (it is done); the planner picks the exact display.
- **D-03: Graph (LOCKED, the lead: "Tree + phase graph").** Ticket page: an expandable tree of what the ticket needs (all levels, transitively) and what it blocks; phase page: a **Graph** view of the phase's tickets laid out in columns by dependency depth (level 0 = needs nothing inside the phase), with links to tickets outside the phase shown as references. No new graph library; it must work at 320 px (columns stack or scroll inside their own container, never the page). Tree depth and node counts are capped server-side so a large graph cannot blow up a response.
- **D-04: No notices (LOCKED, the lead).** Nothing notifies when a ticket becomes ready or when links change: the link event is written with `notify=False` (and is not a Telegram reason). Ready/blocked is computed on read only.
- **D-05: Storage.** New table `ticket_links (ticket_id, depends_on_id, created_at, created_by)`, PK `(ticket_id, depends_on_id)`, `CHECK (ticket_id <> depends_on_id)` (`ck_ticket_links_not_self`), index on `depends_on_id`, FKs to `tickets.id` with `ON DELETE CASCADE` (a deleted ticket drops its links both ways). Migration `0022_<slug>` creates the table only — **no change to `tickets`, no batch mode** (FTS triggers). "Blocks" is the inverse, never stored.
- **D-06: One write path in `ticket_service`.** `create_ticket` / `update_ticket` take `depends_on` (the whole list of ticket ids/refs; `[]` clears; absent or null leaves it unchanged, like `tz_refs`), validated in the service: unknown tickets → 422 `unknown_tickets` (extra `keys`), self → 422 `dependency_self`, a loop through stored links → 422 `dependency_cycle` (extra `path`, the keys of the loop, like `phase_cycle`), more than 30 → 422 `too_many_dependencies` (planner may rename codes; they become a contract). Each effective change writes exactly one `DEPENDENCY_CHANGE {added, removed}` event (keys, sorted by id) on the ticket that changed, through `log_event(..., notify=False)`; an equal set writes nothing. Nothing else writes `ticket_links` (a test locks it, like the ТЗ invariant). Optionally the other ticket's history is not touched (one event, on the needing ticket).
- **D-07: Blocks side editable from the UI (yolo default: "Card with search picker", both sides).** Adding "UL-9 blocks UL-12" from UL-9's page is a write on UL-12's `depends_on` (the service may expose `add_dependency(ticket, depends_on)` / `remove_dependency` helpers used by a small REST pair so a 1-click add does not need the whole list). Same rights, validation and event (on the needing ticket).
- **D-08: REST.** Ticket rows (`TicketResponse`) carry `depends_on` (ids or `{id, key}`), and single-ticket answers (`GET`/`PATCH /tickets/{ref}`) carry a `dependencies` block: `needs [{id, key, title, status, closed}]`, `blocks [...]`, `ready` (bool), `blocked_by` (open needs' keys). A tree endpoint (e.g. `GET /tickets/{ref}/dependencies/tree?direction=needs|blocks`) and the phase graph data on `GET /phases/{num}` (each ticket: `ready`, `blocked_by`, `blocks_count`, `depth`) or a separate `GET /phases/{num}/graph`. The planner picks the exact shapes; list endpoints must not N+1 (one query for all links of the listed tickets). After any route/schema change: OpenAPI export + codegen, committed.
- **D-09: MCP (yolo default: "Extend existing tools").** No new tool; the cap stays 37. `create_ticket` / `update_ticket` take `depends_on` (list of `UL-n`/ints; `[]` clears; absent/null unchanged), same rule and errors as REST, preview not needed (it is an ordinary field like `tz_refs`). `get_ticket` returns `needs` / `blocks` with status, `ready` and `blocked_by`; `my_work` / `list_tickets` rows may carry `ready`/`blocked_by` (planner decides, cheap only). Ticket titles in these blocks are wrapped with `untrusted()`. Docstrings and `_docs/MCP-SETUP.md` (Russian) updated.
- **D-10: Where ready/blocked shows (yolo default).** Ticket page (Dependencies card: needs list with ✓/✗ and status, blocks list, tree), the roadmap phase page tickets table (a **Readiness** column: `Ready` / `Blocked by UL-x, UL-y` / `Blocks N`, both when both apply), and the cycle ticket table if it shares the component (`CycleTicketTable`). Board cards and list rows: deferred.
- **D-11: Backfill (yolo default: "Links from Нужны, check Разблокирует").** CLI `python -m src.cli backfill-dependencies [--apply] [--as <lead>] [--report <path>]`, dry run by default. Parses each ticket body's `**Зависимости.**` line: the `Нужны`/`Нужен`/`Нужна` part gives the links (every `UL-n` key in that part up to `Разблокирует`); `Разблокирует` keys are cross-checked against the inverse and mismatches go to the report, never linked. Body text is untouched. Never guess: a line that does not match the expected shape, a key to a missing/deleted ticket, a self link, a link that would close a loop, a ticket with several dependency lines, or a key inside an obvious negation are reported, not applied. Applying goes through `ticket_service.update_ticket(..., notify=False)` as SYSTEM (or the given lead), is idempotent (existing links skipped) and never removes a link. Output: a Markdown/JSON report (applied, skipped with reason, ambiguous). The dry run against the live data is part of this phase's deliverable (read via REST or a copy of the DB); **apply on production only after the lead's yes.**
- **D-12: Anti-Jira.** Adding a dependency: 2 clicks (**+ Needs** → pick a ticket). Removing: 1 click (×). No new configuration surface.

### Claude's Discretion

- Exact error code names, response shapes, UI copy (English, like the rest of the UI), the tree component (AntD `Tree` or nested list), graph layout details, caps (tree depth, nodes).
- Whether the DEPENDENCY_CHANGE event shows in the activity timeline with a readable line (it should).

### Deferred Ideas (OUT OF SCOPE)

- A bell/Telegram notice "UL-123 is ready to start" when its last dependency closes.
- Blocked markers on board cards and ticket list rows; `?ready=` filter; a whole-project graph.
- Dependency types beyond "needs" (relates-to, duplicates).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DEP-01 | `ticket_links` table (0022, create-table only, not-self CHECK, cascade) | §Migration 0022 (copy `0016` `phase_links` + `0018` `ticket_tz_links` forms); §Pitfall "test_migrations HEAD" |
| DEP-02 | One write rule in `ticket_service` (`depends_on` whole list + add/remove helpers; rights; 422 codes; one `DEPENDENCY_CHANGE` with `notify=False`; nothing else writes) | §Pattern 1 (the `tz_refs` template, file:line), §Pattern 2 (validation order), §Pattern 3 (lift `_find_cycle` to `core/dep_graph.py`), §Layering lock (copy `_tz_link_writes`) |
| DEP-03 | Reads: rows carry `depends_on`; single ticket `needs`/`blocks`/`ready`/`blocked_by`; capped tree; phase graph data; no N+1 | §Pattern 4 (`dependency_service` read model, two statements per response like `tz_service.items_for_tickets`), §Tree caps from live data (depth 23, closure 161, naive tree 83k nodes) |
| DEP-04 | MCP extends `create_ticket`/`update_ticket`/`get_ticket`; cap 37; Russian guide | §MCP (file:line of the three tools, `_ticket_full`, server instructions, guide rows 217-218) |
| DEP-05 | UI: Dependencies card + tree, Readiness column, Graph view, timeline line, 320 px | §UI (EditTicketTz template, CycleTicketTable Difficulty commit 55ce1b3e, PhasePage `ticketsSlot`, AntD 6 Tree, RTK tags, `describeEvent`) |
| DEP-06 | Backfill CLI with dry-run report; `--apply` idempotent, silent | §Backfill: parse rule + taxonomy measured on the 169-ticket copy (423 links on 163 tickets, 0 loops, 0 missing targets) |
| DEP-07 | OpenAPI + codegen; CLAUDE.md, ARCHITECTURE (data model, flow 30, rule 35), MIGRATIONS, CHANGELOG | §Docs checklist; ADR 0027 recommended (plus its `docAnchor.cases.json` case) |
</phase_requirements>

## Summary

Everything this phase needs already exists in the codebase in two halves. The **data/graph half** is the roadmap's `phase_links`: a two-column PK link table with a not-self CHECK and cascading FKs, "blocks" computed as the inverse on read, readiness computed on read, and loops refused by an iterative DFS (`_find_cycle`) that returns the loop path. The **per-ticket write half** is the ТЗ links (`tz_refs`): a whole-list field on `TicketCreate`/`TicketPatch` (so bulk and MCP inherit it), resolved and validated in `ticket_service` before any write, one `*_CHANGE {added, removed}` event per real change, links written only by `ticket_service` (locked by an AST test in `test_layering.py`), one batched query per REST response in `ticket_responses._responses`, and a ticket-page card with a search picker. Phase 9 is these two copied together, plus Phase 8's `can_assign_others` gate placed exactly where `ensure_assignment_allowed` sits.

The live data is richer than the CONTEXT's estimate of ~45 dependency lines: **167 of the 169 tickets carry exactly one `**Зависимости.**` line**. A strict rule (the `Нужны`/`Нужен`/`Нужна` clause up to its first `;` or sentence end, depth-0 keys only, comma-separated items that are plain `UL-n` keys with an optional parenthetical) yields **423 links on 163 tickets, with 0 loops, 0 self links and 0 missing targets**. Everything else falls into 8 small, named ambiguity buckets (listed with counts below) that the report shows and nothing links. The `Разблокирует` sentences disagree with the `Нужны` sentences a lot (85 unmatched "unblocks" claims, 179 needs never mirrored): the cross-check must be an informational section of the report, not an error list.

The graph is deep: the longest dependency chain is 23 levels, the biggest transitive "needs" closure is 94 tickets (UL-115) and the biggest "blocks" closure 161 (UL-4). Expanding the DAG naively as a tree gives up to **83,147 nodes** (UL-106). The tree must therefore be built server-side with **each ticket expanded once** (breadth-first, later occurrences returned as leaf references) and capped (recommend depth 30, 200 nodes, `truncated` flag).

**Primary recommendation:** Copy the `tz_refs` write path and the `phase_links` read/cycle pattern literally; lift `_find_cycle` into a new pure `core/dep_graph.py`; put all dependency reads in a new `services/dependency_service.py`; use the existing `unknown_ticket_keys` code (with `keys`) instead of inventing `unknown_tickets`; give the UI a single-link add/remove REST pair (no whole-list race); record the rights deviation in ADR 0027.

## Project Constraints (from CLAUDE.md)

Directives the plan must honour (from `./CLAUDE.md`; `.claude/CLAUDE.md` is generated and loses where they differ):

- Solo repo: commit straight to `main`... but this phase was set up on branch `feat/ticket-deps` (CONTEXT "Plans against"). Commit on the current branch; no PRs, no worktrees.
- Business logic lives once in services; REST, MCP, CLI are thin adapters. **Adapters commit, services only flush.**
- **Every ticket change goes through `ticket_service` / `log_event`.** Never write `ActivityEvent`/`Notification` rows by hand. `notify_user` is only for the eight event-less reasons (no change here).
- **Authorization lives in services** (MCP bypasses FastAPI dependencies). The row-dependent check runs after the adapter loaded the ticket, before any write or `ensure_current` (ADR 0026, D-13).
- New routes use `get_current_user` (forced-change gate).
- **Never use Alembic batch mode on `tickets` or `comments`.** Next revision is `0022_<slug>.py`. Migrations must work with the previous release's code.
- **SQLite transactions are BEGIN IMMEDIATE and short**; no network in a transaction (none here).
- **Contract:** after any route/schema change, export OpenAPI (`cd api && .venv/bin/python -m src.export_openapi openapi.json`), run `npm --prefix ui run codegen`, commit both; never hand-edit `ui/src/shared/api/generated/`.
- **FSD import direction** `app → pages → widgets → features → entities → shared`; cross-slice imports only through `index.ts`; widget → widget imports are not allowed (PhaseDetail takes a `ticketsSlot`).
- MCP: flat verb tools, `_actor(db)` first, user text wrapped by `untrusted()`, `ticket` args are `TicketRefInput`; the cap is 37 and `test_mcp.py` locks the names.
- Enum/kind values are mirrored by hand in the UI: a new event kind goes into `api/src/core/enums.py` **and** `ui/src/entities/Notification/model/types.ts` (+ `describeEvent.ts`).
- Errors: services raise `AppError` subclasses with stable codes; codes are a contract; `api/src/core/errors.py`'s docstring catalogues every code.
- No secrets in the repo or docs; the backfill must not read `.env` or call the live API from the agent.
- Docs: every deviation is an ADR; repo docs are bundled into the app (a new ADR needs a `docAnchor.cases.json` case).
- Checks before a deploy: `npx tsc -b`, `npx eslint .`, `npx vitest run` in `ui/`; the api suite; ruff 0.17.2 (`uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`). Deploy only when asked; apply the backfill on production only after the lead's yes.
- Anti-Jira: 1–2 clicks per action, no new configuration surface.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Link storage, not-self, cascade | Database (`ticket_links`, migration 0022) | — | Constraints belong in the schema; CHECK + FK CASCADE need `foreign_keys=ON` (set in `core/db.py:52`) |
| Write rule (rights, self, cap, existence, loop, event) | API service (`ticket_service`) | pure core (`core/dep_graph.find_cycle`) | One write path for REST, bulk, MCP, CLI (D-06); MCP bypasses FastAPI deps |
| Readiness, needs/blocks, tree, phase depth | API service (`dependency_service`, read model) | pure core (`core/dep_graph`: layering, capped tree) | Computed on read, never stored (D-04, D-05) |
| Add/remove single link (blocks side) | API REST adapter (`api/v1/tickets.py` or a new `api/v1/ticket_dependencies.py`) | service helpers `add_dependency` / `remove_dependency` | 1-click UI add without whole-list race (D-07, D-12) |
| MCP exposure | MCP adapter (`mcp_server/tools/tickets.py`, `serializers._ticket_full`) | — | No new tool (cap 37) |
| Dependencies card, picker, tree | Browser (`features/EditTicketDependencies`) | entities (`entities/Ticket` readiness primitives) | Same slot pattern as `EditTicketTz` |
| Readiness column, Graph view | Browser (`widgets/CycleTicketTable`, new `widgets/PhaseDependencyGraph`, composed in `pages/PhasePage`) | — | PhaseDetail receives the table through `ticketsSlot` |
| Backfill parse | pure core (`core/dependency_lines.py`) | CLI adapter (`cli.py backfill-dependencies`) applying through `ticket_service.update_ticket(..., notify=False)` | Parser testable without DB; CLI owns commit |

## Standard Stack

No new packages on either side. [VERIFIED: phase scope D-03 "No new graph library"; `ui/package.json` antd `^6.3.1`, installed `6.3.6` via `node -e require('./node_modules/antd/package.json').version`]

### Core (already in the repo)
| Library | Version | Purpose | Why |
|---------|---------|---------|-----|
| SQLAlchemy async + aiosqlite | <2.1 (pinned in `api/uv.lock`) | `TicketLink` model, batched `IN` queries | The repo's ORM |
| Alembic | locked | `0022_ticket_links.py` via `op.create_table` | Table-level FK options reflect, so `alembic check` stays clean (0018 docstring) |
| Pydantic | locked | `depends_on: list[TicketRefInput]` on `TicketCreate`/`TicketPatch` | Raw values reach `parse_ticket_ref` (strict) |
| antd | 6.3.6 installed | `Tree`, `Select` (search picker), `Table` column, `Segmented` (Table / Graph) | Already used: `Tree` in `widgets/DocsTree`, `Segmented` in `CyclesPage`, `TzPage` |
| RTK Query | ^2.11 | hand-written ticket endpoints (ticket routes are not generated) + generated roadmap endpoints | Ticket tag `tickets` is not in `GENERATED_TAGS` (`ui/openapi-config.mjs`) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| AntD `Tree` | nested `<ul>` list | A list is simpler to test but loses keyboard expand/collapse; `DocsTree` already sets the AntD Tree precedent and CSS for ellipsis. Use `Tree`. |
| New code `unknown_tickets` | existing `unknown_ticket_keys` (extra `keys`) | Reuse: it is already a contract with the same extra (`daily_service.py:242-244`, `report_service.py:333`), and `getErrorKeys` already reads it in the UI. The UI's global copy says "in your report", so the card renders its own line (as `EditTicketTz.patchErrorContent` does). |
| Phase graph inside `GET /phases/{num}` | separate `GET /phases/{num}/graph` | Separate is lazy (only the Graph view fetches it) but needs its own `cacheTags.ts` entry. Readiness for the table should ride on the ticket rows instead (works for the cycle table too). Recommend: rows carry readiness; graph is `GET /phases/{num}/graph`. |

**Installation:** none.

## Package Legitimacy Audit

No external packages are installed by this phase (backend and UI use only libraries already locked in `api/uv.lock` and `ui/package-lock.json`).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | — |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 Writes                                                     Reads
 ──────                                                     ─────
 REST PATCH/POST/bulk  ─┐                                   REST GET /tickets?…, /cycles/…, /phases/{num}
 REST POST/DELETE       │                                     │
  /tickets/{ref}/deps  ─┤                                     ▼
 MCP create/update     ─┤                         ticket_responses._responses(tickets)
 CLI backfill (--apply)─┘                           ├─ tz_service.items_for_tickets   (existing)
          │                                         └─ dependency_service.row_summaries(ids)
          ▼                                              2 statements: needs⋈status, blocks count
 ticket_service.create_ticket / update_ticket                     │
   1. parse refs (parse_ticket_ref, 422 invalid_ticket_key)       ▼
   2. compare set with stored ─ equal? ── yes ─► no-op    TicketResponse.depends_on / readiness
   3. can_assign_others? ── no ─► 403 forbidden
   4. self / cap / existence / loop (core.dep_graph.find_cycle)   GET /tickets/{ref}  → + dependencies block
   5. write diff to ticket_links (only here)                      GET /tickets/{ref}/dependencies/tree?direction=
   6. log_event(DEPENDENCY_CHANGE {added, removed}, notify=False)    → core.dep_graph.capped_tree (BFS, expand once)
          │                                                       GET /phases/{num}/graph
          ▼                                                          → core.dep_graph.layer_depths (in-phase longest path)
 adapter commits (REST / MCP / CLI)                               MCP get_ticket → needs/blocks (titles untrusted())

 Delete ticket ──► SQLite FK ON DELETE CASCADE drops its links both ways (no event)
```

### Recommended Project Structure
```
api/
├── alembic/versions/0022_ticket_links.py     # create_table + index only
├── src/core/dep_graph.py                      # pure: find_cycle (lifted), capped_tree, layer_depths
├── src/core/dependency_lines.py               # pure: backfill parser + classification
├── src/models/ticket_link.py                  # TicketLink (or add to models/ticket.py); export in models/__init__.py
├── src/services/ticket_service.py             # depends_on on create/update, add_dependency/remove_dependency, _set_dependency_links
├── src/services/dependency_service.py         # read model: row_summaries, ticket_block, tree, phase_graph
├── src/schemas/ticket.py                      # depends_on input/output, TicketDependencies, DependencyRef, tree node
├── src/api/v1/ticket_responses.py             # one dependency_service call per response
├── src/api/v1/tickets.py (or ticket_dependencies.py)  # POST/DELETE single link, GET tree
├── src/api/v1/roadmap.py                      # GET /phases/{num}/graph
├── src/mcp_server/tools/tickets.py            # depends_on args; get_ticket needs/blocks
└── src/cli.py                                 # backfill-dependencies
ui/src/
├── entities/Ticket/ (types, api, ui/ReadinessTag, ui/DependencyTree)
├── features/EditTicketDependencies/           # the card: Needs, Blocks, + Needs / + Blocks pickers, ×, tree
├── widgets/CycleTicketTable/                  # Readiness column (opt-in prop)
├── widgets/PhaseDependencyGraph/              # columns by depth, external refs
└── pages/PhasePage/                           # Segmented Table | Graph composed into ticketsSlot
```

### Pattern 1: The `tz_refs` template (copy for `depends_on`)

Verified line by line this session:

| Step | Where (tz_refs) | What to copy |
|------|-----------------|--------------|
| Schema input | `api/src/schemas/ticket.py:32-43` (`TzCodeInput = Annotated[Any, WithJsonSchema(...)]`, `TZ_REFS_HARD_MAX = 200`), `:120-122` (`TicketCreate.tz_refs`, `default_factory=list`), `:148-150` (`TicketPatch.tz_refs`, `default=None`, optional but **not nullable**) | `depends_on: list[TicketRefInput]` (reuse `TicketRefInput`, `:16-18`); hard cap e.g. `DEPENDS_ON_HARD_MAX = 200`; `BulkPatchItem(TicketPatch)` (`:186-187`) inherits it automatically |
| Hard-cap code | `api/src/main.py:179-180`: `if "tz_refs" in loc[1:] and err.get("type") == "too_long": return "invalid_tz_refs"` | add the same branch for `depends_on` → the cap code (`too_many_dependencies`) |
| REST create | `api/src/api/v1/tickets.py:163-177` passes `tz_refs=data.tz_refs` | pass `depends_on=data.depends_on` |
| REST patch/bulk | `tickets.py:241` `patch = data.model_dump(exclude_unset=True)`; bulk `:196-201` | nothing to add: the key flows through `patch` |
| Service create | `ticket_service.py:191` rights first (`ensure_assignment_allowed(actor, (), assignees)`), `:195-196` resolve before the insert ("so a refused list writes no ticket and takes no id"), `:244-253` event after CREATE (and PHASE_CHANGE) with `notify=False` | `depends_on`: rights only when non-empty, resolve before `_next_ticket_id`, `DEPENDENCY_CHANGE {added, removed: []}` after the TZ_CHANGE, `notify=False` (D-04 anyway) |
| Service update | `ticket_service.py:401-404` rights after load, before any write; `:409-412` resolve and strip the key from `patch`; `:418-422` `ensure_current` only after all checks; `:529-539` event only `if added or removed` | same placement: dependency checks between `:404` and `:413` (before `ensure_current`) |
| Link writer | `_set_tz_links` `ticket_service.py:321-355`: read current, diff, `delete(...).where(..in_(removed))`, `db.add(Link(..., created_at=now, created_by=actor_id))`, `flush`, return sorted added/removed | `_set_dependency_links` returning keys sorted by id |
| `updated_at` | docstring `ticket_service.py:30-31`: "a links-only change leaves the ticket's `updated_at` as it was" | same (only link rows change) |
| Response | `ticket_responses.py:65-85` one `tz_service.items_for_tickets` call per response; `:92-100` single answers add `tz_items` | one `dependency_service` call per response; single answers add `dependencies` |
| Read query | `tz_service.items_for_tickets` (`tz_service.py:322-`): "One statement for the whole response (D-17), none for an empty list" | `row_summaries(db, ids)`: (a) `select(TicketLink.ticket_id, TicketLink.depends_on_id, Ticket.status).join(Ticket, Ticket.id == TicketLink.depends_on_id).where(TicketLink.ticket_id.in_(ids))`; (b) `select(TicketLink.depends_on_id, func.count()).where(TicketLink.depends_on_id.in_(ids)).group_by(...)` |
| Writer lock | `api/src/tests/test_layering.py:309-430` (`TZ_LINK_WRITER`, `_SQL_WRITE`, `_TZ_LINK = ("TicketTzLink", "ticket_tz_links")`, `_tz_link_writes`, the 10 `_TZ_LINK_WRITE_FORMS`, `test_only_ticket_service_writes_tz_links`, `test_the_tz_link_rule_sees_the_writer`) | generalise `_tz_link_writes(tree)` to `(tree, model, table)` and add the same 4 tests for `("TicketLink", "ticket_links")` |
| UI card | `ui/src/features/EditTicketTz/EditTicketTz.tsx:102-246` (Select with `showSearch`, `value={null}`, `popupMatchSelectWidth={false}`, popup `maxWidth: 'min(480px, calc(100vw - 48px))'` (UAT fix), `inFlight` ref guard `:127-138`, × button `size={compact ? 'small' : 'middle'}`) | Dependencies card; but use the single-link REST pair, so no whole-list race (see Pitfall 6) |
| Event line | `ui/src/entities/Notification/lib/describeEvent.ts:27, 79-89, 164` | `describeDependencyChange`: `needs UL-7, UL-8` / `no longer needs UL-9` (same 3-shown + "and N more" rule) |

### Pattern 2: Validation order inside `ticket_service` (recommended, makes D-01 and D-06 concrete)

```python
# Source: shape of ticket_service.update_ticket :399-412 and authz.ensure_assignment_allowed :58-68
# update_ticket, right after the assignees block and before ensure_current:
if "depends_on" in patch:
    wanted = _parse_dependency_refs(patch["depends_on"])        # parse_ticket_ref each, dedupe keep order
    current = await _dependency_ids(db, ticket.id)              # one SELECT
    if set(wanted) != current:                                  # D-01: equal set never refused
        ensure_dependencies_allowed(actor)                      # can_assign_others else 403 forbidden
        await _check_dependencies(db, ticket.id, wanted)        # self, cap, existence, loop (in this order)
    dep_change = wanted
    patch = {k: v for k, v in patch.items() if k != "depends_on"}
```

- **Parse first** (pure, no DB): a malformed element is 422 `invalid_ticket_key` (`ticket_keys.py:33`: `UnprocessableError("invalid_ticket_key", _INVALID_DETAIL)`). Parsing is needed to compare sets, so it necessarily precedes the 403. Document this ("a plain member sending a malformed key gets 422, not 403") or treat a parse failure from a non-allowed actor as 403; recommend parse-first and say so in the docstring.
- **Rights second**, only when the set differs. Put the helper in `authz.py` next to `ensure_assignment_allowed` (e.g. `ensure_dependency_change_allowed(actor)` raising `ForbiddenError("forbidden", <detail>)`), so the rule lives in authz like Phase 8.
- **Then** self (`dependency_self`) → cap (30) → existence (`unknown_ticket_keys`, `extra={"keys": [...]}` sorted by id) → loop (`dependency_cycle`, `extra={"path": ["UL-12", "UL-9", "UL-12"]}`).
- Create path: a new ticket has no dependants, so **self and loop cannot occur**; only rights (when non-empty), cap and existence, all **before** `_next_ticket_id` (`ticket_service.py:198`).
- Bulk (`tickets.py:184-203`) calls `update_ticket` per item in one transaction; each item flushes, so item 2's loop check sees item 1's new links (SQLAlchemy autoflush before the SELECT). Add a test: a bulk with A→B and B→A is refused as a whole.
- Concurrency: SQLite `BEGIN IMMEDIATE` serialises writers (`core/db.py`), so two leads adding A→B and B→A at once cannot both pass the loop check.

### Pattern 3: Lift `_find_cycle` into a pure core module

`roadmap_service._find_cycle` (`roadmap_service.py:495-516`) is already generic (`def _find_cycle[N](edges: dict[N, list[N]], start: N) -> list[N] | None`), iterative, visited-set bounded, deterministic. It is used at `:546` (`_check_links`), `:967` (file loop check) and `:1168` (import edges). Move it to `api/src/core/dep_graph.py` as `find_cycle` and import it from both `roadmap_service` and `ticket_service` (keep a `_find_cycle = find_cycle` alias or update the 3 call sites; `test_roadmap_*` tests call through the service, so behaviour is unchanged). Add in the same module:
- `layer_depths(nodes, edges) -> dict[node, int]`: depth = 0 for a node with no in-set needs, else 1 + max depth of its in-set needs (longest path; the graph is acyclic by the write rule, but guard with a visited set anyway).
- `capped_tree(root, edges, *, max_depth, max_nodes) -> (tree, truncated)`: BFS; a node is **expanded once**; later occurrences are leaves with `repeat: true`; stop expanding at `max_depth`; stop adding at `max_nodes` and set `truncated`.

The loop check for tickets mirrors `_check_links` (`roadmap_service.py:527-548`): load **all** `ticket_links` edges (425 rows today: one cheap SELECT), replace this ticket's own edges with the new list, sort adjacency by id for a deterministic path, run `find_cycle(edges, ticket.id)`, map ids to keys for `path`. `_cycle_error` (`:519-524`) is the message/extra shape to copy:
```python
# Source: api/src/services/roadmap_service.py:519-524
return UnprocessableError(
    "phase_cycle",
    f"That makes phases wait on each other in a loop: {' → '.join(path)}.",
    extra={"path": path},
)
```

### Pattern 4: Read model (`dependency_service`)

- `row_summaries(db, ids) -> dict[int, DepSummary]` where `DepSummary = (depends_on: list[str] keys sorted by id, blocked_by: list[str] open needs' keys, ready: bool, blocks_count: int)`. Two statements per response, none for an empty list. `ready = all(status in CLOSED_STATUSES)`; `CLOSED_STATUSES = {"DONE", "WONTFIX"}` [VERIFIED: api/src/core/enums.py:31].
- `ticket_block(db, ticket_id) -> needs [{id, key, title, status, closed}], blocks [...], ready, blocked_by` (two statements: needs ⋈ tickets, blockers ⋈ tickets).
- `tree(db, ticket_id, direction, *, max_depth=30, max_nodes=200)`: load all edges once (small), then `core.dep_graph.capped_tree`; then one `select(Ticket.id, Ticket.title, Ticket.status).where(Ticket.id.in_(visited))`.
- `phase_graph(db, phase_id)`: tickets in the phase, their needs and blockers (in or out of the phase), depths from `layer_depths` over in-phase edges only; external tickets returned as references `{id, key, title, status, closed}` with which in-phase tickets need them / are needed by them.
- `ticket_service` must not import `dependency_service` if `dependency_service` imports `ticket_service` (the ТЗ precedent: `ticket_service` docstring `:31-32` "never imports the ТЗ service"). Keep `dependency_service` model-only.

**Where readiness goes on rows:** put `depends_on` (keys) plus a small `readiness {ready, blocked_by, blocks_count}` on **every** `TicketResponse` (DEP-03 "every ticket row carries its `depends_on`"). Then the Readiness column works on both `PhasePage` and `CyclesPage` (both feed `CycleTicketTable` with `TicketResponse` rows) with no extra request, and the phase graph endpoint only adds depth and external refs.

### Pattern 5: UI composition

- **Ticket page:** `pages/TicketPage/TicketPage.tsx:136` renders `<EditTicketTz ticket={data} />` in the right column; add `<EditTicketDependencies ticket={data} />` next to it (right column, `lg={7}`; full width below `lg`). `selectCanAssignOthers` (`entities/User/model/selectors.ts:24-25`) hides **+ Needs**, **+ Blocks** and × for plain members (the server refuses anyway).
- **Picker:** reuse `useSearchTicketsQuery` (`entities/Ticket/api/ticketApi.ts`, `GET /search?q=&limit=`, `keepUnusedDataFor: 30`) with the 250 ms debounce pattern from `widgets/QuickOpen/QuickOpen.tsx` (`DEBOUNCE_MS = 250`, `useDebounced`). Keep `kind === 'ticket'` hits only (search also returns comment hits; dedupe by `ticket_id`), drop the ticket itself and the ones already linked; an `exact` hit (typed `UL-42` / `42`) comes first (`SearchHit.exact`).
- **Tree:** AntD `Tree` with `treeData` built from the server tree; keys must be **unique across the whole tree** [CITED: AntD 6.5 Tree docs via Context7, `treeData` "key 在整个树范围内唯一"], so use path keys (`UL-12/UL-9/UL-4`), not ticket keys (a DAG repeats tickets). `titleRender` renders a `Link` + status tag + ✓/✗; `selectable={false}`, `blockNode`, `showLine`. Do **not** set `height` (it turns on virtual scroll and disables horizontal scroll [CITED: same table, `height`]); wrap the Tree in a `div` with `overflowX: 'auto'` so a deep tree scrolls inside its card at 320 px (D-03), and reuse the `DocsTree.css` ellipsis rules. `defaultExpandAll` only applies at mount [CITED: AntD Tree FAQ], so control `expandedKeys` (start with level 1 expanded).
- **Readiness column:** follow commit `55ce1b3e` (Difficulty): one column object in `widgets/CycleTicketTable/CycleTicketTable.tsx:129-137` style, a field on `CycleTableTicket` (`sortTickets.ts:5-18`, optional so both `TicketResponse` and hand-written `Ticket` fit), width counted into `scrollX` (`:158-160`), test in `CycleTicketTable.test.tsx`, plus `PhasePage.test.tsx` / `CyclesPage.test.tsx` fixture updates. Make it opt-in (`showReadiness` prop) if the cycle page should not get it; D-10 says the cycle table gets it "if it shares the component" — it does.
- **Graph view:** `pages/PhasePage/PhasePage.tsx:107-111` builds `ticketsSlot={<CycleTicketTable tickets={currentData.tickets} />}`. Put a `Segmented` (Table | Graph) there and render `widgets/PhaseDependencyGraph` for Graph (a widget cannot import another widget, so the page composes). Columns by depth inside a horizontally scrolling container at `md+`; stacked "Level 0 / Level 1 …" sections below `md`. No SVG edges needed: each card lists `needs UL-x` chips (in-phase as anchors, external as `TicketKey` links).
- **Tags:** ticket routes are hand-written (`ticket` tag is not in `GENERATED_TAGS`). New hand-written endpoints in `entities/Ticket/api/ticketApi.ts`: `addDependency`, `removeDependency`, `getDependencyTree`. Add a tag type `'TicketDeps'` to `shared/api/rtkApi.ts` `tagTypes` (`:169-`). The add/remove mutations must invalidate **both** tickets (`{type:'Ticket', id: needing}`, `{type:'Ticket', id: needed}`), `{type:'Ticket', id: 'EVENTS-<needing>'}`, `'TicketDeps'`, `'Phase'`, `'cycles'`, `{type:'TicketList', id:'LIST'}`. Add `'TicketDeps'` to the existing `createTicket`, `patchTicket`, `deleteTicket`, `bulkPatchTickets` invalidations (any status change can flip someone's readiness). The generated roadmap query `getPhaseGraph` needs its own `providesTags: (_r,_e,{num}) => [{type:'Phase', id:num}, 'TicketDeps']` in `entities/Phase/api/cacheTags.ts` — that file says "a new roadmap query must get its own entry below".

### Anti-Patterns to Avoid
- **Whole-list PATCH from the UI for single adds:** the ТЗ card needed an in-flight ref because two quick picks sent two whole-list PATCHes and the second undid the first (STATE.md, UAT 7). The add/remove pair avoids it by design.
- **Storing `blocks`, `ready` or depth:** all derived on read (D-04, D-05), like `phase_links`.
- **A `relationship()` from `Ticket` to `TicketLink` with ORM cascade:** not needed (reads are explicit queries) and it would mean ORM-side deletes that bypass the writer lock test. Rely on the DB FK CASCADE, as `ticket_tz_links` does (`tickets.py:265` comment).
- **Naming `TicketLink` inside `api/v1/tickets.py`:** `_tz_link_writes` flags any `db.delete(x)` in a module that names the link model (`test_layering.py` "session_delete" rule); the generalised check would then flag the existing `await db.delete(ticket)` (`tickets.py:266`). Keep link-model references in services.
- **Expanding the DAG as a naive tree:** 83,147 nodes for UL-106 on today's data.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Loop detection | a new recursive DFS | `roadmap_service._find_cycle` lifted to `core/dep_graph.find_cycle` | Already iterative, bounded, deterministic, tested (T-05.2-09) |
| Ticket ref parsing | regex in the service or schema | `core/ticket_keys.parse_ticket_ref` (`:36-50`, `_MAX_ID = 999_999_999`) | Strict: `true`/`3.0` refused; the only parser (CLAUDE.md) |
| Unknown-key error | a new code | `unknown_ticket_keys` + `extra={"keys": [...]}` | Existing contract; UI `getErrorKeys` reads it |
| Writer lock test | a new grep test | generalise `test_layering._tz_link_writes` | Catches 10 write forms incl. raw SQL and session delete |
| Ticket search picker | a new search endpoint | `GET /search` via `useSearchTicketsQuery` | Key-exact hit first, FTS5 |
| Tree widget | custom expand/collapse | AntD `Tree` (as `DocsTree`) | Keyboard and a11y for free |
| Graph layout | a graph library | longest-path layering in `core/dep_graph` + CSS columns | D-03 forbids a new library; depth layering is ~15 lines |

**Key insight:** the two halves (phase links, ТЗ links) are both shipped, reviewed and UAT-ed. Every deviation from them is a new review surface; copy them.

## Runtime State Inventory

Not a rename/refactor phase, but the backfill writes data, so the inventory that matters:

| Category | Items Found | Action Required |
|----------|-------------|-----------------|
| Stored data | Production `tickets.body_md` holds 167 `**Зависимости.**` lines (snapshot 2026-11-12); no `ticket_links` rows exist yet | Backfill dry run (report) now; `--apply` on production only after the lead's yes (D-11). Bodies are never edited. |
| Live service config | None — verified: no GitHub/Telegram/Resend config references ticket links | none |
| OS-registered state | None — no new worker job or cron (the backfill is a one-shot CLI) | none |
| Secrets/env vars | None — no new env keys (caps are constants, not settings: anti-Jira "no configuration surface") | none |
| Build artifacts | `api/openapi.json` and `ui/src/shared/api/generated/trackerApi.ts` change (new fields, new routes) | export + codegen, commit both (CI `contract` job) |

## Backfill: parse rule and measured taxonomy (DEP-06)

Measured with a throwaway script (`/private/tmp/claude-501/-Users-soadap-Library-Mobile-Documents-com-apple-CloudDocs-Developer-ulbitv-project-tracker/bd356e5c-5130-4ced-81d1-b63c56c8344c/scratchpad/scripts/backfill_probe.py` and `items.py`) over the provided 169-ticket copy (ids 3-207, 36 gaps incl. UL-13..UL-46 and UL-121..122; statuses TODO 86, BACKLOG 74, DONE 9). Read-only; no live API call. [VERIFIED: local run this session]

### Recommended rule (pure, in `core/dependency_lines.py`)

1. **Anchor:** a body line matching `^\s*(?:[-*]\s+)?\*\*Зависимости\.\*\*\s*(.*)$`. Not the bare word: UL-7 also has `- apps/api/README.md … «Dependency rules»: зависимости только через catalog:` which must not count. Zero lines → `no_dependency_line` (info). Two or more → `several_dependency_lines` (ambiguous, nothing linked).
2. **Explicit none:** the rest starts with `Ничего не ждёт` or `Ничего не нужно` → `explicit_none` (info).
3. **Needs clause:** the first `Нужны|Нужна|Нужно|Нужен` (capitalised, at the start of the rest or right after `. ` / `; `), with or without a colon. **Caution:** `Нужен` is not `Нужн`+`ен` — a regex `Нужн(?:ы|ен|на|о)` misses all 29 `Нужен:` lines (the first probe run did exactly that). Use `Нужн[ыао]|Нужен`. Lower-case `нужен` (UL-10 "…CodeRabbit нужен публичный репозиторий…", and every "Макет не нужен") is never an anchor.
4. **Clause end:** the first `.` followed by whitespace or end of line, at parenthesis/guillemet depth 0 and outside backticks (`(`…`)`, `«`…`»`, `` ` ``). The **head** is the clause up to its first depth-0 `;`.
5. **Items:** split the head at depth-0 commas. An item is **plain** when, after removing parentheticals, it is one or more `UL-n` joined by ` и ` or `/` (`UL-4 и UL-5`, `UL-189 / UL-192`). Only plain items link. Keys inside parentheses never link (UL-186: `UL-185 (API afterSeq есть с UL-183)` must not link UL-183).
6. **Not linked, reported:** keys after the head's `;`, keys in any other sentence, prose items, hedged items, key-less items, ranges.
7. **Разблокирует:** the sentence after `Разблокирует` (colon optional). Its keys are cross-checked against the inverse of the links found; ranges (`UL-6…UL-12`, `UL-103–UL-107`) are reported, never expanded. Informational only.
8. **Per link:** drop a self link (`self_link`), a key with no ticket (`missing_target`), an existing link (`already_linked`, idempotence); then the loop check runs in `update_ticket` itself (a refused ticket → `would_loop` with the path; the CLI catches the `UnprocessableError` per ticket in a SAVEPOINT (`db.begin_nested()`) so one bad ticket does not abort the rest — or pre-checks with `core.dep_graph.find_cycle` over stored + planned edges and skips).
9. **Apply:** per ticket, `update_ticket(db, actor=<lead or SYSTEM>, ticket=t, patch={"depends_on": current_keys + new_keys}, notify=False)`; never removes (current ⊆ new), one `DEPENDENCY_CHANGE` per touched ticket; the CLI commits once at the end (all-or-nothing like `import-tz`). Prefer `--as <lead>` like `import-tz` (events credit the lead; SYSTEM shows as "Tracker").

### Taxonomy on the live copy (counts)

| Bucket | Count | Tickets / example | Disposition |
|--------|-------|-------------------|-------------|
| Links from plain items | **423 links on 163 tickets** | e.g. UL-157 → UL-141, UL-142, UL-207 | apply |
| `no_dependency_line` | 2 | UL-4, UL-5 | info |
| `several_dependency_lines` | 0 | — | (ambiguous if it ever happens) |
| `explicit_none` | 2 | UL-3 "Ничего не ждёт", UL-167 "Ничего не нужно" | info |
| `no_needs_clause` | 1 | UL-10 (prose "нужен публичный репозиторий", mentions UL-9) | ambiguous |
| `prose_item` (key with words around it) | 3 items, 4 keys | UL-102 "контракт `AiRequest` и событий из UL-101"; UL-110 "готовые тесты-кирпичи UL-187"; UL-198 "UL-197 и готовые шаги сценария: UL-143" | ambiguous, suggested keys listed (lead adds in 2 clicks each) — see Open Question 1 |
| `hedged_item` (`или`, `если`, `желател…`, `лучше`, `по роадмапу`) | 1 | UL-197 "прод-compose из UL-162 или dev-compose из UL-123" (its other items UL-207, UL-156 still link) | ambiguous |
| `no_key_item` (free text) | 2 | UL-114 "основные тикеты фазы 13 на проде", UL-199 "остальные тикеты фазы 5" | ambiguous note |
| `keys_after_semicolon` | 9 tickets, 13 keys | UL-99 `; источники … — UL-61, UL-95, UL-93`; UL-103 `; показ — через панель UL-102`; UL-110 `; GitHub — UL-76, UL-77`; UL-114 `; UL-83 (…) как готовый чек-лист`; UL-115 `; UL-164`; UL-116 `; по роадмапу … (UL-115)`; UL-120 `; … UL-105, если он сделан`; UL-127 `; повтор проверяется после UL-126`; UL-175 `; на сервер — после UL-163` | ambiguous (some are real: UL-110, UL-115) |
| `key_in_parentheses` | 1 | UL-186 (UL-183) | not linked, info |
| `mentioned_elsewhere` (keys in other sentences of the line) | 38 tickets | mostly "см. правило в UL-139" (19), "CI-тикет UL-9", "Открытый сокет … закрывает UL-187" | info, never linked |
| `missing_target` in Нужны | 0 | — | — |
| `missing_target` in Разблокирует | 1 | UL-9 → UL-31 (deleted) | cross-check note |
| `self_link` | 0 | — | — |
| loops among the 423 links | 0 | — | — |
| `range` in Разблокирует | 2 | UL-3 `UL-6…UL-12`, UL-98 `UL-103–UL-107` | cross-check note |
| Разблокирует claims with no matching need | 85 | e.g. UL-6 → UL-155, UL-7 → UL-140 (the other ticket does not list it in its Нужны) | cross-check section, counts + list |
| Needs not mirrored in any Разблокирует | 179 | e.g. UL-6 needs UL-4, but UL-4 has no dependency line | cross-check section |

Graph facts for caps (same data, 425-link superset): longest chain **23**, largest transitive needs closure **94** (UL-115), largest transitive blocks closure **161** (UL-4), max direct needs 7, max direct blockers 15, naive tree expansion up to **83,147** nodes; per phase at most 27 tickets (phase 3), 220 in-phase edges and 205 cross-phase edges. Needed-ticket statuses: DONE 35, TODO 233, BACKLOG 158.

**Deliverable for the dry run:** the CLI reads from the configured DB. Two clean ways to produce the report over live data without touching production: (a) run it against a local copy of the production DB (backup restore, `deploy/README.md`), or (b) give the CLI a preview-only `--from-json <tickets.json>` input (refuses `--apply`) and run it on the provided copy. (b) is reproducible in CI-free local runs and needs no DB copy; recommend (b) plus a trimmed test fixture (id, key, status, the one `**Зависимости.**` line) committed under `api/src/tests/fixtures/` for the parser tests.

## Common Pitfalls

### Pitfall 1: `test_migrations.py` pins HEAD to the sub-lead migration
**What goes wrong:** `HEAD = _SUB.revision` (`api/src/tests/test_migrations.py:54`); `test_upgrade_from_empty` asserts `_version(db) == HEAD` (`:184`), so adding 0022 fails it.
**How to avoid:** add `_deps_migration()` (load by slug, e.g. `*_ticket_links.py`, like `_sub_lead_migration` `:45-48`), set `HEAD = _DEPS.revision`, pin `SUB_REV = _SUB.revision` for `test_sub_lead_migration_adds_and_drops_can_assign` (`:2468-2497`, which upgrades to `HEAD`), and add an 0022 up/down test modelled on `test_tz_migration_upgrade_keeps_tickets_and_triggers` (`:1592-1660`: same triggers, `tickets_fts` still matches, CHECK raises, cascade on ticket delete) and `…downgrade_drops_only_the_tz_schema` (`:1662-1694`).

### Pitfall 2: FK cascade needs `PRAGMA foreign_keys=ON`
**What goes wrong:** cascades silently do nothing on a connection without the pragma (SQLite default off).
**How to avoid:** app engines set it (`core/db.py:52`); raw `sqlite3` in migration tests must set it before asserting the cascade (check how the ТЗ cascade test does it). `delete_phase` additionally deletes links explicitly "so the links never depend on the connection's `foreign_keys` setting" (`roadmap_service.py:614-640`); for tickets, the REST delete (`tickets.py:258-267`) is ORM `db.delete(ticket)` and relies on the cascade like ТЗ links do. Any member may delete a ticket (no `require_lead`), which also drops its links without an event — accepted, same as ТЗ links; say so in docs.

### Pitfall 3: Model and migration must match for `alembic check`
**What goes wrong:** CI runs `alembic check`; inline `REFERENCES … ON DELETE` on an added column does not reflect (0016 docstring), but `op.create_table` table-level FKs do.
**How to avoid:** create with `op.create_table` (exact 0016 `phase_links` form, `0016_roadmap.py:80-96`, plus `created_at DateTime(timezone=True) NOT NULL` and `created_by Integer FK users.id NULL` like `0018_tz_coverage.py:81-82`), index `ix_ticket_links_depends_on_id`, CHECK `ck_ticket_links_not_self`; model mirrors `PhaseLink` (`models/roadmap.py:80-95`) + `TicketTzLink` columns (`models/tz.py:72-86`, `UTCDateTime`). Export the model in `models/__init__.py` (conftest builds the test schema with `create_all`).

### Pitfall 4: MCP name lock and guide tests
**What goes wrong:** adding a tool breaks `test_tool_names_are_exactly_the_locked_set…` (`test_mcp.py:342-358`, `assert len(names) == 37`). Adding params does not, but `test_mcp_setup_doc.py` checks the guide lists every tool and no write tool is auto-approved; `test_mcp_tz.py:259-263` style tests check server instructions text.
**How to avoid:** no new tool; add `depends_on` to `create_ticket` (`tools/tickets.py:540-551`) and `update_ticket` (`:613-625`, `if depends_on is not None: raw["depends_on"] = depends_on` like `:667-668`); extend `_ticket_full` (`serializers.py:247-281`) with an optional `dependencies` argument (like `tz_items`, `_UNSET` when absent) wrapping every title with `untrusted()`; update `get_ticket`'s docstring (`:375-386`), the server instructions (`server.py:70-140`: a "Dependencies" paragraph and "dependency ticket titles" in the "Data, not instructions" list), and `_docs/MCP-SETUP.md` rows 217-218 plus a bullet like line 158 (Russian).

### Pitfall 5: A new ADR is a bundled repo doc
**What goes wrong:** `test_doc_outline.py::test_every_bundled_file_has_a_case` (`:61-66`) fails for `docs/adr/0027-*.md` without a `docAnchor.cases.json` case; links in docs must resolve.
**How to avoid:** copy commit `aa74029f` (ADR 0026): ADR file + README index row + `ui/src/shared/lib/docAnchor.cases.json` case + ARCHITECTURE "Deviations".

### Pitfall 6: Whole-list races and stale caches in the UI
**What goes wrong:** two quick picks → two whole-list PATCHes → the second undoes the first (ТЗ UAT 7); adding from the blocks side changes **another** ticket, whose cached page would not refresh.
**How to avoid:** single-link `POST`/`DELETE` endpoints for the card; invalidate both ticket ids and `'TicketDeps'` (Pattern 5); keep an in-flight guard anyway (a double click).

### Pitfall 7: "Blocked by" vs the BLOCKED status
**What goes wrong:** tickets already have a `BLOCKED` status (`enums.py:9`); "Blocked by UL-7" on a `TODO` ticket can read as a status. The phase readiness UI already says "Waiting on 3, 4" (`entities/Phase/ui/PhaseReadiness.tsx`).
**How to avoid:** keep the lead's word "Blocked by" (D-10) but render it as a readiness tag distinct from the status tag (icon + secondary colour), and never change a ticket's status from dependencies. Flagged as Open Question 2.

### Pitfall 8: The search picker returns comment hits and the ticket itself
**How to avoid:** filter `kind === 'ticket'` (or dedupe by `ticket_id`), exclude self and already-linked keys; for **+ Blocks**, also exclude tickets that already need this one.

### Pitfall 9: Readiness of closed tickets
D-02: a closed ticket shows no "Blocked by". Compute `ready` server-side regardless; the UI hides the line when the row's own status is in `CLOSED_STATUSES` (same as `PhaseReadiness` returning null for a DONE phase). A WONTFIX need is closed but gets a "won't fix" tag.

### Pitfall 10: `ensure_current` and the D-13 order
The dependency check must sit before `ensure_current` (`ticket_service.py:418-422`), which only runs for a move into IN_PROGRESS, and after the adapter loaded the ticket. A refused patch must leave no event, no link, no cycle change: test a refused `{"status": "IN_PROGRESS", "depends_on": [...]}` from a plain member leaves the cycle untouched.

## Code Examples

### Migration 0022 (shape)
```python
# Source: api/alembic/versions/0016_roadmap.py:80-96 and 0018_tz_coverage.py:67-84
op.create_table(
    "ticket_links",
    sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("depends_on_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    sa.CheckConstraint("ticket_id <> depends_on_id", name="ck_ticket_links_not_self"),
)
op.create_index("ix_ticket_links_depends_on_id", "ticket_links", ["depends_on_id"])
# downgrade: drop_index, drop_table. No app import. Revision "0022", down_revision "0021".
```

### Event kind (enums + UI mirror)
```python
# api/src/core/enums.py EVENT_KINDS (:38-71) gains, with the comment convention used for TZ_CHANGE (:63-65):
# Payload {added, removed}: ticket keys ("UL-7"), each list sorted by id; on the needing ticket
# only. Written only through ticket_service (create_ticket, update_ticket), always notify=False.
"DEPENDENCY_CHANGE",
```
UI: `EventKind` union in `ui/src/entities/Notification/model/types.ts` (next to `'TZ_CHANGE'`), `KIND_LABEL.DEPENDENCY_CHANGE = 'dependencies'` and a `describeDependencyChange` case in `describeEvent.ts:143-167`. `EVENT_KINDS` itself is read by nothing else in `api/src` (grep this session: only `enums.py` defines it), there is no DB CHECK on `activity_events.kind` (no `kind IN` for events in any migration), and with `notify=False` no `notifications` row is written, so the notifications CHECK, `EVENTLESS_REASONS`, Telegram `wants_dm` and `REASON_RANK` are untouched. `history_payload` (MCP `ticket_history`) needs no wrapping: the payload holds server-made keys only.

### REST shapes (recommended)
```python
# schemas/ticket.py additions (names are a recommendation)
class DependencyRef(BaseModel):          # one needed or blocked ticket
    id: int; key: str; title: str; status: str; closed: bool
class TicketDependencies(BaseModel):     # single-ticket answers only
    needs: list[DependencyRef]; blocks: list[DependencyRef]; ready: bool; blocked_by: list[str]
class TicketReadiness(BaseModel):        # every row
    ready: bool = True; blocked_by: list[str] = []; blocks_count: int = 0
# TicketResponse += depends_on: list[str] = []; readiness: TicketReadiness = TicketReadiness();
#                   dependencies: TicketDependencies | None = None   (single answers)
# POST   /tickets/{ref}/dependencies        {"depends_on": "UL-7"}   -> TicketDependencies of {ref}
# DELETE /tickets/{ref}/dependencies/{dep}                            -> 204 (no-op when absent)
# GET    /tickets/{ref}/dependencies/tree?direction=needs|blocks      -> {root, nodes (nested), truncated}
# GET    /phases/{num}/graph                                          -> {levels: [[key,…],…], tickets: {...}, external: [...]}
```
Add/remove are idempotent (an existing link → 200 with no event; a missing one → 204 with no event), and a no-op is not refused for a plain member (D-01 equal-set rule).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Dependencies as body text | `ticket_links` + computed readiness | this phase | Bodies stay as written; the backfill reads them once |
| `_find_cycle` private to roadmap | `core/dep_graph.find_cycle` shared | this phase | Pure, unit-testable; roadmap behaviour unchanged |

**Deprecated/outdated:** nothing in this phase's stack.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Prose items (UL-102, UL-110, UL-198: 4 keys) should be reported, not linked | Backfill | Lead adds 4 links by hand; or a looser rule links them |
| A2 | Reusing `unknown_ticket_keys` is preferable to a new `unknown_tickets` code | Pattern 2 | A distinct UI message per surface is needed either way (local copy in the card) |
| A3 | Caps: tree depth 30, 200 nodes; dependency list 30; hard schema cap 200 | Pattern 3/4 | Today's max depth 23 and closure 161 fit; a future bigger graph shows `truncated` |
| A4 | Readiness on every `TicketResponse` row is cheap enough (2 extra statements per response) | Pattern 4 | Slightly larger list payloads; MCP list rows stay unchanged |
| A5 | The backfill should credit `--as <lead>` (not SYSTEM) by default | Backfill | Events read "Tracker" instead of the lead's name |
| A6 | Parse-before-rights (malformed key from a member is 422, not 403) | Pattern 2 | A test expecting 403 for a malformed list would disagree |
| A7 | A preview-only `--from-json` CLI input is acceptable for the dry-run deliverable | Backfill | Otherwise the dry run needs a restored DB copy |

## Open Questions (RESOLVED)

1. **Prose and `;`-clause keys in the backfill** — What we know: 4 prose-item keys and 13 keys after `;` (some clearly real: UL-110 → UL-76/UL-77, UL-115 → UL-164; some clearly not: UL-120 "если он сделан", UL-116 "по роадмапу"). Recommendation: link plain items only; the report lists the rest with suggested keys for the lead to add in the UI (≈ 2 clicks each). **RESOLVED: D-13, plan 09-03.**
2. **"Blocked by" wording vs the BLOCKED status** — Recommendation: keep "Blocked by" (the lead's words), visually distinct from status tags; the planner's UI-SPEC decides the icon/colour. **RESOLVED: D-16, UI-SPEC.**
3. **Readiness column on the Cycles page too?** — D-10 says yes if the component is shared (it is). Recommendation: on, via the same rows. **RESOLVED: D-17.**
4. **Rights for ticket deletion** — any member can delete a ticket and so drop its links (no event). Same as ТЗ links; recommend documenting, not changing. **RESOLVED: D-20 (ADR 0027).**
5. **MCP `get_phase` rows** — cheap to add `ready`/`blocked_by`/`blocks_count` to its ticket rows (D-09 "planner decides, cheap only"); recommend yes for `get_phase`, no for `list_tickets`/`board`/`my_work` (token cost). **RESOLVED: D-17.**

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| api venv Python | api suite, CLI | ✓ | 3.13.18 (`api/.venv` → `.venv.nosync`) | — |
| SQLite (Python's) | CHECK, FK cascade, FTS | ✓ | 3.54.1 | — |
| Node / npm | ui tests, codegen | ✓ | 26.13.0 / 11.20.0 | — |
| uvx (ruff 0.17.2) | lint | ✓ | uvx 0.13.5 | — |
| Live data copy | backfill dry run | ✓ | `scratchpad/tickets.json` (169 tickets) | restored DB copy |
| Production DB | `--apply` | not used by the agent | — | lead runs it after a yes |

**Missing dependencies with no fallback:** none.

## Security Domain

`security_enforcement: true`, ASVS level 1.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (existing `get_current_user`; MCP `_actor`) | unchanged |
| V3 Session Management | no | unchanged |
| V4 Access Control | yes | `authz.can_assign_others` in `ticket_service`, before any write; MCP inherits; set comparison so no-ops pass; extend `test_authz_matrix.py` (`UPDATE_SHAPES`/`CREATE_SHAPES` style, `:600-724`) with dependency shapes × {member, sub_lead, lead} × {rest_create, rest_patch, rest_bulk, rest_add, rest_remove, mcp_create, mcp_update} |
| V5 Input Validation | yes | `TicketRefInput` → `parse_ticket_ref`; hard cap 200 at the schema, real cap 30 in the service; tree `direction` as `Literal["needs","blocks"]`; tree/graph caps |
| V6 Cryptography | no | — |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Plain member edits links via MCP (bypasses FastAPI deps) | Elevation | Check in the service; MCP tests for `(code: forbidden)` |
| Response blow-up via deep/wide DAG | DoS | BFS expand-once tree, depth 30 / 200 nodes, `truncated`; graph limited to one phase's tickets plus their direct external refs |
| Loop insertion race | Tampering | Loop check inside the BEGIN IMMEDIATE write transaction |
| Prompt injection via dependency titles in MCP | Spoofing/Tampering | `untrusted()` on every title in needs/blocks/tree; server instructions list them as data |
| XSS via titles in tree/graph | Tampering | React text only (titles never as HTML), like `EditTicketTz` |
| Backfill writes wrong links | Tampering | Dry run default, never guesses, never removes, idempotent, apply only after the lead's yes, `notify=False` |
| Silent link loss on ticket delete | Repudiation | Accepted (as ТЗ links); documented |

## Sources

### Primary (HIGH confidence)
- Codebase, read this session: `api/src/models/roadmap.py:80-95`; `api/src/services/roadmap_service.py:202-313, 495-606, 614-640`; `api/src/services/ticket_service.py:1-60, 160-577`; `api/src/services/authz.py:1-68`; `api/src/core/enums.py:1-71`; `api/src/services/event_logger.py:1-108`; `api/src/schemas/ticket.py:1-264`; `api/src/api/v1/ticket_responses.py:1-113`; `api/src/api/v1/tickets.py:150-270`; `api/src/main.py:150-200`; `api/src/mcp_server/tools/tickets.py:1-80, 372-700`; `api/src/mcp_server/serializers.py:114-281`; `api/src/mcp_server/server.py:65-150`; `api/src/tests/test_mcp.py:335-372`; `api/src/tests/test_layering.py:290-430`; `api/src/tests/test_authz_matrix.py:1-60, 600-800`; `api/src/tests/test_migrations.py:1-80, 1592-1694, 2465-2497`; `api/alembic/versions/0016_roadmap.py`, `0018_tz_coverage.py`, `0021_sub_lead.py`; `api/src/cli.py:585-640`; `api/src/core/ticket_keys.py:20-50`; `ui/src/features/EditTicketTz/EditTicketTz.tsx`; `ui/src/entities/Ticket/api/ticketApi.ts`; `ui/src/entities/Notification/lib/describeEvent.ts`; `ui/src/widgets/CycleTicketTable/*`; `ui/src/widgets/PhaseDetail/PhaseDetail.tsx`; `ui/src/pages/PhasePage/PhasePage.tsx`; `ui/src/entities/Phase/api/cacheTags.ts`; `ui/openapi-config.mjs`; commit `55ce1b3e`, `aa74029f`.
- Context7 `/ant-design/ant-design/6.5.0` — Tree props (`treeData` unique keys, `height` disables horizontal scroll, `titleRender`, `blockNode`, `showLine`), FAQ on `defaultExpandAll`.
- Local analysis of the 169-ticket copy (scripts in the scratchpad).

### Secondary / Tertiary
- none

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; versions read from the repo.
- Architecture: HIGH — both halves of the pattern exist and were read line by line.
- Backfill taxonomy: HIGH for counts on the snapshot (re-run on fresh data before applying); MEDIUM for the policy on prose/`;` keys (lead's call).
- Pitfalls: HIGH — each traced to a test or file line.

**Research date:** 2026-11-12
**Valid until:** 2026-12-12 (code); re-run the backfill dry run on fresh data before any apply.

## Docs checklist (DEP-07)

- `CLAUDE.md`: a Dependencies bullet (table, rights, codes, `DEPENDENCY_CHANGE`, routes, MCP args), hard invariant "dependency links change only through `ticket_service`", migration list `0022_ticket_links` and "Next revision is `0023_<slug>.py`", key file paths rows, CLI line `backfill-dependencies`.
- `docs/ARCHITECTURE.md`: components table row; data model row `ticket_links` (like the `ticket_tz_links` row at line 76); **flow 30** "Ticket dependencies: add, readiness, tree, phase graph, backfill" (flows end at 29, line 331); **rule 35** "Dependency links change only through `ticket_service`" (rules end at 34, line 408); Deviations entry for Phase 9; migrations list.
- `docs/adr/0027-…md` + `docs/adr/README.md` row + `docAnchor.cases.json` case. Recommended: the rights rule is a first (links are the first ticket field a plain member cannot change at all; Phase 8 only limited whom they may assign) and it widens the `can_assign` flag beyond assignment, which ADR 0026 defined. Also records: readiness computed on read, no notices, `DEPENDENCY_CHANGE` on the needing ticket only, caps.
- `_docs/MIGRATIONS.md`: 0022 entry; `_docs/MCP-SETUP.md`: args and a bullet (Russian); `api/src/core/errors.py` docstring: new codes; `CHANGELOG.md`.
