---
phase: 06-telegram-notifications
verified: 2026-11-09T09:05:08Z
status: human_needed
score: 127/131 must-haves verified
covered_files:
  - ".env.example"
  - ".planning/phases/06-telegram-notifications/06-01-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-01-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-02-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-02-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-03-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-03-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-04-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-04-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-05-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-05-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-06-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-06-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-07-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-07-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-08-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-08-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-09-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-09-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-10-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-10-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-11-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-11-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-12-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-12-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-13-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-13-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-14-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-14-SUMMARY.md"
  - ".planning/phases/06-telegram-notifications/06-15-PLAN.md"
  - ".planning/phases/06-telegram-notifications/06-15-SUMMARY.md"
  - "CHANGELOG.md"
  - "CLAUDE.md"
  - "_docs/MCP-SETUP.md"
  - "_docs/MIGRATIONS.md"
  - "api/alembic/versions/0016_telegram.py"
  - "api/openapi.json"
  - "api/src/api/v1/__init__.py"
  - "api/src/api/v1/github.py"
  - "api/src/api/v1/reports.py"
  - "api/src/api/v1/telegram.py"
  - "api/src/cli.py"
  - "api/src/core/config.py"
  - "api/src/integrations/telegram_client.py"
  - "api/src/integrations/telegram_format.py"
  - "api/src/mcp_server/__init__.py"
  - "api/src/mcp_server/server.py"
  - "api/src/mcp_server/tools/reports.py"
  - "api/src/models/__init__.py"
  - "api/src/models/notification.py"
  - "api/src/models/telegram.py"
  - "api/src/models/user.py"
  - "api/src/schemas/__init__.py"
  - "api/src/schemas/auth.py"
  - "api/src/schemas/event.py"
  - "api/src/schemas/github.py"
  - "api/src/schemas/report.py"
  - "api/src/schemas/telegram.py"
  - "api/src/services/event_logger.py"
  - "api/src/services/github_service.py"
  - "api/src/services/report_service.py"
  - "api/src/services/telegram_outbox_service.py"
  - "api/src/services/telegram_service.py"
  - "api/src/services/user_service.py"
  - "api/src/tests/conftest.py"
  - "api/src/tests/telegram_helpers.py"
  - "api/src/tests/test_authz_matrix.py"
  - "api/src/tests/test_cli.py"
  - "api/src/tests/test_compose_worker.py"
  - "api/src/tests/test_deploy_worker.py"
  - "api/src/tests/test_github_review_requested.py"
  - "api/src/tests/test_github_scenarios.py"
  - "api/src/tests/test_github_status.py"
  - "api/src/tests/test_layering.py"
  - "api/src/tests/test_mcp.py"
  - "api/src/tests/test_mcp_reports.py"
  - "api/src/tests/test_migrations.py"
  - "api/src/tests/test_nginx_csp.py"
  - "api/src/tests/test_settings_guard.py"
  - "api/src/tests/test_telegram_client.py"
  - "api/src/tests/test_telegram_fanout.py"
  - "api/src/tests/test_telegram_format.py"
  - "api/src/tests/test_telegram_isolation.py"
  - "api/src/tests/test_telegram_link.py"
  - "api/src/tests/test_telegram_outbox.py"
  - "api/src/tests/test_telegram_poll.py"
  - "api/src/tests/test_telegram_post.py"
  - "api/src/tests/test_telegram_secrets.py"
  - "api/src/tests/test_telegram_team.py"
  - "api/src/tests/test_user_contacts.py"
  - "api/src/tests/test_worker_loop.py"
  - "api/src/worker/jobs.py"
  - "api/src/worker/loop.py"
  - "api/src/worker/telegram.py"
  - "api/src/worker/telegram_outbox.py"
  - "deploy/README.md"
  - "deploy/scripts/remote-install.sh"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0022-telegram-notifications.md"
  - "docs/adr/README.md"
  - "ui/nginx.conf"
  - "ui/openapi-config.mjs"
  - "ui/src/app/providers/StoreProvider/devTools.test.ts"
  - "ui/src/app/providers/StoreProvider/devTools.ts"
  - "ui/src/app/providers/router/AppRouter.test.tsx"
  - "ui/src/entities/Notification/lib/describeEvent.test.ts"
  - "ui/src/entities/Notification/lib/describeEvent.ts"
  - "ui/src/entities/Notification/model/types.ts"
  - "ui/src/entities/Report/api/cacheTags.ts"
  - "ui/src/entities/Report/index.ts"
  - "ui/src/entities/Report/model/types.ts"
  - "ui/src/entities/Telegram/api/cacheTags.ts"
  - "ui/src/entities/Telegram/index.ts"
  - "ui/src/entities/Telegram/model/types.ts"
  - "ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx"
  - "ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx"
  - "ui/src/features/ConnectTeamChat/TeamChatLine.tsx"
  - "ui/src/features/ConnectTeamChat/index.ts"
  - "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx"
  - "ui/src/features/ConnectTelegram/ConnectTelegram.tsx"
  - "ui/src/features/ConnectTelegram/index.ts"
  - "ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx"
  - "ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx"
  - "ui/src/features/PostTeamReport/PostTeamReport.test.tsx"
  - "ui/src/features/PostTeamReport/PostTeamReportButton.tsx"
  - "ui/src/features/PostTeamReport/PostTeamReportModal.tsx"
  - "ui/src/features/PostTeamReport/index.ts"
  - "ui/src/pages/GitHubPage/GitHubPage.test.tsx"
  - "ui/src/pages/SettingsPage/SettingsPage.test.tsx"
  - "ui/src/pages/SettingsPage/SettingsPage.tsx"
  - "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx"
  - "ui/src/pages/TeamReportPage/TeamReportPage.tsx"
  - "ui/src/pages/UsersPage/UsersPage.test.tsx"
  - "ui/src/pages/UsersPage/UsersPage.tsx"
  - "ui/src/shared/api/generated/trackerApi.ts"
  - "ui/src/shared/api/getErrorCode.test.ts"
  - "ui/src/shared/api/getErrorCode.ts"
  - "ui/src/shared/const/router.ts"
  - "ui/src/shared/lib/docAnchor.cases.json"
  - "ui/src/shared/lib/linkExpiry.test.ts"
  - "ui/src/shared/lib/linkExpiry.ts"
  - "ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx"
  - "ui/src/widgets/GitHubStatus/StatusCard.tsx"
  - "ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx"
  - "ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx"
covered_digest: "v4:sha256:72bdb61e7327a5464e6c1be7cd8da7e40a4b1d6d5fc7f1a8842db19151a2d5ab"
behavior_unverified: 0
insufficient_spec: 4 # verification: backstop truths that need a real viewport (320/375/1280 px); routed to human verification
overrides_applied: 0
decision_coverage:
  honored: 32
  total: 32
  not_honored: []
