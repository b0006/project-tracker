# Phase 5: Team Docs and Architecture Space - Pattern Map

**Mapped:** 2026-11-08
**Files analyzed:** 34 (new + modified)
**Analogs found:** 31 / 34

Note: the working directory is not a git repo, so the tracked-source check (`git ls-files`) could not run. Every analog below is a hand-written source file under `api/src` or `ui/src`. None is a generated file or a mirror. The one exception is `ui/src/shared/api/generated/trackerApi.ts`, which is codegen output and must never be edited by hand.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `api/alembic/versions/0013_docs.py` | migration | DDL | `api/alembic/versions/0011_reports_and_mentions.py` | exact (new tables + append-only triggers) |
| `api/src/models/doc.py` | model | CRUD | `api/src/models/report.py` | exact (mutable row + append-only versions) |
| `api/src/models/__init__.py` (export) | config | - | existing barrel | modify |
| `api/src/schemas/doc.py` (+ `schemas/__init__.py`) | schema | request-response | `api/src/schemas/report.py` (`ReportSaveRequest` with `revision`) | exact |
| `api/src/core/doc_outline.py` | utility (pure) | transform | `api/src/core/report_format.py` / `core/ticket_keys.py` (pure core modules) | role-match |
| `api/src/services/docs_service.py` | service | CRUD + batch sync + search | `api/src/services/report_service.py` (revision, lead checks) + `search_service.py` (FTS) | exact |
| `api/src/api/v1/docs.py` + `api/v1/__init__.py` | route | request-response | `api/src/api/v1/reports.py` | exact |
| `api/src/mcp_server/tools/docs.py` (+ `tools/__init__.py`) | MCP tool | request-response | `api/src/mcp_server/tools/reports.py` | exact |
| `api/src/mcp_server/tools/tickets.py` (search scope) | MCP tool | request-response | itself | modify |
| `api/src/worker/scheduler.py` (`JOBS["docs_sync"]`) + `worker/jobs.py` | job | batch | `JOBS["prune"]` / `jobs.prune` | exact |
| `api/src/core/config.py` (`DOCS_SOURCE_DIR`) | config | - | `Settings` class line 27 | modify |
| `api/src/services/team_query_service.py` (`spec_progress` + docs) | service | read | itself, lines 298-323 | modify |
| `api/src/api/v1/ticket_responses.py` (`doc_links`) | route helper | read | itself, `ticket_response` line 56 | modify |
| `api/src/tests/conftest.py` | test fixture | DDL mirror | `_FTS_DDL` / `_APPEND_ONLY_DDL`, lines 42-100 | modify |
| `api/src/tests/test_docs*.py`, `test_doc_outline.py` | test | - | `api/src/tests/test_reports.py` (stale_draft at 219, 269, 327) | exact |
| `api/src/tests/test_mcp.py` (29 names, `<= 30`) | test | - | itself, lines 317-318 | modify |
| `api/Dockerfile`, `deploy/scripts/deploy.sh`, `deploy/compose.yml` | config | build | existing files | modify |
| `docs/adr/0019-mcp-tool-budget-30.md` | doc | - | `docs/adr/0016-*.md` | role-match |
| `ui/src/entities/Doc/` (index, api/cacheTags, model/types, lib/buildTree, ui/DocStatusTag, RepoTag, DocLinkRow) | entity | request-response | `ui/src/entities/Report/` | exact |
| `ui/src/shared/api/rtkApi.ts` (tagTypes) + `ui/openapi-config.mjs` (filter) | config | - | rtkApi.ts line 141; openapi-config.mjs `filterEndpoints` | modify |
| `ui/src/shared/lib/docAnchor.ts` (+ test, `docAnchor.cases.json`) | utility (pure) | transform | `ui/src/shared/lib/formatAge.ts` + `.test.ts` | role-match |
| `ui/src/shared/ui/Markdown/Markdown.tsx` (docs mode) | component | render | itself | modify |
| `ui/src/features/MarkdownEditor/MarkdownEditor.tsx` (`attachments` prop) | component | - | itself, Props lines 16-26 | modify |
| `ui/src/widgets/DocsTree/` | widget | read | `ui/src/widgets/TeamView/SpecProgressPanel.tsx` (own query, Skeleton/Alert/Empty) | role-match |
| `ui/src/widgets/DocView/` | widget | read | `SpecProgressPanel.tsx` + `ui/src/pages/TicketPage` layout | role-match |
| `ui/src/widgets/TicketDocLinks/` | widget | read | `ui/src/widgets/DevelopmentPanel` | role-match |
| `ui/src/features/EditDoc/` | feature | CRUD (optimistic revision) | `ui/src/features/EditReport/` (`ReportEditor.tsx`, `ReportAlerts.tsx`) | exact |
| `ui/src/features/DocHistory/` | feature | read + restore | none close (drawer list) | no analog |
| `ui/src/features/DocComments/` | feature | CRUD | `ui/src/features/CommentForm` + `ui/src/widgets/CommentsFeed` | role-match |
| `ui/src/pages/DocsPage/` (lazy) | page | routing | `ui/src/pages/ReportPage/` | role-match |
| `ui/src/shared/const/router.ts` (`getRouteDoc`, `getRouteNewDoc`) | config | - | `getRouteReport` / `getRouteTeamReport`, lines 44-48 | exact |
| `ui/src/app/providers/router/AppRouter.tsx` | config | routing | lines 63-95 | modify |
| `ui/src/widgets/Sidebar/Sidebar.tsx` (Docs item) | widget | - | line 82 Report item | exact |
| `ui/src/shared/api/getErrorCode.ts` (`stale_doc`, `doc_read_only`, ...) | config | - | `stale_draft` entry, lines 48-49 | exact |
| `ui/src/widgets/TeamView/SpecProgressPanel.tsx` (Architecture link) | widget | read | itself | modify |

