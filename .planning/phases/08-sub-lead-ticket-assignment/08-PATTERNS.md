# Phase 8: Sub-lead Ticket Assignment - Pattern Map

**Mapped:** 2026-11-12
**Files analyzed:** 16
**Analogs found:** 15 / 16

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `api/alembic/versions/0021_<slug>.py` (new) | migration | schema | `api/alembic/versions/0020_calendar.py` `_meeting_prefs_up` (L245-255) | exact |
| `api/src/models/user.py` | model | CRUD | same file, `must_change_password` (L39-41) | exact |
| `api/src/services/authz.py` | utility (authz) | request-response | same file, `is_lead` / `require_lead` | exact |
| `api/src/services/ticket_service.py` (`create_ticket` L145, `update_ticket` L326/L400) | service | CRUD | its own pre-write checks (`check_labels`, `_check_phase_exists`) | exact |
| `api/src/services/user_service.py` (`update_profile`) | service | CRUD | `timezone` + `GITHUB_IDENTITY_KEYS` handling (L64, ~L548, L604-606) | exact |
| `api/src/schemas/user.py` `UserPatchRequest` | schema | request | `github_login` / `timezone` fields (L73-83) | exact |
| `api/src/schemas/auth.py` `UserResponse` | schema | response | `telegram_linked` / `timezone` fields (L54-61) | exact |
| `api/src/api/v1/users.py` PATCH | route | request-response | unchanged: `changes = data.model_dump(exclude_unset=True)` (L179) passes the field through | n/a (likely no edit) |
| `api/src/mcp_server/tools/tickets.py` `whoami` | MCP tool | request-response | `me.timezone` line (L176) | exact |
| `api/src/tests/test_authz_matrix.py` | test | request-response | `LEAD_ONLY_REST`, `test_member_is_forbidden_on_rest` (L235), `test_member_is_forbidden_on_mcp` (L375), `test_invalid_role_...` (L306) | exact |
| `ui/src/features/UserAdminActions/UserAdminActions.tsx` | component | request-response | `zoneItem` / `roleItem` menu items + `confirmRole` (L153-260) | exact |
| `ui/src/features/UserAdminActions/UserAdminActions.test.tsx` | test | - | `make lead sends the role and toasts` (L247-255), menu-content tests (L156-195) | exact |
| `ui/src/entities/User/model/selectors.ts` | store selector | read | `selectIsLead` (L10-11) | exact |
| `ui/src/features/EditTicket/TicketSidebar.tsx`, `ui/src/features/CreateTicket/CreateTicketModal.tsx`, `ui/src/widgets/BulkActions/BulkActions.tsx` | component | request-response | `ResyncTicketButton.tsx` `useSelector(selectIsLead)` (L39) | role-match |
| UI picker-gating tests (`TicketSidebar.test.tsx`, etc.) | test | - | `ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx` `makeStore(role)` (L65-96) | role-match |
| `CLAUDE.md`, `docs/ARCHITECTURE.md`, MCP guide | docs | - | CLAUDE.md L24 (Roles), L32 (Time zones paragraph style) | partial |

## Pattern Assignments

### Migration `0021_<slug>.py`
**Analog:** `0020_calendar.py` L72-73 (`revision = "0020"`, `down_revision = "0019"`) and L245-255:
```python
def _meeting_prefs_up() -> None:
    # users is not an FTS table: plain in-place ADD COLUMN (the 0017 telegram_notify form).
    for column in _MEETING_PREFS:
        op.add_column(
            "users", sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.true())
        )

def _meeting_prefs_down() -> None:
    for column in reversed(_MEETING_PREFS):
        op.drop_column("users", column)
```
Use `revision = "0021"`, `down_revision = "0020"`, `sa.Column("can_assign", sa.Boolean(), nullable=False, server_default=sa.false())`; downgrade `op.drop_column("users", "can_assign")` (comment as in L84: SQLite >= 3.35 drops in place). Keep the module docstring style of 0020 (bullet per column, "No app import").

### `api/src/models/user.py`
**Analog** L39-41:
```python
must_change_password: Mapped[bool] = mapped_column(
    Boolean, nullable=False, default=False, server_default=false()
)
```
Add `can_assign` the same way with a one-line comment (lead-set, D-02).

### `api/src/services/authz.py`
**Analog** (whole file, 34 lines):
```python
def is_lead(user: User | None) -> bool:
    return bool(user is not None and user.is_active and user.role == "lead")

def require_lead(actor: Actor) -> None:
    if isinstance(actor, SystemActor):
        return
    if is_lead(actor):
        return
    raise ForbiddenError()
```
New: `can_assign_others(actor) -> bool` (SystemActor True; `is_lead`; or `user.is_active and user.can_assign`) and `ensure_assignment_allowed(actor, before: Iterable[int], after: Iterable[int]) -> None` raising `ForbiddenError()` when `(set(before) ^ set(after)) - {actor.id}` is non-empty and not `can_assign_others(actor)`.

