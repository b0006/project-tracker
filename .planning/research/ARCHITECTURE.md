# Architecture Research

**Domain:** Internal team task tracker (brownfield SkuTickr fork). This milestone adds weekly cycles, a Friday report, a team dashboard, roles and invites, GitHub automation, a Telegram bot and scheduled jobs.
**Researched:** 2026-11-06
**Confidence:** HIGH for how the features fit the existing code, because I read the code directly: `event_logger.py`, `ticket_service.py`, `mcp_server.py`, `main.py`, `db.py`, `deploy/compose.yml`, `ui/nginx.conf` and `backup.sh`. MEDIUM for the external-service details (GitHub, Telegram), which come from official docs plus community sources.

---

## 0. Answers to the five questions

| Question | Answer |
|---|---|
| **How do we avoid duplicating logic across REST, MCP and webhooks?** | Every adapter becomes a thin translator over **one service layer**, which already exists for ticket writes. Four additions close the gaps:<br>(a) a small `AppError` hierarchy raised by services and mapped once per adapter (REST → JSON 4xx, MCP → `ToolError`, worker → log + mark failed);<br>(b) **authorization checks inside services** (`require_lead(actor)`), not in FastAPI dependencies;<br>(c) **read-model services** (`team_query_service`) shared by the dashboard, the report and MCP;<br>(d) a fixed **transaction rule**: services only `flush()`, and the adapter commits.<br>Today, comment logic lives in `api/v1/comments.py` and MCP `add_comment` calls `log_event` directly. Dashboard queries are written inline in both `dashboard.py` and MCP `my_work`/`board`. Extract those first. |
| **Where should scheduled work run?** | In a **separate `worker` compose service from the same image** (`python -m src.worker`). It polls DB-backed queues and runs an internal "scheduler tick" that claims each periodic run through a unique `(job, period_key)` row. Rejected options: an in-process scheduler in the FastAPI lifespan (ruled out by pattern library §6.1 and Affini ADR 0009), APScheduler (4.x is still pre-release, and 3.x adds an in-memory jobstore that we would have to persist ourselves), and host cron + CLI (it breaks the box contract of no host-wide changes beyond the existing backup cron, and gives no retry or visibility). |
| **How do we make Telegram delivery reliable?** | Use a **transactional outbox**: the `outbound_messages` table. `log_event` writes outbox rows **in the same transaction** as the `ActivityEvent` and `Notification` rows, with a unique `dedupe_key`. The worker sends after commit, never inside a DB transaction. Responses map as follows:<br>• 429 (`retry_after`), 5xx and connect errors → retry with backoff.<br>• 403 "can't initiate conversation" or "blocked" → mark `dead` and unlink.<br>• Ambiguous timeouts → mark `unknown`, no retry. Delivery is at-most-once, and the in-app bell is the guaranteed channel. |
| **What data model additions are needed?** | 8 Alembic revisions, **0006–0013**, in feature order (§4). All are additive. **Never use `batch_alter_table` on `tickets` or `comments`**: recreating the table silently drops the FTS5 sync triggers from 0002. |
| **What build order follows from the dependencies?** | Hardening + seams → roles/invites → cycles → team read model (dashboard + spec labels) → Friday report → worker + scheduler → GitHub → Telegram (§7). Roles come before cycles because cycle planning and closing are lead-only. Cycles come before the report because the cycle is the report window. The worker comes before GitHub and Telegram because both need its queues. The dashboard ships without PR columns, and GitHub adds them later through the same read model. |

---

## 1. Standard Architecture

### 1.1 System overview (target state at milestone end)

```
                ┌──────────────┐   ┌──────────────────┐   ┌───────────────┐
                │ Browser SPA  │   │ AI clients (MCP) │   │ GitHub (org   │
                │ React/FSD    │   │ Cline/OpenCode…  │   │ webhook)      │
                └──────┬───────┘   └────────┬─────────┘   └──────┬────────┘
                       │ /api/v1 JWT        │ /mcp skut_         │ POST /api/v1/integrations/github/webhook
                       ▼                    ▼                    ▼  (HMAC X-Hub-Signature-256)
   Cloudflare → shared Caddy edge → nginx (ui container) → api:8100
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ api container  (uvicorn, 1 process)                                                  │
│  ADAPTERS (thin)                                                                     │
│  ┌───────────────┐  ┌────────────────────┐  ┌────────────────────────────────────┐   │
│  │ REST routers  │  │ MCP tools          │  │ GitHub webhook receiver             │  │
│  │ api/v1/*.py   │  │ mcp/tools/*.py     │  │ verify HMAC → INSERT inbox → 200    │  │
│  └──────┬────────┘  └─────────┬──────────┘  └──────────────┬─────────────────────┘   │
│         └───── AppError → 4xx │ AppError → ToolError       │ (no domain logic here)  │
│                ▼              ▼                            ▼                         │
│  SERVICES (business logic, authz, flush only)                                        │
│  ticket_service · comment_service · event_logger(+channels) · cycle_service          │
│  report_service · team_query_service · user_service(invites, roles) · github_service │
└──────────────────────────────────┬───────────────────────────────────────────────────┘
                                   │ SQLAlchemy async / aiosqlite (busy_timeout set)
┌──────────────────────────────────▼───────────────────────────────────────────────────┐
│ SQLite /data/tracker.db (WAL, FK, FTS5) on a bind mount shared by api + worker        │
│ domain tables · activity_events · notifications                                       │
│ queues: github_deliveries (inbox) · outbound_messages (outbox) · scheduled_runs       │
└──────────────────────────────────▲───────────────────────────────────────────────────┘
                                   │ same image, same services
┌──────────────────────────────────┴───────────────────────────────────────────────────┐
│ worker container  (python -m src.worker, 1 replica, runs NO migrations)               │
│  loop: inbox poller → github_service.process_delivery()                               │
│        outbox sender → integrations/telegram/client.send()  ──► api.telegram.org      │
│        telegram getUpdates poller (/start <code> linking)   ◄── api.telegram.org      │
│        scheduler tick → scheduled_runs claim → report_service / stale digest          │
│        heartbeat file for the compose healthcheck                                     │
└──────────────────────────────────────────────────────────────────────────────────────┘
  migrate (one-shot, same image): alembic upgrade head. api and worker both depend on it.
```

