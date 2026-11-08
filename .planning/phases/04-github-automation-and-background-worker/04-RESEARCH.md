# Phase 4: GitHub Automation and Background Worker - Research

**Researched:** 2026-11-07 (live GitHub/Cloudflare evidence from the orchestrator's sandbox run, 2026-11-08 UTC)
**Domain:** GitHub webhooks (HMAC receiver, DB inbox, snapshot + recompute), a single SQLite-sharing background worker, scheduled jobs, compose one-shot migrations, SQLite write concurrency
**Confidence:** HIGH for the event matrix, payload shapes, HMAC scheme, Cloudflare path and the codebase seams (observed or read this session); MEDIUM for GitHub permission tables and compose behaviour (official docs); LOW items are listed in the Assumptions Log.

<user_constraints>
## User Constraints (from CONTEXT.md)

Copied verbatim from `04-CONTEXT.md`.

### Phase Boundary (verbatim `<domain>`)

## Phase Boundary

Add one background `worker` container (same image, exactly one replica) and a one-shot `migrate` service so migrations run once before the api and the worker start (PLAT-06). The worker runs the scheduled jobs — the Friday 15:00 MSK draft generation plus a bell reminder (REP-05) — and drains the GitHub delivery inbox. A verified GitHub webhook receiver (HMAC over the raw body, fail-closed, dedupe by delivery id, 202 fast) feeds an order-independent snapshot + recompute engine that moves tickets from `UL-n` in branch names and PR titles (GH-01, GH-03, GH-04). Leads record each teammate's GitHub handle, optionally sending the org invite (GH-02); unmapped org accounts still move tickets, credited to a `github` system user, with a one-click mapping prompt (GH-07). Every ticket gets a Development panel, board cards get a PR badge (GH-05), the lead can resync one ticket or everything (GH-06), the team read model fills its PR slots, and the Friday draft gains GitHub facts (REP-06). A load test proves no "database is locked" under concurrent UI, MCP, webhook and worker writes (PLAT-05). This also completes the PR parts of DASH-01 and DASH-03.

Out of scope: Telegram (Phase 6; the reminder is bell-only here), GitHub App / "Sign in with GitHub", write-back to GitHub (comments, labels, status checks), auto-assigning the PR author, closing tickets from commits pushed straight to main, revert auto-handling beyond link + flag, per-person PR metrics, any GitHub configuration UI beyond handles and the mapping prompt (anti-Jira rule).

### Locked Decisions (verbatim `<decisions>`)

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

### Claude's Discretion (verbatim)

- Exact module names (`src/worker/`, `github_service`, `github_parser`, `scheduler`), schema field names, the PR summary shape on list rows, the plan split (suggested: worker + migrate + scheduler + Friday job first; then receiver + inbox + parser + recompute + identity; then Development panel, badges, dashboard/report facts, resync, MCP and the load test), how suggestions are scored.

### Deferred Ideas (OUT OF SCOPE, verbatim `<deferred>`)

## Deferred Ideas

- GitHub App (installation tokens, check-run write-back), Sign in with GitHub, auto-assign PR author, commit-on-main closing, revert auto-reopen, Telegram reminder (Phase 6), per-person PR stats (rejected: anti-surveillance), org-level hook (needs `admin:org_hook`; documented switch).

### Gate decisions log (verbatim)

## Gate decisions log

- 2026-11-07 — discuss-phase skipped (YOLO); decisions D-01..D-31 chosen by the orchestrator from the user's relayed Phase 4 decisions (separate worker + migrate one-shot, DB-backed inbox keyed by X-GitHub-Delivery, `scheduled_runs` UNIQUE(job, period_key), heartbeat file; HMAC fail-closed receiver with 202 and dedupe; snapshot + recompute pure function; branch/title drive, body/commit link unless closing keyword; draft → IN_PROGRESS, ready → IN_REVIEW, merged into default → DONE only with no other open closing PR, closed unmerged → IN_PROGRESS; never touch BLOCKED/WONTFIX/IDEA, never leave DONE; reverts link + flag; `github` system user; `github_login` + numeric `github_user_id`; optional org invite; unmapped prompt with suggestions; reconcile + delivery sweep; GitHub facts in the draft; Friday 15:00 MSK drafts + bell reminder; MCP `ticket_dev_status` + `link_pr` → 25) plus recommended defaults for the open points: `GITHUB_TOKEN` optional and not provisioned from the lead's personal `gh` token (least privilege; the user adds a fine-grained PAT later), the worker also drives the cycle lifecycle, a nightly reconcile and a 30-minute delivery sweep only when a token is configured, reminders skip members who already submitted, the load test lives in the repo as a marked pytest suite.

---

*Phase: 04-github-automation-and-background-worker*
*Context gathered: 2026-11-07*
- 2026-11-07 — ui-phase: UI-SPEC approved on the second checker pass. Pass 1 BLOCKED on copy (generic Cancel/Save in the GitHub handle modal); the orchestrator fixed it inline (**Close without saving** / **Save GitHub handle**, post-invite footer **Close**, **Dismiss account**) instead of a researcher re-run (2-line copy change), and pass 2 approved with one FLAG (a leftover "Done" at line 394, fixed by the orchestrator). Researcher picks U1–U34 accepted as-is, notably: U2 Development panel = second card in the ticket page main column; U6 per-ticket Resync (lead, no confirm) and **Resync all tickets** on the new lead-only `/github` page behind a non-destructive confirm; U12 no GitHub avatars (CSP `img-src 'self' blob:`), initials only; U15 handle edited through a new "GitHub handle" item in the Users row menu (modal, no general edit-user modal); U20 the unmapped prompt is a card above the Users table shown only with rows; U21 up to 3 **Map to {Name}** buttons + a "Someone else…" select + **Dismiss account**; U23/U24 `/github` shows state only (worker line, webhook/token/sweep, jobs, recent deliveries ≤ 20) and is the only polling page (15 s while open); U30 **Resync all tickets** is the only new primary. UI Considerations: 44 covered, 7 backstop, 3 unresolved (planner treats as assumptions: recent deliveries ≤ 20, unmapped list short, Resync all finishes under nginx's 60 s proxy timeout — U32; if not, run it as a worker job).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| GH-01 | Receive org webhooks; HMAC over the raw body; each delivery processed once however often redelivered | §Receiver pattern (raw body, `sha256=` HMAC proven against 15/15 real deliveries), §Inbox (ON CONFLICT on `delivery_id` = `X-GitHub-Delivery`, same on redelivery), Pitfalls 1–4, Security domain |
| GH-02 | Lead records a GitHub handle; mapping by numeric id; optional org invite | §Identity (bind `github_user_id` on first matching delivery; `sender.id`, `pull_request.user.id`, `review.user.id` all present in real payloads), §GitHub client (invite flow: `GET /users/{login}` → `GET /orgs/{org}/members/{login}` → `POST /orgs/{org}/invitations`), fine-grained PAT table |
| GH-07 | Unmapped org accounts still move tickets (credited to `github`); lead one-click mapping with suggestions | §System user inventory (every query that must exclude `is_system`), §Identity, suggestion scoring |
| GH-03 | Status from `UL-n` in branch/PR title; body/commit keys link unless after a closing keyword | §Event matrix, §Key matching (reuse `report_format.TICKET_KEY_IN_TEXT`), revert detection first (real revert head ref contains the original key), `desired_status` pure function + table |
| GH-04 | Never touch BLOCKED/WONTFIX; never reopen DONE; DONE waits for all closing PRs; reverts link + flag | `desired_status` guards, transition-gated backward move (Pitfall 6), revert detection, multi-PR rows in the test table |
| GH-05 | Development panel; PR badge on cards | `ticket_git_links` read model, one batched summary query inside `tickets_to_responses` (the one REST ticket mapper) |
| GH-06 | Lead resync for one ticket or all; missed deliveries recovered | §Reconcile runner (REST shapes verified on the sandbox), §Delivery sweep (deliveries API shape verified), open-PR listing per known repo, 60 s nginx budget |
| REP-05 | Friday 15:00 MSK drafts + bell reminder | §Scheduler (`scheduled_runs` claim), notifications schema finding (event_id is NOT NULL today → rebuild `notifications`), `create_missing_drafts` reuse |
| REP-06 | Draft includes merged PRs and PRs stuck in review / failing CI | §Report facts (draft_line suffix, hint rows, Russian plural rule) |
| PLAT-05 | No "database is locked" under UI + MCP + webhook + worker | §Load test shape with two deterministic negative controls, §SQLite rules (BEGIN IMMEDIATE already global, new session per unit, no network in txn) |
| PLAT-06 | One worker container; migrations in a one-shot step before api and worker | §Compose (migrate one-shot, `service_completed_successfully`, exec-form worker command for SIGTERM, heartbeat healthcheck), §remote-install changes, ADR 0006 superseded |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Root `CLAUDE.md` wins over `.claude/CLAUDE.md` (GSD-generated, stale). Directives the plan must honour:

- Every ticket change goes through `ticket_service` / `log_event`, from REST, MCP **and webhooks**. Never construct `ActivityEvent` / `Notification` rows by hand; `test_layering.py::test_only_log_event_writes_events_and_notifications` enforces it by AST (D-06 extends it to exactly one more writer, `notification_service.notify_user`). [VERIFIED: api/src/tests/test_layering.py:96-110]
- Adapters commit, services only flush (`test_services_never_end_the_transaction` walks every file in `src/services/` for `.commit()`/`.rollback()` calls). The worker, reconcile runner and CLI are adapters. [VERIFIED: api/src/tests/test_layering.py:32-44]
- Authorization lives in services (`require_lead` before existence); MCP bypasses FastAPI deps. New routes use `get_current_user`.
- SQLite transactions are BEGIN IMMEDIATE and short; end the transaction before streaming; **no network I/O inside a transaction** (D-02).
- Every handler/tool that calls `ensure_current` commits, GETs included (ticket reads run it).
- Migrations deploy-safe and data-preserving; **never batch mode on `tickets` or `comments`**; next revision `0012_<slug>.py`; a FK column on an FTS table needs raw `ALTER TABLE … ADD COLUMN … REFERENCES`.
- Contract: after any route/schema change export OpenAPI + run codegen, commit both; never hand-edit `ui/src/shared/api/generated/`.
- No secrets in the repo or docs: name env keys only.
- iCloud: never touch the `.venv` / `node_modules` symlinks.
- Supply chain: no tool release younger than ~14 days, exact pins; `uv.lock` `exclude-newer = "2026-10-23T00:00:00Z"`. [VERIFIED: api/pyproject.toml]
- FSD import direction in `ui/src`; slices through `index.ts`.
- MCP: flat verb-named tools, `_actor(db)` first, user text wrapped by `untrusted()`, preview by default with `apply`/`confirm`; `test_mcp.py` locks names; `_docs/MCP-SETUP.md` must list every tool and never auto-approve a write tool.
- Deploy only when asked; one edge site file; never touch the edge or other projects.
- Ruff 0.17.2 lint + format, line length 100.

## Summary

The phase is mostly plumbing around three already-correct seams in this codebase: (1) `core/db.py` already makes **every** transaction `BEGIN IMMEDIATE` with `busy_timeout=5000` and WAL [VERIFIED: api/src/core/db.py:46-61], so a second process (the worker) on the same file serialises cleanly as long as each unit of work is one short transaction with no network I/O inside it; (2) `ticket_service.update_ticket` is the single status mutator and already does `log_event`, history, notifications and the cycle auto-add on IN_PROGRESS [VERIFIED: api/src/services/ticket_service.py:204-325], so the webhook path only needs a way to add `source: "github"` facts to the STATUS_CHANGE payload; (3) `report_service.create_missing_drafts(actor=SYSTEM)` was built for the Friday job [VERIFIED: api/src/services/report_service.py:678-705].

Live evidence settles the research flags. GitHub signs the **compact JSON bytes** (`separators=(",", ":")`, non-ASCII kept) with `sha256=` + hex HMAC-SHA256; re-serialising with Python's default separators does **not** verify (15/15 real deliveries matched only the compact form, this session). Branch signals come from `push` (`created`/`deleted`), which arrived once per branch for a 4-branch push; the "more than three" limit applies to **tags** only (`create`: "This event will not occur when more than three tags are created at once."; `push`: "Events will not be created if more than 5000 branches are pushed at once.") [CITED: docs.github.com/en/webhooks/webhook-events-and-payloads]. The GitHub revert flow produces head ref `revert-1-feat/UL-1-first-branch` (contains the original key) and title `Revert "UL-1 UL-8 First change"`, so revert detection must run before key matching. CI for a PR merged into `develop` arrived after the merge with `pull_requests: []`, so CI must also match by `head_sha`. GitHub's POSTs reached the api through Cloudflare (Free plan, Bot Fight Mode off), Caddy and nginx unchallenged: the recorded response carried `Server: cloudflare`, `Via: 1.1 Caddy`, nginx's security headers and our api's 22-byte JSON 404.

Two codebase facts change the plan's shape. First, **`notifications.event_id` is NOT NULL and `activity_events.ticket_id` is NOT NULL** [VERIFIED: api/src/models/notification.py:18-20, api/src/models/event.py:15-17], and the inbox handler silently drops a notification whose event is missing [VERIFIED: api/src/api/v1/notifications.py:55-57], so the ticket-less `report_reminder` (D-06) needs a table rebuild of `notifications` (allowed: it is not an FTS table) plus an optional `event` in the response schema. Second, the `github` system user must be excluded from **eight** existing queries (users list, assignee validation, MCP whoami/teammates, MCP username resolution, mentions, team status roster, report roster, CLI recovery commands), otherwise it shows up as a teammate and is counted as "expected" in the Friday report.

**Primary recommendation:** build the worker as a thin adapter package `src/worker/` (loop, scheduler, inbox drain, heartbeat, runners) over flush-only services (`github_service`, `github_parser` pure, `notification_service`), one fresh `SessionLocal()` per unit of work, network calls only in runners between transactions, and prove it with a file-backed load test that includes two deterministic negative controls (deferred transactions; a transaction held across a fake network call) so the test demonstrably detects "database is locked".

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Webhook verification + inbox insert | API (REST adapter `api/v1/github_webhook.py`) | Database (`github_deliveries`) | Must answer 2xx inside GitHub's 10 s; verify raw bytes before any parse or DB work |
| Delivery parsing (keys, revert, fork/bot) | API services (pure `core/github_parser.py` or `services/github_parser.py`) | — | Pure, table-testable, no I/O |
| Snapshot upsert + recompute + status apply | API services (`github_service`, flush-only) | Database | Same rules for webhook, reconcile and `link_pr`; reuses `ticket_service.update_ticket` |
| Draining the inbox, scheduled jobs, heartbeat, cycle close | Worker container (`src/worker/`, adapter that commits) | Database | Pattern library §6.1: never in the FastAPI lifespan |
| GitHub REST calls (reconcile, sweep, invite, `link_pr`) | Runners in adapters (worker/REST/CLI/MCP) via `integrations/github_client.py` | — | Network outside transactions; services stay flush-only and offline |
| Identity mapping / unmapped prompt | API services (`github_service` / `user_service`) | Browser (Users page card) | Lead-only checks live in services |
| Development panel, PR badges, team PR slots | API read model (`team_query_service`, ticket mapper) | Browser (FSD `entities/GitHub`) | One read model for REST + MCP (DASH-06) |
| Friday draft GitHub facts | API services (`report_service.build_draft`) | — | Deterministic, from stored snapshots; no GitHub calls at draft time (D-27) |
| Migrations | One-shot `migrate` container | — | Runs once before api and worker (PLAT-06) |
| Edge / WAF | CDN (Cloudflare) | Caddy, nginx | Verified no challenge today; keep Bot Fight Mode off |

## Live GitHub Evidence (research flags)

Source: orchestrator sandbox run on `ulbi-project-group-12/tracker-webhook-sandbox`, repo hook 708789661, events `*`, deliveries pulled with `gh api` (scratchpad `gh/matrix.txt`, `gh/deliveries/*.json`, `gh/fixtures/*.json`); re-read and cross-checked this session. All rows `[VERIFIED: sandbox deliveries]` unless tagged.

### Event matrix (what actually arrives)

| Scenario | Deliveries observed (in arrival order) | Consequence for the parser |
|---|---|---|
| Push one new branch `feat/UL-1-first-branch` | `push` (created=true, commits=1) then `create` (ref_type branch) | `push.created` is the primary branch-exists signal; `create` is a redundant duplicate (process idempotently) |
| Push 4 new branches in one push | 4 × `create` + 4 × `push` (created=true, commits=0, all same `after` sha) | No ">3 refs" loss for branches; commits=0 is normal for a branch created at an existing sha |
| Open draft PR (title `UL-1 First change`, body `closes UL-6, see UL-7`) | `pull_request opened` draft=true, `requested_reviewers: []` | Drive: UL-1 (branch + title) and UL-6 (closing keyword); link: UL-7 |
| Ready for review | `pull_request ready_for_review` draft=false | IN_REVIEW |
| Convert to draft | `pull_request converted_to_draft` draft=true | Desired IN_PROGRESS, but backward from IN_REVIEW is not "closed unmerged" → no change (D-16) |
| Force-push amended commit | `push` forced=true (before≠after) then `pull_request synchronize` (new `head.sha`) | Update `head_sha`; reset per-sha CI facts |
| Edit title `UL-1 UL-8 …` | `pull_request edited`, `changes.title.from` present | Recompute key set on every PR snapshot; add UL-8 link |
| Self review (comment) | `pull_request_review submitted` state `commented` | `commented` does not change review state |
| Squash merge + delete branch | `push` to `main` (commits=1), `pull_request closed` merged=true merged_at set, `delete` + `push deleted=true` | DONE from the PR snapshot only; ignore commit keys on the default branch (the squash commit repeats the PR title) |
| GraphQL `revertPullRequest` | `create` + `push` for `revert-1-feat/UL-1-first-branch`, `pull_request opened` title `Revert "UL-1 UL-8 First change"`, body `Reverts ulbi-project-group-12/tracker-webhook-sandbox#1` | Revert detection **before** key matching, for the branch push too (`revert-` prefix) |
| PR with key only in a lower-case title (`Fix thing for ul-9`), branch `chore/failci-thing`, failing CI | `pull_request opened`; `check_suite completed` conclusion=failure, `pull_requests: [3]` | Case-insensitive match drives UL-9; CI failure notifies assignees (D-17) |
| Close unmerged | `pull_request closed` merged=false | Backward IN_REVIEW → IN_PROGRESS only on this transition |
| Delete branch | `push deleted=true` + `delete` | Branch link exists=false |
| PR into non-default `develop`, merged | `pull_request closed` merged=true base=develop; `check_suite completed` **after** the merge with `pull_requests: []`, head_sha = PR head | Never DONE (IN_REVIEW at most); match CI by `head_sha` too |
| Reopen closed PR | `pull_request reopened`; new suite on the same sha | Forward again; take the latest suite per app |
| Noise with events `*` | `workflow_run`, `workflow_job`, `check_run`, `label` | Store as `ignored` without payload; recommend configuring the production hook with only the handled events |

Requested reviewers, `approved` and `changes_requested` could not be produced (the org has one member), so the plan needs **synthetic** fixtures for `pull_request review_requested` (non-empty `requested_reviewers`), `pull_request_review submitted` with `approved` and `changes_requested`, `pull_request_review dismissed`, `status`, a fork PR (`head.repo.full_name` ≠ `base.repo.full_name`), a `Bot` sender and a non-org owner, modelled on the real fixtures' shapes. [ASSUMED: lowercase webhook review states `approved | changes_requested | commented | dismissed`; REST returns UPPERCASE, VERIFIED below]

### Payload fields the parser needs (all present in the real payloads)

- `pull_request`: `number`, `state`, `draft`, `merged`, `merged_at`, `updated_at` (1-second granularity, e.g. `2026-11-08T00:19:22Z`), `title`, `body`, `html_url`, `head.ref`, `head.sha`, `head.repo.full_name`, `base.ref`, `base.repo.full_name`, `user.{login,id,type}`, `requested_reviewers`; plus `repository.{full_name,default_branch,owner.login,owner.type}`, `sender.{login,id,type}`, `organization.login`; `installation` is null (plain hook).
- `push`: `ref` (`refs/heads/…`), `before`, `after`, `created`, `deleted`, `forced`, `pusher {name, email}` (**no numeric id**; use `sender` for identity), `commits[] {id, distinct, message}` (max 2048 [CITED: webhook-events-and-payloads]), `repository.default_branch`.
- `create` / `delete`: `ref` (bare branch name), `ref_type`, `master_branch` (create only), `pusher_type`, `sender`.
- `check_suite`: `check_suite.{status, conclusion, head_sha, head_branch, pull_requests[].number, app.slug, updated_at, id}`.
- `pull_request_review`: `review.{state, user.{login,id}, submitted_at, commit_id}` + embedded `pull_request` (its `updated_at` can be older than the stored snapshot: 00:19:50 inside a review submitted at 00:19:53).
- `ping`: `hook_id`, `hook.type` (`Repository`), `hook.events`, `hook.config.content_type: "json"`.
- Headers on every delivery: `X-Github-Delivery` (guid), `X-Github-Event`, `X-Github-Hook-Id`, `X-Github-Hook-Installation-Target-Id`, `X-Github-Hook-Installation-Target-Type` (`repository`), `X-Hub-Signature` (sha1, ignore), `X-Hub-Signature-256`, `User-Agent: GitHub-Hookshot/8ac203b`, `Content-Type: application/json`.

### REST shapes for reconcile (read-only `gh api` this session)

- `GET /repos/{o}/{r}/pulls/1` → same object shape as the webhook `pull_request` (`state: closed`, `merged: true`, `requested_reviewers: []`, `requested_teams: []`); REST `updated_at` was 00:20:29 vs the webhook's 00:20:27 (later events touch the PR). [VERIFIED: gh api]
- `GET /pulls/1/reviews` → `state: "COMMENTED"` (UPPERCASE; the webhook said `commented`) → normalise with `.lower()`. [VERIFIED: gh api]
- `GET /commits/{sha}/check-suites` → `{total_count: 2, check_suites: [...]}`: two completed suites for the same sha (re-run after reopen) → take the latest per `app.slug` by `updated_at`/`id`. [VERIFIED: gh api]
- `GET /commits/{sha}/status` with no statuses → `{state: "pending", total_count: 0}`: **treat `total_count == 0` as "no statuses", never as pending.** [VERIFIED: gh api]
- `GET /branches/{branch}` → 200 when present, 404 `Branch not found` after delete (slashes in the name work). [VERIFIED: gh api]
- `GET /repos/{o}/{r}/hooks/{id}/deliveries?per_page=…` → items `{id (int64, e.g. 3852794686070587400 — exceeds JS safe integer), guid, delivered_at, redelivery, duration, status ("Invalid HTTP Response: 404"), status_code, event, action, installation_id, repository_id, throttled_at}`, pagination via `Link: …&cursor=v1_…; rel="next"`; `X-Accepted-OAuth-Scopes: admin:repo_hook, read:repo_hook, repo, write:repo_hook`. Detail endpoint adds `request.headers`, `request.payload`, `response.headers`, `response.payload`. [VERIFIED: gh api]

### HMAC scheme (proven)

Recomputing `"sha256=" + hmac_sha256(secret, json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode())` over each stored delivery's payload matched `X-Hub-Signature-256` for 15/15 deliveries (ping, push, create, label); `json.dumps(payload)` with default separators matched none. So (a) the receiver must hash the bytes exactly as received, and (b) test fixtures can be turned into exact raw bodies with compact `json.dumps` and signed by the test. [VERIFIED: scratchpad HMAC check this session]

### Permissions (free org plan)

| Operation | Classic PAT scope | Fine-grained PAT permission | Source |
|---|---|---|---|
| Create/edit an **org** hook | `admin:org_hook` (current `gh` token lacks it; `gh auth refresh -s admin:org_hook`) | Organization "Webhooks" write | [CITED: docs.github.com rest/orgs/webhooks via permissions table] |
| List deliveries (repo hook / org hook) | `read:repo_hook` or `repo` (header above) / org owner | Repository / Organization "Webhooks" **read** | [CITED: docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens] |
| Redeliver (`POST …/deliveries/{id}/attempts`, 202) | `write:repo_hook` or `repo` | "Webhooks" **write**; repo admins / org owners only | [CITED: same + docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/redelivering-webhooks] |
| Org invite `POST /orgs/{org}/invitations {invitee_id, role: "direct_member"}` → 201 / 404 / 422 | `admin:org` | Organization "Members" **write**; "triggers notifications", secondary rate limits | [CITED: docs.github.com/en/rest/orgs/members] |
| Membership check `GET /orgs/{org}/members/{username}` → 204 member / 404 not / 302 requester not a member | — | "Members" read | [CITED: same] |
| `GET /pulls/{n}`, `/pulls/{n}/reviews` | `repo` (private) | "Pull requests" read | [CITED: permissions table] |
| `GET /commits/{ref}/status` | `repo` | "Commit statuses" read | [CITED: permissions table] |
| `GET /branches/{branch}` | `repo` | "Contents" read | [CITED: permissions table] |
| `GET /commits/{ref}/check-suites` | `repo` (private) | **not listed for fine-grained PATs** | [CITED: docs.github.com/en/rest/checks/suites] — see A3 |
| Fine-grained PATs on org resources | — | Allowed by default; admin approval required by default, **but tokens created by organization owners need no approval** | [CITED: docs.github.com/en/organizations/managing-programmatic-access-to-your-organization/setting-a-personal-access-token-policy-for-your-organization] |

Hook-scope choice: the code is scope-agnostic (repo and org hooks send the same payloads; `X-Github-Hook-Installation-Target-Type` says which). Repo hooks need nothing new and work today; an org hook needs the lead to grant `admin:org_hook` once. Both list/redeliver through the same delivery shape, only the path differs (`/repos/{o}/{r}/hooks/{id}/…` vs `/orgs/{org}/hooks/{id}/…`), which is what `GITHUB_HOOK_SCOPE=repo:<owner/name>|org` selects (D-23).

### Cloudflare (zone soadap.com)

Read via the Cloudflare API by the orchestrator: Free plan, Bot Fight Mode off (`fight_mode: false`), security level medium, Browser Integrity Check on, WAF setting off, only managed rulesets (Cloudflare Managed Free Ruleset, normalization, DDoS L7), no custom rules. The delivery records confirm Hookshot reached the origin: response headers `Server: cloudflare`, `Cf-Cache-Status: DYNAMIC`, `Via: 1.1 Caddy`, `X-Frame-Options: DENY` / `X-Content-Type-Options: nosniff` (nginx), body length 22 (FastAPI's `{"detail":"Not Found"}`), durations 0.05–0.13 s. **No WAF skip rule is needed.** [VERIFIED: sandbox delivery detail this session] Keep Bot Fight Mode off: on the Free plan it cannot be bypassed by a skip rule [ASSUMED], and it would challenge Hookshot.

## Standard Stack

No new runtime packages. Everything uses what is locked today.

### Core
| Library | Version (locked) | Purpose | Why Standard |
|---------|---------|---------|--------------|
| stdlib `hmac`, `hashlib` | Python 3.12 | `X-Hub-Signature-256` verification with `hmac.compare_digest` | GitHub's documented scheme; constant-time compare |
| SQLAlchemy | 2.0.55 [VERIFIED: api/uv.lock] | `sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_nothing(index_elements=…)` / `on_conflict_do_update(..., index_where=…)` + `.returning()` | Idempotent inbox, job claims, link upserts by unique index (pattern library §6.2 "never SELECT then INSERT") [CITED: Context7 /sqlalchemy/sqlalchemy/rel_2_0_55 sqlite.rst] |
| Pydantic | 2.14.1 [VERIFIED: api/uv.lock] | Narrow payload models with `model_config = {"extra": "ignore"}` | D-10, no githubkit |
| FastAPI / Starlette | 0.161.1 / 1.9.0 [VERIFIED: api/uv.lock] | `request.stream()` capped read (copy `csp_report._read_capped`) | Existing pattern [VERIFIED: api/src/api/v1/csp_report.py:81-94] |
| asyncio (stdlib) | — | Worker loop, `loop.add_signal_handler(SIGTERM, stop.set)`, `asyncio.wait_for(stop.wait(), tick)` | No scheduler library (D-01) |
| zoneinfo + tzdata | tzdata 2026.5 | Friday 15:00 in `TEAM_TZ` | Already used by `cycle_calendar` |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| httpx | 0.28.1 (already in `uv.lock`, today only in the `dev` extra) [VERIFIED: api/uv.lock lines 545, 1347] | Outbound GitHub REST (`AsyncClient(base_url="https://api.github.com", timeout=10)`), `httpx.MockTransport` in tests | Move `httpx>=0.28.0` from `[project.optional-dependencies].dev` to `dependencies`; `uv lock` only changes markers (same hash, no new package, no `exclude-newer` issue). The Docker image already installs the dev extra. |
| time-machine | 3.5.1 (dev) | Friday/Monday boundary tests | ADR 0013 |
| PyYAML | 6.0.3 (transitive) | A test that parses `deploy/compose.yml` (already used by `test_ci_contract.py`) | Compose structure lock |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| httpx | stdlib `urllib.request` in `asyncio.to_thread` | Zero packages, but no MockTransport, manual pagination/headers; not worth it |
| githubkit | — | Rejected by D-10 / STACK.md |
| APScheduler / cron | — | Rejected by D-01 |
| One-shot `migrate` service | Compose `pre_start` hook | Docker docs now prefer `pre_start`, but say the one-shot pattern "still has its place when the setup work is a shared concern that multiple services depend on" — exactly api + worker; D-01 locks the one-shot. [CITED: docs.docker.com/compose/how-tos/init-containers via Context7] |

**Installation:** none. Edit `api/pyproject.toml` (move httpx) and run `uv lock` (locally `uv lock --locked` must pass in CI after commit).

**GitHub REST API version header:** send `X-GitHub-Api-Version: 2022-11-28` (supported until 2028-03-10; the newer `2026-03-10` exists). The shapes in this research were observed with the default (2022-11-28). [CITED: docs.github.com/en/rest/about-the-rest-api/api-versions via WebSearch]

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| httpx 0.28.1 | PyPI | released 2024-12-06 | unknown (PyPI exposes none) | github.com/encode/httpx | SUS (`unknown-downloads` only) | Approved: already pinned in `api/uv.lock` with hashes and already installed in the production image; promoting it from the `dev` extra installs nothing new. Planner adds a `checkpoint:human-verify` only if it wants the protocol box ticked; there is no new download. |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** httpx (signal gap only; see disposition)

## Architecture Patterns

### System Architecture Diagram

```
GitHub (Hookshot) ──POST /api/v1/github/webhook──► Cloudflare ─► Caddy edge ─► nginx (/api/) ─► api (uvicorn --workers 1)
                                                                                                   │
                         ┌─────────────────────────────────────────────────────────────────────────┘
                         ▼
   read ≤5 MB raw body → secret set? (no → 503 webhook_disabled) → HMAC(raw) ok? (no → 401 invalid_signature, nothing stored)
                         → INSERT github_deliveries ON CONFLICT(delivery_id) DO NOTHING  (one short BEGIN IMMEDIATE)
                         → 202 {status: queued | duplicate}
                                                   │  (DB is the only channel between api and worker)
                                                   ▼
   worker (python -m src.worker, 1 replica) ── tick every WORKER_TICK_SECONDS ──────────────────────────────┐
     1. drain: for each pending delivery (oldest first, ≤N per tick, stop flag checked between units):      │
          new session → parse (pure) → org/fork/bot/revert filters → keys → upsert ticket_git_links          │
          → identity (bind id / github user / unmapped row) → desired_status(current, links) (pure)          │
          → ticket_service.update_ticket(actor, {"status": X}, event_extra={source: github,…}) → log_event   │
          → GIT_LINK events on changes → mark delivery done → COMMIT   (error → rollback, attempts+1)         │
     2. cycle_service.ensure_current (own short txn)                                                         │
     3. scheduler: due jobs → claim scheduled_runs ON CONFLICT DO NOTHING → run → done/failed               │
          friday_drafts (DB only, one txn)  ·  github_reconcile nightly (token)  ·  github_delivery_sweep    │
          30 min (token + hook id)  ·  prune (daily)                                                         │
     4. heartbeat file (atomic replace) {ts, pid, last_tick_ok}  ◄── compose healthcheck (< 60 s) ◄─ /github page
                                                                                                             │
   Runners with network (reconcile, sweep, invite, link_pr):  fetch from api.github.com (no txn open)         │
          → one short txn per ticket through the same github_service.apply_* functions ──────────────────────┘

   Reads: UI / MCP → ticket mapper (+ pr summary, one batched query) · GET /tickets/{ref}/development ·
          team_query_service (open_prs, prs_waiting_review, reviews) · report_service.build_draft (+ GitHub facts)
```

### Recommended Project Structure

```
api/src/
├── worker/                      # adapter: owns commits (like cli.py)
│   ├── __main__.py              # python -m src.worker  → asyncio.run(main())
│   ├── loop.py                  # run_forever(stop), tick(now, session_factory, client) -> TickResult
│   ├── inbox.py                 # drain_once(): one delivery = one transaction
│   ├── scheduler.py             # JOBS registry, due(), claim(), run_due(now)
│   ├── jobs.py                  # friday_drafts, github_reconcile, github_delivery_sweep, prune
│   ├── runners.py               # reconcile_ticket(s), sweep, invite — network then short txns (REST/CLI/MCP import these)
│   └── health.py                # write_heartbeat(), heartbeat_age(); `python -m src.worker.health` exit 0/1
├── integrations/
│   └── github_client.py         # thin httpx wrapper: get_pull, list_reviews, check_suites, status, branch_exists,
│                                # list_open_pulls, list_deliveries, redeliver, get_user, is_member, invite
├── core/
│   └── github_keys.py           # pure: keys_in(), closing_keys(), is_revert(), parse_pr_url()  (reuses report_format regex)
├── services/
│   ├── github_parser.py         # pure: payload → Snapshot dataclasses (Pydantic models, extra="ignore")
│   ├── github_service.py        # flush-only: apply_pr_snapshot, apply_push, apply_check_suite, apply_review,
│   │                            #   desired_status (pure), recompute(ticket), resolve_actor, development(), pr_summary()
│   └── notification_service.py  # notify_user(db, user_id, reason="report_reminder", link="/report")
├── api/v1/
│   ├── github_webhook.py        # public POST /github/webhook (include_in_schema=False)
│   └── github.py                # lead-only status, deliveries, resync, unmapped map/dismiss; GET /system/jobs
├── mcp_server/tools/github.py   # ticket_dev_status, link_pr
└── tests/
    ├── fixtures/github/*.json   # trimmed real deliveries + synthetic ones (see table below)
    ├── test_github_*.py
    ├── test_worker_*.py
    └── load/test_concurrency.py # @pytest.mark.load
```

Placing `runners.py` in `src/worker/` keeps the AST rules intact: services never commit; REST/CLI/MCP import the runner (an adapter importing an adapter is not forbidden; only MCP → `src.api` is [VERIFIED: api/src/tests/test_layering.py:66-75]).

### Pattern 1: Receiver (raw body first, fail closed, no DB before HMAC)

**What:** a public route that verifies before parsing, stores, and answers 202.
**When:** the only GitHub entry point.

```python
# Source: api/src/api/v1/csp_report.py:81-94 (capped read pattern) + GitHub X-Hub-Signature-256 scheme (verified above)
MAX_WEBHOOK_BYTES = 5 * 1024 * 1024
_GUID_RE = re.compile(r"^[0-9a-fA-F-]{8,64}$")
_EVENT_RE = re.compile(r"^[a-z_]{1,64}$")

@router.post("/github/webhook", status_code=202, include_in_schema=False)  # not decorated by limiter
async def github_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    secret = settings.GITHUB_WEBHOOK_SECRET
    if not secret:
        raise WebhookDisabledError()                      # 503 webhook_disabled; body never read
    raw = await _read_capped(request, MAX_WEBHOOK_BYTES)  # 413 by Content-Length and while streaming
    given = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), given.encode()):
        raise InvalidSignatureError()                     # 401 invalid_signature; nothing stored
    delivery_id = request.headers.get("x-github-delivery", "")
    event = request.headers.get("x-github-event", "")
    if not _GUID_RE.match(delivery_id) or not _EVENT_RE.match(event):
        raise BadRequestError("invalid_payload", "Missing GitHub delivery headers.")
    row = github_service.inbox_row(event=event, delivery_id=delivery_id, raw=raw)  # pure: json.loads, org filter,
    stored = await github_service.enqueue(db, row)        # ON CONFLICT(delivery_id) DO NOTHING RETURNING id
    await db.commit()
    return JSONResponse({"status": "queued" if stored else "duplicate"}, status_code=202)
```

Notes: `Depends(get_db)` opens the session lazily, so the `BEGIN IMMEDIATE` happens only at `enqueue`, after verification [VERIFIED: api/src/core/db.py:58-61 — begin listener fires on first statement]. `Content-Type` must be `application/json` (the hook config says `"content_type": "json"`); a form-encoded hook would sign `payload=…` — answer 415. The limiter has no default limits (`Limiter(key_func=get_remote_address)`), so an undecorated route is not rate-limited [VERIFIED: api/src/api/v1/auth.py:40].

### Pattern 2: Inbox drain (one delivery = one transaction; poison-safe)

```python
async def drain_once(session_factory, *, limit: int, stop: asyncio.Event) -> int:
    done = 0
    for _ in range(limit):
        if stop.is_set():
            break
        async with session_factory() as db:                    # NEW session per unit (Pitfall 7)
            row = await github_service.next_pending(db, max_attempts=MAX_ATTEMPTS)  # ORDER BY id LIMIT 1
            if row is None:
                await db.rollback(); break
            row_id = row.id
            try:
                await github_service.process_delivery(db, row)  # all DB, no network; marks row done/ignored
                await db.commit()
                done += 1
            except Exception as exc:                            # one bad payload never kills the loop
                await db.rollback()
                log.exception("delivery %s failed", row_id)
                async with session_factory() as db2:
                    await github_service.record_failure(db2, row_id, _short(exc), max_attempts=MAX_ATTEMPTS)
                    await db2.commit()                          # attempts+1; status failed at the cap
    return done
```

`next_pending` must skip rows that already failed this tick (order by `attempts, id` or filter `attempts < cap`), so one poison row cannot starve the queue.

### Pattern 3: Snapshot + recompute (pure precedence, transition-gated backward move)

```python
# services/github_service.py — pure; tested as a table (D-15, D-16)
FORWARD = {"BACKLOG": 0, "TODO": 0, "IN_PROGRESS": 1, "IN_REVIEW": 2, "DONE": 3}
UNTOUCHED = {"BLOCKED", "WONTFIX", "IDEA", "DONE"}

@dataclass(frozen=True)
class LinkFacts:
    kind: str                # "pr" | "branch"
    drives: bool             # False for revert / fork / bot / body-only / manual-without-state
    state: str               # "open" | "closed" | "merged" | "unknown"   (branch: "open" exists, "closed" deleted)
    draft: bool
    base_ref: str | None
    default_branch: str | None

def desired_status(current: str, links: list[LinkFacts], *, closed_unmerged_now: bool) -> str | None:
    if current in UNTOUCHED:
        return None
    drv = [l for l in links if l.drives and l.state != "unknown"]
    prs = [l for l in drv if l.kind == "pr"]
    open_prs = [p for p in prs if p.state == "open"]
    merged_default = any(p.state == "merged" and p.base_ref == p.default_branch for p in prs)
    merged_other = any(p.state == "merged" and p.base_ref != p.default_branch for p in prs)
    if merged_default and not open_prs:
        target = "DONE"
    elif any(not p.draft for p in open_prs) or merged_other:
        target = "IN_REVIEW"
    elif open_prs or any(l.kind == "branch" and l.state == "open" for l in drv) \
            or any(p.state == "closed" for p in prs):
        target = "IN_PROGRESS"
    else:
        return None
    if target == current:
        return None                                   # replay-safe no-op
    if FORWARD[target] > FORWARD[current]:
        return target                                 # forward only (TODO/BACKLOG may jump)
    if current == "IN_REVIEW" and target == "IN_PROGRESS" and closed_unmerged_now and not open_prs:
        return target                                 # the one backward move, only on the close transition
    return None
```

`closed_unmerged_now` is true only when the upsert in **this** unit moved a driving PR from `open` to `closed` (unmerged). Without the gate, any later CI/review delivery would push a manually re-raised IN_REVIEW ticket back to IN_PROGRESS forever (Pitfall 6). Statuses: `STATUSES = ["IDEA", "BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "WONTFIX"]`, `CLOSED_STATUSES = {"DONE", "WONTFIX"}` [VERIFIED: api/src/core/enums.py:9, 31].

Applying: `ticket_service.update_ticket(db, actor=actor, ticket=t, patch={"status": target}, event_extra={"source": "github", "repo": ..., "pr": n | None, "ref": ..., "delivery_id": ...})`. `update_ticket` has no way to add payload keys today [VERIFIED: api/src/services/ticket_service.py:204-211, 281-297]; add an optional keyword `event_extra: dict | None = None` merged into the STATUS_CHANGE (and CLOSE/REOPEN) payload only. `report_service._moved_into` reads only `payload["to"]`, so reports are unaffected [VERIFIED: api/src/services/report_service.py:139-155].

### Pattern 4: Key extraction (reuse, revert first)

```python
# core/github_keys.py — pure
from .report_format import TICKET_KEY_IN_TEXT   # (?<![A-Za-z0-9])UL-([0-9]+)(?!\d), IGNORECASE
CLOSING = re.compile(r"(?i)(?<![A-Za-z0-9])(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+UL-([0-9]+)(?!\d)")

def is_revert(head_ref: str, title: str) -> bool:
    return head_ref.startswith("revert-") or title.startswith('Revert "')

def pr_keys(head_ref: str, title: str, body: str | None) -> tuple[set[int], set[int]]:
    drive = keys(head_ref) | keys(title) | closing_keys(body or "")
    link = keys(body or "") - drive
    return drive, link
```

The regex quote: `TICKET_KEY_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])UL-([0-9]+)(?!\d)", re.IGNORECASE)` [VERIFIED: api/src/core/report_format.py:48]. Cap ids with the same `_MAX_ID` used by `parse_ticket_ref` and drop keys of tickets that do not exist (one `SELECT id … WHERE id IN (…)`).

Rules the planner should lock (derived from the matrix):
- PR driving keys = head ref ∪ title ∪ closing-keyword body keys ∪ tickets with a **driving branch link on the same repo + head ref** (so a commit `fixes UL-5` on `chore/x` carries into the PR for `chore/x`) ∪ manual links (`link_pr`) once state is known. Link-only = body keys − driving.
- On every PR snapshot, delete (and log `GIT_LINK unlinked`) non-manual PR link rows whose ticket is no longer mentioned (title edits remove keys).
- Revert PRs, fork PRs (`head.repo` null or ≠ base repo), `user.type == "Bot"` → `drives=False`, `is_revert` flagged, one `GIT_LINK` flag event (D-12, D-13).
- Push: ignore tags (`refs/tags/…`); ignore commit-message keys on the default branch (squash commits repeat PR titles); branch name keys drive (unless `revert-` or Bot sender); commit closing keys drive the branch link; plain commit keys link only. `deleted=true` → branch link `state="closed"`.
- Org filter on `repository.owner.login` (case-insensitive) vs `GITHUB_ORG`; other owners stored `ignored` (D-13).

### Pattern 5: Per-dimension staleness

Three independent clocks; never let one gate the other:
- PR fields (state, draft, title, base, head_sha, requested_reviewers): apply unless `snapshot.updated_at < stored.gh_updated_at` (**strictly** older; equal seconds apply — GitHub timestamps have 1 s granularity).
- Reviews: keep `reviews_json = {github_user_id: {state, submitted_at, login}}`, newest `submitted_at` per reviewer wins; `dismissed` sets that reviewer's state to `dismissed`. `review_state` for an open ready PR: `changes_requested` if any latest state is changes_requested, else `approved` if any approved, else `review_required`; draft/closed keep `none`/last. (A ready PR with no reviewers requested counts as waiting, since nobody on this team requests reviewers today.)
- CI: `checks_json = {head_sha, by_app: {slug: {conclusion, updated_at, suite_id}}, statuses: {context: state}}`; facts for a sha other than the link's current `head_sha` are ignored; a new head sha resets them (`ci_state="pending"` if the PR had CI before, else `none`). Map `failure|timed_out|action_required|startup_failure → failure`, `success|neutral|skipped → success`, `cancelled|stale → none`. [ASSUMED: conclusion vocabulary from GitHub docs memory]

### Pattern 6: Worker loop, deterministic tick, SIGTERM

```python
async def tick(*, now: datetime, session_factory, client: GitHubClient | None, stop: asyncio.Event) -> TickResult:
    ok = True
    for step in (lambda: inbox.drain_once(session_factory, limit=50, stop=stop),
                 lambda: _ensure_cycle(session_factory, now),
                 lambda: scheduler.run_due(session_factory, now=now, client=client, stop=stop)):
        try:
            await step()
        except Exception:
            ok = False; log.exception("worker step failed")
    health.write_heartbeat(settings.WORKER_HEARTBEAT_PATH, ok=ok)   # tmp file + os.replace
    return TickResult(ok=ok)

async def main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)          # current unit finishes; loop exits 0
    async with GitHubClient.maybe(settings) as client:  # None without GITHUB_TOKEN
        while not stop.is_set():
            await tick(now=datetime.now(UTC), session_factory=SessionLocal, client=client, stop=stop)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=settings.WORKER_TICK_SECONDS)
    await engine.dispose()
```

Tests call `tick(now=..., session_factory=SessionLocal, client=FakeClient(), stop=asyncio.Event())` directly (no sleeping, no subprocess) and assert DB state; one subprocess test sends SIGTERM to `python -m src.worker` and asserts exit code 0. The compose command must be exec form (`["python", "-m", "src.worker"]`) so Python is PID 1 and receives SIGTERM directly; `sh -c` would swallow it until the 10 s kill. Set `stop_grace_period: 30s` (a reconcile unit has 10 s HTTP timeouts).

### Pattern 7: Scheduler claim (`scheduled_runs`, D-04)

- DB-only jobs (`friday_drafts`, `prune`): claim and work in **one** transaction: `INSERT … (job, period_key, status='done', attempts=1, …) ON CONFLICT(job, period_key) DO NOTHING RETURNING id`; no row → already done/claimed → skip. Do the work in the same transaction; on exception roll back and, in a new transaction, upsert the row as `failed` with `attempts+1`, `error` (truncated). A `failed` row with `attempts < 3` is re-claimed by `UPDATE … SET status='running'/'done' WHERE id=? AND status='failed' AND attempts < 3` inside BEGIN IMMEDIATE. Because claim and work commit together, a crash never leaves a stuck `running` row.
- Network jobs (`github_reconcile`, `github_delivery_sweep`): claim (`running`, commit) → fetch with no transaction → per-ticket short transactions → finish (`done`/`failed`). Reclaim a `running` row whose `started_at` is older than 30 min (crashed worker).
- Due rules: `friday_drafts` period = active cycle key, due at Friday 15:00 `TEAM_TZ` of that cycle's week (15:00 MSK = 12:00 UTC; use zoneinfo anyway); catch-up when the row is missing and the cycle is the current or previous one — pass the **cycle key**, not `"current"`, to `create_missing_drafts` (its `cycle_ref` accepts `current | previous | <key>` [VERIFIED: api/src/services/report_service.py:629-633, 678-686]). `github_reconcile` period = local date, due 03:00 `TEAM_TZ`, only with a token. `github_delivery_sweep` period = UTC half-hour bucket (`2026-11-08T03:30Z`), only with token + `GITHUB_HOOK_ID` + `GITHUB_HOOK_SCOPE`. `prune` period = date (done/ignored deliveries > 30 days, scheduled_runs > 180 days).
- Friday job body: `create_missing_drafts(db, actor=SYSTEM, cycle_ref=key, now=now)`, then for each active, non-system `member` without a submission for that cycle: `notification_service.notify_user(db, user_id=u.id, reason="report_reminder", link="/report")`. Leads are not reminded (D-05).

### Pattern 8: Reconcile runner (GH-06)

1. Collect scope in one short read transaction: tickets with links whose status is not DONE/WONTFIX (one ticket for the per-ticket button), plus the distinct repos in `ticket_git_links`. Commit/close.
2. With a token, fetch outside any transaction with bounded concurrency (`asyncio.Semaphore(4)`): per linked PR `GET pulls/{n}`, `GET pulls/{n}/reviews?per_page=100`, `GET commits/{head_sha}/check-suites`, `GET commits/{head_sha}/status` (skip when `total_count == 0`); per branch link `GET branches/{ref}` (404 → deleted); for "all", also `GET /repos/{o}/{r}/pulls?state=open&per_page=100` per known repo so PRs whose `opened` delivery was lost beyond the 3-day redelivery window get linked by key.
3. For each ticket, one short transaction: feed the synthesized snapshots through the **same** `github_service.apply_*` functions, then `recompute`. Source `"reconcile"` in the event payload.
4. Without a token: recompute from stored snapshots only and say so in the result (`{mode: "recompute_only"}`).
5. Time budget: stop starting new tickets after ~40 s and return `{tickets_checked, tickets_moved, incomplete: true}`; the nightly job finishes the rest. This keeps the UI-SPEC's synchronous `POST /github/resync {}` (U32) under nginx's default 60 s `proxy_read_timeout` on `/api/` [VERIFIED: ui/nginx.conf:74-84 has no proxy_read_timeout for /api/; only the /mcp location sets 1h].

### Pattern 9: Delivery sweep (D-23)

List deliveries newest first (`per_page=100`, follow `cursor` in `Link`), stop at `delivered_at < now − 3 days` (redelivery window [CITED: redelivering-webhooks]). Group by `guid`. Redeliver a guid only when: it is not in `github_deliveries`, every attempt for it has `status_code` outside 2xx, and none of its attempts is younger than 30 minutes (a redelivery from the previous sweep may still be in flight). Cap at 20 redeliveries per run (secondary rate limits). Keep delivery `id` as a **string** anywhere it leaves Python (int64 > 2^53).

### Pattern 10: Identity

- Actor of a PR snapshot = `pull_request.user`; of a push / create / delete = `sender` (push `pusher` has no id) ; of a review = `review.user`.
- Resolve: `users.github_user_id == id` → that user (refresh `github_login` if it changed and is free). Else `lower(github_login) == lower(login) AND github_user_id IS NULL` → bind the id. Else → the `github` system user, and (unless `type == "Bot"`) upsert `github_unmapped_accounts` by `github_user_id` (`last_seen`, `sample_ref`).
- Changing a user's `github_login` clears `github_user_id` (D-19); mapping from the prompt sets both and deletes the unmapped row.
- Suggestions (pure, no package): exact case-insensitive match on username or a name token → prefix/substring either way → Levenshtein ≤ 2 (a 15-line DP is fine at this size); top 3, stable by user name.
- Login validation: `^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$` after stripping a leading `@` [ASSUMED: GitHub's username rule — 39 chars, alphanumerics and hyphens, no leading/trailing hyphen]; codes `github_login_invalid` (422), `github_login_taken` (409, unique `lower(github_login)` index).
- Invite (D-20, outside any transaction, after the handle commit): `GET /users/{login}` (404 → `failed/user_not_found`) → `GET /orgs/{org}/members/{login}` (204 → `already_member`) → `POST /orgs/{org}/invitations {"invitee_id": id, "role": "direct_member"}` (201 → `invited`; 403 → `failed/forbidden`; 429 or 403 with `x-ratelimit-remaining: 0` → `failed/rate_limited`; 422 → `failed/other`). The UI-SPEC already fixes the reason map (`user_not_found`, `forbidden`, `rate_limited`, else).
- REST shape (UI-SPEC lines 394-395 fix it): `POST /users` and `PATCH /users/{id}` accept `github_login` and `send_invite`; responses gain an additive `invite: {status, reason} | null` (subclass `UserResponse` for PATCH, extend `TemporaryPasswordResponse`). `github_login`/`send_invite` are lead-only even on self (`update_profile` lets a member edit themselves today [VERIFIED: api/src/services/user_service.py:286-296] — add `require_lead(actor)` when either key is present).

### Anti-Patterns to Avoid

- **Hashing parsed JSON** (FastAPI body param, `await request.json()` then `json.dumps`): signatures fail (proven above), and the "fix" becomes disabling verification.
- **Action-driven status** (`if action == "opened": IN_REVIEW`): out-of-order and replay bugs; use snapshot + `desired_status`.
- **Network I/O inside a session** (`async with SessionLocal() as db: await client.get_pull(...)`): every other writer waits on the lock; past 5 s they fail with "database is locked".
- **Reusing one worker session across ticks**: `expire_on_commit=False` [VERIFIED: api/src/core/db.py:68] keeps stale attributes in the identity map (see Pitfall 7).
- **Writing `Notification` rows in the job**: only `event_logger.py` and the new `notification_service.py` may construct them (AST test).
- **Logging the payload or headers verbatim**: titles and bodies can forge log lines; reuse `csp_report._clean`.

## Schema: migration `0012_github_and_worker.py`

| Table / change | Columns (recommended) | Constraints / indexes | Notes |
|---|---|---|---|
| `scheduled_runs` | `id`, `job TEXT`, `period_key TEXT`, `status TEXT`, `started_at UTCDateTime`, `finished_at UTCDateTime NULL`, `error TEXT NULL`, `attempts INT DEFAULT 0` | `UNIQUE(job, period_key)`, `CHECK(status IN ('running','done','failed'))` | D-04 |
| `github_deliveries` | `id`, `delivery_id TEXT`, `event TEXT`, `action TEXT NULL`, `repo_full_name TEXT NULL`, `payload_json TEXT NULL`, `received_at`, `status TEXT`, `attempts INT`, `processed_at NULL`, `error TEXT NULL` | `UNIQUE(delivery_id)`, `CHECK(status IN ('pending','done','failed','ignored'))`, `INDEX(status, id)` | Store raw text (not the JSON type) so reprocessing sees the exact bytes; NULL payload for ignored events |
| `ticket_git_links` | D-14 columns + `source TEXT ('webhook'|'manual')`, `requested_reviewers_json`, `reviews_json`, `checks_json`, `head_sha` | FK `ticket_id → tickets.id ON DELETE CASCADE`; **partial uniques** `uq_git_links_pr (ticket_id, repo_full_name, pr_number) WHERE kind='pr'` and `uq_git_links_branch (ticket_id, repo_full_name, ref) WHERE kind='branch'`; `INDEX(repo_full_name, pr_number)`, `INDEX(repo_full_name, head_sha)`, `INDEX(ticket_id)`; CHECKs on kind/state/review_state/ci_state (`state` adds `'unknown'` for a manual link without a snapshot) | A single `UNIQUE(ticket_id, repo, kind, pr_number, ref)` does **not** dedupe branches in SQLite because `pr_number` is NULL for them and NULLs are distinct in UNIQUE. Declare the partial indexes in the model with `sqlite_where=text(...)` like `uq_cycles_one_active` [VERIFIED: api/src/models/cycle.py:57-62] so `alembic check` passes. Upsert with `on_conflict_do_update(index_elements=[...], index_where=text("kind = 'pr'"))`. `DELETE /tickets/{id}` deletes in the router, so CASCADE matters. |
| `github_unmapped_accounts` | `github_user_id INT UNIQUE`, `login`, `avatar_url NULL`, `first_seen`, `last_seen`, `sample_ref NULL`, `dismissed_at NULL` | | `avatar_url` stored but never rendered (CSP, U12) |
| `users` | `github_login TEXT NULL`, `github_user_id INTEGER NULL`, `is_system BOOLEAN NOT NULL DEFAULT 0` | `Index("uq_users_github_login_lower", text("lower(github_login)"), unique=True)`, unique index on `github_user_id` | Plain `op.add_column` (not FTS). Mirror the username index declaration [VERIFIED: api/src/models/user.py:35-38]. |
| `github` system user row | `username='github'` (or `'github-system'` if a human already owns `lower(username)='github'`), `name='GitHub'`, `role='member'`, `is_active=1`, `password_hash='!system-account-no-login'`, `must_change_password=0`, `is_system=1` | | Find it by `is_system=1`, never by username. Add `"github"` to `RESERVED_USERNAMES` (today `frozenset({"me"})` [VERIFIED: api/src/services/user_service.py:45]). `verify_password` already returns False for an invalid hash (`InvalidHashError` caught) [VERIFIED: api/src/core/security.py:38-43]. Tests build the schema with `create_all` (ADR 0005) and `_truncate` wipes `users`, so `github_service.system_user(db)` should get-or-create it (BEGIN IMMEDIATE makes that safe). |
| `notifications` | `event_id` → **nullable**; add `link TEXT NULL` | Batch rebuild of `notifications` only; add `CHECK(event_id IS NOT NULL OR reason = 'report_reminder')` | **Finding:** D-06 hoped for an `add_column`-only change, but `event_id` is `nullable=False` today [VERIFIED: api/src/models/notification.py:18-20] and SQLite cannot drop NOT NULL in place. `notifications` is not an FTS table and has no triggers (grep of migrations: triggers exist only on tickets, comments and weekly_report_submissions), no table references it, and `alembic/env.py` already runs with foreign keys off "because batch table rebuilds need foreign keys off" [VERIFIED: api/alembic/env.py:67-72]; the migration guard only refuses batch on `tickets`/`comments` [VERIFIED: api/src/core/migration_guard.py:18]. Use `with op.batch_alter_table("notifications", recreate="always") as b: b.alter_column("event_id", nullable=True); b.add_column(...); b.create_check_constraint(...)`, then assert in `test_migrations.py` that row counts, the three `ix_notifications_*` indexes and the FTS triggers survive. |

Response/schema consequences: `NotificationResponse.event_id: int | None`, `event: EventResponse | None`, `link: str | None`; `list_notifications` must stop skipping event-less rows [VERIFIED: api/src/api/v1/notifications.py:53-57]. `conftest._truncate` must add the four new tables, children first (`ticket_git_links` before `tickets`) [VERIFIED: api/src/tests/conftest.py:113-129].

## `github` system user: code-path inventory (D-18)

Every query below lists or resolves users and must add `User.is_system.is_(False)` (or refuse):

| Path | Today | Change |
|---|---|---|
| `GET /users` list (UI users table, assignee pickers, `useUsersById`, MarkdownEditor mention autocomplete) | `select(User).order_by(...)` [VERIFIED: api/src/api/v1/users.py:33-41] | exclude; the UI's actor-name fallback reads `source: "github"` (U28) |
| Assignee validation | `User.is_active.is_(True)` [VERIFIED: api/src/api/v1/tickets.py:36-41] | exclude (cannot assign tickets to GitHub) |
| MCP `whoami` teammates / username resolution | `User.is_active.is_(True)` [VERIFIED: api/src/mcp_server/tools/tickets.py:79-85, 108-111] | exclude |
| `user_service.get_user_by_username_ci(active_only)` | used by login and MCP resolution [VERIFIED: api/src/services/user_service.py:67-75] | add `exclude_system` default True |
| Login / `check_credentials` | refuses wrong password, inactive [VERIFIED: api/src/services/auth_service.py:46-58] | treat `is_system` like "no user" (dummy hash, `invalid_credentials`) |
| JWT / API-token auth (`deps.check_session`, `_resolve_api_token`, MCP `ApiTokenVerifier`, `_actor`) | `is_active` checks [VERIFIED: api/src/core/deps.py:56-95, api/src/mcp_server/auth.py:38-48, 70] | refuse `is_system` (defence in depth) |
| Mentions resolver | `User.is_active.is_(True)` [VERIFIED: api/src/services/mentions.py:91-97] | exclude (`@github` notifies nobody) |
| Team status roster | `select(User).where(User.is_active.is_(True))` [VERIFIED: api/src/services/team_query_service.py:172-174] | exclude |
| Report roster (`expected`, `create_missing_drafts`, reminders) | `User.role == role, User.is_active` [VERIFIED: api/src/services/report_service.py:620-626] | exclude — otherwise `github` (role member) counts as a missing member every week |
| Lead admin (reset password, role, deactivate, reactivate, PATCH) and CLI `reset-password` / `set-role` | no special case | refuse with 409 `system_user` (else a lead or the CLI could give GitHub a real password) |
| `test_authz_matrix.py` / `test_forced_change.py` | route matrices | new lead-only routes into `LEAD_ONLY_REST` [VERIFIED: api/src/tests/test_authz_matrix.py:23-36]; the webhook into `ALLOWED_FOR_PENDING` [VERIFIED: api/src/tests/test_forced_change.py:24-32] |

## Compose and deploy changes (PLAT-06)

```yaml
# deploy/compose.yml (sketch) — keep ENVIRONMENT/DATABASE_URL/ATTACHMENTS_DIR/volume identical for all three
x-api-base: &api-base
  image: ulbi-tracker-api:${RELEASE:-latest}
  env_file: /etc/ulbi-tracker/ulbi-tracker.env
  environment: { ENVIRONMENT: production, DATABASE_URL: "sqlite+aiosqlite:////data/tracker.db", ATTACHMENTS_DIR: /data/attachments }
  volumes: [{ type: bind, source: "${TRACKER_DATA_DIR:-/var/lib/ulbi-tracker/data}", target: /data, bind: { create_host_path: false } }]
  security_opt: ["no-new-privileges:true"]
  logging: *log

services:
  migrate:
    <<: *api-base
    command: ["alembic", "upgrade", "head"]
    restart: "no"
  api:
    <<: *api-base
    build: ../api
    depends_on: { migrate: { condition: service_completed_successfully } }
    command: ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8100", "--workers", "1",
              "--proxy-headers", "--forwarded-allow-ips=*"]
    restart: unless-stopped
    healthcheck: { ...unchanged... }
  worker:
    <<: *api-base
    depends_on: { migrate: { condition: service_completed_successfully } }
    command: ["python", "-m", "src.worker"]          # exec form: Python is PID 1 and gets SIGTERM
    restart: unless-stopped
    stop_grace_period: 30s
    healthcheck:
      test: ["CMD", "python", "-m", "src.worker.health"]   # exit 0 when the heartbeat is < 60 s old
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 30s
```

- Today the api command is `sh -c "alembic upgrade head && uvicorn …"` [VERIFIED: deploy/compose.yml api.command]; ADR 0006 ("migrations in api container command") is superseded by the new ADR 0016. Keep `--workers 1` explicit.
- `migrate` and `worker` reuse the image built for `api`; `remote-install.sh` builds first (`$DC build`), so the tag exists locally at `up`. [ASSUMED: compose's default `pull_policy: missing` will not try to pull the locally built tag; add `pull_policy: never` on the two image-only services if a dry run shows a pull attempt]
- During `up`, compose runs `migrate` before recreating `api`, so the **old** api keeps serving while the migration runs; that is why migrations must stay additive (they are). `restart: "no"` + the daemon: on a host reboot only `api`/`worker` restart (daemon policies ignore `depends_on`), with the schema already migrated. [ASSUMED: compose v2 recreate ordering; verify with the deploy dry run]
- Dev: `docker-compose.dev.yml` still runs `alembic upgrade head && uvicorn --reload` [VERIFIED: docker-compose.dev.yml:8-9]; add the same `migrate` + `worker` (the worker without `--reload`), or document `python -m src.worker` in README.

`deploy/scripts/remote-install.sh` changes:
1. **Env keys, once:** the env file is written only on first deploy [VERIFIED: deploy/scripts/remote-install.sh "first deploy" block]. Append idempotently, generated on the box and never printed: `grep -q '^GITHUB_WEBHOOK_SECRET=' "$ENV_FILE" || printf 'GITHUB_WEBHOOK_SECRET=%s\n' "$(openssl rand -hex 32)" >>"$ENV_FILE"` (keeps 0600 root). Log only "added GITHUB_WEBHOOK_SECRET". `GITHUB_TOKEN`, `GITHUB_HOOK_ID`, `GITHUB_HOOK_SCOPE` are added by hand later (deploy/README).
2. **Snapshot before migrate:** keep the existing `snapshot_db.py` block before `$DC up -d` (`test_predeploy_snapshot.py` asserts `$DC build` < `snapshot_db.py` < `$DC up -d` and the block's flags [VERIFIED: api/src/tests/test_predeploy_snapshot.py:65-75]); only reword its comment ("`compose up` runs the one-shot `migrate` service first").
3. **After `up -d`:** `up` already fails when `migrate` exits non-zero (the dependency condition is unmet) — still print `$DC logs --tail 60 migrate` on failure; check `docker inspect -f '{{.State.ExitCode}}' ulbi-tracker-migrate-1` is `0`; keep the api health wait; add a worker health wait (`ulbi-tracker-worker-1`, up to ~120 s because of `start_period` 30 s + interval 30 s) that dies with `$DC logs --tail 60 worker`.
4. **Origin smoke:** an unsigned `POST /api/v1/github/webhook` through the UI's nginx must answer **401** (route present, secret loaded, fail-closed); 503 means the secret is missing → die.
5. `.github/workflows/ci.yml` api job gains a step `uv run pytest -m load -q src/tests/load` after "Tests" [VERIFIED: ci.yml api job ends with `uv run pytest -q`].

Hook wiring after the deploy (orchestrator/user, not code): set the hook secret from the box without echoing it (e.g. `ssh … 'sudo grep ^GITHUB_WEBHOOK_SECRET= /etc/ulbi-tracker/ulbi-tracker.env | cut -d= -f2-' | gh api -X PATCH repos/<o>/<r>/hooks/<id>/config -F secret=@-` or the GitHub UI), restrict the hook's events to `pull_request, pull_request_review, push, create, delete, check_suite, status` (ping is always sent), then redeliver the ping and expect 202.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Constant-time compare | `==` on hex strings | `hmac.compare_digest` | Timing oracle |
| Idempotent insert / claim | SELECT-then-INSERT | `sqlite_insert(...).on_conflict_do_nothing(index_elements=[...]).returning(...)` | Pattern library §6.2; unique index is the truth |
| Key regex | A new regex | `report_format.TICKET_KEY_IN_TEXT` | One boundary rule for reports and GitHub (D-11) |
| Week math / Friday 15:00 | Manual UTC offsets | `cycle_calendar` + `ZoneInfo(settings.TEAM_TZ)` | DST-safe; W53 handled |
| Status side effects | Setting `ticket.status` directly | `ticket_service.update_ticket` | Events, notifications, closed_at, cycle auto-add |
| Notification rows | `db.add(Notification(...))` in jobs | `log_event` / `notification_service.notify_user` | AST guard |
| HTTP mocking | monkeypatching httpx internals | `httpx.MockTransport` handler | Deterministic, no network |
| Scheduling | APScheduler / cron / sleep-until | `scheduled_runs` + tick | D-01, idempotent catch-up |

**Key insight:** GitHub gives at-least-once, unordered, non-retried delivery. All correctness comes from (a) dedupe on the delivery guid, (b) order-independent recompute over stored snapshots, and (c) a recovery path (reconcile + sweep). Each of those is a few lines on top of SQLite unique indexes; none needs a library.

## Common Pitfalls

### Pitfall 1: Signature over re-serialised JSON
**What goes wrong:** valid deliveries fail (proven: default `json.dumps` matched 0/15). **Avoid:** hash `raw` from the capped stream; no body parameter on the route. **Warning sign:** tests that post `json=` instead of `content=`. Tests must post signed `content=` bytes.

### Pitfall 2: Revert PR moves the reverted ticket
**What goes wrong:** `revert-1-feat/UL-1-first-branch` matches UL-1. **Avoid:** `is_revert` before key extraction, for PRs **and** for branch pushes with the `revert-` prefix.

### Pitfall 3: CI facts lost after merge into a non-default branch
**What goes wrong:** `check_suite` arrives after the merge with `pull_requests: []`. **Avoid:** match by `(repo, head_sha)` as well as PR numbers; ignore facts for a sha that is not the link's current head.

### Pitfall 4: "pending" CI from an empty combined status
**What goes wrong:** `GET /commits/{sha}/status` returns `state: pending` with `total_count: 0`; every PR without legacy statuses shows "CI running" forever. **Avoid:** only use the combined status when `total_count > 0`.

### Pitfall 5: Branch links duplicated by NULL in UNIQUE
**What goes wrong:** `UNIQUE(..., pr_number, ref)` lets identical branch rows in (NULL ≠ NULL). **Avoid:** partial unique indexes per kind.

### Pitfall 6: Backward move fights a person
**What goes wrong:** a PR closed unmerged, the member moves the ticket back to IN_REVIEW, the next CI or review delivery recomputes "closed unmerged → IN_PROGRESS" again. **Avoid:** allow the backward move only in the unit that observed the `open → closed (unmerged)` transition (`closed_unmerged_now`).

### Pitfall 7: Stale identity map in a long-lived worker session
**What goes wrong:** `SessionLocal` uses `expire_on_commit=False`; a session reused across ticks returns cached `Cycle` objects whose `status` is stale after the api closed the week, so `_close` (which checks `cycle.status == "closed"`) could run twice and double-carry tickets. **Avoid:** a fresh `async with session_factory()` per unit of work; never cache ORM objects between ticks. Two-process `ensure_current` is then safe: each call runs inside its own `BEGIN IMMEDIATE`, so the second process waits for the first commit and then finds nothing due; `uq_cycles_iso_week` and `uq_cycles_one_active` are the backstop [VERIFIED: api/src/models/cycle.py:52-62, api/src/services/cycle_service.py:297-320].

### Pitfall 8: Holding the write lock across GitHub calls
**What goes wrong:** every session holds the SQLite write lock for its whole transaction, even read-only ones [VERIFIED: api/src/core/db.py:3-8]; a 3 s GitHub call inside a session blocks the receiver, MCP and the UI, and anything waiting past `busy_timeout=5000` fails. **Avoid:** runners fetch first, then open short sessions; the MCP `link_pr` does `_actor` in one session, closes it, fetches, then writes in a second session (sequential, never nested — nested sessions deadlock on themselves).

### Pitfall 9: System user leaks into rosters
**What goes wrong:** `github` is an active `member`, so the Friday report says "7/8 submitted" forever and team status shows a "GitHub" person. **Avoid:** the inventory table above, with a test per path.

### Pitfall 10: Timeline spam
**What goes wrong:** every `check_suite`/`check_run`/`workflow_*` delivery writes a `GIT_LINK` event on every linked ticket. **Avoid:** write `GIT_LINK` only when something changed (new/removed link, PR state, review_state, ci_state transition); store `workflow_*`, `check_run`, `label` as `ignored`.

### Pitfall 11: Live sandbox moves real tickets
**What goes wrong:** the sandbox repo is in the org, so once the production receiver has the secret, its `UL-1…UL-11` branches and PRs move the **real** UL-1…UL-11. **Avoid:** before pointing the sandbox hook at the real secret, delete the sandbox's old `UL-*` branches and verify with a dedicated smoke-test ticket's key only (create it, run the scenario, then set it WONTFIX).

### Pitfall 12: Russian plural in hints
**What goes wrong:** "ждёт ревью 3 дня" vs "1 день", "5 дней", "11 дней". **Avoid:** a small pure `ru_days(n)` in `report_format` with tests for 1, 2, 5, 11, 21, 22, 25.

## Code Examples

### Idempotent inbox insert
```python
# Source: Context7 /sqlalchemy/sqlalchemy/rel_2_0_55 (sqlite Insert.on_conflict_do_nothing, RETURNING)
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

async def enqueue(db: AsyncSession, row: dict) -> bool:
    stmt = (
        sqlite_insert(GithubDelivery)
        .values(**row)
        .on_conflict_do_nothing(index_elements=[GithubDelivery.delivery_id])
        .returning(GithubDelivery.id)
    )
    return (await db.execute(stmt)).scalar_one_or_none() is not None   # None → duplicate
```

### Signed fixture post in tests
```python
def signed(fixture: dict, secret: str) -> tuple[bytes, dict]:
    raw = json.dumps(fixture["payload"], separators=(",", ":"), ensure_ascii=False).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {"X-GitHub-Event": fixture["event"], "X-GitHub-Delivery": fixture["guid"],
                 "X-Hub-Signature-256": sig, "Content-Type": "application/json"}

raw, headers = signed(load("pull_request_opened_draft"), TEST_SECRET)
r = await client.post("/api/v1/github/webhook", content=raw, headers=headers)
assert r.status_code == 202 and r.json() == {"status": "queued"}
```

### GitHub client (token never logged)
```python
class GitHubClient:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url="https://api.github.com", timeout=10.0, transport=transport,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ulbi-tracker"},
        )
    async def get_pull(self, repo: str, number: int) -> dict:
        r = await self._http.get(f"/repos/{repo}/pulls/{number}")
        _raise_for(r)      # 401 → github_token_rejected, 403/429 rate → github_rate_limited, 5xx/timeout → github_unavailable
        return r.json()
```
`repo` must come from our own validated data (`owner/name` regex), never from a user URL string spliced into the path unchecked; `logging.getLogger("httpx").setLevel(logging.WARNING)` in the worker/api.

### `link_pr` URL parsing (SSRF-proof)
```python
PR_URL = re.compile(r"^https://github\.com/(?P<owner>[A-Za-z0-9-]{1,39})/(?P<repo>[A-Za-z0-9._-]{1,100})/pull/(?P<n>[0-9]{1,7})/?$")
m = PR_URL.match(url.strip())
if not m or m["owner"].lower() != settings.GITHUB_ORG.lower():
    raise UnprocessableError("invalid_pr_url", "Give a pull request URL from the team's GitHub org.")
# the tracker then calls only https://api.github.com/repos/{owner}/{repo}/pulls/{n}; the user URL is never fetched
```

## Recommended test fixtures (copy from the scratchpad, trimmed)

Source dir: `/private/tmp/claude-501/-Users-soadap-Library-Mobile-Documents-com-apple-CloudDocs-Developer-ulbitv/fb3149e1-d8b9-474a-a263-6f3beaaf3c42/scratchpad/gh/fixtures/` (format `{event, action, guid, delivered_at, payload}`, no signature headers). Copy into `api/src/tests/fixtures/github/<name>.json`. Trim with a one-off script: keep the keys listed in "Payload fields the parser needs" plus `repository.{id,name,full_name,private,owner.{login,id,type},default_branch,html_url}` and `organization.login`; replace every `soadap@gmail.com` (23 occurrences) with `2744130+soadap@users.noreply.github.com`; keep **one** fixture untrimmed (`pull_request_opened_draft`) to prove `extra="ignore"` copes with the full real shape. Data is sandbox-only; the only login is `soadap`.

| Target name | Source file | Covers |
|---|---|---|
| `ping` | `2026-11-08T001847.617Z_ping.json` | ping → ignored, 202 |
| `push_branch_created` | `2026-11-08T001916.561Z_push.json` | branch drives IN_PROGRESS; commit keys |
| `create_branch` | `2026-11-08T001916.665Z_create.json` | duplicate branch signal is a no-op |
| `push_branch_created_no_commits` | `2026-11-08T001920.291Z_push.json` | multi-branch push (commits=0) |
| `pull_request_opened_draft` (untrimmed) | `2026-11-08T001924.371Z_pull_request_opened.json` | draft → IN_PROGRESS; `closes UL-6` drives, `UL-7` links |
| `pull_request_ready_for_review` | `2026-11-08T001934.118Z_pull_request_ready_for_review.json` | IN_REVIEW |
| `pull_request_converted_to_draft` | `2026-11-08T001938.299Z_pull_request_converted_to_draft.json` | no backward move |
| `push_forced` | `2026-11-08T001946.749Z_push.json` | forced push |
| `pull_request_synchronize` | `2026-11-08T001948.323Z_pull_request_synchronize.json` | head_sha change resets CI |
| `pull_request_edited_title` | `2026-11-08T001953.271Z_pull_request_edited.json` | new key UL-8 |
| `pull_request_review_commented` | `2026-11-08T001955.808Z_pull_request_review_submitted.json` | commented = no review change; older embedded `updated_at` |
| `check_suite_success` | `2026-11-08T001935.295Z_check_suite_completed.json` | CI success with `pull_requests [1]` |
| `push_default_branch_squash` | `2026-11-08T002029.409Z_push.json` | commit keys on main ignored |
| `pull_request_closed_merged` | `2026-11-08T002029.703Z_pull_request_closed.json` | DONE |
| `delete_branch` + `push_branch_deleted` | `2026-11-08T002030.348Z_delete.json`, `2026-11-08T002030.38Z_push.json` | branch gone after DONE (no change) |
| `pull_request_opened_revert` | `2026-11-08T002047.653Z_pull_request_opened.json` | revert links + flags, never drives |
| `push_revert_branch` | `2026-11-08T002046.258Z_push.json` | `revert-` branch never drives |
| `pull_request_opened_lowercase_title` | `2026-11-08T002055.932Z_pull_request_opened.json` | `ul-9` in title drives; branch has no key |
| `check_suite_failure` | `2026-11-08T002104.642Z_check_suite_completed.json` | CI failure notifies assignees |
| `pull_request_closed_unmerged` | `2026-11-08T002141.298Z_pull_request_closed.json` | IN_REVIEW → IN_PROGRESS on the transition |
| `pull_request_opened_into_develop` / `pull_request_closed_merged_develop` | `2026-11-08T002151.661Z_pull_request_opened.json`, `2026-11-08T002159.648Z_pull_request_closed.json` | never DONE |
| `check_suite_success_no_prs` | `2026-11-08T002200.283Z_check_suite_completed.json` | match by head_sha |
| `pull_request_reopened` | `2026-11-08T002204.124Z_pull_request_reopened.json` | forward again |
| `check_run_created` | `2026-11-08T001929.049Z_check_run_created.json` | stored `ignored` (noise) |

Synthetic (hand-written from the real shapes): `pull_request_review_requested` (requested_reviewers `[{login, id}]`), `pull_request_review_approved`, `pull_request_review_changes_requested`, `pull_request_review_dismissed`, `status_failure`, `pull_request_opened_fork`, `pull_request_opened_bot` (`user.type: "Bot"`), `push_other_owner` (`repository.owner.login: "someone-else"`), `push_tag` (`refs/tags/v1`).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Migrations in the api container command (ADR 0006) | One-shot `migrate` service + `service_completed_successfully` | This phase (ADR 0016) | api and worker never race a migration |
| Lazy cycle close on reads only (ADR 0014) | Worker also drives `ensure_current` every tick; lazy call stays | This phase | Weeks close on time even when nobody opens the app |
| One-shot init service | Compose `pre_start` exists in newer Compose | Compose v5 docs | Not used: the migration is shared by two services (docs say one-shot "still has its place") |
| `X-GitHub-Api-Version: 2022-11-28` only | `2026-03-10` also supported | 2026 | Stay on 2022-11-28 (observed shapes); supported until 2028-03-10 |

**Deprecated/outdated:** `X-Hub-Signature` (sha1) — still sent, never use it.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Webhook review states are lowercase `approved / changes_requested / commented / dismissed` | Event matrix, Pattern 5 | Wrong review badge; mitigated by `.lower()` and synthetic fixtures |
| A2 | check_suite conclusion vocabulary (`timed_out`, `action_required`, `startup_failure`, `neutral`, `skipped`, `cancelled`, `stale`) | Pattern 5 | Unknown values map to `none`; low risk |
| A3 | Fine-grained PATs cannot be granted a "Checks" permission, so `GET …/check-suites` may 403 for the recommended token | Permissions, Reconcile | Reconcile CI refresh falls back to stored CI state (or `GET /repos/{o}/{r}/actions/runs?head_sha=` with Actions read); webhooks still deliver CI live |
| A4 | GitHub username rule (≤ 39 chars, alnum + single hyphens, no leading/trailing hyphen) | Identity | A rare legacy login rejected; loosen the regex if reported |
| A5 | Compose recreate order keeps the old api serving while `migrate` runs; image-only services do not try to pull | Compose | Verify with `deploy.sh --dry-run` / first deploy; add `pull_policy: never` if needed |
| A6 | Cloudflare Free Bot Fight Mode cannot be skipped by a WAF rule | Cloudflare | Only matters if someone turns BFM on |
| A8 | `pytest -m load` on the command line overrides an `addopts = "-m 'not load'"` default (last `-m` wins) | Validation | If not, use a `RUN_LOAD=1` env gate in `load/conftest.py` |
| A9 | python:3.12-slim ships SQLite ≥ 3.35 (RETURNING) | Code examples | Add a one-line test asserting `sqlite3.sqlite_version_info >= (3, 35)`; local is 3.54.1 |

## Open Questions (RESOLVED)

1. **Ticket-less reminder vs NOT NULL `notifications.event_id`.** RESOLVED: batch-rebuild `notifications` in 0012 (nullable `event_id`, new `link`, CHECK tying NULL event to `report_reminder`); response `event` optional. No new table, no fake events.
2. **D-10's event list vs reality.** RESOLVED: keep D-10's list; handle `create`/`delete` idempotently as duplicates of `push`; store `check_run`, `workflow_run`, `workflow_job`, `label` and every other event as `ignored` (no payload). CI "pending" comes from a head-sha change on a PR that had CI before, not from `check_run`.
3. **REST shape for the handle + invite.** RESOLVED: follow the approved UI-SPEC — `github_login` + `send_invite` on `POST /users` and `PATCH /users/{id}` (lead-only fields), additive `invite` in the responses; the invite call runs after the handle commit.
4. **Resync all: synchronous or job.** RESOLVED: synchronous with bounded concurrency (4) and a ~40 s budget returning `incomplete: true` when cut short; the nightly reconcile finishes. Matches U32 and nginx's 60 s.
5. **ON CONFLICT vs SELECT-then-INSERT for links.** RESOLVED: partial unique indexes per kind + `on_conflict_do_update(index_where=…)` (pattern library §6.2).
6. **Live verification safety.** RESOLVED: delete the sandbox's old `UL-*` branches before enabling the real secret; use one dedicated smoke-test ticket; no repo allowlist setting.
7. **Where the reconcile loop lives.** RESOLVED: `src/worker/runners.py` (adapter, commits per ticket), called by REST, CLI, MCP and the worker; `github_service` stays flush-only and offline.
8. **Commit closing keywords and the PR.** RESOLVED: a commit closing keyword drives the branch link; a PR inherits driving tickets from branch links on the same repo + head ref.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (api venv) | tests, worker | ✓ | 3.13.18 locally (project requires ≥ 3.12; image 3.12) | — |
| SQLite (Python) | RETURNING, partial indexes | ✓ | 3.54.1 locally | — |
| httpx | GitHub client | ✓ | 0.28.1 (locked, dev extra today) | stdlib urllib |
| Docker / Compose | local stack run of the load test (optional), deploy | ✓ | Docker 29.9.2, Compose v5.6.1 | in-process load test only |
| gh CLI | sandbox checks, hook config | ✓ | 2.103.3; token scopes `admin:org, gist, read:packages, repo, workflow` (no `admin:org_hook`) | repo-level hook |
| uv / uvx | lock update, ruff | ✓ | 0.13.5 | — |
| Node | UI codegen/tests | ✓ | 26.13.0 | — |
| Production `GITHUB_TOKEN` | reconcile fetch, sweep, invites | ✗ (by decision D-24) | — | recompute-only resync; invites hidden; sweep off |
| Org hook | org-wide deliveries | ✗ (needs `admin:org_hook`) | — | repo hook per repo (works today) |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** production `GITHUB_TOKEN`, org hook (both documented switches).

## Validation Architecture

`workflow.nyquist_validation` is `false` in `.planning/config.json`; the section is included because the orchestrator asked for the per-requirement test map.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8 + pytest-asyncio 1.4.0 (`asyncio_mode = "auto"`), httpx ASGITransport, time-machine 3.5.1 [VERIFIED: api/pyproject.toml, api/uv.lock] |
| Config file | `api/pyproject.toml` `[tool.pytest.ini_options]` — add `markers = ["load: concurrency load test (run with -m load)"]` and `addopts = "-m 'not load'"` |
| Quick run command | `cd api && .venv/bin/python -m pytest -q src/tests/test_github_parser.py src/tests/test_github_recompute.py -x` |
| Full suite command | `cd api && .venv/bin/python -m pytest -q` then `.venv/bin/python -m pytest -m load -q src/tests/load` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| GH-01 | valid signature → 202 queued; same guid → 202 duplicate, one row; wrong/missing signature → 401, no row; no secret → 503; > 5 MB → 413; form content type → 415; route has no limiter and is in `ALLOWED_FOR_PENDING` | integration (ASGI) | `pytest src/tests/test_github_webhook.py -x` | ❌ Wave 0 |
| GH-01 | redelivered + replayed body under a new guid changes nothing twice (recompute idempotent) | integration | `pytest src/tests/test_github_webhook.py -k replay` | ❌ |
| GH-03 | parser: keys from branch/title/closing body; body-only links; lowercase; `UL-1` vs `UL-12`; revert first; fork/bot/other owner; tags ignored; default-branch commit keys ignored | unit (pure, fixtures) | `pytest src/tests/test_github_parser.py` | ❌ |
| GH-03/04 | `desired_status` table (≥ 30 rows: each precedence rule, every guard, multi-PR DONE wait, merged into develop, closed-unmerged transition gate, replay no-op) | unit (pure) | `pytest src/tests/test_github_recompute.py` | ❌ |
| GH-03/04 | full scenario replay of the sandbox fixtures in order **and** shuffled → same final statuses; events carry `source: github`, delivery id | integration (worker tick) | `pytest src/tests/test_github_scenarios.py` | ❌ |
| GH-02 | handle set/clear (lead only, member 403 even on self), `github_login_invalid/taken`, id bound on first delivery, rename refresh, login change clears id; invite outcomes via MockTransport (invited/already_member/failed reasons), handle saved when invite fails, no network inside a txn | integration | `pytest src/tests/test_github_identity.py` | ❌ |
| GH-07 | unmapped author moves ticket credited to `github`; unmapped row upserted (bots skipped); suggestions (exact, prefix, Levenshtein ≤ 2, top 3); map/dismiss lead-only; system user excluded from every path in the inventory; login/token/CLI refusals | integration | `pytest src/tests/test_github_system_user.py` | ❌ |
| GH-05 | `GET /tickets/{ref}/development` shape; list/board `pr` summary in one query; MCP `ticket_dev_status` wraps titles/refs/logins in `<untrusted-data>`; `history_payload` wraps `GIT_LINK` text | integration | `pytest src/tests/test_github_development.py src/tests/test_mcp_github.py` | ❌ |
| GH-06 | reconcile one/all with MockTransport (snapshots refreshed, recompute, budget → `incomplete`), no-token mode; sweep picks only failed, unseen, not-recent guids, ≤ 20; CLI `github-reconcile` | integration | `pytest src/tests/test_github_reconcile.py` | ❌ |
| REP-05 | Friday job due at 15:00 MSK (time-machine), runs once (UNIQUE), catch-up Sat/Mon for current/previous only, retry ≤ 3, reminders to non-submitted members only, leads skipped, bell row with no event renders | integration | `pytest src/tests/test_worker_scheduler.py src/tests/test_report_reminder.py` | ❌ |
| REP-06 | draft «Что сделано» lines get `(PR #12)`; hints "PR #12 ждёт ревью N дня/дней", "PR #14: CI падает"; determinism (two builds identical) | integration | `pytest src/tests/test_reports_github_facts.py` | ❌ |
| PLAT-06 | worker tick drains inbox, runs `ensure_current`, writes heartbeat; one failing delivery recorded, loop continues; SIGTERM → exit 0 (subprocess); compose structure (migrate one-shot, `service_completed_successfully` on api + worker, api command has no alembic, `--workers 1`, worker exec form, healthcheck, no ports); remote-install order + bash -n | unit/integration/static | `pytest src/tests/test_worker_loop.py src/tests/test_compose_worker.py src/tests/test_predeploy_snapshot.py` | ❌ / ✅ (snapshot test exists) |
| PLAT-06 | migration 0012 upgrade from 0011 state keeps rows, triggers, notification indexes; downgrade; `alembic check`; one head | migration | `pytest src/tests/test_migrations.py -k 0012` | ✅ file, ❌ cases |
| PLAT-05 | load test (below) + two negative controls | load | `pytest -m load -q src/tests/load` | ❌ |
| MCP | 25 names locked; guide lists both; `link_pr` not auto-approved; `link_pr` preview by default, org-only URL, `invalid_pr_url` | unit | `pytest src/tests/test_mcp.py src/tests/test_mcp_setup_doc.py` | ✅ (update 23 → 25) |

### PLAT-05 load test shape
- **DB:** a temp file DB built by running `alembic upgrade head` in a subprocess (the real schema, triggers included), engines from `make_engine(url)` (production PRAGMAs, BEGIN IMMEDIATE). The app's `get_db` is overridden to a session factory on that file; MCP-equivalent writers call services with their own engines (MCP tools open `SessionLocal` directly, not `get_db`).
- **Load for ~20 s:** 5 writer tasks looping create ticket → status change → comment → take → report save, each its own commit; a 50-delivery burst of signed fixture bodies (rewritten to reference the writers' real ticket keys) through the real receiver via ASGITransport, in concurrent batches; the worker as a **separate OS process** (`python -m src.worker` with `DATABASE_URL` pointing at the file and `WORKER_TICK_SECONDS=0.2`) draining the inbox, plus one in-process scheduled `friday_drafts` run at a frozen Friday 15:05; 3 reader tasks hitting team status, my work and the ticket list.
- **Assertions:** no task raised `OperationalError`; the worker process log has no `database is locked`; all 50 deliveries end `done`; every write completed in < 5 s (busy_timeout ceiling); ticket statuses match the scenario's expected final states.
- **Negative control A (proves BEGIN IMMEDIATE matters):** two engines **without** the begin listener (plain deferred transactions) interleaved deterministically with asyncio events: both `SELECT`, both `UPDATE` → one raises `database is locked` at once (SQLite's deadlock avoidance ignores busy_timeout for a read→write upgrade). Assert it raises. `test_sqlite_txn.py` already has the positive twin [VERIFIED: api/src/tests/test_sqlite_txn.py:21-48].
- **Negative control B (proves "no network in a transaction" matters):** writer 1 opens a production session, writes, then `await asyncio.sleep(6)` before commit (a fake GitHub call); writer 2 must fail with `database is locked` after `busy_timeout` (5 s). Assert it raises. Keep both controls under `@pytest.mark.load` (B takes ~6 s).

### Sampling Rate
- **Per task commit:** the quick command for the touched module + `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`
- **Per wave merge:** full suite + `-m load`; contract export + codegen when routes changed
- **Phase gate:** full suite, load suite, `alembic upgrade head` on an empty DB + `alembic check`, UI vitest/lint/build, then `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `api/src/tests/fixtures/github/` (trimmed real + synthetic fixtures) and a `signed()` helper in `api/src/tests/github_helpers.py`
- [ ] `conftest._truncate` gains the 4 new tables; a `github_user` fixture; a `fake_github` MockTransport fixture; a `heartbeat_path` tmp fixture
- [ ] `api/src/tests/load/__init__.py`, `load/conftest.py` (file DB via alembic), marker + addopts in `pyproject.toml`
- [ ] CI step `uv run pytest -m load -q src/tests/load`

## Security Domain

`security_enforcement: true`, ASVS level 1, block on high [VERIFIED: .planning/config.json].

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V1 Architecture | yes | Public write path isolated to one route; api/worker share only the DB |
| V2 Authentication | yes | Webhook authenticated by HMAC-SHA256 shared secret (≥ 32 chars, production guard), fail-closed; `github` system user cannot authenticate (login, JWT, API token, MCP all refuse `is_system`) |
| V3 Session Management | no new sessions | — |
| V4 Access Control | yes | Lead-only resync/status/jobs/unmapped/handle/invite checked in services (`require_lead` first); MCP `link_pr` attributed to the token owner, preview by default; matrices updated |
| V5 Input Validation | yes | Raw-body cap 5 MB (Content-Length + streaming); header regexes; Pydantic narrow models `extra="ignore"`; key ids capped; PR URL regex + org check; login regex |
| V6 Cryptography | yes | stdlib `hmac`/`hashlib` only; `compare_digest`; secret generated on the box with `openssl rand -hex 32` |
| V7 Error Handling & Logging | yes | Never log payloads, signatures, tokens or the secret; sanitise logged header values; `hide_input_in_errors=True` already on Settings [VERIFIED: api/src/core/config.py:28] |
| V8 Data Protection | yes | `GITHUB_TOKEN` only in the 0600 env file; status endpoint exposes `token_configured: bool`, never the value; fixtures scrubbed of e-mail |
| V10 Malicious Code / V12 Files | n/a | — |
| V13 API | yes | 202 within milliseconds; ignored events stored without payload; delivery ids exposed as strings |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Forged webhook moves tickets | Spoofing / Tampering | HMAC over raw bytes, `compare_digest`, 401 before any DB work; 503 when unconfigured; short-secret production guard |
| Replay of a captured delivery | Tampering / Repudiation | UNIQUE `delivery_id` → `duplicate`; HMAC does not cover headers, so a body replayed under a new guid is reprocessed — harmless because recompute is idempotent and snapshots are staleness-checked; TLS end to end (Cloudflare origin cert) |
| Oversized / slow body | DoS | 5 MB cap while streaming (413); no rate limit needed because forged requests cost one HMAC and no DB write; Cloudflare DDoS L7 in front |
| Inbox flood with valid-looking events (`*` hook) | DoS | Ignored events stored without payload, pruned; recommend narrowing hook events |
| Payload text injection into UI | Tampering (XSS) | React text only, links only for `https://github.com/` URLs (U14), no avatars (CSP `img-src 'self' blob:`) |
| Payload text injection into MCP (prompt injection) | Tampering | `untrusted()` around PR titles, bodies, refs, logins in `ticket_dev_status`, `link_pr` previews and `history_payload` for `GIT_LINK` |
| Log forging via titles/headers | Repudiation | `_clean`-style single-line truncation; never log bodies |
| SSRF via `link_pr` URL | SSRF | Never fetch the user URL; strict regex + org check; fixed base `https://api.github.com`; path parts from the regex groups |
| Token leakage | Information disclosure | Token in a header (not URL); httpx logger at WARNING; GitHub error bodies not echoed with headers; token never in DB, logs, API or docs |
| Privilege via system user | Elevation | `is_system` refused by login/token auth, lead admin routes and CLI recovery (`system_user`); excluded from assignment and mentions |
| Automation abuse by an org member (e.g. a branch named after someone else's ticket) | Tampering | Only org repos; fork/bot PRs link only; BLOCKED/WONTFIX/IDEA/DONE untouched; every automated change attributed and visible in history with the PR/branch reference |

## Sources

### Primary (HIGH confidence)
- Sandbox deliveries for `ulbi-project-group-12/tracker-webhook-sandbox` hook 708789661 (orchestrator run 2026-11-08 UTC; matrix, scenario log, delivery detail incl. response headers; HMAC recomputation this session)
- `gh api` this session: `repos/…/hooks/708789661/deliveries` (+ detail, Link/scopes headers), `pulls/1`, `pulls/1/reviews`, `commits/{sha}/check-suites`, `commits/{sha}/status`, `branches/{branch}`
- Codebase files read this session (paths and line ranges inline above)
- Context7 `/sqlalchemy/sqlalchemy/rel_2_0_55` (SQLite `on_conflict_do_nothing`, RETURNING upsert); `/websites/docker_compose` (startup order, `service_completed_successfully`, one-shot vs `pre_start`)

### Secondary (MEDIUM confidence — official docs via WebFetch)
- https://docs.github.com/en/webhooks/webhook-events-and-payloads (create/delete/push limits, 25 MB cap, actions)
- https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks (10 s, delivery guid same on redelivery)
- https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries (no automatic redelivery)
- https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/redelivering-webhooks (3 days, who can redeliver)
- https://docs.github.com/en/rest/repos/webhooks (deliveries list/redeliver params and codes)
- https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens
- https://docs.github.com/en/rest/orgs/members (invitations, membership check)
- https://docs.github.com/en/rest/checks/suites
- https://docs.github.com/en/organizations/managing-programmatic-access-to-your-organization/setting-a-personal-access-token-policy-for-your-organization
- https://docs.github.com/en/rest/about-the-rest-api/api-versions (via WebSearch)

### Tertiary (LOW confidence)
- Training knowledge for items A1–A9 in the Assumptions Log

## Metadata

**Confidence breakdown:**
- Event matrix, payload/REST shapes, HMAC, Cloudflare path: HIGH — observed on real GitHub deliveries and API calls
- Codebase seams (db, update_ticket, notifications schema, system-user paths, test locks): HIGH — read this session with line ranges
- GitHub permission tables and limits: MEDIUM — official docs
- Compose recreate/pull behaviour, review/conclusion vocabularies: LOW/MEDIUM — flagged A1, A2, A5

**Research date:** 2026-11-07
**Valid until:** 2026-12-07 (GitHub webhook formats are stable; re-check fine-grained PAT permissions if a token is provisioned later)
