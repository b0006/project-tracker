# Phase 7: Meeting Calendar and Time Zones - Pattern Map

**Mapped:** 2026-11-09
**Files analyzed:** 38 (new + modified, from 07-CONTEXT.md, 07-RESEARCH.md "Recommended Project Structure", 07-UI-SPEC.md "FSD Placement")
**Analogs found:** 36 / 38

The Phase 5.4 **Daily** stack (model, service, REST adapter, MCP tool, migration 0019, worker job, entity, page, feature, widget) is the closest end-to-end analog. All analog paths below are git-tracked source under `api/src/`, `api/alembic/`, `ui/src/`.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/src/core/timezones.py` (new) | utility (pure) | transform/validation | `api/src/core/tz_codes.py` | exact (pure normaliser, 422 code) |
| `api/src/core/recurrence.py` (new) | utility (pure) | transform | `api/src/core/cycle_calendar.py` | role-match |
| `api/src/core/ics.py` (new) | utility (pure) | transform | `api/src/core/report_format.py` | role-match |
| `api/src/core/meeting_time.py` (new) | utility (pure) | transform | `api/src/core/cycle_calendar.py` + `ui/src/entities/Daily/lib/teamTime.ts` (label rule) | role-match |
| `api/src/models/meeting.py` (new) | model | CRUD | `api/src/models/daily.py` | exact |
| `api/src/models/user.py` (mod: `timezone`, `meeting_prefs`) | model | CRUD | itself, `telegram_handle` column (l.58-61) | exact |
| `api/src/models/telegram.py` (mod: `expires_at`, `quiet_bypass`) | model | CRUD | itself | exact |
| `api/src/models/notification.py` (mod: CHECK reasons) | model | CRUD | itself l.18-24 + 0019 `_CHECK_DAILY` | exact |
| `api/src/services/meeting_service.py` (new) | service | CRUD | `api/src/services/daily_service.py` | exact |
| `api/src/services/calendar_feed_service.py` (new) | service | request-response | `api/src/core/security.py` l.180-190 (api token sha256) + `daily_service` | role-match |
| `api/src/services/notification_service.py` (mod: 5 reasons) | service | event-driven | itself l.29-48 | exact |
| `api/src/services/telegram_outbox_service.py` (mod) | service | event-driven | itself (`dm_input`, `quiet_end`) | exact |
| `api/src/services/user_service.py` (mod: timezone write) | service | CRUD | itself, `telegram_handle` param (l.217) | exact |
| `api/src/schemas/meeting.py` (new) | schema | request-response | `api/src/schemas/daily.py` | exact |
| `api/src/schemas/user.py`, `signin.py` (mod) | schema | request-response | `schemas/user.py` l.20-34 | exact |
| `api/src/api/v1/meetings.py` (new) | controller | request-response | `api/src/api/v1/daily.py` | exact |
| `api/src/api/v1/calendar_feed.py` (new, public .ics) | controller | request-response (public, rate-limited) | `api/src/api/v1/csp_report.py` | role-match |
| `GET /api/v1/meta/timezones` (new route, A14) | controller | request-response (public, no DB) | `api/src/api/v1/health.py` | role-match |
| `api/src/main.py` (mod: routers, `_DropTokenPaths`) | config | - | itself | exact |
| `api/src/mcp_server/tools/meetings.py` (new) | MCP tool | request-response | `api/src/mcp_server/tools/daily.py` | exact |
| `api/src/worker/jobs.py` (mod: `meeting_notify`, prune) | job | batch/event-driven | `jobs.daily_reminder` l.85-97 | exact |
| `api/src/worker/scheduler.py` (mod: `minute_key`, JOBS, `Job.quiet`) | config/job | batch | `half_hour_key` l.179-186, JOBS l.239-269 | exact |
| `api/src/cli.py` (mod: `meetings-doc-note`) | utility | CRUD | itself (token create commands) | exact |
| `api/alembic/versions/0020_calendar.py` (new) | migration | - | `api/alembic/versions/0019_daily.py` | exact |
| `api/src/tests/conftest.py` (mod: append-only triggers) | test | - | itself l.115-135 | exact |
| `api/src/tests/test_forced_change.py` (mod: `ALLOWED_FOR_PENDING`) | test | - | itself l.24 | exact |
| `docs/adr/0025-meeting-calendar.md` (new) | docs | - | latest `docs/adr/0024-*.md` | exact |
| `ui/src/shared/lib/timeZone.ts` (new) | utility | transform | `ui/src/entities/Daily/lib/teamTime.ts` | exact |
| `ui/src/shared/api/getErrorCode.ts` (mod) | utility | - | itself l.163-174 | exact |
| `ui/src/shared/const/router.ts` (mod: `getRouteMeetings`) | config | - | `getRouteDaily` l.78-85 | exact |
| `ui/src/entities/TimeZone/` (new) | entity | request-response | `ui/src/entities/Daily/` (barrel + cacheTags) | role-match |
| `ui/src/entities/Meeting/` (new) | entity | CRUD | `ui/src/entities/Daily/` | exact |
| `ui/src/entities/User`, `entities/Notification` (mod) | entity | - | `entities/Notification/model/types.ts` l.27-37 | exact |
| `ui/src/features/RsvpMeeting/`, `EditMeeting/`, `ManageOccurrence/`, `EditMeetingPrefs/`, `SubscribeCalendar/` (new) | feature | CRUD | `ui/src/features/PostDaily/`, `features/UserAdminActions/GitHubHandleModal.tsx` | role-match |
| `ui/src/features/EditProfile`, `RegisterAccount`, `UserAdminActions` (mod: zone field, `TimeZoneModal`) | feature | CRUD | `features/UserAdminActions/GitHubHandleModal.tsx` | exact |
| `ui/src/widgets/MeetingList/`, `widgets/OccurrenceDrawer/` (new) | widget | read | `ui/src/widgets/DailyFeed/` (`DayNavigator`, `DailyDayView`) | exact |
| `ui/src/widgets/MyWork` (mod: Upcoming meetings card) | widget | read | `widgets/MyWork/YourDailyCard.tsx` | exact |
| `ui/src/widgets/Sidebar/Sidebar.tsx`, `ui/src/app/providers/router/AppRouter.tsx` (mod) | config | - | Daily entries (Sidebar l.92, AppRouter l.73-125) | exact |
| `ui/src/pages/MeetingsPage/` (new) | page | read + URL state | `ui/src/pages/DailyPage/` | exact |
| `ui/src/pages/SettingsPage`, `MyWorkPage` (mod) | page | - | themselves | exact |

## Pattern Assignments

### `api/src/core/timezones.py` (pure validator)
**Analog:** `api/src/core/tz_codes.py` (l.1-30). Copy: module docstring stating "Pure: no I/O and no service import", `from .errors import UnprocessableError`, compiled constants at top, ASCII check before any case work, error detail that never echoes the value.
```python
from __future__ import annotations
import re
from .errors import UnprocessableError
TZ_CODE_RE = re.compile(r"TZ-([A-Z]+)-([0-9]{2,3})")
MAX_CODE_LEN = 32
```
Raise `UnprocessableError("invalid_timezone", "...", extra={"field": "timezone"})` (same `extra` form as `ConflictError("stale_daily", ..., extra={"revision": None})`, `daily_service.py` l.336). `ACCEPTED` frozenset built once at import (RESEARCH Pattern 1, l.401-435).

### `api/src/core/recurrence.py`, `meeting_time.py`, `ics.py` (pure)
**Analog:** `api/src/core/cycle_calendar.py` (zone-aware date math) and `daily_service._tz()/due_at()` (l.50-68): `ZoneInfo(settings.TEAM_TZ)`, `now: datetime | None = None` injectable clock, return aware UTC. Use RESEARCH Pattern 2 (l.437-466) for fold=0 expansion. Frozen `@dataclass` for `Occurrence` (daily_service uses `@dataclass` views, l.118).

### `api/src/models/meeting.py`
**Analog:** `api/src/models/daily.py` (whole file, 82 lines).
```python
from ..core.types import UTCDateTime
from .base import Base

