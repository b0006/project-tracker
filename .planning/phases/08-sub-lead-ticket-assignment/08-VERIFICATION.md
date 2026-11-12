---
phase: 08-sub-lead-ticket-assignment
verified: 2026-11-12T21:10:00Z
status: passed
score: 44/44 must-haves verified
covered_files: [".planning/phases/08-sub-lead-ticket-assignment/08-01-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-01-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-02-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-02-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-03-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-03-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-04-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-04-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-05-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-05-SUMMARY.md", "CHANGELOG.md", "CLAUDE.md", "_docs/MCP-SETUP.md", "_docs/MIGRATIONS.md", "api/alembic/versions/0021_sub_lead.py", "api/openapi.json", "api/src/api/v1/tickets.py", "api/src/cli.py", "api/src/core/errors.py", "api/src/mcp_server/server.py", "api/src/mcp_server/tools/tickets.py", "api/src/models/user.py", "api/src/schemas/auth.py", "api/src/schemas/user.py", "api/src/services/authz.py", "api/src/services/ticket_service.py", "api/src/services/user_service.py", "docs/ARCHITECTURE.md", "docs/adr/0026-sub-lead-can-assign-flag.md", "docs/adr/README.md", "ui/src/app/providers/router/AuthGuard.tsx", "ui/src/entities/Ticket/api/ticketApi.ts", "ui/src/entities/Ticket/index.ts", "ui/src/entities/Ticket/lib/assignees.ts", "ui/src/entities/User/index.ts", "ui/src/entities/User/model/selectors.ts", "ui/src/entities/User/ui/RoleTag/RoleTag.tsx", "ui/src/features/CreateTicket/CreateTicketModal.tsx", "ui/src/features/EditTicket/TicketSidebar.tsx", "ui/src/features/EditTicket/TitleAndBody.tsx", "ui/src/features/UserAdminActions/UserAdminActions.tsx", "ui/src/pages/BoardPage/BoardPage.tsx", "ui/src/pages/MyBacklogPage/MyBacklogPage.tsx", "ui/src/pages/SettingsPage/SettingsPage.tsx", "ui/src/pages/UsersPage/UsersPage.tsx", "ui/src/shared/api/generated/trackerApi.ts", "ui/src/shared/lib/docAnchor.cases.json", "ui/src/widgets/BulkActions/BulkActions.tsx", "ui/src/widgets/Header/Header.tsx", "ui/src/widgets/KanbanBoard/KanbanBoard.tsx", "ui/src/widgets/TicketList/TicketList.tsx", "ui/src/widgets/TicketListView/TicketListView.tsx"]
covered_digest: "v4:sha256:d0230b51ab67a95a00b82c761746b895c52ecc9148939bcbcf9f2d97aa7d21ba"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 42/44
  gaps_closed:
    - "08-03 truth 7: at 320px the sub-lead tag fits the 96px role column and the table scrolls in its wrapper (UAT 08-UAT.md test 7)"
    - "08-04 truth 9: at 320px the sidebar, the checkbox and the bulk bar wrap and nothing scrolls sideways (UAT tests 1, 3, 9; list, ticket page and board fixed to 320px wide)"
  gaps_remaining: []
  regressions: []
---

# Phase 8: Sub-lead Ticket Assignment Verification Report

**Phase Goal:** As the lead moving to small personal tickets, I want the FE and BE sub-leads to assign and unassign tickets to other members without being leads, so that they can write, prioritise and hand out work while account admin, the roadmap and the ТЗ stay lead-only.
**Verified:** 2026-11-12T21:10:00Z
**Status:** passed
**Re-verification:** Yes. The previous report (42/44, human_needed, at 0c9921df) predates the post-review fixes WR-01, WR-02, IN-01 (REST and MCP), IN-03, IN-04/05, IN-06, IN-07 and IN-08, the seed fix T-08-A7 and the 320px layout fixes. Every must-have was re-checked against HEAD 7f552a4f.
**Evidence base:** the code at HEAD on `feat/sub-lead-assign` (diff base 4744b2ef), targeted test runs, a fresh OpenAPI export, and a codegen run into a scratch directory. SUMMARY, REVIEW and SECURITY claims were not used as evidence. The 320px visuals rely on 08-UAT.md (9 pass), as the orchestrator directed.

## User Flow Coverage (MVP mode)

ROADMAP marks the phase `mode: mvp`. The goal's wording ("As the lead …, I want the … sub-leads to …") does not match the canonical "As a …, I want to …" form. Its slots are still unambiguous, so the flow below is verified against them (see Info items).

