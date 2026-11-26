---
phase: 10-telegram-bot-queries
verified: 2026-11-14T09:04:29Z
status: human_needed
score: 5/7 must-haves verified
covered_files:
  - ".planning/phases/10-telegram-bot-queries/10-01-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-01-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-02-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-02-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-03-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-03-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-04-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-04-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-05-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-05-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-06-PLAN.md"
  - ".planning/phases/10-telegram-bot-queries/10-06-SUMMARY.md"
  - ".planning/phases/10-telegram-bot-queries/10-07-PLAN.md"
  - "CHANGELOG.md"
  - "CLAUDE.md"
  - "api/src/core/bot_commands.py"
  - "api/src/integrations/telegram_cards.py"
  - "api/src/integrations/telegram_client.py"
  - "api/src/services/meeting_service.py"
  - "api/src/services/telegram_query_service.py"
  - "api/src/services/telegram_service.py"
  - "api/src/worker/telegram.py"
  - "api/src/worker/telegram_queries.py"
  - "deploy/README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0028-read-only-bot-queries.md"
  - "ui/src/features/ConnectTelegram/ConnectTelegram.tsx"
  - "ui/src/features/ConnectTelegram/commandHint.ts"
covered_digest: "v4:sha256:c85c7ce51179f13ac569acc75195bf586404e9e0300aa1613f4e7eb802a7da19"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Plan 10-07 Task 2-3, only after the lead says yes: on a DEV bot (never @ulbi12_bot, never the production team chat), privacy mode on, in a test supergroup with Topics, bound as the team chat through the local stack: send `/t@<devbot> UL-n` in a topic, `/help@<devbot>`, type `/` to open the menu, send a bare `/t UL-n` right after the bot posted, then in a linked private chat send `/me`, `/meetings` and `/help`."
    expected: "The card arrives as a reply to the asking message in the same topic with every D-10 line; /help lists the 15 commands in the `/cmd@<devbot>` form; the `/` menu shows the English descriptions (group: 15, private: 15 + stop); the bare-command result is recorded either way; the private chat gets /me with mentions and report status, the user's own meetings in their zone with no call link, and the private help ending with `Send /stop to disconnect.`"
    why_human: "Every automated test runs against the fake Telegram transport; real delivery, reply threading, topic routing and the published menu can only be seen on Telegram, and D-17 requires the lead's yes before any message is sent."
  - test: "The D-24 entity probe (deploy/README.md \"Telegram\", \"The D-24 entity probe (once, on the dev bot)\"), on the dev bot only, after the lead's yes."
    expected: "`safe -> []` and `raw -> ['bot_command', 'mention']`. The result (pass, or fallback neutraliser used and the probe passing again) is recorded in ADR 0028 Follow-ups and the 10-07 SUMMARY, with no token, chat id or Telegram id."
    why_human: "Whether Telegram's server-side entity parser treats U+FF20 and U+FF0F as plain text (research assumption A1, behind SC 3's no-ping promise and threat T-10-36) can only be observed from the entities Telegram returns. This is the DEPLOY PRECONDITION from 10-SECURITY.md."
  - test: "Settings -> Telegram at 320 px wide and on desktop, with Telegram on (linked and not linked) and with a long bot username."
    expected: "The command hint is one secondary line under the card, wraps cleanly (overflowWrap anywhere), never overflows the card, and is absent while Telegram is off."
    why_human: "Visual layout; jsdom tests prove presence, class and copy only."
---

# Phase 10: Telegram Bot Queries Verification Report

**Phase Goal:** As a teammate in the team Telegram chat, I want to ask the bot about a ticket, the week or the team (`/t UL-123`, `/who`, `/week`, ...) and get a short, read-only answer in a few seconds, so that nobody has to open the tracker to learn what a ticket is, who is on it, its status and whether it is ready to start.
**Verified:** 2026-11-14T09:04:29Z (branch `feat/telegram-queries`, HEAD b9370f40, diff base 9b2a0202)
**Status:** human_needed
**Re-verification:** No (initial verification)

## Goal Achievement

