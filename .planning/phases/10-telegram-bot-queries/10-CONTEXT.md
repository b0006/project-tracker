# Phase 10: Telegram Bot Queries - Context

**Gathered:** 2026-11-13 (research and proposal approved by the lead: "Да, весь набор"; then three answers: anyone in the team chat may ask, answers in English, `/daily` shows who posted plus blocker lines). The remaining points take the recommended option.
**Status:** Ready for planning
**Plans against:** branch `feat/telegram-queries` from `main` at 9b2a0202 (migration head `0022_ticket_links`, none expected; ADR next 0028; MCP at its 37-tool cap, untouched)

## Why

Most of the team lives in Telegram. The lead asked: "can the bot give a short summary of a ticket on request in the team chat: what it is, who is on it, the status, whether it is ready". After the proposal the lead asked for more ("who does what, active tickets, etc.") and approved the whole set. Nobody should have to open the tracker to answer "what is UL-123 and can I start it?".

## What exists today (research, 2026-11-13)

- **Polling, not a webhook** (ADR 0023): the one worker's Telegram step `poll` calls `getUpdates` (`timeout` 1, `ALLOWED_UPDATES = ["message", "my_chat_member"]`) with no session open, then `telegram_service.apply_updates(db, updates, now=)` applies the batch and the new offset in ONE transaction (each update in its own savepoint), then the worker sends the returned `Reply`s after the commit: at most `MAX_REPLIES_PER_TICK` (5), inside `REPLY_BUDGET_SECONDS` (3 s), best effort, outcome ignored. `apply_updates` keeps at most ONE reply per chat per batch (highest `rank`). `Reply.payload()` is plain text (no `parse_mode`), link previews off, `message_thread_id` for a forum topic. Code: `api/src/worker/telegram.py`, `api/src/services/telegram_service.py`.
- **Private chats:** `/start TOKEN` binds (`users.telegram_chat_id`, one chat one account), `/stop` unlinks, anything else gets the fixed `HELP_TEXT` (never echoes input).
- **Groups:** only `/start|/bindchat[@bot] TOKEN` is acted on (`_on_group_message`); every other group text is dropped unread (D-18 of Phase 6). The team chat lives in `telegram_state` (`team_chat_id`, `team_thread_id`, `team_chat_title`, `team_binding_gen`, `team_last_error` = broken). The bind requires a live `team_chat` token, an active lead issuer, `from.id == lead.telegram_chat_id`, no `sender_chat`.
- **Privacy mode** (official docs, core.telegram.org/bots/features#privacy-mode and the FAQ): with privacy ON a bot in a group receives commands meant for it (`/cmd@this_bot`), replies to its own messages, messages sent via its inline mode, bare general commands only when it was the last bot to post, and all service messages. Plain `@bot text` mentions are NOT in the docs' list (BotFather's /setprivacy wording suggests they are) — unverified, so the phase does NOT rely on mentions. `record_bot_identity` already warns when privacy is off.
- **Inline mode** was rejected: inline queries come from any chat (also chats without the bot), carry no chat id, and the chosen result is posted as the user's message into any chat — the tracker could not keep cards inside the team.
- **Read models that already compute every answer** (no new query logic): `team_query_service.team_status` (people: current / in_review / blocked / free / suggested_next / wip / daily / open_prs; stuck with reasons and daily_blocker; cycle_progress; the review queue `wip`; `prs_waiting_review`; the daily posted/expected), `team_query_service.my_work(db, actor=, now=)`, `cycle_service.ticket_cycle_info` / `cycle_detail` / the unassigned list, `dependency_service.ticket_block` / `row_summaries` / `phase_graph`, `github_service.pr_summaries`, `roadmap_service` (roadmap, phase detail), `tz_service.overview`, `meeting_service` (occurrences with `visible_clause`), `search_service.search_ticket_ids`. Ticket size is the `size:XS|S|M|L|XL` label (rule in `ui/src/shared/lib/tickets/difficulty.ts`). Tickets have no visibility rule (every member sees every ticket); docs and meetings do.
- `integrations/telegram_format.py` already has `u16`, `cut_words`, budget-aware cutting; `TELEGRAM_TEXT_BUDGET` = 4000 UTF-16 units.

## Phase Boundary

**In scope:** a pure command parser; a query handler module (read-only) and pure renderers for 15 commands; the access gate; per-chat / per-user rate limits; worker changes to answer queries (reply to the asking message, in its topic, more than one answer per chat per batch where limits allow); `setMyCommands` for the menu; tests; ADR 0028; docs; a one-line hint in Settings → Telegram.
**Out of scope:** any write from Telegram (take, status, daily post, RSVP); inline mode; mention-only triggers (`@bot UL-1` without a slash) unless a later probe proves they arrive; disabling privacy mode; webhooks; a migration; MCP changes; REST contract changes (the Settings hint is static copy); per-person counts or rankings; anything lead-only (team report, report statuses, lead-only docs, lead-only or selected-audience meetings in the group); notifications.

## Implementation Decisions

- **D-01: Interface (LOCKED, the lead approved).** Slash commands, with or without `@<bot>` (a command addressed to another bot is ignored): `/t`, `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase`, `/roadmap`, `/tz`, `/find`, `/help`. Group privacy mode stays ON. Inline mode is not used. Replying to one of the bot's own cards is NOT a feature in this phase (deferred), so ordinary replies to the bot stay dropped.
- **D-02: Who may ask (LOCKED, the lead: "anyone in the chat").** In the bound team chat any human sender gets an answer: not a bot (`from.is_bot`), no `sender_chat` (anonymous admin, channel post). The chat must be the bound `team_chat_id`, the binding not broken (`team_last_error` null); a message in another topic of the bound forum is answered in that topic (the answer goes where the question was). In a private chat only a linked (`users.telegram_chat_id == chat.id`), active, non-system user gets answers; an unlinked private chat keeps today's `HELP_TEXT`. Any other group, supergroup or channel: silent, with no log line. No reply ever says why the bot is silent (no oracle).
- **D-03: Language (LOCKED, the lead: English).** All bot copy is English, like the existing bot texts and the UI; statuses stay as stored (`IN_PROGRESS`). The command menu descriptions are English.
- **D-04: `/daily` (LOCKED, the lead).** Today's day in `TEAM_TZ`: "posted X of Y", the names who have not posted yet, and each Blocker section as one cut line (`Name: …`, at most ~120 characters, ticket keys kept). Progress and Help texts are not shown; the link goes to `/daily`.
- **D-05: Read-only.** No tracker write of any kind, no `log_event`, no `notify_user`, no `ensure_current` side effects relied upon (if a read model calls `ensure_current`, the planner must make sure the query runs in a transaction that commits, or pick a read path that does not close cycles — the worker already runs `ensure_current` every tick). Only `telegram_state.update_offset` / `last_update_at` move, as today.
- **D-06: Where the queries run.** `apply_updates` stays the one transaction for binds and the offset, and must stay short: it only parses and records "query intents" (chat id, thread id, message id to reply to, the resolved asking user id or null, the command and its arguments). After that commit the worker computes the answers in their own short session (read only; no network call inside it), closes it, then sends. The planner may refine the exact split (e.g. compute inside a separate transaction per batch) but never holds the poll transaction across the queries and never opens a session across a send.
- **D-07: Rate limits (in the one worker's memory; a restart resets them — acceptable, one worker).** Team chat: at most 1 answer per 3 s and 15 per minute (Telegram allows about 20 messages a minute in a group). Per asking user (any chat): 6 per minute. Per private chat: 10 per minute. Over a limit the query is dropped silently; one INFO line per minute at most says "telegram: queries dropped by rate limit (N)" with a count only. Also the existing per-tick caps still bound the step: raise `MAX_REPLIES_PER_TICK` only as far as `REPLY_BUDGET_SECONDS` and the step deadline allow (planner computes; the poll's replies, binds first, then queries).
- **D-08: Answers in the chat.** Each answer replies to the asking message (`reply_parameters {message_id, allow_sending_without_reply: true}`) in the same `message_thread_id`. Plain text, no `parse_mode`, link previews off. One message per query, within `TELEGRAM_TEXT_BUDGET` UTF-16 units; lists are capped (≈15 rows, planner decides per command) with "…and N more → <link>". Links use `PUBLIC_UI_URL` (the same base the DM lines use).
- **D-09: No pings, no injected markup.** People-written text (ticket titles, phase titles, daily blockers, meeting titles, ТЗ texts) is shown as plain text, but every `@` that could form a username mention is neutralised (e.g. `@` followed by a word joiner U+2060, or the full-width `＠`; planner picks one and tests it), so a title like "ask @ivan" never pings anyone. People are shown by display name, never by Telegram @handle. Text is cut by `telegram_format` helpers (never mid-surrogate). No ids beyond ticket keys and phase numbers; no chat ids, emails, Telegram handles or tokens.
- **D-10: The ticket card `/t <refs>`.** Up to 3 refs per command, parsed only by `core/ticket_keys.parse_ticket_ref` (`UL-123`, `ul-123`, `123`, `#123`); a malformed ref answers a usage line, a missing one "UL-999: not found". Card lines: `UL-123 · <title>`; `<STATUS> · <AREA> · size M` (size only when a `size:*` label exists); `Assignees: Name, Name` or `Unassigned`; `Phase 9 · Week 2026-W46 (carried ×1)` (parts present only when set); readiness: `✓ Ready` / `✗ Waiting for UL-120 (IN_REVIEW), UL-118 (TODO)` / nothing for a closed ticket; `Blocks 2 open tickets` when > 0; `PR: <state> · review <…> · CI <…>` from the `pr` summary when present; the stuck mark when the ticket is stuck (age or daily blocker); the link `https://…/tickets/UL-123`. No body text, no comments.
- **D-11: The other commands** (each from the read model named; planner fixes the exact copy):
  - `/who` — `team_status.people`: per person their current, in-review and blocked ticket keys with short titles, `free` (with the suggested next key). No counts beyond what the Team page shows.
  - `/me` — `my_work` for the asking linked user: this week's tickets and the PRs waiting; in a group the unread mentions and the report status are left out (private shows them). An unlinked sender in the group gets "Link Telegram in Settings to use /me" (this is not an oracle: the team chat is the team's).
  - `/week` — the active cycle: progress `done of total`, then tickets grouped by status (IN_PROGRESS, IN_REVIEW, BLOCKED, TODO), capped.
  - `/free` — unassigned tickets of the current cycle, ready first (readiness from `dependency_service.row_summaries`), each with key, title, size, ready or blocked by. Read-only: no take.
  - `/stuck` — `team_status.stuck` with days and reasons (`age`, `daily blocker`).
  - `/blocked` — the cycle's BLOCKED tickets and the cycle's open tickets that are not ready (blocked_by keys).
  - `/review` — the review queue from `team_status.wip` (count against the review limit, as on the Team page) and `prs_waiting_review`.
  - `/daily` — D-04.
  - `/meetings` — the next occurrences (7 days, ≤10). In the team chat only `audience = team` meetings and no `call_url`; in private the linked user's own visibility through `meeting_service.visible_clause(user)`, still no call link (the bell and the tracker have it). Times in `TEAM_TZ` in the group and the user's effective zone in private, worded with `core/meeting_time`.
  - `/phase <num>` — through `core/phase_nums.normalise_num`: number, title, status, progress (closed of total), ready / blocked counts from `phase_graph`, depends on / blocks phase numbers, link. Unknown: "Phase 99: not found".
  - `/roadmap` — open phases (non-backlog) with status and progress, capped; link.
  - `/tz` — `tz_service.overview(scope="required")`: Covered % and Planned %, uncovered count, link.
  - `/find <text>` — tickets only (`search_service.search_ticket_ids`, ≤10), key, status, title; 2..100 characters of query; never docs.
  - `/help` (and `/start` in a linked private chat stays the bind / help path as today) — the command list. In the team chat `/help@bot` answers; a bare `/help` too if it arrives.