| # | Step | Expected | Evidence in code at HEAD | Status |
|---|------|----------|--------------------------|--------|
| 1 | The lead makes a member a sub-lead | Row menu Make sub-lead → PATCH `{can_assign: true}`; the tag reads sub-lead | `UserAdminActions.tsx` sub-lead item; `user_service.py:65` `LEAD_ONLY_KEYS = ("github_login", "send_invite", "can_assign")`, `:554` `require_lead` before lookup; UAT test 8 | ✓ |
| 2 | The sub-lead assigns and unassigns other members | Full pickers; the server allows it | `selectCanAssignOthers` gates sidebar, New ticket and bulk bar; `authz.can_assign_others` = `is_lead(actor) or (actor.is_active and actor.can_assign)`; UAT test 5 | ✓ |
| 3 | A plain member is limited to themselves | Self-only controls; 403 for others | Member paths in `TicketSidebar.tsx`, `CreateTicketModal.tsx`, `BulkActions.tsx` (fresh read before the body, WR-02); `ensure_assignment_allowed` in `ticket_service`; UAT tests 1-4 | ✓ |
| 4 | Account admin, roadmap and ТЗ stay lead-only | A sub-lead gets 403 on every lead-only route and tool | `can_assign` is read only by `can_assign_others`; `require_lead`/`is_lead` unchanged; parametrized sub-lead refusal tests pass; UAT test 6 | ✓ |

## Goal Achievement

### Observable Truths: ROADMAP success criteria

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| SC1 | The lead turns `can_assign` on or off on the Users page and via `PATCH /users/{id}`, `require_lead` first; a member or sub-lead cannot change it | ✓ VERIFIED | `update_profile`: `if actor.id != user_id or any(key in changes for key in LEAD_ONLY_KEYS): require_lead(actor)` before the lookup; `is_lead` requires `is_active`. The matrix now covers the self-row case too (IN-08). `test_sub_lead.py` and `test_authz_matrix.py` pass |
| SC2 | Sub-lead or lead assigns anyone on REST create/patch/bulk and MCP create_ticket/update_ticket; **one check in `ticket_service`** via `authz.py`; first on create; on update after the adapter loaded the ticket and before any write (D-13) | ✓ VERIFIED | The non-test call sites of `ensure_assignment_allowed` are exactly `ticket_service.py:191` (create) and `:403` (update). The old REST `_validate_assignees` is gone from `api/v1/tickets.py`, and no adapter has a check of its own. Create: the rule is the first statement, then `_check_assignable`, then labels, phase, ТЗ and the id. Update: inside `if "assignees" in patch`, the rule comes first, then `_check_assignable` on **only the added ids** (`set(new) - current`, WR-01), all before labels, phase, ТЗ, `ensure_current` and any write. MCP keeps the rule in the service: unknown or deactivated names resolve to negative placeholder ids (`_resolve_usernames(..., unknown=…)`), so a plain member is `forbidden` first. Only after that does `_check_assignable` refuse the placeholder, and `_unknown_assignee` turns that refusal into "Unknown user …" for a lead or sub-lead. `test_mcp_checks_the_rule_before_the_usernames_exist` passes |
| SC3 | A plain member gets 403 `forbidden` changing anyone's assignment but their own; `take_ticket` unchanged; every change via `ticket_service`/`log_event` | ✓ VERIFIED | Symmetric diff minus `actor.id` → `ForbiddenError("forbidden", ASSIGN_OTHERS_DETAIL)`. `cycle_service.take_ticket` is not in the branch diff; it still calls `update_ticket(patch={"assignees": [actor.id]})`. The only `TicketAssignee` inserts and deletes are `ticket_service.py:87,93` (`_set_assignees`, called only from `update_ticket`) and `:218` (`create_ticket`) |
| SC4 | `can_assign` on the user (REST, `/auth/me`, MCP whoami); migration `0021_<slug>` plain `op.add_column`; OpenAPI and codegen refreshed; CLAUDE.md and ARCHITECTURE describe the rule | ✓ VERIFIED | `UserResponse.can_assign: bool = False`; whoami `me.can_assign` and `me.can_assign_others`. `0021_sub_lead.py` has revision "0021", down_revision "0020", `op.add_column` / `op.drop_column`. A fresh `export_openapi` is byte-identical to `api/openapi.json`, which includes `UserCreateRequest.additionalProperties: false`. Fresh codegen differs from the committed `trackerApi.ts` only on the scratch import path line. CLAUDE.md lines 24, 37 and 80 and ARCHITECTURE rule 34 plus lines 45 and 412 describe the rule |

