# Phase 9: Ticket Dependencies - Context

**Gathered:** 2026-11-12 (discuss-phase with the lead: four answers, then "do yolo" — the remaining points take the recommended option)
**Status:** Ready for planning
**Plans against:** branch `feat/ticket-deps` from `main` at 82df59da (migration head `0021_sub_lead`, next `0022`; ADR next 0027)

## Why

The team's product tickets (planktonic monorepo, UL-123…UL-207 and later) were sliced into small vertical tickets, and each ticket's dependencies were written into its body as text: a line like `**Зависимости.** Нужны: UL-141, UL-142, UL-207 (…). Разблокирует: UL-160.` (example: UL-157). The lead wants real links, so that every ticket shows what it needs and whether those are closed, what it blocks, a dependency tree/graph, and on the phase page whether each ticket is ready to start.

## What the lead wants (from the brief)

1. Each ticket shows the tickets it needs and whether they are closed: e.g. UL-123 "needs UL-7 ✓ closed, UL-8 ✗ open". The reverse side is visible too: which tickets it blocks.
2. A tree or graph of dependencies between tickets.
3. In the phase's ticket list (the roadmap phase page) each ticket has a status: **Ready** (all dependencies closed), **Blocked by** (which tickets), or **Blocks N**.

## What exists today

- Phase dependencies are already stored: `phase_links` in `api/src/models/roadmap.py` ("phase_id depends on depends_on_id", `ck_phase_links_not_self`, index on `depends_on_id`); `depends_on` / `blocks` / `ready` are computed on read in `roadmap_service._views`; loops are refused with `phase_cycle` (`path`) via `_find_cycle`. **Repeat this approach for tickets.**
- Ticket dependencies exist only as body text (live data 2026-11-12: 169 tickets, ~45 dependency lines; forms: `Нужны: UL-1, UL-2 (note)`, `Нужны UL-1 и UL-2 (готовы)`, `Нужен UL-1 (…)`, `Разблокирует: UL-3 (…)`, free text like "по роадмапу фаза …", "готовые тесты-кирпичи UL-n").
- Phase 8 assignment rule: `authz.can_assign_others(actor)` (SYSTEM, active lead, active member with `can_assign`).
- `CLOSED_STATUSES = {"DONE", "WONTFIX"}` in `api/src/core/enums.py`.
- MCP is at its 37-tool cap (`test_mcp.py` locks names and cap).
- ТЗ links are the closest per-ticket pattern: `tz_refs` whole-list on create/patch, `_set_tz_links`, one `TZ_CHANGE {added, removed}` event, the ticket page ТЗ card with a search picker (`ui/src/features/EditTicketTz/`).

## Phase Boundary

