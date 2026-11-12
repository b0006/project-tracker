---
phase: 08-sub-lead-ticket-assignment
verified: 2026-11-12T13:20:00Z
status: human_needed
score: 42/44 must-haves verified (2 are 320px visual checks routed to a human)
covered_files: [".planning/phases/08-sub-lead-ticket-assignment/08-01-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-01-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-02-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-02-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-03-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-03-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-04-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-04-SUMMARY.md", ".planning/phases/08-sub-lead-ticket-assignment/08-05-PLAN.md", ".planning/phases/08-sub-lead-ticket-assignment/08-05-SUMMARY.md", "CHANGELOG.md", "CLAUDE.md", "_docs/MCP-SETUP.md", "_docs/MIGRATIONS.md", "api/alembic/versions/0021_sub_lead.py", "api/openapi.json", "api/src/cli.py", "api/src/mcp_server/server.py", "api/src/mcp_server/tools/tickets.py", "api/src/models/user.py", "api/src/schemas/auth.py", "api/src/schemas/user.py", "api/src/services/authz.py", "api/src/services/ticket_service.py", "api/src/services/user_service.py", "docs/ARCHITECTURE.md", "docs/adr/0026-sub-lead-can-assign-flag.md", "ui/src/entities/Ticket/lib/assignees.ts", "ui/src/entities/User/model/selectors.ts", "ui/src/entities/User/ui/RoleTag/RoleTag.tsx", "ui/src/features/CreateTicket/CreateTicketModal.tsx", "ui/src/features/EditTicket/TicketSidebar.tsx", "ui/src/features/UserAdminActions/UserAdminActions.tsx", "ui/src/pages/SettingsPage/SettingsPage.tsx", "ui/src/pages/UsersPage/UsersPage.tsx", "ui/src/shared/api/generated/trackerApi.ts", "ui/src/widgets/BulkActions/BulkActions.tsx", "ui/src/widgets/Header/Header.tsx", "ui/src/widgets/TicketList/TicketList.tsx"]
covered_digest: "v4:sha256:d99ba3dce8b4c10dd6b77b523a6c083570452ad2597469e5578040641f994844"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "At 320px wide, sign in as a plain member, open the ticket list, select two tickets (one you are on, one you are not) and look at the bulk bar"
    expected: "Assign me and Unassign me sit after Set priority… and before Delete, wrap onto their own line when needed, and nothing scrolls the page sideways; a disabled button shows its tooltip"
    why_human: "Layout and wrapping at 320px are visual; jsdom tests cannot measure widths"
  - test: "At 320px wide, sign in as a sub-lead and open the header account menu, then Settings → Profile, then (as the lead) the Users page"
    expected: "The header and Settings show one outlined purple 'sub-lead' tag on one line; on the Users page the tag fits the 96px role column on one line with its tooltip and the table scrolls inside its wrapper, never the page"
    why_human: "Tag width and one-line fit are visual (08-03 truth 7)"
  - test: "At 320px wide, as a plain member, open a ticket with several assignees including a very long name"
    expected: "Assignee tags wrap with 4px gaps, the long name ellipsizes inside its tag, the Assign me / Unassign me button is full width and 32px tall"
    why_human: "Ellipsis and wrapping are visual (08-04 truth 9)"
  - test: "After the deploy, the lead turns can_assign on for the two sub-leads from the Users page row menu (Make sub-lead), then checks the Users page and GET /users"
    expected: "Exactly the two intended members read 'sub-lead'; every other member reads 'member' (the migration leaves everyone false); each sub-lead's MCP whoami shows me.can_assign_others true, a plain member's false"
    why_human: "Real users' flags are set by the lead after deploy; no migration or test touches production data"
  - test: "User-flow walk-through (MVP framing): as the lead make a member a sub-lead; as that sub-lead assign a ticket to another member in the ticket sidebar; as a plain member try the same through MCP update_ticket"
    expected: "The sub-lead's change saves; the plain member's MCP call fails with (code: forbidden) and the ticket is unchanged; the plain member still sees Assign me / Unassign me and Take"
    why_human: "End-to-end flow across two accounts and an AI client; the server and UI pieces are proven separately by tests"