### Observable Truths: PLAN must_haves (merged)

| Plan | # | Truth (abridged) | Status | Evidence |
|------|---|------------------|--------|----------|
| 01 | 1 | Member PATCH reassigning others → 403, nothing written | ✓ VERIFIED | Tracer in `test_sub_lead.py` passes (assignees and event/notification counts unchanged) |
| 01 | 2 | Self add/remove, reordered equal set, non-assignee edit → 200 | ✓ VERIFIED | Set comparison; matrix and unit tests pass; WR-01 cases (an inactive co-assignee kept) pass |
| 01 | 3 | Sub-lead and lead set anyone; SYSTEM passes; a deactivated flagged user is refused | ✓ VERIFIED | `can_assign_others` returns early for SystemActor, then `is_lead` (active) or active + flag |
| 01 | 4 | A member's POST with another person → 403, no row, no id consumed | ✓ VERIFIED | The rule runs before `_next_ticket_id`; the create test asserts count and next id |
| 01 | 5 | A patch without `assignees` never runs the check | ✓ VERIFIED | Guarded by `if "assignees" in patch` (`ticket_service.py:401`) |
| 01 | 6 | Migration 0021 plain add_column, downgrade drops only it, one head | ✓ VERIFIED | File read; `test_sub_lead_migration_adds_and_drops_can_assign` passes |
| 01 | 7 | Suite passes with conftest users plain; `seed` succeeds (plan: "admin created as a lead") | ✓ VERIFIED | The outcome holds: `seed` succeeds. The mechanism changed on purpose for T-08-A7: `cli.py` now creates `admin` as `member` with `can_assign=True` (a sub-lead), so the demo tickets still assign others and no known-password account is a lead. `test_the_dev_seed_creates_the_demo_admin_as_a_sub_lead_not_a_lead` passes. Some wording is now stale (see Info) |
| 02 | 1 | Lead PATCH can_assign true/false works; takes effect on the next request | ✓ VERIFIED | Tracer: the lead flags, the sub-lead assigns, the lead clears, then 403 |
| 02 | 2 | A member or sub-lead PATCH of can_assign → 403 on own and others' rows | ✓ VERIFIED | `require_lead` before the lookup; matrix self-row cases (IN-08) |
| 02 | 3 | `{"can_assign": null}` → 422; POST /users does not take it | ✓ VERIFIED (tightened) | `UserPatchRequest.can_assign: bool = Field(default=None)` is not nullable. `UserCreateRequest` now has `extra="forbid"`, so `can_assign` is a **422**, no longer silently dropped (IN-03). `test_create_user_refuses_can_assign` and `_refuses_unknown_keys` pass. The UI create body (`UserForm.tsx:121`) sends only known keys |
| 02 | 4 | Sub-lead 403 on every lead-only REST route and MCP tool | ✓ VERIFIED | Parametrized refusal tests pass |
| 02 | 5 | UserResponse carries the raw flag; a role change keeps it | ✓ VERIFIED | `set_role` does not touch the flag; test passes |
| 02 | 6 | whoami `me.can_assign` / `me.can_assign_others`; teammates `{id, username, name}`; no MCP writer | ✓ VERIFIED | `mcp_server/tools/tickets.py:230`; no `can_assign` writer in MCP or CLI user commands |
| 02 | 7 | Five-surface matrix | ✓ VERIFIED | `test_assignment_rule` passes |
| 02 | 8 | A bulk request whose last item assigns another person → 403, no item written | ✓ VERIFIED | `bulk_patch` commits once after the loop; `test_bulk_is_all_or_nothing_for_a_member` passes |
| 02 | 9 | openapi.json and the generated client carry can_assign, in sync | ✓ VERIFIED | Independent export and codegen (SC4) |
| 03 | 1 | Make sub-lead row item, confirm, PATCH true, toast | ✓ VERIFIED | Unchanged since the last report; `UserAdminActions` tests pass; UAT test 8 |
| 03 | 2 | Remove sub-lead, PATCH false, not destructive | ✓ VERIFIED | Same |
| 03 | 3 | Not on lead, own or deactivated rows; failure toasts, row unchanged | ✓ VERIFIED | Same |
| 03 | 4 | One role tag lead/sub-lead/member in Users, Header, Settings | ✓ VERIFIED | `RoleTag`, `Header`, `UsersPage` tests pass; UAT tests 7, 9 |
| 03 | 5 | Make member on a flagged lead says they stay a sub-lead | ✓ VERIFIED | `STAYS_SUB_LEAD` |
| 03 | 6 | `canAssignOthers` / `isSubLead` / `selectCanAssignOthers` truth table | ✓ VERIFIED | `selectors.ts` read; `selectors.test.ts` passes |
| 03 | 7 | At 320px the sub-lead tag fits the 96px column; the table scrolls in its wrapper | ✓ VERIFIED (UAT) | 08-UAT.md test 7: one-line tags (22px), the table scrolls inside its box |
| 03 | 8 | No new raw hex; AntD presets | ✓ VERIFIED | The fix commits add no hex colours (the KanbanBoard and TicketList fixes use widths and overflow only) |
| 04 | 1 | Lead and sub-lead keep the full pickers on all three surfaces | ✓ VERIFIED | `canAssign ?` branches |
| 04 | 2 | Member sidebar: a list named Assignees, "(you)", or Unassigned | ✓ VERIFIED | Unchanged; sidebar tests pass |
| 04 | 3 | Member Assign me / Unassign me; no Assign me while Take is offered | ✓ VERIFIED | Unchanged; tests pass |
| 04 | 4 | Ref-guarded, loading, aria-busy; one PATCH on a double click | ✓ VERIFIED | `selfInFlight` ref; bulk and sidebar tests assert one request |
| 04 | 5 | `forbidden` → copy, `/auth/me` refetch, the sidebar invalidates the ticket | ✓ VERIFIED (refined) | Picker path: `ASSIGNEES_FORBIDDEN` and `fetchMe()`. Member path (WR-02): the body is built from a fresh server read, and a remaining `forbidden` shows `SELF_ASSIGN_STALE_BULK` and invalidates the affected `Ticket` tags and `TicketList`. `/auth/me` also refetches on focus and reconnect (`AuthGuard.tsx`, IN-06) |
| 04 | 6 | New ticket Assign to me checkbox sends `[me.id]` or `[]` | ✓ VERIFIED | Unchanged; `CreateTicketModal` tests pass |
| 04 | 7 | Bulk Assign me / Unassign me per-ticket lists, disabled reasons, accessible names | ✓ VERIFIED | `BulkActions.tsx`; `TicketList.tsx:183` passes the selected rows |
| 04 | 8 | One bulk request per click; success toasts; every bulk patch catches failures and keeps the selection | ✓ VERIFIED | `send()` wraps every bulk patch. The lead/sub-lead picker sends one list on close or blur, through a promise queue (IN-07); BulkActions tests pass |
| 04 | 9 | At 320px the sidebar, the checkbox and the bulk bar wrap; nothing scrolls sideways | ✓ VERIFIED (UAT) | 08-UAT.md tests 1, 3, 9. The list table, the ticket page title, the New ticket header rows and the board were fixed to 320px wide (`aaa2434d`, `8d880af2`, `2c324b71`, `bda548c9`), each with a jsdom test of the scroll box or wrap |
| 04 | 10 | Take, Watch and other fields unchanged; the sidebar does not import TakeTicket | ✓ VERIFIED | Unchanged since the last report |
| 05 | 1-6 | ADR 0026, index and docAnchor, ARCHITECTURE, CLAUDE.md, MCP guide, MIGRATIONS and CHANGELOG | ✓ VERIFIED | Unchanged since the last report except `core/errors.py`, which now lists `invalid_assignees`; spot-checked at HEAD |

