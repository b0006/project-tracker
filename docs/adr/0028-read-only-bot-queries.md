---
id: 0028
title: Read-only bot queries in the team chat
status: accepted
date: 2026-11-14
deciders: Andrew (lead), Claude
---

## Context
- Most of the team lives in Telegram. The lead asked whether the bot could answer "what is UL-123, who is on it, what status, can I start it?" in the team chat, then asked for the rest of the set: who does what, the week, what is stuck, the daily, meetings, the roadmap.
- The bot already exists ([ADR 0023](0023-telegram-notifications.md)): the one worker ([ADR 0016](0016-worker-container-and-migrate-one-shot.md)) long-polls `getUpdates`, applies a batch and its offset in one transaction, and sends best-effort replies after the commit. Group privacy mode is on. In a group only the bind command is acted on; every other group text is dropped unread (Phase 6, D-18).
- Every answer the team wants is already computed by a read model: the Team page (`team_query_service`), the Cycles page, the dependency read model, the Daily, Roadmap and ТЗ pages, ticket search and the meetings read.
- With privacy mode on, Telegram delivers `/cmd@this_bot` to a group reliably, and a bare `/cmd` only when this bot was the last one to post. Plain `@bot text` mentions are not on the documented list.

## Options considered
1. **Inline mode** (`@bot UL-123` in any chat): inline queries come from any chat, also chats without the bot, carry no chat id, and the chosen result is posted as the user's own message wherever they like. The tracker could not keep its cards inside the team. Rejected.
2. **Mention triggers** (`@bot UL-123` with no slash): not on Telegram's documented privacy-mode list. Deferred until a dev-bot probe shows they arrive.
3. **Replies to the bot's cards as follow-up questions:** they do arrive under privacy mode, but they need a conversation model. Deferred.
4. **Answer inside the poll's transaction:** it would hold `BEGIN IMMEDIATE` across a dozen read models and turn one slow query into a lost bind or offset. Rejected.
5. **One session per query** vs **one session per batch:** each session takes `BEGIN IMMEDIATE`, and several read models call `ensure_current`, whose lazy week close must commit. One short session per batch, with a savepoint per query, chosen.
6. **Drop a quick second question** vs **space it:** dropping loses a follow-up asked two seconds later. A small per-chat queue that spaces answers, with drops only over the per-minute limits, chosen.