**Direction of calls:** adapters → services → models. The worker is an adapter too: it calls services and owns its own transactions. Services never import adapters, `integrations/*` clients, FastAPI or the MCP SDK. The one exception is `integrations/github/parser.py`, a pure function module that services may import.

### 1.2 Component responsibilities

| Component | Owns | Talks to | New/changed |
|---|---|---|---|
| `api/v1/*` routers | HTTP parsing, Pydantic validation, `get_current_user`, **commit**, response shaping | services | Changed: thinner. `comments.py` and `dashboard.py` logic moves out |
| `mcp/` package (split from the 477-line `mcp_server.py`) | Tool signatures, token→actor, `AppError`→`ToolError`, **commit** | services | Changed: becomes `mcp/server.py` + `mcp/tools/{tickets,cycles,reports,team,github}.py` |
| `api/v1/integrations_github.py` | Raw-body HMAC verify, `X-GitHub-Event`/`X-GitHub-Delivery` headers, inbox insert with `ON CONFLICT DO NOTHING`, 200 within 10 s | `github_deliveries` table only | New |
| `services/ticket_service` | Ticket create/update, cycle assignment, status side effects | `event_logger` | Changed: accepts `source=` and `cycle_id`, and passes `extra_recipients` for newly added assignees |
| `services/comment_service` | Comment CRUD, **@mention parsing** → extra recipients | `event_logger` | New (extracted from the router and MCP) |
| `services/event_logger` | **The only writer** of `ActivityEvent` + `Notification`. Now also writes the per-reason channel outbox | `services/notification_channels` | Changed: `source`, `extra_recipients`, `Notification.reason` |
| `services/notification_channels` | Which notification reasons go to Telegram; outbox insert with dedupe | `outbound_messages` | New |
| `services/user_service` (+ `auth_service`) | Roles, invites, temporary passwords, `must_change_password`, `token_version` bump on password change, `github_login`/Telegram linking codes | `one_time_tokens` | New/changed |
| `services/authz` | `require_lead(actor)`, `require_self_or_lead(actor, user_id)`. They raise `Forbidden(AppError)` | — | New |
| `services/cycle_service` | One active cycle; plan, start and close; carry-over (through `ticket_service.update_ticket`, so every move is logged); close-time snapshot | `ticket_service` | New |
| `services/team_query_service` (read model) | Per-person state, stale work, cycle progress, spec-label progress, PR waiting-for-review | read-only queries | New: shared by the dashboard REST endpoint, MCP `team_status`, and `report_service` |
| `services/report_service` | Deterministic Russian draft «Что сделано / Что планируем / Сложности» per person and for the team; save/submit; render for Telegram | `team_query_service`, `weekly_reports`, `notification_channels` (team post) | New |
| `services/github_service` | Parse `UL-n`, upsert `ticket_git_links`, map login→user, **status automation rules**, review-requested notifications | `ticket_service`, `event_logger`, `integrations/github/parser` | New |
| `integrations/github/{signature,parser}.py` | Constant-time HMAC compare; key extraction and event normalisation (pure) | — | New |
| `integrations/telegram/{client,format}.py` | httpx calls to the Bot API; MarkdownV2/HTML escaping; 4096-char splitting | — | New |
| `worker/` (`main.py`, `loops.py`, `schedule.py`) | Poll loops, scheduler tick, graceful SIGTERM, heartbeat | services, integrations | New |
| `migrate` compose service | `alembic upgrade head` | DB | New. Moves migrations out of the api `command:`, as §4.3.10 of the pattern library requires |

---

## 2. Recommended Project Structure (additions only)

Keep the **existing layer-first layout** (`models/ schemas/ services/ api/v1/`). Do not migrate to the pattern library's module-first `modules/<feature>/` in the middle of the milestone, because a half-migrated tree is worse than either layout. Record this as a deviation in an ADR, as PROJECT.md asks: "deviations are recorded as decisions".

```
api/src/
├── core/
│   ├── errors.py              # NEW AppError, NotFound, Forbidden, Conflict, ValidationFailed
│   ├── db.py                  # CHANGED: PRAGMA busy_timeout; helper for BEGIN IMMEDIATE
│   ├── clock.py               # NEW now_utc(), team_tz (zoneinfo, TEAM_TZ=Europe/Moscow), week math
│   └── config.py              # CHANGED: GITHUB_WEBHOOK_SECRET, TELEGRAM_BOT_TOKEN,
│                              #          TELEGRAM_TEAM_CHAT_ID, TEAM_TZ, STALE_DAYS; prod boot guard
├── models/
│   ├── cycle.py               # NEW Cycle
│   ├── weekly_report.py       # NEW WeeklyReport
│   ├── git_link.py            # NEW TicketGitLink
│   ├── github_delivery.py     # NEW GithubDelivery (inbox)
│   ├── outbound_message.py    # NEW OutboundMessage (outbox)
│   ├── scheduled_run.py       # NEW ScheduledRun
│   └── one_time_token.py      # NEW OneTimeToken (invite, telegram_link)
├── services/
│   ├── authz.py               # NEW
│   ├── comment_service.py     # NEW (extracted)
│   ├── notification_channels.py  # NEW
│   ├── user_service.py        # NEW
│   ├── cycle_service.py       # NEW
│   ├── team_query_service.py  # NEW (read model)
│   ├── report_service.py      # NEW
│   └── github_service.py      # NEW
├── integrations/
│   ├── github/{signature.py, parser.py}
│   └── telegram/{client.py, format.py}
├── api/v1/
│   ├── cycles.py  reports.py  team.py  integrations_github.py  telegram_link.py   # NEW
│   └── dashboard.py           # CHANGED: delegates to team_query_service
├── mcp/
│   ├── server.py              # MCPServer, ApiTokenVerifier, _actor, error mapping decorator
│   └── tools/{tickets,cycles,reports,team,github}.py
├── worker/{__main__.py, loops.py, schedule.py}
└── cli.py                     # CHANGED: grant-lead, create-invite, reprocess-delivery, run-job <name>
```