advisory:
  - finding: "R3-IN-02 (open): the team-chat modal prints the server's expires_at while its timer runs from receipt (TTL minus 30 s), so on a skewed laptop clock the shown 'until HH:MM' and the real expiry disagree"
    category: other
    reason: "Info from review round 3, not fixed on the branch. Copy only; the link itself expires when the timer says. Fix: show the timer's deadline, or say 'for 30 minutes' as Settings does"
    evidence_status: "review finding only; no failing test"
  - finding: "R3-IN-04 (open): the deploy/README.md token-leak recipe reads ${PIPESTATUS[0]}, which is bash-only; under zsh a failed 'docker compose logs' reads as a pass (count 0)"
    category: security
    reason: "Info from review round 3, not fixed. The box shell is bash, so production is unaffected; the UAT item for the leak grep says to run it in bash"
    evidence_status: "review finding; reproduced by the reviewer under zsh, not by a test"
  - finding: "06-15-SUMMARY.md hand-off still says the Settings card shows the 22:00-09:00 fallback when quiet_hours is null; ui HI-01 (6964335) removed that fallback, and a test locks the new behaviour"
    category: other
    reason: "Stale planning text only; the code and UI-SPEC agree"
    evidence_status: "ConnectTelegram.test.tsx 'with quiet hours off (quiet_hours: null) the body promises no quiet hours' passes"
human_verification:
  - test: "UAT 1: after the merge (migration 0017, ADR 0023) and the deploy, pipe ~/.ulbi/telegram-key into the box env file with the deploy/README.md 'Telegram' recipe, never printing it"
    expected: "Worker log has 'telegram: on'; /github Status card shows 'Telegram: on. 0 people linked, team chat not connected. ...'; Settings shows Connect Telegram"
    why_human: "Needs the real bot token, the box and a deploy"
  - test: "UAT 2: the lead links their own Telegram (Settings -> Telegram -> Connect Telegram -> Open Telegram -> Start)"
    expected: "The bot replies 'Connected to Ulbi Tracker as <name>. ...'; the card turns to 'Connected as @<username> since <date>' by itself; Users shows the 'linked' tag on the lead's row; /github says 1 person linked"
    why_human: "Real Telegram deep link and long polling against @ulbi12_bot"
  - test: "UAT 3: one test DM with telegram-test --username <lead> in the Moscow daytime"
    expected: "The CLI says it is queued; 'Test message from Ulbi Tracker. Telegram notifications work.' arrives in the lead's own Telegram within a few seconds; no bell notice"
    why_human: "Real sendMessage to a real chat"
  - test: "UAT 4: switch off, /stop, block and re-link from the lead's own Telegram"
    expected: "Switch off/on toasts; /stop replies 'Disconnected. You can connect again from Settings.' and Settings shows Connect Telegram on reload; blocking the bot unlinks with no reply; Connect again re-links with messages on"
    why_human: "Real bot commands and my_chat_member updates"
  - test: "UAT 5: bind a lead-only test group first, then (with the lead's go) «Еженедельные отчёты»; record the chat type (A26)"
    expected: "The bot answers 'This chat will receive the team's Friday report.'; the Team chat line shows the title; a refused bind leaves one 'telegram: team-chat bind refused: <reason> (<type>)' INFO line"
    why_human: "Real group, privacy mode and startgroup/bindchat behaviour"
  - test: "UAT 6: preview and post to the lead-only test group; a second Post of the same text"
    expected: "Modal shows the exact parts; Post sends them; the Posted line appears; the second Post is refused 'This exact report is already in ...'"
    why_human: "Real group delivery and message rendering in Telegram"
  - test: "UAT 7: post the real team report to «Еженедельные отчёты» only on the lead's explicit go"
    expected: "Exactly the previewed messages arrive, in order, 3 s or more apart"
    why_human: "Messages real teammates; needs the lead's go-ahead"
  - test: "UAT 8: the A11 UTF-16 probe on the dev bot (deploy/README.md 'The A11 probe')"
    expected: "4000 Cyrillic -> ok; 4097 Cyrillic -> message is too long; record what 2049 emoji answers"
    why_human: "Measures the real Telegram length rule"
  - test: "UAT 9: the token leak grep on the box (deploy/README.md 'The token is in no log'), run in bash"
    expected: "worker: 0, api: 0, migrate: 0, redacted: 0, and no 'LOGS FAILED'"
    why_human: "Reads the production logs and env file on the box"
  - test: "UAT 10: viewport checks at 320, 375 and 1280 px, light and dark (backstop truths 06-06, 06-10, 06-13)"
    expected: "Telegram card and Team report buttons stack as block buttons with no side scroll; a 128-character chat title and a 32-character username wrap; a 5-part preview stays in one 60vh scroll box with the footer visible"
    why_human: "jsdom cannot measure layout or scroll width"
  - test: "UAT 11 (optional): a real bell-sourced DM through a GitHub notice on the lead's own ticket"
    expected: "A 'Blocked on you' (CI failing) DM reaches the lead's Telegram and the bell shows the same notice"
    why_human: "Needs real GitHub webhooks and CI; the reasons are proven by tests, so this one is optional"
---

# Phase 6: Telegram Notifications Verification Report

**Phase Goal:** As a team lead, I want to post the Friday report to the team Telegram chat in one click and have linked teammates get Telegram DMs when work needs them, so that the team is reached where it already chats without Telegram ever becoming a dependency.
**Mode:** mvp (user story validated by `user-story.validate`: valid)
**Verified:** 2026-11-09T09:05:08Z
**Status:** human_needed
**Re-verification:** No. This is the initial verification, after review rounds 1-3 (R3: 0 Critical / 0 High / 0 Warning).
**Branch:** `lane-a/6-telegram` at `3348586` (worktree `~/worktrees/ulbi-tracker-lane-a6`). The tree was clean before and after the gates.

## User Flow Coverage

User story: «As a team lead, I want to post the Friday report to the team Telegram chat in one click and have linked teammates get Telegram DMs when work needs them, so that the team is reached where it already chats without Telegram ever becoming a dependency.»

