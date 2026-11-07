# Phase 3: Friday Report and Team Dashboard - Pattern Map

**Mapped:** 2026-11-07
**Files analyzed:** ~45 (new + modified, from CONTEXT D-01..D-25 + gate log, RESEARCH "Recommended Project Structure", UI-SPEC "FSD Placement")
**Analogs found:** 43 / 45

Paths are relative to `project-tracker/` (not a git repo, so the tracked-source gate is satisfied by pointing only at source dirs `api/` and `ui/src/`, never generated or mirror paths).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/alembic/versions/0011_reports_and_mentions.py` | migration | DDL | `api/alembic/versions/0009_weekly_cycles.py` | exact |
| `api/src/models/report.py` | model | CRUD | `api/src/models/cycle.py` (UTCDateTime cols) | exact |
| `api/src/models/notification.py` (+reason) | model | CRUD | itself | modify |
| `api/src/core/report_format.py` | utility (pure) | transform | `api/src/core/cycle_calendar.py`, `core/ticket_keys.py` | role-match |
| `api/src/core/cycle_calendar.py` (+`prev_week`) | utility | transform | `next_week()` lines 50-53 | exact |
| `api/src/core/config.py` (+`STUCK_AFTER_DAYS`) | config | - | `TEAM_TZ` setting | exact |
| `api/src/core/errors.py` (+`AppError.extra`) | utility | - | `AppError` lines 23-37 | modify |
| `api/src/services/report_service.py` | service | CRUD + preview/confirm | `api/src/services/cycle_service.py` (`close_cycle` 404-440, `plan_cycle` 663+) | exact |
| `api/src/services/team_query_service.py` | service | read model | `cycle_service.cycle_detail` / `api/v1/dashboard.py` | role-match |
| `api/src/services/mentions.py` | utility (pure) | transform | `core/ticket_keys.parse_ticket_ref` | partial |
| `api/src/services/event_logger.py` (+`extra_recipients`, reason) | service | event-driven | itself lines 20-64 | modify |
| `api/src/services/comment_service.py` (mention hook) | service | event-driven | itself + `log_event` calls | modify |
| `api/src/services/cycle_service.py` (`previous`, `resolve_report_cycle`) | service | - | `resolve_cycle` lines 314+ | modify |
| `api/src/schemas/report.py`, `team.py`, `event.py` | schema | - | `api/src/schemas` cycle schemas (CycleResponse etc.) | exact |
| `api/src/api/v1/reports.py`, `team.py` | controller | request-response | `api/src/api/v1/cycles.py` | exact |
| `api/src/api/v1/__init__.py` | route reg | - | lines 20-33 | modify |
| `api/src/mcp_server/tools/reports.py`, `team.py` | MCP tool | request-response | `api/src/mcp_server/tools/cycles.py` | exact |
| `api/src/mcp_server/tools/tickets.py` (`my_work` extended, 129-155) | MCP tool | - | itself | modify |
| `api/src/tests/test_reports*.py`, `test_team_status.py`, `test_mentions.py`, `test_mcp_reports.py` | test | - | existing cycle tests in `api/src/tests/` (test_cycles*, test_mcp.py) | role-match |
| `api/src/tests/conftest.py` (`_truncate` trigger drop/recreate), `test_migrations.py`, `test_mcp.py` (18→23), `test_forced_change.py`, `test_authz_matrix.py` | test | - | themselves | modify |
| `_docs/MCP-SETUP.md` | doc | - | existing tool sections (doc test enforces) | modify |
| `ui/openapi-config.mjs`, `ui/src/shared/api/rtkApi.ts` tagTypes | config | - | lines 19-20 / 140-152 | modify |
| `ui/src/entities/Report/*` (index, api/cacheTags.ts, model/types.ts, ReportStatusTag, reportStatusCopy) | entity | request-response | `ui/src/entities/Cycle/*` | exact |
| `ui/src/entities/Team/*` (queries, StuckTag, CycleProgressCard) | entity | read | `ui/src/entities/Cycle/*` | exact |
| `ui/src/entities/Notification/model/types.ts` (+reason), `api/notificationApi.ts` (invalidate 'team') | entity | - | itself | modify |
| `ui/src/shared/lib/formatTeamDay.ts` (+test) | utility | transform | `ui/src/entities/Cycle/lib/formatCycleRange.ts` + `.test.ts` | exact |
| `ui/src/shared/ui/ChannelText` | component | - | none close (plain presentational) | partial |
| `ui/src/features/EditReport` (ReportEditor, autosave, submit modal) | feature | preview/confirm mutation | `ui/src/features/PlanCycle` (`PlanReviewModal.tsx`, `usePlanMode.ts`) | role-match |
| `ui/src/features/CopyTeamReport` | feature | clipboard | `ui/src/features/CopyBranch/CopyBranchButton.tsx` | exact |
| `ui/src/features/GenerateDrafts` | feature | mutation button | `ui/src/features/TakeTicket/TakeButton.tsx` | exact |
| `ui/src/features/MarkdownEditor` (mentions prop) | feature | - | itself | modify |
| `ui/src/widgets/TeamView`, `MyWork`, `ReportWeekSelector` | widget | read | `ui/src/widgets/UnassignedPanel`, `CycleTicketTable`, `MyTicketsPanel` | role-match |
| `ui/src/widgets/AppShell`, `Sidebar`, `Header` (phone shell) | widget | - | themselves | modify |
| `ui/src/pages/MyWorkPage`, `TeamPage`, `ReportPage`, `TeamReportPage` | page | read | `ui/src/pages/CyclesPage/CyclesPage.tsx` (+ `.test.tsx`) | exact |
| `ui/src/shared/api/getErrorCode.ts`, `shared/const/router.ts`, `app/providers/router/AppRouter.tsx`, `RequireLead.tsx` | config | - | themselves | modify |

## Pattern Assignments

### `api/alembic/versions/0011_reports_and_mentions.py`
**Analog:** `api/alembic/versions/0009_weekly_cycles.py` (lines 1-40). Copy the docstring shape (tables, constraints, the "never batch mode on tickets/comments" warning, "No app import"), and header:
```python
from __future__ import annotations
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
```
`notifications.reason` via plain `op.add_column` (no FK, so no raw ALTER needed; 0009 explains the raw `ALTER TABLE ... REFERENCES` trick if an FK column is ever added). Append-only triggers as `op.execute("CREATE TRIGGER ...")`, dropped in `downgrade()`. Constraint/index names must equal the model's (`alembic check` clean, 0009 precedent). Timestamps `sa.DateTime(timezone=True)`; models wrap with `UTCDateTime`.

### `api/src/services/report_service.py` (service, CRUD + preview/confirm)
**Analog:** `api/src/services/cycle_service.py`.
- Module docstring rules (lines 1-20): auth checked in service (`require_lead` before lookup); functions only `flush()`, adapters `commit()`; `now` param, must be aware.
- Imports (lines 23-39):
```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..core.config import settings
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..models import ...
from .authz import SYSTEM, Actor, require_lead
```
- Time helpers (lines 42-51) — reuse for UTC windows (RESEARCH Pattern 1):
```python
def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TEAM_TZ)

def _at(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("cycle_service needs an aware `now`")
    return now.astimezone(UTC)
```
- Preview/confirm: `close_cycle(..., confirm: bool)` lines 404-440 — `if not confirm:` returns the preview without writes; same call applies. Copy for `submit` (D-10) and `create_missing_drafts`.
- Result types as `@dataclass` views (`CycleView`, `HistoryRow`) consumed by REST + MCP.

### `api/src/services/team_query_service.py` (read model)
**Analog:** `cycle_service.cycle_detail` / `ticket_cycle_info` + `api/src/api/v1/dashboard.py`. `json_each` guard copied from `api/src/api/v1/labels.py:28`:
```sql
WHERE json_type(t.labels) = 'array' AND je.type = 'text'
```
Every read of `activity_events.created_at` / `notifications.created_at` → `.replace(tzinfo=UTC)`.

### `api/src/services/cycle_service.py` (modify)
`resolve_cycle` (line 314): `value in ("current", "next")` → add `"previous"` using new `prev_week()`; missing past row → `NotFoundError` (already the behavior for past keys). `core/cycle_calendar.py` `prev_week` mirrors lines 50-53:
```python
def next_week(iso_year: int, iso_week: int) -> tuple[int, int]:
    following = date.fromisocalendar(iso_year, iso_week, 1) + timedelta(days=7)
    y, w, _ = following.isocalendar()
    return y, w
```

### `api/src/services/event_logger.py` (modify)
Current signature (lines 20-45): `log_event(db, *, ticket, actor_id, kind, payload=None, notify=True)`; recipients from `_recipients_for` minus actor; one `Notification(user_id=uid, event_id=event.id)` each. Add keyword-only `extra_recipients: set[int] | None = None` and set `reason` per recipient (precedence mention > review_requested > assigned > watching). Keep the "every mutation goes through log_event" docstring rule.

### `api/src/core/errors.py` (modify)
`AppError.__init__(self, code=None, detail=None)` (lines 28-33) → add `extra: dict | None = None`, stored as `self.extra = extra or {}`; exception handler merges into `{detail, code, **extra}`. ADR 0015.

### `api/src/api/v1/reports.py`, `team.py` (controller)
**Analog:** `api/src/api/v1/cycles.py`.
- Docstring (lines 1-10): every handler commits, GETs included (ensure_current); handler names drive generated hook names; import service module whole.
- Imports (lines 12-40): `APIRouter, Body, Depends, Path, Query`; `get_db`, `get_current_user`; `from ...services import cycle_service`.
- Path descriptor: `_CYCLE_REF = Path(description="current | next | 2026-W46")` (extend to `previous`).
- Handler (lines 113-124):
```python
@router.post("/tickets/{ticket_ref}/take", response_model=TicketResponse)
async def take_ticket(
    ticket_ref: str = _TICKET_REF,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketResponse:
    ticket = await cycle_service.take_ticket(db, actor=current_user, ref=ticket_ref)
    response = await ticket_response(db, ticket)
    await db.commit()
    return response
```
- Optional body preview (lines 151-156): `data: CloseCycleRequest = Body(default=None)` — use for submit preview.
- Register in `api/src/api/v1/__init__.py` like line 31: `router.include_router(reports.router, tags=["reports"])`, `team.router, tags=["team"]`.
- Then: `python -m src.export_openapi openapi.json` + `npm --prefix ui run codegen`.

### `api/src/mcp_server/tools/reports.py`, `team.py`
**Analog:** `api/src/mcp_server/tools/cycles.py`.
Imports (lines 10-23):
```python
from mcp.types import ToolAnnotations
from ...core.db import SessionLocal
from ...services import cycle_service
from ..auth import _actor
from ..serializers import _ticket_brief, _ticket_full, cycle_dict
from ..server import mcp, mcp_adapter
```
Tool (lines 45-63):
```python
@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def cycle_status(cycle: str = "current") -> dict[str, Any]:
    """..."""
    async with SessionLocal() as db:
        await _actor(db)
        detail = await cycle_service.cycle_detail(db, cycle)
        ...
        await db.commit()  # persist any lazy close
        return {...}
```
Mutating tools (`submit_weekly_report`, `draft_weekly_report` regenerate) omit `read_only_hint`. Wrap titles/sections/excerpts in `untrusted()` from `..serializers`. Update `test_mcp.py` name lock (23) and `_docs/MCP-SETUP.md`.

### `ui/src/entities/Report`, `ui/src/entities/Team`
**Analog:** `ui/src/entities/Cycle/index.ts` + `api/cacheTags.ts`.
```ts
import './api/cacheTags'
export type { ... } from './model/types'
// endpoints are generated (tag `cycles`); reached only through this barrel
export { useGetCycleQuery, usePlanCycleMutation, ... } from '@/shared/api'
export { formatCycleRange } from './lib/formatCycleRange'
```
cacheTags.ts:
```ts
import { trackerApi } from '@/shared/api'
const TICKET_TAGS = ['cycles','Ticket',{ type: 'TicketList', id: 'LIST' },{ type: 'Dashboard', id: 'ME' }] as const
trackerApi.enhanceEndpoints({ endpoints: {
  takeTicket: { invalidatesTags: [...TICKET_TAGS, { type: 'Notification', id: 'LIST' }] },
}})
```
Add `'team'` to Cycle's takeTicket/plan invalidations; Report submit invalidates `'reports'`,`'team'`.

### `ui/src/features/CopyTeamReport` — analog `features/CopyBranch/CopyBranchButton.tsx`
`App.useApp().message`; `navigator.clipboard.writeText` in try/catch; success/error message; `Tooltip`+`Button`. Test: `CopyBranchButton.test.tsx`.

### `ui/src/features/GenerateDrafts` — analog `features/TakeTicket/TakeButton.tsx`
`useRef` in-flight guard + `loading` state; `mutation(...).unwrap()`; `catch` → `errorMessage(getErrorCode(e))`; `Grid.useBreakpoint()` for touch size. Test: `TakeButton.test.tsx`.

### `ui/src/features/EditReport` — analog `features/PlanCycle` (`usePlanMode.ts`, `PlanReviewModal.tsx`, `PlanCycle.test.tsx`)
Preview → modal → confirm flow, same as plan/close-cycle. Error codes `stale_draft`, `unknown_ticket_keys` (read `keys` from error body) into `getErrorCode.ts`.

### Pages — analog `ui/src/pages/CyclesPage/CyclesPage.tsx` (+ `CyclesPage.test.tsx`, `index.ts`)
Imports block (lines 1-40): antd `Alert, Empty, Result, Segmented, Select, Spin, Tag, Typography`; `useParams` + `parseCycleRef`; `selectIsLead` from `@/entities/User`; widgets/features via barrels; `errorMessage, getErrorCode` from `@/shared/api`. TeamPage passes `TakeButton` to `PersonCard` via slot (no feature→feature imports).

### `ui/src/shared/lib/formatTeamDay.ts` — analog `entities/Cycle/lib/formatCycleRange.ts` + `.test.ts`.

### Widgets — analogs `widgets/UnassignedPanel`, `widgets/CycleTicketTable`, `widgets/MyTicketsPanel`. Shared `CycleProgressCard` lives in `entities/Team/ui` (same-layer widget imports banned).

## Shared Patterns

- **Commit rule:** services `flush()` only; every REST handler and MCP tool commits, GETs included (`cycle_service` docstring lines 8-13; `cycles.py` docstring).
- **Auth in service:** `require_lead` from `services/authz.py` before any lookup (lead-only `team_report`, `create_missing_drafts`). New routes go into `test_forced_change.py` / `test_authz_matrix.py`.
- **Errors:** `ConflictError` / `NotFoundError` / `UnprocessableError(code, detail)` from `core/errors.py`; UI maps through `errorMessage(getErrorCode(e))`.
- **UTC:** `_at(now)` for bounds; `.replace(tzinfo=UTC)` on naive reads; day math only via one `team_date()` in TEAM_TZ; new columns `UTCDateTime`.
- **Event fan-out:** only via `log_event`.
- **UI barrels + generated hooks:** never edit `ui/src/shared/api/generated/`; re-export from entity `index.ts`; extra invalidations via `enhanceEndpoints` in `api/cacheTags.ts`.

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `api/src/core/report_format.py` (Russian channel text) | pure formatter | No text formatter exists; follow RESEARCH Pattern 4 (use `"–"` per RUF001) |
| `ui/src/shared/ui/ChannelText` | presentational | No preformatted-text component; use UI-SPEC |
| Append-only SQLite triggers | migration/test | First triggers besides FTS; follow RESEARCH Pitfall 2 (conftest drop/recreate) |

## Metadata
**Search scope:** `api/src/{services,api/v1,mcp_server/tools,core}`, `api/alembic/versions`, `ui/src/{entities,features,pages,widgets}`
**Files scanned:** ~15 read
**Date:** 2026-11-07