## Pattern Assignments

### `api/alembic/versions/0013_docs.py` (migration)
**Analog:** `api/alembic/versions/0011_reports_and_mentions.py`
- Header (lines 18-35): `revision = "0013"`, `down_revision = "0012"`, `from alembic import op`, `import sqlalchemy as sa`. Docstring says "No batch mode" because only new tables are added.
- Tables use `sa.DateTime(timezone=True)` and `sa.JSON()`, plus named `sa.UniqueConstraint(..., name="uq_...")`. FKs have no `ondelete`.
- Append-only triggers (lines 74-83), copy them for `doc_page_versions`:
```python
op.execute(
    "CREATE TRIGGER weekly_report_submissions_no_update "
    "BEFORE UPDATE ON weekly_report_submissions "
    "BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;"
)
```
- Downgrade (lines 90-96): `DROP TRIGGER IF EXISTS ...`, then the indexes, then the tables in reverse order.
- FTS5: add `doc_sections_fts` plus AI/AD/AU triggers with the same shape as `tickets_fts` in `api/src/tests/conftest.py` lines 42-70 (external content, `INSERT INTO x_fts(x_fts, rowid, ...) VALUES('delete', ...)` on delete and update).

### `api/src/models/doc.py` (model)
**Analog:** `api/src/models/report.py` (lines 1-65)
```python
from sqlalchemy import JSON, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..core.types import UTCDateTime
from .base import Base

def _utcnow() -> datetime: return datetime.now(UTC)

revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
ticket_refs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
__table_args__ = (UniqueConstraint("user_id", "cycle_id", name="uq_weekly_reports_user_cycle"),)
```
- The module docstring states that the table is append-only, that only the service writes it, and that the constraint names match the migration exactly (so `alembic check` stays clean). Use the same docstring for `DocPageVersion`. No relationships.

### `api/src/schemas/doc.py`
**Analog:** `api/src/schemas/report.py` lines 68-76
```python
class ReportSaveRequest(BaseModel):
    done: str = Field(max_length=_FIELD_MAX)
    ...
    revision: int
```
The doc save request takes `revision: int` the same way. Export every new model through `schemas/__init__.py`, because `api/v1/reports.py` imports them from `...schemas`.

### `api/src/services/docs_service.py`
**Analogs:** `api/src/services/report_service.py`, `api/src/services/search_service.py`
- Imports (report_service line 39 and line 51): `from ..core.errors import ConflictError, NotFoundError, UnprocessableError` and `from .authz import Actor, require_lead`.
- Revision check (lines 518-522), renamed for docs and with `extra`:
```python
def _check_revision(report: WeeklyReport, revision: int) -> None:
    if revision != report.revision:
        raise ConflictError(
            "stale_draft", "This draft changed somewhere else. Reload it to get the latest version."
        )
```
  → `ConflictError("stale_doc", "Someone else saved this page. Reload to see their version.", extra={"revision": page.revision})` (`extra` is described in `core/errors.py:36-58`).