| Step | Expected | Evidence in the codebase | Status |
|------|----------|--------------------------|--------|
| A teammate links Telegram | Settings → Telegram → Connect issues a one-time deep link; the bot binds `/start <token>`; the card shows "Connected as @…" | `api/src/api/v1/telegram.py` (`POST /telegram/link`), `telegram_service._bind_user_chat` (live `user_link` token, `chat.id == from.id`, active non-system owner); `ConnectTelegram.tsx` polls `GET /telegram/me` every 3 s; tests `test_tracer_link_then_start_then_me_shows_linked`, `test_tracer_start_token_binds_the_chat_on_the_next_tick`, UI `Connect, then Open Telegram, then the card turns to "Connected as @ivan_tg" by itself` | ✓ |
| Work needs them | Assigned, review requested, @mentioned, blocked on you or the Friday reminder becomes a DM | `telegram_outbox_service.wants_dm` (A1 filter) + `fanout` (watermark, `n:<id>` dedupe); `github_service` `review_requested` producer and `blocked_on_you`; tests in `test_telegram_fanout.py` (one per reason) and `test_github_review_requested.py` | ✓ |
| The DM arrives | One HTML digest per chat, quiet hours, one a minute, 429/403/5xx handled | `worker/telegram_outbox.send_step`; `test_tracer_assignment_becomes_a_dm`, `test_tracer_night_notices_arrive_as_one_morning_digest`, the error matrix in `test_telegram_outbox.py` | ✓ (live: UAT 3) |
| The lead binds the team chat | startgroup link or `/bindchat@bot <token>` from the lead's own linked Telegram | `telegram_service` group handlers (`_bind_refused` reasons, `is_topic_message`); `ConnectTeamChatModal.tsx`; `test_tracer_startgroup_binds_the_team_chat`, `test_every_failed_check_binds_nothing_and_says_nothing` | ✓ (live: UAT 5) |
| The lead posts the report in one click | Post to team chat → preview of the exact parts → Post; or MCP `post_team_report` with `confirm` | `POST /reports/team/telegram` → `telegram_outbox_service.post_team_report` (`require_lead` first, `text_sha256` + `binding_gen` echo); `PostTeamReportButton/Modal.tsx`; MCP `tools/reports.py:post_team_report`; `test_tracer_preview_then_post_reaches_the_topic`, `test_mcp_reports.py`, UI `previews the two parts, posts them with one confirm and reports where they went` | ✓ (live: UAT 6-7) |
| Long reports split cleanly | ≤ 4000 UTF-16 units per part, member blocks first, "(K/N)" numbering | `telegram_format.split_report` / `render`; `test_split_fuzzed_reports_keep_every_invariant`, `test_split_copy_and_post_agree_on_a_seeded_two_member_report` | ✓ (budget assumption: UAT 8) |
| Outcome: Telegram never a dependency | Every tracker action succeeds and the bell gets every notice under any Telegram failure | `test_telegram_isolation.py::test_telegram_failing_changes_nothing_a_tracker_user_sees` × 8 modes (off, 500, raise, 429, 403, poll/fanout/send raising): REST codes, every bell row, the GitHub delivery, the mail and the heartbeat equal the Telegram-off snapshot; `test_without_a_token_the_worker_makes_no_http_request`; `test_layering.py` (only the worker imports the client, even transitively; bell writers import nothing Telegram) | ✓ |

The user-story outcome is observably true in code and tests. Only the live Telegram behaviour and the viewport checks remain (Human Verification below, and `06-UAT.md`).

## Goal Achievement

### Roadmap Success Criteria (the contract)

| # | Success criterion | Status | Evidence |
|---|-------------------|--------|----------|
| SC1 | A user links Telegram from Settings with a one-time `/start` deep link and sees that the link is active; can unlink in Settings, or stop the bot from Telegram, at any time | ✓ VERIFIED | `POST/DELETE /telegram/link`, `GET /telegram/me`, `PUT /telegram/notify`; `/stop` and `my_chat_member kicked` unlink. Tests: `test_tracer_link_then_start_then_me_shows_linked`, `test_delete_link_unlinks_and_keeps_the_handle`, `test_stop_unlinks_the_chat_and_replies`, `test_blocking_the_bot_unlinks_without_a_reply`; UI Disconnect and T8 tests |
| SC2 | A linked user gets a DM when assigned, requested for review or @mentioned; the Friday reminder reaches them there too | ✓ VERIFIED | `test_create_with_the_member_assigned_queues_one_dm`, `test_assignee_change_dms_only_the_newly_added`, `test_a_review_request_becomes_a_dm_naming_the_pr`, `test_a_mention_carries_the_comment_cut_on_a_word_boundary`, `test_the_friday_reminder_links_the_report`, `test_ci_failure_on_the_members_ticket_is_blocked_on_you` |
| SC3 | The lead previews the team report and posts it with one click from the UI, or with an explicit confirm over MCP; a long report arrives as cleanly split messages | ✓ VERIFIED | REST + MCP share `post_team_report`; preview writes nothing; confirm needs `text_sha256` + `binding_gen`. Tests: `test_tracer_preview_then_post_reaches_the_topic`, `test_three_parts_go_in_order_at_least_three_seconds_apart`, the `split_*` tests, `test_mcp_reports.py`, `PostTeamReport.test.tsx` |
| SC4 | If Telegram is unreachable or a user blocked the bot, every tracker action still succeeds and the bell still receives every notification | ✓ VERIFIED | `test_telegram_isolation.py` (8 modes, full snapshot equality), `test_a_failing_bot_api_never_fails_the_tick`, `test_403_skips_the_rows_unlinks_the_user_and_moves_on`; `event_logger.py` diff is only the `REASON_RANK` entry and docstring |

### Plan must-have truths

Status key: ✓ VERIFIED (code read plus a passing test that exercises it); ⚠️ insufficient_spec (a `verification: backstop` truth that needs a real viewport, routed to human verification). "Amended" means a review round deliberately changed the detail; the amendment is recorded in `06-REVIEW-R1-DISPOSITION.md`, and UI-SPEC/CONTEXT were updated in the same commits.

**06-01 schema and settings**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | 0016 adds the users columns, the three tables, rebuilds `notifications` with AUTOINCREMENT and seeds the watermark | ✓ | `0016_telegram.py`. Temp-DB upgrade 0001→0016: `notifications` DDL has AUTOINCREMENT, `telegram_state` = `1\|0\|0`; `test_migrations.py` |
| 2 | Models mirror 0016; `alembic check` clean; one head | ✓ | `alembic check`: "No new upgrade operations detected"; `heads`: `0016 (head)` |
| 3 | A deleted top id is never reused; upgrade/downgrade keep rows and triggers | ✓ | `test_migrations.py`, `test_a_deleted_top_ticket_never_hides_the_next_notice_no_id_reuse`; downgrade -1 and upgrade round trip ran clean |
| 4 | The D-26 settings exist; a missing token is fine in production; a malformed quiet-hours value refuses start, naming the setting | ✓ | `core/config.py:210-302`; `test_settings_guard.py` |

**06-02 client and poll tracer**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `/start TOKEN` binds on the next tick with the exact reply | ✓ | `_bind_user_chat`; `CONNECTED_TEXT`; `test_tracer_start_token_binds_the_chat_on_the_next_tick` |
| 2 | Bindings and the offset commit in one transaction; the reply is sent after the commit; no double bind | ✓ | `worker/telegram._poll`; same test plus `test_offset_*` |
| 3 | A dead token, or `chat.id != from.id`, binds nothing and gets the expired reply | ✓ | `test_a_dead_token_or_a_foreign_sender_binds_nothing` |
| 4 | `deleteWebhook` once per process; `getMe` caches the bot name | ✓ | `_poll` / `_refresh_bot_identity`; `test_a_conflict_changes_nothing_and_clears_the_webhook_again`, `test_getme_401_clears_the_name_until_a_later_refresh` |
| 5 | No client means no HTTP; a failing Bot API never fails the tick or logs the token | ✓ | `test_tick_without_a_client_makes_no_request`, `test_a_failing_bot_api_never_fails_the_tick`, `test_client_repr_never_shows_the_token` |

