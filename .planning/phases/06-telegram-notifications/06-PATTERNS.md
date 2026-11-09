# Phase 6: Telegram Notifications - Pattern Map

**Mapped:** 2026-11-08
**Files analyzed:** ~45 (new + modified, per 06-RESEARCH "File-by-file Impact List" and 06-UI-SPEC "FSD Placement")
**Analogs found:** 43 / 45 (no analog: `telegram_format.py` splitter, `features/PostTeamReport` 3 s part pacing UI is new but has a modal analog)

Gate amendments applied: A1 (`assigned` DM only for CREATE / ASSIGNEE_CHANGE adds), A2 (notifications AUTOINCREMENT batch rebuild; `outbound_telegram.notification_id` plain Integer, no FK), A19 (`quiet_hours` object `{start,end,tz,label}`), A20 rejected (no pyproject/uv.lock change), A31 (CLI-only `telegram-test`).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `api/alembic/versions/0016_telegram.py` | migration | batch | `api/alembic/versions/0015_signin.py` | exact |
| `api/src/models/telegram.py` (+ `models/__init__.py`) | model | CRUD | `models/` AuthLink + OutboundEmail (from 0015) | exact |
| `api/src/models/user.py`, `models/notification.py` | model | CRUD | same files (0015 columns) | exact |
| `api/src/integrations/telegram_client.py` | service (HTTP client) | request-response | `integrations/resend_client.py` + `integrations/github_client.py` | exact |
| `api/src/integrations/telegram_format.py` | utility | transform | `core/report_format.py` (pure) | partial |
| `api/src/services/telegram_service.py` | service | CRUD | `services/auth_link_service.py` + `services/email_service.py` | exact |
| `api/src/worker/telegram.py` (poller, fanout, outbox) | worker step | event-driven/batch | `worker/outbox.py` | exact |
| `api/src/worker/loop.py` | worker | event-driven | itself (steps list, client lifecycle) | exact |
| `api/src/worker/jobs.py` (`prune`) | worker job | batch | itself, `prune` lines 80-95 | exact |
| `api/src/api/v1/telegram.py`, `schemas/telegram.py` | controller | request-response | `api/v1/auth.py` (rate limits), `api/v1/reports.py` | role-match |
| `api/src/api/v1/reports.py` (`POST /reports/team/telegram`) | controller | request-response | itself + MCP preview/confirm | exact |
| `api/src/api/v1/github.py` + schema (`telegram` block) | controller | request-response | the `email` block of `/github/status` | exact |
| `api/src/api/v1/users.py`, `schemas/user.py` (`telegram_linked`) | controller/schema | CRUD | existing user view fields | exact |
| `api/src/core/config.py` | config | - | `_production_guard` lines 217-245 | exact |
| `api/src/services/event_logger.py` (`REASON_RANK`) | service | event-driven | itself | exact |
| `api/src/services/github_service.py` | service | event-driven | `_git_link_event` 495-517, `apply_pr_snapshot` 557 | exact |
| `api/src/services/report_service.py` (`header`, `blocks`) | service | transform | `TeamReport` 651-662 / `team_report` 685 | exact |
| `api/src/services/user_service.py` | service | CRUD | `auth_link_service.cancel_links` (supersede) | role-match |
| `api/src/mcp_server/tools/reports.py` (`post_team_report`) | MCP tool | request-response | `submit_weekly_report` 106-158 | exact |
| tests: `test_telegram_*.py` | test | - | `tests/test_outbox.py` (Recorder/MockTransport) | exact |
| `tests/test_mcp.py` (29 -> 30, `REPORT_TOOLS`) | test | - | lines 295, 323 | exact |
| `tests/test_mcp_setup_doc.py` | test | - | itself (guide lists every tool; write tool not auto-approved) | exact |
| `tests/test_layering.py` (telegram import rule) | test | - | `test_mcp_never_imports_the_rest_layer` 75-78 + `_constructs` | exact |
| `tests/test_migrations.py`, `test_settings_guard.py`, `test_github_status.py`, `test_github_scenarios.py`, `test_authz_matrix.py`, `test_deploy_worker.py`, `test_compose_worker.py`, `conftest.py` | test | - | themselves | exact |
| `deploy/scripts/remote-install.sh` | config/script | - | RESEND_API_KEY block lines 104-129 | exact |
| `deploy/README.md`, docs, ADR 0022, CLAUDE.md, `_docs/MCP-SETUP.md`, CHANGELOG | docs | - | ADR 0021 / "Email" section | role-match |
| `ui/src/shared/api/getErrorCode.ts` | utility | - | `ERROR_COPY` map | exact |
| `ui/src/shared/const/router.ts` | config | - | `getRouteSettings` line 64 | exact |
| `ui/src/entities/Telegram/` (new) | entity api | request-response | `entities/Report/api/cacheTags.ts` | role-match |
| `ui/src/entities/Report` (post hook) | entity api | request-response | `cacheTags.ts` `enhanceEndpoints` | exact |
| `ui/src/entities/Notification/model/types.ts`, `lib/describeEvent.ts` | entity model | - | `NotificationReason` line 23 | exact |
| `ui/src/features/ConnectTelegram/` | feature | request-response + polling | `features/EditProfile`, `features/VerifyEmail` | role-match |
| `ui/src/features/ConnectTeamChat/` | feature | request-response | `features/ApiTokens/IssueApiTokenModal` (one-time token shown) | role-match |
| `ui/src/features/PostTeamReport/` | feature | request-response (preview/confirm) | `features/EditReport/SubmitReportModal.tsx` | exact |
| `ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx` (`type` prop) | component | - | itself | exact |
| `ui/src/pages/SettingsPage/SettingsPage.tsx` | page | - | `<Card id="password">` + scroll ref 60-71, 326 | exact |
| `ui/src/pages/TeamReportPage/TeamReportPage.tsx` | page | - | itself, line 197 copy button | exact |
| `ui/src/pages/UsersPage/UsersPage.tsx` | page | - | `telegram` column 155-175, `unconfirmed` Tag 146 | exact |
| `ui/src/widgets/GitHubStatus/StatusCard.tsx` (`TelegramLine`) | component | - | `EmailLine` 64-95 | exact |
| `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx` | component | - | reason tags 96-150 | exact |