---

# Phase 8: Sub-lead Ticket Assignment Verification Report

**Phase Goal:** As the lead moving to small personal tickets, I want the FE and BE sub-leads to assign and unassign tickets to other members without being leads, so that they can write, prioritise and hand out work while account admin, the roadmap and the ТЗ stay lead-only.
**Verified:** 2026-11-12T13:20:00Z
**Status:** human_needed
**Re-verification:** No, initial verification
**Evidence base:** `git diff 4744b2ef..HEAD` on `feat/sub-lead-assign`, the code itself, targeted test runs and an independent OpenAPI export and codegen run (SUMMARY claims not used as evidence).

## User Flow Coverage (MVP mode)

Note: ROADMAP marks the phase `mode: mvp`, but `user-story.validate` rejects the goal's wording ("As the lead …, I want the … sub-leads to …" instead of "As a …, I want to …"). The slots are still clear, so the flow below is verified against them. Reformatting the goal with `/gsd-mvp-phase 8` is optional and does not change any finding.

| # | Step | Expected | Evidence in code | Status |
|---|------|----------|------------------|--------|
| 1 | The lead makes a member a sub-lead | Row menu Make sub-lead → PATCH `{can_assign: true}`; tag reads sub-lead | `UserAdminActions.tsx` `confirmSubLead` / `subLeadItem` (only active non-lead non-self rows); `user_service.update_profile` `LEAD_ONLY_KEYS`; `UsersPage.tsx` `RoleTag subLead={isSubLead(u)}` | ✓ |
| 2 | The sub-lead assigns/unassigns other members | Full pickers on New ticket, sidebar, bulk bar; server allows | `selectCanAssignOthers` gates all three surfaces; `authz.can_assign_others` returns true for an active member with the flag | ✓ |
| 3 | A plain member is limited to themselves | Self-only controls; server 403 for others | Member controls in `TicketSidebar.tsx`, `CreateTicketModal.tsx`, `BulkActions.tsx`; `ensure_assignment_allowed` in `ticket_service.create_ticket` / `update_ticket` | ✓ |
| 4 | Account admin, roadmap, ТЗ stay lead-only | Sub-lead 403 on every lead-only route and tool | `can_assign` is consulted only by `can_assign_others`; `require_lead`/`is_lead` unchanged; `test_sub_lead_is_forbidden_on_rest/_by_id/_on_mcp`, `test_sub_lead_cannot_change_their_own_role` pass | ✓ |

## Goal Achievement