## Decision
- **Commands (D-01):** 15 slash commands, with or without `@<bot>`: `/t`, `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase`, `/roadmap`, `/tz`, `/find`, `/help` (`core/bot_commands.py`, the one parser; ASCII only; `/t` refs only through `parse_ticket_ref`, at most 3). A command addressed to another bot is ignored. Privacy mode stays on. Inline mode and mention triggers are not used; ordinary replies to the bot stay dropped.
- **Who may ask (D-02):** in the bound team chat (`team_chat_id`, binding not broken) any human sender: not a bot and no `sender_chat` (no anonymous admin, no channel post). A question in another topic of the bound forum is answered in that topic. In a private chat only a linked, active, non-system user; an unlinked private chat keeps the old help text. Every other group, supergroup or channel gets no answer and no log line, and no answer ever says why the bot is silent.
- **Where they run (D-06, D-22):** `telegram_service.apply_updates` stays the one transaction for binds and the offset; it only records frozen `QueryIntent`s (chat, thread, the message to reply to, the asker, the command and its arguments). After its commit `worker/telegram_queries.compute` opens one short session per batch: `cycle_service.ensure_current` first, then per question a savepoint that checks the gate again (`still_allowed`) and one that builds the answer (`telegram_query_service.answer`, over the existing read models only), then commits and closes. The sends follow with no session open ([flow 31](../ARCHITECTURE.md#31-telegram-bot-queries-command-gate-answer)).
- **Pacing and limits (D-07, D-18), in the worker's memory:** each chat has a queue; the team chat gets at most one answer per 3 s, a private chat one per 1 s, every chat at most one per tick, and at most 5 answers go out per tick. Admissions per sliding minute: the team chat 15, one asker (any chat) 6, one private chat 10. A queue holds 5 per chat and 20 in all, and a question waits at most 60 s. Anything over a limit or a bound is dropped silently and counted; one INFO line `telegram: queries dropped by rate limit (N)` at most once a minute carries the count only. A restart resets all of it.
- **No pings, no markup (D-09, D-24):** answers are plain text, no parse mode, link previews off, each a reply to the asking message (`allow_sending_without_reply`), within `TELEGRAM_TEXT_BUDGET`. Every people-written string goes through `telegram_cards.safe`: `@` becomes the full-width `＠`, a `/` that starts a word becomes `／`, control and bidi characters are dropped. People are shown by display name, never by a Telegram handle; no chat ids, emails, handles or tokens.
- **Meetings (D-23):** in the team chat `/meetings` reads `meeting_service.team_upcoming`, which filters `audience = team` itself and returns a view with no call link, doc or notes path, RSVP or id; `visible_clause(SYSTEM)` is never used for the group. In a private chat the asker's own visibility applies, still without a call link.
- **Nothing lead-only** reaches the bot: no team report, report statuses of others, lead-only docs or selected-audience meetings in the group. `/me` in the group leaves out mentions and the report status.
- **Failures (D-14, D-19):** a failing query is rolled back alone, logged `telegram: query <command> failed: <Class>` and answered with one generic line, "Something went wrong. Try again later." A failure of the batch's session answers nothing (its questions are counted in the drop line). The poll's bind, `/stop` and help replies go out before the answers' session opens, each with its own 3 s budget, and the session checks the time before each question; a question the tick has no time for goes back to its chat's queue (code review WR-01, IN-05). Neither ever touches the bind, the offset, the fan-out, the sender or the heartbeat. No log line ever carries a question's text, its arguments, a chat id or a name.
- **The menu (D-12):** after every successful `getMe` (at start and daily) the worker publishes the English menu with `setMyCommands`: the default scope (the 15 commands plus `stop`) and `all_group_chats` (the 15 commands). A failure is logged by code and retried at the next refresh.
- **This amends ADR 0023 D-18** (Phase 6): group text other than the bind commands is still dropped unread, except query commands addressed to the bot in the bound team chat; linked private chats also get answers. ADR 0023 itself is unchanged apart from an "Amended by" line.

## Consequences
**Easier:**
- A teammate gets a ticket card, the week or the team's state in Telegram in a few seconds, with the same numbers the Team, Cycles and ticket pages show.
- No migration, no REST or OpenAPI change, no MCP change (still 37 of 37). The queries read only the existing read models; `test_layering.py` locks out every writer.

**Harder:**
- Answers are at most once: a question leaves the queue when it is taken, so a crash after the poll's commit loses it rather than answering twice.
- The limits and the queue live in memory and reset with a restart, which is acceptable with exactly one worker.
- Anyone in the bound team chat reads team-wide data that the Team page already shows to every member; binding the chat to a group with outsiders would show it to them.
- With privacy mode on, a bare command in the group arrives only when the bot posted last, so the help text teaches the `/cmd@bot` form.

## Follow-ups
- The D-24 entity probe runs once on a dev bot, never the production bot (`deploy/README.md` "Telegram"): `safe("ask @ivan to run /stop")` must come back with no `mention` and no `bot_command` entity while the raw text has both. Its result and the dev-bot walk-through (Plan 10-07) are recorded here.
  - **Result (2026-11-26):** by the lead's choice the probe ran once on the production bot after the deploy (release 20261125-221208-00078b24), sending two plain-text messages to the lead's own private chat from inside the worker container, with no `getUpdates` (so the running poller was untouched): `safe -> []`, `raw -> ['bot_command', 'mention']`. The neutraliser holds; no fallback is needed.
- Deferred: replying to a card for follow-ups, `@bot UL-123` without a slash (after a probe), write actions from Telegram (take, daily post, RSVP), inline mode.