## Pattern Assignments

### `api/alembic/versions/0016_telegram.py` (migration)
**Analog:** `api/alembic/versions/0015_signin.py`
- Docstring style (lines 1-38): a bullet per table, constraint names, "No app import", renumber note, `Revision ID: 0016 / Revises: 0015`.
- Header (lines 41-60):
```python
import sqlalchemy as sa
from alembic import op
revision: str = "0015"
down_revision: str | None = "0014"
_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
_CHECK_0015 = "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined')"
def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)
```
- New tables: `op.create_table(...)` at lines 70 and 96 (auth_links, outbound_emails), index `op.create_index("ix_outbound_emails_status_next", "outbound_emails", ["status", "next_attempt_at"])` -> `ix_outbound_telegram_status_not_before`.
- Notifications rebuild (lines 125-142) — for A2 add `sqlite_autoincrement`:
```python
with op.batch_alter_table("notifications", recreate="always") as b:
    b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
    ...
    b.create_check_constraint(_NOTIFICATIONS_CHECK, _CHECK_0015)
```
  Use `op.batch_alter_table("notifications", recreate="always", table_kwargs={"sqlite_autoincrement": True})`, keep CHECK text `_CHECK_0015` unchanged and all three `ix_notifications_*`. Seed `telegram_state` with `INSERT ... SELECT 1, COALESCE(MAX(id),0) FROM notifications`. `users` columns via plain `op.add_column` (no batch). Update `test_migrations.py` HEAD and `test_layering.test_the_model_check_is_the_migration_0015_check` (line 164) if the check constant moves.

### `api/src/integrations/telegram_client.py`
**Analogs:** `integrations/resend_client.py` (outcome classification, `SendResult`, frozen dataclasses with redacting `__repr__`), `integrations/github_client.py` lines 236-280 (constructor + `maybe` context manager + transport seam).
```python
def __init__(self, token: str, *, transport: httpx.AsyncBaseTransport | None = None,
             base_url: str = API_URL) -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    self._http = httpx.AsyncClient(base_url=base_url, timeout=TIMEOUT_SECONDS,
                                   transport=transport, follow_redirects=False, headers={...})
def __repr__(self) -> str: return "GitHubClient()"
@classmethod
@asynccontextmanager
async def maybe(cls, settings, *, transport=None) -> AsyncIterator[... | None]:
    token = (settings.GITHUB_TOKEN or "").strip()
    if not token: yield None; return
    client = cls(token, transport=transport)
    try: yield client
    finally: await client.aclose()
```
Resend outcome vocabulary (`Outcome = Literal["sent","retry","throttled","quota","hold","permanent"]`, `_ERROR_NAME_RE`, short error codes like `http_503`, `transport`) maps onto D-12: 429 -> `throttled` w/ `retry_after`, 401 -> `hold`, 403 -> `blocked`, 400 migrate -> `migrate`, other 400 -> `permanent`, 5xx/timeout -> `retry`. Difference: the token is in the URL path (`/bot<token>/sendMessage`) so never log `request.url`; use `base_url=f"{TELEGRAM_API_BASE}/bot{token}/"` and relative method names. Module docstring must say "imports nothing from the app beyond `settings`".