**In scope:** a `ticket_links` table (needs/blocks), one service rule for writes (rights, self, loops, existence), events through `ticket_service`/`log_event`, read model (needs with status, blocks, ready/blocked, tree), REST + MCP (existing tools only) + UI (ticket page card + tree, phase page column + graph view, cycle table column), a CLI backfill with a dry-run report, tests, docs.
**Out of scope:** notifications of any kind when a ticket becomes ready; board/kanban card markers and ticket-list row markers; filters like `?ready=true`; a new graph library; dependency types other than "needs"; editing the ticket body during the backfill; running the backfill on production (needs the lead's separate yes).

## Implementation Decisions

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

## Canonical refs

- `CLAUDE.md` (project rules: services own logic, adapters commit, `log_event`, MCP cap 37, contract/codegen, no batch on `tickets`)
- `docs/ARCHITECTURE.md` (flows, rules, data model; add a flow for dependencies)
- `docs/adr/README.md` (next ADR 0027 if a deviation is recorded)
- `docs/pattern-library/`
- `_docs/MIGRATIONS.md` (deploy-safe migrations)
- `_docs/MCP-SETUP.md` (Russian MCP guide, `test_mcp_setup_doc.py`)
- `.planning/phases/08-sub-lead-ticket-assignment/08-CONTEXT.md` (rights model, D-13 ordering)
- `.planning/phases/05.2-roadmap-inserted/` (phase links, `ready`/`blocks`, `phase_cycle`)
- `.planning/phases/05.3-tz-coverage-inserted/` (whole-list `tz_refs`, `TZ_CHANGE`, the ticket page card with a search picker)

## Code context

- `api/src/models/roadmap.py` (`PhaseLink`), `api/src/services/roadmap_service.py` (`_views`, `_find_cycle`, `_cycle_error`, `_check_links`)
- `api/src/services/ticket_service.py` (`create_ticket`, `update_ticket`, `_set_tz_links`), `api/src/services/event_logger.py` (`notify=False`)
- `api/src/services/authz.py` (`can_assign_others`)
- `api/src/core/enums.py` (`EVENT_KINDS`, `CLOSED_STATUSES`)
- `api/src/api/v1/tickets.py`, `api/src/api/v1/ticket_responses.py`, `api/src/schemas/ticket.py`
- `api/src/api/v1/roadmap.py` (`GET /phases/{num}`), `api/src/mcp_server/tools/tickets.py`, `api/src/cli.py`
- `ui/src/widgets/PhaseDetail/`, `ui/src/widgets/CycleTicketTable/`, `ui/src/features/EditTicketTz/` (picker pattern), `ui/src/pages/TicketPage/`, `ui/src/widgets/ActivityTimeline/`, `ui/src/entities/Ticket/`, `ui/src/entities/User/model/selectors.ts` (`selectCanAssignOthers`)

## Deferred Ideas

- A bell/Telegram notice "UL-123 is ready to start" when its last dependency closes.
- Blocked markers on board cards and ticket list rows; `?ready=` filter; a whole-project graph.
- Dependency types beyond "needs" (relates-to, duplicates).

## Decisions after research (orchestrator, 2026-11-12, yolo — the lead said "do yolo")

- **D-13: Backfill policy.** Link only plain `UL-n` items of the Нужны clause (up to its first `;` or sentence end); keys after `;`, keys inside prose items or parentheses, either/or items, free text and keys elsewhere in the body are listed in the report with the suggested keys, never linked. `Разблокирует` is informational in the report only (it disagrees with Нужны often). Regex note: `Нужн[ыао]|Нужен`.
- **D-14: Dry run over live data** uses a preview-only `--from-json <file>` input (a JSON list of `{id, key, status, body_md}` exported via REST by the lead's token); `--from-json` never writes. `--apply` reads the DB only.
- **D-15: Error codes.** Reuse 422 `unknown_ticket_keys` (`keys`) for unknown targets; new 422 `dependency_self`, `dependency_cycle` (`path`), `too_many_dependencies` (cap 30).
- **D-16: Wording.** The readiness tag reads `Ready` / `Blocked by UL-x, UL-y` / `Blocks N`; it is visually distinct from the BLOCKED status tag (different colour/icon); a closed ticket shows no readiness tag.
- **D-17: Rows.** `depends_on` and readiness (`ready`, `blocked_by`, `blocks_count`) on every REST ticket row (batched, no N+1), so the phase and cycle tables share the Readiness column; MCP `get_ticket` full block and `get_phase` rows get readiness; MCP list rows do not.
- **D-18: Graph endpoint.** `GET /phases/{num}/graph` (tickets with depth, edges inside the phase, references outside); tree endpoint `GET /tickets/{ref}/dependencies/tree?direction=needs|blocks`, BFS, each ticket expanded once (repeats as leaves), capped at depth 30 / 200 nodes with `truncated`.
- **D-19: Single-link REST pair** for the UI: `PUT`/`DELETE /tickets/{ref}/dependencies/{dep_ref}` (idempotent), same rule/event; invalidates both tickets and a `TicketDeps` tag.
- **D-20: ADR 0027** records: ticket links are the first ticket field a plain member cannot change, the `can_assign` flag now covers links, links are lost with a deleted ticket (cascade, documented, unchanged delete rule). ARCHITECTURE flow 30, rule 35.
