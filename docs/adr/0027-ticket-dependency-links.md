---
id: 0027
title: Ticket dependency links edited by leads and sub-leads
status: accepted
date: 2026-11-12
deciders: Andrew (lead), Claude
---

## Context
- The lead slices product work into small vertical tickets. Until Phase 9 each ticket's dependencies were only body text, a line like `**Зависимости.** Нужны: UL-141, UL-142. Разблокирует: UL-160.`
- Text cannot say whether a ticket is ready to start. The lead wants real links: what a ticket needs and whether those are closed, what it blocks, a tree, and on the phase page which tickets are ready, blocked or blocking others.
- The roadmap already stores phase dependencies this way: `phase_links`, with blocks and readiness computed on read and loops refused with a path.
- Until Phase 9 every member could change every ticket field except the assignees of others ([ADR 0026](0026-sub-lead-can-assign-flag.md)).

## Options considered
1. **Body text only:** no readiness, no tree, and every reader parses prose. Rejected.
2. **Typed relations (needs, relates to, duplicates):** configuration the anti-Jira rule refuses, for no need the lead has. Rejected.
3. **A stored ready flag:** stale after every status change of any ticket it needs. Rejected.
4. **One `needs` link table, everything else computed on read:** chosen.
5. **Who may edit:** every member, like ТЗ links, or leads and sub-leads only. The lead chose leads and sub-leads.

## Decision
- **Storage:** `ticket_links` (migration `0022_ticket_links`, create-table only): one row means "`ticket_id` needs `depends_on_id`". CHECK `ck_ticket_links_not_self`, both FKs to `tickets` with ON DELETE CASCADE. "Blocks" is the inverse and is never stored.
- **Computed on read:** readiness (a ticket is ready when every ticket it needs is DONE or WONTFIX, or it needs none), blocks (the list names every ticket that needs it; `blocks_count`, the `Blocks n` tag, counts only the open ones), the tree and the phase graph depths (`dependency_service`, `core/dep_graph`). A WONTFIX need counts as closed and shows a "won't fix" tag.
- **One write path in `ticket_service`:** `depends_on` (the whole list) on create, patch and bulk, and the single-link pair `PUT`/`DELETE /tickets/{ref}/dependencies/{dep_ref}` for the UI. Order on update: parse (422 `invalid_ticket_key`), compare sets (an equal set is never refused and writes nothing), rights, then self, cap, existence and loop.
- **Rights:** `authz.ensure_dependency_change_allowed` lets only an active lead, a sub-lead and `SYSTEM` change the set (403 `forbidden`, nothing written). It sits where ADR 0026's check sits: after the adapter loaded the ticket, before any write or `ensure_current`; on create, before an id is taken.
- **Codes:** 422 `dependency_self`, `dependency_cycle` (`path`), `too_many_dependencies`, `unknown_ticket_keys` (`keys`), `invalid_ticket_key`; 403 `forbidden`.
- **History:** one `DEPENDENCY_CHANGE {added, removed}` on the needing ticket per change, always `notify=False`. Nothing notifies when a ticket becomes ready.
- **Caps:** 30 needs per ticket; the tree is breadth-first, each ticket expanded once, at most 30 levels and 200 nodes, with `truncated`.
- **MCP:** no new tool, the cap stays 37. `create_ticket` / `update_ticket` take `depends_on`; `get_ticket` and `get_phase` show readiness, with titles wrapped as untrusted data.
- This **amends ADR 0026's scope** (0026 itself is unchanged): the `can_assign` flag now also covers dependency links, and links are the first ticket field a plain member cannot change at all.

## Consequences
**Easier:**
- Readiness comes from one rule on every surface: ticket rows, the ticket card, the phase and Cycles tables, the phase graph and MCP.
- One writer, locked by `test_layering.py`, and one rule table in `test_authz_matrix.py` across seven write surfaces.

**Harder:**
- Members ask a lead or a sub-lead to add or remove a link.
- Deleting a ticket silently drops its links both ways (FK cascade, no event), as with ТЗ links, since any member may delete a ticket (D-36).
- Every ticket list response runs two more statements.

## Follow-ups
- The lead reviews `.planning/phases/09-ticket-dependencies/09-BACKFILL-DRYRUN.md`. The backfill runs on production only after the lead says yes (`deploy/README.md` "Dependency backfill").
- Deferred: a "ready to start" notice, markers on board cards and list rows, a `?ready=` filter, other link types.