### `api/src/worker/telegram.py` (poller + fanout + sender)
**Analog:** `api/src/worker/outbox.py` (whole file, 197 lines). Copy:
- module docstring structure (numbered txn1/no-txn/txn2 description), `log = logging.getLogger("tracker.worker")`, `_clock = time.monotonic` seam, rate-limited WARNING helper (`_log_budget_spent`, lines 61-73) for the 429/401 holds (A13: holds in memory as module globals).
- core loop (lines 127-197): `for _ in range(budget)`: stop/deadline checks -> `async with session_factory() as db:` claim (`attempts += 1`, lease) + plain snapshot + commit -> network call under `asyncio.timeout(SEND_TIMEOUT_SECONDS)` with `except TimeoutError` / `except Exception as exc: result = SendResult("retry", None, type(exc).__name__)` -> second session records -> `break` on any provider-wide outcome, `continue` on `sent`/`permanent`.
- Signature: `async def drain_outbox(session_factory, *, client, now, stop, budget=OUTBOX_BATCH) -> int`.

### `api/src/worker/loop.py`
Steps list (lines 72-88): add `("telegram_poll", ...)`, `("telegram_fanout", ...)`, `("telegram", ...)` after `"outbox"`, each a lambda; the loop wraps every step in `try/except Exception: ok=False; log.exception("worker step %s failed", name)` (TG-04 isolation is free). Client lifecycle (line 135): extend `async with GitHubClient.maybe(settings) as gh, ResendClient.maybe(settings) as mailer:` with `TelegramClient.maybe(settings) as tg`, log only "telegram: on/off". `logging.getLogger("httpx")` pin at line 128: add `httpcore` and the redaction filter there.

### `api/src/worker/jobs.py` `prune` (lines 80-95)
Add `delete(TelegramLinkToken).where(created_at < now - LINK_RETENTION)` and `delete(OutboundTelegram).where(status.in_(("sent","failed","skipped")), created_at < ...)` next to the `AuthLink` line 95; extend the docstring paragraph.

### `api/src/services/telegram_service.py`
**Analog:** `services/auth_link_service.py` `create_link` (lines 93-127) and `cancel_links` (38-56), `claim` (171+):
```python
await cancel_links(db, user_id=user.id, purposes=(purpose,), now=now)   # supersede
token = generate_link_token()
row = AuthLink(user_id=user.id, purpose=purpose, token_hash=hash_secret(token),
               created_at=now, expires_at=now + ttl, attempts=0)
db.add(row); await db.flush()
return IssuedLink(row=row, token=token, code=code)
```
`cancel_links` does `update(...).where(..., AuthLink.superseded_at.is_(None)).values(superseded_at=now)`. Claim filters unused, not superseded, unexpired. Reuse `hash_secret` (sha256 hex) rather than a new hash. Services only flush (test_layering `test_services_never_end_the_transaction` line 39). Outbox row helpers mirror `email_service.next_due / snapshot / record_result / fail`.

### `api/src/services/github_service.py`
`_git_link_event` (lines 495-517) — the D-07 change is the dict literal on line 508:
```python
only = {u.id: "watching" for u in ticket.assignees or []} if notify_assignees else None
```
Add a `reason: str = "watching"` kwarg; CI failure / changes_requested callers pass `"blocked_on_you"`. For `review_requested` (A16/A17) diff `requested_reviewers` inside `apply_pr_snapshot` (line 557, open PRs only) and call `_git_link_event(..., only_recipients={uid: "review_requested"})` via the same `log_event` path. Never construct `Notification` here (test_layering line 108).

