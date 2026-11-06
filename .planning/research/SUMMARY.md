# Project Research Summary

**Project:** Project Tracker (ulbi-project-group-12), a brownfield SkuTickr fork
**Domain:** Lean, anti-Jira internal task tracker for one 9-person team. MCP/API-first, with weekly cycles, GitHub-driven status, a Friday report and a Telegram add-on.
**Researched:** 2026-11-06
**Confidence:** MEDIUM-HIGH. Codebase findings and package versions are HIGH. External-service behaviour is MEDIUM. Report and dashboard "best practice" is LOW-MEDIUM.

## Executive Summary

This milestone turns a working single-user SkuTickr fork into the team's daily tool. The research agrees on the method: keep the existing stack and add almost no dependencies. Put all business logic in services, with REST, MCP, the GitHub webhook receiver and a background worker as thin adapters over them. `ticket_service` → `log_event` stays the single mutation and fan-out point. The model to copy is Linear's cycles: a fixed recurring week, automatic carry-over, and auto-add of started work. Skip everything Scrum-like. The Friday report is a **deterministic, server-side Russian draft built from activity events**. There is no LLM on the server; members' own AI clients polish the draft through MCP, and only the lead posts it to the team chat, with an explicit click.

The recommended build order follows hard dependencies:
1. security hardening, plus the seams every later feature needs (errors, authz in services, the transaction rule);
2. roles and invites;
3. cycles;
4. the team read model (dashboard and spec labels);
5. the Friday report;
6. the worker and scheduler;
7. GitHub automation;
8. Telegram.

The first five phases deliver the core value (accounts, cycles, report, dashboard) for the first real team week with no external integrations. GitHub and Telegram then enrich the same read model and the same `log_event` fan-out.

The main risks:
- **Inviting the team before hardening lands.** Today any user can change anyone's password.
- **GitHub automation fighting humans** or misreading events (out-of-order deliveries, reverts, multi-ticket PRs).
- **SQLite lock contention** once a second writer appears.
- **A dashboard that feels like surveillance** to an unpaid team that is mostly juniors.

Mitigations:
- Make hardening a hard gate before any invite.
- Process webhooks as order-independent snapshot recomputes with forward-only precedence rules.
- Set `busy_timeout`, use `BEGIN IMMEDIATE`, keep transactions short, and never do network I/O inside a transaction.
- Make the dashboard work-centric (stuck tickets, not idle people).

## Reconciled Conflicts (decisions for the roadmapper)

### 1. Background work: a separate `worker` container (same image). Do not use asyncio tasks in the API lifespan.

STACK and ARCHITECTURE recommend a `worker` compose service (`python -m src.worker`). PITFALLS (Pitfall 8) prefers asyncio tasks inside the single uvicorn process, to avoid two SQLite writer processes. **Decision: separate worker container.** Rationale:
- The user's own pattern library (§6.1, Affini ADR 0009) explicitly forbids running workers or schedulers in the FastAPI lifespan. The tasks die with the web process, would multiply under `--workers N`, and tie deploy restarts to job timing. The project rule is "follow the pattern library; record deviations", and nothing here justifies a deviation.
- Two processes on SQLite are safe here. WAL supports multiple processes on one host with one bind mount (sqlite.org/wal.html, HIGH). The real risk is the deferred read→write upgrade returning `SQLITE_BUSY` immediately. A single process does not remove that risk either: the API already has concurrent async sessions, and MCP writes `last_used_at` on every token request.
- The mitigations PITFALLS lists apply equally to both designs:
  - `PRAGMA busy_timeout=5000` (or 10000) and `synchronous=NORMAL`;
  - `BEGIN IMMEDIATE` for write and claim transactions (SQLAlchemy `isolation_level=None` + a `begin` event);
  - short transactions with no HTTP calls inside them (outbox/inbox);
  - throttle `last_used_at` to once per 5–10 minutes.
- PITFALLS' second concern, that migrations race on container start, goes away with ARCHITECTURE's **one-shot `migrate` service**. Both `api` and `worker` depend on it (`service_completed_successfully`), and the worker runs no migrations.
- Hard invariants to document: `api` runs with `--workers 1`, and the worker runs exactly **one replica**. That prevents double pollers and double schedules. Scheduled jobs are idempotent anyway, through `UNIQUE(job, period_key)`.
- Exit criterion: the "5 concurrent MCP writers + webhook burst + Telegram send" load test from PITFALLS shows no "database is locked".