The code path is complete and wired end to end: group or private message -> `telegram_service.apply_updates` gate -> `QueryIntent` -> `telegram_queries.admit` / `take_due` -> `compute` (one committed session, `ensure_current` first, savepoint per query, gate re-check) -> `telegram_query_service.answer` over the existing read models -> `telegram_cards` renderers with `safe` -> `sendMessage` replies with no session open. Every link was read in the code and is exercised by tick-level tests on the fake transport. What remains is the real-Telegram evidence that plan 10-07 owns, which is gated on the lead's yes.

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC 1: in the bound team chat `/t@bot UL-123` (also `/t 123`, `#123`, up to 3 keys) answers within a tick or two with a plain-text card: key, title, status, area, size, assignees by name, phase, cycle and carry count, readiness, blocks count, PR state, link | VERIFIED | Parser `api/src/core/bot_commands.py:81-118` (refs only through `parse_ticket_ref`, `MAX_REFS=3`); group gate `api/src/services/telegram_service.py:864-902`; handler `api/src/services/telegram_query_service.py:123-176`; card `api/src/integrations/telegram_cards.py:208-224` (title and names through `safe`). Reply payload `telegram_service.py` `Reply.payload` adds `reply_parameters {message_id, allow_sending_without_reply: true}`, no `parse_mode`, previews off. Tests: `test_telegram_query_poll.py::test_tracer_t_in_the_team_chat_answers_a_card_as_a_reply` (same tick, reply, no parse_mode, offset moved), `test_a_forum_topic_question_is_answered_in_its_topic`, `test_telegram_queries.py::test_a_card_with_every_line` (all nine lines in order, incl. `Phase 9 · Week 2026-W46 (carried ×1)`, `✗ Waiting for … (IN_REVIEW), … (TODO)`, `Blocks 1 open ticket`, `PR: open · review needed · CI passing`, stuck line), `test_up_to_three_tickets_with_not_found_and_the_note`, `test_every_spelling_of_a_key_works`, `test_a_malformed_ref_or_none_answers_the_usage_line`. Real-Telegram delivery: human item 1. |
| 2 | SC 2: `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase N`, `/roadmap`, `/tz`, `/find`, `/help` answer from the same read models as the pages; long lists cut with "…and N more" and a link; every message within Telegram's limit | VERIFIED | Handlers `telegram_query_service.py:189-544` read `team_query_service.team_status` (memoised per batch) / `my_work` / `cycle_progress`, `cycle_service.cycle_detail` / `cycle_unassigned`, `dependency_service.row_summaries` / `phase_graph`, `daily_service.day_view`, `meeting_service.team_upcoming` / `list_occurrences`, `roadmap_service.detail` / `overview`, `tz_service.overview`, `search_service.search_ticket_ids`; no new SQL beyond loading tickets by id. `HANDLERS` (l.547-563) locked equal to `QUERY_COMMANDS` by `test_telegram_queries.py::test_every_command_has_a_handler`. Caps and budget: `telegram_cards.fit_sections` / `fit_lines` / `more_line` (l.290-346); tests `test_fit_lines_*`, `test_forty_emoji_rows_stay_within_the_budget`, `test_forty_emoji_cycle_rows_stay_within_the_budget`, `test_three_long_emoji_titles_fit_and_keep_surrogate_pairs`, `test_week_caps_at_fifteen_rows`, `test_render_roadmap_caps_at_fifteen_phases`, `test_team_upcoming_keeps_the_first_ten_by_start`. Per-command service tests: `test_tracer_who_answers_from_team_status`, `test_stuck_lists_age_and_daily_blocker_rows`, `test_review_shows_the_queue_and_the_waiting_prs`, `test_daily_shows_counts_missing_names_and_cut_blockers_only`, `test_week_groups_the_open_tickets_by_status`, `test_free_lists_unassigned_tickets_ready_first`, `test_blocked_lists_blocked_then_waiting_tickets_once`, `test_phase_answers_progress_readiness_and_links`, `test_roadmap_lists_open_numbered_phases_capped`, `test_tz_answers_covered_planned_and_uncovered`, `test_find_lists_ten_tickets_with_their_links`, `test_help_in_the_team_chat_answers_the_command_list`. |
| 3 | SC 3: answers only in the bound unbroken team chat (in its topic) and linked active non-system private chats; silent elsewhere and to bots, anonymous admins, channel posts; `/me` needs a linked sender; group meetings team-audience only with no call link; nothing lead-only | VERIFIED | Gate: `telegram_service.py:874-878` (bound id, `team_last_error` null, not `is_bot`, no `sender_chat`), private `_linked_private_user` l.722-738 (private, sender == chat, active, non-system); re-check in the answers' session `telegram_query_service.still_allowed` l.90-111. Silence matrix `test_telegram_query_poll.py::test_the_bot_is_silent_where_it_must_be` (13 cases: three broken bindings, other supergroup, plain group, channel, bot sender, anonymous admin, channel `sender_chat`, other bot, deactivated, system, foreign sender; asserts no send, offset moved, no text/ids/"query" in logs), `test_a_stop_in_the_same_batch_answers_only_the_stop`, `test_the_bot_removed_in_the_same_batch_answers_nothing`, `test_an_unlinked_private_chat_gets_the_fixed_help_text`. `/me`: `test_me_from_an_unlinked_sender_in_the_team_chat`, `test_me_in_the_team_chat_leaves_mentions_and_the_report_out`. Meetings: `meeting_service.team_upcoming` filters `Meeting.audience == "team"` itself and returns `TeamOccurrenceView` (no call/doc/notes/RSVP/id fields); `test_meetings_visibility.py::test_the_team_chat_read_leaves_the_hidden_meeting_out`, `test_tracer_meetings_in_the_team_chat_lists_team_meetings_only`, `test_private_meetings_follow_the_askers_own_visibility_and_zone`. Lead-only: `/find` reads tickets only (`test_find_never_returns_a_lead_only_doc_page`); no handler touches reports of others or docs. The no-ping half of "nothing injected" depends on Telegram's parser: truth 7. |
| 4 | SC 4: never writes tracker data, never logs message text, rate-limits per chat and per user (silent drops), a query failure never fails the tick, the offset or the bind | VERIFIED | Read-only: `test_telegram_query_poll.py::test_answering_every_command_writes_no_tracker_row` (every handler, team plus private `/me`, snapshot of the write tables unchanged, no generic-error answer), `test_a_query_at_the_week_boundary_closes_the_old_week_once` (the only write is `ensure_current`'s committed close, once), `test_layering.py::test_the_query_service_imports_no_writer_and_no_client`, `test_bot_commands_is_pure`, `test_telegram_cards_is_pure`, plus the transitive probe that api/MCP/CLI never load `worker.telegram_queries`. Logs: `test_telegram_secrets.py::test_the_query_flow_never_logs_text_ids_or_the_token`, `QueryIntent.__repr__` names scope and command only; `test_bound_chat_text_that_is_no_query_is_neither_stored_nor_logged`. Limits: `api/src/worker/telegram_queries.py:57-227` (15/min team, 6/min asker, 10/min private, queue 5 per chat / 20 total / 60 s, 3 s team spacing); `test_telegram_query_limits.py` (`test_one_asker_gets_six_questions_a_minute`, `test_the_team_chat_takes_fifteen_questions_a_minute`, `test_a_private_chat_takes_ten_a_minute_and_its_asker_six`, `test_a_chat_queue_holds_five_…`, `test_the_whole_queue_holds_twenty`, `test_a_question_that_waited_over_a_minute_is_dropped`, `test_the_drop_line_is_written_at_most_once_a_minute_with_the_count_only`, `test_tracer_a_second_question_is_answered_on_the_next_tick`). Isolation: `_answer_one` savepoint + catch (l.230-246), session-level catch (l.290-293), poll replies sent before the session (`worker/telegram.py` `_poll`); tests `test_a_failing_query_answers_the_generic_line_and_keeps_the_batch`, `test_a_failing_answers_session_never_stops_the_batch`, `test_telegram_isolation.py::test_a_raising_query_answers_the_generic_line_and_the_bind_still_lands`, `test_a_raising_ensure_current_in_the_answers_session_keeps_the_poll`, `test_a_bind_confirmation_goes_out_before_the_answers_session`, `test_an_overrunning_answers_session_never_loses_the_confirmation`. `MAX_REPLIES_PER_TICK` 5 and `REPLY_BUDGET_SECONDS` 3.0 unchanged. |
| 5 | SC 5: `setMyCommands` publishes the English menu; ADR 0028, ARCHITECTURE, CLAUDE.md, deploy/README "Telegram", the Settings hint and CHANGELOG updated; full suites green locally | VERIFIED (suites: orchestrator-run) | Menu: `worker/telegram.py` `_menu` / `_publish_menu` after an ok `getMe` (default scope 15 + `stop`, `all_group_chats` 15, descriptions from `bot_commands.COMMANDS`); tests `test_the_menu_is_published_after_getme_on_a_fresh_process`, `test_the_menu_is_published_again_only_with_the_daily_getme`, `test_a_failing_menu_call_is_logged_by_code_and_never_stops_the_poll`, `test_a_refused_token_publishes_no_menu`. Docs: `docs/adr/0028-read-only-bot-queries.md` (accepted; D-01, D-02, D-06/D-22, D-07/D-18, D-09/D-24, D-12, D-14/D-19, D-23, amends 0023 D-18), `docs/adr/0023-telegram-notifications.md:9` "Amended by", `docs/adr/README.md:31,36`, `docs/ARCHITECTURE.md` flow 31 (l.351), rule 36 (l.435), Known gaps (l.467, l.491), Deviations (l.521); `docAnchor.cases.json` carries the ADR 0028 and flow-31 cases; CLAUDE.md module lists, Telegram paragraph, invariant and key paths; `deploy/README.md` "Telegram" (asking, silent cases, limits, log lines, menu, off-boarding, the entity probe); CHANGELOG Phase 10 entry. Settings hint: `ui/src/features/ConnectTelegram/commandHint.ts`, `ConnectTelegram.tsx` (shown only when `me.enabled`); `ConnectTelegram.test.tsx` hint suite, 41/41 passed in this run. Full api and ui suites: orchestrator-run, results appended. |
| 6 | Plan 10-07: the dev-bot walk-through (card as a reply in the topic, `/help`, the published menu, the bare-command result, linked private `/me`, `/meetings`, `/help`) | ? UNCERTAIN (human) | Not executed by design: D-17 requires the lead's yes before any Telegram message. Human item 1. |
| 7 | Plan 10-07 / D-09, D-24: `safe` output (`＠`, `／`) carries no `mention` and no `bot_command` entity on real Telegram, so an answer never pings or offers a command | ? UNCERTAIN (human) | Code side verified: `telegram_cards.safe` (l.96-101) on every people-written field; `test_safe`, `test_safe_leaves_no_ascii_at_sign`, `test_people_written_text_never_pings` (cards and service), `test_a_meeting_title_never_pings`, hidden-character tests. Telegram's own entity parsing (research A1, threat T-10-36) is unproven until the probe runs. Human item 2; this is the deploy precondition. |

**Score:** 5/7 truths verified (0 present-but-behavior-unverified; 2 need the lead's real-bot check)

### Spot-checks of single-plan decisions

| Decision | Plan | Result | Evidence |
|---|---|---|---|
| D-04 `/daily` | 10-03 | VERIFIED | `telegram_query_service._daily` passes only names, posted flags and Blocker texts; `telegram_cards.render_daily` / `_blocker` (cut at 120 on a word, lost keys appended, WR-02). `test_daily_shows_counts_missing_names_and_cut_blockers_only` asserts "posted 2 of 3", "Not posted yet: Carol", the cut blocker with `＠`/`／`, no Progress or Help text, link `/daily`; `test_render_daily_keeps_the_keys_a_long_blocker_cut_off`. |
| D-10 the card | 10-01 | VERIFIED | `test_a_card_with_every_line` pins all nine lines; `test_a_ready_ticket_and_a_closed_one` (no readiness line when closed); usage, not-found and "Up to 3 tickets at a time." tests. No body or comments read. |
| D-15 ADR 0028 and docs | 10-06 | VERIFIED | ADR 0028 present and accepted, records the listed decisions and the amendment; ADR 0023 has the "Amended by" line; README index rows; ARCHITECTURE flow 31 and rule 36; CLAUDE.md and deploy/README updated. |
| D-16 Settings hint | 10-06 | VERIFIED (copy evolved) | One secondary line only while Telegram is on. The copy now teaches the `/cmd@<bot>` form ("In the team chat: /t@bot UL-123, /who@bot, /week@bot… — /help@bot for all, or pick one from the / menu."), falling back to the `/` menu when no bot name is cached: review IN-08 (fc48472c), because privacy mode delivers a bare command only when the bot posted last. This serves D-16's intent better than the literal plan copy; no API change (`bot_username` already in `GET /telegram/me`). Visual check: human item 3. |
| D-21 `/find` link | 10-04 | VERIFIED | The UI has no all-tickets search route (only per-view `?q=` lists and the docs search), so each row carries its own ticket link and there is no search link: `test_find_lists_ten_tickets_with_their_links`, `test_find_usage_never_echoes_the_query`. |

### Prohibitions (from the plans)

| Prohibition | Result | Evidence |
|---|---|---|
| No change to MCP, REST routes, schemas, `api/openapi.json`, generated client or migrations | Holds | `git diff --stat 9b2a0202..HEAD -- api/openapi.json ui/src/shared/api/generated api/alembic api/src/mcp_server` is empty |
| No tracker write, no `log_event` / `notify_user` / `ticket_service` from the query path | Holds | layering lock + write-snapshot sweep (truth 4) |
| No network call with a session open; none across a send | Holds | `compute` commits and closes before returning; sends in `_answer_due` / `_poll` run after; `setMyCommands` after the identity session closes |
| No text, args, chat id, Telegram id or name in logs | Holds | secrets sweep, silence-matrix log asserts |
| `integrations.telegram_client` imported only under `src/worker/` | Holds | `test_layering.py` (transitive) |
| Group meetings never via `visible_clause(SYSTEM)` | Holds | `team_upcoming` filters audience itself; visibility case |
| No Telegram call, no deploy in 10-01..10-06 | Holds | no probe result recorded; 10-07 has no SUMMARY |

### Required Artifacts

| Artifact | Status | Details |
|---|---|---|
| `api/src/core/bot_commands.py` | VERIFIED | 118 lines; `parse`, `parse_refs`, `COMMANDS`, `QUERY_COMMANDS`; imported by `telegram_service`, `telegram_query_service`, `telegram_cards`, `worker/telegram` |
| `api/src/integrations/telegram_cards.py` | VERIFIED | `safe`, card, fitters, 14 renderers, `help_text`, `GENERIC_ERROR`; pure (layering test) |
| `api/src/services/telegram_query_service.py` | VERIFIED | `Batch`, `open_batch`, `still_allowed`, `answer`, 15 `HANDLERS` |
| `api/src/worker/telegram_queries.py` | VERIFIED | `admit`, `take_due`, `requeue`, `lose`, `log_drops`, `compute`, `_reset` |
| `api/src/worker/telegram.py` | VERIFIED | `_poll` admits intents, sends poll replies first, `_answer_due`, `_publish_menu` |
| `api/src/services/telegram_service.py` | VERIFIED | `TgMessage.message_id`, `Reply.reply_to`, `QueryIntent`, `ApplyResult`, team and private gates |
| `api/src/services/meeting_service.py` | VERIFIED | `team_upcoming`, `TeamOccurrenceView` |
| `docs/adr/0028-read-only-bot-queries.md` | VERIFIED | accepted; Follow-ups awaits the probe result (10-07) |
| `ui/src/features/ConnectTelegram/commandHint.ts`, `ConnectTelegram.tsx` | VERIFIED | hint rendered only when `me.enabled` |

### Key Link Verification

| From | To | Via | Status |
|---|---|---|---|
| `telegram_service._on_group_message` | `bot_commands.parse` | `_team_query` after the bind regex misses | WIRED |
| `telegram_service._on_message` (private) | `bot_commands.parse`, `telegram_cards.help_text` | linked-user branch | WIRED |
| `worker/telegram._poll` | `telegram_queries.admit` / `take_due` / `compute` | `_answer_due` | WIRED |
| `telegram_queries.compute` | `telegram_query_service.still_allowed` / `answer` | savepoint per intent | WIRED |
| `telegram_query_service` | read models (team_query, cycle, dependency, daily, meeting, roadmap, tz, search, github) | handler calls | WIRED |
| `telegram_query_service` | `telegram_cards.render_*` | every handler returns a rendered string | WIRED |
| `worker/telegram._publish_menu` | `bot_commands.COMMANDS` | `_menu(scope)` | WIRED |
| `docs/adr/README.md`, ADR 0023, ARCHITECTURE | ADR 0028 | links | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|---|---|---|---|---|
| `/t` card | ticket, cycle, PR, deps, stuck | `select(Ticket)`, `cycle_service.ticket_cycle_info`, `github_service.pr_summaries`, `dependency_service.ticket_block`, `team_status.stuck` | yes (tests seed real rows) | FLOWING |
| `/who`, `/stuck`, `/review` | people, stuck, wip, PRs | `team_query_service.team_status` | yes | FLOWING |
| `/daily` | posted/expected, blockers | `daily_service.day_view` | yes | FLOWING |
| `/meetings` (group / private) | occurrences | `team_upcoming` / `list_occurrences(actor=user)` | yes | FLOWING |
| `/phase`, `/roadmap`, `/tz`, `/find` | phase detail, overview, coverage, ids | `roadmap_service`, `dependency_service.phase_graph`, `tz_service.overview`, `search_service.search_ticket_ids` | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Phase-scoped api selection (parser, cards, queries, poll, limits, isolation, secrets, layering, meetings visibility, all telegram tests) | `cd api && .venv/bin/python -m pytest -q src/tests -k "telegram or bot_commands or meetings_visibility or layering"` | 1554 passed, 4864 deselected in 250 s | PASS |
| Settings hint | `npm --prefix ui test -- ConnectTelegram` | 41 passed | PASS |
| Full api suite, ruff, full ui suite, tsc, ESLint, build | — | orchestrator-run, results appended | — |

### Probe Execution

| Probe | Command | Result | Status |
|---|---|---|---|
| D-24 entity probe (`deploy/README.md` "Telegram") | runbook snippet on the dev bot | not run: needs the lead's yes and sends Telegram messages (D-17) | human item 2 |

No `scripts/*/tests/probe-*.sh` exist for this phase.

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| BOTQ-01 (parser, 15 commands, `@bot`, other bot ignored, refs via `parse_ticket_ref`, privacy on) | 10-01, 10-07 | SATISFIED (real-bot confirmation pending) | `bot_commands.py`; `test_bot_commands.py` (`test_every_query_command_parses`, `test_another_bots_command_is_none`, `test_parse_refs_*`) |
| BOTQ-02 (access gate, topic, reply, silence, unlinked help, no oracle) | 10-01, 10-02, 10-04 | SATISFIED | truth 3 |
| BOTQ-03 (ticket card) | 10-01, 10-07 | SATISFIED (real-bot confirmation pending) | truth 1 |
| BOTQ-04 (team and plan answers from read models, caps, budget, nothing lead-only) | 10-03, 10-04 | SATISFIED | truth 2, truth 3 |
| BOTQ-05 (read-only, isolated, limits, failure isolation, menu) | 10-01, 10-05, 10-07 | SATISFIED | truth 4, truth 5 |
| BOTQ-06 (ADR 0028, ARCHITECTURE, CLAUDE.md, deploy/README, Settings hint, CHANGELOG; full suites green) | 10-06 | SATISFIED (full suites: orchestrator-run) | truth 5 |

No orphaned requirements: REQUIREMENTS.md maps exactly BOTQ-01..06 to Phase 10 and every one is claimed by a plan.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| (phase files) | — | TBD / FIXME / XXX | none found | — |
| `ui/src/features/ConnectTelegram/ConnectTelegram.tsx` | ~44 | a blank line before the `DeepLink` doc comment was removed | Info | cosmetic only |
| `api/src/integrations/telegram_cards.py` | 93 | `_COMMAND_SLASH` uses a Unicode `\w` lookbehind, so a `/` right after a non-ASCII letter (`тест/stop`) is left as ASCII `/` | Info | probably inert (Telegram needs a word boundary before a command), but worth adding one such string to the 10-07 entity probe |

### Human Verification Required

### 1. Dev-bot walk-through (plan 10-07, needs the lead's yes)

**Test:** Lead creates or reuses a dev bot (never @ulbi12_bot) with privacy mode on and groups allowed, a test supergroup with Topics, puts the dev token in local `api/.env`, runs the local stack, binds the test group as the team chat and links their own private chat. Then: `/t@<devbot> UL-n` in a topic; `/help@<devbot>`; type `/` to see the menu; a bare `/t UL-n` right after the bot posted; in the private chat `/me`, `/meetings`, `/help`.
**Expected:** card as a reply in the same topic with all D-10 lines; help in the `@<devbot>` form; menu with the English descriptions; bare-command arrival recorded either way; private `/me` with mentions and report status, own meetings in own zone with no call link, private help ending `Send /stop to disconnect.`
**Why human:** only real Telegram shows delivery, threading, topic routing and the menu; D-17 forbids any send without the lead's yes.

### 2. D-24 entity probe (deploy precondition)

**Test:** the runbook snippet in `deploy/README.md` "Telegram" on the dev bot.
**Expected:** `safe -> []` and `raw -> ['bot_command', 'mention']`; record it in ADR 0028 Follow-ups and the 10-07 SUMMARY (no token or ids). If `safe` shows either entity: do not deploy; plan 10-07 switches `safe` to the fallback neutraliser, updates its tests and reruns the probe.
**Why human:** Telegram's entity parser decides; this closes T-10-36. **Unblocks the deploy:** per 10-SECURITY.md, Phase 10 must not be deployed until this probe passes and is recorded; if it ships earlier, T-10-36 reopens as OPEN/high.

### 3. Settings hint layout

**Test:** Settings -> Telegram at 320 px and on desktop, Telegram on (linked and unlinked), Telegram off.
**Expected:** one secondary line that wraps without overflow; absent when Telegram is off.
**Why human:** visual.

### Gaps Summary

No gaps. Every roadmap success criterion and every BOTQ requirement has code and passing tests behind it, with no contract, migration or MCP change. Two must-haves are open on purpose: plan 10-07's real-bot check and the `＠`/`／` entity probe. Both need the lead's yes to send Telegram messages. The entity probe is also the deploy gate. Accepted residual risks (IN-02 `/find` body matching, IN-03 off-boarding, IN-04, IN-09, answers at most once, limits in memory) are recorded in 10-SECURITY.md and ADR 0028. Separately, `deferred-items.md` notes pre-existing UI-suite timing flakes at default parallelism in files this phase did not touch; keep that in mind when reading the orchestrator's full UI run.

### Full-suite results (orchestrator-run)

Run on `feat/telegram-queries` at 4b302869 (after the review fixes), 2026-11-14:

| Check | Result |
|---|---|
| api `pytest -q` (full) | 6415 passed, 3 deselected (load test), 0 failed, 15 min 46 s |
| `uvx ruff@0.17.2 check .` + `format --check .` | clean (340 files) |
| ui `npm test -- --maxWorkers=4` (full) | 158 files, 3256 tests passed |
| ui `tsc -b`, `eslint .`, `npm run build` | clean, build ok |
| No drift since 9b2a0202 (openapi, generated client, alembic, mcp_server) | empty diff (verifier) |

---

_Verified: 2026-11-14T09:04:29Z_
_Verifier: Claude (gsd-verifier)_
