# Phase 2: Weekly Cycles and Ticket Keys - Pattern Map

**Mapped:** 2026-11-07
**Files analyzed:** 44 (new + modified, from CONTEXT D-01..D-27, RESEARCH "Recommended Module Layout" / Patterns 10-13, UI-SPEC "FSD Placement")
**Analogs found:** 41 / 44

All paths are relative to the repo root (`project-tracker/`) and are git-tracked source.

## File Classification

### Backend

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/src/core/ticket_keys.py` (new) | utility (pure) | transform | `api/src/services/user_service.py` L32-66 (`normalize_username`/`validate_new_username`: regex + `BadRequestError(code, detail)`) | role-match |
| `api/src/core/cycle_calendar.py` (new) | utility (pure) | transform | `api/src/core/types.py` (pure, docstring-first, stdlib `datetime`/`UTC`) | partial |
| `api/src/core/enums.py` (mod) | config | - | itself L33-52 (`EVENT_KINDS`) | exact |
| `api/src/core/config.py` (mod: `TEAM_TZ`) | config | - | itself (`class Settings(BaseSettings)`, `JWT_ALGORITHM: str = "HS256"` style) | exact |
| `api/src/core/errors.py` (mod: docstring code list) | config | - | itself L6-14 | exact |
| `api/src/models/cycle.py` (new) | model | CRUD | `api/src/models/ticket.py` (`TicketAssignee` composite PK + `Ticket` `__table_args__`) | exact |
| `api/src/models/ticket.py` (mod: `cycle_id`) | model | CRUD | itself L36-38 (FK column w/ `index=True`) | exact |
| `api/src/models/__init__.py` (mod) | config | - | itself | exact |
| `api/alembic/versions/0009_cycles_and_ticket_keys.py` (new) | migration | batch | `0008_refresh_successor_jti.py` (header/add_column), `0006_roles_and_account_security.py` (docstring warning about batch mode) | exact |
| `api/src/services/cycle_service.py` (new) | service | CRUD + lazy batch | `api/src/services/user_service.py` (require_lead in service, flush-only, AppError codes) + `ticket_service.py` | exact |
| `api/src/services/ticket_service.py` (mod) | service | CRUD | itself L100-186 | exact |
| `api/src/services/event_logger.py` (mod: `notify` flag) | service | event-driven | itself L15-37 | exact |
| `api/src/services/authz.py` (read-only use; `SYSTEM`) | service | - | itself | exact |
| `api/src/services/search_service.py` (mod: exact hit) | service | request-response | itself | exact |
| `api/src/api/v1/cycles.py` (new) | controller | request-response | `api/src/api/v1/users.py` (service-module import, commit in handler) | exact |
| `api/src/api/v1/ticket_responses.py` (new) | utility | transform | `api/src/api/v1/tickets.py` L34-50 `_ticket_to_response` | exact |
| `api/src/api/v1/tickets.py` (mod: `ticket_ref`, `cycle=`, key fields) | controller | request-response | itself L84-130, L211-241 | exact |
| `api/src/api/v1/comments.py`, `dashboard.py`, `search.py`, `notifications.py` (mod: key fields / ref param) | controller | request-response | `tickets.py` | exact |
| `api/src/api/v1/__init__.py` (mod) | route | - | itself L18-30 | exact |
| `api/src/schemas/cycle.py` (new) + `schemas/__init__.py` | model (Pydantic) | transform | `api/src/schemas/ticket.py` (`TicketResponse`, `from_attributes`) | exact |
| `api/src/schemas/ticket.py`, `schemas/search.py` (mod) | model | transform | themselves | exact |
| `api/src/mcp_server/tools/cycles.py` (new) | controller (MCP tool) | request-response | `api/src/mcp_server/tools/users.py` (lead-only) + `tools/tickets.py` L318-361 | exact |
| `api/src/mcp_server/tools/tickets.py` (mod: `ticket: str \| int`) | controller | request-response | itself L36-44 `_get_ticket` | exact |
| `api/src/mcp_server/tools/__init__.py`, `mcp_server/__init__.py` (mod) | config | - | themselves | exact |
| `api/src/mcp_server/serializers.py` (mod: `key`, `untrusted()`) | utility | transform | itself L15-49 | exact |
| `api/src/mcp_server/server.py` (mod: instructions) | config | - | itself L68-80 | exact |
| `_docs/MCP-SETUP.md` (mod, Russian) | docs | - | itself | exact |
| `api/pyproject.toml` (+ `tzdata==2026.5`, dev `time-machine==3.5.1`) | config | - | itself | exact |
| `api/src/tests/test_ticket_keys.py` (new) | test (unit) | - | `api/src/tests/test_usernames.py` L1-40 (parametrize style) | role-match |
| `api/src/tests/test_cycle_calendar.py` (new) | test (unit, time-machine) | - | `test_usernames.py` | partial (no time-freezing analog) |
| `api/src/tests/test_cycles.py` / `test_cycles_take_race.py` (new) | test (integration) | - | `api/src/tests/test_mcp.py` L1-35, L88-99; `test_sqlite_txn.py` for race | exact |
| `api/src/tests/test_mcp_setup_doc.py` (new) | test (contract) | - | `api/src/tests/test_ci_contract.py` | role-match |
| `api/src/tests/conftest.py` (mod: truncate new tables) | test fixture | - | itself L84-108 | exact |
| `api/src/tests/test_authz_matrix.py` (mod) | test | - | itself L21-36 | exact |
| `api/src/tests/test_migrations.py` (mod) | test | - | itself | exact |

### UI

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `ui/src/shared/lib/tickets/ticketKey.ts` (new) | utility | transform | `ui/src/shared/lib/tickets/display.ts` | role-match |
| `ui/src/entities/Ticket/model/types.ts`, `api/ticketApi.ts`, `index.ts` (mod) | model/store | CRUD | themselves (`index.ts` L1-29 barrel) | exact |
| `ui/src/entities/Ticket/ui/TicketKey`, `ui/TicketBadges` (new) | component | - | `ui/src/entities/User/ui/RoleTag` | exact |
| `ui/src/entities/Cycle/` (new: `index.ts`, `api/cacheTags.ts`, `lib/formatCycleRange.ts`, `lib/useCycleLabels.ts`, `model/types.ts`) | store/hook | request-response | `ui/src/entities/User/` (`api/cacheTags.ts`, `lib/`, `model/types.ts`, `index.ts`) | exact |
| `ui/src/features/TakeTicket/` (new) | component (mutation) | request-response | `ui/src/features/UserAdminActions/UserAdminActions.tsx` | exact |
| `ui/src/features/CopyBranch/` (new) | component | event-driven (clipboard) | `features/UserAdminActions` (message toasts); `features/EditTicket/TitleAndBody.tsx` L15,29,36 | role-match |
| `ui/src/features/PlanCycle/` (new) | component + hook | request-response | `features/UserAdminActions` (confirm/modal + run wrapper) + `widgets/BulkActions` | role-match |
| `ui/src/features/CloseCycle/` (new) | component | request-response | `features/UserAdminActions` (modal.confirm) | exact |
| `ui/src/widgets/CycleTicketTable/` (new) | widget | - | `ui/src/pages/UsersPage/UsersPage.tsx` L30-60 (Table columns, ellipsis) / `widgets/TicketList` | exact |
| `ui/src/widgets/UnassignedPanel/` (new) | widget | - | `ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx` | exact |
| `ui/src/widgets/CycleHistory/` (new) | widget | - | `widgets/MyTicketsPanel` + `UsersPage` table | role-match |
| `ui/src/widgets/QuickOpen/` (new) | widget | request-response | none (Cmd+K binding in `widgets/AppShell/AppShell.tsx` L26-36 only) | no analog |
| `ui/src/pages/CyclesPage/` (new) | page | - | `ui/src/pages/UsersPage/UsersPage.tsx` + `pages/BoardPage` (useSearchParams) | exact |
| `ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx` (mod: cycle Segmented) | widget | - | itself L15-60 | exact |
| `ui/src/widgets/TicketListView/TicketListView.tsx`, `pages/BoardPage` (mod: `?cycle=`) | widget/page | - | `TicketListView.tsx` L58-90 | exact |
| `ui/src/widgets/{KanbanBoard,TicketList,MyTicketsPanel,RecentActivityPanel,NotificationsPanel,ActivityTimeline,Header,AppShell,Sidebar}` (mod) | widget | - | themselves | exact |
| `ui/src/features/EditTicket/{TitleAndBody,TicketSidebar}.tsx` (mod: slots) | component | - | themselves | exact |
| `ui/src/pages/TicketPage/TicketPage.tsx` (mod: accept `UL-42` param, pass slots) | page | - | itself | exact |
| `ui/src/shared/ui/Markdown/Markdown.tsx` (mod: autolink `UL-n`) | component | transform | itself (`TICKET_RE`) | exact |
| `ui/src/shared/api/rtkApi.ts` (tagTypes), `shared/api/getErrorCode.ts` (copy), `shared/api/generated/*` (codegen), `ui/openapi-config.mjs` | config | - | themselves | exact |
| `ui/src/shared/const/router.ts`, `app/providers/router/AppRouter.tsx` (mod) | route | - | themselves | exact |

## Pattern Assignments

### `api/src/core/ticket_keys.py` (utility, transform)

**Analog:** `api/src/services/user_service.py` L27, L32-66 (regex constant + normalizer that raises a coded AppError).

Note: there is **no `ValidationError` AppError class** in `api/src/core/errors.py`. D-02's "`ValidationError` with code `invalid_ticket_key`" must be `BadRequestError("invalid_ticket_key", "...")` (400). Do not confuse with `pydantic.ValidationError`, which `serializers.py` L7 already imports. Same for `invalid_cycle_key`.

Error raising convention (`api/src/core/errors.py` L19-29, L54-57):
```python
class AppError(Exception):
    status_code: int = 400
    code: str = "error"
    detail: str = "Something went wrong."
    def __init__(self, code: str | None = None, detail: str | None = None) -> None: ...

class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"
```
Used as (user_service L108): `raise BadRequestError("role_invalid", "Role must be lead or member.")`.
Keep the module free of SQLAlchemy/FastAPI (pure `core/`), with a docstring header like `core/types.py` L1-7. Add the new codes to the docstring list in `errors.py` L6-14 (`invalid_ticket_key`, `invalid_cycle_key`, `already_taken`, `ticket_closed`).

### `api/src/core/cycle_calendar.py` (pure utility)

**Analog:** `api/src/core/types.py` (whole file, 33 lines): `from __future__ import annotations`, `from datetime import UTC, datetime`, module docstring explaining the D-number. Normalise aware/naive exactly like `UTCDateTime.process_bind_param` L21-26. Use `zoneinfo.ZoneInfo(settings.TEAM_TZ)` passed in as a `tz` argument (keep functions pure; RESEARCH Pattern 3 lines 364-404 has the body).

### `api/src/core/enums.py` (config)

Append `"CYCLE_CHANGE"` to `EVENT_KINDS` (L34-52); add `CYCLE_STATUSES = ["planned", "active", "closed"]` and `CYCLE_OUTCOMES` next to `CLOSED_STATUSES` (L31). L6 comment convention: "Mirrored in ui/src/entities/Ticket/model/types.ts — keep both in sync" — add the UI mirror and `ActivityTimeline` rendering.

### `api/src/models/cycle.py` (model)

**Analog:** `api/src/models/ticket.py`.

Imports / composite PK (L1-23):
```python
from __future__ import annotations
from datetime import date, datetime
from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base, TimestampMixin

class TicketAssignee(Base):
    __tablename__ = "ticket_assignees"
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    ...
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
```
Table args (L49): `__table_args__ = (Index("ix_tickets_status_updated", "status", "updated_at"),)`.
Differences: use `UTCDateTime()` from `..core.types` for every cycle timestamp (D-10), **no `TimestampMixin`** (it uses plain `DateTime(timezone=True)`, `models/base.py` L19-25), and add `Index("uq_cycles_one_active", "status", unique=True, sqlite_where=text("status = 'active'"))` plus a `CheckConstraint` named like the migration. Register in `models/__init__.py` imports + `__all__` (alphabetical).

`Ticket.cycle_id` (copy `reporter_id` L36-38 shape): `cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id"), nullable=True, index=True)`.

### `api/alembic/versions/0009_cycles_and_ticket_keys.py` (migration)

**Analog:** `0008_refresh_successor_jti.py` L18-40:
```python
from __future__ import annotations
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.add_column("revoked_refresh_tokens", sa.Column("successor_jti", sa.String(length=64), nullable=True))

def downgrade() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("revoked_refresh_tokens", "successor_jti")
```
Docstring warning to copy from `0006` L12-13: "Never use Alembic batch mode on tickets or comments: the table rebuild drops their FTS triggers (D-29). Plain ALTER TABLE ADD COLUMN ... is safe." Per gate log: `tickets.cycle_id` via raw `op.execute("ALTER TABLE tickets ADD COLUMN cycle_id INTEGER REFERENCES cycles (id)")` (no `ondelete`), then `op.create_index("ix_tickets_cycle_id", ...)`. Full table shapes: RESEARCH Pattern 4 L416-464. Import `UTCDateTime` from `src.core.types` in the migration only if `test_migrations`/`alembic check` accepts it (RESEARCH says it does).

### `api/src/services/cycle_service.py` (service)

**Analog:** `api/src/services/user_service.py`.

Module docstring rules to copy (L4-8):
```
- authorization is checked here (`require_lead`), not only in the adapters;
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`. A service
  never ends the transaction (no `commit()`, no `rollback()`); ...
```
Imports (L23-30):
```python
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from ..core.errors import AuthenticationError, BadRequestError, ConflictError, NotFoundError
from ..models import ApiToken, User
from .authz import Actor, require_lead
```
Lead check first, before existence (L101-108): `require_lead(actor)` is the first statement of `plan_cycle` / `close_cycle` (D-18). Use `Actor` (`User | SystemActor`, `authz.py` L13-22) as the actor type; lazy close passes `SYSTEM` and event `actor_id=None` (`event_logger.log_event` already accepts `actor_id: int | None`, L19).
Conflict code: `raise ConflictError("already_taken", "...")` mirrors `last_lead` at L229-231. Carry-over and plan changes must go through `ticket_service.update_ticket(... patch={"cycle_id": ...})`, never direct writes. Import cycle: `ticket_service` does a function-level `from . import cycle_service` (RESEARCH Pattern 6 L517).

### `api/src/services/ticket_service.py` (modify)

Extension points (L100-108, L140-147, L160-168):
```python
_EDITABLE_FIELDS = {"title", "body_md", "area", "status", "priority", "type", "labels", "due_date"}
_KIND_FOR_FIELD = {"status": "STATUS_CHANGE", ...}
...
for field, (old, new) in changed.items():
    kind = _KIND_FOR_FIELD.get(field, "EDIT")
    await log_event(db, ticket=ticket, actor_id=actor.id, kind=kind,
                    payload={"field": field, "from": _serialize(old), "to": _serialize(new)})
```
Add `cycle_id` to both maps (`→ "CYCLE_CHANGE"`), but the CYCLE_CHANGE payload is `{from: "2026-W46", to: "2026-W47", reason}` (keys, not ids), so special-case it like the status CLOSE/REOPEN branch (L169-174). `actor: User` → `Actor` and `actor_id=actor.id` → `None` for `SYSTEM` (also in `_add_watcher` guards L134-136). Auto-add hook goes before L149 status side effect; `create_ticket` L47-97 gets the same for initial IN_PROGRESS. Add `get_ticket_by_ref(db, ref)` raising `NotFoundError()`.

### `api/src/services/event_logger.py` (modify)

Add `notify: bool = True` kwarg to `log_event` (L15-22) and skip the `_recipients_for` loop (L32-34) when false (carry-over must not spam; Pitfall 2).

### `api/src/api/v1/cycles.py` (controller)

**Analog:** `api/src/api/v1/users.py` L7-57.
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (...)
from ...services import user_service      # import the MODULE (handler names shadow service fns)

router = APIRouter()

@router.post("", response_model=TemporaryPasswordResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TemporaryPasswordResponse:
    """Lead-only. ..."""
    u, temp = await user_service.create_user(db, actor=current_user, ...)
    await db.commit()
    await db.refresh(u)
    return ...
```
Every GET here also commits (ensure_current may write; RESEARCH Pattern 11 table). Register in `api/v1/__init__.py` (L18-30) as `router.include_router(cycles.router, tags=["cycles"])` with no prefix (paths include `/cycles/...` and `/tickets/{ticket_ref}/take`), like `comments.router` L23. Errors: raise AppError subclasses (handled once in `main.py`), not `HTTPException` (tickets.py still uses `HTTPException(404, "Ticket not found")` at L218-219: replace those with `NotFoundError()` when touching them so `code` is present).

### `api/src/api/v1/ticket_responses.py` (new) and `tickets.py` (modify)

Move `_ticket_to_response` (tickets.py L34-50) here and add `key`, `branch_name`, `cycle_key`, `added_mid_cycle`, `carry_count` (batched lookup for lists, Claude's discretion). Path param: change `ticket_id: int` (L211-224) to `ticket_ref: str` + `ticket_service.get_ticket_by_ref`. Filter: add `cycle: str | None = None` to `list_tickets` signature (L85-102) following `view` handling at L113-114.

### `api/src/mcp_server/tools/cycles.py` (MCP tool)

**Analog:** `api/src/mcp_server/tools/users.py` L10-60.
```python
from ...core.db import SessionLocal
from ...services import user_service
from ...services.authz import require_lead
from ..auth import _actor
from ..serializers import _user
from ..server import mcp, mcp_adapter

@mcp.tool()
@mcp_adapter
async def set_user_role(username: str, role: str) -> dict[str, Any]:
    """Lead-only. ..."""
    async with SessionLocal() as db:
        me = await _actor(db)
        require_lead(me)
        ...
        await db.commit()
        return ...
```
`mcp_adapter` (`server.py` L51-63) turns AppError into `ToolError("<detail> (code: <code>)")`; raise AppErrors in services, not `ToolError`, except for argument shape errors (tickets.py L34-39 pattern). Preview/confirm: `plan_cycle(..., apply: bool = False)`, `close_cycle(cycle: str = "current", confirm: bool = False)`. Register: `tools/__init__.py` `from . import cycles, tickets, users` and `__all__`; re-export in `mcp_server/__init__.py` (tests call `m.take_ticket(...)`).

### `api/src/mcp_server/tools/tickets.py` (modify)

`_get_ticket(db, ticket_id: int)` L36-44 becomes `_get_ticket(db, ticket: str | int)` using `parse_ticket_ref`, raising `NotFoundError` (not `ToolError`) so the code reaches the model. Rename `ticket_id` args at L193, L321, L366, L381 to `ticket: str | int`. `update_ticket` tool body (L16-44 in the excerpt above) is the template for `take_ticket`.

### `api/src/mcp_server/serializers.py` (modify)

`_url` (L15-16) → `f"{_UI_URL}/tickets/{format_ticket_key(ticket_id)}"`; `_ticket_brief` (L23-35) adds `"key"` first and keeps `"id"`; `_ticket_full` (L38-49) adds `branch_name`, cycle fields and wraps `body_md` (and title) with a new `untrusted(text)` helper. Module rule from L1: "Plain-dict shapes ... No DB access, no side effects": keep `untrusted` pure. Update `server.py` instructions string (L70-80).

### `_docs/MCP-SETUP.md` + `api/src/tests/test_mcp_setup_doc.py`

Test enumerates `mcp.list_tools()` (RESEARCH Pattern 10 L573) and asserts each name appears in the doc. Analog for "file contract" tests: `api/src/tests/test_ci_contract.py`.

### Tests

- **Integration/MCP** (`test_mcp.py` L1-35, L88-99): fixtures `alice`/`bob` via `_mk_user`, `as_user(monkeypatch)` setting `src.mcp_server.auth._token_user_id`, call tools directly as `await m.create_ticket(...)`.
- **REST + codes** (`test_usernames.py` L16-18): `_assert_code(r, status, code)` checks `r.json()["code"]`.
- **conftest `_truncate`** (L84-108): add `"cycle_tickets"` and `"cycles"` to the DELETE list (before `tickets`; FK checks are off anyway).
- **authz matrix** (`test_authz_matrix.py` L21-36): append `("POST", "/api/v1/cycles/current/plan", {"add": [], "remove": [], "apply": False})`, `("POST", "/api/v1/cycles/current/close", {"confirm": False})` to `LEAD_ONLY_REST`; `("plan_cycle", {...})`, `("close_cycle", {...})` to `LEAD_ONLY_MCP`.
- **Time:** `time-machine` (`time_machine.travel(...)`) has no analog; follow RESEARCH Pattern 3 and ADR 0013.

---

### `ui/src/shared/lib/tickets/ticketKey.ts` (utility)

**Analog:** `ui/src/shared/lib/tickets/display.ts` (doc comment header `/** Shared ticket display helpers. */`, named exports). Keep it import-free (display.ts L2 imports types from `@/entities/Ticket`, an existing upward import; do not repeat that here since `shared/ui/Markdown` uses it). Re-export from `entities/Ticket/index.ts`.

### `ui/src/entities/Cycle/` (store)

**Analog:** `ui/src/entities/User/api/cacheTags.ts` (L1-10):
```ts
import { trackerApi } from '@/shared/api'