### 2. Telegram inbound: long polling (`getUpdates`) from the worker. Do not use a webhook.

STACK recommends a webhook with `secret_token`. ARCHITECTURE and PITFALLS recommend long polling. **Decision: long polling.** Rationale:
- The droplet's 443 accepts only Cloudflare traffic, so a Telegram webhook would have to cross the Cloudflare proxy, Caddy and nginx. Bot Fight Mode or the WAF could challenge Telegram's POSTs, which is the very failure mode STACK names as its own trigger for the polling fallback.
- Polling needs no inbound endpoint, secret or edge rule. The worker is already a long-running loop, and outbound traffic from the EU droplet to `api.telegram.org` is not blocked.
- Inbound volume is tiny: `/start <code>` linking, `/stop`, and `my_chat_member` events.
- Rules:
  - Never call `setWebhook`; call `deleteWebhook` once at startup.
  - Exactly one poller (the single worker replica).
  - The dev environment uses a **different bot token**, to avoid `409 Conflict`.
  - Use `getUpdates(timeout=50)`.
- The outbound side is unchanged across all three files: an outbox, HTML parse mode, chunks of about 3500 characters, throttling, and 403 → unlink.

### 3. Smaller reconciliations

- **Cycle membership history.** ARCHITECTURE uses `tickets.cycle_id` plus a close-time `summary_json` snapshot; FEATURES adds `carry_count`. PITFALLS (Pitfall 13) warns that overwriting `cycle_id` loses slip history and recommends a `cycle_tickets` join table. **Decision:** keep `tickets.cycle_id` as the *current* pointer (simple board and backlog filters, and edits go through `update_ticket`), **plus** a `cycle_tickets(cycle_id, ticket_id, added_at, added_mid_cycle, outcome, carried_to_cycle_id)` history table written at plan, auto-add and close. "Carried ×N" and "what slipped last week" then become queries. Recovering lost history later is HIGH-cost.
- **GitHub status logic.** ARCHITECTURE's `next_status(current, signal)` is keyed on the event action. PITFALLS (Pitfall 1) wants snapshot-and-recompute. **Decision:** recompute. Upsert the PR/branch state into `ticket_git_links` from the full payload, ignoring stale `updated_at`. Then derive the desired status from *all* linked PRs and branches through a pure function. Apply ARCHITECTURE's forward-only guards and PITFALLS' precedence rules (never touch BLOCKED, WONTFIX or IDEA; never leave DONE automatically; a recent manual change wins). The result is order-independent and replay-safe, and supports a `reconcile` command.
- **Which `UL-n` mentions drive status.** FEATURES treats a key in the branch, title or body as closing. PITFALLS (Pitfall 3) splits linking from driving. **Decision (PITFALLS):** keys in the **branch name or PR title drive status**. Keys in the body and commits only **link**, unless they come with a closing keyword (`closes UL-12`). Revert PRs (`revert-` branch or a `Revert "` title) only link and flag. DONE requires `merged && base.ref == default_branch` and no other open closing PR. Only mapped team members drive status; bots and fork PRs only link.
- **MCP surface shape.** PITFALLS floats `cycle(action=…)` consolidation; FEATURES says no `action=` multiplexing for weak models. **Decision:** a flat set of verb-named tools, **about 20 in total** (the 10 existing plus 10 new, as listed in FEATURES), with human keys (`UL-42`, `username`, `2026-W46`), concise output and corrective `ToolError`s. Irreversible or bulk tools (`plan_cycle`, `close_cycle`, team-report post) need `apply=false` preview or `confirm=true`.
- **Report window.** STACK suggests weekend activity rolls into the previous week; PITFALLS says planning is Mon–Fri but attribution is the full 7 days. **Decision:** cycles span Monday 00:00 to the next Monday 00:00 MSK in UTC instants for attribution, and are displayed as Mon–Fri for planning. Attribute "done" by the DONE event timestamp.
- **Roles naming.** Use `role IN ('lead','member')` in the schema. "Admin" in PITFALLS means the same thing.

## Key Findings

### Recommended Stack