### Observable Truths: ROADMAP success criteria

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| SC1 | The lead turns `can_assign` on/off on the Users page and via `PATCH /users/{id}`, `require_lead` first; a member or sub-lead cannot | ✓ VERIFIED | `update_profile`: `if actor.id != user_id or any(key in changes for key in LEAD_ONLY_KEYS): require_lead(actor)` before `db.get`; `LEAD_ONLY_KEYS = ("github_login", "send_invite", "can_assign")`; `is_lead` requires `is_active`. Tests `test_a_member_cannot_make_themselves_a_sub_lead`, `test_a_sub_lead_cannot_remove_their_own_flag_or_grant_it`, tracer `test_tracer_the_lead_makes_a_sub_lead_who_may_then_assign_others` pass |
| SC2 | Sub-lead or lead assigns anyone on REST create/patch/bulk and MCP create_ticket/update_ticket; one check in `ticket_service` via `authz.py`, first on create, on update after the adapter loaded the ticket and before any write (D-13) | ✓ VERIFIED | `create_ticket`: `ensure_assignment_allowed(actor, (), assignees)` is the first statement (before `check_labels`, id allocation). `update_ticket`: first statement when `"assignees" in patch`, before labels/phase checks and any write. Adapters (REST `patch_ticket`, `bulk_patch`, MCP `update_ticket`) only load the ticket, validate, and read `wip_service.ticket_state` before calling it; no `ensure_current` on those paths. No adapter contains its own check. All five surfaces reach the service (`api/v1/tickets.py:181,219`, `mcp_server/tools/tickets.py:533,615`). `test_assignment_rule` matrix (surfaces × member/sub-lead/lead × shapes) passes |
| SC3 | A plain member gets 403 `forbidden` changing anyone's assignment but their own; `take_ticket` unchanged; every change still via `ticket_service`/`log_event` | ✓ VERIFIED | Symmetric diff `set(before) ^ set(after)` minus `actor.id` → `ForbiddenError("forbidden", …)`. `take_ticket` code untouched; its patch `[actor.id]` on an unowned ticket passes the rule; `test_a_member_may_still_take_an_unassigned_ticket` passes. Only other assignee writer is `_set_assignees` inside `update_ticket` and the insert inside `create_ticket` (grep of all non-test call sites) |
| SC4 | `can_assign` returned on the user (REST, `/auth/me`, MCP whoami); migration `0021_<slug>` plain `op.add_column`; OpenAPI + codegen refreshed; CLAUDE.md and ARCHITECTURE describe the rule | ✓ VERIFIED | `UserResponse.can_assign: bool = False` (used by `/auth/me`, `user_out`); whoami `me.can_assign` + `me.can_assign_others`, teammates still `_user(u)`. `0021_sub_lead.py`: `op.add_column("users", sa.Column("can_assign", Boolean, nullable=False, server_default=sa.false()))`, no batch, single child of 0020. Fresh `python -m src.export_openapi` is byte-identical to `api/openapi.json`; a fresh codegen into the scratch dir differs from the committed `trackerApi.ts` only by the import path of the scratch config. CLAUDE.md Roles + authorization invariant, ARCHITECTURE rule 34, rule 2 exception, data model, security model all updated |

### Observable Truths: PLAN must_haves (merged)