### Structure rationale

- **`integrations/` is separate from `services/`.** External wire formats (GitHub payload shapes, Telegram escaping) change for reasons unrelated to business rules, and pure parsers are easy to property-test.
- **`mcp/` becomes a package.** `mcp_server.py` is already 477 lines, about 10 tools are coming, and the pattern library caps files at about 600 lines. Splitting by domain mirrors `api/v1/`. Moving `_fts_escape` into `services/search_service.py` removes the existing MCP→router import (`ARCHITECTURE.md` "Circular imports").
- **`worker/` is a top-level entrypoint** next to `main.py` and `cli.py`: "one image, several roles" (pattern library §8.2).

---

## 3. Architectural Patterns

### Pattern 1: Adapter owns the transaction; services flush

**What:** The codebase already does this implicitly: routers and MCP tools call `db.commit()`, and services only `flush()`. Make it a written rule and apply it to the two new adapters, the webhook receiver and the worker.
**Why it matters here:** the outbox only works if `log_event`'s outbox rows commit atomically with the state change. If a service commits mid-flow, a crash can leave an event with no outbox row, or the reverse.
**Trade-off:** none worth noting. This is the existing convention.

### Pattern 2: Service-level authz + one error type, mapped per adapter

**What:** `cycle_service.close_cycle(db, actor=…)` starts with `require_lead(actor)`. Services raise `AppError` subclasses. REST registers one exception handler. MCP wraps every tool with a decorator that turns `AppError` into `ToolError(message)` (the SDK masks any other exception).
**Why not FastAPI `Depends(require_role)`:** MCP tools never see FastAPI dependencies. A dependency-only guard would leave MCP as an unguarded side door.

```python
# services/authz.py
def require_lead(actor: User) -> None:
    if actor.role != "lead":
        raise Forbidden("lead_only", "Only the team lead can do this")

# mcp/server.py
def tool(fn):
    @functools.wraps(fn)
    async def wrapper(*a, **kw):
        try:
            return await fn(*a, **kw)
        except AppError as e:
            raise ToolError(e.message) from e
    return mcp.tool()(wrapper)
```

### Pattern 3: `log_event` stays the single fan-out point, extended rather than bypassed

**What:** Extend the signature instead of adding parallel writers:

```python
async def log_event(db, *, ticket, actor_id, kind, payload=None,
                    source: str = "ui",                       # ui | mcp | github | system
                    extra_recipients: dict[int, str] | None = None,  # uid -> reason
                    ) -> ActivityEvent:
    # 1. insert ActivityEvent(source=source)
    # 2. recipients = {assignees, reporter, watchers} -> reason "watching"
    #    merged with extra_recipients (reason precedence: mention > review_requested > assigned > watching)
    #    minus actor
    # 3. insert Notification(user_id, event_id, reason)
    # 4. await notification_channels.enqueue(db, event, notifications)  # outbox, same txn
```

- `ticket_service` passes `{uid: "assigned"}` for newly added assignees.
- `comment_service` passes `{uid: "mention"}` for `@username` hits.
- `github_service` passes `{reviewer_uid: "review_requested"}`. The reviewer might not be a watcher, which is why `extra_recipients` exists.
- **Telegram filter:** `reason in {"assigned", "review_requested", "mention"}`, plus the user has a linked `telegram_chat_id` and `notify_telegram=true`. Everything else stays bell-only. This matches the PROJECT.md scope ("assigned, review requested, mentioned") and keeps chat volume low.

### Pattern 4: Inbox for inbound webhooks, processed by the worker

**What:** The receiver does four things only:
1. Read the raw body.
2. Verify `X-Hub-Signature-256` with `hmac.compare_digest`.
3. `INSERT … ON CONFLICT(delivery_id) DO NOTHING` into `github_deliveries`.
4. Commit and return `202`. A duplicate delivery returns 200 and does nothing.

GitHub requires a 2xx within **10 seconds**, recommends queueing and processing asynchronously, and **reuses the same `X-GitHub-Delivery` value on redelivery** (GitHub webhook best-practices doc, HIGH). The worker polls `processed_at IS NULL AND attempts < 5` every few seconds and calls `github_service.process_delivery(delivery_id)`, which is idempotent. Processing errors land in `github_deliveries.error`, and `cli reprocess-delivery <id>` retries one.
**Why not process inline:** SQLite write-lock contention with UI writes, plus the 10 s budget, plus a free audit and replay log. The worker exists anyway for Telegram.

### Pattern 5: Pure status-automation rules

**What:** `github_service.next_status(current: str, signal: GitSignal) -> str | None` is a pure function, unit-tested and ideally property-tested. If it returns a new status, the handler calls `ticket_service.update_ticket(db, actor=<mapped user or github-bot>, ticket=…, patch={"status": new}, source="github")`. That one call provides history, `closed_at` and notifications for free.

Rules, from PROJECT.md and team-plan §3b:

| Signal | Rule |
|---|---|
| `branch_created` | `TODO` → `IN_PROGRESS` |
| `pr_opened` / `ready_for_review` (non-draft) | `TODO` or `IN_PROGRESS` → `IN_REVIEW` |
| `pr_merged` | anything except `WONTFIX` → `DONE` |
| `pr_closed_unmerged` | `IN_REVIEW` → `IN_PROGRESS`, only if no other open PR is linked to the ticket |

General rules:
- Status only moves forward, apart from the unmerged-close case.
- **Never move out of `BLOCKED` or `WONTFIX`.**
- Never reopen `DONE` automatically.

