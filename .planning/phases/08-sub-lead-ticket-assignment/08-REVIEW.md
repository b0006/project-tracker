---
phase: 08-sub-lead-ticket-assignment
reviewed: 2026-11-12T19:11:18Z
depth: standard
files_reviewed: 63
files_reviewed_list:
  - CLAUDE.md
  - _docs/MCP-SETUP.md
  - _docs/MIGRATIONS.md
  - api/alembic/versions/0021_sub_lead.py
  - api/openapi.json
  - api/src/cli.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/models/user.py
  - api/src/schemas/auth.py
  - api/src/schemas/user.py
  - api/src/services/authz.py
  - api/src/services/ticket_service.py
  - api/src/services/user_service.py
  - api/src/tests/conftest.py
  - api/src/tests/test_authz_matrix.py
  - api/src/tests/test_github_identity.py
  - api/src/tests/test_github_review_requested.py
  - api/src/tests/test_github_scenarios.py
  - api/src/tests/test_mcp.py
  - api/src/tests/test_mentions.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_my_work.py
  - api/src/tests/test_notification_reminder.py
  - api/src/tests/test_phase2.py
  - api/src/tests/test_reports_draft.py
  - api/src/tests/test_reports_github_facts.py
  - api/src/tests/test_sub_lead.py
  - api/src/tests/test_team_status.py
  - api/src/tests/test_team_stuck.py
  - api/src/tests/test_ticket_keys.py
  - api/src/tests/test_ticket_phase.py
  - api/src/tests/test_ticket_tz.py
  - api/src/tests/test_wip.py
  - api/src/tests/test_wip_warnings.py
  - docs/ARCHITECTURE.md
  - docs/adr/0026-sub-lead-can-assign-flag.md
  - docs/adr/README.md
  - ui/src/entities/Ticket/index.ts
  - ui/src/entities/Ticket/lib/assignees.ts
  - ui/src/entities/User/index.ts
  - ui/src/entities/User/model/selectors.test.ts
  - ui/src/entities/User/model/selectors.ts
  - ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx
  - ui/src/entities/User/ui/RoleTag/RoleTag.tsx
  - ui/src/features/CreateTicket/CreateTicketModal.test.tsx
  - ui/src/features/CreateTicket/CreateTicketModal.tsx
  - ui/src/features/EditTicket/TicketSidebar.test.tsx
  - ui/src/features/EditTicket/TicketSidebar.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/pages/SettingsPage/SettingsPage.test.tsx
  - ui/src/pages/SettingsPage/SettingsPage.tsx
  - ui/src/pages/TicketPage/TicketPage.test.tsx
  - ui/src/pages/UsersPage/UsersPage.test.tsx
  - ui/src/pages/UsersPage/UsersPage.tsx
  - ui/src/shared/lib/docAnchor.cases.json
  - ui/src/widgets/BulkActions/BulkActions.test.tsx
  - ui/src/widgets/BulkActions/BulkActions.tsx
  - ui/src/widgets/Header/Header.test.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/TicketList/TicketList.test.tsx
  - ui/src/widgets/TicketList/TicketList.tsx
findings:
  critical: 0
  warning: 2
  info: 8
  total: 10
  necessity: 1
status: issues_found
fix_status:
  fixed: [WR-01, WR-02, IN-01, IN-02, IN-03, IN-04, IN-05, IN-06, IN-07, IN-08]
  accepted: []
---

# Phase 8: Code Review Report

**Reviewed:** 2026-11-12T19:11:18Z
**Depth:** standard (with call-chain tracing of every assignee writer)
**Files Reviewed:** 63
**Status:** issues_found

## Summary

Scope: `git diff 4744b2ef..HEAD -- api ui docs _docs CLAUDE.md` on `feat/sub-lead-assign`. Excluded: `.planning/` and `ui/src/shared/api/generated/`.

**Authorization core: sound.** I found no privilege escalation:
- `update_profile` sends any request carrying `can_assign` through `require_lead`, including on the caller's own row (`LEAD_ONLY_KEYS`, user_service.py:65, 554).
- `PATCH /users` builds `changes` with `exclude_unset`, so an explicit `null` is a 422.
- `set_role` is still lead-first.
- No MCP tool or CLI command writes `can_assign`, and no generic `setattr` writes user columns.
- `POST /users` and `/auth/register` create users with the default (false).