// ... Kept here, not in the generated file, which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    patchUser: { invalidatesTags: ['users', 'auth'] },
  },
})
```
Body for Cycle: RESEARCH Pattern 12 L641-650. Add `'cycles'` to `tagTypes` in `ui/src/shared/api/rtkApi.ts` L139-150, and `'cycles'` to `filterEndpoints` in `ui/openapi-config.mjs`. Barrel `index.ts` like `entities/Ticket/index.ts` L1-29 (types, then hooks re-exported from the generated client).

### `ui/src/features/TakeTicket`, `CloseCycle`, `PlanCycle` (mutation components)

**Analog:** `ui/src/features/UserAdminActions/UserAdminActions.tsx`.
Imports (L1-24): `App` from antd, entity hooks from `@/entities/...`, `import { errorMessage, getErrorCode } from '@/shared/api'`.
Error + run wrapper (L50, L70-79):
```tsx
const { message, modal } = App.useApp()
const showError = (e: unknown) => message.error(errorMessage(getErrorCode(e)))
const run = (action: () => Promise<unknown>) => async () => {
  try { await action() } catch (e: unknown) { showError(e) }
}
```
In-flight guard (L60-63): `useRef(false)` + `useState` for per-button loading (UI-SPEC "Take button loading"). `index.ts`: `export { UserAdminActions } from './UserAdminActions'`. Tests: `UserAdminActions.test.tsx` and `.store.test.tsx` as templates.
New error copy goes in `ERROR_COPY` (`shared/api/getErrorCode.ts` L15-31): `already_taken`, `ticket_closed`, `invalid_ticket_key`, `invalid_cycle_key`.

### `ui/src/features/CopyBranch` (clipboard)

Toast style from `features/EditTicket/TitleAndBody.tsx` L15, L29, L36 (`App.useApp()` → `message.warning/error`). `TitleAndBody` gets `actions?: ReactNode` rendered left of the Edit button at L65. No clipboard analog exists; use `navigator.clipboard.writeText` with failure toast (UI-SPEC row).

### `ui/src/widgets/UnassignedPanel` / `CycleHistory`

**Analog:** `ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx` L1-34 (Card size small + Empty + List; `getRouteTicket`, `STATUS_COLOR`/`PRIORITY_COLOR`). Line 24 `<Text>#{ticket.id}</Text>` is one of the `#n` sites to switch to `<TicketKey>`.