**Actor:** if the event's `sender.login` matches `users.github_login`, that user is the actor, so they aren't notified about their own change and the history reads "Murad (via GitHub)". Otherwise the actor is a seeded, non-login `github-bot` system user. `update_ticket` requires a `User`, so a bot user avoids changing the signature.

### Pattern 6: Outbox for outbound Telegram

`outbound_messages(id, channel='telegram', chat_id, kind, body, dedupe_key UNIQUE, status queued|sending|sent|retry|dead|unknown, attempts, next_attempt_at, last_error, created_at, sent_at)`

Sender loop, one row at a time:
1. In a short `BEGIN IMMEDIATE` transaction, claim one row: `UPDATE … SET status='sending', attempts=attempts+1 WHERE id=(SELECT id … WHERE status IN ('queued','retry') AND next_attempt_at<=now ORDER BY id LIMIT 1) RETURNING …`. SQLite 3.35+ supports `RETURNING`. Commit.
2. Call `sendMessage` **outside any transaction**.
3. Map the result:
   - 200 → `sent`.
   - 429 → `retry` at `now + retry_after`.
   - 5xx or connect error → `retry` with exponential backoff and jitter; `dead` after 5 attempts.
   - 403 → `dead`, and clear the user's `telegram_chat_id`. Telegram returns 403 "bot can't initiate conversation" or "bot was blocked by the user" when the user never started the bot or blocked it.
   - Read timeout after the request was sent → `unknown`, no retry (at-most-once).
4. On startup, any row stuck in `sending` for more than 5 minutes → `unknown`.

Throttle to **1 msg/s per chat and ≤20 msg/min to the team group** (Telegram FAQ). At 9 users this is a cap that will rarely bind, not a queue-depth problem.
The team-chat Friday report uses `dedupe_key = "report:team:<cycle_id>:v<revision>"` and is split into chunks under 4096 characters, each chunk its own row with the suffix `:part<n>`.

### Pattern 7: Scheduler tick with DB-claimed periodic runs

**What:** No APScheduler and no cron. `worker/schedule.py` declares about 3 jobs in code:

```python
JOBS = [
  Periodic("friday_drafts",  weekday=4, at=time(15, 0), tz=TEAM_TZ, run=report_service.generate_all_drafts),
  Periodic("stale_digest",   weekday=None, at=time(10, 0), tz=TEAM_TZ, run=team_query_service.send_stale_digest),
  Periodic("outbox_gc",      weekday=6, at=time(3, 0), tz=TEAM_TZ, run=housekeeping.prune),
]
```

Every 30 s the tick computes each job's current `period_key` (for example `friday_drafts:2026-11-06`). If the run is due, it executes `INSERT INTO scheduled_runs(job, period_key) … ON CONFLICT DO NOTHING`. **Only the inserter runs the job.** A restart or a doubled tick is harmless. A job missed while the worker was down runs on the next tick if it is still the same period, so catch-up is built in. `cli run-job friday_drafts` runs a job manually for testing and break-glass.
**Trade-off:** about 80 lines of our own code instead of a dependency. APScheduler 4.x is still pre-release (latest seen 4.0.0a6), and 3.x would need its own persistent jobstore to survive restarts without double-firing.

### Pattern 8: Read model computed on read (no materialised stats)

At 9 users and hundreds of tickets, every dashboard, spec-progress and stale query is a few milliseconds in SQLite, so do not add counters or summary tables. Specifics:
- **Spec progress:** `SELECT j.value AS label, COUNT(*) total, SUM(t.status IN ('DONE','WONTFIX')) closed FROM tickets t, json_each(t.labels) j WHERE j.value LIKE 'spec:%' GROUP BY j.value`. This uses SQLite's JSON1, which ships with modern SQLite. Optionally filter by `cycle_id`.
- **Stale work:** active tickets whose `MAX(activity_events.created_at)` and latest git-link `updated_at` are both older than `STALE_DAYS`.
- **Idle person:** an active user with no assigned ticket in `IN_PROGRESS`/`IN_REVIEW` and no event in N days.
- **PR waiting for review:** a `ticket_git_links` row with `kind='pr'`, `state='open'`, no draft, `review_state` null or `review_requested`, and age greater than N.
- **The one exception: a cycle snapshot on close.** `cycles.summary_json` stores planned, done and carried-over counts plus ticket ids, so history doesn't shift when tickets are edited later.

---

## 4. Data Model Additions and Migration Order

The existing naming is `NNNN_slug.py`. Keep `0006…` for continuity rather than switching to the library's `YYYYMMDD_NNNN` mid-repo, and note the deviation in an ADR. Every revision is **additive and deploy-safe** (`_docs/MIGRATIONS.md`, expand/contract).

> ⚠ **SQLite + FTS5 rule:** add columns to `tickets`, `comments` and `users` with plain `op.add_column` (SQLite `ALTER TABLE ADD COLUMN`, nullable or with a constant default). **Do not use `op.batch_alter_table` on `tickets` or `comments`.** Batch mode recreates the table, and dropping a table drops its triggers, so the FTS5 sync triggers from 0002 would vanish silently and search would go stale. A FK on an added column works only if the column is nullable with a NULL default. SQLite cannot `ADD COLUMN … UNIQUE`, so create a separate unique index instead.