Nothing big is added. The existing FastAPI / async SQLAlchemy 2.0 / SQLite+FTS5 / Alembic / React 19 / Vite 7 / AntD 6 / RTK Query / `mcp` 2.x stack is kept. Most new capabilities are stdlib plus about 100 lines of our own code. Bot frameworks, schedulers, GitHub SDKs and LLM SDKs were each considered and rejected with concrete reasons. Details: [STACK.md](./STACK.md).

**Core technologies:**
- **stdlib `hmac` + narrow Pydantic models (`extra="ignore"`)**: GitHub webhook verification and parsing. The webhook phase needs no outbound calls. Defer githubkit 0.17 until there are GitHub API calls or a GitHub App.
- **httpx2 2.16** (already a transitive dependency of `mcp` 2.3): a hand-written ~100-line Telegram client. aiogram 3.31 pins `pydantic<2.14`, and python-telegram-bot is a full framework for three calls. Fall back to httpx 0.28.1 if httpx2 parity is off.
- **DB-table worker loop** (`job_runs`/`scheduled_runs`, `outbox`/`outbound_messages`, `github_deliveries`): no APScheduler (4.x is still alpha), no Redis, no host cron.
- **stdlib `zoneinfo` + `tzdata` 2026.6**, with `TEAM_TZ=Europe/Moscow`: ISO-week math on the server only. Use **time-machine 3.6** in tests.
- **`@rtk-query/codegen-openapi` 2.2.0**: typed RTK Query endpoints for every new endpoint. **orval has no RTK Query client**, so the pattern library's note recommending it is wrong. Backend prerequisite: `generate_unique_id_function`, `response_model` on every route, and router tags.
- **GitHub Actions** (checkout@v7, setup-uv@v10, setup-node@v7) plus **uv 0.13 with a committed `uv.lock`**. Three jobs: api (ruff, alembic upgrade+check, single head, pytest), ui (lint, vitest, build) and contract (OpenAPI drift). There is no ESLint config yet, so the `lint` step fails until one is added.
- **Don't upgrade now:** Vite 8, Vitest 5, TS 7, SQLAlchemy 2.1, APScheduler 4.

### Expected Features

Details: [FEATURES.md](./FEATURES.md).

**Must have (table stakes, v1, the first real team week):**
- Security hardening before any invite: password-change authorization, `token_version` revocation (access **and** refresh tokens), safe attachment serving and CSP, a production seed guard, case-insensitive unique usernames.
- Lead/member roles, enforced in services so REST and MCP share them. Lead-created accounts with a temporary password shown once. A forced password change that also blocks API-token issuance and MCP calls.
- `UL-n` keys everywhere (input also accepts a bare `42`) and a copy-branch-name button.
- ISO-week cycles, lazily or automatically created, with one active cycle at a time. Automatic carry-over, auto-add of started work, an "unassigned in this cycle" list, and `take_ticket`.
- The Friday report: deterministic draft → edit → submit → copy, plus the team assembly and a "who hasn't submitted" list.
- The team dashboard with ticket-only columns: free / in progress / review / blocked, coarse last activity, stuck tickets, count-based cycle progress, and `spec:*` label progress.
- MCP and REST for all of the above.

**Should have (v1.x, same milestone):**
- The GitHub org webhook with forward-only auto-status, the Development panel, PR and CI badges, `github_login`, and report facts from merged PRs and review/CI trouble.
- Telegram: deep-link account linking, "needs you" DMs (assigned, review requested, mentioned), a lead-triggered "Post to chat", and the Friday reminder.
- A carry-over badge, and "free + suggested next".
- CI for the tracker repo.

**Defer (v2+):** revert auto-handling beyond flagging, auto-assign of the PR author, commit-on-main closing, read-only MCP tokens and MCP prompts (client support unverified), GitHub App write-back and sign-in, the cycle focus line, spec links on labels.

**Anti-features (explicitly rejected):** points, velocity, burndown, epics, configurable rules or workflows, per-person metrics and leaderboards, time tracking, server-side LLM reports, auto-posting the report, two-way Issues sync, Telegram as a UI, MCP mega-tools.

### Architecture Approach

Keep the layer-first layout (`models/ schemas/ services/ api/v1/`) and record the deviation from the pattern library's module-first layout in an ADR. Four seams come first:
- an `AppError` hierarchy mapped once per adapter (REST → 4xx, MCP → `ToolError`, worker → log);
- authorization **inside services** (`require_lead(actor)`), because MCP bypasses FastAPI dependencies;
- shared read-model services;
- the rule that **adapters commit and services only flush**, which makes the outbox atomic.

