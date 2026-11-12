# Phase 8: Sub-lead Ticket Assignment - Research

**Researched:** 2026-11-12
**Domain:** In-repo authorization (FastAPI + SQLAlchemy services, MCP tools, React/AntD UI); no new libraries
**Confidence:** HIGH (every claim below was read in the repo this session; the test-impact list comes from running the real suite with a probe of the rule)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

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

### Claude's Discretion ("Open for the planner")

- The exact UI control (toggle vs modal field) and its Russian/English label ("Can assign tickets" / «Может назначать тикеты»).
- Whether the existing team guide / MCP docs tell members to assign each other (would need a wording change).

### Deferred Ideas (OUT OF SCOPE)

From the CONTEXT "Phase Boundary": a third role; sub-leads changing accounts, roles, the flag itself, the roadmap, the ТЗ, meetings or team settings; changing real users' flags (the lead does it after deploy); notifying anyone.
</user_constraints>

<phase_requirements>
## Phase Requirements (proposed IDs; none exist yet)

`REQUIREMENTS.md` has `ROLE-01..03` under "Accounts & Roles" [VERIFIED: .planning/REQUIREMENTS.md:37-42]. Proposed new IDs, to be added under a "Sub-leads (Phase 8)" heading and to the Traceability table (v1 total becomes 96, Phase 8: 6):