### `api/src/services/report_service.py`
`TeamReport` dataclass (lines 651-662) gains `header: str` and `blocks: list[str]` beside `team_text`; `team_report` (685) fills them where it joins `team_text` so `team_text == header + join(blocks)` stays byte-identical (CopyTeamReport invariant).

### `api/src/mcp_server/tools/reports.py` `post_team_report`
**Analog:** `submit_weekly_report` lines 106-158:
```python
@mcp.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=False))
@mcp_adapter
async def submit_weekly_report(..., confirm: bool = False) -> dict[str, Any]:
    async with SessionLocal() as db:
        me = await _actor(db)
        result = await report_service.submit_report(db, actor=me, ..., confirm=confirm)
        await db.commit()
        if not result.applied:
            return {"applied": False, "rendered_text": untrusted(...), "next_step": _NEXT_STEP}
```
Lead-only check lives in the service (as `team_report`, line 161). Update the `team_report` docstring line 170 ("The tracker never posts this text anywhere") . Tests: `test_mcp.py` line 295 `REPORT_TOOLS |= {"post_team_report"}`, line 323 `== 30`; `test_mcp_setup_doc.py` (`test_guide_lists_every_tool`, `test_auto_approve_arrays_are_read_only` — the new tool must not be in auto-approve).

### `api/src/api/v1/telegram.py`
Rate limits from `api/v1/auth.py`: `limiter = Limiter(key_func=get_remote_address)` (line 84) and decorators like `@limiter.limit(settings.LOGIN_RATE_LIMIT)` (175) / `@limiter.limit(lambda: settings.X, key_func=...)` (178). Errors as `{detail, code}` (`telegram_unavailable`, `rate_limited`, `team_chat_not_bound`). Register in `api/v1/__init__.py` with `include_router`; regenerate `api/openapi.json`.

### `api/src/core/config.py`
Add D-26 settings near `RESEND_API_KEY` (line 177) with comments; `field_validator` for `TELEGRAM_QUIET_HOURS` like `_hook_id_is_digits` (203); in `_production_guard` (217-245) add, in the same style:
```python
if self.ENVIRONMENT == "production" and self.TELEGRAM_API_BASE != "https://api.telegram.org":
    raise ValueError("TELEGRAM_API_BASE ... refused when ENVIRONMENT=production")
```
Missing `TELEGRAM_BOT_TOKEN` stays allowed (like RESEND). Tests in `test_settings_guard.py`.

### `deploy/scripts/remote-install.sh`
Copy lines 104-129 verbatim with `rs_` -> `tg_` and `RESEND_API_KEY` -> `TELEGRAM_BOT_TOKEN`; keep `unset tg_value tg_quote`, the `# --- end telegram token check ---` marker and the warning text pointing at `deploy/README.md "Telegram"`. `test_deploy_worker.py` asserts it.

### Tests (`test_telegram_client.py`, `test_telegram_outbox.py`, `test_telegram_poller.py`, `test_telegram_fanout.py`, `test_telegram_api.py`)
**Analog:** `api/src/tests/test_outbox.py`: `Recorder` handler class (line 37), `mailer(handler)` factory returning `(Client(KEY, transport=httpx.MockTransport(rec)), rec)` (49-51), `_answer(status, data)` handler builder (149), `heartbeat`/backend fixtures (55-70), the hanging-client and crash-between-claim tests (297-370), step-deadline test via monkeypatched `_clock` (314). Add a caplog test asserting the fake token string never appears.

### `ui/src/shared/api/getErrorCode.ts`
Add entries to `ERROR_COPY` (line 17+) with a comment per code, copy text from UI-SPEC Copywriting table (`telegram_unavailable`, `telegram_not_configured`, `team_chat_not_bound`, ...). Do not add status checks in callers.

### `ui/src/shared/const/router.ts`
Line 64: `getRouteSettings = (section?: 'password' | 'telegram')`.

### `ui/src/entities/Notification/model/types.ts`
Line 23-24 union gains `'blocked_on_you'`.

### `ui/src/entities/Report/api/cacheTags.ts` / `entities/Telegram`
Use `trackerApi.enhanceEndpoints({ endpoints: { ... invalidatesTags ... } })` (cacheTags.ts lines 1-30) for the generated `postTeamReportTelegram` and Telegram endpoints; the link-token mutation must not cache (UI-SPEC Contract 1). Export through the slice `index.ts`.