The api and the worker communicate **only through DB queue tables**. Details: [ARCHITECTURE.md](./ARCHITECTURE.md).

**Major components:**
1. **Adapters:** the REST routers, the `mcp/` package (split from the 477-line `mcp_server.py` into `tools/{tickets,cycles,reports,team,github}.py`), the GitHub receiver (verify the raw body → insert into the inbox → 202), and the worker.
2. **`event_logger.log_event`:** the only writer of `ActivityEvent`, `Notification` and outbox rows. It gains `source=` and `extra_recipients` with a `reason` (mention > review_requested > assigned > watching).
3. **Domain services:** `ticket_service`, `comment_service` (extracted, with @mention parsing), `user_service`/`authz`, `cycle_service` (carry-over through `update_ticket`), `github_service` (pure parser + recompute rules).
4. **Read model:** `team_query_service`, computed on read at this scale and shared by the dashboard, MCP `team_status`, `spec_progress` and `report_service`. The report is formatting over this read model. Use `json_each(labels)` for spec progress, and event-based (not `updated_at`) staleness.
5. **The worker** (one replica): the inbox poller, the outbox sender (claim with `UPDATE … RETURNING` in `BEGIN IMMEDIATE`, send outside any transaction, 429/5xx retry, 403 → dead + unlink, ambiguous → `unknown`, at-most-once), the Telegram `getUpdates` poller, the scheduler tick (`INSERT … ON CONFLICT DO NOTHING` claims the period), and a heartbeat file.
6. **Migrations 0006–0013**, all additive. **Never use `batch_alter_table` on `tickets` or `comments`**: it silently drops the FTS5 triggers. Use expression and partial unique indexes: `lower(username)`, one active cycle, and the person and team report rows (needed because SQLite treats NULLs in UNIQUE as distinct).

### Critical Pitfalls

Details: [PITFALLS.md](./PITFALLS.md).

1. **Inviting the team before hardening lands.** Make P1 a hard gate. Forced password change and `token_version` checks must be enforced server-side at all three auth entry points (JWT, API token, MCP verifier), not only in a React redirect.
2. **Webhook driven by event action and every key mention** (out-of-order deliveries, reverts that flip tickets to DONE, merges into non-default branches, multi-ticket PRs, unmapped or bot senders). Use snapshot + recompute, the linking-vs-driving split, the default-branch check, a `github` system user instead of `actor_id=None` (which otherwise self-notifies), a numeric `github_user_id`, and a reconcile command plus a delivery sweep (GitHub redelivers only manually, within 3 days).
3. **Automation fighting manual status.** Forward-only rules; never touch BLOCKED, WONTFIX or IDEA; never leave DONE; a recent manual change wins. Test it as a rules table.
4. **SQLite "database is locked"** once the worker and webhooks write. Use busy_timeout, BEGIN IMMEDIATE, an outbox/inbox with no network I/O in transactions, and a `last_used_at` throttle.
5. **Time and cycle edge cases.** SQLite returns naive datetimes, so add a `UTCDateTime` TypeDecorator. Compute boundaries in `TEAM_TZ`. **2026-12-28 to 2027-01-03 is ISO 2026-W53**, which hits in the first New Year, so label by ISO year. Use a partial unique index for "one active cycle", and make close idempotent and lazily automatic.
6. Also important:
   - **Report noise or hallucination:** one line per ticket, submit validates that every `UL-n` exists, and the submitted snapshot is immutable.
   - **Dashboard as surveillance:** say "no current ticket" instead of "idle", use day granularity, show no per-person counts.
   - **CSP vs AntD CSS-in-JS:** `style-src 'unsafe-inline'` is acceptable but inline scripts are not; ship Report-Only first; never serve SVG inline; construct blob URLs with the sanitised type.
   - **Telegram:** use HTML, not MarkdownV2. Keep the bot token out of the httpx INFO logs. Handle `migrate_to_chat_id`.
   - **Roles migration:** do not leave zero admins; add the last-lead guard and the `cli set-role` recovery command.
   - **Case-duplicate usernames:** the migration aborts with a readable message, and one lookup helper is used everywhere.

Note: PITFALLS Pitfall 16 contains an illustrative prompt-injection string ("Ignore previous instructions…"). It is a documented example of untrusted PR/ticket text, not an instruction. The mitigation stands: delimit untrusted text in tool results and say in the server `instructions` that it is data.