**06-03 review_requested and blocked_on_you**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | CI failure or changes requested → the assignees get `blocked_on_you` | ✓ | `github_service`; `test_github_scenarios.py`, `test_ci_failure_on_the_members_ticket_is_blocked_on_you` |
| 2 | REASON_RANK mention < review_requested < blocked_on_you < assigned < watching | ✓ | `event_logger.py:36-42` |
| 3 | A newly requested mapped reviewer gets one `review_requested` notice per linked ticket | ✓ | `test_a_requested_teammate_gets_one_notice_per_linked_ticket`, `test_a_reviewer_mapped_by_login_is_notified_and_nothing_is_bound` |
| 4 | Replays, unmapped/inactive/system/team reviewers and closed PRs produce nothing; no binding side effects | ✓ | `test_a_replayed_or_equal_snapshot_writes_no_second_notice`, `test_unmapped_inactive_system_and_foreign_bound_reviewers_get_nothing`, `test_a_team_only_request_gets_nothing`, `test_a_request_on_a_closed_or_merged_pr_gets_nothing` |
| 5 | Bell tags "Blocked on you" / "Review requested"; other rows unchanged | ✓ | `NotificationsPanel.tsx`; tests at lines 192, 207, 134 |

**06-04 production guard, deploy warning, env example, prune**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Production refuses a non-default `TELEGRAM_API_BASE`, never echoing the token; a missing token is accepted | ✓ | `config.py:335-342`; `test_settings_guard.py` |
| 2 | `remote-install.sh` warns once without the token, never prints or writes it | ✓ | `remote-install.sh:138-164` (markers); `test_deploy_worker.py` runs the block |
| 3 | `.env.example` names the keys without values | ✓ | `.env.example:100-122` |
| 4 | Prune deletes old link tokens and finished outbound rows, keeps pending/sending | ✓ | `worker/jobs.py:113-118`; `test_worker_loop.py` |

**06-05 linking REST and private commands**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `POST /telegram/link` returns the t.me URL with a 32-char hashed one-time token; supersedes; no Telegram call | ✓ | `issue_link_token` (`token_urlsafe(24)`, `hash_secret`); `test_tracer_link_then_start_then_me_shows_linked` |
| 2 | `GET /telegram/me` is the caller's own view, never a chat id | ✓ | `schemas/telegram.py`; `openapi.json` has no `chat_id`/`thread_id` field anywhere |
| 3 | `quiet_hours` object from the settings, null when off | ✓ | `test_quiet_hours_come_from_the_settings` |
| 4 | `handle_mismatch` only when both are set and differ, ignoring case | ✓ | `test_handle_mismatch_is_a_hint_only` |
| 5 | Off → enabled false and 503; no cached name → 503; 11th link → 429 | ✓ | `test_without_a_bot_token_telegram_is_off`, `test_a_token_without_a_cached_bot_name_is_unavailable`, `test_the_eleventh_link_in_an_hour_is_rate_limited` |
| 6 | `DELETE /telegram/link` idempotent 204, handle kept; `PUT /telegram/notify` | ✓ | `test_delete_link_unlinks_and_keeps_the_handle`, `test_notify_switch_turns_dms_off_and_on`, `test_disconnect_also_kills_an_unused_connect_link` |
| 7 | `/stop`, block, help; one reply per chat, five per tick | ✓ | `test_stop_unlinks_the_chat_and_replies`, `test_blocking_the_bot_unlinks_without_a_reply`, `test_help_reply_never_echoes_the_input`, `test_one_reply_per_chat_per_batch`, `test_at_most_five_replies_per_tick` |
| 8 | 409 conflict, the idle offset, unknown updates, a 401 on getMe | ✓ | `test_a_conflict_changes_nothing_and_clears_the_webhook_again`, `test_offset_is_dropped_after_six_idle_days`, `test_offset_moves_past_an_unknown_update_type`, `test_a_rejected_token_clears_the_bot_username` |
| 9 | Deactivation supersedes both token kinds (also a lead reset, R1 core HI-01) | ✓ | `test_deactivation_supersedes_both_kinds_of_token`, `test_a_lead_reset_unlinks_telegram_and_kills_the_unused_tokens`, `test_a_lead_reset_from_the_cli_unlinks_telegram_too` |

**06-06 Settings Telegram card (UI)**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Card `id="telegram"` after Profile, before Change password; 2-row skeleton | ✓ | `SettingsPage.tsx:338-346`; tests "the Telegram card sits after Profile…", "shows a 2-row skeleton" |
| 2 | Load error Alert with Reload | ✓ | test "a failed me shows the error Alert" |
| 3 | Off copy, no button | ✓ | test "with Telegram off on the server…" |
| 4 | Not linked: lead line, body with quiet hours, Connect with SendOutlined | ✓ amended | R1 ui HI-01/WR-01: there is no literal fallback any more; with `quiet_hours: null` the sentence is left out. Tests at lines 236, 249, 263 |
| 5 | Connect loading | ✓ | test "Connect is loading while the link is issued" |
| 6 | Waiting state; polls 3000 ms, `skipPollingIfUnfocused: false`, `refetchOnFocus` | ✓ | `ConnectTelegram.tsx:120-122`; tests at lines 315, 332 |
| 7 | Timed out after 120 s; Open restarts; Check again; Cancel | ✓ | tests at lines 332, 357, 371, 386 (plus WR-04 expiry at 402, 427) |
| 8 | `telegram_unavailable` / `rate_limited` toasts | ✓ | tests at lines 284, 301 |
| 9 | Linked copy, toast, live region, focus | ✓ | tests at lines 169, 496 |
| 10 | Switch: labelled, not optimistic, toasts | ✓ | tests at lines 512, 531, 550 |
| 11 | Failed switch save | ✓ | tests at lines 560, 573 |
| 12 | Handle mismatch hint | ✓ | tests at lines 584, 593 |
| 13 | Disconnect Popconfirm flow | ✓ | tests at lines 600, 617 |
| 14 | Unlinked from Telegram shows plain not linked | ✓ | test at line 647 |
| 15 | Plain t.me anchor | ✓ | `ConnectTelegram.tsx:403` (`rel="noopener noreferrer"`); test at line 315 |
| 16 | `/settings#telegram` scrolls once | ✓ | test "/settings#telegram scrolls the Telegram card in…" |
| 17 | `getErrorCode.ts` maps the new codes | ✓ | `getErrorCode.ts:105-125` (plus the round 1-2 codes) |
| 18 | backstop: no deep link or token in Redux, RTK cache or storage | ✓ | test at line 466 reads the store and both storages after Connect, Cancel, success and unmount |
| 19 | backstop: polling stops (120 s, unmount) | ✓ | tests at lines 332, 442 (fake timers, request counts) |
| 20 | backstop: 320/375 px block buttons, no side scroll | ⚠️ insufficient_spec | jsdom proves only `ant-btn-block` and `ant-flex-wrap-wrap` (line 485); no layout. UAT 10 |

