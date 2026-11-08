# Phase 4: GitHub Automation and Background Worker - Pattern Map

**Mapped:** 2026-11-07
**Files analyzed:** ~60 (new + modified, backend, UI, deploy, tests, docs)
**Analogs found:** 52 / ~60 (no analog: worker loop/heartbeat, github_client, HMAC receiver core, load test)

All analog paths below are git-tracked source (verified with `git ls-files`; no mirrors).

## File Classification

### Backend (api/)

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/alembic/versions/0012_github_and_worker.py` (new) | migration | batch/DDL | `api/alembic/versions/0011_reports_and_mentions.py` | exact |
| `api/src/models/{scheduled_run,github_delivery,ticket_git_link,github_unmapped_account}.py` (new) + `models/__init__.py` | model | CRUD | `api/src/models/notification.py` | exact |
| `api/src/models/user.py`, `models/notification.py` (mod: github_login/github_user_id/is_system; nullable event_id + link) | model | CRUD | itself | exact |
| `api/src/api/v1/github_webhook.py` (new, public, `include_in_schema=False`) | route | request-response (raw body) | `api/src/api/v1/csp_report.py` | exact |
| `api/src/api/v1/github.py` (new, lead-only status/deliveries/resync/unmapped, `GET /system/jobs`) | route | request-response | `api/src/api/v1/reports.py` lines 116-140 | exact |
| `api/src/api/v1/tickets.py` (mod: `GET /tickets/{ref}/development`, `pr` summary on list rows) | route | request-response | itself + `ticket_responses.py` | exact |
| `api/src/api/v1/users.py` (mod: github_login + invite on POST/PATCH) | route | CRUD | itself | exact |
| `api/src/api/v1/__init__.py` (mod) | config | - | itself lines 3-39 | exact |
| `api/src/main.py` (mod: nothing needed for limiter since route has no `@limiter.limit`; error handler unchanged) | config | - | itself lines 104-115 | exact |
| `api/src/core/config.py` (mod: GITHUB_*, WORKER_* + guard) | config | - | itself lines 85-96 | exact |
| `api/src/core/github_keys.py` (new, pure) | utility | transform | `api/src/core/report_format.py` / `core/ticket_keys.py` | role-match |
| `api/src/services/github_parser.py` (new, pure Pydantic `extra="ignore"`) | utility | transform | `api/src/schemas/*` Pydantic models | partial |
| `api/src/services/github_service.py` (new, flush-only) | service | CRUD + transform | `api/src/services/report_service.py` / `cycle_service.py` | role-match |
| `api/src/services/notification_service.py` (new, `notify_user`) | service | event-driven | `api/src/services/event_logger.py` lines 39-70 | exact |
| `api/src/services/ticket_service.py` (mod: `event_extra` on `update_ticket`) | service | CRUD | itself lines 204-218 | exact |
| `api/src/services/team_query_service.py`, `report_service.py`, `user_service.py`, `auth_service.py` (mod: PR slots, GitHub facts, `is_system` exclusions, login refusal) | service | CRUD | themselves | exact |
| `api/src/schemas/github.py` (new), `schemas/team.py`, `schemas/ticket.py`, `schemas/user.py`, notification schema (mod) | model (schema) | - | `api/src/schemas/team.py` lines 60,96,151 | exact |
| `api/src/worker/__main__.py`, `loop.py`, `inbox.py`, `scheduler.py`, `jobs.py`, `health.py` (new) | adapter (owns commit) | event-driven / batch | `api/src/cli.py` (adapter using `SystemActor`, commits) | partial |
| `api/src/worker/runners.py` (new: network then short txns) | adapter | request-response (outbound) | `api/src/cli.py` lines 36-55 | partial |
| `api/src/integrations/github_client.py` (new, httpx) | utility | request-response (outbound) | none | no analog |
| `api/src/cli.py` (mod: `github-reconcile [--ticket]`) | adapter | batch | itself lines 59-99 | exact |
| `api/src/mcp_server/tools/github.py` (new: `ticket_dev_status`, `link_pr`) + `tools/__init__.py` | adapter (MCP) | request-response | `api/src/mcp_server/tools/cycles.py` | exact |
| `api/pyproject.toml` / `uv.lock` (httpx to main deps) | config | - | itself | exact |

### Tests

| File | Role | Analog | Match |
|---|---|---|---|
| `api/src/tests/test_forced_change.py` (mod) | test | itself lines 24-32 `ALLOWED_FOR_PENDING` | exact |
| `api/src/tests/test_authz_matrix.py` (mod) | test | itself `LEAD_ONLY_REST` / `LEAD_ONLY_MCP` | exact |
| `api/src/tests/test_mcp.py` (mod: `GITHUB_TOOLS`, len 25) | test | itself lines 298-315 | exact |
| `api/src/tests/test_mcp_setup_doc.py` (unchanged code; `_docs/MCP-SETUP.md` gains both tools, `link_pr` not auto-approved) | test | itself lines 36-62 | exact |
| `api/src/tests/test_migrations.py` (mod: `HEAD = "0012"`, 0012 up/down test) | test | itself `test_0009_upgrade_from_0008_state_keeps_rows_and_triggers` | exact |
| `api/src/tests/conftest.py` (mod: notifications CHECK if mirrored, `_truncate` new tables, `github` system user row seed) | test fixture | itself lines 75-140 | exact |
| `api/src/tests/test_layering.py` (mod: allow `notification_service` as 2nd Notification writer) | test | itself lines 100-113 | exact |
| `api/src/tests/test_settings_guard.py` (mod: short webhook secret) | test | itself | exact |
| `api/src/tests/test_github_*.py`, `test_worker_*.py` (new) + `tests/fixtures/github/*.json` | test | `test_csp_report.py` (public route), `test_reports_draft.py` (service), `test_cycle_invariants.py` | role-match |
| `api/src/tests/load/test_concurrency.py` (new, `@pytest.mark.load`) | test | `conftest.py::file_db` (line 141) + `test_sqlite_txn.py` | partial |

### Deploy / docs

| File | Role | Analog | Match |
|---|---|---|---|
| `deploy/compose.yml` (mod: `migrate`, `worker`, api command) | config | itself (`api` service block) | exact |
| `deploy/scripts/remote-install.sh` (mod: env keys, health wait for worker, snapshot comment) | config/script | itself lines 18-90 | exact |
| `deploy/README.md` (mod) | docs | itself | exact |
| `.github/workflows/ci.yml` (mod: load-test step) | config | itself (api job) | exact |
| `docs/ARCHITECTURE.md`, `docs/adr/0016..0018-*.md`, `CLAUDE.md`, `CHANGELOG.md`, `_docs/MCP-SETUP.md` | docs | existing ADRs `docs/adr/0014-*`, `0015-*` | exact |

### UI (from UI-SPEC "FSD Placement")

| File | Role | Analog | Match |
|---|---|---|---|
| `ui/openapi-config.mjs` (mod: add `github` tag) | config | itself lines 14-25 | exact |
| `ui/src/shared/api/rtkApi.ts` (mod: tagTypes) | config | itself lines 140-154 | exact |
| `ui/src/shared/api/generated/*` | generated | codegen only, never hand-edit | - |
| `ui/src/entities/GitHub/` (new: `index.ts`, `api/cacheTags.ts`, `model/types.ts`, `ui/{PrStateTag,ReviewTag,CiTag,PrBadge,PrRow}.tsx`, `lib/safeGithubUrl.ts`) | entity | `ui/src/entities/Report/` (index.ts, api/cacheTags.ts, ui/ReportStatusTag) | exact |
| `ui/src/shared/lib/formatAge.ts` (+ test) | utility | `ui/src/shared/lib/formatTeamDay.ts` (+ `.test.ts`) | exact |
| `ui/src/widgets/DevelopmentPanel/`, `widgets/UnmappedAccountsPanel/`, `widgets/GitHubStatus/` (new) | widget | `ui/src/widgets/TeamView/` (StuckPanel.tsx, SpecProgressPanel.tsx) | role-match |
| `ui/src/features/ResyncGitHub/`, `features/MapGitHubAccount/` (new) | feature | `ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx` | exact |
| `ui/src/pages/GitHubPage/` (new, lead-only, polls 15 s) | page | `ui/src/pages/TeamReportPage/` + `RequireLead` in `AppRouter.tsx` lines 75-82 | exact |
| `features/UserForm`, `features/UserAdminActions`, `pages/UsersPage` (mod) | feature/page | themselves | exact |
| `widgets/KanbanBoard`, `widgets/TicketList`, `widgets/TeamView`, `widgets/MyWork`, `features/EditReport`, `entities/Notification`, `widgets/NotificationsPanel`, `entities/Ticket/model/types.ts`, `entities/User` (mod) | various | themselves | exact |
| `shared/const/router.ts`, `app/providers/router/AppRouter.tsx`, `widgets/Sidebar`, `shared/api/getErrorCode.ts` (mod) | config | `getRouteTeamReport` route + RequireLead | exact |

## Pattern Assignments

### `api/src/api/v1/github_webhook.py` (route, public, raw body)

**Analog:** `api/src/api/v1/csp_report.py`

Module docstring style (lines 1-17): explain why it is public and how abuse is bounded; route hidden from OpenAPI.

Imports (lines 19-29):
```python
from __future__ import annotations
import json
import logging
from fastapi import APIRouter, HTTPException, Request, Response
from ...core.config import settings
router = APIRouter()
logger = logging.getLogger("tracker.csp")   # use "tracker.github"
```

Capped raw-body read (lines 81-94) — copy verbatim, change the cap to 5 MB:
```python
async def _read_capped(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > MAX_REPORT_BYTES:
                raise HTTPException(status_code=413, detail="Report too large")
        except ValueError:
            raise HTTPException(status_code=400, detail="Bad Content-Length") from None
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_REPORT_BYTES:
            raise HTTPException(status_code=413, detail="Report too large")
    return bytes(buf)
```
Decorator (line ~105): `@router.post("/csp-report", status_code=204, include_in_schema=False)`. For the webhook: `@router.post("/github/webhook", status_code=202, include_in_schema=False)` and **no** `@limiter.limit` (that is how it is "exempt": slowapi only applies decorated limits). Errors with codes (`webhook_disabled` 503, `invalid_signature` 401) should be `AppError` subclasses from `core/errors.py` so REST returns `{detail, code}`. Order: read capped bytes -> secret configured? -> `hmac.compare_digest` -> only then `json.loads` and DB insert (`INSERT ... ON CONFLICT(delivery_id) DO NOTHING`), `await db.commit()`. Use `get_db` dependency (no `get_current_user`). HMAC core itself: RESEARCH.md Pattern 1 (no analog).

Registration (`api/src/api/v1/__init__.py` lines 3-39): add `github, github_webhook` to the import tuple and
```python
router.include_router(github.router, tags=["github"])          # no prefix, paths carry /github and /system
router.include_router(github_webhook.router, tags=["github"])
```
with a one-line comment like the existing ones (lines 32-37).

---

### `api/src/api/v1/github.py` (lead-only REST)

**Analog:** `api/src/api/v1/reports.py`

Imports (lines 15-39): `from fastapi import APIRouter, Depends, Query`, `AsyncSession`, `from ...core.db import get_db`, `from ...core.deps import get_current_user`, `from ...models import User`, schemas from `...schemas`, service imported whole (`from ...services import report_service`).

Handler shape (lines 116-140):
```python
@router.post("/reports/team/drafts", response_model=CreateDraftsResponse)
async def create_missing_drafts(
    data: CreateDraftsRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreateDraftsResponse:
    """Lead only: ..."""
    created = await report_service.create_missing_drafts(db, actor=me, cycle_ref=data.cycle)
    await db.commit()
    return CreateDraftsResponse(created=created)
```
`require_lead` lives in the service (`services/authz.py:29`), never only in the router. Resync handlers call `worker/runners.py` (network outside txn, adapter commits per ticket) instead of a service.

---

### `api/src/mcp_server/tools/github.py`

**Analog:** `api/src/mcp_server/tools/cycles.py`

Imports (lines 10-24):
```python
from __future__ import annotations
from typing import Any
from mcp.types import ToolAnnotations
from ...core.db import SessionLocal
from ...schemas.ticket import TicketRefInput
from ...services import cycle_service
from ..auth import _actor
from ..serializers import _ticket_brief, ...   # + untrusted
from ..server import mcp, mcp_adapter
```
Read-only tool (lines 45-60):
```python
@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def cycle_status(cycle: str = "current") -> dict[str, Any]:
    """..."""
    async with SessionLocal() as db:
        await _actor(db)
        ...
        await db.commit()  # persist any lazy close
```
Preview/confirm write tool (lines 102-114): `@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))`, `confirm: bool = False`, docstring says "ask the user before passing confirm=true". `link_pr(ticket: TicketRefInput, url: str, confirm: bool = False)`. Wrap PR titles/branches/logins with `untrusted()` (`mcp_server/serializers.py` line ~30). Register in `tools/__init__.py` line 5/7 (`from . import cycles, github, reports, team, tickets, users`, `__all__`). MCP must not import `src.api` (test_layering.py:70); importing `src.worker.runners` is allowed.

---

### `api/alembic/versions/0012_github_and_worker.py`

**Analog:** `api/alembic/versions/0011_reports_and_mentions.py`

Docstring (lines 1-23): bullet each table/column and state explicitly "No batch mode on tickets/comments; notifications rebuilt in batch mode (no FTS, nothing references it)". Header (lines 25-35):
```python
from __future__ import annotations
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
```
Body: `op.create_table(...)` (line 39), `op.create_index(...)` (line 69), plain `op.add_column` (line 84) for `users`; `downgrade()` at line 90 reverses in order. No app import; timestamps `sa.DateTime(timezone=True)`. Partial unique indexes: `op.create_index(..., unique=True, sqlite_where=sa.text("kind = 'pr'"))`; lower-case unique: `op.execute("CREATE UNIQUE INDEX ... ON users (lower(github_login))")`. Insert the `github` user with `op.execute` / `sa.table` bulk insert.

---

### Models

**Analog:** `api/src/models/notification.py` (lines 1-28):
```python
from __future__ import annotations
from datetime import UTC, datetime
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("activity_events.id", ondelete="CASCADE"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(20), nullable=False, default="watching", server_default="watching")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True)
```
Amendment: `event_id` becomes `Mapped[int | None]`, `nullable=True`; add `link: Mapped[str | None]`. Re-export new models in `models/__init__.py`. `alembic check` in CI must find no drift, so model indexes/uniques must match 0012.

---

### `api/src/services/notification_service.py` (`notify_user`)

**Analog:** `api/src/services/event_logger.py` lines 39-70 (keyword-only args, `db.add(Notification(...))`, `await db.flush()`, never commit):
```python
async def log_event(db: AsyncSession, *, ticket: Ticket, actor_id: int | None, kind: str,
                    payload: dict | None = None, notify: bool = True,
                    extra_recipients: dict[int, str] | None = None) -> ActivityEvent:
    ...
    for uid, reason in recipients.items():
        db.add(Notification(user_id=uid, event_id=event.id, reason=reason))
    await db.flush()
```
`notify_user(db, *, user_id, reason="report_reminder", link="/report")` -> `Notification(user_id=..., event_id=None, reason=..., link=...)`, flush. Then extend `test_layering.py` lines 100-113 (`test_only_log_event_writes_events_and_notifications`) to allow exactly `services/notification_service.py` as a second `Notification` constructor (and assert it does build one, like `test_the_writer_rule_sees_the_writer`).

---

### `api/src/services/github_service.py`

**Analog:** `api/src/services/report_service.py` (`create_missing_drafts`, lines 678-690):
```python
async def create_missing_drafts(db: AsyncSession, *, actor: Actor, cycle_ref: str = "current",
                                now: datetime | None = None) -> int:
    """Lead only (...). ... Phase 4's Friday job will call this same function as `SYSTEM`,
    which `require_lead` already lets through."""
    require_lead(actor)
    now = _at(now)
```
Rules: `require_lead(actor)` first for lead ops; injectable `now`; flush only (test_layering.py line 34 `test_services_never_end_the_transaction` enforces no commit/rollback). Status moves only via `ticket_service.update_ticket(db, actor=..., ticket=..., patch={"status": ...}, event_extra={"source": "github", ...})` (signature at `ticket_service.py` lines 204-211; add `event_extra: dict | None = None`). Link-only events via `log_event(..., kind="GIT_LINK", notify=False)` (add `GIT_LINK` to `EVENT_KINDS` in `core/enums.py`). `desired_status` is a pure module-level function (RESEARCH Pattern 3). No httpx import in services.

---

### `api/src/core/github_keys.py`

**Analog:** `api/src/core/report_format.py` (key regex) and `core/ticket_keys.py` (`parse_ticket_ref`, `format_ticket_key`). Pure module, no DB, docstring + `from __future__ import annotations`; reuse the existing `(?<![A-Za-z0-9])UL-(\d+)(?!\d)` regex constant from report_format rather than redefining. Test as tables like `test_report_format.py` / `test_ticket_keys.py`.

---

### `api/src/core/config.py`

**Analog:** itself, lines 63-96. Add settings next to `CSP_REPORT_*`/`STUCK_AFTER_DAYS` with a "why" comment each (`GITHUB_WEBHOOK_SECRET: str = ""`, `GITHUB_TOKEN: str = ""`, `GITHUB_ORG`, `GITHUB_HOOK_ID`, `GITHUB_HOOK_SCOPE`, `WORKER_TICK_SECONDS: int = Field(5, ge=1, le=60)`, `WORKER_HEARTBEAT_PATH`). Extend the guard:
```python
@model_validator(mode="after")
def _production_guard(self) -> Self:
    # Never include the secret (or its length) in the message.
    if self.ENVIRONMENT == "production" and (...):
        raise ValueError("JWT_SECRET must be ...")
    return self
```
Add an equivalent check: production + non-empty `GITHUB_WEBHOOK_SECRET` shorter than `_MIN_PROD_SECRET_LEN` -> ValueError (no secret in message). Test in `test_settings_guard.py`.

---

### `api/src/worker/*` and `api/src/cli.py`

**Analog:** `api/src/cli.py` (adapter acting as `SYSTEM`, owning commits), lines 22, 36-55, 93-99:
```python
from .services.authz import SYSTEM
...
async with SessionLocal() as db:
    user, temp = await user_service.reset_password(db, actor=SYSTEM, user_id=found.id)
    await db.commit()
...
@app.command("set-role")
```
Worker: one fresh `SessionLocal()` per unit of work, `await db.commit()` per delivery / job / ticket; exception in a unit -> rollback, record `status='failed', error=...` in a new short session, continue. Engine already gives BEGIN IMMEDIATE + busy_timeout (`core/db.py` lines 36-61) — reuse `SessionLocal`, never build another engine. Add CLI `github-reconcile` beside `set-role` (line 99) calling `worker.runners`. Loop/heartbeat/SIGTERM: no analog, use RESEARCH Patterns 6-7.

---

### Tests

**`test_forced_change.py`** lines 24-32: the webhook is public, add to `ALLOWED_FOR_PENDING`:
```python
("POST", "/api/v1/github/webhook"),  # public: GitHub signs with HMAC, no user credentials
```
Every other new route is picked up automatically by `_gated_routes()` (walks `app.routes`), so they must use `get_current_user`.

**`test_authz_matrix.py`** `LEAD_ONLY_REST` / `LEAD_ONLY_MCP` lists: add each lead-only route with a harmless body (preview-style lead case must be < 400 and write nothing), e.g.
```python
("GET", "/api/v1/github/status", None),
("GET", "/api/v1/github/deliveries", None),
("GET", "/api/v1/system/jobs", None),
("POST", "/api/v1/github/resync", {"ticket": "UL-1"}),   # or a no-token recompute
("POST", "/api/v1/github/unmapped/{id}/map", {...}),
("POST", "/api/v1/github/unmapped/{id}/dismiss", None),
```
No new lead-only MCP tools (`link_pr` is member-level).

**`test_mcp.py`** lines 298-315: add `GITHUB_TOOLS = {"ticket_dev_status", "link_pr"}`, `ALL_TOOLS = ... | GITHUB_TOOLS`, `assert len(names) == 25`, update the docstring ("25 since GitHub, phase 4").

**`test_mcp_setup_doc.py`**: no code change expected; `_docs/MCP-SETUP.md` must list both tools and keep `link_pr` out of the `autoApprove`/`alwaysAllow` arrays (regex line 36, assertion line 56). `ticket_dev_status` may be added to those arrays (read-only).

**`test_migrations.py`**: bump `HEAD = "0012"` (line 19); add `test_0012_upgrade_from_0011_state_keeps_rows_and_triggers` and `test_0012_downgrade...` modeled on `test_0009_upgrade_from_0008_state_keeps_rows_and_triggers` (line 345) using helpers `_alembic/_ok/_q/_exec/_names/_columns` (lines 36-80): seed notifications at 0011, upgrade, assert rows kept, FTS triggers still present, `github` user exists, notification `event_id` nullable.

**`conftest.py`**: schema built from metadata + mirrored triggers (lines 47-90). If 0012 adds a CHECK on notifications, put it in the model (`CheckConstraint`) so conftest gets it for free; otherwise mirror like `_APPEND_ONLY_TRIGGERS` (line 75). Ensure `_truncate` (line 101) re-creates the `github` system user row (or add a `github_user` fixture next to `_mk_user`, line 169). `file_db` (line 141) is the base for the load test and worker tests that need real file-backed concurrency.

---

### `deploy/compose.yml`

**Analog:** the existing `api` service. Use a YAML anchor so `migrate`/`worker` share env/volume exactly:
```yaml
  api:
    build: ../api
    image: ulbi-tracker-api:${RELEASE:-latest}
    env_file: /etc/ulbi-tracker/ulbi-tracker.env
    environment:
      ENVIRONMENT: production
      DATABASE_URL: sqlite+aiosqlite:////data/tracker.db
      ATTACHMENTS_DIR: /data/attachments
    command: >
      sh -c "alembic upgrade head &&
             uvicorn src.main:app --host 0.0.0.0 --port 8100 --proxy-headers --forwarded-allow-ips='*'"
    volumes:
      - type: bind
        source: ${TRACKER_DATA_DIR:-/var/lib/ulbi-tracker/data}
        target: /data
        bind: { create_host_path: false }
    restart: unless-stopped
    security_opt: ["no-new-privileges:true"]
    healthcheck: {...}
    logging: *log
```
Changes: drop `alembic upgrade head &&` (and `--workers 1` explicit); `migrate` (`command: alembic upgrade head`, `restart: "no"`, no healthcheck, only `build` on one service to avoid double builds — the others use `image:`); `worker` (`command: python -m src.worker`, healthcheck `["CMD", "python", "-m", "src.worker.health"]`); `api` and `worker` `depends_on: migrate: condition: service_completed_successfully`. Same `x-log`, `security_opt`. Header comment block (lines 1-6) gains one line about migrate/worker.

### `deploy/scripts/remote-install.sh`

**Analog:** itself. Env file is written only on first deploy (lines 18-26 heredoc), so new keys (`GITHUB_WEBHOOK_SECRET=$(openssl rand -hex 32)`, `GITHUB_ORG=...`) need an idempotent append for existing boxes, e.g. `grep -q '^GITHUB_WEBHOOK_SECRET=' "$ENV_FILE" || printf 'GITHUB_WEBHOOK_SECRET=%s\n' "$(openssl rand -hex 32)" >>"$ENV_FILE"` using the `log`/`die` helpers (lines 11-12); never print the value. Update the snapshot comment (lines 38-43: "compose up starts migrate"), and after the api health loop (lines 59-65) add the same loop for `ulbi-tracker-worker-1` plus a check that `ulbi-tracker-migrate-1` exited 0 (`docker inspect -f '{{.State.ExitCode}}'`). Add an origin smoke like lines 71-73: unsigned POST to `/api/v1/github/webhook` must answer 401 (or 503 when the secret is empty).

### `deploy/README.md`
Add sections in the existing runbook style: worker logs (`$DC logs worker`), heartbeat, migrate one-shot, webhook secret location (key name only), hook setup, `gh auth refresh -s admin:org_hook` org-hook switch, optional fine-grained `GITHUB_TOKEN`, Cloudflare WAF skip note.

---

### UI: `entities/GitHub`

**Analog:** `ui/src/entities/Report/` — `index.ts` imports `./api/cacheTags` for side effects, re-exports types from `./model/types` and generated hooks from `@/shared/api`:
```ts
import './api/cacheTags'
export type { ... } from './model/types'
// endpoints are generated from the OpenAPI schema (tag `github`) ...
export { useGetTicketDevelopmentQuery, ... } from '@/shared/api'
export { ReportStatusTag } from './ui/ReportStatusTag'
```
`api/cacheTags.ts` (lines 1-39): `trackerApi.enhanceEndpoints({ endpoints: { resyncGithub: { invalidatesTags: [...] } } })`. Add `'github'` to `openapi-config.mjs` filter (lines 21-24, list `['auth','users','cycles','reports','team']`) and to `rtkApi.ts` tagTypes (lines 140-154), plus the UI-SPEC tags if used. Generated hook names must not collide with hand-written ticket endpoints (note in the config comment, lines 15-20).

### UI: `features/ResyncGitHub`, `features/MapGitHubAccount`

**Analog:** `ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx` (lines 1-60): `App.useApp()` message, `useRef` in-flight guard + `loading` state, `.unwrap()`, `message.error(errorMessage(getErrorCode(e)))`, Tooltip on a `span` wrapper for disabled buttons, named `export const`, local `interface Props`. Co-located `*.test.tsx` like `CreateMissingDraftsButton.test.tsx`. Resync all adds a `Modal.confirm` (non-destructive).

### UI: `pages/GitHubPage` + routing

**Analog:** `ui/src/pages/TeamReportPage/` and `AppRouter.tsx` lines 14-20, 36, 75-82:
```tsx
path={getRouteTeamReport()}
element={<RequireLead ...><TeamReportPage /></RequireLead>}
```
Add `getRouteGitHub()` in `shared/const/router.ts`, sidebar item for leads only (`selectIsLead`). Polling: `pollingInterval: 15000` on the status query.

### UI: `shared/lib/formatAge.ts`
**Analog:** `ui/src/shared/lib/formatTeamDay.ts` (doc block lines 1-8, pure helpers, malformed input returns safely) + `formatTeamDay.test.ts`.

### UI: widgets
**Analog:** `ui/src/widgets/TeamView/StuckPanel.tsx` / `SpecProgressPanel.tsx` (card widgets fed by a query, empty/error states) with `index.ts` barrel; `PrBadge` imported only via `@/entities/GitHub`.

## Shared Patterns

### Authorization
**Source:** `api/src/services/authz.py` (`SYSTEM = SystemActor()` line 20, `require_lead` line 29). **Apply to:** every lead-only service function, called first, before existence checks. Worker and CLI pass `SYSTEM`; GitHub-driven status changes pass the mapped user or the `github` system user (never `actor_id=None`).

### Transactions
**Source:** `api/src/core/db.py` lines 36-71 (BEGIN IMMEDIATE listener, `SessionLocal`, `get_db`). **Apply to:** REST/MCP/CLI/worker adapters commit; services flush only (enforced by `test_layering.py` line 34). No network I/O inside an open transaction.

### Ticket mutations / notifications
**Source:** `services/event_logger.py::log_event` + `ticket_service.update_ticket`. **Apply to:** all GitHub status moves and link events; `notification_service.notify_user` is the only other Notification writer.

### Errors
**Source:** `api/src/core/errors.py` (`AppError`, codes) handled in `main.py` line 115. **Apply to:** new codes `webhook_disabled`, `invalid_signature`, `system_user`; add UI copy in `ui/src/shared/api/getErrorCode.ts`.

### Untrusted text
**Source:** `api/src/mcp_server/serializers.py` (`untrusted()`, markers lines 30-31). **Apply to:** PR titles, branch names, logins in MCP output.

### Contract
After route/schema changes: `python -m src.export_openapi openapi.json` + `npm --prefix ui run codegen`; commit both.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `api/src/worker/loop.py`, `health.py`, `__main__.py` | adapter | event-driven loop | No long-running process exists yet; use RESEARCH Pattern 6 |
| `api/src/worker/scheduler.py` claim logic | adapter | batch | No `ON CONFLICT DO NOTHING` claim yet; RESEARCH Pattern 7 |
| `api/src/integrations/github_client.py` | utility | outbound HTTP | No outbound HTTP client in app code; httpx only used in tests |
| HMAC verification in `github_webhook.py` | route core | request-response | RESEARCH Pattern 1 |
| `api/src/tests/load/test_concurrency.py` | test | concurrency | Start from `conftest.py::file_db`; RESEARCH D-28 |

## Metadata

**Analog search scope:** `api/src/{api/v1,services,core,models,mcp_server,tests}`, `api/alembic/versions`, `api/src/cli.py`, `deploy/`, `ui/src/{entities,features,widgets,pages,shared,app}`, `ui/openapi-config.mjs`
**Files scanned:** ~45
**Pattern extraction date:** 2026-11-07