- **D-12: The menu.** The worker calls `setMyCommands` (scope default and `all_group_chats`, English descriptions) once per process after `getMe` succeeds and then daily with it; no session open; a failure is logged by class only and never blocks polling.
- **D-13: Logging and secrets.** Never log message text, query arguments, chat ids or user names; at most `telegram: query <command> failed: <Class>`. The token rules of ADR 0023 stay (`TokenRedactingFilter`, no URL in logs). Only the worker talks to Telegram (`test_layering.py`).
- **D-14: Failure isolation.** A failing query is caught per query, logged by class, and answered with nothing (or one generic "Something went wrong, try again later" — planner decides; never the exception text). It never fails the bind, the offset, the fan-out, the send step or the heartbeat.
- **D-15: ADR 0028** "Read-only bot queries in the team chat" amends ADR 0023 D-18 (group text other than bind commands is still dropped unread, EXCEPT query commands addressed to the bot in the bound team chat) and records D-01, D-02, D-06, D-07, D-09. ADR 0023 gets an "Amended by 0028" line. ARCHITECTURE gets a flow (31) and a rule; CLAUDE.md the Telegram paragraph and key paths; `deploy/README.md` "Telegram" how to use and how to check the menu; CHANGELOG.
- **D-16: UI.** Settings → Telegram card gets one static line listing the main commands ("In the team chat: /t UL-123, /who, /week… — /help for all"). No new route, no API change.
- **D-17: Verification on the real bot.** Any check that sends Telegram messages (the dev bot in a test group, the production bot in the team chat) waits for the lead's yes. Automated tests use the existing fake Telegram transport.