**06-07 DM fan-out and sender**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | An assignment on a new ticket becomes one HTML DM; the row ends sent with the body nulled | ✓ | `test_tracer_assignment_becomes_a_dm` |
| 2 | Fan-out above the watermark in id order, insert-or-ignore, watermark moves; bell untouched | ✓ | `telegram_outbox_service.fanout` (read above); `test_a_second_fanout_over_the_same_ids_writes_no_duplicate`, isolation snapshot |
| 3 | Only the Telegram set; `assigned` only for CREATE / newly added (A1) | ✓ | `wants_dm` (read above); `test_status_edit_and_plain_comment_on_an_assigned_ticket_stay_bell_only`, `test_watching_and_member_joined_stay_bell_only` |
| 4 | No row for unlinked/muted/inactive/system users or old notices; without a token, no rows and the watermark keeps up | ✓ | `may_get_dms`; `test_unlinked_muted_deactivated_and_system_users_get_no_rows`, `test_a_notice_older_than_the_max_age_gets_no_row`, `test_without_a_token_no_rows_and_the_watermark_keeps_up` |
| 5 | A deleted top ticket never hides the next notice | ✓ | `test_a_deleted_top_ticket_never_hides_the_next_notice_no_id_reuse` |
| 6 | Mention excerpt of 300 chars on a word boundary; reminder link; no email or token | ✓ | `test_a_mention_carries_the_comment_cut_on_a_word_boundary`, `test_a_deleted_comment_falls_back_to_the_payload_excerpt`, `test_no_dm_carries_an_email_or_a_token` |
| 7 | Every user string escaped; hrefs escape quotes | ✓ | `test_hostile_titles_render_as_their_literal_text_with_only_the_bots_tags`, `test_markup_in_names_and_excerpts_never_becomes_a_tag_and_hrefs_escape_quotes` |
| 8 | Digest header, at most 10 lines, budget, "…and N more" | ✓ | `test_digest_header_and_the_line_cap`, `test_fuzzed_digests_stay_within_the_budget_with_balanced_tags` |