**Score:** 44/44 truths verified (0 present-but-behavior-unverified). Roadmap SCs: 4/4.

### Rule-preservation checks requested for this run

| Check | Result |
|-------|--------|
| One assignment check, only in `ticket_service` | ✓ The only non-test call sites are `ticket_service.py:191,403`. REST `_validate_assignees` was removed, and MCP does no pre-check |
| Only new ids validated on update | ✓ `_check_assignable(db, set(patch["assignees"] or []) - current)`. MCP `update_ticket` passes `current` as `keep_ids`, so a deactivated co-assignee's name still resolves |
| MCP placeholder ids for unknown names | ✓ Negative placeholders are deduplicated case-insensitively, the rule runs first, and `_unknown_assignee` maps `invalid_assignees` back to "Unknown user '<name>'. Valid usernames: …" |
| POST /users `extra=forbid` | ✓ `UserCreateRequest.model_config = {"extra": "forbid"}`; OpenAPI `additionalProperties: false` |

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/alembic/versions/0021_sub_lead.py` | ✓ VERIFIED | plain add/drop column |
| `api/src/services/authz.py` | ✓ VERIFIED | `can_assign_others` reuses `is_lead` (IN-04/05); `ensure_assignment_allowed` |
| `api/src/services/ticket_service.py` | ✓ VERIFIED | rule plus `_check_assignable` (create: all ids; update: added ids only) |
| `api/src/services/user_service.py` | ✓ VERIFIED | `LEAD_ONLY_KEYS` gate |
| `api/src/schemas/auth.py`, `schemas/user.py` | ✓ VERIFIED | response field, non-nullable patch field, create `extra=forbid` |
| `api/src/mcp_server/tools/tickets.py`, `server.py` | ✓ VERIFIED | whoami fields, placeholder resolution, rule text |
| `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts` | ✓ VERIFIED | regenerated independently, in sync |
| `api/src/cli.py` | ✓ VERIFIED | seed admin is a sub-lead (T-08-A7) |
| UI selectors, RoleTag, UserAdminActions, assignees lib, Sidebar, CreateTicketModal, BulkActions, AuthGuard | ✓ VERIFIED | wired; targeted tests pass |
| `docs/adr/0026-sub-lead-can-assign-flag.md` | ✓ VERIFIED | accepted, indexed |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `ticket_service.create_ticket` / `update_ticket` | `authz.ensure_assignment_allowed` | direct call before writes | WIRED |
| REST POST, PATCH and bulk; MCP create and update | `ticket_service` | adapters call the service; no adapter check | WIRED |
| MCP `_resolve_usernames(unknown=…)` | `ticket_service` → `_unknown_assignee` | placeholder ids, then `BadRequestError` mapping | WIRED |
| `user_service.update_profile` | `authz.require_lead` | `LEAD_ONLY_KEYS` gate before lookup | WIRED |
| MCP whoami | `authz.can_assign_others(me)` | import and call | WIRED |
| `schemas/auth.py` | generated `UserResponse` | export and codegen reproduced | WIRED |
| Sidebar, CreateTicket, BulkActions | `selectCanAssignOthers` | `useSelector` | WIRED |
| `AuthGuard` | `/auth/me` | `useMeQuery` with `refetchOnFocus` / `refetchOnReconnect` | WIRED |
| `TicketList` | `BulkActions` | `tickets={…visibleSelected}` | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| `selectCanAssignOthers` | `auth.user.can_assign`, `role`, `is_active` | `/auth/me` → `UserResponse.can_assign` → `users.can_assign` | Yes | ✓ FLOWING |
| BulkActions member body | assignees | `readFresh` (server read), falling back to the row's list | Yes | ✓ FLOWING |
| whoami `can_assign_others` | `me` | `_actor(db)` | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Server rule, flag write, sub-lead refusals, bulk, MCP placeholder order, seed, migration | `cd api && .venv/bin/python -m pytest -q src/tests/test_sub_lead.py src/tests/test_authz_matrix.py src/tests/test_mcp.py src/tests/test_github_system_user.py src/tests/test_migrations.py::test_sub_lead_migration_adds_and_drops_can_assign` | 331 passed in 62.6s | ✓ PASS |
| UI gating, member controls, picker queue, `/auth/me` refetch, 320px scroll boxes | `npm --prefix ui test -- BulkActions TicketSidebar KanbanBoard TicketList CreateTicketModal UserAdminActions selectors RoleTag UsersPage Header AuthGuard BoardPage TicketPage` | 15 files, 318 tests passed | ✓ PASS |
| OpenAPI in sync | `python -m src.export_openapi <scratch>/openapi.json` + `diff -q` | identical | ✓ PASS |
| Generated client in sync | codegen into the scratch directory + diff | only the import-path line differs (scratch artifact) | ✓ PASS |
| Lint on the fix files | `npx eslint` on KanbanBoard, BulkActions, AuthGuard, TicketList, TitleAndBody | clean | ✓ PASS |

The full suites were not re-run, as instructed. The caller reports api 5,658 and ui 3,130 passing at HEAD~2, and the last code commit (`bda548c9`) touched only `KanbanBoard.tsx`, whose tests pass above.

### Probe Execution

Not applicable: no probes are declared in the phase plans or summaries.

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|-------------|-------------|--------|----------|
| SUBLEAD-01 | 08-01, 08-02 | ✓ SATISFIED | column, migration, UserResponse, whoami |
| SUBLEAD-02 | 08-02, 08-03 | ✓ SATISFIED | lead-only write including your own row; POST /users now refuses the key (422); ticked in REQUIREMENTS.md |
| SUBLEAD-03 | 08-01, 08-02 | ✓ SATISFIED | one check in `ticket_service`, five surfaces |
| SUBLEAD-04 | 08-02 | ✓ SATISFIED | bulk all-or-nothing test |
| SUBLEAD-05 | 08-03, 08-04 | ✓ SATISFIED | UI gating and copy; 320px confirmed in UAT |
| SUBLEAD-06 | 08-02, 08-05 | ✓ SATISFIED | OpenAPI and codegen, docs, ADR 0026 |

No orphaned requirements.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (branch diff) | — | No TBD, FIXME, XXX, HACK or placeholder markers added | — | none |
| `.planning/REQUIREMENTS.md` | 177 | SUBLEAD-03 still says "the dev `seed` creates its demo `admin` as a lead"; since T-08-A7 it is a sub-lead | ℹ️ Info | wording only; the code and test match the security fix |
| `.planning/ROADMAP.md` | Phase 8 | The goal is not in the canonical user-story form while the phase is `mode: mvp` | ℹ️ Info | `user-story.validate` rejects the wording; the meaning is clear |
| `ui/src/widgets/KanbanBoard/KanbanBoard.tsx` | 381-417 | The inner grid `<div>` is not re-indented under the new scroll region | ℹ️ Info | cosmetic; ESLint is clean and the project does not enforce Prettier |
| `api/src/cli.py` | `_seed` | An existing dev `admin` is left as it is (IN-02, accepted) | ℹ️ Info | dev-only |

### Human Verification Required

None open for this phase.
- The two 320px visual truths are confirmed by 08-UAT.md (9 pass).
- The end-to-end flow is covered by UAT tests 2, 4, 5, 6 and 8, together with the MCP tests.

**Post-deploy actions (not phase gaps).** These are deploy steps, tracked in 08-UAT.md "Pending the lead":
1. On production, the lead turns on **Make sub-lead** for the FE and BE sub-leads.
2. Their `whoami` shows `can_assign_others: true`, and a plain member's shows `false`.

### Gaps Summary

No gaps. At HEAD, the assignment rule still lives in exactly one place: `ticket_service`, through `authz.ensure_assignment_allowed`.
- **Order:** create runs the rule first; update runs it after the ticket is loaded and before any write. Only newly added ids must be active, non-system users.
- **REST:** the adapter no longer validates assignees itself.
- **MCP:** unknown names become placeholder ids, so a plain member hears `forbidden` before any existence check, and a lead or sub-lead still gets "Unknown user".
- **The flag:** only an active lead can write `can_assign`, including on their own row. `POST /users` now rejects unknown keys with 422.
- **Seed:** the dev seed's known-password `admin` is a sub-lead, not a lead.
- **UI:** the member path builds from a fresh read, the picker sends one queued list, and `/auth/me` refetches on focus.
- **320px:** the pages measured 320px wide in UAT.

All 4 roadmap success criteria and all 40 plan truths hold.

---

_Verified: 2026-11-12T21:10:00Z_
_Verifier: Claude (gsd-verifier)_

## Addendum (orchestrator, 2026-11-12): two covered files changed after this report

- `ui/src/widgets/KanbanBoard/KanbanBoard.tsx` (0b3e54dc): indentation only; `git diff -w 7f552a4f -- <file>` is empty, so no truth changes.
- `api/src/cli.py` (356b6419, IN-02): the dev `seed` keeps only the assignees its `admin` may set when an older dev DB left `admin` a plain member (the account and the assignment rule unchanged). Evidence: `test_sub_lead.py::test_the_dev_seed_still_runs_when_an_old_admin_is_a_plain_member` fails before (ForbiddenError) and passes after; `test_sub_lead.py` + `test_cli.py` 53 passed; ruff clean. Plan truth "seed succeeds" still holds.

The fingerprint above was regenerated with `verification.fingerprint` after these changes and after two SUMMARY headings were renamed ("## Verification" → "## Test results", wording only, so `verify-summary` no longer reads "0 failed" as a failed self-check); status stays passed (44/44).
- The requirement IDs were renamed ROLE-SUB-0N → SUBLEAD-0N (wording only; GSD's REQ-ID parser takes one prefix), and the fingerprint regenerated.