### Claude's Discretion

- Module names (suggested: `core/bot_commands.py` pure parser, `services/telegram_query_service.py` read side, renderers in `integrations/telegram_format.py` or a new pure `integrations/telegram_cards.py`), the exact list caps, copy wording, how query intents are carried from `apply_updates` to the worker.
- Whether `/t` accepts keys separated by commas or spaces (both is fine).

## Canonical refs

- `CLAUDE.md` (Telegram, worker, invariants: only the worker talks to Telegram, no network in a transaction, token never logged, system user excluded by `is_system`)
- `docs/adr/0023-telegram-notifications.md`, `docs/adr/README.md` (next 0028)
- `docs/ARCHITECTURE.md` (flows 20–22 Telegram; add flow 31)
- `api/src/services/telegram_service.py`, `api/src/worker/telegram.py`, `api/src/integrations/telegram_client.py`, `api/src/integrations/telegram_format.py`
- `api/src/tests/test_telegram_*.py`, `api/src/tests/test_layering.py`
- `api/src/services/team_query_service.py`, `dependency_service.py`, `cycle_service.py`, `roadmap_service.py`, `tz_service.py`, `meeting_service.py`, `search_service.py`, `github_service.py`
- `api/src/core/ticket_keys.py`, `api/src/core/phase_nums.py`, `api/src/core/meeting_time.py`
- `ui/src/features/ConnectTelegram/`
- Research notes: `/Users/soadap/Library/Application Support/Claude/side-session-notes/local_c5257522-f64e-46d4-a891-45b5c17951e4/telegram-ticket-card-notes.md`