- Load-or-404 (lines 504-508): `report = await db.get(...)`, then `if report is None ...: raise NotFoundError("not_found", "...")`.
- Lead-first order (line 694): `require_lead(actor)` comes before any existence lookup. The full order is listed in RESEARCH Pattern 1.
- The service only flushes. The adapters commit.
- FTS query (search_service lines 78-83): reuse `search_service.fts_escape(q)` and append `*` for prefix matches. Do not write a new escaper.

### `api/src/api/v1/docs.py` + register in `api/v1/__init__.py`
**Analog:** `api/src/api/v1/reports.py` (lines 1-60)
```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (...)
from ...services import report_service   # imported whole so handler names never shadow
router = APIRouter()
```
- Handler names become the generated hook names (`useGetMyReportQuery`), so they must not collide with hand-written endpoints.
- Every handler that writes commits.
- Register with `router.include_router(docs.router, prefix="/docs", tags=["docs"])`, following `api/v1/__init__.py` lines 24-32. Declare `/docs/search` and `/docs/tree` before the `{path:path}` splat route.

### `api/src/mcp_server/tools/docs.py`
**Analog:** `api/src/mcp_server/tools/reports.py`
```python
from mcp.types import ToolAnnotations
from ...core.db import SessionLocal
from ...services import report_service
from ..auth import _actor
from ..serializers import UNTRUSTED_CLOSE, UNTRUSTED_OPEN, untrusted
from ..server import ToolError, mcp, mcp_adapter

@mcp.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=False))
@mcp_adapter
async def draft_weekly_report(...) -> dict[str, Any]:
    async with SessionLocal() as db:
        me = await _actor(db)
        view = await report_service.draft_for(...)
        await db.commit()
```
- Wrap user text with `untrusted()` (`serializers.py:112`). Use `_unwrap` (reports.py, the function after `_RULES`) when a client echoes a body back to `save_doc`.
- Read-only tools set `read_only_hint=True`. For `save_doc`, copy the preview/confirm docstring style of `submit_weekly_report`.
- Import the new module in `tools/__init__.py`. Update `test_mcp.py` lines 317-318 to `== 29` and `<= 30`.

### `docs_sync` job
**Analog:** `api/src/worker/scheduler.py` lines 139-146 and 194-198, `api/src/worker/jobs.py` `prune` (lines 69-80)
```python
async def _today_key(_db, now) -> list[str]: return [now.astimezone(cycle_service._tz()).date().isoformat()]
async def _run_prune(db, *, period_key, now): await jobs.prune(db, now=now)
"prune": Job(name="prune", kind="db", run=_run_prune, periods=_today_key),
```
- `docs_sync` is a `kind="db"` job. Its `periods` function returns `[sha256(bundle)[:12]]`. The job body only flushes, and the scheduler commits the claim and the work together (jobs.py docstring lines 1-9).

### `api/src/tests/conftest.py`
Add the `doc_sections_fts` DDL and triggers to `_FTS_DDL` (lines 42-70). Add `doc_page_versions_no_update` / `_no_delete` to `_APPEND_ONLY_TRIGGERS` and `_APPEND_ONLY_DDL` (lines 75-87). Both lists already run after `create_all` in `_init_db`, and `_truncate` already drops and recreates the triggers.

### `team_query_service.spec_progress` (modify)
Lines 298-323 build `SpecRow(label, closed, total)`. Add a `docs` field: run one query over non-archived `doc_pages` and match their labels with the same `json_each` + `json_type == 'array'` guard (lines 306-316). Then sort plain pages first, then ADRs by path.

### `ticket_responses.ticket_response` (modify)
`ticket_response(db, t)` at line 56 is the single place ticket reads are assembled. Call `docs_service.resolve_doc_links` there. Also add `doc_links` to `entities/Ticket` model types by hand (UI-SPEC).

### `ui/src/entities/Doc/`
**Analog:** `ui/src/entities/Report/index.ts` + `api/cacheTags.ts`
```ts
import './api/cacheTags'
export type { ... } from './model/types'
export { useGetMyReportQuery, useSaveReportMutation, ... } from '@/shared/api'
```
cacheTags pattern (copy the structure and set the Doc tags):
```ts
import { trackerApi } from '@/shared/api'
trackerApi.enhanceEndpoints({
  endpoints: {
    submitReport: { invalidatesTags: (result) => (result?.applied ? ['reports', 'team'] : []) },
    regenerateReport: { invalidatesTags: ['reports', 'team'] },
  },
})
```
- Add `'Doc', 'DocTree', 'DocHistory', 'DocComments'` (or the generated `'docs'` tag) to `rtkApi.ts` `tagTypes` (line 141). Add `'docs'` to the `filterEndpoints` list in `ui/openapi-config.mjs`. Then run `npm run codegen`.
- `DocStatusTag` copies `entities/Report/ui/ReportStatusTag`.