### `api/src/services/ticket_service.py`
**create_ticket** (L145-190): add the check at the top, beside the existing "before any write" checks:
```python
check_labels(labels)
await _check_phase_exists(db, phase_id)
# Before the insert, so a refused list writes no ticket and takes no id (D-10).
tz_items = await _resolve_tz_refs(db, tz_refs or [])
```
-> `ensure_assignment_allowed(actor, (), assignees)` before `check_labels`.

**update_ticket** (L326, `actor: Actor` may be SYSTEM). Pre-write block L366-371 is the place:
```python
if "labels" in patch:  # before any write, so a rejected patch leaves nothing behind
    check_labels(patch["labels"], ticket.labels)
```
Add: `if "assignees" in patch: ensure_assignment_allowed(actor, (a.id for a in ticket.assignees or []), patch["assignees"] or [])`. Existing diff logic for reference (L400-409) uses `current_ids = sorted(a.id for a in (ticket.assignees or []))`. Update the docstring bullet list. Import from `.authz` (already imports `SystemActor`, `Actor`). Grep all `update_ticket(` callers with `assignees` (cycle_service, github, importers, worker) per D-04.

### `api/src/services/user_service.py` `update_profile`
**Authz gate analog** (L64 and ~L548):
```python
GITHUB_IDENTITY_KEYS = ("github_login", "send_invite")
...
if actor.id != user_id or any(key in changes for key in GITHUB_IDENTITY_KEYS):
    require_lead(actor)
```
Add `"can_assign"` to a lead-only key tuple (rename/extend, e.g. `LEAD_ONLY_KEYS`) so it is lead-only even on self (D-06a). **Write analog** (L604-606):
```python
if "timezone" in changes and new_zone != target.timezone:
    target.timezone = new_zone
    zone_changed = True
```
-> `if "can_assign" in changes: target.can_assign = bool(changes["can_assign"])`. Consider an INFO audit line like the zone one (ids only). Extend the docstring paragraph like the `timezone` (Phase 7, D-03) one. `None` for can_assign should be rejected (schema: `bool | None` with service check, or plain `bool | None = None` and ignore null).

### `api/src/schemas/user.py` `UserPatchRequest` (L59-86, `extra: forbid`)
```python
# Lead only, even on your own account (D-19). ...
github_login: str | None = Field(default=None, max_length=64)
# Lead only: invite the (resulting) handle to the org after the save (D-20).
send_invite: bool = False
```
Add `can_assign: bool | None = None` with a "Lead only, even on your own account (Phase 8 D-06a)" comment.

### `api/src/schemas/auth.py` `UserResponse` (L32-64)
```python
# Whether the tracker's bot can message this user (Phase 6, ...). A boolean for everyone ...
telegram_linked: bool = False
```
Add `can_assign: bool = False` (team-visible, plain attribute; `from_attributes` picks it up; no `_derived` change needed since it is not in `_SELF_OR_LEAD`-style sets at L24-25). `UserPatchResponse` inherits it.

### MCP `whoami` (`api/src/mcp_server/tools/tickets.py` L153-178)
```python
"me": {**_user(me), "timezone": timezones.effective(me.timezone)[0]},
```
-> add `"can_assign": authz.can_assign_others(me)` (or raw flag + role) to `me` only; update the docstring. MCP `create_ticket`/`update_ticket` need no edit (service enforces); MCP must NOT gain a can_assign setter.

### `api/src/tests/test_authz_matrix.py`
- Flag write lead-only: add `("PATCH", "/api/v1/users/{other}", {"can_assign": True})` to `LEAD_ONLY_REST` (L23); member gets 403 via `test_member_is_forbidden_on_rest` (L235-240), lead `< 400` via L243-247.
- Sub-lead on self/role: model on `test_invalid_role_is_forbidden_for_a_member_and_400_for_a_lead` (L306-316):
```python
r = await client.patch(url, json={"role": "admin"}, headers=member_auth)
assert r.status_code == 403, r.text
assert r.json()["code"] == "forbidden"
```
  Need a `sub_lead` fixture (member with `can_assign=True`) built like existing `member`/`other` fixtures (conftest `mk_user`) plus its auth header.
- MCP: model on L374-379:
```python
as_user(member)
with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
    await m.mcp.call_tool(tool, _fill(args, other.username))
```
  For `create_ticket`/`update_ticket` with assignees `[other.id]` / usernames; sub-lead and lead succeed; member self-assign/unassign succeeds; SYSTEM via direct service call.