| ID | Description | Research Support |
|----|-------------|------------------|
| ROLE-SUB-01 | `users.can_assign` (BOOLEAN NOT NULL, default false) exists, added by migration `0021` with a plain `op.add_column`; it is returned on every user answer (`UserResponse`: `/auth/me`, `GET /users`, `PATCH /users/{id}`) and as `me.can_assign` in MCP `whoami`. | Migration and schema sections; `test_migrations.py` HEAD pitfall |
| ROLE-SUB-02 | Only an active lead sets or clears `can_assign`, through `PATCH /users/{id}` (`require_lead` before the lookup, also on the lead's own row) and the Users page; there is no MCP or CLI path. A member or sub-lead gets 403 `forbidden`, on their own row too. Role changes stay lead-only for sub-leads on REST, MCP `set_user_role` and the CLI. | `user_service.update_profile` gate; authz matrix |
| ROLE-SUB-03 | One rule in `ticket_service` through `authz.ensure_assignment_allowed`: a plain member may add or remove only themselves; a lead, an active `can_assign` member and `SYSTEM` may change anyone; an equal set is never refused; a refusal is 403 `forbidden` with nothing written. It covers REST `POST /tickets`, `PATCH /tickets/{ref}`, `PATCH /tickets/bulk` and MCP `create_ticket` / `update_ticket`; `take_ticket` and every system caller are unchanged. | Call-path inventory; insertion points |
| ROLE-SUB-04 | `PATCH /tickets/bulk` stays all-or-nothing: one refused item refuses the whole request and nothing is written. | Bulk semantics |
| ROLE-SUB-05 | The UI shows the assignee picker for others only to leads and sub-leads (ticket sidebar, New ticket, bulk actions); a plain member can add or remove only themselves (and Take); the Users page lets the lead turn the flag on and off and shows who is a sub-lead; a 403 on an assignment shows assignment-specific copy. | UI section |
| ROLE-SUB-06 | OpenAPI and the generated client are refreshed; `CLAUDE.md`, `docs/ARCHITECTURE.md` (data model, rule 34, security model), ADR 0026 (amends ADR 0010), the MCP tool docstrings and `_docs/MCP-SETUP.md` describe the rule. ROLE-01's "member: does everything ticket-related" is amended. | Docs section |
</phase_requirements>

## Summary

Today nothing restricts assignment. The REST adapters only run `_validate_assignees` (users exist, active, not the system user) [VERIFIED: api/src/api/v1/tickets.py:39-53], MCP resolves usernames to active ids [VERIFIED: api/src/mcp_server/tools/tickets.py:117-141], and `ticket_service.create_ticket` / `update_ticket` have no authz [VERIFIED: api/src/services/ticket_service.py:145-227, 326-409]. Both service functions already receive the acting person: `create_ticket(actor: User, …)` and `update_ticket(actor: Actor, …)` where `Actor = User | SystemActor` [VERIFIED: api/src/services/authz.py:22]. So the whole rule fits in two calls inside `ticket_service`, plus two small helpers in `authz.py`.

Every non-human or non-REST/MCP caller of the two service functions was read: cycle carry-over/plan/auto-add only patch `cycle_id`, `take_ticket` sets `[actor.id]` on an unowned ticket (self-only, passes), GitHub only patches `status`, the ТЗ importer only patches `tz_refs`, the roadmap importer creates with `assignees=[]`. **The only production caller the rule breaks is the dev-only CLI `seed`**: it creates the demo `admin` as a default `member` and files tickets assigned to `claude` and `qa` [VERIFIED: api/src/cli.py:707-724, 742-811], which also breaks `test_cli.py::test_github_reconcile_without_a_token_recomputes_and_prints_the_counts` (it runs `seed`). Fix: create the seed `admin` with `role="lead"`.

The cost is in the tests: the conftest users `alice`, `bob`, `carol` and `member` are all plain members [VERIFIED: api/src/tests/conftest.py:289-365], and many existing tests have one member assign another. A probe run of the full backend suite with the D-01 rule simulated (no repo edit) breaks **43 tests in 18 files** (29 failures, 14 fixture errors), all passing without the probe; add `test_cli.py`'s seed test (+1) and the 16 `HEAD` asserts in `test_migrations.py` from 0021 (see "Test impact"). On the UI side 2-3 `TicketSidebar.test.tsx` cases pick another user as a `member`. The cheapest fix is a `can_assign` keyword on `_mk_user` and making the actors in those tests sub-leads or leads, not loosening the rule.

**Primary recommendation:** add `can_assign_others(actor)` and `ensure_assignment_allowed(actor, before, after)` to `authz.py`; call it as the first statement of `ticket_service.create_ticket` (before = empty) and the first statement of `update_ticket` when `"assignees" in patch` (before = `ticket.assignees` ids); add `"can_assign"` to the lead-only key tuple in `user_service.update_profile`; ship migration `0021_sub_lead` and repoint `HEAD` in `test_migrations.py`; then fix the probe-listed tests with a `can_assign` fixture.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| The assignment rule | API / Backend (`authz.py` helper, called in `ticket_service`) | — | MCP bypasses FastAPI deps; CLAUDE.md "Authorization lives in services" |
| Storing the flag | Database (`users.can_assign`, migration 0021) | — | Per-user, read from the DB on every request like `role` |
| Setting the flag | API / Backend (`user_service.update_profile`, `require_lead` first) | Browser (Users page control) | Lead-only even on self (D-06a) |
| Exposing the flag | API (`UserResponse`, MCP `whoami`) | Browser (`selectCanAssignOthers`) | UI gating is cosmetic; the server is the authority |
| Picker gating | Browser / Client (TicketSidebar, CreateTicketModal, BulkActions) | — | Hides what the server would refuse |

## Call-path inventory (question 1)

Every caller of `ticket_service.create_ticket` / `update_ticket` outside the tests [VERIFIED: grep `create_ticket(\|update_ticket(` over `api/src`, each site then read]:

| # | Caller | File:line | Actor | Assignee change? | Effect of the new rule |
|---|--------|-----------|-------|------------------|------------------------|
| 1 | REST `POST /tickets` | `api/src/api/v1/tickets.py:173-198` | `current_user` (User) | `data.assignees` | **Enforced.** Member with others → 403 |
| 2 | REST `PATCH /tickets/bulk` | `api/src/api/v1/tickets.py:202-223` | `current_user` | per item `patch["assignees"]` | **Enforced per item**, all-or-nothing (see Bulk) |
| 3 | REST `PATCH /tickets/{ref}` | `api/src/api/v1/tickets.py:245-275` | `current_user` | `patch["assignees"]` | **Enforced** |
| 4 | MCP `create_ticket` | `api/src/mcp_server/tools/tickets.py:485-546` (service call L524) | `me = await _actor(db)` (User) | usernames → ids, `"me"` = caller | **Enforced** |
| 5 | MCP `update_ticket` | `api/src/mcp_server/tools/tickets.py:551-628` (service call L610) | `me` | `raw["assignees"]` (L593-594) | **Enforced** |
| 6 | `cycle_service.take_ticket` (REST take, MCP `take_ticket`) | `api/src/services/cycle_service.py:658-685` (L681 `patch={"assignees": [actor.id]}`) | User | only on an unowned ticket (L676-680 refuse otherwise) | Passes: before `{}` → after `{actor}`; diff minus actor = ∅ |
| 7 | `cycle_service.add_ticket` (plan, carry-over, auto-add) | `api/src/services/cycle_service.py:159-166` | lead, `SYSTEM` or the editing user | no (`patch={"cycle_id": …}`) | Unaffected (check runs only when `"assignees" in patch`) |
| 8 | `cycle_service.remove_ticket` | `api/src/services/cycle_service.py:183-185` | lead | no (`cycle_id: None`) | Unaffected |
| 9 | `github_service` move | `api/src/services/github_service.py:1598-1600` | the mapped teammate or the `github` system **User** | no (`patch={"status": target}`) | Unaffected. Note the actor can be a plain member or the system user, so the check must never run without `"assignees"` in the patch |
| 10 | ТЗ importer | `api/src/services/tz_service.py:698-704` | the lead | no (`patch={"tz_refs": …}`, `notify=False`) | Unaffected |
| 11 | Roadmap importer | `api/src/services/roadmap_service.py:1265-1278` | `reporter` (the importing lead) | `assignees=[]` | Passes (empty after) |
| 12 | CLI `seed` (dev only) | `api/src/cli.py:798-811` | `admin`, created at L707-724 with **no role, so `member`** (model default `"member"`, `api/src/models/user.py:35-37`) | `[claude.id]`, `[admin.id, qa.id]`, `[qa.id]` | **BREAKS** (first ticket assigns `claude`). Fix: create `admin` with `role="lead"` in `_seed` |
| 13 | Worker | no direct call; reaches tickets only through rows 7 and 9 | `SYSTEM` / GitHub actor | no | Unaffected |

There is no other `assignees=` writer: `_set_assignees` is private to `ticket_service` [VERIFIED: api/src/services/ticket_service.py:74-94, called only at L404].

## Service signatures and where the check goes (question 2)

- `create_ticket(db, *, actor: User, title, body_md, area, status, priority, type, assignees: list[int], labels, due_date, phase_id=None, tz_refs=None) -> Ticket` [VERIFIED: api/src/services/ticket_service.py:145-160]. `actor` is a `User` object (never an id, never SYSTEM: `reporter_id=actor.id` at L173). The existing "before any write" block is L161-164 (`check_labels`, `_check_phase_exists`, `_resolve_tz_refs`, with the comment "Before the insert, so a refused list writes no ticket and takes no id (D-10)"). **Put `ensure_assignment_allowed(actor, (), assignees)` as the first statement (before L161)**, so a refused create takes no ticket id from `_next_ticket_id` (L166).
- `update_ticket(db, *, actor: Actor, ticket: Ticket, patch: dict, cycle_reason=None, event_extra=None, notify=True) -> Ticket` [VERIFIED: api/src/services/ticket_service.py:326-335]. It receives an already-loaded `Ticket`, never a ref; `actor` is `User | SystemActor`, and `actor_id = None if isinstance(actor, SystemActor) else actor.id` (L370). The pre-write block is L362-369; `ensure_current` (a possible write) runs at L376-379. **Put the check first, before L362**:
  ```python
  if "assignees" in patch:  # D-01, before any write (and before ensure_current)
      ensure_assignment_allowed(
          actor, [a.id for a in (ticket.assignees or [])], patch["assignees"] or []
      )
  ```
  Use the same before-set the existing diff uses (`current_ids = sorted(a.id for a in (ticket.assignees or []))`, L402; the relationship is `lazy="selectin"`, `api/src/models/ticket.py:51-55`, and is refreshed after each write at L429, so a bulk item that repeats a ticket sees the new list).
- **"Before existence" does not apply literally to updates.** No ticket write resolves the ref inside `ticket_service`: REST resolves it in the adapter (`get_ticket_by_ref`, `tickets.py:255`), MCP in `_get_ticket` (`tools/tickets.py:579`), bulk with `db.get` (`tickets.py:211`, a missing id is skipped into `not_found`, never 404). The rule needs the ticket's current assignees, so it cannot run before the lookup. The precedent for a row-dependent check is ownership: `comment_service.edit_comment` and `docs_service.edit_comment` / `delete_comment` load the row (404) and then refuse (403) [VERIFIED: api/src/services/docs_service.py:1748-1766]. Tickets are visible to every member, so 404-before-403 leaks nothing. The only service that resolves a ticket ref itself is `cycle_service.take_ticket` (L673), which is self-only. `require_lead`-first ordering in `roadmap_service` / `tz_service` / `meeting_service` is for lead-only operations whose outcome does not depend on the row; it is the wrong model here. Record this in the ADR and in the authz invariant text.
- Error ordering that results (document it, do not fight it): REST create/patch: 422 schema → (patch) 404 ticket → 400 `Invalid or inactive assignees` from `_validate_assignees` (adapter, before the service) → 403 `forbidden` → other service 422s. MCP: unknown username is a plain `ToolError` (L139) before the 403. A member can already read `GET /users`, so learning that an id is inactive leaks nothing.

`authz.py` today [VERIFIED: api/src/services/authz.py:13-34]:

```python
class SystemActor:
    """The CLI operator (shell access). Passes every role check."""
SYSTEM = SystemActor()
Actor = User | SystemActor

def is_lead(user: User | None) -> bool:
    return bool(user is not None and user.is_active and user.role == "lead")

def require_lead(actor: Actor) -> None:
    if isinstance(actor, SystemActor):
        return
    if is_lead(actor):
        return
    raise ForbiddenError()
```

`ForbiddenError` is 403, code `forbidden`, default detail "Only a lead can do that." and takes `(code, detail)` positionally [VERIFIED: api/src/core/errors.py:107-119, 132-135]. Give the assignment refusal its own detail (it reaches MCP clients verbatim as `"<detail> (code: forbidden)"`, `api/src/mcp_server/server.py:52-64`): e.g. `ForbiddenError("forbidden", "Only a lead or a sub-lead can assign or unassign other people. You can add or remove only yourself.")`.

## Bulk semantics (question 3)

[VERIFIED: api/src/api/v1/tickets.py:202-223; api/src/core/db.py:71-73]

- One request, one session, one transaction (`get_db` yields a `SessionLocal()` session; the engine runs BEGIN IMMEDIATE). The loop calls `update_ticket` per item and commits once at L222.
- There are no savepoints. Any `AppError` (or the adapter's `HTTPException(400)`) raised mid-loop propagates; `commit()` never runs and the session closes, so every earlier item's flushed writes roll back. **Today it is already all-or-nothing for errors**, so D-05 needs no code change: a `ForbiddenError` on item k of n answers 403 and writes nothing.
- Not errors: a missing id is skipped into `not_found`, and an item with no fields is skipped.
- Bulk never adds `wip_warnings`.
- UI consequence: `BulkActions.patchAll` has no `try/catch` around `.unwrap()` [VERIFIED: ui/src/widgets/BulkActions/BulkActions.tsx:27-31], so a 403 is an unhandled rejection today. Add an error toast and hide the bulk assignee Select from plain members.

## Users: PATCH path, schemas, MCP (question 4)

- **REST** `PATCH /users/{id}` [VERIFIED: api/src/api/v1/users.py:158-198]: `changes = data.model_dump(exclude_unset=True)` passes straight to `user_service.update_profile`. No adapter edit is needed for a new field. Rate-limited by `PROFILE_PATCH_RATE_LIMIT`. Roles are a separate route, `PATCH /users/{id}/role` → `user_service.set_role` (`require_lead` first) [VERIFIED: users.py:201-213; user_service.py:461-482].
- **Service gate** [VERIFIED: api/src/services/user_service.py:64, 546-552]:
  ```python
  GITHUB_IDENTITY_KEYS = ("github_login", "send_invite")
  ...
  if actor.id != user_id or any(key in changes for key in GITHUB_IDENTITY_KEYS):
      require_lead(actor)
  target = await db.get(User, user_id)
  if target is None:
      raise NotFoundError("not_found", "User not found.")
  _refuse_system(target)
  ```
  Add `"can_assign"` to a lead-only tuple (rename to `LEAD_ONLY_KEYS = ("github_login", "send_invite", "can_assign")` or add a second tuple). **This is the privilege-escalation guard:** without it a member could `PATCH /users/{own id} {"can_assign": true}`, because self-edits skip `require_lead`. Write it inside the existing savepoint next to the timezone write (L604-606): `if "can_assign" in changes: target.can_assign = changes["can_assign"]`, plus an INFO audit line with ids only, as the zone change does (L612-613). `_refuse_system` already gives 409 `system_user` for the GitHub account.
- **Request schema** `UserPatchRequest` [VERIFIED: api/src/schemas/user.py:59-85], `model_config = {"extra": "forbid"}`. Add `can_assign: bool = Field(default=None)` (the non-nullable optional style `TicketPatch` uses, `api/src/schemas/ticket.py:125-138`: an explicit `null` is 422, absent means unchanged). Comment: "Lead only, even on your own account (Phase 8 D-06a)". Do not add it to `UserCreateRequest` (out of scope; a new account starts false).
- **Response schema** `UserResponse` is in `api/src/schemas/auth.py:32-66` (not `schemas/user.py`); `UserPatchResponse(UserResponse)` inherits it (`schemas/user.py:53`). `_derived` copies every model field by `getattr` from the ORM row except `_NOT_COPIED` (L91-95), so `can_assign: bool = False` needs no validator change. `/auth/me` and `LoginResponse` use `self_view` (L107-114), which inherits the field. Team-visible (like `role`), not in the contact set.
- **MCP** `whoami` [VERIFIED: api/src/mcp_server/tools/tickets.py:153-187]: `"me": {**_user(me), "timezone": …}`. Add `"role": me.role` and `"can_assign": can_assign_others(me)` (the effective value, true for leads too, so an AI client knows whether it may assign others) to `me` only, and say so in the docstring. `test_timezone_surfaces.py:188` pins every teammate object to exactly `{"id", "username", "name"}`, so do not add the field to `teammates`. `set_user_role` / `set_user_active` already call `require_lead(me)` before the lookup [VERIFIED: api/src/mcp_server/tools/users.py:31-60]; no change, just a matrix case for a sub-lead. No new MCP tool (the cap is 37/37).
- **CLI** `set-role` passes `SYSTEM` (`api/src/cli.py:252-273`); no CLI flag command is in scope.

## Migration conventions (question 5)

- 0020's users columns are plain `op.add_column` with a server default, and plain `op.drop_column` on downgrade [VERIFIED: api/alembic/versions/0020_calendar.py:72-73, 81-87, 245-255]:
  ```python
  revision: str = "0020"
  down_revision: str | None = "0019"
  ...
  def _meeting_prefs_up() -> None:
      # users is not an FTS table: plain in-place ADD COLUMN (the 0017 telegram_notify form).
      for column in _MEETING_PREFS:
          op.add_column(
              "users", sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.true())
          )
  ```
  New file `api/alembic/versions/0021_sub_lead.py`: `revision = "0021"`, `down_revision = "0020"`, `op.add_column("users", sa.Column("can_assign", sa.Boolean(), nullable=False, server_default=sa.false()))`, downgrade `op.drop_column("users", "can_assign")`. The slug matters (see the pitfall on `_load_migration`): pick one no other file ends with, e.g. `sub_lead`.
- Model convention [VERIFIED: api/src/models/user.py:39-41]: `must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())`. Use the same for `can_assign`; `false` is already imported (L12). Update the "Must match migrations …" comment (L94) to add 0021.
- Deploy safety: the previous release's code inserts users without the column; the server default covers it, so the migration works with the old code (`_docs/MIGRATIONS.md` rule in CLAUDE.md).
- **`test_migrations.py` will fail unless edited.** `HEAD = _CAL.revision` (`api/src/tests/test_migrations.py:39-47`), and 16 tests assert `_version(db) == HEAD` after `upgrade head` (L175, 280, 346, 420, 501, 576, 656, 904, 1000, 1248, 1565, 2072, 2091, 2178, 2330, 2446). After 0021, `upgrade head` lands on `0021`. Fix: load the new file by slug (`_SUB = _load_migration("sub_lead", "sub_lead_migration")`), set `HEAD = _SUB.revision`, and keep the calendar tests on `_CAL` (they upgrade to `HEAD` from `CAL_PREV`; upgrading to 0021 still includes 0020, so they keep passing; optionally pin them to `CAL_REV = _CAL.revision` like the flow/ТЗ/roadmap pins, L50-61). Add `test_sub_lead_migration_adds_and_drops_can_assign` modelled on `test_calendar_migration_adds_and_drops_the_meeting_prefs` (L2186-2214: PRAGMA `table_info(users)` row is `("BOOLEAN", 1)` with default `0`/`false`, the existing row reads 0, the downgrade drops only the column, `tickets_fts` still matches).
- `test_check_and_single_head` (L2020-2025) runs `alembic check` and requires one head: the model's `server_default=false()` must match the migration's `sa.false()`.
- `test_migration_guard.py` refuses batch mode on FTS tables only; `users` is fine.

## Tests (question 6)

### Authz matrix structure [VERIFIED: api/src/tests/test_authz_matrix.py]

- Case tables: `LEAD_ONLY_REST` `(method, path, body)` with `{other}` (L23-87); `LEAD_ONLY_REST_BY_ID` (L91-131); `LEAD_ONLY_MCP` `(tool, args)` with `{other}` (L174-182). Parametrized tests: `test_member_is_forbidden_on_rest` (403 + `code == "forbidden"`), `test_lead_is_allowed_on_rest` (`< 400`), `test_missing_user_is_404_for_a_lead_and_403_for_a_member` (auto-applies to any `{other}` path), `test_member_is_forbidden_on_mcp` (`pytest.raises(Exception, match=re.escape("(code: forbidden)"))` around `m.mcp.call_tool`), `test_lead_is_allowed_on_mcp`.
- Fixtures: `member_auth`, `lead_auth`, `lead`, `member` from conftest; `other` = `mk_user("other", "Other")` (L198-200); `as_user(user)` monkeypatches `src.mcp_server.auth._token_user_id` (L203-210).
- conftest `_mk_user(username, name="U", password=…, *, role="member", must_change_password=False)` [VERIFIED: api/src/tests/conftest.py:289-309]. Add `can_assign: bool = False`, then a `sub_lead` fixture (`_mk_user("sublead", "Sub Lead", can_assign=True)`) and `sub_lead_auth`.
- Add to the matrix: (a) `("PATCH", "/api/v1/users/{other}", {"can_assign": True})` in `LEAD_ONLY_REST` (also gets the missing-user 404/403 case for free); (b) a member and a sub-lead PATCHing their **own** `{"can_assign": true}` → 403, the flag unchanged; (c) a sub-lead on `PATCH /users/{id}/role`, MCP `set_user_role` and `PATCH /users/{other}` `{"can_assign": …}` → 403, on self too; (d) a new parametrized assignment table over the five surfaces × {member, sub_lead, lead} × {assign other, unassign other, self-assign, self-unassign with another assignee present, equal set, non-assignee edit on a ticket with other assignees}; (e) SYSTEM via a direct `ticket_service.update_ticket(actor=SYSTEM, …)` call; (f) bulk: a member's batch where only the last item assigns another → 403, the earlier items unchanged; (g) a deactivated sub-lead (flag on, `is_active=False`) is refused by `can_assign_others` (unit test on `authz.py`, since a deactivated user cannot authenticate).

### Test impact: existing tests the rule breaks

**Method (measured, not grepped):** an out-of-repo pytest plugin (in the session scratchpad, loaded with `-p`) wrapped `ticket_service._set_assignees` and `_next_ticket_id` to raise `ForbiddenError` exactly when D-01 would refuse (actor not SYSTEM and not an active lead; `(before ^ after) - {actor.id}` non-empty; no `can_assign` yet, so every non-lead counts as a plain member). Full backend suite minus `test_migrations.py` / `test_migration_guard.py`: **29 failed, 14 errors, 5,364 passed** (8 min 16 s). The same 43 tests run without the plugin: **43 passed**, so all 43 are caused by the rule alone [VERIFIED: probe run this session].

| File | Tests broken | How (setup vs behaviour under test) |
|------|-------------:|-------------------------------------|
| `test_github_review_requested.py` | 10 (errors) | fixture `two_tickets` → helper `_ticket(reporter, assignees=…)` (L92-) creates via the service with a member reporter |
| `test_github_scenarios.py` | 4 errors + 1 failure | same kind of setup helper; `test_the_sandbox_sequence_ends_the_same_in_any_order_and_on_replay` |
| `test_wip_warnings.py` | 4 | member assigns/drops a co-assignee (REST and MCP `update_ticket`) |
| `test_mentions.py` | 4 | member assigns another to test notification reasons |
| `test_ticket_tz.py` | 3 | create/patch with another assignee to test the bell audience |
| `test_phase2.py` | 3 | `test_dashboard_lists_my_open`, `test_notification_fanout_to_assignee_not_actor`, `test_watcher_gets_change_notifications` |
| `test_mcp.py` | 2 | `test_create_ticket_attributed_and_assigned_by_username` (`assignees=["bob","me"]` as alice), `test_my_work_board_and_list_filters` |
| `test_my_work.py` | 2 | setup assigns another member |
| `test_wip.py` | 2 | two-assignee setup |
| `test_github_identity.py`, `test_notification_reminder.py`, `test_reports_draft.py`, `test_reports_github_facts.py`, `test_team_status.py`, `test_team_stuck.py`, `test_ticket_keys.py`, `test_ticket_phase.py` | 1 each (8) | setup assigns another member |
| **Total** | **43 tests in 18 files** | |

Not caught by the probe (subprocess or migration, see Pitfalls 11-12): `test_cli.py::test_github_reconcile_without_a_token_recomputes_and_prints_the_counts` (runs `seed` in a subprocess, **+1**, fixed by the seed change), and the 16 `== HEAD` asserts in `test_migrations.py` (caused by 0021, not the rule).

**Fix pattern (keeps each test's intent):** add `can_assign: bool = False` to conftest `_mk_user`; in each broken test make the *acting* user a sub-lead (`await mk_user("alice", "Alice", can_assign=True)`, or a `sub_lead` fixture) or a lead, or let the setup helper create the ticket as a lead. Do not default `alice`/`bob` to `can_assign=True` in conftest: that would hide plain-member behaviour in every other test. Tests whose point is "notify the assignee, not the actor" (e.g. `test_notification_fanout_to_assignee_not_actor`) keep their meaning with a sub-lead actor. Budget one plan (or one task per ~5 files) for this; it is mechanical.

## UI (question 7)

- **Gating today:** one selector, `selectIsLead` [VERIFIED: ui/src/entities/User/model/selectors.ts:9-11]:
  ```ts
  // The only place the UI compares role names (UI-SPEC §1). Everything else asks these two.
  export const isLeadUser = (u: Pick<User, 'role'>) => u.role === 'lead'
  export const selectIsLead = (s: RootState) => !!s.auth.user && isLeadUser(s.auth.user)
  ```
  `User` is the generated `UserResponse` (`ui/src/entities/User/model/types.ts`), so `can_assign` appears after codegen. Add `selectCanAssignOthers = (s) => !!s.auth.user && (isLeadUser(s.auth.user) || !!s.auth.user.can_assign)` here and export it through `entities/User/index.ts`.
- **The three assignee writers** [VERIFIED: grep `assignees:` in `ui/src`, excluding types/tests/generated]:
  1. `features/EditTicket/TicketSidebar.tsx:329-342` (multi Select, `allowClear`, `options={users.map(...)}`, `onChange={setAssignees}` → `updatePatch({assignees})` at L256-258; errors mapped by `errorMessage(getErrorCode(e))` at L240-252).
  2. `features/CreateTicket/CreateTicketModal.tsx:120-128` (Form Select, sent at L82).
  3. `widgets/BulkActions/BulkActions.tsx:73-82` (replaces every selected ticket's whole list).
- **`08-UI-SPEC.md` (written alongside this research) is the UI contract and wins over this section.** It picks, for a plain member, an **Assign to me** checkbox on New ticket and **Assign me** / **Unassign me** buttons in the sidebar and the bulk bar; leads and sub-leads keep today's Selects; a `sub-lead` tag replaces `member` in `RoleTag`; the Users row items **Make sub-lead** / **Remove sub-lead** with a confirm; and the 403 copy "Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself." The notes below stay useful for the implementation and the tests.
- **Alternative considered (not the UI-SPEC's pick):** for a plain member, render the same Select with `options` where every user other than `me` has `disabled: true`, and `allowClear` only when the list is empty or only `me`. In the installed `@rc-component/select` 1.6.15 (antd 6.3.6), a selected tag whose option is disabled has no close button (`closable = !disabled && !itemDisabled`) and Backspace skips disabled tags, **but the clear button sends `[]` and would drop the disabled ones too** [VERIFIED: ui/node_modules/@rc-component/select/es/SelectInput/Content/MultipleContent.js:103-109; es/BaseSelect/index.js:247-261, 415-421]. So the member can add or remove only themselves, and the others render as fixed tags. CreateTicketModal: same options (only `me` enabled). BulkActions: hide the assignee Select unless `selectCanAssignOthers` (a bulk "set to [me]" would remove other people and be refused). Take (`features/TakeTicket/TakeButton.tsx`) is unchanged.
- **Bulk Assign me / Unassign me (UI-SPEC) needs each ticket's current list.** `PATCH /tickets/bulk` replaces every item's whole `assignees` list, and `BulkActions` receives only `ticketIds` today (`Props { ticketIds, onClear, onDone }`, L13-17). Sending `[me]` would remove the other people and get the whole batch refused with 403. The bar must send `current ∪ {me}` / `current − {me}` per ticket, so it needs the selected rows' assignees (pass the rows from `widgets/TicketList`, which renders it) and should skip tickets where nothing changes.
- **Error copy:** `errorMessage('forbidden')` is "Only a lead can do that." [VERIFIED: ui/src/shared/api/getErrorCode.ts:29]. That is wrong for a refused assignment, and the UI never shows the server's raw `detail`. Map a 403 from an assignee write to its own line in the three writers, e.g. "Only a lead or a sub-lead can assign other people."
- **Users page control:** `features/UserAdminActions/UserAdminActions.tsx` builds Dropdown items (`roleItem`, `zoneItem`, …) and branches on `!user.is_active` / `isSelf` / others (L228-279 in the file; `confirmRole` at L153-188 uses `modal.confirm` and `setUserRole(...).unwrap()`). The UI-SPEC's row action sits on active **non-lead, non-self** rows, labelled **Make sub-lead** / **Remove sub-lead** with a confirm; it calls the generated `usePatchUserMutation` (exported from `entities/User/index.ts:53`) with `{ userId, userPatchRequest: { can_assign: !user.can_assign } }`, a success toast, mapped errors. `patchUser` already invalidates `users`, `auth`, `team` and more [VERIFIED: ui/src/entities/User/api/cacheTags.ts:11-27]. Show the state on the row: `pages/UsersPage/UsersPage.tsx:252-255` renders `<RoleTag isLead={isLeadUser(u)} />`; add a "sub-lead" tag beside it when `can_assign && !isLead`.
- **UI tests to add/update:** `UserAdminActions.test.tsx` menu-content tests pin exact item lists (L156-167 active teammate; L185-193 own row), so they change when the item is added; the role-change test at L247-255 is the model for a toggle test. Picker gating: `ResyncGitHub.test.tsx` `makeStore(role)` (L65-96) seeds `auth.user`; extend with `can_assign`. **Existing UI tests that pick another user as a `member`** and will break once the picker is gated: in `features/EditTicket/TicketSidebar.test.tsx`, the WIP test "adding Bob over his limit names him in the third person" (L385, user `role: 'member'` from `renderSidebar` L112-133) and the quick-second-pick suite (L430+, `setUser({ role: 'member' })` at L441-451; "a second assignee picked while the first PATCH runs…" L520 picks Alice then Bob). Give those test users `can_assign: true` (or `role: 'lead'`). `CreateTicketModal.test.tsx` never touches assignees; there is no BulkActions test.
- `ui_phase: true` in `.planning/config.json`: the picker change is user-visible, so a short UI-SPEC (or a UI section in the plan) is expected by the workflow.

## Docs (question 8)

| File | Today | Change |
|------|-------|--------|
| `CLAUDE.md:24` | "**Roles:** exactly `lead` and `member` … Members do everything else." | Add the sub-lead flag: members assign/unassign only themselves; a lead or a `can_assign` member assigns others; only a lead sets the flag |
| `CLAUDE.md:80` | "Authorization lives in services: `require_lead(actor)` … checked before existence." | Add `ensure_assignment_allowed` in `ticket_service`; note the row-dependent exception (ticket loaded first, like comment ownership) |
| `CLAUDE.md` migrations invariant | "Migrations `0001..0020` exist … Next revision is `0021_<slug>.py`." | 0021 listed, next is `0022` |
| `docs/ARCHITECTURE.md:45` (`users` row), `:376` (rule 2), new rule 34 after `:407`, `:411` (Security model Roles), flow 8 (`:158`, take) | Roles "exactly lead and member" | Column, rule 34 "Assignment of others is lead or sub-lead only, in `ticket_service`", security model line |
| `docs/adr/` | ADR 0010 "Two fixed roles, no permission catalog", "Revisit when: a third role is needed…" | **New ADR 0026** (sub-lead `can_assign` flag; one capability, not a catalog; amends 0010) and the index `docs/adr/README.md`. CLAUDE.md: "every deviation is an ADR" |
| `.planning/REQUIREMENTS.md` ROLE-01 | "member: does everything ticket-related" | Amend + add the ROLE-SUB rows |
| `_docs/MCP-SETUP.md` (Russian, in the docs bundle) | L217-218 `create_ticket` / `update_ticket` rows do not say who may assign; L354 example «назначь на меня» (fine); L107 and L222 describe Take (unchanged) | Add to both rows: «назначать и снимать других может только лид или саб-лид (`can_assign`); обычный участник — только себя, иначе `(code: forbidden)`». Mention `me.can_assign` in the `whoami` row (L189). `test_mcp_setup_doc.py` and `test_doc_outline.py` run on this file |
| MCP docstrings | `create_ticket` "`assignees` are usernames ("me" = you)" (`tools/tickets.py:497`); `update_ticket` (L564-576); `whoami` (L154-157); server `instructions` (`server.py:79-80`) lists the lead-only tools | State the rule in both ticket tools and `whoami`; add one sentence to `instructions` |
| `README.md` | no assignment wording (grep found none) | none |

## Common Pitfalls (question 9)

### Pitfall 1: Self-grant through the profile PATCH
**What goes wrong:** `update_profile` only calls `require_lead` when the target is someone else or a GitHub key is present; a new `can_assign` key not added to that tuple lets any member make themselves a sub-lead.
**How to avoid:** put `can_assign` in the lead-only key tuple; matrix test "member PATCHes own `can_assign` → 403, flag still false".

### Pitfall 2: The check runs for patches without `assignees`
GitHub moves run as a teammate or the system user with `{"status": …}`; cycle moves pass `{"cycle_id": …}`. Guard with `if "assignees" in patch`.

### Pitfall 3: The system user
The `github` account is a `User` with `is_system=True` and `role` member; it never assigns, and `_validate_assignees` / `_resolve_usernames` already refuse it as an assignee. `can_assign_others` must not special-case it (it is not `SystemActor`); `_refuse_system` already refuses setting its flag (409 `system_user`).

### Pitfall 4: Inactive users
A deactivated user cannot authenticate, so they never act; still, `can_assign_others` checks `is_active` like `is_lead`. A ticket may hold an inactive assignee: a plain member who drops them is changing someone else's assignment and gets 403 (a lead or sub-lead cleans up). If the member resends the full list including the inactive id, `_validate_assignees` answers 400 first (unchanged behaviour). Reactivating a sub-lead brings the flag back (the flag is not cleared on deactivation; leave it).

### Pitfall 5: Role changes and a stale flag
`set_role` does not touch `can_assign`. A member with the flag who is promoted keeps it (harmless, D-06); if demoted later they silently become a sub-lead again. A lead with the flag false who is demoted becomes a plain member. Recommendation: leave the flag alone in `set_role`, show the toggle and the sub-lead tag only on member rows, and mention the flag in the "Make member" confirm text if it is on.

### Pitfall 6: Self-unassign while others stay
Before `{me, bob}` → after `{bob}`: symmetric diff `{me}` minus `{me}` = ∅, allowed. Before `{bob}` → after `{bob, me}`: allowed. Replacing `{bob}` with `{me}`: diff `{bob, me}` minus me = `{bob}`, refused. The MCP `update_ticket` replaces the whole list, so an AI client must send the full list including the others; say so in the docstring.

### Pitfall 7: Equal set, reordered or duplicated
`TicketBase._assignees` / the MCP resolver dedupe, and `update_ticket` compares sorted lists (L401-403). Compare **sets** in `ensure_assignment_allowed` so `[bob, me]` vs `[me, bob]` is never refused.

### Pitfall 8: Refused writes must leave nothing behind
Put the check before `check_labels` / `_next_ticket_id` in create (no id consumed) and before `ensure_current` in update. In bulk the single transaction already rolls back earlier items.

### Pitfall 9: WIP warnings and notifications
`wip_service.ticket_state` runs in the adapter before `update_ticket` and `warnings_after` after it (`tickets.py:261-271`, MCP L607-617), so a 403 raised in the service skips both; no change. Notifications come only from `log_event` inside `update_ticket` after the write, so a refused write notifies nobody. D-06 out of scope: no notice when a flag changes.

### Pitfall 10: UI "Only a lead can do that." on an assignment
The mapped `forbidden` copy misleads a member. Map it per writer (see UI).

### Pitfall 11: Migration HEAD in tests
`test_migrations.py` reads HEAD from `*_calendar.py`; 16 asserts fail after 0021 until it reads the new file. The glob in `_load_migration` (`(path,) = sorted(...glob(f"*_{slug}.py"))`, L24-30) requires the slug to match exactly one file.

### Pitfall 12: Seed
`python -m src.cli seed` breaks (and `test_cli.py:172` with it) unless the demo `admin` is a lead.

### Pitfall 13: The UI cache after the lead flips the flag
The sub-lead's own `/auth/me` is refetched only on their next load; until then their picker stays gated (or open). The server stays the guard; no realtime push needed.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| A role/permission system | a permission table or catalog | one boolean column + one helper in `authz.py` | ADR 0010; anti-Jira "no configuration surface" |
| Per-adapter checks | checks in `tickets.py` and MCP tools | the service call | MCP bypasses FastAPI deps; one place to test |
| Bulk transaction handling | savepoints / per-item commits | the existing single transaction | already all-or-nothing |
| Assignee option filtering widget | a custom picker | AntD Select `options[].disabled` | built-in non-removable tags (verified in the installed source) |
| Client types for the flag | hand-edited TS types | OpenAPI export + `npm --prefix ui run codegen` | the CI `contract` job fails on drift |

## Code Examples

```python
# api/src/services/authz.py (new helpers; style of is_lead / require_lead)
def can_assign_others(actor: Actor) -> bool:
    """SYSTEM, an active lead, or an active member with `can_assign` (Phase 8 D-03)."""
    if isinstance(actor, SystemActor):
        return True
    return bool(actor is not None and actor.is_active and (actor.role == "lead" or actor.can_assign))


def ensure_assignment_allowed(actor: Actor, before: Iterable[int], after: Iterable[int]) -> None:
    """D-01: a plain member may add or remove only themselves. An equal set is never refused."""
    if can_assign_others(actor):
        return
    changed = set(before) ^ set(after)
    changed.discard(actor.id)
    if changed:
        raise ForbiddenError("forbidden", ASSIGN_OTHERS_DETAIL)
```

```python
# api/src/services/ticket_service.py, create_ticket, first statement
ensure_assignment_allowed(actor, (), assignees)
```

## State of the Art

| Old | New | When | Impact |
|-----|-----|------|--------|
| Any active member sets any assignees | Members only themselves; lead / sub-lead / SYSTEM anyone | Phase 8 | Existing member-assigns-member tests and the seed change |
| Two roles, `selectIsLead` only | Two roles + one per-user capability, `selectCanAssignOthers` | Phase 8 | ADR 0026 amends ADR 0010 |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `me.can_assign` in MCP `whoami` should be the effective value (true for leads), while REST `UserResponse.can_assign` is the raw column | Users / MCP | Low: naming only; the planner may prefer the raw flag plus `role` in both |
| A2 | The migration slug `sub_lead` (`0021_sub_lead.py`) | Migration | None functional; must be unique for `_load_migration` |
| A3 | Proposed requirement IDs `ROLE-SUB-01..06` and an ADR 0026 | Requirements / Docs | Low: naming; the lead may prefer fewer IDs |
| A4 | Leave `can_assign` untouched on role changes and deactivation | Pitfall 5 | Low: a demoted ex-lead with the flag on becomes a sub-lead silently |
| A5 | Member UX: superseded by `08-UI-SPEC.md` (self-only buttons and checkbox); the disabled-option Select is only an alternative | UI | None: the UI-SPEC decides; the server rule is unaffected |

## Open Questions

1. **Raw vs effective flag in `whoami`** — recommend effective `can_assign` plus `role` (A1).
2. **Should `set_role` clear `can_assign`?** — recommend no (A4); revisit if the lead finds it surprising.
3. **Should `POST /users` accept `can_assign`?** — not in D-06; recommend no.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| api venv (`api/.venv` → `.venv.nosync`) | pytest, alembic, OpenAPI export | ✓ | Python 3.13.18, alembic 1.20.1 | — |
| `uvx` (ruff 0.17.2) | lint | ✓ | `~/.local/bin/uvx` | — |
| Node + `ui/node_modules` (→ `node_modules.nosync`) | vitest, codegen, build | ✓ | node v26.13.0, antd 6.3.6 | — |

No new packages: the Package Legitimacy Gate does not apply.

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`; included because the orchestrator asked for it.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (`asyncio_mode = "auto"`, `testpaths = ["src/tests"]`); vitest + Testing Library |
| Config | `api/pyproject.toml`; `ui/vitest.config.ts` |
| Quick run | `cd api && .venv/bin/python -m pytest -q src/tests/test_authz_matrix.py src/tests/test_sub_lead.py` |
| Full suite | `cd api && .venv/bin/python -m pytest -q` and `npm --prefix ui test` |

### Commands (from CLAUDE.md "Quick commands")
```bash
cd api && .venv/bin/python -m pytest -q                                  # full backend (~5,480 tests; slow, run once per wave)
cd api && uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .    # the CI-locked ruff
cd api && .venv/bin/python -m pytest -q src/tests/test_migrations.py      # 0021, HEAD, alembic check + single head
npm --prefix ui test                                                     # vitest
npm --prefix ui run lint && npm --prefix ui run build                    # ESLint, tsc -b + vite build
cd api && .venv/bin/python -m src.export_openapi openapi.json && cd .. && npm --prefix ui run codegen
git diff --exit-code api/openapi.json ui/src/shared/api/generated/       # after committing: the CI contract check
```

### Phase Requirements → Test Map
| Req ID | Behavior | Type | Command | File Exists? |
|--------|----------|------|---------|-------------|
| ROLE-SUB-01 | column, default, downgrade; `can_assign` on `/auth/me`, users, `whoami` | migration + API | `pytest -q src/tests/test_migrations.py -k sub_lead`; `pytest -q src/tests/test_sub_lead.py` | ❌ Wave 0 |
| ROLE-SUB-02 | flag write lead-only (other, self, missing user); sub-lead refused on role and flag (REST, MCP) | authz matrix | `pytest -q src/tests/test_authz_matrix.py` | ✅ extend |
| ROLE-SUB-03 | rule across 5 surfaces × 3 actors × 6 shapes; SYSTEM; take unchanged | authz matrix / service | `pytest -q src/tests/test_authz_matrix.py src/tests/test_sub_lead.py` | ❌ Wave 0 for the new table |
| ROLE-SUB-04 | bulk: one refused item → 403, nothing written | API | `pytest -q src/tests/test_sub_lead.py -k bulk` | ❌ Wave 0 |
| ROLE-SUB-05 | toggle on Users page; picker gating; 403 copy | vitest | `npm --prefix ui test -- UserAdminActions TicketSidebar CreateTicketModal BulkActions` | ✅ extend / ❌ BulkActions |
| ROLE-SUB-06 | contract drift; MCP doc test; doc links | CI-equivalent | contract commands above; `pytest -q src/tests/test_mcp_setup_doc.py src/tests/test_doc_outline.py` | ✅ |

### Wave 0 Gaps
- [ ] conftest: `_mk_user(..., can_assign=False)`; `sub_lead` / `sub_lead_auth` fixtures.
- [ ] `test_migrations.py`: `HEAD` from the new slug; a `sub_lead` migration test.
- [ ] Fix the probe-listed tests (see Test impact) by making their actors sub-leads/leads.
- [ ] `ui/src/widgets/BulkActions/BulkActions.test.tsx` (none exists).

## Security Domain

`security_enforcement: true`, ASVS level 1.

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | unchanged |
| V3 Session Management | no | roles and the flag are read from the DB each request (no token bump), like `set_role` (D-16) |
| V4 Access Control | **yes** | service-level checks (`require_lead`, `ensure_assignment_allowed`); deny by default for plain members; lead-only flag write even on self |
| V5 Input Validation | yes | Pydantic `extra: forbid` on `UserPatchRequest`; non-nullable `can_assign`; `_validate_assignees` / `_resolve_usernames` unchanged |
| V6 Cryptography | no | — |

| Threat | STRIDE | Mitigation |
|--------|--------|-----------|
| Member self-grants `can_assign` via `PATCH /users/{own id}` | Elevation of privilege | lead-only key tuple in `update_profile`; matrix test |
| Sub-lead promotes self/others to lead or grants the flag | Elevation of privilege | `require_lead` in `set_role` (unchanged) and in `update_profile`; matrix cases (D-06a) |
| Member reassigns others through a surface the check misses (MCP, bulk) | Tampering | check inside `ticket_service`, not adapters; the five-surface matrix |
| Mass assignment of an unknown user field | Tampering | `extra: forbid` already on the request model |
| Partial bulk write after a refusal | Tampering | single transaction, no commit on error (verified) |

## Sources

### Primary (HIGH confidence; read this session)
- `api/src/services/{authz,ticket_service,user_service,cycle_service,github_service,tz_service,roadmap_service,comment_service,docs_service}.py`
- `api/src/api/v1/{tickets,users}.py`, `api/src/mcp_server/tools/{tickets,users}.py`, `api/src/mcp_server/server.py`
- `api/src/schemas/{auth,user,ticket}.py`, `api/src/models/{user,ticket}.py`, `api/src/core/{errors,db}.py`, `api/src/cli.py`
- `api/alembic/versions/0020_calendar.py`, `api/src/tests/{conftest,test_authz_matrix,test_migrations,test_timezone_surfaces,test_cli}.py`
- `ui/src/entities/User/{model/selectors.ts,api/cacheTags.ts}`, `ui/src/features/{EditTicket,CreateTicket,UserAdminActions}/`, `ui/src/widgets/BulkActions/`, `ui/src/shared/api/getErrorCode.ts`
- `ui/node_modules/@rc-component/select` 1.6.15 (disabled tags, clear, Backspace)
- `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/adr/0010-two-fixed-roles-no-permission-catalog.md`, `_docs/MCP-SETUP.md`, `.planning/{ROADMAP,REQUIREMENTS,STATE}.md`, `08-CONTEXT.md`, `08-PATTERNS.md`
- A probe run of the backend suite with the rule simulated by an out-of-repo pytest plugin (no repo edit)

### Secondary
- Context7 `/ant-design/ant-design` Select API (option `disabled`; does not document tag removal, hence the source check)

## Metadata

**Confidence breakdown:**
- Call paths and insertion points: HIGH (every caller read)
- Bulk semantics: HIGH (code read; single transaction)
- Test impact: HIGH (measured by the probe run)
- UI approach: MEDIUM-HIGH (component behaviour verified in the installed source; UX choice open)

**Research date:** 2026-11-12
**Valid until:** until the next change to `ticket_service`, `authz.py` or the conftest users (stable code; ~30 days)
