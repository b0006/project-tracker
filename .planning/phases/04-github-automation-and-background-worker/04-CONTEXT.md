# Phase 4: GitHub Automation and Background Worker - Context

**Gathered:** 2026-11-07 (YOLO mode — no interactive discuss-phase. The user asked for the full GSD cycle without stopping; the orchestrator picked the recommended option at every open question, grounded in `.planning/research/SUMMARY.md` (Reconciled Conflicts 1 and 3), the user's Phase 4 decisions relayed by the parent session, the Phase 1–3 artifacts and the codebase. Later gate decisions are appended under "Gate decisions log".)
**Status:** Ready for planning

<domain>
## Phase Boundary

Add one background `worker` container (same image, exactly one replica) and a one-shot `migrate` service so migrations run once before the api and the worker start (PLAT-06). The worker runs the scheduled jobs — the Friday 15:00 MSK draft generation plus a bell reminder (REP-05) — and drains the GitHub delivery inbox. A verified GitHub webhook receiver (HMAC over the raw body, fail-closed, dedupe by delivery id, 202 fast) feeds an order-independent snapshot + recompute engine that moves tickets from `UL-n` in branch names and PR titles (GH-01, GH-03, GH-04). Leads record each teammate's GitHub handle, optionally sending the org invite (GH-02); unmapped org accounts still move tickets, credited to a `github` system user, with a one-click mapping prompt (GH-07). Every ticket gets a Development panel, board cards get a PR badge (GH-05), the lead can resync one ticket or everything (GH-06), the team read model fills its PR slots, and the Friday draft gains GitHub facts (REP-06). A load test proves no "database is locked" under concurrent UI, MCP, webhook and worker writes (PLAT-05). This also completes the PR parts of DASH-01 and DASH-03.

Out of scope: Telegram (Phase 6; the reminder is bell-only here), GitHub App / "Sign in with GitHub", write-back to GitHub (comments, labels, status checks), auto-assigning the PR author, closing tickets from commits pushed straight to main, revert auto-handling beyond link + flag, per-person PR metrics, any GitHub configuration UI beyond handles and the mapping prompt (anti-Jira rule).

</domain>

<decisions>
## Implementation Decisions

### Worker and migrations (PLAT-06)
- **D-01:** New compose services from the api image: `migrate` (one-shot `alembic upgrade head`, `restart: "no"`) and `worker` (`python -m src.worker`, `restart: unless-stopped`, exactly one replica, no published ports). `api` and `worker` both `depends_on: migrate: condition: service_completed_successfully`; the api command drops its `alembic upgrade head` prefix and keeps `--workers 1`. No scheduler, no background task and no poller in the FastAPI lifespan; no APScheduler, no Redis, no host cron (pattern library §6.1).
- **D-02:** The worker is one asyncio loop with a tick (default 5 s, `WORKER_TICK_SECONDS`): (1) drain the `github_deliveries` inbox, (2) run due scheduled jobs, (3) write a heartbeat file (`WORKER_HEARTBEAT_PATH`, default `/data/worker.heartbeat`, mtime + JSON `{ts, pid, last_tick_ok}`). Compose healthcheck: the heartbeat is younger than 60 s. SIGTERM finishes the current unit of work and exits 0. Every unit of work is its own short `BEGIN IMMEDIATE` transaction; no network I/O inside a transaction. Errors in one unit are logged and recorded on that row, never crash the loop.
- **D-03:** The worker takes over the lazy cycle lifecycle as well: each tick (cheaply) calls `cycle_service.ensure_current` so the week closes on time even when nobody opens the app. The lazy call on requests stays (idempotent, ADR 0014 unchanged in meaning; ARCHITECTURE notes the worker now also drives it).

### Scheduled jobs (REP-05)
- **D-04:** Table `scheduled_runs(id, job TEXT, period_key TEXT, status TEXT 'running|done|failed', started_at, finished_at, error TEXT NULL, attempts INT)` with `UNIQUE(job, period_key)`. A job is claimed with `INSERT … ON CONFLICT DO NOTHING`; a claimed `failed` row may be retried up to 3 attempts. Idempotent catch-up: when the worker starts after the due time (deploy, crash) and the period's row does not exist yet, it runs the job once, as long as the cycle is still current or previous (no catch-up for older weeks).
- **D-05:** Job registry in code (no config surface): `friday_drafts`, period key = cycle key (`2026-W45`), due Friday 15:00 `TEAM_TZ` (Europe/Moscow). It calls `report_service.create_missing_drafts(db, SYSTEM, cycle)` (never overwrites) and then sends each roster member (active members, D-03 of Phase 3) a bell reminder. A lead is not reminded.
- **D-06:** The reminder is a `Notification` with a new `reason = 'report_reminder'` that links to `/report`, written through one new `notification_service.notify_user(...)` helper beside `log_event` (it is not a ticket event, so `log_event` stays ticket-only; the AST guard test from Phase 3 is extended to allow exactly this second writer). Notifications get a nullable `ticket_id`/`event_id` only if the current schema requires it — the planner confirms the schema and picks the least invasive shape (nullable FK via plain `op.add_column`-compatible change on `notifications`, which is not an FTS table). Bell copy: "Your weekly report draft is ready — review and submit it." Members who already submitted are skipped.
- **D-07:** `GET /system/jobs` (lead only) and MCP has no new tool for jobs; the lead's resync screen (D-26) shows the last run of each job and the worker heartbeat age ("Worker: last seen 4 s ago").

### Webhook receiver (GH-01)
- **D-08:** `POST /api/v1/github/webhook`, public (no auth dependency), exempt from the slowapi limiter, body capped at 5 MB (GitHub's own cap is 25 MB; PR payloads are far smaller — anything larger is 413). It verifies `X-Hub-Signature-256` with `hmac.compare_digest` over the **raw** body against `GITHUB_WEBHOOK_SECRET`; a missing secret in settings means every request is refused 503 `webhook_disabled` (fail-closed), a missing or wrong signature is 401 `invalid_signature`, and nothing is stored. The production guard refuses to start the api when `GITHUB_WEBHOOK_SECRET` is set but shorter than 32 chars.
- **D-09:** A verified request is inserted into `github_deliveries(id, delivery_id TEXT UNIQUE, event TEXT, action TEXT NULL, repo_full_name TEXT NULL, payload_json TEXT, received_at, status 'pending|done|failed|ignored', attempts INT, processed_at NULL, error NULL)` with `INSERT … ON CONFLICT(delivery_id) DO NOTHING` and answered **202** `{status: "queued" | "duplicate"}` within milliseconds. A redelivery of an already processed id is a no-op (`duplicate`). `ping` is answered 202 and stored as `ignored` (so the lead sees it in the GitHub panel). Payload storage keeps only events we handle; others are `ignored` without the payload body. Done rows older than 30 days are pruned by the worker.
- **D-10:** Parsing uses our own narrow Pydantic models (`extra="ignore"`), no githubkit. Handled events: `pull_request` (opened, edited, reopened, closed, ready_for_review, converted_to_draft, synchronize, review_requested, review_request_removed), `pull_request_review` (submitted, dismissed), `push` (branch created / updated / deleted via `created` / `deleted`), `create` / `delete` (ref_type branch), `check_suite` (completed), `status` (commit statuses), and `ping`. The research confirms the exact matrix (force-push, >3 refs, draft vs ready) against a real test repo before the plan locks it.

### Key matching (GH-03)
- **D-11:** Keys are matched case-insensitively with the same boundary rule as reports: `(?<![A-Za-z0-9])UL-(\d+)(?!\d)`. A key in the **branch name** (head ref) or **PR title** *drives* status. A key in the PR body or a commit message only *links*, unless it directly follows a closing keyword (`close[sd]?|fix(e[sd])?|resolve[sd]?`, optional colon, case-insensitive), in which case it drives too. Keys for tickets that do not exist are ignored silently.
- **D-12:** A PR is a revert when its head ref starts with `revert-` or its title starts with `Revert "`. A revert PR links (shown with a "Revert" tag in the Development panel) and logs one flag event, but never drives status.
- **D-13:** Only repos in the configured org (`GITHUB_ORG`, default `ulbi-project-group-12`) are processed; deliveries for other owners are `ignored`. PRs from forks (head repo ≠ base repo) and senders of type `Bot` only link.

### Snapshot + recompute (GH-03, GH-04)
- **D-14:** Table `ticket_git_links(id, ticket_id FK, repo_full_name, kind 'pr'|'branch', pr_number NULL, ref TEXT, title, url, state 'open'|'closed'|'merged', draft BOOL, base_ref NULL, default_branch, is_revert BOOL, drives BOOL, author_login, author_github_id NULL, head_sha NULL, review_state 'none'|'review_required'|'approved'|'changes_requested', ci_state 'none'|'pending'|'success'|'failure', gh_updated_at, merged_at NULL, created_at, updated_at)`, `UNIQUE(ticket_id, repo_full_name, kind, pr_number, ref)` (the planner may split PR and branch identity uniques). Upserts take the full snapshot from the payload and ignore a snapshot whose `gh_updated_at` is older than the stored one (out-of-order safe).
- **D-15:** After every upsert, `github_service.desired_status(current, links)` — a **pure** function over *all* of the ticket's links — computes the target, and `ticket_service.update_ticket` applies it (so `log_event`, history, cycle auto-add and notifications all happen as usual). Precedence over driving links only:
  1. any driving PR merged into its repo's default branch, and no other driving non-revert PR still open → **DONE**;
  2. else any driving open PR that is ready (not draft) → **IN_REVIEW**;
  3. else any driving open draft PR, or any driving branch that exists (pushed, not deleted), or a driving PR closed unmerged → **IN_PROGRESS**;
  4. else no change.
  A merge into a non-default branch counts as an open-ish ready PR (IN_REVIEW at most), never DONE.
- **D-16:** Guards (GH-04): the recompute never touches a ticket in BLOCKED, WONTFIX or IDEA; never moves a DONE ticket anywhere (DONE is never left automatically); never moves backwards except "closed unmerged → IN_PROGRESS" from IN_REVIEW; TODO/BACKLOG may jump straight to any forward target. The same recompute applied twice is a no-op (replay-safe). A recent manual change does not block automation (the precedence above is order-independent and forward-only), but a manual move to BLOCKED/WONTFIX does.
- **D-17:** Status changes made by automation are attributed to the mapped user (the PR author for PR state, the pusher for branch pushes) or, when unmapped, to the `github` system user; the event payload carries `source: "github"`, the PR or branch reference and the delivery id. Link-only changes (new link, review, CI) write a `GIT_LINK` activity event with `notify=False` except: review submitted with changes_requested and CI turning failure notify the ticket's assignees (reason `watching`).

### Identity (GH-02, GH-07)
- **D-18:** A `github` system user is created by migration 0012 (`username = 'github'`, `name = 'GitHub'`, role `member`, `is_active = 1`, an unusable password hash, `must_change_password = 0`, a new `is_system = 1` flag). It cannot log in (login refuses `is_system`), cannot hold API tokens, is excluded from the report roster, team status, the Users page list (shown as a read-only "System accounts" footnote only if trivially cheap), assignee pickers and mention autocomplete. `actor_id=None` is never used for GitHub work.
- **D-19:** `users.github_login TEXT NULL` (unique case-insensitively via a unique index on `lower(github_login)`) and `users.github_user_id INTEGER NULL UNIQUE`. The lead sets the login on create or edit (Users page, REST `PATCH /users/{id}`; MCP has no user-edit tool and gets none). The numeric id is bound on the first delivery where an actor's login matches (case-insensitive); from then on the numeric id wins (renames are safe, the login is refreshed). Changing a user's login clears the bound id.
- **D-20:** Optional org invite: when the lead saves a handle with "Send org invite" ticked, the api calls `POST /orgs/{GITHUB_ORG}/invitations {invitee_id}` (resolving the id with `GET /users/{login}`) using `GITHUB_TOKEN`, **outside** any DB transaction, and reports `invited | already_member | failed (reason)` inline. Without `GITHUB_TOKEN` the checkbox is hidden and the UI says "Org invites need a GitHub token on the server." The handle is saved even when the invite fails.
- **D-21:** Unmapped org accounts: every delivery's actor (PR author, pusher, reviewer) that has no mapped user is upserted into `github_unmapped_accounts(github_user_id UNIQUE, login, avatar_url, first_seen, last_seen, sample_ref, dismissed_at NULL)`; the ticket still moves, credited to `github`. The lead sees a prompt "Unmapped GitHub accounts" with each login and up to 3 suggested users (case-insensitive equality or prefix/substring match of login vs username and name tokens, then Levenshtein ≤ 2), one click "Map to <user>" (sets `github_login` and `github_user_id`, removes the row) or "Dismiss". Mapping does not rewrite past events.

### Recovery (GH-06)
- **D-22:** `github_service.reconcile(db, actor, scope)` with scope = one ticket or all open tickets with links (plus a lead-only REST `POST /github/resync {ticket?}` and a CLI `python -m src.cli github-reconcile [--ticket UL-n]`). With `GITHUB_TOKEN` it refetches each linked PR (`GET /repos/{o}/{r}/pulls/{n}`, reviews, combined status / check suites for the head sha) and branch existence, upserts the snapshots and recomputes; without a token it recomputes from the stored snapshots only and says so. Network calls happen outside transactions, one short transaction per ticket. The worker runs the same full reconcile nightly (job `github_reconcile`, period = date) when a token is present.
- **D-23:** Delivery sweep: with `GITHUB_TOKEN` and a configured `GITHUB_HOOK_ID` (+ `GITHUB_HOOK_SCOPE=repo:<owner/name>|org`), a worker job every 30 min lists the hook's deliveries of the last 3 days and requests redelivery of failed ones not already in `github_deliveries` (job `github_delivery_sweep`). Without both settings the job is skipped and the resync screen says "Missed deliveries are recovered only by resync."
- **D-24:** `GITHUB_TOKEN` is optional everywhere: the core (webhook → status) needs only the HMAC secret. Recommended token: a fine-grained PAT owned by the lead, resource owner = the org, read-only Contents/Metadata/Pull requests/Commit statuses (+ Checks if offered), Webhooks read/write for the sweep, Members read/write for invites. The orchestrator does **not** place the lead's personal `gh` token on the box; the user adds a fine-grained token later (documented in deploy/README.md).

### Development panel, badges, dashboard, report (GH-05, REP-06, DASH-01/03)
- **D-25:** `GET /tickets/{ref}/development` returns branches and PRs (repo, number, title, url, state, draft, review state, CI state, author with mapped user, revert flag, driving vs linked, updated). Ticket list/board responses gain a compact `pr` summary `{count, state: open|draft|merged|closed, review, ci}` (the most advanced driving PR) computed in one query per page. MCP gets exactly two new tools → **25 total**: `ticket_dev_status(ticket)` (read-only, the same data, untrusted text wrapped) and `link_pr(ticket, url, confirm=False)` (manual link of a PR URL in the org when a key is missing; preview by default; it stores a link-only snapshot via the token when available, else a minimal link from the URL; it never drives status on its own until a delivery or resync fills state). PR titles, bodies, branch names and logins are untrusted and wrapped with `untrusted()`.
- **D-26:** The read model fills `open_prs` per person (their open, non-draft and draft PRs, as author) and `prs_waiting_review` (open ready PRs with review_state `review_required`, oldest first), and My work `reviews` (open PRs where the caller is a requested reviewer — needs `requested_reviewers` logins stored on the PR link as a JSON list). No counts, no rankings (Phase 3 anti-surveillance rule).
- **D-27:** The Friday draft adds GitHub facts: «Что сделано» lines stay one per ticket but a merged PR is appended as `(PR #12)`; «Сложности» hints (never pre-filled text, D-04 of Phase 3) gain "PR #12 ждёт ревью 3 дня" and "PR #14: CI падает" for the member's own open PRs. Facts come from `team_query_service`/`ticket_git_links`, no GitHub calls at draft time.

### Load test (PLAT-05)
- **D-28:** `api/src/tests/load/` (marked `@pytest.mark.load`, excluded from the default run, runnable in CI as a separate step) starts the app on a file-backed SQLite with the production PRAGMAs, runs 5 concurrent MCP-equivalent writers (service calls via separate sessions), a 50-delivery webhook burst through the real receiver, the worker loop draining the inbox and a scheduled job, plus UI-style reads, for ~20 s; it fails on any `database is locked` / `OperationalError`. The plan may also run it once against a local container stack.

### MCP and docs
- **D-29:** MCP grows 23 → 25 (`ticket_dev_status`, `link_pr`); `test_mcp.py` locks 25 names; `_docs/MCP-SETUP.md` documents both (Russian), `link_pr` is a write tool and not auto-approved.
- **D-30:** Docs: `docs/ARCHITECTURE.md` (worker, migrate, inbox/scheduled tables, GitHub flow, deploy topology), new ADRs from 0016 (worker container + migrate one-shot; snapshot + recompute GitHub status; `github` system user + `is_system`), `deploy/README.md` (worker logs, heartbeat, webhook secret, hook setup, org-level hook switch via `gh auth refresh -s admin:org_hook`, the optional `GITHUB_TOKEN`), `CLAUDE.md` (MCP 25 tools, new invariants, next migration 0013), `CHANGELOG.md`.

### Migration
- **D-31:** One migration `0012_github_and_worker.py`: `scheduled_runs`, `github_deliveries`, `ticket_git_links`, `github_unmapped_accounts`, `users.github_login` + `users.github_user_id` + `users.is_system` (plain `op.add_column`, `users` is not an FTS table), the unique indexes, the `github` system user row, and the notification change from D-06 if needed. No batch mode on tickets or comments.

### Claude's Discretion
- Exact module names (`src/worker/`, `github_service`, `github_parser`, `scheduler`), schema field names, the PR summary shape on list rows, the plan split (suggested: worker + migrate + scheduler + Friday job first; then receiver + inbox + parser + recompute + identity; then Development panel, badges, dashboard/report facts, resync, MCP and the load test), how suggestions are scored.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` §Phase 4 — goal, 5 success criteria, research flag, notes (prerequisites, invariants)
- `.planning/REQUIREMENTS.md` — GH-01..07, REP-05, REP-06, PLAT-05, PLAT-06 (+ the DASH-01/03 PR parts)
- `.planning/research/SUMMARY.md` — Reconciled Conflict 1 (worker container) and 3 (GitHub status logic), Pitfalls 1/3/4/8, the Phase 6/7 notes from the original ordering
- `.planning/research/ARCHITECTURE.md`, `PITFALLS.md`, `STACK.md` — worker loop, inbox/outbox, receiver details
- `.planning/phases/03-friday-report-and-team-dashboard/03-CONTEXT.md` — report draft rules (D-04, D-05), read model slots (D-14, D-15, D-18), reasons (D-21)
- `docs/ARCHITECTURE.md`, `docs/adr/` (0001–0015), `docs/pattern-library/backend-and-infra.md` §6.1/§6.2 — the next ADR is 0016
- `CLAUDE.md` — hard invariants (no batch_alter_table on tickets/comments; next migration 0012; codegen after route changes; adapters commit; services own authz)
- `api/src/services/event_logger.py`, `ticket_service.py`, `report_service.py`, `team_query_service.py`, `cycle_service.py`, `user_service.py`, `authz.py`
- `api/src/mcp_server/` — tools, serializers (`untrusted()`), adapter; `api/src/tests/test_mcp.py`, `test_mcp_setup_doc.py`
- `deploy/compose.yml`, `deploy/scripts/deploy.sh`, `deploy/scripts/remote-install.sh`, `deploy/README.md`, `ui/nginx.conf`
- `_docs/MCP-SETUP.md`, `_docs/MIGRATIONS.md`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `log_event(..., notify, extra_recipients)` and `notifications.reason`; `report_service.create_missing_drafts` (already designed for the Phase 4 job as SYSTEM); `team_query_service` with `open_prs`, `prs_waiting_review`, `reviews` slots in `schemas/team.py`.
- `ticket_service.update_ticket` (status changes, cycle auto-add into IN_PROGRESS); `core/report_format` key regex; `core/ticket_keys.parse_ticket_ref/format_ticket_key`; `mcp_server/serializers.untrusted`.
- `core/db.py` BEGIN IMMEDIATE + busy_timeout; `api/v1/csp_report.py` as the pattern for a public, unauthenticated, rate-limit-exempt route.
- UI: `widgets/TeamView` PR slots, `entities/Team`, ticket page sidebar slots (`TicketSidebar`), `widgets/KanbanBoard` cards, `pages/UsersPage` + `features/UserForm`.

### Integration Points
- `api/src/api/v1/__init__.py` router registration; `api/src/main.py` (limiter exemption, error handler); `api/src/core/config.py` (new settings + production guard).
- Contract: `api/openapi.json` + `ui/src/shared/api/generated/` regenerated after route changes; codegen filter + `rtkApi.tagTypes` gain new tags.
- `test_forced_change.py` / `test_authz_matrix.py` route matrices must include every new route (the webhook route is public and listed with the other public routes).
- Deploy: `deploy/compose.yml` (api command, new services), `remote-install.sh` (env keys), CI api job (load-test step).

</code_context>

<specifics>
## Specific Ideas

- The org is `ulbi-project-group-12` on the **free** plan; today only `project-tracker` (private, default branch `main`) exists and it has no hooks. The current `gh` token lacks `admin:org_hook`, so live verification uses a **repo-level** hook on a throwaway private sandbox repo (`ulbi-project-group-12/tracker-webhook-sandbox`); the code is hook-scope-agnostic (org and repo hooks send the same payloads).
- The webhook URL is `https://ulbi.soadap.com/api/v1/github/webhook` (Cloudflare → Caddy → nginx `/api` → api). A `ping` must show 202 from GitHub's side; if Cloudflare challenges it, add a narrowly scoped WAF skip rule for that path only.
- Branch format already copied from tickets: `feat/UL-42-<slug>` / `fix/UL-42-<slug>`.

</specifics>

<deferred>
## Deferred Ideas

- GitHub App (installation tokens, check-run write-back), Sign in with GitHub, auto-assign PR author, commit-on-main closing, revert auto-reopen, Telegram reminder (Phase 6), per-person PR stats (rejected: anti-surveillance), org-level hook (needs `admin:org_hook`; documented switch).

</deferred>

## Gate decisions log

- 2026-11-07 — discuss-phase skipped (YOLO); decisions D-01..D-31 chosen by the orchestrator from the user's relayed Phase 4 decisions (separate worker + migrate one-shot, DB-backed inbox keyed by X-GitHub-Delivery, `scheduled_runs` UNIQUE(job, period_key), heartbeat file; HMAC fail-closed receiver with 202 and dedupe; snapshot + recompute pure function; branch/title drive, body/commit link unless closing keyword; draft → IN_PROGRESS, ready → IN_REVIEW, merged into default → DONE only with no other open closing PR, closed unmerged → IN_PROGRESS; never touch BLOCKED/WONTFIX/IDEA, never leave DONE; reverts link + flag; `github` system user; `github_login` + numeric `github_user_id`; optional org invite; unmapped prompt with suggestions; reconcile + delivery sweep; GitHub facts in the draft; Friday 15:00 MSK drafts + bell reminder; MCP `ticket_dev_status` + `link_pr` → 25) plus recommended defaults for the open points: `GITHUB_TOKEN` optional and not provisioned from the lead's personal `gh` token (least privilege; the user adds a fine-grained PAT later), the worker also drives the cycle lifecycle, a nightly reconcile and a 30-minute delivery sweep only when a token is configured, reminders skip members who already submitted, the load test lives in the repo as a marked pytest suite.

---

*Phase: 04-github-automation-and-background-worker*
*Context gathered: 2026-11-07*
- 2026-11-07 — ui-phase: UI-SPEC approved on the second checker pass. Pass 1 BLOCKED on copy (generic Cancel/Save in the GitHub handle modal); the orchestrator fixed it inline (**Close without saving** / **Save GitHub handle**, post-invite footer **Close**, **Dismiss account**) instead of a researcher re-run (2-line copy change), and pass 2 approved with one FLAG (a leftover "Done" at line 394, fixed by the orchestrator). Researcher picks U1–U34 accepted as-is, notably: U2 Development panel = second card in the ticket page main column; U6 per-ticket Resync (lead, no confirm) and **Resync all tickets** on the new lead-only `/github` page behind a non-destructive confirm; U12 no GitHub avatars (CSP `img-src 'self' blob:`), initials only; U15 handle edited through a new "GitHub handle" item in the Users row menu (modal, no general edit-user modal); U20 the unmapped prompt is a card above the Users table shown only with rows; U21 up to 3 **Map to {Name}** buttons + a "Someone else…" select + **Dismiss account**; U23/U24 `/github` shows state only (worker line, webhook/token/sweep, jobs, recent deliveries ≤ 20) and is the only polling page (15 s while open); U30 **Resync all tickets** is the only new primary. UI Considerations: 44 covered, 7 backstop, 3 unresolved (planner treats as assumptions: recent deliveries ≤ 20, unmapped list short, Resync all finishes under nginx's 60 s proxy timeout — U32; if not, run it as a worker job).
- 2026-11-08 — research: accepted all researcher recommendations (04-RESEARCH.md, Open Questions 1–8 RESOLVED). **Amends D-06:** `notifications` is rebuilt (batch mode is allowed — it is not tickets/comments, has no FTS triggers and nothing references it) so `event_id` is nullable, plus a `link` column and a CHECK that a NULL event means `report_reminder`; `NotificationResponse.event` becomes optional. **Amends D-10:** `create`/`delete` are processed as idempotent duplicates of `push`; `check_run`, `workflow_*` and `label` are stored `ignored`. **Amends D-14:** link identity uses partial unique indexes per kind (PR: repo+number; branch: repo+ref) and ON CONFLICT upserts. **Amends D-16:** IN_REVIEW → IN_PROGRESS happens only in the unit that saw the PR go open → closed-unmerged (`closed_unmerged_now`), never from later CI/review deliveries. Also: HMAC over raw bytes (compact JSON re-signing proven 15/15 on real deliveries); revert detection precedes key matching for PRs and `revert-` branches; CI matched by head_sha too; empty combined status (`total_count: 0`) = none; commit keys on the default branch ignored (squash commits repeat the title); delivery hook ids exposed as strings (int64 > 2^53); the `github` user excluded from 8 code paths and refused by lead admin routes/CLI with `system_user`; the worker opens one fresh session per unit of work; `update_ticket` gains `event_extra` (`source: "github"`); network code lives in `src/worker/runners.py` (adapters committing per ticket), services stay offline; Resync all is synchronous with 4 concurrent fetches and a ~40 s budget returning `incomplete: true`; handle + invite go through `POST /users` / `PATCH /users/{id}` (lead-only fields, additive `invite` result); httpx moves from the dev extra to main dependencies (already locked). Live verification: the research hook (id 708789661, throwaway secret) is deleted and a fresh hook is created with the real secret, and old sandbox `UL-*` branches are deleted first, so stale sandbox history never moves real tickets; one dedicated smoke-test ticket is used.
- 2026-11-08 — plan-phase pre-planning: pattern map (04-PATTERNS.md, ~60 files, 52 analogs; no analog for the worker loop, scheduler claim, GitHub HTTP client, HMAC check and load test → RESEARCH patterns); spec-less edge probe resolved by the orchestrator (`04-EDGE-COVERAGE.md`: 17 applicable, 10 resolved explicit, 7 unclassified adopted as flagged assumptions with manual notes). Planner runs with reversibility gates OFF (unattended YOLO; one-way doors are still rated and recorded in the plans, no checkpoint stops the run).