| Rev | Phase | Changes | Notes |
|---|---|---|---|
| **0006_auth_hardening** | Hardening | `users.token_version INT NOT NULL DEFAULT 0`; `users.must_change_password BOOL NOT NULL DEFAULT 0`; **unique index `ix_users_username_lower` on `lower(username)`** (expression index) | The data step first checks for case-insensitive duplicates and aborts with a clear message. Put `token_version` in the refresh and access JWT claims, and compare it in `get_current_user` and `/auth/refresh`. Bumping it on password change revokes all sessions without a refresh-token table. |
| **0007_roles_invites** | Accounts | `users.role TEXT NOT NULL DEFAULT 'member'` + `CHECK(role IN ('lead','member'))`; backfill `role='lead'` for the existing operator (lowest id, or `cli grant-lead`); new table `one_time_tokens(id, purpose CHECK IN ('invite','telegram_link'), token_hash UNIQUE, user_id FK, created_by FK, expires_at, used_at, created_at)` | One table for invite links and Telegram link codes. Store hashes only. Invites: the lead creates the user with `must_change_password=1` and either shows a temporary password or issues an invite token that lets the user set a password. |
| **0008_cycles** | Cycles | `cycles(id, name, starts_on DATE, ends_on DATE, status CHECK IN ('planned','active','closed'), goal_md, summary_json, closed_at, closed_by FK, created_at, updated_at)`; **partial unique index `uq_cycles_one_active ON cycles(status) WHERE status='active'`**; `tickets.cycle_id INT NULL REFERENCES cycles(id) ON DELETE SET NULL` + index | SQLite supports partial indexes, so the database itself enforces one active cycle. A ticket moving between cycles is a `CYCLE_CHANGE` event through `update_ticket`. Add `cycle_id` to `_EDITABLE_FIELDS` and `_KIND_FOR_FIELD`. |
| **0009_weekly_reports** | Report | `weekly_reports(id, cycle_id FK, user_id FK NULL, scope CHECK IN ('person','team'), done_md, planned_md, blockers_md, status CHECK IN ('draft','submitted'), generated_at, submitted_at, posted_at, revision INT, created_at, updated_at)`; `UNIQUE(cycle_id, user_id) WHERE scope='person'` and `UNIQUE(cycle_id) WHERE scope='team'` | **SQLite treats NULLs as distinct in UNIQUE**, so a plain `UNIQUE(cycle_id, user_id)` would allow many team rows. That is why the two partial indexes exist. Regenerating the draft overwrites only while `status='draft'`, so submitted text is never clobbered. |
| **0010_event_source_reason** | Team read model / notifications | `activity_events.source TEXT NOT NULL DEFAULT 'ui'`; `notifications.reason TEXT NOT NULL DEFAULT 'watching'` | Plain add_column; neither table has FTS triggers. Lets the report tell automation apart from human work, and drives the Telegram filter. Can merge into 0008 if phases compress. |
| **0011_worker_queues** | Worker | `scheduled_runs(job, period_key, started_at, finished_at, status, error, PRIMARY KEY(job, period_key))` | First worker artefact. The `migrate` service lands in the same phase. |
| **0012_github** | GitHub | `users.github_login TEXT NULL` + unique index on `lower(github_login)`; `github_deliveries(delivery_id TEXT PK, event, action, received_at, processed_at, attempts, error, payload_json)`; `ticket_git_links(id, ticket_id FK CASCADE, kind CHECK IN ('branch','pr','commit'), repo, ref_key, number, sha, url, title, state, is_draft, review_state, ci_state, author_login, merged_at, created_at, updated_at, UNIQUE(ticket_id, kind, repo, ref_key))`; seed the `github-bot` system user (`is_active=0`, unusable password) | `ref_key` is the branch name, the PR number as text, or the commit sha. One PR can link to several tickets (one row each). Prune `payload_json` after 30 days in `outbox_gc`. |
| **0013_telegram** | Telegram | `users.telegram_chat_id INT NULL` + unique index; `users.notify_telegram BOOL NOT NULL DEFAULT 1`; `outbound_messages(...)` as in Pattern 6, with `UNIQUE(dedupe_key)` and index `(status, next_attempt_at)` | The team chat id comes from an env var (`TELEGRAM_TEAM_CHAT_ID`), not a table. |

**Event kinds to add** to `EVENT_KINDS` in `core/enums.py` (and to the UI timeline renderer): `CYCLE_CHANGE`, `GIT_LINK_ADD`, `PR_REVIEW_REQUESTED`, `PR_CHANGES_REQUESTED`, `PR_APPROVED`.
**Not events:** CI ticks, commit links after the first, and PR title edits. They only update the `ticket_git_links` row. Writing an event, and therefore notifications, for every CI run would spam watchers. A git-link row is a sibling aggregate, not a ticket field, so updating it silently does not break the "every ticket change goes through `log_event`" invariant.

**Not added, on purpose:** epics or spec tables (labels cover it); a generic `background_jobs` table (the three specialised queues carry domain columns and natural idempotency keys, and a generic table would only hold pointers to them; this still follows pattern-library §6.1 rung 2, "DB table + separate worker", adapted to SQLite); refresh-token rows (`token_version` is enough for 9 users); nullable `activity_events.ticket_id` for cycle or report events (cycle lifecycle lives on `cycles` columns, and making `ticket_id` nullable would break every existing join and the per-ticket timeline).

---

## 5. Data Flow

### 5.1 UI and REST write (unchanged shape, now authz- and outbox-aware)

```
RTK mutation → nginx /api → router (validate, get_current_user)
  → service (authz → mutate → flush)
      → log_event → ActivityEvent + Notification(reason) + OutboundMessage?   [same txn]
  → router commits → response → RTK invalidates tags
  … worker later: outbox → Telegram
```

### 5.2 MCP write ("plan next week" from an AI client)

```
client → /mcp (skut_ token) → ApiTokenVerifier → tool wrapper
  → cycle_service.plan(actor, cycle_id, ticket_ids)    # require_lead inside
      → for each ticket: ticket_service.update_ticket(patch={"cycle_id": …}, source="mcp")
          → log_event(CYCLE_CHANGE)
  → tool commits → JSON result   (AppError → ToolError so the model sees the reason)
```

### 5.3 GitHub webhook → status change

```
GitHub → Cloudflare → Caddy → nginx /api → integrations_github router
   verify HMAC(raw body) ─fail→ 401
   INSERT github_deliveries ON CONFLICT DO NOTHING → commit → 202     (well under 10 s)
worker inbox poller (every 2–5 s):
   github_service.process_delivery(id):
      normalise (parser: event+action → GitSignal list, UL-n keys from branch/title/body/commits)
      for each key → ticket exists?
         upsert ticket_git_links (first link → log_event GIT_LINK_ADD)
         review requested → log_event(PR_REVIEW_REQUESTED, extra_recipients={reviewer: review_requested})
         new = next_status(ticket.status, signal) → ticket_service.update_ticket(source="github")
      mark processed_at   [one txn per delivery; failure → error + attempts++]
```

