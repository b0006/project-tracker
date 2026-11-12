# Phase 8: Sub-lead Ticket Assignment - Context

**Gathered:** 2026-11-12 (short, from the lead's brief through the ticket-slicing session and one answer in chat; no full discuss-phase run)
**Status:** Ready for planning
**Plans against:** `main` at 4744b2ef (migration head `0020_calendar`, next `0021`)

## Why

From Phase 2 of the planktonic work, the lead moves to small, personal tickets. Two sub-leads, Александр (FE) and Denis (BE), help write, prioritise and hand out tickets. They need to assign tickets to others without being leads: no account admin, no roadmap or ТЗ writes, no meetings.

## What is true today (checked 2026-11-12)

Assignment is not restricted at all. Any active member can set any assignees:

- REST `POST /tickets`, `PATCH /tickets/{ref}`, `PATCH /tickets/bulk` (`api/src/api/v1/tickets.py`) only run `_validate_assignees` (the users exist and are active).
- MCP `create_ticket` / `update_ticket` (`api/src/mcp_server/tools/tickets.py`) have no role check.
- `ticket_service.create_ticket` / `update_ticket` / `_set_assignees` have no authz.
- `cycle_service.take_ticket` is self-only by design (the caller becomes the only assignee of an unowned ticket).

So the phase adds a restriction for plain members as well as the flag that lifts it.

## Phase Boundary

**In scope:** a lead-set per-user flag, one authz rule in services, REST + MCP + UI exposure, tests, docs.
**Out of scope:** a third role; sub-leads changing accounts, roles, the flag itself, the roadmap, the ТЗ, meetings or team settings; changing real users' flags (the lead does it after deploy); notifying anyone.

## Implementation Decisions

- **D-01: The rule (LOCKED, the lead 2026-11-12: «Да, только себя»; then "users can only take tickets on its own or sublead/lead can assign them to other person").** A plain member may add or remove **only themselves** as an assignee. Changing anyone else's assignment needs a lead or a member with `can_assign`. A member editing other fields of a ticket that has other assignees is fine; only a change to the set of *other* people is refused.
- **D-02: Column.** `users.can_assign` BOOLEAN NOT NULL `server_default` false, migration `0021_<slug>` with plain `op.add_column` on `users` (no batch; `tickets` untouched). The model carries the same `server_default` so `create_all` test DBs match.
- **D-03: One check, in services.** A helper in `authz.py` (e.g. `can_assign_others(actor)`: SYSTEM, an active lead, or an active member with `can_assign`) and an `ensure_assignment_allowed(actor, before_ids, after_ids)` used by `ticket_service.create_ticket` (before = empty) and `update_ticket` (only when `assignees` is in the patch), so REST create/patch/bulk and MCP follow. It runs before existence where the ticket ref is resolved in the service. The diff is symmetric: `(before ^ after) - {actor.id}` must be empty unless the actor can assign others. An equal set is never refused. Refusal: 403 `forbidden` (`ForbiddenError`), the same contract as `require_lead`.
- **D-04: Callers that are not a person.** `cycle_service` carry-over, GitHub, the importers and the worker pass `SYSTEM` or are self-only, so they are unaffected; the planner checks every `update_ticket(..., assignees=...)` caller.
- **D-05: Bulk.** `PATCH /tickets/bulk` applies the rule per ticket and stays all-or-nothing as today (planner confirms the current bulk semantics).
- **D-06: Who sets the flag.** Only the lead, via `PATCH /users/{id}` (`can_assign` field, `require_lead` first, through `user_service`) and a Users page control (a row-action toggle or a checkbox in the existing user modal; follow `ui/src/features/UserAdminActions/`). Not over MCP, not by the sub-lead. Setting it on a lead is harmless (leads already can).
- **D-06a: Promote and demote stay lead-only (LOCKED, the lead 2026-11-12: "only lead can promote/demote users").** Making someone a sub-lead or taking it away (`can_assign` on or off) and changing a role (`lead`/`member`, REST, MCP `set_user_role`, CLI) are lead-only; a sub-lead gets 403 `forbidden` for both, including on themselves. The authz matrix gets a case for a sub-lead trying each.
- **D-07: Exposure.** `can_assign` on `UserResponse` (so `/auth/me` and the Users page see it) and in MCP `whoami`. The UI uses it to show the assignee picker for others only to leads and `can_assign` members; plain members keep "assign me / unassign me" and Take. The server rule stays the guard.
- **D-08: Tests.** Cases in `api/src/tests/test_authz_matrix.py` for member / sub-lead / lead / SYSTEM across REST create, patch, bulk and MCP create_ticket / update_ticket, plus self-assign and self-unassign allowed for a member, and the flag write lead-only. UI tests for the control and for the picker gating.
- **D-09: Contract and docs.** Re-export OpenAPI and run codegen; update CLAUDE.md (Roles line + the authz invariant), `docs/ARCHITECTURE.md` rules, and the Russian MCP guide if it says anyone can assign.

## Open for the planner

- The exact UI control (toggle vs modal field) and its Russian/English label ("Can assign tickets" / «Может назначать тикеты»).
- Whether the existing team guide / MCP docs tell members to assign each other (would need a wording change).

## Decisions after research (orchestrator, 2026-11-12, yolo)

- **D-10: Exposure shape.** `UserResponse.can_assign` is the raw stored flag (so the Users page and `RoleTag` show `sub-lead` only for members). MCP `whoami` adds `me.can_assign` (raw) and `me.can_assign_others` (effective: an active lead, or an active member with the flag), on `me` only; teammates stay `{id, username, name}`.
- **D-11: A role change leaves `can_assign` alone.** A demoted lead whose flag is on becomes a sub-lead; the UI's Make member confirm says so (UI-SPEC). Promoting a sub-lead to lead keeps the flag (harmless).
- **D-12: `POST /users` does not take `can_assign`.** New accounts are plain members; the lead turns it on afterwards with the row action.
- **D-13: Update ordering.** The check needs the current assignees, so for updates it runs after the adapter loaded the ticket (as comment ownership does; every member can read every ticket, so 404-before-403 leaks nothing) and before any write or `ensure_current`. For create it runs first in `create_ticket`. Record this in ADR 0026 (amends ADR 0010).