### `ui/src/widgets/CycleTicketTable` and `ui/src/pages/CyclesPage`

**Analog:** `ui/src/pages/UsersPage/UsersPage.tsx` L1-60: `useSelector(selectUser)`, query `{ data, isFetching, isError, refetch }`, `useMemo` sort, `TableColumnsType<T>` with `ellipsis: { showTitle: true }`. URL state: `useSearchParams` as in `widgets/TicketListView/TicketListView.tsx` L58-69. Route: add `cycles: '/cycles'`, `cycle: '/cycles/:key'` and getters to `shared/const/router.ts` (L1-29); `getRouteTicket` (L26) already takes `number | string`. Register in `AppRouter.tsx` (imports L2-30) and in `widgets/Sidebar/Sidebar.tsx` items array L55-62.

### `ui/src/widgets/TicketFilterBar` (modify)

Add `cycle?: 'current' | 'next'` to `Filters` (L15-23) and a `Segmented`; `set()` helper L35-40 already handles add/remove. `TicketListView.tsx` L61-69 + L87-90 key list must include `'cycle'`.

### `ui/src/widgets/AppShell` (modify)

Cmd+K handler L26-36 calls `setCreateOpen(true)`; swap for QuickOpen toggle (UI-SPEC U3).

## Shared Patterns

