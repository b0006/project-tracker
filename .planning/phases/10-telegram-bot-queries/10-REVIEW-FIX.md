---
phase: 10-telegram-bot-queries
fixed_at: 2026-11-14T08:46:58Z
review_path: .planning/phases/10-telegram-bot-queries/10-REVIEW.md
iteration: 1
findings_in_scope: 10
fixed: 10
skipped: 0
accepted: 3
status: all_fixed
---

# Phase 10: Code Review Fix Report

**Fixed at:** 2026-11-14T08:46:58Z
**Source review:** .planning/phases/10-telegram-bot-queries/10-REVIEW.md
**Iteration:** 1
**Scope:** all warnings plus selected info findings (the lead's choice). IN-02, IN-04 and IN-09 are accepted risks: documented below, no code change.

**Summary:**
- Findings in scope: 10 (WR-01..WR-04, IN-01, IN-03, IN-05, IN-06, IN-07, IN-08)
- Fixed: 10
- Skipped: 0
- Accepted (no code change): 3 (IN-02, IN-04, IN-09)

**Where verification ran:** in the main checkout on `feat/telegram-queries` (`workflow.use_worktrees: false`, so no worktree), so the results can be reproduced from this tree:
- `cd api && .venv/bin/python -m pytest -q src/tests -k "telegram or bot_commands or meetings or layering"`
- `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`
- `npm --prefix ui test -- ConnectTelegram`, then `cd ui && npx tsc -b && npx eslint src/features/ConnectTelegram`

Results:
- the api selection: 1758 passed (4660 deselected);
- ruff: all checks passed, 340 files formatted;
- vitest `ConnectTelegram`: 41 passed;
- `tsc -b` and ESLint: clean;
- an earlier run with `doc_outline` added, after the ARCHITECTURE and ADR edits, passed too (1861). No REST contract, OpenAPI, MCP or migration change. `MAX_REPLIES_PER_TICK` is still 5, `REPLY_BUDGET_SECONDS` 3.0 and `MAX_ANSWERS_PER_TICK` 5.

| Finding | Status | Commit | Regression test |
|---|---|---|---|
| WR-01 | fixed: requires human verification | 2153b902 | `test_telegram_query_limits.py`: `test_a_bind_confirmation_goes_out_before_the_answers_session`, `test_an_overrunning_answers_session_never_loses_the_confirmation`, `test_the_session_checks_the_time_before_each_question` |
| WR-02 | fixed | 918dd5d7 | `test_telegram_cards.py::test_render_daily_keeps_the_keys_a_long_blocker_cut_off` |
| WR-03 | fixed | 0f885571 | `test_telegram_queries.py::test_week_lists_backlog_and_idea_tickets_of_the_week` |
| WR-04 | fixed | 0a2e7e73 | `test_telegram_queries.py::test_team_upcoming_keeps_the_first_ten_by_start` (now expects "…and 2 more"), `test_private_meetings_say_how_many_more_there_are` |
| IN-01 | fixed | 1b3a321b | `test_telegram_cards.py`: `test_safe_drops_the_hidden_characters_the_meeting_title_rule_refuses`, `test_safe_keeps_the_zero_width_joiner_and_non_joiner`, `test_safe_drops_every_character_of_the_meeting_title_deny_list` |
| IN-03 | fixed (docs) | 01c3a52c | none (runbook line) |
| IN-05 | fixed: requires human verification | 2153b902 | `test_telegram_query_limits.py`: `test_a_failed_answers_session_counts_its_questions_in_the_drop_line`, `test_answers_the_send_budget_has_no_room_for_wait_and_a_cut_one_is_counted` |
| IN-06 | fixed: requires human verification (necessity) | 0a2e7e73 | the existing `test_meetings_visibility.py` D-23 case and `test_team_upcoming_skips_cancelled_series_and_skipped_occurrences` stay green |
| IN-07 | fixed | 7bc7db8c | `test_bot_commands.py`: `test_args_come_from_the_cut_remainder`, `test_one_whitespace_rule_for_the_command_and_its_arguments` |
| IN-08 | fixed | fc48472c | `ConnectTelegram.test.tsx`: the hint suite (the `@bot` form, the nameless fallback, `commandHint`) |
| IN-02 | accepted | none | none |
| IN-04 | accepted | none | none |
| IN-09 | accepted | none | none |

## Fixed Issues

### WR-01: Bind and `/stop` confirmations now wait for the answers session, and are lost when it overruns

**Files modified:** `api/src/worker/telegram.py`, `api/src/worker/telegram_queries.py`, `api/src/tests/test_telegram_query_limits.py`, `docs/ARCHITECTURE.md` (flow 31 steps 5-7), `docs/adr/0028-read-only-bot-queries.md` (Failures), `deploy/README.md` (log lines)
**Commit:** 2153b902 (together with IN-05, which uses the same requeue and count machinery)
**Applied fix:**
- **Replies first.** `_poll` now sends all of the poll's replies right after the `apply_updates` commit, inside their own `REPLY_BUDGET_SECONDS`, before the answers' session opens: the confirmations and the expired-link replies first, then the help texts. A slow session can no longer starve a bind or `/stop` confirmation.
- **Room for the session and the answers.** The new `_answer_due` takes questions only while `MIN_COMPUTE_ROOM_SECONDS + REPLY_BUDGET_SECONDS` are left in the step. It passes `compute` a deadline of `deadline - REPLY_BUDGET_SECONDS`, then sends the answers inside their own 3 s budget.
- **A time check per question.** `compute` checks the time before each intent, not only once at the start.
- **Nothing lost to time.** An intent not reached goes back to the front of its chat's queue through the new `telegram_queries.requeue`. It keeps its arrival time, and the chat gets back its answer stamp from before it was taken. So it is answered on a later tick and still expires after 60 s. The same happens when the session never starts.
- **Busy chats.** A chat that got a poll reply this tick is still `busy`, so its question waits for a later tick.

**Needs human verification:** this changes pacing and state handling. Re-read `_poll` / `_answer_due` and the `requeue` contract: there is one taken question per chat per tick, and `_taken` is cleared on every `take_due`.

### WR-02: `/daily` drops ticket keys that come after ~120 characters of a Blocker

**Files modified:** `api/src/integrations/telegram_cards.py`, `api/src/tests/test_telegram_cards.py`, `api/src/tests/test_layering.py`
**Commit:** 918dd5d7
**Applied fix:**
- **Lost keys named again.** The new `_blocker` still cuts the text with `cut_words(safe(text), BLOCKER_MAX)`. It then adds, in parentheses, the `UL-n` keys that are in the full text but not in the cut text. They are found with the one key rule (`report_format.find_ticket_keys`) and printed with `format_ticket_key`, in first-appearance order. At most 5 are shown (`BLOCKER_KEYS_MAX`), then ", …".
- **Unchanged cases.** A key that the cut kept is not repeated. A short Blocker is unchanged.
- **Layering rule.** `test_telegram_cards_is_pure` now also allows the pure `core.report_format` and `core.ticket_keys` modules.

### WR-03: `/week` leaves out planned BACKLOG and IDEA tickets

**Files modified:** `api/src/integrations/telegram_cards.py`, `api/src/tests/test_telegram_queries.py`
**Commit:** 0f885571
**Applied fix:**
- **Every open status listed.** `WEEK_GROUPS` is now `IN_PROGRESS, IN_REVIEW, BLOCKED, TODO, BACKLOG, IDEA`, so `/week` lists every open status of the cycle.
- **The numbers agree.** The listed rows and the header's `done of total` now match (DONE is counted only in the header; WONTFIX is in neither, as in `cycle_progress`).
- **No false "nothing open".** "No open tickets this week." is shown only when no open ticket exists.

### WR-04: `/meetings` never shows "…and N more → link"

**Files modified:** `api/src/services/meeting_service.py`, `api/src/services/telegram_query_service.py`, `api/src/tests/test_telegram_queries.py`
**Commit:** 0a2e7e73 (together with IN-06, same function)
**Applied fix:**
- **`team_upcoming` can return the whole list.** It now takes `limit: int | None` (the default stays 10). With `None` it returns the whole window, still within `OCCURRENCES_MAX`.
- **No cut before the renderer.** The team path passes `limit=None`, and the private path no longer slices `listed`. `render_meetings` / `fit_lines` cap the list at `MEETINGS_CAP` and print the exact "…and N more → <link>".

### IN-01: `safe()` keeps U+061C and the invisible format characters

**Files modified:** `api/src/integrations/telegram_cards.py`, `api/src/tests/test_telegram_cards.py`
**Commit:** 1b3a321b
**Applied fix:**
- **More characters dropped.** `_CONTROLS` now also drops U+061C, U+200B, U+2060..U+2064, U+FEFF and U+FFF9..U+FFFB.
- **The same set as meetings.** This covers every character of `meeting_service._TITLE_HIDDEN`, and a test checks the whole deny-list.
- **The joiners stay.** The zero-width joiner and non-joiner are kept, as in the meeting rule.
- **No invisible characters in the source.** The set is written as escapes only.

### IN-03: Deactivated users who stay in the team chat keep full read access

**Files modified:** `deploy/README.md`
**Commit:** 01c3a52c
**Applied fix:** "Asking the bot" in the Telegram section has a new **Off-boarding** bullet. When you deactivate someone, also remove them from the team chat. Deactivation stops only their private-chat answers and their DMs.

### IN-05: Questions lost after `take_due` are not counted anywhere

**Files modified:** see WR-01 (same commit)
**Commit:** 2153b902
**Applied fix:** the cause of the loss decides between re-queueing and counting, as the lead preferred:

- **Out of time, never started:** back in the queue (`requeue`). This covers a turn the session never reached and an answer whose send never started (the answers' budget ran out, or `stop` was set).
- **Lost:** counted through the new `telegram_queries.lose`. This covers a session that failed (every question taken for it) and an answer whose send was cut half-way. That answer may have arrived, so it is never sent twice (answers stay at most once).

`log_drops` now runs at the end of the poll, so a loss in this tick is counted in this tick's line, still at most once a minute. The line's text is unchanged (`telegram: queries dropped by rate limit (N)`), so the docs and the drop-line tests stay valid. The runbook now says that N also counts these losses.

**Needs human verification:** state handling, as in WR-01.

### IN-06: Impossible-state guard: the status filter in `team_upcoming`

**Files modified:** `api/src/services/meeting_service.py`
**Commit:** 0a2e7e73
**Applied fix:**
- **Filter removed.** `_TEAM_LISTED` and its filter are gone: a cancelled series is never queried, and `include_skipped=False` never expands a skipped occurrence.
- **One status call.** The view keeps a single `occurrence_status` call.
- **Why it is safe, in the docstring.** The docstring now explains why every occurrence found is scheduled or moved.

**Necessity finding:** it removes code. Recorded as requiring human verification. The D-23 case in `test_meetings_visibility.py` and the cancelled/skipped test stay green.

### IN-07: The parser splits arguments from the uncut remainder, with a different whitespace rule

**Files modified:** `api/src/core/bot_commands.py`, `api/src/tests/test_bot_commands.py`
**Commit:** 7bc7db8c
**Applied fix:**
- **Arguments from the cut text.** `parse` now cuts `raw = rest.strip()[:RAW_MAX]` first and splits the arguments from `raw`, so no argument is longer than 200 characters.
- **One whitespace rule.** `_ARG_SPLIT` is compiled with `re.A`, so the command regex and the argument split share the ASCII whitespace rule. A Unicode space neither starts the arguments nor splits them; `/t UL-1<EM SPACE>UL-2` answers the usage line.

### IN-08: The Settings hint teaches bare commands for the team chat

**Files modified:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx`, `ui/src/features/ConnectTelegram/commandHint.ts` (new), `ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx`, `CLAUDE.md`, `CHANGELOG.md`
**Commit:** fc48472c
**Applied fix:**
- **With a cached bot name.** The hint is built from `me.bot_username`, which `GET /telegram/me` already returns: "In the team chat: /t@<bot> UL-123, /who@<bot>, /week@<bot>… — /help@<bot> for all, or pick one from the / menu."
- **Without one.** "In the team chat, pick a command from the bot's / menu: /t UL-123, /who, /week… — /help for all."
- **New file, no API change.** `commandHint` lives in its own module, because react-refresh's ESLint rule allows only components to be exported from the component file. It adds no API change.
- **Docs.** `CLAUDE.md` and `CHANGELOG.md` quote the new copy.

## Accepted Issues (no code change)

### IN-02: `/find` also matches ticket bodies and comments

**Reason:** every member can read every ticket, its body and its comments in the tracker (tickets have no visibility rule). The team chat is the team's own chat, so `/find` reveals nothing a member could not open anyway. ADR 0028 already records that binding the chat to a group with outsiders would show team data to them. D-11 locks `search_service.search_ticket_ids`.

### IN-04: Answers to the team chat are not spaced against the team report's posting, and 429s are ignored

**Reason:**
- **Replies are best effort.** ADR 0023 makes the bot's replies best effort, with their outcome ignored.
- **A rare overlap.** The overlap needs a lead posting the Friday report in the same tick as a question. Telegram's per-group allowance (about 20 a minute) leaves room for one extra message.
- **No harm to the report.** A 429 on a reply loses only that reply; the report's parts have their own backoff and retry in the sender.

### IN-09: `render_cards` drops whole tickets silently when they exceed the budget

**Reason:**
- **Unreachable by default.** At the default `TELEGRAM_TEXT_BUDGET` of 4000 UTF-16 units, three cards with the maximum 200-character titles fit.
- **Only with a non-default budget.** The drop needs the budget lowered to near its 500 minimum, and the production env leaves the key unset.

---

_Fixed: 2026-11-14T08:46:58Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