**`ensure_assignment_allowed`: correct** on everything I tested:
- symmetric set difference, duplicates and reordering;
- SYSTEM (returns before reading `.id`) and an inactive lead or sub-lead;
- empty lists, and a `None` patch value through `or []`.

**Every path that writes assignees** goes through `ticket_service`, the only place that inserts or deletes `TicketAssignee`:
- REST create, patch and bulk;
- MCP create and update;
- `take_ticket`, which runs the check with before = {} and after = {caller};
- the cycle plan and carry-over, GitHub, the roadmap and ТЗ importers (none of these carry `assignees`);
- the CLI seed.

**Bulk is all-or-nothing.** The service only flushes, and `get_db` closes without a commit. The matrix test checks this and is not vacuous.

**Migration 0021 is deploy-safe.** It is a plain `add_column` with a server default, so the 0020 release's inserts still work. The downgrade is the same `drop_column` as 0020's.

**Main concerns:**
1. A regression that stops plain members from adding or removing themselves on any ticket shared with a deactivated user (WR-01).
2. The member UI's full-list bodies. One concurrent change elsewhere refuses the whole request with copy that blames the member's role (WR-02).

## Fix status (2026-11-12, gsd-code-fixer)

| Finding | Status | Commit |
|---------|--------|--------|
| WR-01 | Fixed: only the ids a patch adds are checked (active, not system), in `ticket_service.update_ticket` after the rule; MCP `update_ticket` resolves a deactivated name already on the ticket | `e4e813c2` |
| WR-02 | Fixed with option (b), plus a fresh read: the member path reads each ticket from the server before building its body, and a remaining `forbidden` there shows `SELF_ASSIGN_STALE` / `SELF_ASSIGN_STALE_BULK` and reloads the tickets, with no `/auth/me` refetch | `68a9a003` |
| IN-01 | Fixed for REST: `create_ticket` runs the rule, then the assignee check (400 `invalid_assignees`); the REST adapter no longer validates. Fixed for MCP (follow-up): `create_ticket` / `update_ticket` resolve an unknown or deactivated name to a negative sentinel id, so the service's rule runs first (a plain member: `forbidden`) and `_check_assignable` refuses the sentinel; a lead or sub-lead still gets "Unknown user '<name>'. Valid usernames: … (code: invalid_assignees)" | `ed273aba`, test follow-up `17c9e2be`; MCP `bfbd73f3` |
| IN-04 | Fixed: `can_assign_others` calls `is_lead` | `8335d8bb` |
| IN-05 | Fixed: the `actor is not None` branch is gone | `8335d8bb` |
| IN-08 | Fixed: matrix case for a member (`true`) and a sub-lead (`false`) on their own row; the WR-01 and WR-02 cases came with those fixes | `f6941b01` |
| IN-02 | Fixed | 6732db81 (the demo admin is a sub-lead, T-08-A7), 356b6419 (seed runs on an old DB whose admin is a plain member) |
| IN-03 | Fixed (follow-up): `UserCreateRequest` has `extra="forbid"`, so `can_assign` or any unknown key on `POST /users` is a 422; the UI create form sends only known keys; OpenAPI re-exported (`additionalProperties: false`), codegen unchanged | `b757d6b7` |
| IN-06 | Fixed (follow-up): the session-long `/auth/me` subscription in `AuthGuard` refetches on window focus and on reconnect (`setupListeners` was already on), no polling | `835a45e9` |
| IN-07 | Fixed (follow-up): the lead/sub-lead picker sends one full list when it closes or blurs (a chip removed with the list closed applies at once), through a queue, so a later list waits for the earlier answer | `628d448b` |