## Deferred Ideas

- Replying to a bot card to ask follow-ups (the docs say replies to the bot arrive under privacy mode).
- `@bot UL-123` without a slash, after a dev-bot probe confirms mentions arrive.
- Write actions from Telegram (take a ticket, post a daily, RSVP).
- Inline mode.

## Decisions after research (2026-11-13, recommended options; the lead delegated the rest)

- **D-18: Spacing, not dropping.** A second question that arrives within the same chat's spacing window waits in a small in-memory per-chat queue (bounded, e.g. 5) and goes out on a later tick; only questions over the D-07 per-minute limits, or over the queue bound, are dropped silently.
- **D-19: A failing query answers one generic line** ("Something went wrong. Try again later."), never the exception text; the failure is logged by command and class only (D-13, D-14).
- **D-20: Linked private chats.** `/help` and any unknown text get the new command list (which still says "Send /stop to disconnect"); an unlinked private chat keeps today's `HELP_TEXT`. The `private_chat` expectations in `test_telegram_team.py` change accordingly.
- **D-21: `/find` link.** Link to the tracker's ticket list search if the UI has a query route (the planner checks, e.g. a `q` URL parameter on the Backlog / Active list); otherwise each result line carries its ticket link and there is no "search" link.
- **D-22: The answers' session.** Every DB session takes BEGIN IMMEDIATE (`core/db.py`), and several read models call `ensure_current`; so the answers are computed in ONE short session per batch in a worker module: `ensure_current` first, then each query in its own savepoint, then commit (services never commit, `test_layering.py`), then the sends with no session open. Telegram network calls never happen inside it.
- **D-23: Meetings for the team chat** come from a new small team-audience-only read in `meeting_service` (no call link in its view), with a case in `test_meetings_visibility.py`; `visible_clause(SYSTEM)` is never used for the group.
- **D-24: Neutralising pings.** People-written text replaces `@` with the full-width `＠` and a leading `/` of a word with `／` (research A1); the dev-bot check (D-17, with the lead's yes) confirms via the `entities` Telegram returns.

## Plan check (2026-11-14)
0 blockers, 2 warnings, 1 info. Research open questions marked RESOLVED (D-18..D-21). The 10-01 scope warning (12 files, a tracer across parser, cards, service, worker and tests) is accepted: the tracer needs every layer to prove the slice end to end, and splitting it would leave wave 1 without a working `/t`. The verifier spot-checks D-04, D-10, D-15, D-16 and D-21 (each covered by exactly one plan).