### `ui/src/features/EditDoc/`
**Analog:** `ui/src/features/EditReport/` (`ReportEditor.tsx`, `ReportAlerts.tsx`, `EditReport.test.tsx`). Use the same revision handoff (send the revision you loaded, take the returned one) and the same stale alert pattern (`ReportAlerts`). Use `features/MarkdownEditor` with `attachments={false}`. The new optional prop defaults to `true`, next to the existing `mentions?` prop (MarkdownEditor.tsx lines 16-26).

### `ui/src/widgets/DocsTree`, `DocView`, `TicketDocLinks`
**Analog:** `ui/src/widgets/TeamView/SpecProgressPanel.tsx`
```tsx
import { Alert, Button, Card, Empty, Flex, Progress, Skeleton, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { progressFill, useSpecProgressQuery, type SpecProgressRow } from '@/entities/Team'
import { getRouteBoard } from '@/shared/const/router'
// error:  <Alert title="Couldn't load spec progress." action={<Button onClick={() => void refetch()}>Reload specs</Button>} />
// empty:  <Empty description="No spec labels yet. ..." />
```
Each widget owns its own query and its own loading, error and empty states. Imports only go down the layers (widget → feature/entity/shared).

### `ui/src/shared/ui/Markdown/Markdown.tsx` (modify)
The current shape is `react-markdown` + `remarkGfm` + `rehypeSanitize`, with a `components` override for `a`, `p`, `li` and `img`, and `autolinkTickets`. Add the docs-mode props (heading-id plugin placed after `rehypeSanitize`, a heading-link slot passed in as a prop, and in-app `<Link>` for `/docs/` hrefs instead of `target="_blank"`). `shared` must not import from any higher layer.

### Routes, sidebar, errors
- `shared/const/router.ts` lines 44-48: `getRouteTeamReport = (cycle?) => cycle ? \`${RoutePaths.teamReport}?cycle=${encodeURIComponent(cycle)}\` : RoutePaths.teamReport`. Copy it for `getRouteDoc(path, anchor?)` and `getRouteNewDoc({spec, path})`.
- `AppRouter.tsx` line 75: `<Route path={getRouteReport()} element={<ReportPage />} />`. Add `/docs` and `/docs/*` with a lazy `DocsPage`. Lead-only screens are wrapped in `RequireLead` (lines 76-85).
- `Sidebar.tsx` line 82: `{ key: getRouteReport(), icon: <FileTextOutlined />, label: 'Report' }`. Add a Docs item. Update `Sidebar.test.tsx` line 75.
- `getErrorCode.ts` lines 48-49: add `stale_doc`, `doc_read_only` and the other doc validation codes as entries in the same map.

## Shared Patterns
- **Authz:** `require_lead(actor)` from `services/authz.py`, called first in the service and never in the adapter. REST adds `Depends(get_current_user)`, MCP uses `_actor(db)`.
- **Errors:** `ConflictError` / `NotFoundError` / `UnprocessableError(code, message, extra=)` from `core/errors.py`. The UI copy is keyed by code in `getErrorCode.ts`.
- **Commit boundary:** services flush, REST handlers and MCP tools commit, and DB jobs are committed by the scheduler.
- **Append-only:** DB triggers in the migration, mirrored in `conftest.py`.
- **Untrusted text over MCP:** `serializers.untrusted()`.
- **Codegen:** after any route or schema change, run `python -m src.export_openapi openapi.json`, then `npm run codegen`. CI fails on any diff.

## No Analog Found
| File | Reason |
|---|---|
| `api/src/core/doc_outline.py` (markdown-it-py outline, slugger, front matter, link rewrite) | No markdown parsing on the server yet. Use RESEARCH Pattern 2 and the anti-patterns list |
| `ui/src/features/DocHistory/` | No version-history UI exists. Build it from an AntD Drawer + List and follow the UI-SPEC |
| Docs bundling in `api/Dockerfile` / `deploy.sh` | The image has no repo-content bundle yet. Use the D-02 mechanism from RESEARCH |

## Metadata
**Analog search scope:** `api/src/{models,schemas,services,api/v1,mcp_server,worker,core,tests}`, `api/alembic/versions`, `ui/src/{entities,features,widgets,pages,shared,app}`, `ui/openapi-config.mjs`
**Files scanned:** ~30