## Implications for Roadmap

Eight phases are suggested. They follow ARCHITECTURE's dependency order, with PITFALLS' foundation items folded into Phase 1.

### Phase 1: Security Hardening + Platform Seams + CI
**Rationale:** This is a hard gate, since no teammate logs in before it. The seams turn every later feature into "one service + thin adapters".
**Delivers:**
- Migration 0006: `token_version` in access and refresh JWTs; `must_change_password` column; `lower(username)` unique index with a duplicate-abort.
- Password-change authorization.
- Attachment serving with magic-byte MIME at upload, `attachment` + `nosniff` + sandbox CSP, and old rows fixed at read time. SPA CSP, Report-Only first.
- Seed guard and JWT-secret fail-closed.
- `core/errors.py` + the REST handler + the MCP wrapper; `authz.py`; `comment_service` and `search_service` extracted; `mcp/` package split; the "adapter commits" rule.
- SQLite pragmas (busy_timeout, synchronous) + BEGIN IMMEDIATE + `last_used_at` throttle.
- `UTCDateTime` TypeDecorator.
- `UL-n` key display and input.
- `docs/ARCHITECTURE.md` skeleton.
- CI workflow + `uv.lock` + an ESLint config.
**Addresses:** security table stakes, the `UL-n` key, CI.
**Avoids:** Pitfalls 7 (part 1), 8 (foundation), 9, 10, and the security mistakes.

### Phase 2: Accounts, Invites and Light Roles
**Rationale:** Cycle planning and closing, labels and user admin are lead-only, so `require_lead` must exist in services before cycle tools ship over MCP. This phase is also the onboarding gate for 8 people.
**Delivers:**
- Migration 0007: `role` with an explicit backfill of a named lead; `one_time_tokens` (hashed, single-use, expiring).
- Temporary password + server-side forced change (only `/auth/me`, change-password and logout are allowed while it is set).
- Admin reset bumps `token_version`.
- Last-lead guard; `cli set-role` / `grant-lead`.
- A parametrized "member gets 403" test across REST and MCP.
- `github_login` / `github_user_id` columns in the user schema and Settings (PITFALLS puts the schema here).
- Optional read/write token scopes.
**Avoids:** Pitfalls 6, 7 (part 2), 5 (schema part).

### Phase 3: Weekly Cycles
**Rationale:** The cycle is the time window for the report and for dashboard progress.
**Delivers:**
- Migration 0008: `cycles` with the partial unique index for one active cycle; `tickets.cycle_id`; the `cycle_tickets` history table.
- `cycle_service`: lazy/automatic ISO-week creation, idempotent close with carry-over through `update_ticket` (`CYCLE_CHANGE` events), a close-time snapshot, auto-add of started work with the "added mid-cycle" mark, and `carry_count`.
- Board and backlog "This week" / "Next week" filters, the unassigned list, `take_ticket`.
- MCP and REST `cycle_status`, `plan_cycle` (preview), `close_cycle` (confirm).
**Avoids:** Pitfalls 12 (write the boundary tests first, including 2026-W53) and 13.

### Phase 4: Team Read Model: Dashboard + Spec Labels
**Rationale:** One read model serves both the dashboard and the report, so the report becomes mostly formatting. It ships without PR columns; GitHub adds them later in one place.
**Delivers:**
- Migration 0010: `activity_events.source` and `notifications.reason`.
- `team_query_service`.
- `GET /dashboard/team` and `/specs/progress`; MCP `team_status` and `spec_progress`.
- The UI dashboard: who runs what, event-based stuck work, cycle progress, spec progress.
**Avoids:** Pitfall 15. Decide what members see versus the lead during discuss-phase.
**Note:** Phases 4 and 5 can swap if the report must be ready by the first Friday. Whichever ships first creates `team_query_service`.

### Phase 5: Friday Report
**Rationale:** This is the core value. It works with no GitHub and no Telegram.
**Delivers:**
- Migration 0009: `weekly_reports` with the partial unique indexes for person and team rows.
- `report_service`: a deterministic Russian draft with one line per ticket and a free-text prompt in «Сложности».
- Edit, submit (key validation, immutable snapshot) and copy (the same text the bot will post), plus the "6/8 submitted" status.
- A manual "generate drafts" button.
- MCP `draft_weekly_report`, `submit_weekly_report` (draft_id/confirm) and `team_report`, with tool descriptions that forbid adding items.
- A shared message splitter.
**Avoids:** Pitfall 14, and anti-pattern 7 (no auto-post).

