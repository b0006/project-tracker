---
id: 0030
title: PR digest: an org-wide PR store and generic Telegram publications
status: accepted
date: 2026-11-25
deciders: Andrew (lead), Claude
---

## Context
- The lead wants to notice the team's new pull requests without watching GitHub: at most once an hour, a short private Telegram message listing the PRs opened since the last one and the PRs still waiting for review (Phase 12, D-01, D-02).
- The tracker stored only PRs that name a ticket: `ticket_git_links` holds one snapshot per ticket and PR ([ADR 0017](0017-github-status-snapshot-recompute.md)), so a PR without `UL-n` left no trace once the worker parsed its delivery.
- Every Telegram DM came from the bell ([ADR 0023](0023-telegram-notifications.md)): the fan-out turns `notifications` rows into `dm` outbox rows, and the DM rules (the one-a-minute interval, quiet hours, expiry, retries, the 403 unlink) live on that outbox path.
- Mid-discussion the lead added a plan for later (D-12): the bot will publish more than one kind of thing (releases, finished tickets, the weekly report) to more than one kind of place (a lead's DM, the team chat, a Telegram channel). The digest must not be hard-wired to "a lead's DM", and a later channel should need a bind flow and rows, never a schema migration.

## Options considered
1. **How the digest reaches Telegram:**
   - **A new bell reason** (the first D-05): the job writes an event-less `pr_digest` notice through `notify_user`, and the fan-out sends it like any other. It keeps "the bell is the source", but it needs a `notifications` rebuild to widen its CHECK, a bell row the UI must render, and it can never reach a channel, which has no per-user bell.
   - **`dm` rows with a marker and no schema change:** the digest is an ordinary `dm` row recognised by its `dedupe_key` prefix. No migration now, but the first chat publication needs a CHECK rebuild later, which D-12 rules out.
   - **Rebuild `outbound_telegram` now:** the kind CHECK gains `pub`, the table gains `destination_id` and `topic`, and a user-DM publication is a `dm` row with both set. One small rebuild; a later chat destination is code only.
   - **Every publication a `pub` row:** the DM claim would be generalised to two kinds, re-implementing the interval, quiet hours and the 403 unlink on the most delicate code for no gain.
   - **A second outbox table** (`outbound_publications`): create-table only, but a second sender, a second lease recovery and every DM rule twice.

   The rebuild chosen, with user-DM publications as `dm` rows.
2. **What "New" means:**
   - **GitHub's `created_at` against the time of the last digest:** a delivery that the worker processes late (a missed webhook found by the sweep, the nightly reconcile) carries an old `created_at` and would be missed.
   - **The store's id watermark plus the subscription's `since`:** New is a PR whose store id is above the last delivered digest's (`AUTOINCREMENT`, so a late delivery still gets a higher id) and that GitHub opened at or after the subscription began (so a deploy, or an old PR first seen now, floods nothing).

   The watermark plus `since` chosen.

## Decision
- **The PR store** (D-04, D-17): `github_pull_requests` holds one row per org PR, keyed by repo and number, whether or not it names a ticket: the title, URL, state, draft flag, author login, id and bot flag, the requested reviewers, the newest review per reviewer and the review state computed from them, GitHub's created and updated times, `ready_at`, `merged_at`, the source of the last write, `first_seen_at` and `updated_at`. No body is stored. `github_service` is its one writer: `record_pr_snapshot` runs first in `apply_pr_snapshot` (before the ticket links' stale return), with its own stale guard on GitHub's `updated_at` (equal seconds still apply) and no write at all when nothing changed; `record_pr_review` runs first in `apply_review_fact` (the newest review per reviewer, a dismissal wins a tie). The webhook, the nightly reconcile and discovery (a PR that names no ticket included) feed it; `link_pr` in the api process does not. The daily `prune` drops closed and merged PRs 30 days after GitHub last touched them (`PR_RETENTION`) and never an open one; ids are never reused.
- **Topic, subscription, destination** (D-12): a **topic** is one kind of publication and is code (`publication_service.TOPICS`; today only `pr_digest`, which may reach `user_dm` only; `telegram_subscriptions.topic` has no CHECK on purpose). A **destination** (`telegram_destinations`) is `user_dm` (one per user), `team_chat` or `channel`; only a channel row stores a chat id, so the chat ids of a user's DM and of the team chat stay where they are and are read at claim time. A **subscription** (`telegram_subscriptions`) is one destination and one topic, with `enabled` and the topic's own `state_json`. `publication_service` is the one writer of both tables.
- **Publications are a second DM source beside the bell.** This is a deliberate deviation from ADR 0023's "the bell is the source" (Phase 12 D-05, revised), scoped to topic subscriptions: the bell stays the only source of notice DMs, `log_event` and `notify_user` are untouched, and the digest writes no notification and no bell row. `telegram_outbox_service.queue_publication` is the only way a publication enters the outbox. For a `user_dm` destination it writes one `dm` row with `destination_id`, `topic` and no notification, due at `dm_not_before`, with an `expires_at`, insert-or-ignore on its `dedupe_key`; it refuses an unknown topic, a destination kind the topic may not reach, a destination that is not the subscription's and every kind but `user_dm`. So every DM rule applies, and `claim_next_dm` sends a topic row alone, never merged into the per-chat bell digest (which would cut a long digest behind a few bell lines and still mark it sent). `pub` is reserved for chat destinations; no code writes it yet.
- **The schema** (migration `0024_pr_digest`): the three tables, all `AUTOINCREMENT`, and one batch rebuild of `outbound_telegram` that widens its kind CHECK to `('dm', 'team_report', 'pub')` and adds `destination_id` (FK `SET NULL`, so a row outlives its destination as history) and `topic`. The rebuild follows the `_docs/MIGRATIONS.md` rule: the table has no FTS index and no trigger, and nothing references it. It is deploy-safe with the 0023 release, and the downgrade keeps every row it can.
- **The job and its period** (D-03, D-17): `pr_digest` is a DB job, listed last in `JOBS`, with the period `h:<TEAM_TZ YYYY-MM-DDTHH>`; only the current hour runs, so a stale retried period does nothing. Each run subscribes every active, non-system lead (D-01) and baselines a new subscription at the store as it is (the highest id, the PRs waiting now, `since` = now), so a deploy sends nothing.
- **The rules of one run, per subscription, in order:**
  1. **Quiet hours** (D-05 revised): a `user_dm` destination follows `TELEGRAM_QUIET_HOURS` in `TEAM_TZ`; inside the window the state is untouched and nothing is queued, so the first run after it sends one digest covering the night.
  2. **One in flight** (D-06): the in-flight row is found by its `dedupe_key` (`p:<subscription id>:<hour key>`), never by its id. Pending or sending before its expiry holds the subscription; sent, or pruned, becomes the committed state; failed, skipped or past its expiry is dropped and its PRs come back in the next digest.
  3. **Only to someone who can read it** (D-16): a lead who cannot get DMs now (Telegram off, unlinked, DMs off) gets no row, and the committed state moves to the current one, so linking later replays nothing.
  4. **Only when something is new** (D-03): a PR in New, or a PR that started waiting since the committed state. The same list never goes out twice, and a digest that goes out shows the whole Waiting list.
  5. **Counts only in the log** (D-08): one line per run, `pr digest: queued N, nothing new N, held N, not deliverable N, disabled N`.