### 5.4 Telegram notification and linking

```
Linking:  Settings "Connect Telegram" → POST /telegram/link → one_time_tokens(telegram_link, 15 min)
          → UI shows t.me/<bot>?start=<code>   (≤64 base64url chars)
          user taps Start → worker getUpdates poller sees "/start <code>"
          → user_service.link_telegram(code, chat_id) → reply "Connected as <username>"
Delivery: log_event → notification_channels.enqueue (reason filter) → outbound_messages
          → worker sender → sendMessage → status update (Pattern 6)
```

Use **getUpdates long polling, not a Telegram webhook**. It adds no inbound endpoint or secret, and the worker is already a long-running loop. A Telegram webhook and getUpdates are mutually exclusive, so pick polling and never call `setWebhook`. Outbound traffic goes from the DigitalOcean droplet to `api.telegram.org`, so blocking in Russia affects only the recipients' phones, which need a VPN, and not the server.

### 5.5 Friday report

```
Thu/Fri: worker tick "friday_drafts" (Fri 15:00 TEAM_TZ) → report_service.generate_all_drafts(active cycle)
   per active user: team_query_service.person_window(user, cycle window) →
      done     = CLOSE events by/for the user's tickets in the window (+ merged PRs, once GitHub ships)
      planned  = open tickets in the next or planned cycle, plus open IN_PROGRESS tickets (+ open PRs)
      blockers = BLOCKED tickets, stale tickets, changes-requested or failing CI (after GitHub)
   → upsert weekly_reports(scope=person, status=draft)   [never overwrite submitted]
   → in-app reminder (bell) + Telegram "your draft is ready"
Member edits (UI or MCP weekly_report_draft → AI polishes → submit_weekly_report)
Lead: GET team rollup → edit → "Post to team chat" → report_service.post_team(cycle) → outbox rows (chunks)
```

**Opinion:** generate drafts automatically, but **post to the team chat only on the lead's explicit action**. Auto-posting unreviewed drafts into the mandatory «Еженедельные отчёты» channel is the riskiest outcome in the whole feature set. Generation is **deterministic templating on the server, with no LLM**. Server-side LLMs are blocked or costly from Russia, and the members' own AI clients already do the polishing through MCP. The server stays a fact source.

### 5.6 Cycle close with carry-over

```
lead → cycle_service.close(cycle) [require_lead]
  → ensure next cycle exists (create planned Mon–Fri in TEAM_TZ if missing)
  → snapshot summary_json (planned/done/carried ids)
  → for each unfinished ticket: update_ticket(patch={"cycle_id": next.id}, source="system") → CYCLE_CHANGE
  → cycle.status=closed; next.status=active    [one transaction; partial unique index guards "one active"]
```

Order inside the transaction matters: **close the old cycle before activating the next one**, or the partial unique index fires.

---

## 6. Deploy topology changes

```yaml
# deploy/compose.yml (sketch)
services:
  migrate:
    image: ulbi-tracker-api:${RELEASE}
    command: ["alembic", "upgrade", "head"]
    restart: "no"
    volumes: [*data]
  api:
    command: uvicorn src.main:app --host 0.0.0.0 --port 8100 --proxy-headers ...   # no alembic here
    depends_on: { migrate: { condition: service_completed_successfully } }
  worker:
    image: ulbi-tracker-api:${RELEASE}
    command: ["python", "-m", "src.worker"]
    depends_on: { migrate: { condition: service_completed_successfully } }
    volumes: [*data]                      # SAME bind mount: WAL needs same host, not a network FS
    stop_grace_period: 30s
    healthcheck: { test: ["CMD-SHELL", "find /tmp/worker-heartbeat -mmin -2 | grep -q ."] }
    # no networks.edge: the worker needs egress to GitHub/Telegram, no inbound
```

- **SQLite across two containers works** because both are on one host with one bind mount. WAL coordinates multiple processes through the `-shm` file, but does **not** work over a network filesystem (sqlite.org/wal.html, HIGH).
- **Set `PRAGMA busy_timeout`** explicitly in `db.py` (for example 10000 ms). Python's `sqlite3` defaults to a 5 s timeout, but make it explicit and visible. **Keep worker transactions short**, never hold one across an HTTP call, and use `BEGIN IMMEDIATE` for claim-then-update. A read transaction that upgrades to a write after another connection has committed gets `SQLITE_BUSY` immediately, without waiting on the busy handler.
- **The backup is unchanged:** `backup.sh` already uses the online backup API inside the `api` container, which is safe with concurrent writers. Add `TEAM_TZ` and the new secrets to `/etc/ulbi-tracker/ulbi-tracker.env`, and extend the prod boot guard so prod refuses to start when `GITHUB_WEBHOOK_SECRET` is empty or when `TELEGRAM_BOT_TOKEN` is set without a team chat id.
- **Timezone:** use `zoneinfo` with `TEAM_TZ=Europe/Moscow`. Install the `tzdata` pip package, because the slim image may lack the system zone database. Store UTC, compute week and cycle boundaries in `TEAM_TZ`.
- **Webhook path:** `/api/v1/integrations/github/webhook` is already covered by nginx `location /api/`, and `client_max_body_size 26m` is enough for GitHub's payloads. **Check that Cloudflare Bot Fight Mode or the WAF does not challenge GitHub's POSTs.** If it does, add a WAF skip rule for that path (MEDIUM; needs verification on this zone).

---

## 7. Suggested Build Order

