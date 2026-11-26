---
phase: 12-pr-digest
verified: 2026-11-25T21:30:00Z
status: human_needed
score: 12/12 must-haves verified
covered_files: [".env.example",".planning/phases/12-pr-digest/12-01-PLAN.md",".planning/phases/12-pr-digest/12-01-SUMMARY.md",".planning/phases/12-pr-digest/12-02-PLAN.md",".planning/phases/12-pr-digest/12-02-SUMMARY.md",".planning/phases/12-pr-digest/12-03-PLAN.md",".planning/phases/12-pr-digest/12-03-SUMMARY.md",".planning/phases/12-pr-digest/12-04-PLAN.md",".planning/phases/12-pr-digest/12-04-SUMMARY.md",".planning/phases/12-pr-digest/12-05-PLAN.md",".planning/phases/12-pr-digest/12-05-SUMMARY.md",".planning/phases/12-pr-digest/12-06-PLAN.md",".planning/phases/12-pr-digest/12-06-SUMMARY.md",".planning/phases/12-pr-digest/12-07-PLAN.md",".planning/phases/12-pr-digest/12-07-SUMMARY.md",".planning/phases/12-pr-digest/12-uat-smoke.py",".planning/phases/12-pr-digest/12-uat-smoke.sh","CHANGELOG.md","CLAUDE.md","_docs/MIGRATIONS.md","api/alembic/versions/0024_pr_digest.py","api/src/core/config.py","api/src/core/pr_digest.py","api/src/integrations/pr_digest_format.py","api/src/models/__init__.py","api/src/models/github.py","api/src/models/telegram.py","api/src/services/github_service.py","api/src/services/pr_digest_service.py","api/src/services/publication_service.py","api/src/services/telegram_outbox_service.py","api/src/tests/conftest.py","api/src/tests/pr_digest_helpers.py","api/src/tests/test_deploy_worker.py","api/src/tests/test_docs_sync.py","api/src/tests/test_github_pr_store.py","api/src/tests/test_github_status.py","api/src/tests/test_layering.py","api/src/tests/test_meeting_notify.py","api/src/tests/test_migrations.py","api/src/tests/test_pr_digest.py","api/src/tests/test_pr_digest_content.py","api/src/tests/test_pr_digest_format.py","api/src/tests/test_pr_digest_job.py","api/src/tests/test_pr_digest_schema.py","api/src/tests/test_publication_outbox.py","api/src/worker/jobs.py","api/src/worker/scheduler.py","deploy/README.md","docs/ARCHITECTURE.md","docs/adr/0023-telegram-notifications.md","docs/adr/0030-pr-digest-publications.md","docs/adr/README.md","ui/src/pages/GitHubPage/GitHubPage.test.tsx","ui/src/shared/lib/docAnchor.cases.json","ui/src/widgets/GitHubStatus/jobCopy.ts"]
covered_digest: "v4:sha256:fd9c54e2193adc6e9c805c0bb419fc6a8e1dbf7430846cc775c2d799a6362e49"
behavior_unverified: 0
overrides_applied: 0
advisory:
  - finding: "The shared DM send step logs the internal user id for every DM, a pr_digest topic row included (`telegram: DM to user N sent (1 rows)`, api/src/worker/telegram_outbox.py:270, seen in the smoke output). ARCHITECTURE rule 38 / CLAUDE.md say publications log counts only, with no user id."
    category: other
    reason: "This line is older than Phase 12 (ADR 0023's send step) and is not a Phase 12 change. The digest's own code logs counts only (pr_digest_service.py:313-325). The numeric id is internal, not personal data. It can be resolved either way: narrow rule 38's wording to 'the publication code', or drop the id from the send-step line when the row has a topic."
    evidence_status: "observed in the smoke log; no test asserts either way"