**06-08 team chat binding**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Lead-only token route: startgroup URL and command; 30 min; supersedes; 503 when off | ✓ | `telegram_service.py:382-403`; `test_a_new_token_supersedes_the_old_one_and_the_eleventh_is_capped`, `test_without_telegram_the_token_is_unavailable` |
| 2 | Bind rules (live token, active lead, `from.id` = the lead's chat) and the reply | ✓ | `telegram_service.py:709-763`; `test_tracer_startgroup_binds_the_team_chat`, `test_bindchat_with_or_without_the_bot_name_binds` |
| 3 | Forum topic stores the thread only with `is_topic_message` | ✓ | `:762`; `test_a_bind_in_a_forum_topic_posts_into_that_topic`, `test_a_reply_thread_is_not_a_topic` |
| 4 | Every failed check binds nothing and says nothing in the group | ✓ amended | Plus one INFO log line with a reason code (R1 deploy WR-07). `test_every_failed_check_binds_nothing_and_says_nothing`, `test_a_command_for_another_bot_binds_nothing` |
| 5 | Supergroup migration moves the binding; removal marks it broken | ✓ | `test_a_supergroup_upgrade_moves_the_binding`, `test_removing_the_bot_marks_the_binding_broken` |
| 6 | `GET`/`DELETE /telegram/team-chat`, never an id | ✓ | `test_disconnect_clears_the_binding_and_is_idempotent`, `test_rebinding_replaces_the_chat_and_the_old_token_is_spent`; no `chat_id` in `openapi.json` |
| 7 | A member gets 403 first on all three routes | ✓ | `require_lead` is the first statement (`:348`, `:382`, `:453`); `test_authz_matrix.py:55-56, 88` |
| 8 | Only commands addressed to the bot; other group text never stored or logged | ✓ | `test_other_group_text_is_neither_stored_nor_logged` |

**06-09 DM rules, errors, isolation, secrets, layering**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Quiet hours (DST-correct, across midnight); the night digest at 09:00 | ✓ | `test_tracer_night_notices_arrive_as_one_morning_digest`, `test_quiet_end_wraps_midnight_in_moscow_time`, `test_quiet_end_is_dst_correct_in_berlin`, `test_quiet_hours_hold_a_22_00_notice_11_hours_and_it_still_goes` |
| 2 | One DM per interval per chat | ✓ | `test_interval_and_quiet_hours_are_rechecked_at_claim`, `test_sent_at_and_the_interval_use_the_real_time_not_the_tick_start` |
| 3 | A 429 holds the outbox; 401/404 hold 5 min with one WARNING an hour | ✓ | `test_429_holds_the_whole_outbox_for_retry_after`, `test_401_holds_5_minutes_keeps_bodies_with_one_warning_an_hour` |
| 4 | A 403 skips the rows and unlinks, with no bell notice | ✓ | `test_403_skips_the_rows_unlinks_the_user_and_moves_on`, `test_a_400_chat_not_found_unlinks_like_a_403` |
| 5 | 5xx backoff then failed; read timeout retried; other 400 permanent | ✓ amended | An ambiguous DM is retried once, then `unknown_outcome` (R1 outbox IN-05). `test_5xx_backoff_30s_2m_10m_30m_then_failed_with_the_body_null`, `test_a_read_timeout_on_a_dm_is_retried`, `test_a_dm_is_retried_after_one_ambiguous_answer_only`, `test_another_400_fails_at_once_and_is_never_retried` |
| 6 | Lease recovery; stale rows skipped | ✓ | `test_an_expired_lease_goes_back_to_pending_and_is_sent`, `test_a_stale_row_is_skipped_and_never_sent` |
| 7 | Per-tick cap, deadline, stop, 10 s cut | ✓ amended | The deadline is cooperative, with no hard cut (R1 outbox HI-01). `test_one_tick_sends_at_most_sends_per_tick`, `test_the_step_deadline_stops_claiming`, `test_the_step_deadline_never_cuts_a_send_in_real_time`, `test_a_set_stop_ends_the_send_step_between_units`, `test_a_hanging_call_is_cut_at_10_seconds_and_recorded_as_ambiguous` |
| 8 | TG-04: every failure mode leaves the tracker and the bell identical | ✓ | `test_telegram_isolation.py` (read in full: 8 modes, snapshot equality on codes, bell, delivery, mail, ticks and heartbeat) |
| 9 | The token is never in the logs; the filter is on the root handlers; httpx at WARNING | ✓ | `test_the_link_and_dm_flows_never_log_the_token` (pinned and unpinned), `test_the_filter_formats_first_so_any_argument_type_is_redacted`, `test_the_worker_installs_the_filter_on_its_root_handlers` |
| 10 | Only `src/worker/` imports the client; the bell writers import nothing Telegram | ✓ | `test_layering.py:119-169`, including the transitive subprocess test |

**06-10 Team chat line and modal (UI)**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Line first in the Channel text card, read once (`refetchOnFocus`); nothing while loading | ✓ | `TeamReportPage.tsx:173, 284`; tests "sits first in the Channel text card…", "renders nothing while the status loads" |
| 2 | Load error line with Reload; Copy still works | ✓ | tests "a failed load shows the Reload line…", "a failed team chat status leaves the card and Copy working" |
| 3 | Off copy | ✓ | test "Telegram off on the server shows the off line…" |
| 4 | Not connected copy with Connect | ✓ | tracer test at line 192 |
| 5 | Own Telegram not linked → info Alert, no token | ✓ | test at line 421 (plus 567: rechecked on each opening) |
| 6 | Token steps, anchor, command, polling 3000 ms for 120 s | ✓ | tests at lines 403, 457, 490 |
| 7 | Timed out copy with Check again | ✓ | test at line 471 |
| 8 | Token failure Alert with Try again | ✓ | test at line 441 |
| 9 | Bound (and for Change, a newer `bound_at`) closes with a toast | ✓ | tests at lines 192, 514 |
| 10 | Connected line, topic, Change, Disconnect, "Connected by NAME" | ✓ | tests at lines 300, 311 |
| 11 | Broken Alert with Connect | ✓ | tests at lines 317, 332 |
| 12 | Disconnect Popconfirm | ✓ | tests at lines 346, 384 |
| 13 | Plain t.me startgroup anchor | ✓ | test at line 403 |
| 14 | backstop: a 128-char title and a 32-char username wrap at 320 px | ⚠️ insufficient_spec | jsdom asserts `overflowWrap: anywhere` (line 638), which is presence, not wrapping. UAT 10 |
| 15 | backstop: a title with img onerror markup stays literal text | ✓ | tests at lines 651, 664 assert the literal text and `document.querySelector('img')` null |
| 16 | backstop: no startgroup URL or token in the store or storage after Close, Esc or a bind | ✓ | test at line 609 also checks `document.body.innerHTML` |
| 17 | backstop: polling stops when bound, at 120 s, on close and on unmount | ✓ | tests at lines 471, 490, 504 |

**06-11 posting the team report (API)**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | The preview writes nothing; it carries the parts with UTF-16 counts, cycle, chat title, submitted/expected, posted | ✓ amended | It also carries `text_sha256` and `binding_gen` (R1 WR-05, R2 WR-01). `post_team_report` (read above); `test_confirm_twice_is_already_posted_and_the_preview_says_so` |
| 2 | The confirm queues the parts; the worker posts them in order, 3 s apart, never held by quiet hours | ✓ amended | The key is `r:<gen>:<cycle>:<sha>`, and parts go only to the binding they were confirmed for (R1 outbox HI-02), not "the chat at claim time". `test_tracer_preview_then_post_reaches_the_topic`, `test_three_parts_go_in_order_at_least_three_seconds_apart`, `test_a_team_post_at_night_is_sent_at_once`, `test_a_rebind_fails_the_queued_parts_and_sends_nothing_to_either_chat` |
| 3 | The posted text equals `team_text`; the joined parts equal the preview | ✓ | `test_split_copy_and_post_agree_on_a_seeded_two_member_report` |
| 4 | Splitting invariants and "(K/N)" | ✓ | `split_report`/`render`; `test_split_fuzzed_reports_keep_every_invariant` and six `test_split_*` cases |
| 5 | Same text again → 409 `already_posted`; a changed text may be posted; a failed posting re-queues only the failed parts | ✓ amended | `posted_at`/`posted_by` are in the extras; the detail never names the chat (R2 WR-03); `unknown_outcome` parts are never resent (R1 WR-08). `test_a_new_submission_changes_the_text_and_may_be_posted_again`, `test_a_repost_of_the_same_binding_resends_only_the_parts_that_surely_failed`, `test_a_part_with_an_unknown_outcome_is_listed_and_never_resent` |
| 6 | Refusals in order; a member is refused first | ✓ | `test_refusals_come_in_order_and_a_member_is_refused_first`; `require_lead` is the first statement |
| 7 | 403 breaks the chat; migrate retries at once; a read timeout or an expired lease is `unknown_outcome` | ✓ | `test_403_on_part_2_breaks_the_chat_and_a_repost_after_a_rebind_sends_every_part`, `test_a_supergroup_upgrade_moves_the_binding_and_sends_the_part_at_once`, `test_a_read_timeout_fails_the_posting_as_unknown_outcome_with_no_retry`, `test_a_team_part_whose_lease_expired_fails_as_unknown_outcome` |
| 8 | No token in the logs over the post flow | ✓ | `test_the_team_post_flow_never_logs_the_token` |

**06-12 MCP tool and telegram-test CLI**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `post_team_report` calls `_actor(db)` first and the same service; the preview is wrapped; confirm commits | ✓ | `mcp_server/tools/reports.py:238-268` (`untrusted()` on the parts and the chat) |
| 2 | A member gets `forbidden` first; off → `telegram_unavailable` | ✓ | `test_mcp_reports.py`, `test_authz_matrix.py` |
| 3 | `test_mcp.py` locks 30 tools with `post_team_report` | ✓ | `test_mcp.py:295, 324-325` |
| 4 | MCP-SETUP (Russian) lists the tool and says 30; never auto-approved | ✓ | `_docs/MCP-SETUP.md:139, 177, 181`; the autoApprove arrays (lines 29, 45) do not contain it; `test_mcp_setup_doc.py` passes |
| 5 | The `team_report` docstring points to `post_team_report` | ✓ | MCP-SETUP row 155; the tool docstring |
| 6 | `telegram-test` queues one DM through the outbox; refusals exit 1 | ✓ | `queue_test_dm`; `test_cli.py` |

**06-13 Post to team chat (UI)**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Post sits next to Copy; it is primary only when bound and not broken | ✓ | TeamReportPage tests at lines 504, 574, 584, 615 |
| 2 | 720 px modal; each server part in a ChannelText; the UI never splits | ✓ | `PostTeamReportModal.tsx:184-239` |
| 3 | Part labels with en-US counts; OK text | ✓ | tests "one part…", "five parts: labelled with en-US counts…" |
| 4 | "S of E submitted" | ✓ | test "6 of 8 submitted" |
| 5 | Confirm with a ref guard; success toast; Posted line | ✓ | tests "a double click on OK sends one confirm", line 138 |
| 6 | `already_posted` Alert; OK disabled | ✓ amended | Names the earlier post's chat (R1 HI-02) and says "may already be in" (R2 IN-06). Tests at lines 313, 329, 398, 423, 263, 277 |
| 7 | `team_chat_not_bound` / `telegram_unavailable` / `nothing_to_post`; network error on the preview | ✓ | test at line 353 plus the error cases |
| 8 | Disabled reasons with a focusable wrapper; hidden when off | ✓ | tests at lines 176, 198; TeamReportPage line 615 |
| 9 | A confirmed post invalidates `TeamChat` | ✓ | `entities/Report/api/cacheTags.ts:43-44` |
| 10 | backstop: a 5-part preview stays in one 60vh scroller with the footer visible at 320 and 1280 px | ⚠️ insufficient_spec | jsdom proves one container with `maxHeight: 60vh` (line 216), not the visible footer. UAT 10 |
| 11 | backstop: Post and Copy stack as block buttons at 320/375 px, no side scroll | ⚠️ insufficient_spec | Needs a real viewport. UAT 10 |
| 12 | backstop: a markup chat title stays literal text, no img | ✓ | PostTeamReport test at line 629; TeamReportPage test at line 591 |

**06-14 status line, `telegram_linked`, Users tag**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `GET /github/status` `telegram {…}`: counts only | ✓ | `telegram_service.status_counts:487-517`; `test_github_status.py` |
| 2 | The /github Telegram line in three states | ✓ | GitHubPage tests at lines 514-585 |
| 3 | `UserResponse.telegram_linked` derived; the chat id is never serialized | ✓ | `schemas/auth.py:23, 49`; `test_user_contacts.py` |
| 4 | Users `linked` tag, tooltip, 190 px column, scroll 1340 | ✓ | UsersPage tests at lines 303, 361-411 |

**06-15 docs, ADR, gates**

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | ADR 0022 accepted, with every listed decision, the risks and the follow-ups | ✓ | `docs/adr/0022-telegram-notifications.md` (Decision, Consequences, Accepted risks at line 48, Follow-ups at line 56) |
| 2 | ADR index and the docAnchor case | ✓ | `docs/adr/README.md:30`; `docAnchor.cases.json:384`; `test_doc_outline.py` passes |
| 3 | ARCHITECTURE covers the components, data model, flows, prune, security and gaps | ✓ | `docs/ARCHITECTURE.md` (flows 20-22; Known gaps include the R3-IN-05 re-post count) |
| 4 | CLAUDE.md updated | ✓ | CLAUDE.md lines 36, 41, 44, 67-69, 78, 114 |
| 5 | MIGRATIONS row; CHANGELOG entry | ✓ | `_docs/MIGRATIONS.md:36`; `CHANGELOG.md:3` |
| 6 | The deploy/README.md "Telegram" runbook | ✓ | `deploy/README.md:217` onwards (bot, privacy, piped token, checks, link, telegram-test, bind, A11 probe, off and rotate, Russia) |
| 7 | Every CI gate passes | ✓ | Gate runs below |
| 8 | The SUMMARY has the renumbering and UAT checklists | ✓ | `06-15-SUMMARY.md:142, 242` |

**Score:** 127/131 truths verified (4 SC + 127 plan truths = 131). The other 4 are `verification: backstop` viewport truths, which abstain as insufficient_spec and go to human verification. None failed, and 0 are present-but-behavior-unverified.

### Required Artifacts

`verify.artifacts` across the 15 plans: 49/50 passed. The one miss is a false negative. `test_telegram_isolation.py` failed the literal pattern `notifications`, but the file queries the `Notification` model and compares every bell row (lines 31, 179-181). Every other artifact exists, is substantive and is wired.

### Key Link Verification

`verify.key-links`: 36/36 verified across the 15 plans. I also spot-read: `loop.tick` → `telegram_step` after `outbox` (`loop.py:84-89`); `telegram_step` → `_poll`, `fanout_step` (always), `send_step` (client only), each in `_sub_step` with its own try/except (`worker/telegram.py:212-240`); REST and MCP → `telegram_outbox_service.post_team_report`; `TeamReportPage` → `TeamChatLine`, `PostTeamReportButton`; `SettingsPage` → `ConnectTelegram`.

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| ConnectTelegram card | `me` | `GET /telegram/me` → `telegram_service.me` (users row + `telegram_state`) | yes | ✓ FLOWING |
| TeamChatLine | `teamChat` | `GET /telegram/team-chat` → `team_chat_status` (`telegram_state`) | yes | ✓ FLOWING |
| PostTeamReportModal | `preview.parts` | `POST /reports/team/telegram` → `report_service.team_report` → `split_report`/`render` | yes | ✓ FLOWING |
| StatusCard TelegramLine | `telegram` | `GET /github/status` → `status_counts` (COUNT queries) | yes | ✓ FLOWING |
| Users `linked` tag | `telegram_linked` | `UserResponse` derived from `users.telegram_chat_id` | yes | ✓ FLOWING |
| DM body | `body_html` | `fanout` → `dm_input` (Notification + ActivityEvent + User + comment) → `dm_line` | yes | ✓ FLOWING |

### Behavioral Spot-Checks and Gate Runs (run by the verifier, in this worktree)

| Gate | Command | Result | Status |
|------|---------|--------|--------|
| api suite | `cd api && .venv/bin/python -m pytest -q` | **3263 passed, 3 deselected**, 8 warnings (known SQLite expression-index reflection), 319.6 s | ✓ PASS |
| ruff | `uvx ruff@0.17.2 check .` / `format --check .` | "All checks passed!" / "242 files already formatted" | ✓ PASS |
| alembic | temp DB in the scratchpad: `upgrade head`, `check`, `heads`, plus `downgrade -1` + `upgrade head` | 0015→0016 applied; "No new upgrade operations detected"; `0016 (head)`; the round trip is clean; `notifications` AUTOINCREMENT | ✓ PASS |
| load test | `pytest -m load -q src/tests/load` | 3 passed in 29.7 s | ✓ PASS |
| vitest | `npm --prefix ui test -- --run` (alone) | **109 files, 1765 passed**; no 5 s timeouts | ✓ PASS |
| ESLint | `npm --prefix ui run lint` | exit 0 | ✓ PASS |
| build | `npm --prefix ui run build` | `tsc -b` + vite built (chunk-size warning only) | ✓ PASS |
| contract | export `openapi.json`, `npm --prefix ui run codegen`, `git diff --exit-code api/openapi.json ui/src/shared/api/generated` | exit 0, no drift; the tree stayed clean | ✓ PASS |

### Probe Execution

The phase declares no `scripts/*/tests/probe-*.sh` probes. The A11 probe is a manual Telegram probe in the runbook, so it is in UAT 8 and was not run here (no network calls to Telegram).

### Requirements Coverage

| Requirement | Source plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| TG-01 | 01, 02, 05, 06, 14, 15 | Link with a one-time `/start` deep link from Settings; unlink or stop at any time | ✓ SATISFIED | SC1 above |
| TG-02 | 01, 03, 07, 09, 12, 15 | DMs on assigned, review requested, @mentioned | ✓ SATISFIED | SC2 above |
| TG-03 | 01, 08, 10, 11, 12, 13, 15 | The lead posts the team report in one click; long reports split cleanly | ✓ SATISFIED | SC3 above |
| TG-04 | 02, 04, 07, 09, 11, 14, 15 | A Telegram failure never breaks a tracker action; the bell gets every notice | ✓ SATISFIED | SC4 above |

No orphaned requirements: REQUIREMENTS.md maps exactly TG-01..TG-04 to Phase 6, and every plan claims at least one of them. REQUIREMENTS.md, ROADMAP.md and STATE.md still show them Pending. That is the lane rule (a merge-time edit), not a gap.

### Decision Coverage

`check.decision-coverage-verify`: **32/32** CONTEXT decisions honored by the shipped artifacts (non-blocking gate). The gate-log amendments (A1, A2, A19, the A20 rejection, the token file `~/.ulbi/telegram-key`) are reflected in the code and the runbook.

### Test Quality Audit

| Test file | Linked req | Active | Skipped | Circular | Assertion level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| test_telegram_isolation.py | TG-04 | 10 (8 parametrized + 2) | 0 | no | Behavioral (full snapshot equality against a Telegram-off snapshot) | strong |
| test_telegram_fanout.py | TG-02 | 18 | 0 | no | Value/behavioral (real REST writes → rows → sent texts) | strong |
| test_telegram_outbox.py | TG-02, TG-04 | 28 | 0 | no | Behavioral (row states, clocks, fake Bot API calls) | strong |
| test_telegram_post.py | TG-03 | 25 | 0 | no | Behavioral | strong |
| test_telegram_format.py | TG-03 | 17 incl. fuzzed | 0 | no | Property/value | strong |
| test_telegram_link.py / _poll.py / _team.py | TG-01, TG-03 | 12 / 23 / 13 | 0 | no | Behavioral | strong |
| test_telegram_secrets.py / _client.py | TG-04 | 7 / 17 | 0 | no | Value (captured logs, classify outcomes) | strong |
| UI ConnectTelegram / ConnectTeamChat / PostTeamReport | TG-01, TG-03 | 35 / 29 / 25 | 0 | no | Behavioral (stubbed fetch on a real RTK store, fake timers, store and storage snapshots) | strong |

Disabled tests on requirements: 0. Circular patterns: 0. Insufficient assertions: 0 (the viewport backstops are routed to humans instead).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | | No TBD/FIXME/XXX, TODO/HACK or stub returns in the added lines (`status="TODO"` is a ticket status) | — | — |
| `ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx` | ~422 | R3-IN-02: shows the server `expires_at` while the timer runs from receipt | ℹ️ Info | Copy only, on a skewed clock |
| `deploy/README.md` | ~290 | R3-IN-04: the leak check needs bash (`PIPESTATUS`) | ℹ️ Info | Box shell is bash; UAT 9 says so |
| `.planning/.../06-15-SUMMARY.md` | 256 | Stale hand-off about the quiet-hours fallback | ℹ️ Info | Planning text only |

Deferred by the review dispositions (recorded and accepted, not gaps): core IN-06 (the api container holds the token through the shared env file; ADR follow-up), outbox IN-02, IN-03 and IN-06, and R2 ui IN-05 (the re-post modal shows every part; now in ARCHITECTURE Known gaps).

### Lane facts (expected, not gaps)

- At merge, migration `0016_telegram` becomes `0017` and ADR 0022 becomes 0023 (main has Lane B's 0016/0022). MCP goes from 30 here to 33 under main's cap of 36. The checklist is in `06-15-SUMMARY.md:142`.
- STATE.md, ROADMAP.md and REQUIREMENTS.md are deliberately untouched on this branch.

## Human Verification Required

These are the live and visual items. The exact procedures are in `06-UAT.md`, and they respect the constraints: DMs only to the lead's own Telegram, no teammate accounts, the real team post only with the lead's go, and the token never printed.

### 1. Token in, Telegram on (box)
**Test:** After the merge and the deploy, pipe `~/.ulbi/telegram-key` with the runbook recipe.
**Expected:** `telegram: on` in the worker log; the /github Telegram line says "on"; Settings offers Connect Telegram.
**Why human:** Needs the real token and the box.

### 2. Link the lead's own Telegram
**Test:** Settings → Telegram → Connect Telegram → Open Telegram → Start.
**Expected:** The bot replies "Connected to Ulbi Tracker as …"; the card shows "Connected as @…"; Users shows `linked`.
**Why human:** Real deep link and polling.

### 3. One DM via telegram-test
**Test:** `telegram-test --username <lead>` in the Moscow daytime.
**Expected:** The fixed test message arrives in the lead's Telegram; there is no bell notice.
**Why human:** Real `sendMessage`.

### 4. Switch, /stop, block, re-link
**Test:** From the lead's own Telegram and Settings.
**Expected:** The copy and states as specified; a re-link turns messages on.
**Why human:** Real bot commands and `my_chat_member` updates.

### 5. Bind a lead-only test group, then «Еженедельные отчёты» on the lead's go
**Test:** The startgroup link or `/bindchat@ulbi12_bot <token>`, sent as the lead.
**Expected:** "This chat will receive the team's Friday report."; the Team chat line shows the title; record the chat type.
**Why human:** Real groups and privacy mode.

### 6. Preview and post to the test group; a second post is refused
**Expected:** The exact parts arrive; the Posted line appears; then `already_posted`.
**Why human:** Real delivery and rendering.

### 7. The real team report, only on the lead's explicit go
**Expected:** The previewed messages arrive in order.
**Why human:** Messages real teammates.

### 8. A11 UTF-16 probe (dev bot)
**Expected:** 4000 Cyrillic ok, 4097 too long; record the emoji answer.
**Why human:** Measures Telegram itself.

### 9. Token leak grep on the box (bash)
**Expected:** All counts 0, `redacted: 0`, no `LOGS FAILED`.
**Why human:** Production logs.

### 10. Viewports 320 / 375 / 1280 px (backstop truths 06-06 #20, 06-10 #14, 06-13 #10-11)
**Expected:** Block buttons, no side scroll, long titles wrap, the 5-part preview footer stays visible.
**Why human:** jsdom has no layout.

### 11. (Optional) A bell-sourced DM through GitHub on the lead's own ticket
**Expected:** A "Blocked on you" DM and the matching bell notice.
**Why human:** Real GitHub and CI; the reasons are already proven by tests.

## Gaps Summary

There are no gaps. Every roadmap success criterion and 127 of 131 plan truths are verified by code I read and by tests that ran green here. All 8 CI-equivalent gates pass: api 3263 passed, ruff, alembic one head, load 3 passed, vitest 1765, ESLint, build, and no contract drift. The phase goal holds in the codebase.

The 4 unverified truths are viewport backstops that jsdom cannot prove, so they abstain as insufficient_spec and go to humans. Live Telegram behaviour (a real DM, a real bind, the A11 length probe, the token grep on the box) needs the bot and the box. That makes the status `human_needed`, not `passed`. Two review-round-3 Infos (R3-IN-02 copy on a skewed clock, R3-IN-04 bash-only leak check) stay open as advisories. Neither blocks the goal.

---

_Verified: 2026-11-09T09:05:08Z_
_Verifier: Claude (gsd-verifier)_