| # | Phase | Delivers | Depends on | Why here |
|---|---|---|---|---|
| 1 | **Hardening + seams** | Security items from PROJECT.md (0006: `token_version`, case-insensitive username, `must_change_password` column); `core/errors.py` + REST handler + MCP wrapper; `services/authz.py` scaffold; extract `comment_service` and `search_service`; split `mcp/`; the "adapter commits" rule; `docs/ARCHITECTURE.md` skeleton; CI (pytest + vitest + build + "one Alembic head") | — | No teammate logs in before this. The seams make every later feature "one service + three thin adapters" instead of three copies. |
| 2 | **Accounts: roles + invites** | 0007; lead/member; invites and temporary passwords; forced password change (the API rejects everything except `/auth/me` and change-password while `must_change_password` is set); user-management lead-only | 1 (authz, errors) | Cycles, labels and user admin are lead-only, so roles must exist first. Onboarding 8 people is also the gate to real usage. |
| 3 | **Weekly cycles** | 0008; `cycle_service`; REST + MCP (`current_cycle`, `plan_cycle`, `close_cycle`); board and backlog cycle filter; carry-over | 2 | The cycle is the time window for the report and for dashboard progress. |
| 4 | **Team read model: dashboard + spec labels** | 0010; `team_query_service`; `/team` REST, MCP `team_status` and `spec_progress`; UI dashboard ("who runs what", stale, cycle progress, spec-label progress), **without PR columns yet** | 3 | One read model that both the dashboard and the report consume. Building it first means the report is mostly formatting. It can swap with phase 5 if the report must exist by the first Friday; whichever ships first creates `team_query_service`. |
| 5 | **Friday report** | 0009; `report_service`; REST + MCP (`weekly_report_draft`, `submit_weekly_report`, `team_report`); edit/copy UI; manual "generate drafts" button (the scheduler comes next) | 3, 4 | Core value. Works without GitHub or Telegram; both enrich it later. |
| 6 | **Worker + scheduler** | `migrate` one-shot, `worker` service, `busy_timeout`, 0011 `scheduled_runs`, the tick; jobs: `friday_drafts` (moves the phase 5 button onto a schedule), `stale_digest` (bell-only until Telegram) | 5 (a job to run) | Small, but GitHub and Telegram both depend on it. Fixes "migrations in api CMD" at the same time. |
| 7 | **GitHub integration** | 0012; receiver + inbox; parser; `github_service` + automation rules; `ticket_git_links`; Development panel; `github_login` in profile; dashboard PR columns and report PR facts through `team_query_service`; MCP `ticket_dev_status`, `link_pr` | 6 (inbox poller), 3/4/5 (enriches them) | The dashboard's "linked open PRs" and "PRs waiting for review" really do need this, so the dashboard ships first and gets PR fields here, which is cheap because it is one read model. |
| 8 | **Telegram bot** | 0013; outbox; linking via `/start`; reason-filtered personal notifications; lead "Post to team chat"; stale digest to the lead | 6 (worker), 5 (report to post), 7 (review_requested reason) | An add-on channel (~95% blocked in Russia). The bell must already be complete. Last, so its notification reasons are all present when it lands. |

**Ordering answers to the explicit questions:**
- **Roles before cycles?** Yes. Cycle plan and close are lead-only, and `require_lead` must exist in services before the cycle tools ship over MCP, or MCP becomes an unguarded path.
- **Cycles before the report?** Yes. The report window is the cycle (Mon–Fri in `TEAM_TZ`), and "planned" means the next cycle. Without cycles you would invent an ad-hoc week concept and then migrate it away.
- **Webhooks before dashboard PR state?** No need to block on it. Ship the dashboard in phase 4 without PR state. GitHub (phase 7) adds PR fields to `team_query_service`, and the dashboard, report and MCP pick them up in one place.
- **Worker before GitHub and Telegram?** Yes. One small phase removes the temptation to process webhooks inline or send Telegram from request handlers.

**Phases likely to need deeper research:** phase 7 (GitHub event matrix: draft PRs, `ready_for_review`, multiple PRs per ticket, force-pushes, the `create` event only firing for branches pushed to GitHub, org-hook permissions on the free plan, Cloudflare WAF) and phase 8 (Telegram formatting and escaping, group privacy mode, reachability from Russia).
**Standard patterns, skip research:** phases 2, 3, 4 and 6.

---

## 8. Scaling Considerations

| Scale | Adjustments |
|---|---|
| 9 users (actual) | Everything in this doc. One API process, one worker, SQLite. Read models are computed on read. |
| ~50 users / several teams | Still fine. Add indexes on `activity_events(ticket_id, created_at)` if the stale queries slow down. Multi-team is out of scope. |
| Beyond | Not a goal. The design breaks first at SQLite's single writer, and the fix is Postgres + `SKIP LOCKED`, which is exactly the pattern library's default. The queue tables port as they are. |

**First bottleneck:** write contention between the worker and the API during webhook bursts, such as a force-push with many commits. Mitigation: one transaction per delivery, short claims, `busy_timeout`. **Second:** none realistic at this scale.

---

## 9. Anti-Patterns

### Anti-pattern 1: A role check only in a FastAPI dependency
**What people do:** `Depends(require_role("lead"))` on the REST route.
**Why it's wrong:** MCP tools bypass FastAPI dependencies, so any member could close a cycle from Cline.
**Do this instead:** call `require_lead(actor)` inside the service. A REST dependency may duplicate it for 403-before-validation, but the service check is the authority.

### Anti-pattern 2: Webhook handler mutating tickets directly
**What people do:** `ticket.status = "IN_REVIEW"` in the webhook code "because it's a system change".
**Why it's wrong:** no history, no `closed_at`, no notifications, and the board stops reflecting why things moved.
**Do this instead:** `github_service` → `ticket_service.update_ticket(source="github")`.

### Anti-pattern 3: Sending Telegram from the request or inside the DB transaction
**What people do:** `await telegram.send(...)` in `log_event` or in a router.
**Why it's wrong:** a slow Telegram call holds the SQLite write lock and stalls every writer. If the transaction rolls back after the send, the user is notified of a change that never happened.
**Do this instead:** write an outbox row in the transaction; the worker sends after commit.