- **The content** (D-02, D-08, D-10, D-14, D-15): New (in GitHub's creation order, tagged `draft`, `merged`, `closed` or `waiting for review`) and Waiting for review (open, ready, `review_required`, oldest first by `ready_at`; a PR in New is not repeated), each row `repo#n title — author (age)`. The recipient's own PRs (by the bound GitHub id, else the login ignoring case) and bot-authored PRs (`INCLUDE_BOTS = False`, a one-line switch) are left out of both sections, so a bot never triggers a digest alone. Every people-written string goes through `telegram_cards.safe` and then HTML escaping; the only links are `https://github.com/<repo of GITHUB_ORG>/pull/<n>`, built by `core/pr_digest.org_pr_url`, and the stored URL is never rendered. At most 10 rows a section, then `…and N more` as plain text with no link, and rows are added only while the whole message fits `TELEGRAM_TEXT_BUDGET` in UTF-16 units, so the digest is always one message. English copy.
- **Eligibility** (D-16): Telegram code never writes subscriptions (unlinking, `/stop`, a 403 or DMs off leave the row as it is); the outbox's claim only reads them. The job's sync turns off the subscription of anyone who is no longer an active lead (`state_json.off` = `not_eligible`, in-flight dropped) and turns it on again, with a fresh baseline, if they are promoted again; a subscription disabled any other way stays off. A waiting digest whose subscription is gone or disabled is skipped at claim (`unsubscribed`).
- **The switch** (D-07, D-13): `PR_DIGEST_ENABLED` (default true); off, the job is skipped and `/github` shows it turned off. There is no interval key: D-07 made `PR_DIGEST_INTERVAL_MINUTES` optional, and the anti-Jira rule (no configuration surface) keeps it out. No UI for subscriptions (the lead's is automatic) and no REST, OpenAPI or MCP change (MCP stays at 37 of 37); the `/github` Scheduled jobs card names the job.

## Consequences
**Easier:**
- The lead sees the team's new work and the review queue in one message an hour, at most, and nothing when nothing changed.
- A later publication is a topic in code; a later channel is a bind flow, rows and a sender, with no migration.
- The digest inherits every DM rule and the DM tests because it is a DM row.

**Harder:**
- The store starts empty at deploy: it fills from new deliveries and the nightly reconcile, with no backfill, so the first digests show only PRs GitHub delivers after the deploy.
- "Every org PR" holds only with the org hook (`GITHUB_HOOK_SCOPE=org`). With a repo hook the store holds that repo's PRs only.
- The digest shares the one-a-minute interval with the lead's bell DMs (one chat, one minute), so a digest can wait a minute behind a bell DM, and the reverse.
- A code rollback with 0024 still applied lets the 0023 sender merge a waiting digest into a bell digest. That is harmless, and the downgrade deletes waiting topic rows for the same reason.
- `outbound_telegram` is one more table a migration has rebuilt in batch mode; a later rebuild repeats the migration test's checks.
- Two DM sources means the rule "the bell is the source" now has one named exception, recorded here and as rule 38 in the architecture.

## Follow-ups
- **A channel:** a bind flow (`channel_post` in the poll's `ALLOWED_UPDATES`, the bot as the channel's admin, a `channel` destination row with its chat id, title and `bound_by`), subscriptions, and the `pub` claim path under the team-report rules (no quiet hours, a gap between posts, a `binding_gen` check, `unknown_outcome` never resent).
- **A privacy rule per destination kind before any channel subscription,** so the titles of private org repos never reach a public channel.
- **Deferred:** digests for members, the PR digest in the team chat, and a Settings or `/github` control for subscriptions (D-13).
- **The real-Telegram check** on the dev bot happens only with the lead's yes (D-11, plan 12-07); its result is recorded in that plan's summary.
- See [the architecture](../ARCHITECTURE.md) for flow 33 and rule 38.