### Service authorization + transaction ownership
**Source:** `api/src/services/user_service.py` L4-8, `api/src/services/authz.py` L13-34. **Apply to:** `cycle_service`, `ticket_service` changes. `require_lead(actor)` first; services `flush()` only; adapters `commit()`.

### Error codes
**Source:** `api/src/core/errors.py` (AppError / NotFoundError / ConflictError / BadRequestError); REST handler in `main.py`; MCP via `mcp_adapter` (`server.py` L51-63); UI via `shared/api/getErrorCode.ts`. **Apply to:** every new route/tool/UI mutation. New codes must be added in all three places.

### Single mutation path
**Source:** `api/src/services/event_logger.py` L1-5 ("every ticket mutation must go through `log_event`") and `ticket_service.update_ticket`. **Apply to:** carry-over, plan, take, auto-add.

### Codegen
After route changes: export `api/openapi.json` → run codegen → commit `ui/src/shared/api/generated/` (CLAUDE.md). Generated hooks are named after handler names; avoid colliding with hand-written `ticketApi.ts` endpoints.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `api/src/core/cycle_calendar.py` (logic) | utility | transform | No date/timezone math exists; use RESEARCH Pattern 3 |
| `api/src/tests/test_cycle_calendar.py` (time-freezing) | test | - | No freezegun/time-machine use yet; ADR 0013 |
| `ui/src/widgets/QuickOpen` | widget | request-response | No command palette exists; UI-SPEC U3 + RESEARCH Pattern 13 |

## Metadata

**Analog search scope:** `api/src/{core,models,services,api/v1,mcp_server,schemas,tests}`, `api/alembic/versions`, `ui/src/{entities,features,widgets,pages,shared,app}`
**Files scanned:** ~45
**Pattern extraction date:** 2026-11-07