def _utcnow() -> datetime:
    return datetime.now(UTC)

class DailyPost(Base):
    __tablename__ = "daily_posts"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    __table_args__ = (
        UniqueConstraint("user_id", "day", name="uq_daily_posts_user_day"),
        Index("ix_daily_posts_day", "day"),
        {"sqlite_autoincrement": True},
    )
```
Rules carried over: every timestamp `UTCDateTime`, constraint/index names identical to the migration (alembic check clean), no relationships (batched queries), CHECK enums as `CheckConstraint("kind IN (...)", name="ck_...")` (l.77-80), child FKs `ondelete="CASCADE"` (l.69-74). Register in `models/__init__.py`.

### `api/src/services/meeting_service.py`
**Analog:** `api/src/services/daily_service.py`.
- Docstring rule (l.9-11): "Services flush, adapters commit. This module imports only `core`, `models`, `authz` and `sqlalchemy` at the top, never another service." Keep it so the worker/MCP can import it.
- Imports (l.14-28): `from ..core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError`.
- Write shape (l.293-336): keyword-only args `(db, *, actor, ..., now=None)`, `actor.is_system` guard first, validate, then optimistic `revision` check raising `ConflictError(code, msg, extra={...})`, then `await db.flush()` (l.386). Lead gating via `authz.require_lead(actor)` (`services/authz.py` l.29). The `meeting_changes` row inserted in the same flush (D-11).
- Query-string parsers: strict regex then `date.fromisoformat`, bounded `MIN_DAY/MAX_DAY` -> 422 (l.39-47, 579-593).

### `api/src/services/calendar_feed_service.py`
**Analog:** `api/src/core/security.py` l.180-190 — "Return (raw_token, sha256_hex). Raw token is shown ONCE; hash is stored." Reuse that generator/hash pairing; revocation = delete/rotate row.

### `api/src/services/notification_service.py` (mod)
**Analog:** itself l.29-48: add the five meeting reason constants, extend `EVENTLESS_REASONS` frozenset (mirrors the DB CHECK), `notify_user` refuses unknown reasons with `ValueError`.

### `api/src/schemas/meeting.py`
**Analog:** `api/src/schemas/daily.py` — Pydantic response models plus snake_case builder functions (`daily_post(view)`, `my_daily_response(view)`) the adapter calls; export models from `schemas/__init__.py`. Field caps as loose `Field(max_length=...)`, real validation in the service (`schemas/user.py` l.24-34 comment pattern).

### `api/src/api/v1/meetings.py`
**Analog:** `api/src/api/v1/daily.py` (l.1-60).
```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import DailyPost, DailyPut
from ...schemas.daily import daily_post
from ...services import daily_service   # imported whole: handler names never shadow
router = APIRouter()