- REST tickets: `POST /api/v1/tickets`, `PATCH /api/v1/tickets/{ref}`, `PATCH /api/v1/tickets/bulk` (check bulk all-or-nothing, D-05).
- `test_member_may_edit_only_their_own_profile` (L300) is the shape for "member's own `{"can_assign": true}` is 403".

### `ui/src/features/UserAdminActions/UserAdminActions.tsx`
Menu item analog (L229-239):
```tsx
const roleItem = {
  key: 'role',
  icon: <UserSwitchOutlined />,
  label: guarded(isLead ? 'Make member' : 'Make lead'),
  disabled: isLead && isLastLead,
}
const zoneItem = { key: 'timezone', icon: <GlobalOutlined />, label: 'Time zone' }
```
Items assembly L241-270 (`!user.is_active` / `isSelf` / others) and click dispatch `else if (key === 'timezone') setZoneOpen(true)` (L285). Confirm analog `confirmRole` (L153-) with `modal.confirm({title, content, okText})`. Recommended: a toggle row action ("Allow assigning tickets" / "Stop assigning tickets") shown only on non-lead active rows, calling `usePatchUserMutation` (imported in `TimeZoneModal.tsx` L11 from `@/entities/User`) with `{ userId, userPatchRequest: { can_assign: !user.can_assign } }`, toast on success, `errorMessage/getErrorCode` from `@/shared/api` for failures. Omit on self (D-06a).

### `UserAdminActions.test.tsx`
L247-255:
```tsx
setUserRole.mockReturnValue(ok(user({ role: 'lead' })))
renderActions(user())
fireEvent.click(item(openMenu('Boris'), 'Make lead'))
await expectConfirm('Make Boris a lead?')
await confirmOk('Make lead')
expect(await screen.findByText('Boris is now a lead')).toBeInTheDocument()
expect(setUserRole).toHaveBeenCalledWith({ userId: 2, roleChangeRequest: { role: 'lead' } })
```
Also update the menu-content tests at L156 and L185 (item lists) for the new item.

### Selector + picker gating
`ui/src/entities/User/model/selectors.ts` L10-11:
```ts
export const isLeadUser = (u: Pick<User, 'role'>) => u.role === 'lead'
export const selectIsLead = (s: RootState) => !!s.auth.user && isLeadUser(s.auth.user)
```
Add `selectCanAssignOthers = (s) => !!s.auth.user && (isLeadUser(s.auth.user) || !!s.auth.user.can_assign)`; export through the entity index. Consumer pattern (`ResyncTicketButton.tsx` L6, L39): `const isLead = useSelector(selectIsLead)`.

Pickers to gate (plain member sees only self option / "Assign me / Unassign me"; keep options for already-assigned others so they render):
- `TicketSidebar.tsx` L329-342: `options={users.map((u) => ({ label: u.name, value: u.id }))}`, `onChange={setAssignees}`.
- `CreateTicketModal.tsx` L120-128: same options in a `Form.Item name="assignees"`.
- `BulkActions.tsx` L75-81: `onChange={(values) => patchAll({ assignees: values })}`.
Map 403 `forbidden` on PATCH to a clear message.

Test analog: `ResyncGitHub.test.tsx` L65-96 `makeStore(role)` seeding `auth.user` with `role` (add `can_assign`) and `renderButton('member')`.

## Shared Patterns
- **Authz in services, adapters thin:** `require_lead(actor)` is called inside `user_service` (L232, 365, 425, ...), before the existence lookup (403 regardless of 404). Same ordering for the assignment check.
- **Error contract:** `ForbiddenError()` from `core/errors` -> REST 403 `{"code": "forbidden"}`, MCP ToolError `(code: forbidden)`.
- **Pre-write validation:** every refusal happens before `db.add`/flush so nothing is written (ticket_service comments L163, L366).
- **SYSTEM actor:** `isinstance(actor, SystemActor)` passes all role checks; `actor_id = None` for SYSTEM.
- **Contract regen:** after schema edits, re-export OpenAPI and run UI codegen (D-09) so `User.can_assign` and `UserPatchRequest.can_assign` appear in `@/shared/api` types.

## No Analog Found
| File | Reason |
|---|---|
| Self-only assignee picker UX | No existing UI restricts a Select's options by role; use the selector + options filter described above. |

## Metadata
**Search scope:** api/alembic/versions, api/src/{models,services,schemas,api/v1,mcp_server,tests}, ui/src/{features,entities,widgets}, CLAUDE.md
**Files scanned:** ~20