Notes:
- The REST 400 for an invalid assignee now comes from the service as `AppError`, so its body carries `code: "invalid_assignees"` besides the same `detail` ("Invalid or inactive assignees: [ids]"). The OpenAPI export did not change.
- A plain member who PATCHes or creates with someone else's id now gets 403 `forbidden` before any existence check (rule first), where it used to be 400. `test_github_system_user.py` was adjusted: the 400 for the system account is now asserted for a lead.
- Because the service now checks assignees for every caller, `create_ticket` refuses the system account even when called directly. `test_wip.py` used that to plant a legacy state and now writes the row by hand (`17c9e2be`).
- Verification ran in the main checkout on `feat/sub-lead-assign` (no worktree): api pytest 5652 passed and 1 failed (the `test_wip.py` case above, fixed and re-run green: 9 passed), ruff check and format clean, vitest 3122 passed, `npm run build` and `npm run lint` clean, OpenAPI export unchanged (no codegen needed).
- IN-01 on MCP: fixed in the follow-up (`bfbd73f3`) without a pre-check in the adapter: names resolve leniently, so the rule still runs only in `ticket_service`. Two tests that locked the old order (`test_mcp.py`, `test_github_system_user.py`) now assert "Unknown user" for a lead.

## Warnings

### WR-01: A plain member can no longer add or remove themselves on a ticket shared with a deactivated user

**Fix status:** fixed in `e4e813c2`.

**File:** `api/src/api/v1/tickets.py:39-53, 219, 259`; `api/src/mcp_server/tools/tickets.py:118-142, 608-609`; `api/src/services/ticket_service.py:369-372`; UI `ui/src/features/EditTicket/TicketSidebar.tsx:418-421`, `ui/src/widgets/BulkActions/BulkActions.tsx:85, 90`

**Issue:** Deactivating a user does not remove their assignments; `user_service` never touches `TicketAssignee`. Since `assignees` replaces the whole list, a member who changes only themselves has to send the current list back, including the deactivated user X. Both adapters validate the whole list, not just the additions:
- REST `_validate_assignees` refuses any id that is not active, so the PATCH is 400 "Invalid or inactive assignees".
- MCP `_resolve_usernames(..., active_only=True)` refuses the deactivated username with "Unknown user".

Before Phase 8 the member could still send `[]` or drop X. Now dropping X is 403 `forbidden`, because X is someone else. So the member is stuck either way.

Concrete failures:
- **Leave:** ticket `[me, X]` with X deactivated. "Unassign me" sends `[X]` and gets 400; the sidebar shows "Update failed". Sending `[]` gets 403. The member cannot leave the ticket.
- **Join:** ticket `[X]` with X deactivated. "Assign me" sends `[X, me]` and gets 400. Take is hidden (`canTake` needs `assignees.length === 0`, TicketPage.tsx:90), and `take_ticket` would answer `already_taken`. Only a lead or a sub-lead can ever pick the ticket up.
- **MCP:** the `update_ticket` docstring now tells members to "send the full current list". The list `get_ticket` returns contains X's username, so following the instructions fails.
- **Bulk:** one such ticket in the selection fails the whole bulk request, all-or-nothing.

This breaks D-01 ("A plain member may add or remove only themselves"). No test covers a deactivated co-assignee.

**Fix:** Check only the ids being added, once, in the service that REST and MCP share:
```python
# ticket_service.update_ticket, next to ensure_assignment_allowed
if "assignees" in patch:
    current = {a.id for a in (ticket.assignees or [])}
    new = set(patch["assignees"] or [])
    ensure_assignment_allowed(actor, current, new)
    await _check_assignable(db, new - current)  # active, not is_system; 422 code
```
Then:
- Drop the patch-side `_validate_assignees` calls (tickets.py:219, 259); keep create's.
- In MCP `update_ticket`, resolve usernames already on the ticket even when inactive. For example, pass the current assignees to `_resolve_usernames` and accept a name whose id is in that set.
- Add matrix cases "self_unassign with an inactive other present" and "self_assign onto a ticket held only by an inactive user" for REST patch, bulk and MCP update.

### WR-02: Member writes rebuild the whole list from a possibly stale cache; any concurrent change refuses the whole request, with copy that blames the role

**Fix status:** fixed in `68a9a003` (option b, plus a fresh read before each member write).

**File:** `ui/src/widgets/BulkActions/BulkActions.tsx:54-69, 75-76, 84-92`; `ui/src/features/EditTicket/TicketSidebar.tsx:250-257, 287-298`; `ui/src/entities/Ticket/lib/assignees.ts:7-8`