human_verification:
  - test: "On a local stack open /github as a lead (desktop and 320 px), then set PR_DIGEST_ENABLED=false, restart the api and reload (12-uat-runbook.md, Human checks 1)"
    expected: "Scheduled jobs lists 'PR digest' right after 'Meeting notices' with 'hourly outside the quiet hours: new PRs and PRs waiting for review, to leads on Telegram'. At 320 px the row wraps and the page does not scroll sideways. Turned off, it shows the Off tag and 'Turned off in the server settings.'"
    why_human: "The layout at 320 px and the live jobs view need a browser. The vitest cases in GitHubPage.test.tsx:910 and :949 cover the copy and the Off state in jsdom only."
  - test: "Only with the lead's yes: PR_DIGEST_REAL_YES=yes bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real against the dev bot (12-uat-runbook.md, Human checks 2), batched with Phase 10's pending 10-07"
    expected: "One message with the bold header 'PR digest · 2 new · 2 waiting for review' and a bold New section. Each row starts with a tappable repo#number to a github.com org pull URL. The hostile title shows as plain text, there is no link preview card and nothing else arrives. Record the result in ADR 0030 Follow-ups."
    why_human: "Only the lead's Telegram client shows the rendering, the tappable links and the preview behaviour (D-11). The lead chose to defer it."
---

# Phase 12: PR Digest Verification Report

**Phase Goal:** As the lead, I want the tracker's Telegram bot to send me, at most once an hour, a short DM listing the team's pull requests opened since the last digest and those still waiting for review, so that I notice new work without watching GitHub.
**Verified:** 2026-11-25T21:30:00Z
**Status:** human_needed
**Re-verification:** No. This is the first verification.
**Scope:** branch `feat/pr-digest`, HEAD 27057a6e, phase diff base d2e51d00 (40 changed non-planning files). Untracked iCloud `* 2.*` copies were ignored.

## Goal Achievement

### Observable Truths