| Plan | # | Truth (abridged) | Status | Evidence |
|------|---|------------------|--------|----------|
| 01 | 1 | Member PATCH reassigning others → 403 forbidden, nothing written (assignees, events, notifications) | ✓ VERIFIED | `test_tracer_a_member_cannot_reassign_others_but_a_sub_lead_can` asserts assignees and `_counts` unchanged |
| 01 | 2 | Self add/remove, reordered equal set, non-assignee edit → 200 | ✓ VERIFIED | Same tracer + `test_ensure_assignment_allowed_compares_sets` |
| 01 | 3 | Sub-lead and lead set anyone; SYSTEM passes; deactivated flagged user refused | ✓ VERIFIED | `can_assign_others` checks `is_active`; `test_can_assign_others_cases`, `test_system_may_set_anyone_on_a_ticket` |
| 01 | 4 | Member POST with another person → 403, no row, no id consumed | ✓ VERIFIED | `test_a_member_cannot_create_a_ticket_for_someone_else` asserts count unchanged and next id = last+1 |
| 01 | 5 | Patch without `assignees` never runs the check | ✓ VERIFIED | Guarded by `if "assignees" in patch` |
| 01 | 6 | Migration 0021 plain add_column, downgrade drops only it, one head | ✓ VERIFIED | File read; `test_sub_lead_migration_adds_and_drops_can_assign` passes; only 0021 has `down_revision "0020"` |
| 01 | 7 | Suite passes with conftest users plain by default; seed admin is a lead | ✓ VERIFIED | `_mk_user(..., can_assign=False)`; `cli._seed` creates `admin` with `role="lead"`; `test_the_dev_seed_creates_the_demo_admin_as_the_lead` passes (full suite: executor-reported, not re-run per instructions) |
| 02 | 1 | Lead PATCH can_assign true/false works; next request reflects it (no session bump) | ✓ VERIFIED | Tracer test (lead flags, sub-lead assigns, lead clears, then 403) |
| 02 | 2 | Member/sub-lead PATCH of can_assign → 403 on others' and own row; missing id 404 for lead, 403 otherwise | ✓ VERIFIED | `require_lead` before lookup; tests in `test_sub_lead.py` |
| 02 | 3 | `{"can_assign": null}` → 422; POST /users ignores it | ✓ VERIFIED | `can_assign: bool = Field(default=None)` (not nullable); `UserCreateRequest` has no field; `test_can_assign_null_is_422`, `test_create_user_ignores_can_assign` |
| 02 | 4 | Sub-lead 403 on every lead-only REST route and MCP tool | ✓ VERIFIED | Parametrized `test_sub_lead_is_forbidden_on_rest`, `_by_id`, `_on_mcp`, `test_sub_lead_cannot_change_their_own_role` |
| 02 | 5 | UserResponse carries raw flag everywhere; role change keeps it | ✓ VERIFIED | `set_role` does not touch `can_assign`; `test_a_role_change_keeps_the_flag`, `test_users_list_carries_can_assign` |
| 02 | 6 | whoami `me.can_assign` / `me.can_assign_others`; teammates `{id, username, name}`; no MCP writer | ✓ VERIFIED | Code read; `test_whoami_says_who_may_assign_others`; no `can_assign` in `mcp_server/tools/users.py` |
| 02 | 7 | Five-surface matrix: member refused for others, allowed for self cases; sub-lead/lead allowed; SYSTEM passes; take allowed | ✓ VERIFIED | `test_assignment_rule` (ASSIGNMENT_CASES) passes |
| 02 | 8 | Bulk whose last item assigns another → 403 and no item written | ✓ VERIFIED | `bulk_patch` commits only after the loop; `get_db` closes without commit on exception; `test_bulk_is_all_or_nothing_for_a_member` asserts both tickets unchanged |
| 02 | 9 | openapi.json and generated client carry can_assign on UserResponse and UserPatchRequest, in sync | ✓ VERIFIED | Independent export + codegen (see SC4) |
| 03 | 1 | Make sub-lead row item, confirm copy, PATCH `{can_assign: true}`, toast | ✓ VERIFIED | `UserAdminActions.tsx` copy matches UI-SPEC verbatim; placed before `roleItem`; tests pass |
| 03 | 2 | Remove sub-lead, copy, `{can_assign: false}`, toast, not destructive | ✓ VERIFIED | Same function; no `danger` on the item |
| 03 | 3 | Not on lead / own / deactivated rows; failure toasts errorMessage, row unchanged; OK loading | ✓ VERIFIED | Item only in the `else` (active, not self) branch and `isLead ? [] : [subLeadItem]`; `run()` → `showError`; no optimistic update |
| 03 | 4 | One role tag lead/sub-lead/member in Users, Header, Settings; tooltip on Users only | ✓ VERIFIED | `RoleTag`, `UsersPage.tsx` (Tooltip), `Header.tsx`, `SettingsPage.tsx`; `RoleTag.test.tsx` |
| 03 | 5 | Make member confirm for a flagged lead adds "They stay a sub-lead…" | ✓ VERIFIED | `STAYS_SUB_LEAD` appended when `user.can_assign` |
| 03 | 6 | `canAssignOthers` / `isSubLead` / `selectCanAssignOthers` truth table | ✓ VERIFIED | `selectors.ts` + `selectors.test.ts` |
| 03 | 7 | At 320px the sub-lead tag fits 96px column; table scrolls in wrapper | ? UNCERTAIN | Visual; routed to human |
| 03 | 8 | No new raw hex; AntD presets | ✓ VERIFIED | Diff grep: no new hex or `data-testid` in non-test UI code (existing `#999`, `#fafafa`, `#f0f0f0` are untouched lines) |
| 04 | 1 | Lead/sub-lead keep the full pickers on all three surfaces | ✓ VERIFIED | `canAssign ?` branches keep the original Selects |
| 04 | 2 | Member sidebar: list named Assignees, "(you)", or Unassigned; no combobox | ✓ VERIFIED | `Flex role="list" aria-label="Assignees"` |
| 04 | 3 | Member button Unassign me / Assign me; no Assign me when Take is offered | ✓ VERIFIED | `me && (amAssigned \|\| !takeSlot)`; `TicketPage` passes `takeSlot` only when open and unassigned |
| 04 | 4 | Ref-guarded, loading, aria-busy; one PATCH on double click | ✓ VERIFIED | `selfInFlight` ref + `selfBusy`; sidebar and bulk tests assert one request |
| 04 | 5 | `forbidden` → ASSIGNEES_FORBIDDEN, `/auth/me` refetch, sidebar invalidates ticket; global copy unchanged | ✓ VERIFIED | All three surfaces; `getErrorCode.ts` not in the diff |
| 04 | 6 | New ticket Assign to me checkbox; sends `[me.id]` or `[]`; modal stays open on forbidden | ✓ VERIFIED | `CreateTicketModal.tsx` submit and catch |
| 04 | 7 | Bulk Assign me / Unassign me per-ticket lists, disabled reasons, accessible names | ✓ VERIFIED | `BulkActions.tsx`; `TicketList` passes selected rows with assignees |
| 04 | 8 | One bulk request per click; success toasts; every bulk patch catches failures, keeps selection | ✓ VERIFIED | `send()` wraps status, priority, assignees and self changes; `onDone` only on success |
| 04 | 9 | At 320px sidebar/checkbox/bulk wrap, nothing scrolls sideways | ? UNCERTAIN | Visual; routed to human |
| 04 | 10 | Take, Watch, other fields unchanged; sidebar does not import features/TakeTicket | ✓ VERIFIED | Diff touches only the Assignees block; no TakeTicket import |
| 05 | 1 | ADR 0026 accepted, amends 0010, records D-13, D-10, D-11, D-12, D-05 | ✓ VERIFIED | File read; ADR 0010 body not in the diff |
| 05 | 2 | ADR 0026 indexed, docAnchor case present | ✓ VERIFIED | `docs/adr/README.md:34`, `docAnchor.cases.json:449` |
| 05 | 3 | ARCHITECTURE data model, rule 2 exception, rule 34, security model, Deviations | ✓ VERIFIED | Lines 45, 376, 408, 412, 489 |
| 05 | 4 | CLAUDE.md Roles, MCP, Tickets, authz invariant, migrations, key paths | ✓ VERIFIED | Diff read |
| 05 | 5 | Russian MCP guide: whoami, create/update rows, take_ticket note | ✓ VERIFIED | `_docs/MCP-SETUP.md` diff; no new heading |
| 05 | 6 | MIGRATIONS lists 0021, next 0022; CHANGELOG Phase 8 entry without names/secrets | ✓ VERIFIED | Diff read |