**Issue:** The bulk bar builds each member body from the list rows the user is looking at (`withAssignee(t.assignees, me.id)`). Example:
- The list loaded with UL-7 = `[Bob]`.
- A sub-lead then sets UL-7 to `[Bob, Ann]`. Sub-leads now reassign tickets routinely, so this is the expected workflow.
- The member selects 20 tickets and clicks **Assign me**. UL-7's body is `[Bob, me]`, which drops Ann, so the server answers 403.

Two problems follow:
1. **The whole batch fails.** All 20 tickets are refused, all-or-nothing (D-05).
2. **The copy is wrong.** The toast reads "Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself." But assigning themselves is exactly what the member tried. The member path never sends anyone else's change on purpose, so on that path a `forbidden` can only mean stale data, never the role.

The sidebar has the same race and the same misleading line, though it does invalidate the ticket.

The bulk bar also calls `fetchMe()`, which is useless for a plain member: the flag can only go from off to on, and that never causes a 403. Both mutations do refetch afterwards (the bulk mutation's array `invalidatesTags` also applies on error), so a retry works. But nothing tells the user to retry, and a member who clicks again before the refetch lands gets the same refusal.

**Fix:** Pick one:
- **(a) Preferred: let the server merge.** Add a self-only operation, such as `assign_self: true | false` on `TicketPatch` and `BulkPatchItem`, merged in `ticket_service` against the row's current assignees under the same transaction. The member path then sends no list and has no race.
- **(b) Fix the copy on the member path.** On a `forbidden` there, show something like "This ticket changed meanwhile. It has been reloaded; try again." For bulk, also `invalidateTags([{ type: 'Ticket', id }])` for each item. Keep `ASSIGNEES_FORBIDDEN` for the picker path (lead or sub-lead whose flag was removed), which is the only path where the role explanation is true.

## Info

### IN-01: Create checks the assignees exist before the authorization check, contrary to CLAUDE.md and the ADR's "create_ticket checks first"

**Fix status:** fixed for REST in `ed273aba` (test follow-up `17c9e2be`); fixed for MCP in `bfbd73f3`.

**File:** `api/src/api/v1/tickets.py:179`; `api/src/mcp_server/tools/tickets.py:518`

**Issue:** The adapters run `_validate_assignees` (REST) and `_resolve_usernames` (MCP) before `ticket_service.create_ticket` runs `ensure_assignment_allowed`. So a plain member who names someone else who is inactive or unknown gets 400, or "Unknown user … Valid usernames: …", instead of 403 `forbidden`. This contradicts the authz-before-existence invariant and ADR 0026's "create_ticket checks first". Nothing leaks, since members can already list users, but the documented order is wrong.

**Fix:** Either document that create resolves names first, or run a row-independent pre-check in the adapters before resolving (or move the validation into the service after the check).

### IN-02: The CLI seed acts as `admin`, not `SYSTEM`; an existing member `admin` crashes it, and the known-password demo account is now a lead

**Fix status:** fixed in 6732db81 (the demo `admin` is a sub-lead, never a lead) and 356b6419 (on an old DB whose `admin` is a plain member, the seed keeps only the assignees it may set and says so; `test_the_dev_seed_still_runs_when_an_old_admin_is_a_plain_member`).

**File:** `api/src/cli.py:713, 805-807`

**Issue:** CLAUDE.md says "The CLI passes `SYSTEM`". The seed instead creates its demo tickets as `admin`. The docstring itself says an existing `admin` is "left as it is". So on a dev DB where `admin` was seeded as a member before this change and that has no tickets, `create_ticket` raises `ForbiddenError` (a traceback) on the `[admin, qa]` and `[claude]` tickets.

Separately, the seeded account with the published password `Admin123!` is now a lead. Only an exact `ENVIRONMENT == "production"` check stops the seed (compose sets it). A preview or staging box run with any other value gets a known-password lead instead of a known-password member.

**Fix:** Keep `admin` as a member and create the demo tickets with `actor=SYSTEM`, setting `reporter_id` explicitly. Or promote an existing `admin` to lead before seeding tickets. Either way, a known-password lead should be opt-in (for example `seed --lead`).

### IN-03: `POST /users` silently drops `can_assign`

**Fix status:** fixed in `b757d6b7`.

**File:** `api/src/schemas/user.py:17` (no `extra="forbid"`, unlike `UserPatchRequest:64`)

**Issue:** D-12 says create does not take the flag. Today a lead's script that sends `can_assign: true` gets 201 and a plain member, with no signal (`test_create_user_ignores_can_assign` locks that in).

**Fix:** Add `model_config = {"extra": "forbid"}` to `UserCreateRequest` (check the UI's create body first), or document the silent drop in the endpoint docstring.

### IN-04: `can_assign_others` re-implements the lead test instead of calling `is_lead`

**Fix status:** fixed in `8335d8bb`.

**File:** `api/src/services/authz.py:48-57`

**Issue:** `actor.is_active and (actor.role == "lead" or ...)` duplicates `is_lead` (authz.py:36-37). If the lead definition ever changes, the two can drift.

**Fix:** `return is_lead(actor) or bool(actor.is_active and actor.can_assign)` after the SystemActor branch.

### IN-05: Impossible-state guard: `actor is not None` in `can_assign_others`

**Fix status:** fixed in `8335d8bb`.

**File:** `api/src/services/authz.py:56`
**Category:** necessity

**Issue:** `Actor = User | SystemActor` (authz.py:33). Every caller passes the authenticated `User` (REST `get_current_user`, MCP `_actor`) or `SYSTEM`. If `None` ever did arrive, `ensure_assignment_allowed` would fail anyway on `actor.id` at line 68. So the check guards nothing, and it suggests `None` is a supported input when it is not.

**Fix:** Drop the `None` check, or make `ensure_assignment_allowed` refuse `None` explicitly if that is really wanted.

### IN-06: Granting the flag never reaches an open sub-lead session until reload

**Fix status:** fixed in `835a45e9`.

**File:** `ui/src/entities/User/model/selectors.ts:16-25`; refetch only on `forbidden` in BulkActions.tsx:63, TicketSidebar.tsx:256, CreateTicketModal.tsx:110

**Issue:** `/auth/me` is refetched only after a refusal. A newly made sub-lead never gets refused, so they keep the member controls until they reload or sign in again. The UI-SPEC describes this staleness and accepts it. It will show up on deploy day, when the lead turns on the flag for the two sub-leads while they are online.

**Fix:** Refetch `/auth/me` on window focus, or tell the lead in the Make sub-lead success toast that the person must reload.

### IN-07: The lead/sub-lead bulk "Set assignees…" fires one request per chip change with no in-flight guard

**Fix status:** fixed in `628d448b`.

**File:** `ui/src/widgets/BulkActions/BulkActions.tsx:170-180`

**Issue:** Each `onChange` of the multi-select sends a full-list bulk replace at once. Picking two people sends `[A]` and then `[A, B]`. If the responses land out of order, or the first is slower to reach the BEGIN IMMEDIATE lock, the final state can be `[A]`. The behaviour predates this phase, but the phase rewrote this block, added a guard only on the member path, and the new comment claims "One request per click".

**Fix:** Apply on dropdown close (`onDropdownVisibleChange(false)`) or with an explicit Apply button, and reuse the `selfInFlight`-style guard.

### IN-08: Test gaps; one matrix row doesn't test what it names

**Fix status:** fixed in `f6941b01` (WR-01 / WR-02 cases in `e4e813c2` / `68a9a003`).

**File:** `api/src/tests/test_authz_matrix.py:40-41`; `api/src/tests/test_sub_lead.py`

**Issue:**
- The matrix row `PATCH /users/{other} {"can_assign": true}` already fails for a member or sub-lead because `actor.id != user_id` (user_service.py:554). It would pass even with `can_assign` removed from `LEAD_ONLY_KEYS`. The self-path, which is the real escalation vector, is covered only by `test_a_member_cannot_make_themselves_a_sub_lead` and `test_a_sub_lead_cannot_remove_their_own_flag_or_grant_it`. It is not in the matrix that is supposed to catch future regressions.
- No test covers a deactivated co-assignee (WR-01) or a stale bulk row (WR-02).

**Fix:** Add the matrix case `PATCH /users/{self} {"can_assign": true}` for member and sub-lead, and add the WR-01 and WR-02 cases.

---

_Reviewed: 2026-11-12T19:11:18Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