@router.get("/daily/me", response_model=MyDailyResponse)
async def get_my_daily(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return my_daily_response(await daily_service.my_post(db, actor=current_user))
```
Handlers commit; handler names drive generated RTK hook names (docstring l.10-12), so name them distinctly (`list_meetings`, `put_meeting_rsvp`, ...). Tag `meetings`.

### `api/src/api/v1/calendar_feed.py` (public .ics) and `/meta/timezones`
**Analog:** `api/src/api/v1/csp_report.py` l.95-125: `include_in_schema=False`, stacked `@limiter.limit(...)` with a custom `key_func` (use a hashed-token key, A12), returns raw `Response`. Order comment (WR-30) applies: per-key limit closest to the function. `/meta/timezones`: copy `health.py` (no DB dependency) and set `Cache-Control: public, max-age=86400` on the `Response`.

### `api/src/mcp_server/tools/meetings.py`
**Analog:** `api/src/mcp_server/tools/daily.py` l.17-80.
```python
from mcp.types import ToolAnnotations
from ...core.db import SessionLocal
from ...services import daily_service
from ..auth import _actor
from ..serializers import _UI_URL, untrusted, unwrap_untrusted
from ..server import mcp, mcp_adapter

@mcp.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=False))
@mcp_adapter
async def post_daily(...): ...
```
`upcoming_meetings` is read-only: `ToolAnnotations(read_only_hint=True)`. Wrap people-written text (title, description, notes) in `untrusted(...)`. Watch the 36-tool cap / lock test (RESEARCH Q10).

### `api/src/worker/jobs.py` + `scheduler.py`
**Analog:** `jobs.daily_reminder` (l.85-97: query, loop roster, `notification_service.notify_user(db, user_id=..., reason=..., link=...)`, flush only) and scheduler:
```python
def half_hour_key(now: datetime) -> str:
    at = now.astimezone(UTC)
    return f"{at:%Y-%m-%dT%H}:{'30' if at.minute >= 30 else '00'}Z"

async def _half_hour_keys(_db, now): return [half_hour_key(now)]

"daily_reminder": Job(name="daily_reminder", kind="db", run=_run_daily_reminder,
    periods=_daily_reminder_keys, enabled=_daily_reminder_on, needs="daily_reminder_enabled"),