**Score:** 42/44 truths verified (0 present-but-behavior-unverified; 2 visual truths need a human). Roadmap SCs: 4/4.

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/alembic/versions/0021_sub_lead.py` | ✓ VERIFIED | plain `op.add_column`, downgrade `drop_column` |
| `api/src/services/authz.py` | ✓ VERIFIED | `can_assign_others`, `ensure_assignment_allowed`, `ASSIGN_OTHERS_DETAIL`; used by `ticket_service` and MCP whoami |
| `api/src/services/ticket_service.py` | ✓ VERIFIED | check first in create; first in update when `assignees` present |
| `api/src/services/user_service.py` | ✓ VERIFIED | `LEAD_ONLY_KEYS`, flag write in savepoint, INFO log with ids only |
| `api/src/schemas/auth.py`, `schemas/user.py` | ✓ VERIFIED | response field + optional non-nullable patch field |
| `api/src/mcp_server/tools/tickets.py`, `server.py` | ✓ VERIFIED | whoami fields; docstrings and instructions state the rule |
| `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts` | ✓ VERIFIED | regenerated independently, in sync |
| `ui/src/entities/User/model/selectors.ts` | ✓ VERIFIED | used by Sidebar, CreateTicketModal, BulkActions, UsersPage, Header, Settings |
| `ui/src/entities/User/ui/RoleTag/RoleTag.tsx` | ✓ VERIFIED | used in 3 places |
| `ui/src/features/UserAdminActions/UserAdminActions.tsx` | ✓ VERIFIED | sub-lead item wired to `usePatchUserMutation` |
| `ui/src/entities/Ticket/lib/assignees.ts` | ✓ VERIFIED | exported via `entities/Ticket`, used by 3 surfaces |
| `ui/src/features/EditTicket/TicketSidebar.tsx`, `features/CreateTicket/CreateTicketModal.tsx`, `widgets/BulkActions/BulkActions.tsx` | ✓ VERIFIED | member controls wired, data from cached ticket rows |
| `docs/adr/0026-sub-lead-can-assign-flag.md` | ✓ VERIFIED | accepted, indexed |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `ticket_service.create_ticket` / `update_ticket` | `authz.ensure_assignment_allowed` | direct call, before writes | WIRED |
| REST POST/PATCH/bulk, MCP create/update | `ticket_service` | adapters call `create_ticket` / `update_ticket` | WIRED |
| `user_service.update_profile` | `authz.require_lead` | `LEAD_ONLY_KEYS` gate before lookup | WIRED |
| MCP whoami | `authz.can_assign_others(me)` | import + call | WIRED |
| `models/user.py` | migration 0021 | same `server_default false()`; migration test passes | WIRED |
| `schemas/auth.py` | generated `UserResponse` | export + codegen reproduced | WIRED |
| Sidebar / CreateTicket / BulkActions | `selectCanAssignOthers` | `useSelector` | WIRED |
| `TicketList` | `BulkActions` | `tickets={…visibleSelected}` with assignees | WIRED |
| `UsersPage` | `isSubLead` | `RoleTag subLead={isSubLead(u)}` | WIRED |
| ADR README | ADR 0026; ADR 0026 → ADR 0010 | links | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| `selectCanAssignOthers` | `auth.user.can_assign`, `role`, `is_active` | `/auth/me` → `UserResponse.can_assign` → `users.can_assign` column | Yes | ✓ FLOWING |
| BulkActions member path | `tickets[].assignees` | `TicketList` rows from the tickets query | Yes | ✓ FLOWING |
| Sidebar member list | `ticket.assignees` | ticket query; invalidated on forbidden | Yes | ✓ FLOWING |
| whoami `can_assign_others` | `me` User row | `_actor(db)` from the token's user | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Server rule, flag write, sub-lead refusals, bulk, migration | `cd api && .venv/bin/python -m pytest -q src/tests/test_sub_lead.py src/tests/test_authz_matrix.py src/tests/test_migrations.py` | 310 passed in 72.9s | ✓ PASS |
| OpenAPI in sync | `python -m src.export_openapi <scratch>/openapi.json && diff -q` against `api/openapi.json` | identical | ✓ PASS |
| Generated client in sync | codegen with a scratch copy of `openapi-config.mjs` writing to the scratch dir, then diff | only the import-path line differs (scratch artifact) | ✓ PASS |
| UI gating and controls | `npm --prefix ui test -- BulkActions TicketSidebar CreateTicketModal UserAdminActions selectors RoleTag UsersPage Header` | 9 files, 221 tests passed | ✓ PASS |

### Probe Execution

Not applicable: no probes are declared in the phase plans or summaries.

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|-------------|-------------|--------|----------|
| ROLE-SUB-01 | 08-01, 08-02 | ✓ SATISFIED | column, migration, UserResponse, whoami |
| ROLE-SUB-02 | 08-02, 08-03 | ✓ SATISFIED (bookkeeping lag) | REST lead-only write incl. own row, Users row action, role changes lead-only, sub-lead refusals. REQUIREMENTS.md still shows `[ ]` and "Pending": 08-02 deferred it to 08-03, and 08-03 marked only ROLE-SUB-05. The orchestrator should tick it |
| ROLE-SUB-03 | 08-01, 08-02 | ✓ SATISFIED | single check in `ticket_service`, five surfaces |
| ROLE-SUB-04 | 08-02 | ✓ SATISFIED | bulk all-or-nothing test |
| ROLE-SUB-05 | 08-03, 08-04 | ✓ SATISFIED | UI gating and copy; 320px visuals to a human |
| ROLE-SUB-06 | 08-02, 08-05 | ✓ SATISFIED | OpenAPI/codegen, docs, ADR 0026 |

No orphaned requirements: all six ROLE-SUB IDs mapped to Phase 8 are claimed by plans.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (phase diff) | — | No TBD/FIXME/XXX/TODO markers added (matches were the `TODO` ticket status) | — | none |
| `api/src/cli.py` | `_seed` | An existing dev DB whose `admin` is a member stays a member, so `seed` would 403 on its demo tickets that assign others | ℹ️ Info | dev-only; documented in the docstring ("An admin that already exists is left as it is") |
| `api/src/tests/test_authz_matrix.py` | 745 | The bulk all-or-nothing test asserts assignees only, not events or notifications | ℹ️ Info | covered by the single end-of-loop commit and `get_db` closing without commit; the REST patch tracer asserts events and notifications |
| `.planning/REQUIREMENTS.md` | 176, 341 | ROLE-SUB-02 still Pending although implemented | ⚠️ Warning | bookkeeping only |
| `.planning/ROADMAP.md` | Phase 8 | Goal is not in the canonical user-story form while the phase is `mode: mvp` | ℹ️ Info | `user-story.validate` fails on wording; the meaning is clear and verified |

### Human Verification Required

1. **Bulk bar at 320px (plain member).** Select two tickets, one you are on and one you are not. Expected: Assign me / Unassign me sit between Set priority… and Delete and wrap cleanly; disabled-button tooltips show; no horizontal page scroll.
2. **Role tag at 320px.** As a sub-lead, check the header account menu and Settings → Profile; as the lead, the Users page role column. Expected: one outlined purple `sub-lead` tag on one line; the tooltip only on the Users page; the table scrolls inside its wrapper.
3. **Member ticket sidebar at 320px.** Expected: tags wrap with 4px gaps, a long name ellipsizes, the button is full width and 32px.
4. **Real users' flags after deploy.** The lead sets Make sub-lead for the two intended members. Expected: only they read `sub-lead`; their whoami shows `me.can_assign_others: true`, and a plain member's shows false.
5. **End-to-end flow (MVP walk-through).** Lead flags a member → that sub-lead assigns someone else in the sidebar (saves) → a plain member's MCP `update_ticket` changing someone else fails with `(code: forbidden)`, and the ticket is unchanged.

### Gaps Summary

No gaps. Every roadmap success criterion and every code-checkable plan truth holds in the code. A plain member is refused on all five assignment surfaces through the one service check, which runs first on create and, on update, after the ticket is loaded and before any write. Self-assign, self-unassign, equal sets and non-assignee edits pass. `can_assign` is writable only by an active lead, including on the caller's own row, and role changes stay lead-only. Migration 0021 is a plain `add_column`. The OpenAPI schema and the generated client match a fresh regeneration. The UI gates on one selector, and ADR 0026 plus the docs describe the rule. What is left needs a human: 320px visual checks, setting the real users' flags after deploy, and one end-to-end walk-through. Two bookkeeping items: ROLE-SUB-02 is still unticked in REQUIREMENTS.md, and the MVP goal does not use the canonical user-story wording.

---

_Verified: 2026-11-12T13:20:00Z_
_Verifier: Claude (gsd-verifier)_
