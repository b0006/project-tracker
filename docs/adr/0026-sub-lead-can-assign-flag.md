---
id: 0026
title: Sub-leads by a lead-set can_assign flag, not a role
status: accepted
date: 2026-11-12
deciders: Andrew (lead), Claude
---

## Context
- The lead is moving the team to small personal tickets. Two sub-leads (one for the frontend, one for the backend) help write, prioritise and hand out that work. Account admin, the roadmap and the ТЗ stay with the lead.
- Until Phase 8 nothing restricted assignment: any member could add or remove anyone on any ticket.
- [ADR 0010](0010-two-fixed-roles-no-permission-catalog.md) fixed exactly two roles and no permission catalog, and says to revisit "when a third role is needed".
- MCP and REST are the main surfaces (most of the team works through AI clients), so a rule that lives only in the UI is no rule.

## Options considered
1. **A third `users.role` value (`sub_lead`):** every `require_lead` call, the last-lead guard, the role CHECK and the role UI would have to learn it. A sub-lead is not a lead anywhere else, so most of that work only says "no".
2. **A permission catalog:** the configuration surface ADR 0010 rejected, for one extra capability.
3. **One lead-set boolean capability, `users.can_assign`, checked in one helper:** chosen.
4. **UI-only gating:** hides the picker but leaves MCP and REST open. Rejected.

## Decision
- **Column:** `users.can_assign` BOOLEAN NOT NULL, server default false (migration `0021_sub_lead`, plain `add_column`). A member with it is a **sub-lead**.
- **Rule:** a plain member may add or remove only themselves as an assignee. A lead, an active member with the flag and `SYSTEM` may change anyone. The sets before and after are compared, so an equal set (another order, duplicates) is never refused. A refusal is 403 `forbidden` and nothing is written.
- **One check:** `authz.ensure_assignment_allowed(actor, before, after)` (with `authz.can_assign_others`), called only in `ticket_service`. REST create, patch and bulk and MCP `create_ticket` / `update_ticket` all reach it there. `take_ticket` stays open to every member: it assigns only the caller.
- **Order (D-13):** `create_ticket` checks first, before labels are checked or an id is taken. `update_ticket` checks only when the patch carries `assignees`, after the adapter loaded the ticket (so a missing ticket is 404 before the 403, as for comment ownership) and before any write or `ensure_current`. This is a deliberate exception to "authorization before existence": the answer depends on the row's current assignees. Every member can read every ticket, so the 404 leaks nothing.
- **Bulk:** `PATCH /tickets/bulk` checks each item and stays one all-or-nothing transaction: one refused item writes nothing.
- **Who sets the flag:** only a lead, on `PATCH /users/{id}` (lead-only even on your own row, through `user_service.LEAD_ONLY_KEYS`) and the Users page row action (Make sub-lead / Remove sub-lead). Never over MCP or the CLI. `POST /users` does not take it: new accounts are plain members. A role change leaves the flag alone, so a demoted flagged lead becomes a sub-lead.
- **Exposure:** the raw flag on every user answer (`can_assign`); MCP `whoami` gives `me.can_assign` (raw) and `me.can_assign_others` (effective). The UI gates on one selector, `selectCanAssignOthers`; the server stays the guard.
- This **amends ADR 0010**: still exactly two roles and no catalog, plus one capability flag.

## Consequences
**Easier:**
- One helper to grep for, one matrix table in `test_authz_matrix.py` (member, sub-lead, lead and `SYSTEM` across every assignment surface), and no new role checks.
- A lead-only route or tool added later is checked against a sub-lead automatically by the matrix.

**Harder:**
- Members lost the ability to assign each other. Tests that assign other people now act as a sub-lead.
- A demoted lead who had the flag stays a sub-lead until the lead removes it (the Make member confirm says so).

**Revisit when:** a second capability is needed. Then reconsider a small catalog instead of a second flag.

## Follow-ups
- After the deploy, the lead turns the flag on for the two sub-leads on the Users page. No migration touches real users.