The table holds the roadmap success criteria SC1..SC5 and the plan must-haves merged into them. Plan truths that only restate a criterion were deduplicated.

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | **SC1 / PRD-01.** Every org PR the webhook or the nightly reconcile delivers is kept as one snapshot row (repo, number, title, author, state, draft, requested reviewers, review decision, created/updated, url), whether or not it names a ticket. Re-deliveries and stale snapshots never move it backwards. | ✓ VERIFIED | `github_service.record_pr_snapshot` (github_service.py:617-687) is the upsert. It ignores a snapshot whose `updated_at` is strictly older than the stored one (l.666), writes nothing on an unchanged redelivery (l.683), and sets `ready_at` on the move to ready. It is called first in `apply_pr_snapshot` (l.790), before the ticket-link logic. Discovery calls it for a PR that names no ticket (l.2656), and reconcile reaches it via `apply_pr_snapshot`. Reviews go through `record_pr_review` (l.1595, called at l.1633), which keeps the newest review per reviewer. There is no body column. Tests: `test_github_pr_store.py::test_tracer_review_deliveries_decide_the_stored_review_state`, `test_replays_in_any_order_and_any_number_of_times_end_in_the_same_row`, `test_an_equal_second_applies_and_a_strictly_older_snapshot_changes_nothing`, `test_a_late_review_still_lands_on_a_newer_snapshot`, `test_reconcile_stores_the_fetched_pr_and_its_reviews`, `test_discovery_stores_a_pr_that_names_no_ticket`, `test_no_pr_body_is_stored`, `test_link_pr_leaves_the_store_alone`. |
| 2 | **Store retention (12-03).** Closed and merged PRs are pruned 30 days after `gh_updated_at`. Open PRs are never pruned, and ids are never reused. | ✓ VERIFIED | `prune_pull_requests` (github_service.py:708) deletes only `state IN (closed, merged)` rows older than `PR_RETENTION` (30 d). It is called from `jobs.prune` (jobs.py:183). Tests: `test_the_prune_drops_month_old_closed_prs_and_keeps_every_open_one`, `test_a_pruned_top_id_is_never_reused`, `test_the_prune_leaves_subscriptions_destinations_and_pending_rows_alone`. |
| 3 | **SC2 / PRD-02 (selection).** "New" lists PRs opened since the last digest and not authored by the recipient. "Waiting for review" lists open PRs that are not drafts and have no approval and no changes requested. Each row shows repo#number, title, author and age. | ✓ VERIFIED | `core/pr_digest.select` (pr_digest.py:159-188). New = id above `committed_seq` and created at or after `since`. Waiting = `is_waiting` (l.102: open, not draft, `review_required`). Own PRs are matched by id, else by login ignoring case (`is_own`, l.114), and bots are dropped (l.124). The row format is in `pr_digest_format._row` (l.72). Tests: `test_pr_digest.py` (20 cases: `test_own_prs_are_out_of_both_sections_and_never_trigger`, `test_closed_merged_draft_or_reviewed_prs_never_wait`, `test_new_is_in_creation_order_and_waiting_oldest_ready_first`, `test_age_label`, `test_tags` …) and `test_pr_digest_content.py::test_tracer_the_digest_lists_new_and_waiting_under_the_leads_rules`. Note: the review fixes WR-02/WR-03 deliberately keep two kinds of PR out of Waiting: PRs the store first saw more than 6 h after they opened (`review_known`) and open PRs untouched for 30 days (`stale`). ADR 0030 l.56, CLAUDE.md and deploy/README document this. It is a conservative narrowing that avoids a false "waiting". |
| 4 | **SC2 / PRD-02 (cadence).** A digest is built once an hour and sent only when something is new: a new PR, or a PR that newly entered Waiting. The same list never goes out twice. | ✓ VERIFIED | The period is the `TEAM_TZ` hour (`hour_key`, pr_digest_service.py:86), and only the current hour runs (scheduler.py:231-236). `trigger` (pr_digest.py:186) fires only on New, or on a waiting id that is not in `committed_waiting`. A run with nothing new queues nothing and only shrinks the waiting set (pr_digest_service.py:276-286). Tests: `test_pr_digest_job.py::test_tracer_a_webhook_pr_reaches_the_lead_as_one_digest_and_nobody_else` (the next hour sends nothing), `test_the_period_is_the_team_hour`, `test_a_stale_period_does_nothing`, `test_a_pr_that_leaves_waiting_and_comes_back_triggers_a_digest`, `test_a_nothing_new_run_never_adds_to_the_committed_waiting_set`, and `test_pr_digest.py::test_the_same_waiting_set_does_not_trigger`. Smoke run by the verifier: digest 1, then "the next hour: ok (nothing new, nothing sent)", then digest 2. |
| 5 | **SC3 / PRD-03 (recipients).** The digest reaches only active, non-system leads with a linked Telegram and DMs on. Members never get it. A demoted lead is unsubscribed, and an undeliverable lead gets no backlog after relinking. | ✓ VERIFIED | `publication_service._active_leads` / `TOPIC_RECIPIENTS` (publication_service.py:42-57). `sync_user_subscriptions` (l.101) disables a subscription with the `not_eligible` marker and re-enables it with a fresh baseline. Rule 3, the undeliverable advance, is at pr_digest_service.py:256-265. At claim, `_stale_publications` (telegram_outbox_service.py:699, run at l.754) re-checks the subscription and eligibility. Tests: `test_tracer_a_webhook_pr_reaches_the_lead_as_one_digest_and_nobody_else`, `test_an_undeliverable_lead_gets_no_backlog_after_relinking`, `test_a_former_lead_is_unsubscribed_and_their_waiting_digest_never_sent`, `test_a_lead_promoted_again_starts_from_a_fresh_baseline`, `test_a_subscription_turned_off_without_the_marker_stays_off`, `test_publication_outbox.py::test_a_digest_queued_for_a_lead_who_stops_being_one_is_skipped_at_claim`. |
| 6 | **SC3 / PRD-03 (generic path + DM rules).** Delivery goes topic → subscription → destination. A future channel or team chat needs no migration. The existing DM rules apply: quiet hours, the interval, retries, expiry and unlink on 403. | ✓ VERIFIED | Schema: `telegram_destinations` with kind CHECK `user_dm, team_chat, channel` and `chat_id` set only on a channel, plus `telegram_subscriptions` whose `topic` has no CHECK (0024_pr_digest.py:126-190). `outbound_telegram` gains kind `pub`, `destination_id` and `topic` (l.192). `queue_publication` (telegram_outbox_service.py:953) writes a `dm` row with `dm_not_before`, `expires_at` and insert-or-ignore on the dedupe key, and refuses any destination that is not a `user_dm`. The claim sends a topic row alone (l.815) through the shared `record_dm` (retries/403). The job holds the quiet hours (`_held`, pr_digest_service.py:166), and only one digest is in flight at a time (`_inflight_outcome`, l.174). Tests: `test_pr_digest_schema.py::test_destinations_one_dm_per_user_and_a_chat_id_only_on_a_channel`, `test_outbox_kind_admits_pub_and_a_row_outlives_its_destination`, `test_publication_outbox.py::test_a_topic_row_queued_first_goes_alone_then_the_bell_digest`, `test_a_topic_row_waits_out_the_interval_after_a_sent_dm`, `test_a_topic_row_queued_in_the_quiet_hours_is_due_at_nine`, `test_a_403_on_a_topic_row_unlinks_the_lead_and_skips_their_rows`, `test_an_expired_topic_row_fails_at_claim_and_is_never_sent`, `test_queue_publication_refuses_a_chat_destination`, and `test_pr_digest_job.py::test_tracer_a_night_of_prs_arrives_as_one_morning_digest`, `test_a_pending_digest_holds_the_subscription`, `test_the_prs_of_a_failed_send_come_back_in_the_next_digest`, `test_a_pending_digest_past_its_expiry_no_longer_holds`. |
| 7 | **SC3 / PRD-03 (safety).** People-written text is escaped and neutralised, the only links are org PR links, logs carry counts and codes only, and `PR_DIGEST_ENABLED=false` turns the digest off. | ✓ VERIFIED | Every title, login and repo goes through `safe` then `esc` (pr_digest_format.py:67-80). Links come only from `org_pr_url` (pr_digest.py:191, owner = `GITHUB_ORG`, `[A-Za-z0-9._-]`), and the stored url is never rendered. Each run logs one counts-only line (pr_digest_service.py:313-325), and a failing subscription is logged by class only (l.218). The switch is `PR_DIGEST_ENABLED` (config.py), checked by `_pr_digest_on` (scheduler.py:239) and shown as `turned_off` in the jobs view (github_service.py:2784). Tests: `test_pr_digest_format.py::test_hostile_titles_logins_and_repos_are_neutralised`, `test_only_org_repos_get_a_link`, `test_the_overflow_line_never_carries_a_link`, `test_pr_digest_job.py::test_a_hostile_title_reaches_the_dm_escaped`, `test_each_run_logs_one_counts_only_line`, `test_with_the_switch_off_the_job_writes_nothing`, `test_github_status.py::test_the_pr_digest_shows_as_turned_off_by_its_setting`. See the advisory on the older send-step log line that carries a user id. |
| 8 | **Content limits (12-04).** At most 10 rows a section, then a plain `…and N more` with no link. Titles are cut on words. The message stays within `TELEGRAM_TEXT_BUDGET` in UTF-16 units. | ✓ VERIFIED | `SECTION_MAX`, `TITLE_MAX` and the budget-fitting loop are in pr_digest_format.py:44-149. Tests: `test_each_section_shows_ten_rows_then_a_plain_overflow_line`, `test_astral_titles_and_long_logins_stay_within_the_default_budget`, `test_the_minimum_budget_still_fits_with_fewer_rows`, `test_a_long_title_is_cut_on_words_before_escaping`, `test_the_english_copy_is_exact`. |
| 9 | **One-writer and purity locks (12-05, rule 38).** Only `github_service` writes the PR store, only `publication_service` writes destinations and subscriptions, and only `queue_publication` queues a publication. No chat-destination or `pub` writer exists. The pure modules keep their import allow-lists. | ✓ VERIFIED | `test_layering.py::test_only_github_service_writes_the_pr_store` (l.761), `test_only_publication_service_writes_destinations_and_subscriptions` (l.771), `test_no_app_module_queues_a_publication_to_a_chat` (l.857), `test_only_the_outbox_service_queues_a_publication` (l.932, added at 27057a6e), `test_pr_digest_is_pure` (l.953), `test_pr_digest_format_is_pure` (l.961), `test_the_pr_digest_service_imports_no_client_no_bell_writer_and_no_worker` (l.994), `test_the_publication_service_imports_no_client_no_outbox_and_no_worker` (l.1007). Each rule also has self-tests that catch every write form. |
| 10 | **SC4 / PRD-04.** There is no REST contract or MCP change. The `/github` Scheduled jobs card lists the digest job. ADR, ARCHITECTURE, CLAUDE.md, deploy/README and CHANGELOG are updated. | ✓ VERIFIED | `git diff --stat d2e51d00..HEAD -- api/openapi.json ui/src/shared/api/generated api/src/api api/src/mcp_server api/src/schemas ui/nginx.conf` is empty, so MCP stays at 37 tools. `JOB_COPY` has the `pr_digest` row (jobCopy.ts:25), tested by `GitHubPage.test.tsx:910` (the row after Meeting notices) and `:949` (Off when turned off). The `pr_digest` Job is in `JOBS`, listed last (scheduler.py:381), and `test_github_status.py:561` checks it. Docs: `docs/adr/0030-pr-digest-publications.md` (accepted, indexed in adr/README.md:38; ADR 0023 is marked amended), ARCHITECTURE flow 33 (l.384) and rule 38 (l.471), CLAUDE.md's PR digest bullet and rule, deploy/README "PR digest" (l.541-553) plus the worker line (l.109), CHANGELOG "Phase 12" entry, `.env.example:92`, and the `_docs/MIGRATIONS.md` 0024 row. The 320 px visual check stays a human item. |
| 11 | **SC5 / PRD-05 (migration).** The migration is deploy-safe and preserves data. The only rebuild is `outbound_telegram`. The downgrade drops only waiting topic and `pub` rows, and there is one head. | ✓ VERIFIED | 0024_pr_digest.py has a create-table-only upgrade plus one `batch_alter_table("outbound_telegram", recreate="always")` (l.192). Its downgrade deletes `pub` rows and pending/sending topic rows (l.209-211). Tests (run in the verifier's targeted pass): `test_migrations.py::test_pr_digest_migration_rebuilds_outbound_telegram_and_keeps_every_row`, `test_pr_digest_migration_accepts_the_previous_release_rows`, `test_pr_digest_migration_downgrade_drops_waiting_publications_only`, `test_pr_digest_migration_round_trip_restores_the_same_schema`, `test_pr_digest_kind_prev_is_the_0017_check`. The orchestrator reports scratch `alembic upgrade` → 0024, a clean `alembic check` and one head at 779acce8. |
| 12 | **SC5 / PRD-05 (suites + UAT).** The full api and ui suites are green, and UAT on the fake transport passes. The real Telegram check runs only with the lead's yes. | ✓ VERIFIED (real check routed to human) | The verifier ran the no-network smoke `bash .planning/phases/12-pr-digest/12-uat-smoke.sh` (fake mode, never `--real`). It printed baseline ok, PR 1 drained (1 stored PR, 0 ticket links), digest 1 to the lead and 0 to the member, nothing the next hour, digest 2 (PR 2 under New, PR 1 under Waiting), the SQLite row checks, and the last line `uat smoke: ok`. The targeted pytest run passed (below). The verifier did not re-run the full suites; the orchestrator's results are recorded below. The real dev-bot DM is pending by the lead's choice (human item 2). |

**Score:** 12/12 truths verified (0 present-but-behavior-unverified). Every behavior-dependent truth (in-flight hold, quiet-hours hold, demotion, undeliverable advance, stale replays) has a named test, and those tests passed in this run.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `api/alembic/versions/0024_pr_digest.py` | PR store, publication tables, outbox rebuild, data-preserving downgrade | ✓ VERIFIED | 225 lines, `recreate="always"`, migration tests pass |
| `api/src/models/github.py` / `telegram.py` | `GithubPullRequest`, `TelegramDestination`, `TelegramSubscription`, `OUTBOUND_TELEGRAM_KINDS` with `pub` | ✓ VERIFIED | github.py:188, telegram.py:66/131/181 |
| `api/src/services/publication_service.py` | `TOPICS`, the one writer of destinations and subscriptions, `not_eligible` | ✓ VERIFIED | used by pr_digest_service and the outbox claim |
| `api/src/services/pr_digest_service.py` | `run`, the in-flight rule, quiet hold, undeliverable advance, counts log | ✓ VERIFIED | wired via jobs.pr_digest ← scheduler `JOBS["pr_digest"]` |
| `api/src/core/pr_digest.py` | `select`, `PrRow`, `Recipient`, `INCLUDE_BOTS`, `org_pr_url` (pure) | ✓ VERIFIED | purity locked in test_layering |
| `api/src/integrations/pr_digest_format.py` | `render`, `SECTION_MAX`, the budget | ✓ VERIFIED | called from pr_digest_service.py:287 |
| `api/src/services/telegram_outbox_service.py` | `queue_publication`, `_stale_publications`, the topic-alone claim | ✓ VERIFIED | l.953, l.699, l.815 |
| `api/src/services/github_service.py` | `record_pr_snapshot`, `record_pr_review`, `prune_pull_requests`, `digest_prs` | ✓ VERIFIED | l.617, 1595, 708, 723 |
| `ui/src/widgets/GitHubStatus/jobCopy.ts` | PR digest row copy | ✓ VERIFIED | l.25; vitest cases in GitHubPage.test.tsx |
| `docs/adr/0030-pr-digest-publications.md` | the decision record | ✓ VERIFIED | `id: 0030`, accepted, indexed |
| `.planning/phases/12-pr-digest/12-uat-smoke.sh` / `.py` / `12-uat-runbook.md` | smoke and runbook | ✓ VERIFIED | the smoke passes; the runbook has `## Human checks`; real mode has a double guard (`--real` + `PR_DIGEST_REAL_YES=yes`) and refuses the production bot |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `github_service.apply_pr_snapshot` | `github_pull_requests` | `record_pr_snapshot` first | WIRED | github_service.py:790 |
| `github_service.apply_review_fact` | `github_pull_requests.review_state` | `record_pr_review` | WIRED | github_service.py:1633 |
| `worker/jobs.prune` | `github_service.prune_pull_requests` | direct call | WIRED | jobs.py:183 |
| `worker/scheduler` `JOBS["pr_digest"]` | `pr_digest_service.run` | `_run_pr_digest` → `jobs.pr_digest` | WIRED | scheduler.py:231/381, jobs.py:118 |
| `pr_digest_service` | `core/pr_digest.select` + `pr_digest_format.render` | `Recipient(...)`, then `render` | WIRED | pr_digest_service.py:267-289 |
| `pr_digest_service` | `telegram_outbox_service.queue_publication` | one row per subscription and hour | WIRED | pr_digest_service.py:291 |
| `telegram_outbox_service.claim_next_dm` | `telegram_subscriptions` / recipients | `_stale_publications` | WIRED | l.754 |
| `ui JobsCard` | `jobCopy.ts` | `JOB_COPY` | WIRED | vitest l.910/949 |
| `models/telegram.py` | migration 0024 | the same constraint/FK names | WIRED | `alembic check` clean (orchestrator, 779acce8) |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| digest DM body | `Selection` | `github_service.digest_prs`, one query over `github_pull_requests` (open, or id above the watermark) | yes: rows written by webhook, reconcile and discovery | ✓ FLOWING (smoke: 2 stored PRs → 2 sent `pr_digest` rows) |
| `/github` PR digest row | `last_run`, `enabled`, `off_reason` | `GET /system/jobs` (`scheduled_runs` + `job_off_reason`) | yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Phase 12 tests (store, digest, publications, layering, migrations, jobs view) | `cd api && .venv/bin/python -m pytest -q --ignore-glob='* 2.py' src/tests -k "pr_digest or publication or pr_store or layering"` | 2063 passed, 5843 deselected in 78 s | ✓ PASS |
| End-to-end on throwaway data, fake Bot API | `bash .planning/phases/12-pr-digest/12-uat-smoke.sh` | last line `uat smoke: ok` | ✓ PASS |

### Probe Execution

Step 7c: there are no `scripts/*/tests/probe-*.sh` probes. The phase's declared runnable check is the UAT smoke above, and it passed.

### Full-suite results (reported by the orchestrator, not re-run by the verifier)

- **ea385413** (after the review fixes): api `pytest -q --ignore-glob='* 2.py'`: 7704 passed, 3 deselected, 0 failed (18 min 43 s). ruff check + format clean (362 files). ui `npm test -- --maxWorkers=4`: 3334 passed, plus 1 timing flake in the untouched Phase 5.3 `SetTzStatus.test.tsx` under concurrent load, which passed 3/3 (17/17) when re-run alone.
- **779acce8**: alembic scratch upgrade → 0024, `alembic check` clean, one head. ui `tsc` and `eslint .` clean once the untracked iCloud `* 2.tsx` copies are excluded (all 114 `tsc -b` errors are in those untracked files). `vite build` ok. OpenAPI export + codegen give no diff.
- **27057a6e**: `test_layering.py` 1924 passed. This adds the publication-queue one-writer rule that closes the security audit's flag 1.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| PRD-01 | 12-01, 12-02, 12-03 | One snapshot row per org PR, idempotent, never moved backwards; deploy-safe migration | ✓ SATISFIED | Truths 1, 2, 11 |
| PRD-02 | 12-02, 12-04, 12-05 | Hourly digest of New + Waiting, sent only when something is new | ✓ SATISFIED | Truths 3, 4, 8 |
| PRD-03 | 12-02, 12-05 | Leads only via topic → subscription → destination, DM rules, a future channel needs no migration, neutralised text, counts-only logs, the switch | ✓ SATISFIED | Truths 5, 6, 7, 9 (see the advisory) |
| PRD-04 | 12-06 | The `/github` jobs row; no REST/MCP change; docs | ✓ SATISFIED (visual check human) | Truth 10 |
| PRD-05 | 12-06, 12-07 | Full suites green, UAT on the fake transport, the real check only with a yes | ✓ SATISFIED (real check human) | Truth 12 |

No orphaned requirements. REQUIREMENTS.md maps exactly PRD-01..05 to Phase 12, and the plans claim them all. The REQUIREMENTS.md checkboxes and traceability rows still say "Pending", and ROADMAP's "5/7 plans executed" line is outdated. Updating them is the orchestrator's bookkeeping.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (all phase source files) | – | TBD / FIXME / XXX / TODO / HACK | none found | – |
| `api/src/worker/telegram_outbox.py` (not changed by Phase 12) | 270 | The shared DM send log line names the internal user id, a topic row included | ℹ️ Info | Wording inconsistency with rule 38 ("publications … log counts only (no … user id)"). Not personal data and not a phase change; see `advisory`. |
| `api/src/core/pr_digest.py` / `github_service.py` | pr_digest.py:102, github_service.py:698/705 | Waiting excludes PRs with unknown reviews (first seen more than 6 h after opening) and open PRs untouched for 30 days | ℹ️ Info | A deliberate, documented narrowing of SC2 (review WR-02/WR-03, ADR 0030 l.56). After the deploy, a PR opened earlier never shows as waiting. |

### Human Verification Required

#### 1. `/github` Scheduled jobs "PR digest" row (desktop, 320 px, on and off)

**Test:** On a local stack, open `/github` as a lead on desktop and at 320 px. Then set `PR_DIGEST_ENABLED=false`, restart the api and worker, and reload (12-uat-runbook.md, Human checks 1).
**Expected:** "PR digest" appears right after "Meeting notices" with the hourly schedule copy. At 320 px the row wraps and the page does not scroll sideways. Turned off, it shows the Off tag and "Turned off in the server settings."
**Why human:** The layout and the live jobs view need a browser. jsdom covers only the copy and the Off state.

#### 2. Real dev-bot DM (only with the lead's yes; batched with Phase 10's 10-07)

**Test:** Run `PR_DIGEST_REAL_YES=yes bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real` with the dev bot in the local `api/.env` (never the production bot), then read the one digest in the private chat (12-uat-runbook.md, Human checks 2).
**Expected:** A bold header and a bold New section. The repo#number links are tappable and open github.com org pull URLs. The hostile title shows as plain text, there is no link preview, and nothing else arrives. Record the result in ADR 0030 Follow-ups with no token, chat id or name.
**Why human:** Only a real Telegram client shows the rendering (D-11). It is pending by the lead's choice.

### Gaps Summary

No gaps. All five roadmap success criteria and every plan must-have are present, substantive, wired and backed by passing tests, and the data flows. The verifier ran the targeted suite (2063 passed) and the no-network end-to-end smoke (`uat smoke: ok`). The status is `human_needed` only for the two checks the lead chose to defer: the `/github` row's visual check at 320 px and desktop, and the real dev-bot DM. One advisory is recorded and does not block: an older shared send-step log line carries an internal user id, which is inconsistent with rule 38's "no user id" wording for publications.

---

_Verified: 2026-11-25T21:30:00Z_
_Verifier: Claude (gsd-verifier)_