```
Add `minute_key` alongside `half_hour_key`, a `_run_meeting_notify(db, *, period_key, now)` wrapper that ignores stale periods (copy `_run_daily_reminder` l.157-161), and the JOBS entry. Prune additions go into `jobs.prune` (l.100). Use RESEARCH Pattern 4 (l.472-493) for the ledger-first transaction.

### `api/alembic/versions/0020_calendar.py`
**Analog:** `api/alembic/versions/0019_daily.py`.
- Notifications CHECK rebuild: copy `_CHECK_PREV`/`_CHECK_DAILY` + `_rebuild_notifications(check)` + `_notifications_sequence` (l.63-117) verbatim; new `_CHECK_CALENDAR` keeps every 0019 reason and adds the five meeting ones; `_CHECK_PREV` = 0019's `_CHECK_DAILY`.
- Append-only triggers for `meeting_changes` (l.170-179):
```python
op.execute(
    "CREATE TRIGGER team_settings_changes_no_update "
    "BEFORE UPDATE ON team_settings_changes "
    "BEGIN SELECT RAISE(ABORT, 'team_settings_changes is append-only'); END;"
)
```
- Tables via `op.create_table(... sa.DateTime(timezone=True) ..., sqlite_autoincrement=True)`; `users.timezone` and the two `outbound_telegram` columns as plain `op.add_column` (A7). Keep the revision number in one constant (D-40).

### `api/src/tests/conftest.py` (mod)
**Analog:** itself l.115-135: add `meeting_changes_no_update/no_delete` to the trigger-name tuple and `_APPEND_ONLY_DDL` (`CREATE TRIGGER IF NOT EXISTS ...`).

### `ui/src/shared/lib/timeZone.ts`
**Analog:** `ui/src/entities/Daily/lib/teamTime.ts` l.36-60: `Intl.DateTimeFormat(..., { timeZone: tz || undefined })` inside `try/catch` falling back to the browser zone; `formatToParts`. Move `teamZoneLabel` here and re-export it from `entities/Daily/index.ts` unchanged (U4). Copy the colocated `teamTime.test.ts` style.

### `ui/src/entities/Meeting/` and `entities/TimeZone/`
**Analog:** `ui/src/entities/Daily/index.ts` + `api/cacheTags.ts`.
```ts
import './api/cacheTags'
export { useGetMyDailyQuery, usePutMyDailyMutation } from '@/shared/api'   // generated, re-exported via barrel
export type { DailyPost } from '@/shared/api'

trackerApi.enhanceEndpoints({ endpoints: {
  getMyDaily: { providesTags: ['Daily'] },
  putMyDaily: { invalidatesTags: (result) => (result ? ['Daily', 'team', 'reports'] : []) },
}})
```
Only successful writes invalidate. Structure: `api/`, `lib/`, `model/types.ts`, `ui/` (see `entities/TzItem`). Run `npm run codegen` after the routes land.

### Features (`RsvpMeeting`, `EditMeeting`, `ManageOccurrence`, `EditMeetingPrefs`, `SubscribeCalendar`, `TimeZoneModal`)
**Analog:** `ui/src/features/UserAdminActions/GitHubHandleModal.tsx` l.1-40 (Modal + AntD Form, `App` for messages, `errorMessage, getErrorCode` from `@/shared/api`, a `FIELD_CODES` set mapping server codes under fields instead of toasts) and `ui/src/features/PostDaily/PostDailyForm.tsx` (revision/stale handling). `SubscribeCalendar` reveal-once: `features/UserAdminActions/SignInLinkReveal.tsx`.

### Widgets / page
- `widgets/MeetingList` week navigator: `ui/src/widgets/DailyFeed/DayNavigator.tsx`; list: `DailyDayView.tsx`.
- `widgets/MyWork` card: `widgets/MyWork/YourDailyCard.tsx`.
- `pages/MeetingsPage`: `ui/src/pages/DailyPage/DailyPage.tsx` (useSearchParams URL state validated by regex before reaching the server, `useDocumentTitle`, `APP_NAME`); `index.ts` named export.
- Routing: `AppRouter.tsx` l.73-74 `lazyWithRetry(() => import('@/pages/DailyPage').then((m) => ({ default: m.DailyPage })))`, l.122-125 route; Sidebar l.92 `{ key: getRouteDaily(), icon: <CarryOutOutlined />, label: 'Daily' }` -> add Meetings after it.

## Shared Patterns

### Errors
**Source:** `api/src/core/errors.py` (`UnprocessableError`, `ConflictError`, `ForbiddenError`, `NotFoundError`, with `extra={...}`). **Apply to:** all services/pure validators. UI side: add codes to `ui/src/shared/api/getErrorCode.ts` copy map (l.163-170 daily block form) and `VALIDATION_FIELD_CODE` (l.174) for `timezone`.

### Auth
**Source:** `core/deps.get_current_user` (REST), `mcp_server/auth._actor` (MCP), `services/authz.require_lead` (lead-only writes). Public routes (feed, meta/timezones) must be listed in `test_forced_change.ALLOWED_FOR_PENDING` (l.24) and CLAUDE.md public list.

### Transactions
Services flush, adapters (REST handlers, MCP tools, worker runner) commit (`daily_service.py` l.9; `api/v1/daily.py` l.8).

### Append-only audit tables
Migration trigger pair + conftest mirror (see 0020 and conftest sections).

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `api/src/core/ics.py` | pure renderer | No RFC 5545 output exists; use RESEARCH Q7 (escape, 75-octet fold, CRLF) |
| `api/src/core/recurrence.py` expansion core | pure | No recurrence logic exists; use RESEARCH Pattern 2 |

## Metadata
**Analog search scope:** `api/src/{core,models,services,schemas,api/v1,mcp_server/tools,worker,tests}`, `api/alembic/versions`, `ui/src/{shared,entities,features,widgets,pages,app}`
**Files scanned:** ~25
**Pattern extraction date:** 2026-11-09