### Anti-pattern 4: Worker or scheduler in the FastAPI lifespan
**What people do:** start an `asyncio.create_task(loop())` next to `mcp.session_manager.run()`.
**Why it's wrong:** it dies with the web process, would multiply if uvicorn ever gets `--workers`, and couples deploy restarts to job timing (pattern library §6.1, Affini ADR 0009).
**Do this instead:** use the separate `worker` service.

### Anti-pattern 5: `batch_alter_table` on `tickets` or `comments`
**What people do:** use Alembic batch mode to add a FK or CHECK to `tickets` on SQLite.
**Why it's wrong:** the table copy-and-drop deletes the FTS5 triggers, so search silently stops indexing.
**Do this instead:** plain `add_column` (nullable FK, no constraint changes). If a table rebuild is ever unavoidable, re-create the triggers in the same migration and add a test that inserts a ticket and finds it through FTS.

### Anti-pattern 6: An ActivityEvent or notification for every git signal
**What people do:** log CI status, every push and every PR edit as events.
**Why it's wrong:** it floods the bell and Telegram, and buries the human history.
**Do this instead:** silently update the `ticket_git_links` row; log only first link, status transitions and review requests or verdicts.

### Anti-pattern 7: Auto-posting the team report
**What people do:** the Friday job posts drafts straight to the group.
**Why it's wrong:** it posts unreviewed text to a mandatory channel that the programme organisers read.
**Do this instead:** auto-generate drafts, remind people, and post only when the lead clicks.

---

## 10. Integration Points

### External services

| Service | Pattern | Gotchas |
|---|---|---|
| GitHub org webhook | HMAC over the **raw** body (`await request.body()` before any JSON parsing); inbox keyed by `X-GitHub-Delivery` | 2xx within 10 s; redelivery keeps the same delivery id; GitHub has no guaranteed auto-retry, so use "Redeliver" in the UI or API after an outage. The `gh` token needs `admin:org_hook` to create the org hook. The `create` event fires only for branches pushed to GitHub; local branches are invisible. The free org plan is fine for webhooks. |
| Telegram Bot API | Outbound `sendMessage` from the worker; `getUpdates` long polling for `/start <code>` | The user must `/start` the bot before it can DM them (403 otherwise). 1 msg/s per chat, 20/min per group, ~30/s global. 4096-char message limit. Escape MarkdownV2 or use HTML parse mode (simpler). Recipients in Russia need a VPN; the bell is the fallback. |
| Cloudflare edge | Already in front | Possible WAF/bot challenge on webhook POSTs; verify with a test delivery after setup. |

### Internal boundaries

| Boundary | Communication | Notes |
|---|---|---|
| REST / MCP / webhook receiver / worker ↔ services | Direct async function calls with `(db, actor=…)` | Adapters commit; services flush; `AppError` is the only error currency. |
| `ticket_service` ↔ `event_logger` | Direct call | `event_logger` is the only writer of events, notifications and channel outbox rows. |
| `cycle_service`, `github_service` ↔ `ticket_service` | Direct call (`update_ticket`) | Never touch `Ticket` business fields directly. |
| `report_service` ↔ `team_query_service` | Direct call (read-only) | The report is formatting over the read model; no separate queries. |
| api ↔ worker | **The database only** (queue tables) | No HTTP between them and no shared memory. The worker could be stopped for a day and nothing in the API breaks; Telegram is simply delayed. |
| UI ↔ API | RTK Query; new tags `Cycle`, `Report`, `Team`, `GitLink` | Mirror the new enums (`role`, cycle status, event kinds) in `ui/src/entities/*/model/types.ts`, or adopt OpenAPI codegen (pattern library §5.4) now that the API surface roughly doubles. |

---

## Sources

- Codebase, read directly: `api/src/services/event_logger.py`, `api/src/services/ticket_service.py`, `api/src/mcp_server.py`, `api/src/main.py`, `api/src/core/db.py`, `api/src/core/enums.py`, `api/src/models/{user,ticket,event,notification}.py`, `api/src/api/v1/dashboard.py`, `deploy/compose.yml`, `ui/nginx.conf`, `deploy/scripts/backup.sh`, `api/Dockerfile`, `api/pyproject.toml` (HIGH)
- `.planning/PROJECT.md`, `.planning/codebase/ARCHITECTURE.md`, `.planning/codebase/STRUCTURE.md`, `docs/pattern-library/backend-and-infra.md` §§4.3, 4.5, 6.1, 6.2, 8.2; `../skutickr-team-plan.md` §3, §3b (HIGH)
- [GitHub: Best practices for using webhooks](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks): 10 s response limit, async processing, `X-GitHub-Delivery` kept on redelivery (HIGH)
- [Telegram Bots FAQ](https://core.telegram.org/bots/faq): 1 msg/s per chat, 20 msg/min per group, ~30 msg/s global, 429 on excess (HIGH)
- [Telegram deep links](https://core.telegram.org/api/links#bot-links): `start` parameter of up to 64 base64url characters (HIGH)
- [telegram-errors list](https://github.com/vrumger/telegram-errors), [TelegramBotAPI/errors](https://github.com/TelegramBotAPI/errors): 403 "bot can't initiate conversation with a user" until the user starts the bot (MEDIUM, community, consistent across sources)
- [SQLite WAL](https://www.sqlite.org/wal.html): multiple processes on the same host are supported; no network filesystems (HIGH). The `SQLITE_BUSY`-on-upgrade behaviour is general SQLite knowledge, not stated on that page (MEDIUM)
- [APScheduler on PyPI](https://pypi.org/project/APScheduler/4.0.0a6/): the 4.x line is still pre-release (MEDIUM; the newest result seen was dated 2025)
- SQLite treating NULLs as distinct in UNIQUE indexes, partial and expression indexes, `RETURNING` (3.35+), JSON1 `json_each`, triggers dropped with their table: standard SQLite documentation behaviour (HIGH, from training knowledge, not re-fetched)

---
*Architecture research for: internal team task tracker, milestone integrating cycles, report, dashboard, roles, GitHub, Telegram and the worker*
*Researched: 2026-11-06*