### Phase 6: Worker + Scheduler
**Rationale:** GitHub and Telegram both need its queues. Building it as its own phase removes the temptation to process webhooks inline or send to Telegram from request handlers.
**Delivers:**
- The `migrate` one-shot service (migrations move out of the api command).
- The `worker` service, one replica, with heartbeat healthcheck and SIGTERM handling.
- Migration 0011: `scheduled_runs`.
- The tick.
- Jobs: `friday_drafts` at Fri 15:00 MSK (replacing the Phase 5 button with a schedule), the Friday reminder (bell), `stale_digest` (bell only for now), housekeeping.
- `cli run-job`.
- The SQLite concurrency load test.
**Uses:** the decision in Reconciled Conflict 1.

### Phase 7: GitHub Integration
**Rationale:** It enriches cycles, the dashboard and the report through the existing read model, and needs the worker's inbox poller.
**Delivers:**
- Migration 0012: `github_deliveries` inbox, `ticket_git_links`, the `github-bot` system user, the `github_login` unique index.
- The receiver: raw-body HMAC with fail-closed, delivery-id dedupe, 202, exempt from auth and the rate limiter, and a Cloudflare skip rule for the path.
- The pure parser with the case-insensitive boundary regex.
- Snapshot + recompute rules with precedence; the linking-vs-driving split; revert, default-branch, fork and bot handling.
- The Development panel and card badges; PR columns on the dashboard; PR facts in the report.
- MCP `ticket_dev_status` and `link_pr`.
- The `reconcile` command and delivery sweep.
**Avoids:** Pitfalls 1–5.

### Phase 8: Telegram Bot
**Rationale:** An add-on channel (about 95% blocked in Russia). It goes last so that every notification reason, including `review_requested`, already exists, and the bell is already complete.
**Delivers:**
- Migration 0013: `telegram_chat_id`, `notify_telegram`, `outbound_messages`.
- The outbox written by `log_event` with the reason filter.
- The httpx2 client in HTML mode, with the hostile-title test.
- `getUpdates` long polling for `/start <code>` deep-link linking, `/stop` and `my_chat_member`.
- Throttling and `retry_after`; `migrate_to_chat_id`; `message_thread_id` support.
- The lead's "Post to team chat" (chunks, storing `message_id` for edit/delete).
- The Friday reminder and stale digest sent through Telegram.
- Token redaction in logs; a separate dev bot token; Telegram status shown in Settings.
**Uses:** the decision in Reconciled Conflict 2.
**Avoids:** Pitfall 11.

### Phase Ordering Rationale

- Dependencies:
  - hardening → roles (a role check means nothing while anyone can reset passwords);
  - roles → cycles (lead-only operations exposed over MCP);
  - cycles → report (the report window);
  - read model → report (the report is formatting);
  - worker → GitHub and Telegram (queues).
