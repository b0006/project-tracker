# Phase 12: PR Digest - Research

**Researched:** 2026-11-25
**Domain:** GitHub webhook snapshot store + worker job + Telegram outbox (generic publications)
**Confidence:** HIGH for the in-repo mechanics (every claim below was read in this session); MEDIUM for the design choices marked "Recommend" (they are reasoned, not pre-approved).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01: Recipient (LOCKED, the lead).** Only leads (active, non-system, role `lead`), privately. With Telegram not linked or DMs off, the bell still shows it (if the bell route is chosen, D-05).
- **D-02: Content (LOCKED, the lead: "New + waiting for review").** Two sections:
  - **New** — PRs of the org opened since the recipient's previous digest (by `created_at`), excluding PRs authored by the recipient's own GitHub account (`users.github_user_id` / `github_login`), excluding bot authors; drafts included and marked `draft`.
  - **Waiting for review** — open, not draft, whose latest review decision is neither approved nor changes requested (no review yet, or only comments), excluding the recipient's own PRs; each with its age (since it was opened or last marked ready).
  Rows: `repo#number title — author (age)`; capped (e.g. 10 per section, then "…and N more") with a link to the PR list on GitHub or the tracker's `/github` page.
- **D-03: When to send (recommended).** Hourly, and only when something is new since the recipient's previous digest: a PR in New, or a PR that entered Waiting since then. Otherwise nothing is sent (no repeated identical lists). Each digest still shows the whole Waiting list when it is sent.
- **D-04: Storage (recommended; migration 0024).** A new table of PR snapshots keyed by (repo, number): title, author login/id and bot flag, state (open/closed/merged), draft, requested reviewers, a derived review decision (from `pull_request_review` events), `created_at`, `updated_at` (GitHub's, for ordering: a stale delivery never overwrites a newer snapshot), `ready_at`, url. Written only by `github_service` from the same parsed snapshots that feed `ticket_git_links` (one writer, in the inbox transaction), and by the reconcile. Pruned for PRs closed more than N days. Create-table only; no change to `tickets`, `comments` or `ticket_git_links`.
- **D-05: Delivery (recommended, the researcher confirms).** Through the bell: a new event-less reason (e.g. `pr_digest`) written by `notify_user` … Alternative if the rebuild is judged too heavy: a new `outbound_telegram` kind queued by the job (like team-report parts) — the researcher weighs both and the planner records the choice in ADR 0030.
- **D-05 revised:** because a channel post cannot come from the per-user bell, the digest is delivered through the **publication path** (topic → subscriptions → outbound rows), not through a new bell reason; therefore no `notifications` rebuild is needed. The lead's DM subscription to `pr_digest` is created/ensured for active leads (and dropped when a user stops being an active lead or unlinks). Keep ADR 0023's guarantees for DMs: quiet hours, one-a-minute interval, retries, expiry, unlink on 403. ADR 0030 records that publications are a second DM source beside the bell (a deliberate deviation from "the bell is the source"), scoped to topic subscriptions.
- **D-06: Per-recipient state.** The digest remembers, per lead, the time (or the PR id watermark) of the last digest and the set of PRs that were in Waiting, so D-03's "something new" is exact across restarts (a small table or columns; part of migration 0024).
- **D-07: Settings.** `PR_DIGEST_ENABLED` (default true), optionally `PR_DIGEST_INTERVAL_MINUTES` (default 60; the job runs hourly). Names only in docs.
- **D-08: Safety.** PR titles, logins and repo names are people-written: neutralise like other DMs (HTML escape for the DM digest renderer; `@` handling as the bell/DM path does today). Only `https://github.com/<org>/…/pull/<n>` links. Logs carry counts and codes only. No GitHub call; no token needed.
- **D-09: No REST/MCP change** unless the bell payload type needs a schema addition for the UI to render the new reason (then OpenAPI + codegen; …). The `/github` Scheduled jobs card lists "PR digest".
- **D-10: Language.** English copy, like every DM.
- **D-11: Real-Telegram check** only with the lead's yes (same dev-bot setup as Phase 10's pending 10-07); automated tests use the fake transport.
- **D-12: Destinations and topics, generic now (LOCKED intent, the lead).** The digest must not be hard-wired to "a lead's DM". Model the bot's outgoing publications as **topics** (today one: `pr_digest`; later e.g. `releases`, `ticket_done`, `weekly_report`) delivered to **destinations** (today: a lead's private chat; later: the bound team chat, a Telegram **channel**, a forum topic). Phase 12 creates the generic schema in migration 0024 so that a later channel is only: a bind flow for a channel (ADR 0023 deferred channels: bot as channel admin, `channel_post` updates) plus rows, **no schema migration**. Concretely (researcher/planner refine): a destinations table (kind `user_dm | team_chat | channel`, CHECK already allowing `channel`; a reference to the user or the chat binding; never exposing chat ids), a subscriptions table (destination × topic, enabled, per-subscription state such as the last-sent watermark/fingerprint used by D-03/D-06), and the outbound queue able to carry a publication for any destination kind (reuse `outbound_telegram` with a generic kind if its columns allow, or add the needed nullable columns now). The renderer and the "send only when something is new" rule are per topic; the delivery rules (quiet hours apply to DMs; channels/team chat follow the team-report rules) are per destination kind.
- **D-13: No UI for subscriptions in this phase** (the lead's subscription is automatic); the schema and service API leave room for a later Settings/`/github` control and a channel bind. `PR_DIGEST_ENABLED=false` disables the topic.

### Claude's Discretion
Table and job names, caps, the exact "Waiting" decision rule from review events, the digest layout, whether reconcile also feeds the store when there is no token (it doesn't run then).

### Deferred Ideas (OUT OF SCOPE)
- Digests for members (their own review queue), the team chat, a per-user schedule, filters by repo.
- (Phase Boundary, out of scope) any new GitHub API call or token requirement; per-repo filters or settings UI; MCP tools; changes to how tickets move; review automation.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PRD-01 | Every org PR the webhook (or the nightly reconcile) delivers is stored as one snapshot row, linked to a ticket or not; idempotent, never moved backwards; deploy-safe migration | §1 "PR snapshot store": one writer `github_service.record_pr_snapshot` / `record_pr_review`, called at the top of `apply_pr_snapshot` and `apply_review_fact` and in `apply_discovered`'s early return; stale guard on `gh_updated_at`; migration 0024 shape |
| PRD-02 | Hourly job: New + Waiting, sent only when something is new | §4 "The digest job": `pr_digest` DB job, TEAM_TZ hour period `h:<YYYY-MM-DDTHH>`, per-subscription `committed`/`inflight` state, pure selection in `core/pr_digest.py` |
| PRD-03 | Only active leads with linked Telegram + DMs on; DM rules; neutralised text; counts-only logs; `PR_DIGEST_ENABLED=false` | §2/§3: publication rows are `kind='dm'` rows with `destination_id`+`topic`, so `claim_next_dm`/`record_dm` give quiet hours, interval, retries, expiry, unlink on 403; §5 rendering. **Note:** PRD-03's text and ROADMAP criterion 3 still say "bell → DM path"; D-05 revised replaced that. The planner should reword PRD-03 to "through the publication path with the DM rules" |
| PRD-04 | `/github` jobs card; no REST/MCP change; docs | §6: `jobCopy.ts` entry only; `off_reason` `turned_off` already exists in the schema, so no OpenAPI change; §7 docs list |
| PRD-05 | Full suites green; UAT on fake transport; real check only with yes | §8 Validation Architecture, plan 12-06 |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Binding directives this phase touches (from `./CLAUDE.md`; `.claude/CLAUDE.md` is generated and loses to it):

- **Exactly one worker; new background work is a `JOBS` entry claimed in `scheduled_runs`.** No scheduler in the FastAPI lifespan.
- **No network call inside a transaction.** The digest job makes none (it only queues rows); the send stays in the worker's Telegram send step.
- **Only the worker talks to Telegram** (`integrations/telegram_client.py` imported only under `src/worker/`, `test_layering.py`, transitively).
- **Telegram code never writes notifications**; `notify_user` only for the eight event-less reasons. This phase adds no reason and does not touch `notifications`.
- **The bot token is never logged; chat ids are never returned by any route or MCP tool.**
- **The system user is excluded by `is_system`, never by username.**
- **Adapters commit, services only flush.** A DB job runs inside the scheduler's claim transaction and only flushes.
- **One writer per table** pattern (locked by `test_layering.py` for several tables): the new PR table gets one writer in `github_service`.
- **GitHub moves tickets only through `github_service.recompute`** — the PR store must not change that path.
- **Migrations deploy-safe and data-preserving; never batch `tickets` or `comments`.** A batch rebuild is allowed only on tables with no FTS, no triggers (and, per `_docs/MIGRATIONS.md`, nothing referencing them). Next revision `0024_<slug>.py`. Migrations run in the one-shot `migrate` service while the previous release keeps serving.
- **Contract:** after a route/schema change, export OpenAPI + codegen. (This phase needs none — see §6.)
- **No secrets in the repo or docs; env var names only.**
- **FSD import direction in `ui/src`**; slices only through `index.ts`.
- **Supply-chain rule:** no new dependency is needed (none proposed).
- **Workflow (CONTEXT note):** stay on `feat/pr-digest`; add files by explicit path only (iCloud `* 2.md` duplicates in the tree); nothing merged into `main` without the lead's yes.
- **Russia reachability / anti-Jira:** Telegram is an add-on; no configuration surface added beyond one env switch.

## Summary

The repo already has everything the digest needs except a store of PRs that name no ticket and a way to send something that is not a bell notice. PR snapshots are parsed for every handled org delivery (`github_parser.parse_delivery`), and `github_service.apply_parsed` already resolves the author for every PR, but the snapshot is written only into `ticket_git_links` rows of tickets it names — a PR that names no `UL-n` leaves no trace. The cleanest single writer is a new `github_service.record_pr_snapshot` called as the first statement of `apply_pr_snapshot` (which the webhook PR path, the webhook review path's embedded PR, the reconcile and the discovery all go through), plus `record_pr_review` at the top of `apply_review_fact`, plus one call in `apply_discovered`'s "names no ticket" early return. The review decision reuses the existing pure `review_state_for`: "Waiting" is exactly `review_state == 'review_required'` (open, not draft, no approval, no changes requested; comments and dismissals count for nothing).

For delivery, the existing outbox already contains the precedent: the operator's test DM is a `kind='dm'` row with no notification (`dedupe_key` `t:<hex>`) that rides the full DM claim path. A `pr_digest` publication to a lead's private chat should therefore be an ordinary `dm` row tagged with a `destination_id` and a `topic`: it inherits quiet hours, the one-a-minute interval (the interval is computed over sent `dm` rows), retries/backoff, expiry, eligibility re-check, lease recovery and unlink on 403 with no new sender code. The one change in the claim is that a topic row is sent **alone**, never merged into the per-chat digest, because `telegram_format.digest` silently drops lines that do not fit the budget into "…and N more in the tracker" — harmless for bell notices (the bell has them), fatal for a publication (nothing else holds it).

To honour D-12 ("a later channel needs no schema migration"), 0024 must widen `ck_outbound_telegram_kind` now. SQLite cannot alter a CHECK in place, so 0024 does one batch rebuild of `outbound_telegram` (no FTS, no triggers, nothing references it — verified), adding `destination_id` (FK SET NULL) and `topic` in the same rebuild and allowing a third kind `pub` that a future team-chat/channel sender will use. Two new tables, `telegram_destinations` (kind `user_dm | team_chat | channel`) and `telegram_subscriptions` (destination × topic, unconstrained `topic` text validated in code, `state_json`), complete the generic schema. No `notifications` rebuild, no REST, no MCP change.

**Primary recommendation:** Store every org PR in a new `github_pull_requests` table written only by `github_service`; run an hourly `pr_digest` DB job that keeps lead subscriptions in sync and, per subscription, queues at most one in-flight `dm` publication row (topic `pr_digest`) when the pure selection finds a new PR or a PR newly waiting; send it alone through the existing DM claim; rebuild `outbound_telegram` once in 0024 so `pub` rows for chat destinations need no later migration.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Receive PR / review deliveries | API (webhook receiver, existing) | DB (`github_deliveries`) | Unchanged: verify HMAC, store once |
| Parse + store PR snapshot | Worker (inbox drain) → `github_service` | DB (`github_pull_requests`) | One writer in the inbox transaction, same as `ticket_git_links` |
| Recover lost PRs | Worker (nightly reconcile, network job) | `github_service` | Existing runner; store fed through the same `apply_*` calls |
| Decide who is subscribed | Worker job → `publication_service` | DB (`telegram_destinations`, `telegram_subscriptions`) | Eligibility (active lead) is the topic's rule, evaluated on each run |
| Select New / Waiting, "something new" | Pure core (`core/pr_digest.py`) | `pr_digest_service` (reads) | Pure, testable without DB |
| Render digest HTML | Pure integration (`integrations/pr_digest_format.py`) | `telegram_format` helpers | Same escaping / UTF-16 rules as every DM |
| Queue outbound row | `telegram_outbox_service.queue_publication` | DB (`outbound_telegram`) | Existing rule: only the outbox service, `telegram_service` and the worker write the outbox |
| Send to Telegram | Worker Telegram send step (existing) | `telegram_client` | Unchanged except "topic rows go alone" |
| Show the job | UI `/github` Scheduled jobs card | REST `GET /system/jobs` (existing) | Copy-only change |

## Standard Stack

No new libraries. Everything is in-repo:

### Core
| Component | Version / location | Purpose | Why |
|---------|---------|---------|--------------|
| SQLAlchemy 2 async + aiosqlite | `api/uv.lock` (unchanged) | models, upserts (`sqlite_insert … on_conflict_do_update`) | the pattern of `apply_pr_snapshot` |
| Alembic batch mode | unchanged | the one `outbound_telegram` rebuild | precedent 0019/0020 (`notifications`), 0023 (`doc_pages`) |
| `github_parser.PrSnapshot` / `ReviewFact` | `api/src/services/github_parser.py:98-119, 467-475` | the parsed inputs | already produced for every handled delivery and REST answer |
| `github_service.review_state_for` | `api/src/services/github_service.py:501-517` | the Waiting rule | identical semantics to the team views |
| `telegram_outbox_service` DM path | `api/src/services/telegram_outbox_service.py:334-886` | quiet hours, interval, claim, record | inherits ADR 0023 guarantees |
| `telegram_format.esc/attr/u16/visible_text/cut_words` | `api/src/integrations/telegram_format.py:114-147` | escaping and budget | one renderer rule set |
| `telegram_cards.safe` | `api/src/integrations/telegram_cards.py:96-101` | `@` → `＠`, word-start `/` → `／`, controls stripped | needed once a topic reaches a group/channel; harmless in a DM |

**Installation:** none.

## Package Legitimacy Audit

This phase installs no external packages (no npm, PyPI or other registry additions).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| — | — | — | — | — | — | No packages |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## 1. PR snapshot store (D-04, PRD-01)

### What the parser gives (verified)

`PrSnapshot` fields [VERIFIED: api/src/services/github_parser.py:98-119]: `repo, number, title, body, url, state: Literal["open", "closed", "merged"], draft, head_ref, head_sha, base_ref, default_branch, is_fork, author: ActorRef, requested_reviewers: tuple[ActorRef, ...], updated_at, created_at, merged_at, sender: ActorRef | None = None`. `ActorRef` is `login, github_id, is_bot` with `is_bot=user.type == "Bot"` (lines 87-95). There is **no** `closed_at` and **no action** on the snapshot (the action stays on the delivery row).

Handled actions [VERIFIED: github_parser.py:588-601]: `PR_ACTIONS` = `"opened", "edited", "reopened", "closed", "ready_for_review", "converted_to_draft", "synchronize", "review_requested", "review_request_removed"`; `REVIEW_ACTIONS = frozenset({"submitted", "dismissed"})`. `ReviewFact.state` is lowercased `approved | changes_requested | commented | dismissed` (lines 467-475; `dismissed` set from the action).

The inbox keeps only org repos [VERIFIED: github_service.py:124-158, `inbox_row`]: a repository whose owner is not `org` (case-insensitive) is stored `ignored` with no payload. So "every org PR" = every handled `pull_request` / `pull_request_review` delivery that reaches `process_delivery`.

### Where every snapshot passes (verified call graph)

- `apply_parsed` (github_service.py:234-256): a `pr` → `resolve_actor(author)` then `apply_pr_snapshot`; a `review` → `apply_pr_snapshot(review.pr)` **first** ("so a review that arrives before `opened` still links"), then `apply_review_fact`.
- `apply_reconciled` (2371-2423): every fetched PR → `apply_pr_snapshot(source="reconcile")`, then each review → `apply_review_fact`.
- `apply_discovered` (2426-2468): **returns `[]` before calling `apply_pr_snapshot` when the PR names no existing ticket** (`if not candidates: return []  # names no ticket`). A discovered PR that names no ticket would never reach the store unless the writer is called there too.
- `link_pr` (915-…, MCP, api process) inserts `TicketGitLink` directly (line 1018) and does not call `apply_pr_snapshot`.
- `apply_pr_snapshot` returns `{}` early when the snapshot is older than the newest `ticket_git_links` row for the PR (lines 655-657) — the store must have its **own** stale guard and its call must come **before** that early return.
- `apply_review_fact` returns early on `commented` (1425-1426) — consistent with D-02 ("only comments" = still waiting).

**Recommend (one writer, in the inbox transaction):**

1. `github_service.record_pr_snapshot(db, snap, *, now, source)` — called as the first statement of `apply_pr_snapshot` (covers webhook PRs, the review path's embedded PR, `apply_reconciled`, and `apply_discovered` when it has candidates).
2. In `apply_discovered`, call `record_pr_snapshot` in the `if not candidates:` branch before `return []` (so a reconcile-discovered unlinked PR is stored; otherwise `apply_pr_snapshot` records it).
3. `github_service.record_pr_review(db, fact, *, now)` — called at the top of `apply_review_fact` after the `commented` return (a comment changes nothing; dismissals and verdicts update `reviews_json` and recompute `review_state`).
4. Optional, low value: `link_pr` with a real `snapshot` may also call `record_pr_snapshot(source="manual")`. Recommend **skip** (it would add a second process writing the table; the next delivery or reconcile fills it).

The rows are written in the same transaction as `ticket_git_links`, so a failing delivery rolls both back and `record_failure` counts the attempt — the store is exactly as idempotent as the existing path.

### Row semantics (Recommend)

- **Upsert key:** `(repo_full_name, pr_number)`, unique `uq_github_pull_requests_repo_number`. `repo_full_name` is stored exactly as GitHub sends it (the existing tables compare it exactly).
- **Stale guard:** a snapshot with `snap.updated_at < stored.gh_updated_at` changes no snapshot field (equal seconds apply — GitHub timestamps have 1 s granularity, same rule as github_service.py:655-657). Review facts are applied independently (newest per reviewer, reuse `_review_supersedes` github_service.py:1406-1415), so a late review still lands on a newer snapshot.
- **`review_state`:** always `review_state_for(state, draft, reviews_json)` after either write [VERIFIED: github_service.py:501-517 — "Any `changes_requested` wins, then any `approved`; `dismissed` and `commented` count for nothing. An open ready PR with neither is `review_required` … a draft is `none`"]. **Waiting ⇔ `state == 'open' and not draft and review_state == 'review_required'`.** This matches `prs_waiting_review` (github_service.py:2000-2022), so the digest and the Team page agree.
- **`ready_at`** (D-02 "since it was opened or last marked ready"): new row that is ready → `gh_created_at`; stored row not ready (draft or closed) and snapshot ready → `snap.updated_at`; otherwise keep. (Differs on purpose from `ticket_git_links.ready_at`, which is "first seen ready" and never resets — github_service.py:688-689.)
- **`first_seen_at`** (tracker clock) and the AUTOINCREMENT `id`: used for "New since the last digest" (see §4) — never GitHub's `created_at` alone, because a delivery processed after the digest ran (sweep redelivery, worker down) would otherwise be missed.
- **Bot:** `author_is_bot` from `ActorRef.is_bot`.
- **Body:** not stored (not needed; size and privacy).
- **Prune:** in the daily `prune` job, through a `github_service.prune_pull_requests(db, now)` function (so `jobs.py` does not name the model and the one-writer rule holds): delete rows with `state IN ('closed','merged')` and `gh_updated_at < now - 30 days` (`PR_RETENTION`). Open PRs are kept whatever their age. AUTOINCREMENT keeps ids from being reused after a prune.

### Migration 0024 — the store part

Create-table only, deploy-safe (the 0023 release never reads it):

```python
# Source: pattern of 0023_db_schema.py / 0020_calendar.py (create_table with sqlite_autoincrement)
op.create_table(
    "github_pull_requests",
    sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
    sa.Column("repo_full_name", sa.String(length=200), nullable=False),
    sa.Column("pr_number", sa.Integer(), nullable=False),
    sa.Column("title", sa.Text(), nullable=False),
    sa.Column("url", sa.String(length=500), nullable=True),
    sa.Column("state", sa.String(length=16), nullable=False),
    sa.Column("draft", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("author_login", sa.String(length=64), nullable=True),
    sa.Column("author_github_id", sa.Integer(), nullable=True),
    sa.Column("author_is_bot", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("requested_reviewers_json", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("reviews_json", sa.JSON(), nullable=False, server_default="{}"),
    sa.Column("review_state", sa.String(length=24), nullable=False, server_default="none"),
    sa.Column("source", sa.String(length=16), nullable=False, server_default="webhook"),
    sa.Column("gh_created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("gh_updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("merged_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("state IN ('open', 'closed', 'merged')", name="ck_github_pull_requests_state"),
    sa.CheckConstraint(
        "review_state IN ('none', 'review_required', 'approved', 'changes_requested')",
        name="ck_github_pull_requests_review_state",
    ),
    sa.CheckConstraint("source IN ('webhook', 'reconcile', 'manual')", name="ck_github_pull_requests_source"),
    sa.UniqueConstraint("repo_full_name", "pr_number", name="uq_github_pull_requests_repo_number"),
    sqlite_autoincrement=True,
)
op.create_index("ix_github_pull_requests_state", "github_pull_requests", ["state"])
```

The review-state values are copied verbatim from `ck_git_links_review_state` [VERIFIED: api/src/models/github.py:134-137: `"review_state IN ('none', 'review_required', 'approved', 'changes_requested')"`]; the source values from `ck_git_links_source` [VERIFIED: models/github.py:132: `"source IN ('webhook', 'reconcile', 'manual')"`]. The model (in `models/github.py`, `GithubPullRequest`, `__table_args__` ending with `{"sqlite_autoincrement": True}` like `Notification`) must use the same constraint and index names so `alembic check` stays clean.

## 2. Generic publications (D-12, D-05 revised)

### What `outbound_telegram` is today (verified)

[VERIFIED: api/src/models/telegram.py:50, 114-169] `OUTBOUND_TELEGRAM_KINDS = ("dm", "team_report")`; `CheckConstraint("kind IN ('dm', 'team_report')", name="ck_outbound_telegram_kind")`; status CHECK `"status IN ('pending', 'sending', 'sent', 'failed', 'skipped')"`; `UniqueConstraint("dedupe_key", name="uq_outbound_telegram_dedupe_key")`; `Index("ix_outbound_telegram_status_not_before", "status", "not_before")`. Columns: `id, kind, user_id (FK users SET NULL), notification_id (no FK), dedupe_key String(160), post_key String(100), body_html, part, parts, status, attempts, not_before, lease_until, last_error String(64), created_at, sent_at, posted_by (FK SET NULL), cycle_key, binding_gen, chat_title, expires_at, quiet_bypass`.

- No trigger and no FTS on it, and nothing references it [VERIFIED: grep of `alembic/versions/` and `src/` for `REFERENCES outbound` / `ForeignKey("outbound` found nothing; 0017 creates it with no trigger; 0020 added two columns "plain in-place ADD COLUMN, no batch rebuild" (0020_calendar.py:262)]. So a batch rebuild is allowed by the `_docs/MIGRATIONS.md` rule.
- It is **not** AUTOINCREMENT (0017 `create_table` passes no `sqlite_autoincrement`), so an id can be reused after the top row is pruned — never store an outbound row **id** in subscription state; store its `dedupe_key` (unique).
- `OUTBOUND_TELEGRAM_KINDS` is defined but used nowhere else (grep).

### Options weighed

| Option | Migration now | Future channel | DM guarantees | Verdict |
|---|---|---|---|---|
| A. `dm` rows + `post_key`/prefix marker, no schema change | none | needs a CHECK rebuild later (violates D-12) | inherited | Reject |
| B. Rebuild `outbound_telegram` now: kind `('dm','team_report','pub')`, + `destination_id`, `topic`; DM publications are `dm` rows | one small rebuild | only a sender path + bind flow (code) | inherited | **Recommend** |
| C. All publications `pub`, generalise the DM claim to `kind IN ('dm','pub')` | same rebuild | same | must re-implement interval/quiet/403 on a second kind | Reject (touches the most delicate code for no gain) |
| D. A separate `outbound_publications` table | create-table only | a second outbox, second sender, second lease recovery | duplicated | Reject |

**Recommend B.** The semantic split: `kind` names the **delivery path**. `dm` = a user's private chat, DM rules, claimed by `claim_next_dm` (bell DMs and `user_dm` publications alike). `team_report` = unchanged. `pub` = a publication to a **chat** destination (team chat, channel), whose claim path is written when the first chat destination ships (Phase 12 writes no `pub` row; `queue_publication` refuses non-`user_dm` destinations with a clear error).

### The schema (Recommend, migration 0024)

```python
# telegram_destinations — where a publication goes. Chat ids for user_dm and team_chat are
# never stored here (read from users / telegram_state at claim, like today).
op.create_table(
    "telegram_destinations",
    sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
    sa.Column("kind", sa.String(length=16), nullable=False),
    sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    sa.Column("chat_id", sa.BigInteger(), nullable=True),      # channel only (later); never returned
    sa.Column("thread_id", sa.BigInteger(), nullable=True),    # a forum topic (later)
    sa.Column("title", sa.String(length=255), nullable=True),
    sa.Column("bound_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    sa.Column("binding_gen", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("last_error", sa.String(length=32), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("bound_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('user_dm', 'team_chat', 'channel')", name="ck_telegram_destinations_kind"),
    sa.CheckConstraint("kind != 'user_dm' OR user_id IS NOT NULL", name="ck_telegram_destinations_user_dm"),
    sa.CheckConstraint("kind != 'channel' OR chat_id IS NOT NULL", name="ck_telegram_destinations_channel"),
)
# partial unique indexes: one user_dm per user, one team_chat row, one channel per chat id
#   uq_telegram_destinations_user  ON (user_id) WHERE kind = 'user_dm'
#   uq_telegram_destinations_team  ON (kind)    WHERE kind = 'team_chat'
#   uq_telegram_destinations_chat  ON (chat_id) WHERE kind = 'channel'

# telegram_subscriptions — destination × topic. `topic` has NO CHECK on purpose: a new topic
# is code (publication_service.TOPICS, locked by a test), never a migration.
op.create_table(
    "telegram_subscriptions",
    sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
    sa.Column("destination_id", sa.Integer(),
              sa.ForeignKey("telegram_destinations.id", ondelete="CASCADE"), nullable=False),
    sa.Column("topic", sa.String(length=32), nullable=False),
    sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("state_json", sa.JSON(), nullable=False, server_default="{}"),
    sa.Column("last_queued_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("destination_id", "topic", name="uq_telegram_subscriptions_destination_topic"),
)

# outbound_telegram — ONE batch rebuild (recreate="always"): widen the kind CHECK and add the two
# columns in the same batch (0020's `_rebuild_notifications(check, extra)` recipe).
_KIND_PREV = "kind IN ('dm', 'team_report')"            # must equal 0017's text exactly
_KIND_NEW = "kind IN ('dm', 'team_report', 'pub')"
with op.batch_alter_table("outbound_telegram", recreate="always") as b:
    b.add_column(sa.Column("destination_id", sa.Integer(), nullable=True))
    b.add_column(sa.Column("topic", sa.String(length=32), nullable=True))
    b.create_foreign_key("fk_outbound_telegram_destination_id_telegram_destinations",
                         "telegram_destinations", ["destination_id"], ["id"], ondelete="SET NULL")
    b.drop_constraint("ck_outbound_telegram_kind", type_="check")
    b.create_check_constraint("ck_outbound_telegram_kind", _KIND_NEW)
```

The FK name follows the 0020 precedent [VERIFIED: alembic/versions/0020_calendar.py:376 `_FK_MEETING = "fk_notifications_meeting_id_meetings"`; api/src/models/notification.py:55-56 `ForeignKey("meetings.id", name="fk_notifications_meeting_id_meetings", ondelete="SET NULL")`] — the model must name its FK the same way. `_KIND_PREV` is quoted from [VERIFIED: models/telegram.py:162 and 0017_telegram.py:160].

**Downgrade:** `DELETE FROM outbound_telegram WHERE kind = 'pub'` (none exist in Phase 12), `DELETE … WHERE topic IS NOT NULL AND status IN ('pending','sending')` (the 0023 sender would merge them into a digest; sent rows stay as history), rebuild with `_KIND_PREV` dropping the FK and the two columns, then drop `telegram_subscriptions`, `telegram_destinations`, `github_pull_requests`.

**Deploy-safety:** while `migrate` runs, the 0023 worker keeps sending; the rebuild of a few thousand outbox rows holds the write lock for a moment (the old worker's write waits on `busy_timeout`) — the same situation as the 0019/0020 `notifications` rebuilds. After the migration, 0023 code inserts `dm`/`team_report` rows without the new nullable columns and selects only named columns: unaffected. A **code** rollback with 0024 still applied: the 0023 sender would merge a pending `pr_digest` row into a normal digest (harmless).

### How a channel would plug in later (no migration)

ADR 0023 deferred channels: "A channel needs the bot as an admin and other update types" [VERIFIED: docs/adr/0023-telegram-notifications.md:22, follow-up line 60 "Posting to a Telegram channel (bot as admin, `channel_post` updates)"]. Today the poll asks `ALLOWED_UPDATES = ["message", "my_chat_member"]` [VERIFIED: api/src/worker/telegram.py:91] and `telegram_service` refuses a bind from a channel (`_bind_refused("not_a_group", "channel")`, telegram_service.py:933-937). A later phase would: add `channel_post` to `ALLOWED_UPDATES`; bind on a lead's token posted in the channel or on `my_chat_member` (bot promoted to admin) → insert a `channel` destination row with `chat_id`/`title`/`bound_by`; insert subscriptions; write the `pub` claim path (team-report rules: no quiet hours, a gap, `binding_gen` check, `unknown_outcome` never resent). All code; the CHECKs and columns already exist. **Caution for that phase:** PR titles of private org repos must not reach a public channel — a topic needs a per-destination-kind privacy rule (record in ADR 0030 follow-ups).

## 3. DM rules reuse

What a `dm` row gets today (all verified in `telegram_outbox_service.py`):

| Rule | Where | Applies to a topic `dm` row? |
|---|---|---|
| Eligibility at claim (`may_get_dms`: active, not system, linked, DMs on; else pending rows `skipped` `not_eligible`) | 188-196, 702-706 | yes, unchanged |
| One DM a minute (`dm_interval_due` over `MAX(sent_at)` of `kind == "dm"` rows of the user) | 361-381 | yes — and it **counts** against the bell DMs' interval, which is right (one chat, one minute) |
| Quiet hours (`dm_not_before` → `_quiet_end`, re-checked at claim) | 334-389, 714-737 | yes |
| Expiry (`_expire_dms`: due longer than `TELEGRAM_DM_MAX_AGE`, or `expires_at <= now`) | 539-559 | yes; set `expires_at = now + 1 h` on the publication (see §4) |
| Retries / backoff / `unknown_outcome` / 403 unlink / 429 hold | 800-886 (`record_dm`) | yes, unchanged |
| Lease recovery | 765-797 | yes (`dm` branch) |
| Stale meeting DMs | 619-683 joins `Notification` | never matches a topic row (no notification) |
| Digest merging (`digest(lines)`, ≤ 10 lines, budget) | telegram_format.py:236-257; worker `_message` | **must not apply** |

Precedent for a non-bell `dm` row: `queue_test_dm` builds `OutboundTelegram(kind="dm", user_id=user.id, notification_id=None, dedupe_key=f"t:{uuid.uuid4().hex}", …)` [VERIFIED: telegram_outbox_service.py:925-937].

**Recommend:**

1. `telegram_outbox_service.queue_publication(db, *, destination, topic, body_html, dedupe_key, now, expires_at)` — for a `user_dm` destination inserts `kind="dm", user_id=destination.user_id, destination_id, topic, notification_id=None, not_before=await dm_not_before(...), expires_at`, insert-or-ignore on `dedupe_key`; any other destination kind raises (no sender yet).
2. In `claim_next_dm`, after the holds, when selecting `rows` for the user: if the first due row (by id) has `topic IS NOT NULL`, claim **only that row**; otherwise claim only rows with `topic IS NULL`. Then the worker's `_message` → `digest([body])` returns the body unchanged **provided its visible text ≤ budget** (telegram_format.py:244-245) — the renderer guarantees that (§5).
3. A `_stale_publications(db, now)` step next to `_stale_meeting_dms`: due `dm` rows with a `topic` whose subscription `(destination_id, topic)` no longer exists or is disabled → `skipped`, body nulled, `last_error="unsubscribed"`. Covers a lead demoted between the queue and the send.
4. No change to `record_dm`, lease recovery or the worker send step.

**Why its own message, not merged:** `digest()` adds lines only while they fit `budget` and counts the rest in "…and N more in the tracker"; `record_dm` then marks **every** claimed row `sent`. A multi-line PR digest merged behind a few bell lines would often be dropped silently.

## 4. The digest job (D-02, D-03, D-06, PRD-02)

### Scheduler facts (verified)

- `Job(name, kind: Literal["db","network"], run, periods, enabled=_always, needs=…, quiet=False)` [VERIFIED: api/src/worker/scheduler.py:97-123]; `needs` is a `Literal["token", "token_and_hook", "daily_reminder_enabled", "meeting_notify_enabled", "db_schema_enabled"] | None` (lines 113-122) — add `"pr_digest_enabled"`.
- A DB job claims `(job, period_key)` and runs in **one** transaction, only flushing; failure rolls back both and records `failed` (scheduler.py:1-10, 445-471). Retries ≤ `MAX_ATTEMPTS = 3` after `RETRY_AFTER = timedelta(seconds=60)` (lines 69-70).
- `JOBS` order is `friday_drafts, daily_reminder, meeting_notify, prune, github_reconcile, github_delivery_sweep, docs_sync, db_schema_refresh` (scheduler.py:313-360) — two tests lock that list (test_github_status.py:552-561, test_meeting_notify.py:908-919).
- `_off_reason` (github_service.py:2565-2576) maps `needs` → `"turned_off"`; the response schema already allows it [VERIFIED: api/src/schemas/github.py:281 `off_reason: Literal["needs_token", "needs_token_and_hook", "turned_off"] | None`] — so **no OpenAPI change**.
- Tick order: inbox, mail outbox, Telegram step, `ensure_current`, jobs, heartbeat (CLAUDE.md "Worker") — a row queued by the job goes out in the next tick's send step (≈5 s).

### Recommend

- **Job:** `pr_digest`, `kind="db"`, appended **last** in `JOBS` (the two list tests just append), `enabled=_pr_digest_on` (reads `settings.PR_DIGEST_ENABLED`), `needs="pr_digest_enabled"`, `quiet=True` (24 runs/day; failures still log ERROR).
- **Period:** the `TEAM_TZ` local hour, `h:2026-11-25T09` (`cycle_service._tz()`), current hour only (a stale retried period does nothing, like `_run_meeting_notify` scheduler.py:216-221). Local hours align the first run of the day with the quiet window's end (09:00 TEAM_TZ). No `PR_DIGEST_INTERVAL_MINUTES` (anti-config rule; D-07 says "optionally") — recommend leaving it out.
- **Setting:** `PR_DIGEST_ENABLED: bool = True` next to `MEETING_NOTIFY_ENABLED` [VERIFIED: api/src/core/config.py:188-191 pattern]; `.env.example` gets `# PR_DIGEST_ENABLED=true`.
- **Body (`pr_digest_service.run(db, *, now)`), per run:**
  1. **Sync subscriptions** (`publication_service`): eligible = active, `not is_system`, `role == 'lead'`. For each eligible user ensure a `user_dm` destination and a `pr_digest` subscription (insert-or-ignore; never flip `enabled`, which is left for a future UI, D-13). A **new** subscription's state is baselined: `committed = {seq: MAX(github_pull_requests.id) or 0, waiting: [current waiting ids]}`, so a deploy floods nothing. Delete `pr_digest` subscriptions whose user is no longer an eligible lead (the topic's rule; re-promotion re-baselines). Unlinking does **not** delete the subscription (see 3).
  2. **Resolve the in-flight row** from `state.inflight.dedupe_key`: `pending`/`sending` → skip this subscription this run (one in flight per subscription, so the night never stacks digests); `sent` or row gone (pruned) → `committed = inflight`; `failed`/`skipped` → drop `inflight`, keep `committed` (the content is re-included next time — nothing lost on a 5xx streak or an expiry).
  3. **Deliverable?** `telegram_service.telegram_enabled()` and `may_get_dms(user)`. If not: `committed = current` (advance without queueing, so relinking or adding the token never replays a backlog — the D-26 rule of the fan-out), no row.
  4. **Quiet hours** for `user_dm`: if `_quiet_end(now)` is set, skip with state untouched; the 09:00 run sends one digest covering the night.
  5. **Select** (pure `core/pr_digest.select`): read open PRs + PRs with `id > committed.seq` (one query, `github_service.digest_prs(db, since_id)`), then
     - **New** = `id > committed.seq` and `gh_created_at >= subscription.created_at` and not the recipient's own and `not author_is_bot`. Any state (a PR opened and merged within the hour is news; tag `merged`/`closed`; drafts tagged `draft`).
     - **Waiting** = `state=='open' and not draft and review_state=='review_required'` and not the recipient's own.
     - **Trigger** = `New` non-empty or `set(Waiting ids) - set(committed.waiting)` non-empty. Otherwise nothing (state unchanged).
     - A PR appears once: New wins; the Waiting section lists the waiting PRs not already shown in New.
  6. **Queue** via `queue_publication(dedupe_key=f"p:{sub.id}:{period_key}", expires_at=now + 1 h)`; `state.inflight = {dedupe_key, seq: max id seen, waiting: all waiting ids}`; `last_queued_at = now`.
  7. **Log** one INFO line, counts only: `pr digest: queued %s, nothing new %s, held %s, not deliverable %s`.
- **Self match** (pure): own if `user.github_user_id is not None and author_github_id == user.github_user_id`, else (unbound) `author_login.lower() == (user.github_login or "").lower()` — the `review_requests_for` matching rule (github_service.py:2029-2056). A lead with no handle excludes nothing.
- **Ages** (pure): from `ready_at or gh_created_at` for Waiting, `gh_created_at` for New: `"<1h" | "5h" | "3d"`.

## 5. Rendering and safety (D-08)

Verified primitives [api/src/integrations/telegram_format.py]: `esc` = `html.escape(s, quote=False)` (114-116), `attr` = `esc(s).replace('"', "&quot;")` (119-121), `u16` UTF-16 code units (124-126), `visible_text` strips the bot's own tags and unescapes (129-131), `cut_words(text, limit)` (134-147). `TELEGRAM_TEXT_BUDGET: int = Field(4000, ge=500, le=4096)` [VERIFIED: config.py:282]. The worker sends HTML with link previews off (worker/telegram_outbox.py `_message`). `github_service.pr_url(repo, number)` = `f"{_GITHUB}/{quote(repo, safe='/')}/pull/{int(number)}"` with `_GITHUB = "https://github.com"` [VERIFIED: github_service.py:896-898, 1615].

**Recommend** a new pure module `api/src/integrations/pr_digest_format.py` (stdlib + `integrations.telegram_format` + `integrations.telegram_cards` only, with a purity test like `test_telegram_cards_is_pure`; `telegram_format` itself must stay stdlib-only per `test_telegram_format_is_pure`):

```text
<b>PR digest</b> · 2 new · 3 waiting for review
<b>New</b>
<a href="https://github.com/org/api/pull/12">api#12</a> Add login rate limit — alice (3h) · draft
<b>Waiting for review</b>
<a href="https://github.com/org/web/pull/9">web#9</a> Fix sidebar — bob (2d)
…and 4 more
```

- Every people-written string (title, login, repo short name) goes through `safe()` then `esc()` (`safe` strips controls, folds whitespace, `@`→`＠`, word-start `/`→`／`; inert now in a DM, required once a topic reaches a group or channel).
- **Links are built, never copied:** `pr_url(repo, number)` only, and only when `repo` matches `^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$` and its owner equals `GITHUB_ORG` case-insensitively; otherwise the row is shown without a link. The stored `url` (`html_url`) is never rendered.
- Caps: titles `cut_words(title, 100)`; at most 10 rows per section; rows are added while the **visible** text (with the "…and N more" lines) stays ≤ `TELEGRAM_TEXT_BUDGET`; cut on plain text before escaping (never inside a tag or entity), the `split_report` rule. A test with 10+10 max-length titles of astral emoji proves ≤ budget.
- "…and N more": plain text by default. A link to GitHub's org PR search would leave D-08's allow-list; see Open Question 3.

## 6. UI (D-09, D-13) and contract

- `ui/src/widgets/GitHubStatus/jobCopy.ts` gains `{ job: 'pr_digest', name: 'PR digest', schedule: 'hourly, 09:00–21:00 Moscow time: new PRs and PRs waiting for review, to leads on Telegram' }` (copy only; `JOB_COPY` is `as const`, a job the map lacks is not rendered) [VERIFIED: jobCopy.ts:1-46]. `JobsCard.tsx` already renders `turned_off` as "Turned off in the server settings." (JobsCard.tsx:18-21).
- `ui/src/pages/GitHubPage/GitHubPage.test.tsx:822-841` asserts the rendered job rows (`toHaveLength(3)` with its own mock list of three) — extend the mock and the count, or add a separate case for `pr_digest`.
- **No REST/MCP change**: no new route, no schema field (`job` is a string, `off_reason` already includes `turned_off`), no MCP tool (still 37/37), no bell reason. `GET /github/status` `telegram.pending/sent_24h/failed_24h` already count the new `dm` rows. No OpenAPI export/codegen needed — the planner should still run the contract check to prove no drift.

## 7. Docs and tests

### Docs (PRD-04)
- **ADR 0030** `docs/adr/0030-pr-digest-publications.md` (sections Context / Options considered / Decision / Consequences / Follow-ups, like 0028/0029) + row in `docs/adr/README.md` + a `docAnchor.cases.json` case (`"name": "docs/adr/0030-….md"`, anchors `context, options-considered, decision, consequences, follow-ups`) [VERIFIED: ui/src/shared/lib/docAnchor.cases.json:484-494 shape for 0029]. It records: publications as a second DM source beside the bell (deviation from ADR 0023 "the bell is the source"), the destination/subscription/topic model, the `outbound_telegram` rebuild, topic rows sent alone, channel follow-up and the private-repo caution.
- **ARCHITECTURE.md:** component lines (PR store, publications), data model (three tables + two columns), **flow 33** (delivery → store; hourly job → publication → DM), **rule 38** (the PR store has one writer, `github_service`; publications are queued only by `telegram_outbox_service.queue_publication` from topic jobs; topic rows are sent alone; no notification is written), security, known gaps, deviations. Current last flow is 32 and last rule is 37 [VERIFIED: docs/ARCHITECTURE.md:366, 452].
- **CLAUDE.md:** a "PR digest" bullet (Telegram/Worker), migrations `0001..0024` and next `0025`, the `outbound_telegram` batch note, new key file paths, `PR_DIGEST_ENABLED` in Deploy keys.
- **deploy/README.md** "Telegram" → "PR digest" (what it sends, when, the switch, how to check: `/github` Scheduled jobs, the Telegram line counts). **`_docs/MIGRATIONS.md`** 0024 row with the rebuild rationale. **CHANGELOG.md**, **.env.example**.

### Tests to add / extend
| File | What |
|---|---|
| `test_migrations.py` | 0024 up/down on a seeded 0023 DB: every `outbound_telegram` row and id survives both ways, indexes/unique/FKs present, the CHECK accepts `pub` after and refuses it before, new tables exist/dropped, `PRAGMA foreign_key_check` empty (copy `test_db_schema_migration_rebuilds_doc_pages_and_keeps_every_row`, line 2696) |
| `test_layering.py` | only `github_service` writes `github_pull_requests` (`_link_writes(tree, "GithubPullRequest", "github_pull_requests")`, line 423); only `publication_service` writes destinations/subscriptions; `pr_digest_service` imports no Telegram client, no `notification_service`/`event_logger`; `pr_digest_format` and `core/pr_digest` purity |
| new `test_github_pr_store.py` | unlinked PR stored; repeated and stale deliveries; review decisions (approved, changes_requested, commented, dismissed, per-reviewer newest); `ready_at` transitions; bot flag; reconcile + discovery (the early-return branch); prune |
| new `test_pr_digest.py` (pure) | New/Waiting selection, self match by id and by login, bots, "something new", caps, ages |
| new `test_pr_digest_format.py` | escaping (`<script>`, `&`, quotes), `@`/`/` neutralised, links only for org repos, budget with astral chars |
| new `test_pr_digest_job.py` | subscriptions synced/baselined/deleted; one in flight; failed → re-included; not deliverable → advanced; quiet hours skip; `PR_DIGEST_ENABLED=false`; counts-only log |
| `test_telegram_outbox.py` | a topic row is claimed alone, then bell rows; interval shared; 403 unlinks; expiry by `expires_at`; `unsubscribed` skip; `queue_publication` refuses non-user_dm |
| `test_github_status.py:552-561`, `test_meeting_notify.py:908-919` | append `"pr_digest"`; its `turned_off` case |
| `test_worker_scheduler.py` | period key and stale-period no-op |
| `conftest.py` (DELETE list ~line 236) | add `github_pull_requests`, and `telegram_subscriptions`, `telegram_destinations` **after** `outbound_telegram` and **before** `users` (FK order) |
| `ui/.../GitHubPage.test.tsx` | the PR digest row |

## Architecture Patterns

### System Architecture Diagram

```
GitHub org hook ──HMAC──▶ POST /github/webhook ──▶ github_deliveries (pending)
                                                        │ worker tick: inbox drain
                                                        ▼
                         github_parser.parse_delivery ─▶ PrSnapshot / ReviewFact
                                                        │ github_service.apply_parsed
                     ┌──────────────────────────────────┼────────────────────────────┐
                     ▼                                  ▼                            ▼
       record_pr_snapshot / record_pr_review    apply_pr_snapshot (tickets)   nightly reconcile
       → github_pull_requests (one writer)      → ticket_git_links, recompute  (apply_reconciled,
                     │                                                          apply_discovered)
                     │ worker tick: jobs (hourly TEAM_TZ period, PR_DIGEST_ENABLED)
                     ▼
       pr_digest_service.run ──▶ publication_service: sync lead subscriptions (destinations × topic)
                     │                      │
                     │  per subscription: inflight? ─yes▶ skip │ deliverable? ─no▶ advance state
                     │                      │ quiet hours? ─yes▶ skip
                     ▼                      ▼
       core/pr_digest.select (New, Waiting, trigger) ─nothing new▶ stop
                     │ something new
                     ▼
       pr_digest_format.render (safe, esc, built links, ≤ budget)
                     ▼
       telegram_outbox_service.queue_publication ─▶ outbound_telegram kind=dm, topic, destination_id
                     │ next tick: Telegram send step
                     ▼
       claim_next_dm (eligibility, interval, quiet, expiry, topic row ALONE) ─▶ sendMessage ─▶ record_dm
                                                                                (sent / retry / 403 unlink)
```

### Recommended file layout
```
api/src/core/pr_digest.py                 # pure: select, self match, trigger, ages
api/src/integrations/pr_digest_format.py  # pure: HTML digest within the budget
api/src/services/publication_service.py   # TOPICS, destinations, subscriptions, state (one writer)
api/src/services/pr_digest_service.py     # the topic's job body (reads, selects, renders, queues)
api/src/services/github_service.py        # + record_pr_snapshot, record_pr_review, digest_prs, prune_pull_requests
api/src/services/telegram_outbox_service.py # + queue_publication, topic-alone claim, _stale_publications
api/src/models/github.py                  # + GithubPullRequest
api/src/models/telegram.py                # + TelegramDestination, TelegramSubscription; OutboundTelegram + 2 cols, kind tuple
api/src/worker/scheduler.py, jobs.py      # + pr_digest job; prune calls github_service.prune_pull_requests
api/alembic/versions/0024_pr_digest.py
ui/src/widgets/GitHubStatus/jobCopy.ts
```

### Anti-Patterns to Avoid
- **A new bell reason for the digest:** needs a `notifications` rebuild and cannot reach a channel (D-05 revised).
- **Merging a publication into the per-chat DM digest:** the overflow is marked `sent` and lost.
- **"New" by GitHub `created_at > last_digest_at` alone:** misses deliveries processed after the digest ran; use the store's AUTOINCREMENT id plus `created_at >= subscription.created_at`.
- **Storing an outbound row id in state:** `outbound_telegram` ids can be reused after a prune; use `dedupe_key`.
- **Writing subscriptions from `telegram_service.unlink_user` or `user_service`:** cross-module writes; the job re-syncs eligibility every hour instead.
- **A CHECK on `topic`:** every new topic would need a migration (D-12).
- **Rendering the stored `html_url`:** build `pr_url(repo, number)` instead.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Review decision | a new verdict rule | `github_service.review_state_for` + `_review_supersedes` | identical to the Team page's waiting list |
| Quiet hours / interval / retries / 403 / expiry | a publication sender | `claim_next_dm` / `record_dm` via `kind='dm'` rows | ADR 0023 guarantees, already tested |
| HTML escaping, UTF-16 length | custom escaping | `telegram_format.esc/attr/u16/visible_text/cut_words` | Telegram wants exactly `&lt; &gt; &amp;` (F18) |
| Mention/command neutralising | regexes | `telegram_cards.safe` | one rule across bot outputs |
| PR URL | string concat | `github_service.pr_url` | quotes the repo, ints the number |
| Job scheduling / dedupe | a loop or timer | `JOBS` + `scheduled_runs` claim | one worker, at-most-once per period |
| Batch rebuild recipe | hand-written CREATE/COPY | 0020 `_rebuild_notifications(check, extra)` pattern | indexes/FKs reflected and recreated |

## Common Pitfalls

### Pitfall 1: The early return in `apply_discovered`
**What goes wrong:** reconcile-discovered PRs that name no ticket never reach the store. **How to avoid:** call `record_pr_snapshot` in the `if not candidates:` branch. **Warning sign:** a store test through `apply_discovered` with an unlinked PR finds no row.

### Pitfall 2: The ticket-link stale guard hides store updates
**What goes wrong:** `apply_pr_snapshot` returns `{}` when older than `ticket_git_links`; if the store call is placed after it, the store misses snapshots for linked PRs in odd orders. **How to avoid:** first statement of the function, with its own guard on the store's `gh_updated_at`.

### Pitfall 3: Digest lost in the merged DM digest
See §3. **Test:** a lead with 3 pending bell rows and one topic row gets two messages, the topic one byte-identical to the rendered body.

### Pitfall 4: A night of stacked digests
Quiet hours hold rows until 09:00; without "one in flight" + "skip during quiet hours", 11 stale digests leave one a minute at 09:00. **Test:** runs at 23:00, 00:00 … 08:00 queue nothing; the 09:00 run queues one covering the night.

### Pitfall 5: Deploy floods
A new subscription with an empty state would list every open PR as "Waiting entered" and every stored PR as "New". **How to avoid:** baseline `committed` at creation. Likewise the store starts empty at deploy and fills from new deliveries only — no backfill (by design; the nightly reconcile fills linked-repo PRs over time).

### Pitfall 6: `alembic check` drift and FK names
The batch-created FK needs a name; the model must use the same (`fk_outbound_telegram_destination_id_telegram_destinations`). The `_KIND_PREV` text must equal 0017's exactly for the downgrade. Run `alembic check` after `upgrade head` on a scratch DB.

### Pitfall 7: Test DB cleanup order
`conftest.py` deletes tables in FK order; a missing new table leaks rows between tests, a wrong order fails with `foreign_keys=ON`.

### Pitfall 8: Wall-clock tests at minute 59 / hour edges
STATE.md notes a pre-existing failing test at minute 59 (`test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes`). Every new job test passes `now` explicitly; never read `datetime.now()` in assertions.

### Pitfall 9: Bot PRs re-trigger the digest through Waiting
D-02 excludes bots only from New. A Dependabot PR that becomes ready also enters Waiting and would trigger a send by itself. See Open Question 1.

### Pitfall 10: Hook scope
The store holds "every org PR" only if the production hook is the **org** hook (`GITHUB_HOOK_SCOPE`); with a repo hook it holds that repo's PRs. CLAUDE.md says "the org hook delivers the product repo's pushes" [CITED: CLAUDE.md Deploy section].

## Code Examples

### The topic-alone claim (change inside `claim_next_dm`)
```python
# Source: api/src/services/telegram_outbox_service.py:739-763 (existing select), adapted
rows = (await db.execute(
    select(OutboundTelegram).where(mine).order_by(OutboundTelegram.id).limit(CLAIM_MAX_ROWS)
)).scalars().all()
if not rows:
    continue
if rows[0].topic is not None:          # a publication: its own message, never merged
    rows = rows[:1]
else:
    rows = [r for r in rows if r.topic is None]
```

### The store stale guard (sketch)
```python
# Source: the rule at api/src/services/github_service.py:655-657
stored = await db.scalar(select(GithubPullRequest).where(
    GithubPullRequest.repo_full_name == snap.repo, GithubPullRequest.pr_number == snap.number))
if stored is not None and snap.updated_at < stored.gh_updated_at:
    return  # strictly older than what we hold: ignored (equal seconds apply)
```

### The Waiting predicate (pure)
```python
# Source: semantics of github_service.review_state_for (501-517) and prs_waiting_review (2000-2022)
def waiting(pr) -> bool:
    return pr.state == "open" and not pr.draft and pr.review_state == "review_required"
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| PRs stored only per linked ticket (`ticket_git_links`) | plus an org-wide snapshot table | Phase 12 | digests and future views see unlinked PRs |
| DMs only from the bell (ADR 0023) | bell DMs + topic publications | Phase 12 (ADR 0030) | a channel later needs no schema change |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The production webhook is the org hook, so "every org PR" arrives | Pitfall 10 | Store only covers one repo; digest incomplete |
| A2 | Showing New PRs that were already merged/closed (tagged) is wanted | §4 | Lead may find them noise; trivial to filter to open |
| A3 | A PR appears once (New wins over Waiting) | §4 | Cosmetic |
| A4 | 30-day retention for closed PRs; 1 h publication expiry; 10 rows/section; 100-char titles | §1, §4, §5 | Cosmetic / tunable constants |
| A5 | Lead subscriptions survive unlinking (deliverability checked per run, state advanced) rather than being deleted (D-05 revised says "dropped when … unlinks") | §4 | Behaviour is the same for the lead (no backlog after relink); only the row lifecycle differs |
| A6 | GitHub's org PR search URL format (`https://github.com/search?q=org%3A<org>+is%3Apr+is%3Aopen&type=pullrequests`) if a "more" link is wanted | §5, OQ3 | Broken link; default is no link |
| A7 | No `PR_DIGEST_INTERVAL_MINUTES` setting | §4 | Lead wanted the knob; easy to add later |

## Open Questions (RESOLVED)

Resolved in 12-CONTEXT.md D-14..D-18 (bots → D-14; requirement wording → fixed in REQUIREMENTS/ROADMAP; more-link → D-15; unlink → D-16; landing → D-18).


1. **Bots in Waiting.** D-02 (locked) excludes bot authors only from New. A bot PR that enters Waiting triggers a digest by itself. *Recommendation:* ask the lead; until then follow D-02 literally (bots listed in Waiting) but plan the exclusion as one pure flag so either answer is a one-line change.
2. **PRD-03 / ROADMAP criterion 3 wording** still say "bell → DM path". *Recommendation:* the planner rewords PRD-03 to "through the publication path, with the DM rules (quiet hours, interval, retries, expiry, unlink on 403)" in the first plan's docs touch, citing D-05 revised.
3. **The "…and N more" link.** D-08 allows only `https://github.com/<org>/…/pull/<n>`. *Recommendation:* plain text "…and N more" (no link); the lead can ask for an org search link later.
4. **"Dropped when unlinks".** *Recommendation:* keep the subscription and advance its state while undeliverable (A5); record it in ADR 0030. Deleting on unlink would require `telegram_service.unlink_user` to write subscriptions (a cross-module writer).
5. **Landing.** The branch is stacked on unmerged PRs #4/#5; Phase 10 must not deploy before its pending probe (STATE.md). *Recommendation:* no deploy step in this phase's plans; UAT locally on the fake transport.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| api venv Python | api tests, alembic | ✓ (`api/.venv` → `.venv.nosync`) | 3.13.18 | — |
| uvx (ruff 0.17.2) | lint gate | ✓ | uvx 0.13.5 | — |
| Node / npm (`ui/node_modules` → `node_modules.nosync`) | ui tests, tsc, eslint | ✓ | v26.13.1 | — |
| Telegram / GitHub network | none (fake transport, stored deliveries) | not used | — | real check only with the lead's yes (D-11) |

**Missing dependencies:** none.

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`; this section is included because the orchestrator asked for exact commands.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (`asyncio_mode = "auto"`), vitest |
| Config file | `api/pyproject.toml`, `ui/vitest.config.ts` |
| Quick run (api) | `cd api && .venv/bin/python -m pytest -q src/tests/test_github_pr_store.py src/tests/test_pr_digest.py src/tests/test_pr_digest_format.py src/tests/test_pr_digest_job.py src/tests/test_telegram_outbox.py src/tests/test_layering.py -x` |
| Full suite (api) | `cd api && .venv/bin/python -m pytest -q` |
| Lint | `cd api && uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .` |
| Migrations (scratch DB) | `cd api && DATABASE_URL=sqlite+aiosqlite:///$TMPDIR/p12.db .venv/bin/alembic upgrade head && DATABASE_URL=sqlite+aiosqlite:///$TMPDIR/p12.db .venv/bin/alembic check && .venv/bin/alembic heads` (one head `0024`); plus `.venv/bin/python -m pytest -q src/tests/test_migrations.py -k "pr_digest or 0024"` |
| UI | `npm --prefix ui test -- GitHubPage` ; `cd ui && npx tsc -b && npx eslint src/widgets/GitHubStatus src/pages/GitHubPage` |
| Contract (prove no drift) | `cd api && .venv/bin/python -m src.export_openapi openapi.json && cd .. && npm --prefix ui run codegen && git diff --exit-code api/openapi.json ui/src/shared/api/generated/` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PRD-01 | unlinked PR stored; stale/replay never moves back; reviews; reconcile/discovery; prune; migration both ways | unit + integration + migration | `pytest -q src/tests/test_github_pr_store.py src/tests/test_migrations.py -k 0024` | ❌ Wave 0 (new file) / extend |
| PRD-02 | New/Waiting/trigger/state/in-flight/quiet | unit (pure) + job | `pytest -q src/tests/test_pr_digest.py src/tests/test_pr_digest_job.py` | ❌ new |
| PRD-03 | only eligible leads; DM rules; alone; escaping; counts-only log; switch | integration (fake transport) | `pytest -q src/tests/test_telegram_outbox.py src/tests/test_pr_digest_format.py src/tests/test_pr_digest_job.py -k "eligible or alone or log or disabled"` | extend / ❌ new |
| PRD-04 | jobs list + copy; no contract drift | api + ui | `pytest -q src/tests/test_github_status.py src/tests/test_meeting_notify.py -k jobs` ; `npm --prefix ui test -- GitHubPage` ; contract command | extend |
| PRD-05 | full suites; UAT smoke | full + script | full commands above; `bash .planning/phases/12-pr-digest/12-uat-smoke.sh` | ❌ (plan 12-06) |

### Sampling Rate
- **Per task commit:** the quick run for the touched files + ruff.
- **Per wave merge:** full api suite, ui suite for UI waves.
- **Phase gate:** full api + ui + tsc + eslint + build + alembic check + contract no-diff before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `api/src/tests/test_github_pr_store.py`, `test_pr_digest.py`, `test_pr_digest_format.py`, `test_pr_digest_job.py`
- [ ] `conftest.py` DELETE list entries for the three new tables
- [ ] helper to build a lead with a linked chat + PR rows (extend `telegram_helpers.py` / `github_helpers.py`)

## Proposed plan breakdown (tracer-first, ~6 plans)

| Plan | Wave | Content | Depends |
|---|---|---|---|
| **12-01** Schema | 1 | Migration `0024_pr_digest.py` (create `github_pull_requests`, `telegram_destinations`, `telegram_subscriptions`; one `outbound_telegram` rebuild: kind + `pub`, `destination_id`, `topic`); models; `conftest` order; `test_migrations` both ways; `alembic check`, one head. Reword PRD-03 (OQ2). | — |
| **12-02** Tracer | 2 | Thinnest end to end: `record_pr_snapshot` (insert/update, stale guard) at the top of `apply_pr_snapshot`; `publication_service` (TOPICS=`{"pr_digest"}`, ensure destination/subscription with baseline); `queue_publication` + topic-alone claim; a minimal `pr_digest` job (hourly key, `PR_DIGEST_ENABLED`, `needs`, `_off_reason`, appended to `JOBS`) that queues a one-line digest; one integration test: webhook delivery of an unlinked PR → next hour's job → fake transport receives one message for the lead only. Fix the two job-list tests. | 12-01 |
| **12-03** Store complete | 3 | `record_pr_review` (per-reviewer newest, dismissals, `review_state_for`), `ready_at` transitions, bot flag, `apply_discovered` early-return branch, reconcile path, `prune_pull_requests` in `prune`, layering one-writer rule, `test_github_pr_store.py` | 12-02 |
| **12-04** Digest rules + rendering | 3 (parallel with 12-03; touches different files) | `core/pr_digest.py` (New/Waiting/self/bots flag/trigger/ages), `pr_digest_format.py` (safe+esc, built links, caps, UTF-16 budget), full `pr_digest_service.run` (in-flight resolution, deliverability advance, quiet skip, subscription deletion for non-leads, counts-only log), `_stale_publications`, purity/layering tests, job tests | 12-02 |
| **12-05** UI + docs + gate | 4 | `jobCopy.ts` + `GitHubPage.test.tsx`; ADR 0030 + README + anchor case; ARCHITECTURE flow 33 / rule 38 / data model / security / deviations; CLAUDE.md; deploy/README "PR digest"; MIGRATIONS 0024 row; CHANGELOG; `.env.example`; full gate (api, ruff, alembic, ui, tsc, eslint, build, contract no-diff, MCP 37) | 12-03, 12-04 |
| **12-06** UAT | 5 | `12-uat-smoke.sh` (temp DB, real migrations, stored deliveries replayed through the worker functions, fake transport, assert one digest, then nothing on the next hour, then one after a new PR); `12-uat-runbook.md`; `checkpoint:human-verify` for the real dev-bot check only with the lead's yes (D-11) | 12-05 |

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | no new sign-in surface |
| V3 Session Management | no | — |
| V4 Access Control | yes | recipients = active, non-system leads (job) re-checked at claim (`may_get_dms` + `_stale_publications`); no REST/MCP surface |
| V5 Input Validation / Output Encoding | yes | people-written titles/logins/repos → `safe()` + `esc()`; links only built by `pr_url` for org repos; parser validates payloads with Pydantic |
| V7 Error Handling & Logging | yes | counts and codes only; no title, login, chat id or token in logs |
| V8 Data Protection | yes | chat ids never stored for `user_dm` (read at claim), never returned; PR bodies not stored |
| V6 Cryptography | no (HMAC unchanged) | — |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| HTML injection in Telegram via a PR title | Tampering | `esc` (quote=False), bot-only tags `<b>`, `<a href>` |
| Link spoofing (`html_url` or title URLs) | Spoofing | render only `pr_url(repo, number)` for `GITHUB_ORG` repos; previews off |
| Mention/command spam once a topic reaches a group/channel | Tampering | `telegram_cards.safe` |
| Stale/replayed delivery rewriting a snapshot | Tampering | `gh_updated_at` guard; HMAC + delivery-id dedupe (existing) |
| Digest to a demoted lead | Elevation | per-run subscription sync + claim-time `unsubscribed` skip |
| Private repo titles in a future public channel | Information disclosure | ADR 0030 follow-up: per-destination-kind privacy rule before any channel subscription |
| Flood / budget overrun | DoS | one in flight per subscription, hourly period, 10 rows/section, ≤ `TELEGRAM_TEXT_BUDGET` |

## Sources

### Primary (HIGH confidence — read this session)
- `api/src/services/github_parser.py` (snapshots, reviews, actions, dispatcher)
- `api/src/services/github_service.py` (inbox, `apply_parsed`, `apply_pr_snapshot`, `apply_review_fact`, `review_state_for`, team PR reads, reconcile apply, `_off_reason`, `job_states`, `pr_url`)
- `api/src/worker/runners.py` (reconcile, discovery), `api/src/worker/scheduler.py`, `api/src/worker/jobs.py`, `api/src/worker/telegram_outbox.py`, `api/src/worker/telegram.py:91`
- `api/src/models/github.py`, `api/src/models/telegram.py`, `api/src/models/notification.py`
- `api/src/services/telegram_outbox_service.py`, `api/src/services/telegram_service.py` (`unlink_user`, channel refusal)
- `api/src/integrations/telegram_format.py`, `api/src/integrations/telegram_cards.py`
- `api/alembic/versions/0017_telegram.py`, `0020_calendar.py`, `0023_db_schema.py`
- `api/src/tests/test_layering.py`, `conftest.py`, `test_migrations.py`, `test_github_status.py`, `test_meeting_notify.py`
- `ui/src/widgets/GitHubStatus/jobCopy.ts`, `JobsCard.tsx`, `ui/src/pages/GitHubPage/GitHubPage.test.tsx`, `ui/src/shared/lib/docAnchor.cases.json`
- `docs/adr/0023-telegram-notifications.md`, `docs/ARCHITECTURE.md`, `_docs/MIGRATIONS.md`, `CLAUDE.md`, `.planning/phases/12-pr-digest/12-CONTEXT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`

### Secondary / Tertiary
- None (no external documentation was needed; no library is added).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — nothing new; all reuse verified in code.
- Architecture: HIGH for the call graph and the outbox mechanics; MEDIUM for the recommended shapes (schema, state machine), which are reasoned choices for ADR 0030.
- Pitfalls: HIGH — each traced to a concrete line.

**Research date:** 2026-11-25
**Valid until:** 2026-12-25 (in-repo; re-check if Phases 10/11 change `telegram_outbox_service` or `github_service` before merge)

## RESEARCH COMPLETE