### `ui/src/features/PostTeamReport/`
**Analog:** `features/EditReport/SubmitReportModal.tsx` (imports lines 1-5: antd `Button, Flex, Modal, Typography`, `ChannelText` from `@/shared/ui/ChannelText`; Props with `onError`/`onEnd` callbacks; preview state then confirm). Takes team-chat state and `cycleKey` from the page; features never import features.

### `ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx`
Add `type?: 'primary' | 'default'` prop (default `'primary'`, T11) replacing the hardcoded `type="primary"`; keep tooltip wrapper `<span style={{ display: 'inline-block' }}>`.

### `ui/src/features/ConnectTelegram/`, `ConnectTeamChat/`
Folder shape of `features/EditProfile/` (`Component.tsx`, `Component.test.tsx`, `index.ts` barrel). Toasts via `App.useApp()` `message` as in CopyTeamReportButton; errors through `errorMessage(getErrorCode(e))` from `@/shared/api` (as SettingsPage line 17). Open Telegram is a real `<a href target="_blank" rel="noopener noreferrer">` (UsersPage `Link` 165-171 pattern).

### `ui/src/pages/SettingsPage/SettingsPage.tsx`
Add `<Card id="telegram" title="Telegram">` after Profile (card at 269), with `#telegram` scroll reusing the `passwordCardRef` + `useLocation` hash effect (lines 60-71, 326-328).

### `ui/src/pages/TeamReportPage/TeamReportPage.tsx`
Line 197: `const copy = <CopyTeamReportButton text={team.team_text} disabled={empty} />` -> compose with `<PostTeamReportButton>` and `<ConnectTeamChat>`; page reads `GET /telegram/team-chat` once.

### `ui/src/pages/UsersPage/UsersPage.tsx`
In the `telegram` column render (155-175) append a `linked` Tag when `u.telegram_linked`, styled like the `unconfirmed` Tag (line 146: `<Tag color=... style={{ marginInlineEnd: 0, flexShrink: 0 }}>`).

### `ui/src/widgets/GitHubStatus/StatusCard.tsx`
`TelegramLine` cloned from `EmailLine` (lines 64-95): `Line` component (38-50), `theme.useToken()` colors warning/error/success, `plural()` counts, icon from `@ant-design/icons` (e.g. `SendOutlined`).

### `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx`
Reason tags near lines 96-150 (`isMention`, `<Tag icon={<UserAddOutlined />}>New member</Tag>`): add tags for `review_requested` and `blocked_on_you`; `describeEvent.ts` gets the `review_requested` copy change.

## Shared Patterns

- **No network inside a transaction:** claim (txn1) / send (no session) / record (txn2), `worker/outbox.py` 127-197. Applies to poller, sender, and `getMe`.
- **Secret hygiene:** redacting `__repr__` (`resend_client.OutboundMessage`), `logging.getLogger("httpx").setLevel(WARNING)` (github_client 247, loop 128), error codes only in `last_error`. Token in URL path → never log URLs.
- **Client seam:** `Client.maybe(settings, transport=...)` async context manager returning `None` when unset; tests use `httpx.MockTransport`.
- **Single notification writer:** only `event_logger.log_event` / `notification_service` build `Notification` (test_layering 108); Telegram code only reads `notifications`.
- **Services flush, callers commit** (test_layering 39).
- **Hashed one-time tokens:** `auth_link_service.hash_secret` + supersede via `superseded_at`.
- **Error copy:** server `{detail, code}` → `getErrorCode.ts` map; UI never shows raw detail.
- **Prod guard:** `_production_guard` model validator, messages never include the secret.

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `api/src/integrations/telegram_format.py` (HTML escape, UTF-16 length splitter, budget 4000) | utility/transform | No message splitter exists; use RESEARCH code examples and fuzz test (A11). Purity style from `core/report_format.py`. |
| getUpdates long-poll offset handling in `worker/telegram.py` | worker | No inbound polling exists; outbox gives the txn shape, RESEARCH gives the offset/409 semantics. |

## Metadata
**Search scope:** `api/src/{worker,integrations,services,mcp_server,core,api,tests}`, `api/alembic/versions`, `deploy/scripts`, `ui/src/{shared,entities,features,pages,widgets}`.
**Files scanned:** ~30. **Date:** 2026-11-08. All analog paths are git-tracked source.