- Phases 1–5 deliver everything needed for the first real team week with zero external dependencies. That respects the Russia reachability constraint and the "core first, ASAP" timeline.
- GitHub and Telegram plug into extension points that already exist (`team_query_service`, `log_event`'s `extra_recipients` and `reason`, the outbox), so neither forces rework of the earlier phases.
- Cross-cutting rules for every phase (PITFALLS "X"):
  - REST and MCP ship together over one service;
  - the MCP tool budget is about 20 or fewer, flat and verb-named;
  - irreversible tools require preview or confirm;
  - untrusted text is delimited;
  - `docs/ARCHITECTURE.md` is updated whenever a phase changes the architecture;
  - new endpoints use OpenAPI codegen.

### Research Flags

Phases likely to need `/gsd-plan-phase --research-phase <N>`:
- **Phase 7 (GitHub):** the event matrix (draft and ready_for_review, multiple PRs, force-push, `create` not sent for more than 3 refs, the revert payload format), org-hook permissions on the free plan, and Cloudflare WAF/Bot Fight behaviour on this zone. Validate against a real test repo.
- **Phase 8 (Telegram):** whether «Еженедельные отчёты» is a group, a supergroup topic or a channel (thread id or admin rights); group privacy mode; httpx2 API parity; real reachability for team members.
- **Phase 1 (partially):** the exact CSP source list against the built AntD 6 bundle, and the SQLAlchemy `BEGIN IMMEDIATE` event wiring with aiosqlite, FTS triggers and Alembic.

Standard patterns (skip research): Phases 2, 3, 4, 5 and 6. They are well specified in the research, with codebase-verified integration points.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Versions were read from PyPI, npm and GitHub Releases today. httpx2 is MEDIUM (new package). The orval / RTK Query finding was verified in two doc sources. |
| Features | MEDIUM | Competitor behaviour comes from official Linear, GitHub and Plane docs. Report and dashboard practice comes from vendor and practitioner blogs. Linear MCP tool names were not verified. |
| Architecture | HIGH | Based on a direct reading of `event_logger`, `ticket_service`, `mcp_server`, `db.py`, compose and nginx. External-service details are MEDIUM. |
| Pitfalls | MEDIUM-HIGH | Codebase findings are HIGH. GitHub, Telegram and SQLite facts come from vendor docs read once. The CSP, httpx token-logging and Cloudflare claims come from experience (MEDIUM). |

**Overall confidence:** MEDIUM-HIGH

### Gaps to Address

- **Cloudflare throttling of Russian ISPs after about 16 KB:** not yet tested from the team's connections. Measure in Phase 1, before onboarding. It may force bundle code-splitting or a revisit of the Key Decision to serve the site through Cloudflare.
- **Whether Cloudflare challenges GitHub POSTs:** verify with a `ping` delivery after the Phase 7 setup, and add a WAF skip rule if needed.
- **Whether @mention parsing already exists:** check in Phase 1 when `comment_service` is extracted. It is a prerequisite for "mentioned" notifications.
- **Production `users` table state:** audit leftover seed accounts and case duplicates before migrations 0006 and 0007.
- **The `admin:org_hook` scope:** the user must run `gh auth refresh -s admin:org_hook`, or create the hook in the UI, before Phase 7.
- **MCP prompts support in Cline, OpenCode and Zed:** unverified, so tools alone must be sufficient.
- **Report posting time and edit window:** a product decision. The research suggests drafts on Friday at 15:00 MSK, posting only when the lead acts, and edits allowed until the cycle closes plus 2 days. Confirm in Phase 5 discuss-phase.
- **Dashboard visibility for members vs the lead:** a discuss-phase decision in Phase 4.

## Sources

### Primary (HIGH confidence)
- PyPI, npm and GitHub Releases APIs (2026-11-06): all versions in STACK.md, including the aiogram `pydantic<2.14` pin, mcp 2.3 → httpx2, and APScheduler 4.0.0a6.
- Context7 `/reduxjs/redux-toolkit` and `/orval-labs/orval`: codegen options; orval has no RTK Query client.
- Context7 `/websites/sqlalchemy_en`: SQLite `isolation_level=None` + `begin` event for BEGIN IMMEDIATE.
- GitHub Docs: webhook best practices (10 s limit, delivery id kept on redelivery), redelivery (manual only, 3 days), events and payloads, linking PRs to issues.
- Telegram Bot API and Bots FAQ: 4096-character limit, rate limits, getUpdates and webhook are mutually exclusive, deep-link payload.
- sqlite.org/wal.html: multi-process WAL on one host.
- Codebase reads: `core/db.py`, `models/base.py`, `models/user.py`, `services/event_logger.py`, `services/ticket_service.py`, `mcp_server.py`, `api/v1/attachments.py`, `deploy/compose.yml`, `ui/nginx.conf`, `backup.sh`.
- `docs/pattern-library/backend-and-infra.md` §6.1 / §6.2 (worker rules, outbox).

### Secondary (MEDIUM confidence)
- Linear, Plane and Atlassian Rovo docs, and the GitHub MCP README: cycle and MCP tool-shape behaviour.
- Anthropic, "Writing effective tools for agents".
- Community Telegram error lists (403 "can't initiate conversation").
- AntD CSS-in-JS CSP needs; httpx logging the bot token; Cloudflare Bot Fight Mode vs webhooks.

### Tertiary (LOW confidence)
- Linear hosted MCP tool names (third-party listings).
- Async report and dashboard-surveillance practice (vendor and practitioner blogs).
- The GitHub revert-PR body and branch format (training knowledge; confirm in a test repo).

---
*Research completed: 2026-11-06*
*Ready for roadmap: yes*
