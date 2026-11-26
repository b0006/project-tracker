# Phase 12: PR Digest - Context

**Gathered:** 2026-11-25 (the lead asked: "can you check new PRs each hour and ping me if I have any — I mean the bot"; then answered: only the lead, in a private chat; new PRs plus PRs waiting for review; then "Да, фаза 12" to the proposal). Remaining points take the recommended option.
**Status:** Ready for planning
**Plans against:** branch `feat/pr-digest`, stacked on `feat/db-schema-view` (PR #5, Phase 11) which is stacked on `feat/telegram-queries` (PR #4, Phase 10); neither merged. Migration head `0023_db_schema` (next `0024`); ADR next 0030; MCP at its 37-tool cap.

**Workflow note:** the hand-written `CLAUDE.md` now says "solo repo, no PRs, commit to main". The lead has not yet said how to land Phases 10-12 (their PRs are open). This phase stays on its own branch and is offered as a PR stacked on #5 until the lead says otherwise; nothing is merged into `main` without the lead's yes.

**Working tree note:** the checkout has ~60 untracked iCloud duplicate files named `* 2.md` / `.gitkeep 2` under `.planning/phases/08-*` and `09-*` and elsewhere. They are not ours: never `git add -A`, `git add .` or `git add .planning`; always add explicit paths.

## Why

The lead wants to notice new pull requests and PRs waiting for review without watching GitHub. The team already uses the tracker's Telegram bot (ADR 0023, Phase 10 queries).

## What exists today

- GitHub webhook (ADR 0017): `POST /api/v1/github/webhook` stores every delivery of the org's repos in `github_deliveries`; the worker parses (`github_parser`) and applies (`github_service`). `pull_request`, `pull_request_review`, `check_suite`, `status`, `push`, `create`, `delete` are handled. **PR snapshots are stored only in `ticket_git_links`, per ticket the PR names (`UL-n`)**; a PR that names no ticket is dropped after parsing. The nightly `github_reconcile` (with a token) refetches open PRs of linked tickets.
- Telegram DMs (ADR 0023): the bell is the source. The worker's fan-out reads `notifications` above a watermark and queues `outbound_telegram` `dm` rows for a fixed set of reasons (`assigned`, `mention`, `review_requested`, `blocked_on_you`, `report_reminder`, the five meeting reasons) for active, linked users with DMs on; quiet hours `22-09`, one DM a minute, retries, expiry `TELEGRAM_DM_MAX_AGE`. `notify_user` is the only writer of event-less notices; the reasons are pinned by the DB CHECK `ck_notifications_event_or_reminder` and `test_layering.py` (`EVENTLESS_REASONS`), so a new event-less reason needs a migration that rebuilds `notifications` (done before in 0012/0015/0017/0019/0020; allowed: no FTS, no triggers, nothing references it).
- Jobs: worker `JOBS` registry claimed in `scheduled_runs` (`friday_drafts`, `daily_reminder`, `meeting_notify` every minute, etc.); the `/github` Scheduled jobs card lists them with copy in `ui/src/widgets/GitHubStatus/jobCopy.ts`.
- `review_requested` DMs already reach a reviewer the moment they are requested (only for PRs linked to tickets).

## Phase Boundary

**In scope:** a store of every org PR snapshot (from the webhook and the reconcile); an hourly digest job for leads; delivery through the bell → Telegram DM path; the jobs-card line; tests; docs.
**Out of scope:** digests for members; the team chat; any new GitHub API call or token requirement; per-repo filters or settings UI; MCP tools; changes to how tickets move; review automation.

## Implementation Decisions

- **D-01: Recipient (LOCKED, the lead).** Only leads (active, non-system, role `lead`), privately. With Telegram not linked or DMs off, the bell still shows it (if the bell route is chosen, D-05).
- **D-02: Content (LOCKED, the lead: "New + waiting for review").** Two sections:
  - **New** — PRs of the org opened since the recipient's previous digest (by `created_at`), excluding PRs authored by the recipient's own GitHub account (`users.github_user_id` / `github_login`), excluding bot authors; drafts included and marked `draft`.
  - **Waiting for review** — open, not draft, whose latest review decision is neither approved nor changes requested (no review yet, or only comments), excluding the recipient's own PRs; each with its age (since it was opened or last marked ready).
  Rows: `repo#number title — author (age)`; capped (e.g. 10 per section, then "…and N more") with a link to the PR list on GitHub or the tracker's `/github` page.
- **D-03: When to send (recommended).** Hourly, and only when something is new since the recipient's previous digest: a PR in New, or a PR that entered Waiting since then. Otherwise nothing is sent (no repeated identical lists). Each digest still shows the whole Waiting list when it is sent.
- **D-04: Storage (recommended; migration 0024).** A new table of PR snapshots keyed by (repo, number): title, author login/id and bot flag, state (open/closed/merged), draft, requested reviewers, a derived review decision (from `pull_request_review` events), `created_at`, `updated_at` (GitHub's, for ordering: a stale delivery never overwrites a newer snapshot), `ready_at`, url. Written only by `github_service` from the same parsed snapshots that feed `ticket_git_links` (one writer, in the inbox transaction), and by the reconcile. Pruned for PRs closed more than N days. Create-table only; no change to `tickets`, `comments` or `ticket_git_links`.
- **D-05: Delivery (recommended, the researcher confirms).** Through the bell: a new event-less reason (e.g. `pr_digest`) written by `notify_user` from the digest job, with the digest's structured payload (no URLs other than github.com PR links), and added to the Telegram DM reasons. This keeps ADR 0023's "the bell is the source" and gives quiet hours, interval, retries and expiry for free. It needs the `notifications` CHECK widened (a rebuild of `notifications`, like 0019/0020) and `EVENTLESS_REASONS` updated. Alternative if the rebuild is judged too heavy: a new `outbound_telegram` kind queued by the job (like team-report parts) — the researcher weighs both and the planner records the choice in ADR 0030.
- **D-06: Per-recipient state.** The digest remembers, per lead, the time (or the PR id watermark) of the last digest and the set of PRs that were in Waiting, so D-03's "something new" is exact across restarts (a small table or columns; part of migration 0024).
- **D-07: Settings.** `PR_DIGEST_ENABLED` (default true), optionally `PR_DIGEST_INTERVAL_MINUTES` (default 60; the job runs hourly). Names only in docs.
- **D-08: Safety.** PR titles, logins and repo names are people-written: neutralise like other DMs (HTML escape for the DM digest renderer; `@` handling as the bell/DM path does today). Only `https://github.com/<org>/…/pull/<n>` links. Logs carry counts and codes only. No GitHub call; no token needed.
- **D-09: No REST/MCP change** unless the bell payload type needs a schema addition for the UI to render the new reason (then OpenAPI + codegen; the bell UI shows a one-line "PR digest: N new, M waiting" linking to `/github` or GitHub). The `/github` Scheduled jobs card lists "PR digest".
- **D-10: Language.** English copy, like every DM.
- **D-11: Real-Telegram check** only with the lead's yes (same dev-bot setup as Phase 10's pending 10-07); automated tests use the fake transport.

### Claude's Discretion

Table and job names, caps, the exact "Waiting" decision rule from review events, the digest layout, whether reconcile also feeds the store when there is no token (it doesn't run then).

## Canonical refs

- `CLAUDE.md` (GitHub, Telegram, Worker, invariants: one writer per table, `notify_user` only for event-less reasons, Telegram code never writes notifications, no network in a transaction, migrations deploy-safe, never batch on tickets/comments)
- `docs/adr/0017-*.md`, `docs/adr/0023-telegram-notifications.md`, `docs/adr/README.md` (next 0030)
- `api/src/services/github_service.py`, `github_parser.py`, `api/src/models/github.py`, `api/src/worker/{jobs,scheduler,runners,telegram_outbox}.py`, `api/src/services/{notification_service,telegram_outbox_service}.py`, `api/src/integrations/telegram_format.py`
- `api/alembic/versions/0020_calendar.py` (the latest notifications rebuild), `_docs/MIGRATIONS.md`
- `api/src/tests/test_layering.py`, `test_telegram_*`, `test_github_*`
- `ui/src/widgets/GitHubStatus/jobCopy.ts`, `ui/src/widgets/NotificationsPanel/`, `ui/src/entities/Notification/`

## Deferred Ideas

- Digests for members (their own review queue), the team chat, a per-user schedule, filters by repo.

## Lead's addition (2026-11-25, mid-discussion): design for a future channel

> "In future I will add a channel that will publish updates there, so plan the phase with that in mind, so I can extend the Telegram bot further without a big migration."

- **D-12: Destinations and topics, generic now (LOCKED intent, the lead).** The digest must not be hard-wired to "a lead's DM". Model the bot's outgoing publications as **topics** (today one: `pr_digest`; later e.g. `releases`, `ticket_done`, `weekly_report`) delivered to **destinations** (today: a lead's private chat; later: the bound team chat, a Telegram **channel**, a forum topic). Phase 12 creates the generic schema in migration 0024 so that a later channel is only: a bind flow for a channel (ADR 0023 deferred channels: bot as channel admin, `channel_post` updates) plus rows, **no schema migration**. Concretely (researcher/planner refine): a destinations table (kind `user_dm | team_chat | channel`, CHECK already allowing `channel`; a reference to the user or the chat binding; never exposing chat ids), a subscriptions table (destination × topic, enabled, per-subscription state such as the last-sent watermark/fingerprint used by D-03/D-06), and the outbound queue able to carry a publication for any destination kind (reuse `outbound_telegram` with a generic kind if its columns allow, or add the needed nullable columns now). The renderer and the "send only when something is new" rule are per topic; the delivery rules (quiet hours apply to DMs; channels/team chat follow the team-report rules) are per destination kind.
- **D-05 revised:** because a channel post cannot come from the per-user bell, the digest is delivered through the **publication path** (topic → subscriptions → outbound rows), not through a new bell reason; therefore no `notifications` rebuild is needed. The lead's DM subscription to `pr_digest` is created/ensured for active leads (and dropped when a user stops being an active lead or unlinks). Keep ADR 0023's guarantees for DMs: quiet hours, one-a-minute interval, retries, expiry, unlink on 403. ADR 0030 records that publications are a second DM source beside the bell (a deliberate deviation from "the bell is the source"), scoped to topic subscriptions.
- **D-13: No UI for subscriptions in this phase** (the lead's subscription is automatic); the schema and service API leave room for a later Settings/`/github` control and a channel bind. `PR_DIGEST_ENABLED=false` disables the topic.

## Decisions after research (2026-11-25, recommended options)

- **D-14: Bots.** Bot-authored PRs (Dependabot, Renovate, any `is_bot` author) are left out of both sections, so a bot never triggers a digest alone. A one-line pure flag if the lead wants them back.
- **D-15: "…and N more"** is plain text with no link (only PR links are allowed, D-08).
- **D-16: Unlink / not a lead any more.** Subscriptions are never deleted by Telegram code (one writer: the digest job's sync); while the lead cannot receive DMs the job moves the subscription's state forward without queueing, so nothing floods on relink. A user who is no longer an active lead has the subscription disabled by the job's sync. ADR 0030 records this.
- **D-17: Shape (from research).** Migration 0024: `github_pull_requests` (one row per org PR, AUTOINCREMENT id, unique repo+number, one writer `github_service.record_pr_snapshot` / `record_pr_review`, stale guard on GitHub's `updated_at`, closed PRs pruned after 30 days); `telegram_destinations` (kind `user_dm | team_chat | channel`) and `telegram_subscriptions` (destination × topic, `state_json`); a batch rebuild of `outbound_telegram` (allowed: no FTS, no triggers, nothing references it) widening `kind` with `pub` and adding nullable `destination_id` (FK SET NULL) and `topic`. A `pub` row to a user DM is sent alone (never merged into the per-chat digest) under the DM rules. The job `pr_digest` is a DB job, period `h:<TEAM_TZ YYYY-MM-DDTHH>`, gated by `PR_DIGEST_ENABLED`, skipped during quiet hours, one row in flight per subscription (tracked by `dedupe_key`), "New" = store id above the subscription's watermark and created at or after the subscription; a new subscription starts from the current state (no flood on deploy). Rendering in a new pure `integrations/pr_digest_format.py` (`telegram_cards.safe` then HTML escape, links only built as `https://github.com/<GITHUB_ORG repo>/pull/<n>`, 10 rows per section, within `TELEGRAM_TEXT_BUDGET`).
- **D-18: Landing.** No deploy step in this phase; UAT on the fake transport; a real-Telegram check only with the lead's yes (it can share the Phase 10 dev-bot session).
