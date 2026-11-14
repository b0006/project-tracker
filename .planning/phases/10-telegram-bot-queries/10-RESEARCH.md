# Phase 10: Telegram Bot Queries - Research

**Researched:** 2026-11-13
**Domain:** Telegram Bot API long polling (read-only command answers) on top of the existing worker, read models and SQLite transaction rules
**Confidence:** HIGH for the codebase seams and read models (every one read this session); MEDIUM for Telegram delivery behaviour (official docs); LOW for mention suppression (no source; needs the dev-bot probe)

## Summary

Everything this phase answers already exists as a read model. Nothing new needs to be queried in a new way. The work is plumbing plus pure rendering:
1. A pure command parser.
2. "Query intents" leave `telegram_service.apply_updates`, the one bind-and-offset transaction, as plain data.
3. A worker-only in-memory gate for rate limits and per-chat pacing.
4. One short read session after the poll commit computes the answers, calls `ensure_current` once and commits, so a lazy cycle close is never rolled back.
5. The answers go out after that session closes, inside the existing reply budget, as plain-text replies to the asking message in its forum topic.

No migration, no new package, no REST or MCP change.

Three findings change the plan:
- **Every session takes the write lock.** Every session in this codebase starts with `BEGIN IMMEDIATE` (`core/db.py:58-61`), so a "read-only" session still holds SQLite's write lock. That is not just acceptable here, it is required: `team_status`, `my_work`, `cycle_unassigned` and `cycle_detail` call `cycle_service.ensure_current`, which can close a week and write. Under a deferred BEGIN, the read-then-write upgrade fails at once. The query session must therefore be short (one batch, no network) and must commit.
- **Team-chat meetings need a new filter.** The team chat has no actor. `meeting_service.visible_clause(SYSTEM)` returns every meeting (`_sees_all`), so it cannot serve the group. A small, dedicated team-audience read in `meeting_service` is needed (plus a case in `test_meetings_visibility.py`).
- **Existing tests pin some current behaviour:**
  - `MAX_REPLIES_PER_TICK == 5` is asserted literally.
  - A linked private chat that sends free text right after a bind must still get exactly one message in that tick.
  - The lead's linked private chat sending a group bind command gets `HELP_TEXT`.

  So the answer path should sit beside the existing `Reply` path (its own cap and per-chat pacing), not replace it.

There are also two Telegram facts to design around:
- **Delivery under privacy mode.** With privacy mode on, a group bot is guaranteed only `/cmd@this_bot`. Bare `/cmd` arrives only "if the bot was the last bot to send a message to the group" [CITED: core.telegram.org/bots/features]. The parser must accept both forms, and the docs and the help text must teach `/t@bot`.
- **Pings.** The server auto-generates `mention` entities for `@usernames` in plain text [CITED: core.telegram.org/api/entities]. People-written text must be neutralised before it is sent. No source says which neutraliser Telegram ignores, so the choice must be confirmed with a dev-bot probe that reads the `entities` of the sent message (D-17: needs the lead's yes).

**Primary recommendation:** Add `core/bot_commands.py` (pure parser), `integrations/telegram_cards.py` (pure renderers plus the `@`/command neutraliser), `services/telegram_query_service.py` (read side, one batch per session, savepoint per query) and `worker/telegram_queries.py` (rate limits, pacing queue, send). `apply_updates` returns `ApplyResult(replies, intents)`. Build tracer-first: `/t` in the bound team chat end-to-end, then the other 14 commands, then the limits and the menu, then the docs.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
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

### Deferred Ideas (OUT OF SCOPE)
- Replying to a bot card to ask follow-ups (the docs say replies to the bot arrive under privacy mode).
- `@bot UL-123` without a slash, after a dev-bot probe confirms mentions arrive.
- Write actions from Telegram (take a ticket, post a daily, RSVP).
- Inline mode.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| BOTQ-01 | Poll recognises the 15 query commands with or without `@<bot>`, another bot's ignored, by a pure parser; refs via `parse_ticket_ref`; privacy mode stays on | Parser design (Pattern 2); the existing `_GROUP_BIND_RE` / bot-name casefold rule at `telegram_service.py:97, 801-805` to copy; the privacy-mode delivery rule [CITED]; `/t` is a valid command name [CITED] |
| BOTQ-02 | Access gate: the bound, unbroken team chat (topic plus reply) and linked active non-system private chats; silent elsewhere; unlinked private keeps the help text; no oracle | Gate placement in `_on_message` / `_on_group_message` (Pattern 1); private chat id == user id (`telegram_service.py:634-636`); the `team_last_error` and `team_thread_id` rules; a re-check in the query session (Pitfall 6) |
| BOTQ-03 | Ticket card | Data sources: `Ticket` (selectin assignees), `cycle_service.ticket_cycle_info`, `dependency_service.ticket_block`, `github_service.pr_summaries`, `roadmap_service.phase_index`, stuck from `team_query_service.team_status` (memoised per batch); the size rule mirrored from `difficulty.ts` |
| BOTQ-04 | Team and plan answers from the existing read models | Command → service table (below) with signatures, actor and `ensure_current` notes; the new `meeting_service` team-audience read |
| BOTQ-05 | Read-only, isolated, rate limits, caps, `setMyCommands` | Session design (Pattern 1); savepoint per query; limiter and pacing queue (Pattern 4); budget math (Pitfall 3); `setMyCommands` tied to `_refresh_bot_identity` |
| BOTQ-06 | ADR 0028, ARCHITECTURE flow 31 and rule 36, CLAUDE.md, deploy/README, Settings hint, CHANGELOG; suites green | Doc-bundle trap: a new ADR needs a `docAnchor.cases.json` case (`test_doc_outline.py:61-67`); the next flow is 31 and the next rule 36 (`docs/ARCHITECTURE.md:341, 421`) |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Directives that bind this phase (from `./CLAUDE.md` and `./.claude/CLAUDE.md`):
- **Only the worker talks to Telegram.** Only `src/worker/` imports `integrations/telegram_client.py` (`test_layering.py`, also transitively for `src.main`, `src.mcp_server.server` and `src.cli`). Long polling only, exactly one poller.
- **No network call inside a transaction**, and never a session open across a send.
- **Adapters commit, services only flush.** `test_layering.py::test_services_never_end_the_transaction` scans every file in `src/services/` for `.commit()` and `.rollback()`. The worker is the adapter, so the commit lives in `worker/`.
- **Telegram code never writes notifications.** `log_event` and `notify_user` import nothing Telegram. The query path must call neither.
- **The bot token is never logged.** Log a class name and a code only. `TokenRedactingFilter` is the backstop, not the defence.
- **Chat ids are never returned or logged.** Never log message text (D-13).
- **The system user is excluded by `is_system`, never by username.** That covers the linked-user lookup and every roster.
- **Meeting reads go through `meeting_service.visible_clause(actor)` or its attendee rule.** A new meeting read path gets a case in `api/src/tests/test_meetings_visibility.py`.
- **Every docs read goes through `docs_service.visible_clause`.** This phase reads no docs: `/find` is tickets only, and spec progress is not used.
- **Every ticket change goes through `ticket_service` / `log_event`.** This phase changes no ticket. The only indirect writer is `ensure_current` (SYSTEM carry-over), and only inside a committed session.
- **SQLite transactions are `BEGIN IMMEDIATE` and short.**
- **No secrets in the repo or the docs.** No `.env` values.
- **iCloud symlinks** (`api/.venv`, `ui/node_modules`): never touch them.
- **FSD import direction in `ui/src`** for the one Settings hint line. It stays inside `features/ConnectTelegram/`.
- **Supply chain:** no new dependency is needed. Any tool release must be at least about 14 days old, with exact pins.
- **Docs bundle:** `docs/ARCHITECTURE.md`, `docs/adr/` and `_docs/MCP-SETUP.md` are in-app pages. Every bundled file needs a `docAnchor.cases.json` case, and every link in them must resolve (`test_doc_outline.py`).
- **Workflow:** a solo repo, commit to `main`, deploy only when asked. This phase plans against the branch `feat/telegram-queries` (CONTEXT). Before a deploy run `npx tsc -b`, `npx eslint .` and `npx vitest run` in `ui/`, plus the api suite.
- **Error codes are a contract.** This phase adds none and changes no REST or MCP surface, so no OpenAPI export or codegen is needed.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Long poll, `setMyCommands`, sending answers | Worker (`worker/telegram.py`, new `worker/telegram_queries.py`) | — | Only the worker may import the Bot API client; no session open during network calls |
| Command parsing | Pure core (`core/bot_commands.py`) | — | Testable with no DB or network; mirrors `core/ticket_keys` / `core/phase_nums` style |
| Access gate and intent recording | Service (`telegram_service.apply_updates`, in the poll transaction) | Worker re-check in the query session | The gate needs `telegram_state` and `users` rows; the transaction is the existing one |
| Rate limits and pacing | Worker process memory | — | D-07: in memory, reset by a restart; the API never sees it |
| Answer data | Existing read services (`team_query_service`, `cycle_service`, `dependency_service`, `github_service`, `roadmap_service`, `tz_service`, `meeting_service`, `daily_service`, `search_service`) | New `services/telegram_query_service.py` (orchestration, no network) | The business logic lives once in services (project constraint) |
| Text rendering, budgets, neutraliser | Pure integration module (`integrations/telegram_cards.py`) | `integrations/telegram_format.py` helpers (`u16`, `cut_words`) | The same purity rule as `telegram_format` (`test_layering.py:182-191`) |
| Team-audience meeting read | `meeting_service` (new small function) | `test_meetings_visibility.py` case | The visibility rule lives only in `meeting_service` |
| Settings hint | UI `features/ConnectTelegram` | — | Static copy, no API change |

## Standard Stack

### Core (all already in the repo; nothing to install)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| httpx (through `TelegramClient`) | locked in `api/uv.lock` | Bot API calls `getUpdates`, `sendMessage` and now `setMyCommands` | The existing client: a call never raises, its outcomes are classified, the token is redacted |
| SQLAlchemy 2 async + aiosqlite | locked | The query session | Existing engine with `BEGIN IMMEDIATE` |
| Python stdlib `re`, `dataclasses`, `collections.deque`, `time.monotonic` | 3.12+ | Parser, intents, sliding-window limiter | No dependency needed |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest + pytest-asyncio, `httpx.MockTransport` (`tests/telegram_helpers.FakeBotApi`) | locked | Every test | No test reaches Telegram |
| time_machine (`tests/test_reports._travel`) | locked | Pin `now` for ticks | Already used by `test_telegram_poll.py` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| A text regex parser | `message.entities` `bot_command` | Entities are not modelled in `TgMessage`, and a command not at offset 0 should not trigger anyway. The regex matches the existing `_START_RE` / `_GROUP_BIND_RE` style. Use the regex. |
| A per-query session | One session per batch with a savepoint per query | Fewer lock acquisitions and one `ensure_current`. A per-query session gives more isolation but costs more `BEGIN IMMEDIATE` waits. Use one batch session with a savepoint per query. |
| `python-telegram-bot` / `aiogram` | — | Rejected: the hand-made client is the ADR 0023 decision, and a framework would bring its own poller and logging of URLs |

**Installation:** none.

## Package Legitimacy Audit

No external package is added or upgraded in this phase. Every capability uses the stdlib or dependencies already locked in `api/uv.lock` / `ui/package-lock.json`.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | — |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Existing Code: Exact Flow (file:line evidence)

### The poll today (`api/src/worker/telegram.py`)
- Constants [VERIFIED: api/src/worker/telegram.py:63-71]: `POLL_TIMEOUT = 1`, `BOT_REFRESH = timedelta(days=1)`, `MAX_REPLIES_PER_TICK = 5`, `REPLY_BUDGET_SECONDS = 3.0`, `ALLOWED_UPDATES = ["message", "my_chat_member"]`.
- `_poll` [VERIFIED: api/src/worker/telegram.py:163-209]:
  - `deleteWebhook` until ok once per process.
  - `if _getme_due(): await _refresh_bot_identity(...)`.
  - The offset is read in a session that commits and closes (lines 181-183): `async with session_factory() as db: offset = await telegram_service.poll_offset(db, now=now); await db.commit()`. This is the precedent for a short read session in the worker.
  - `getUpdates` with no session open.
  - Then lines 199-201: `async with session_factory() as db: replies = await telegram_service.apply_updates(db, got.result, now=now); await db.commit()`.
  - Then lines 204-209: `reply_deadline = min(deadline, _clock() + REPLY_BUDGET_SECONDS)` and `for reply in replies[:MAX_REPLIES_PER_TICK]: ... if await _call_until(client, reply_deadline, "sendMessage", reply.payload()) is None: break`.
- `_refresh_bot_identity` [VERIFIED: api/src/worker/telegram.py:138-160]: `getMe` with no session, then its own session records the identity and commits, then `_getme_at = _clock()`. That is the hook for `setMyCommands` (D-12): call it after a successful `getMe` and once the session is closed.
- `telegram_step` [VERIFIED: api/src/worker/telegram.py:212-240]: `deadline = _clock() + settings.TELEGRAM_STEP_DEADLINE_SECONDS`; the sub-steps run in the order poll, fanout, send.
- The tick order [VERIFIED: api/src/worker/loop.py:80-100]: `inbox`, `outbox`, `telegram`, `cycle` (`_ensure_cycle`), `jobs`. **The Telegram step runs before the worker's own `ensure_current`**, so on the Monday 00:00 tick a query can be the first reader that closes the week.

### `apply_updates` (`api/src/services/telegram_service.py`)
- Signature [VERIFIED: telegram_service.py:874]: `async def apply_updates(db: AsyncSession, updates: list[Any], *, now: datetime) -> list[Reply]:`
- Per update [VERIFIED: telegram_service.py:892-916]: the `update_id` is collected first (so the offset moves even for an unparsable update); `TgUpdate.model_validate`; `async with db.begin_nested(): reply = await _apply_one(...)`; an exception is logged as `"telegram: update %s skipped: %s"` with `parsed.update_id` and `type(exc).__name__`; one reply per chat, with `held.rank > reply.rank` keeping the higher one.
- Offset [VERIFIED: telegram_service.py:917-922]: `row.update_offset = max(ids) + 1`, `row.last_update_at = newest or now`, then `return sorted(replies.values(), key=lambda r: -r.rank)`.
- Ranks [VERIFIED: telegram_service.py:603-605]: `RANK_HELP = 0`, `RANK_EXPIRED = 1`, `RANK_CONFIRM = 2`.
- `Reply` [VERIFIED: telegram_service.py:608-625]: fields `chat_id: int`, `text: str`, `thread_id: int | None = None`, `rank: int = RANK_HELP`. `payload()` builds `{"chat_id", "text", "link_preview_options": {"is_disabled": True}}` plus `"message_thread_id"` when `thread_id` is set. There is no `reply_parameters` today.
- `TgMessage` [VERIFIED: telegram_service.py:572-581] has `chat`, `from_` (alias `from`), `sender_chat`, `date`, `text`, `message_thread_id`, `is_topic_message`, `migrate_to_chat_id`. **It has no `message_id` field**, so the plan must add `message_id: StrictInt | None = None` (the model is `extra="ignore"`, line 557). `TgUser` [VERIFIED: :560-563] has `id`, `is_bot`, `username`.
- Group handling [VERIFIED: telegram_service.py:787-806]: migrate first; `if msg.from_ is None or msg.text is None: return None`; `_GROUP_BIND_RE.match(msg.text.strip())`; the addressed-to bot is compared with `addressed_to.casefold() != bot_username.casefold()`; everything else returns `None` (D-18 of Phase 6, which ADR 0028 amends).
- `_GROUP_BIND_RE` [VERIFIED: telegram_service.py:97]: `re.compile(r"^/(start|bindchat)(?:@(\w+))?\s+([A-Za-z0-9_-]{1,64})\s*$")`. `_GROUP_TYPES = frozenset({"group", "supergroup"})` (line 98).
- Private handling [VERIFIED: telegram_service.py:809-828]: channel → `None`; private needs `from_` and `text`; `_PRIVATE_COMMANDS` (`/start`, `/stop`); otherwise `return Reply(msg.chat.id, HELP_TEXT)`.
- **A private chat id equals the user's Telegram id** [VERIFIED: telegram_service.py:634-636]: `if msg.chat.type != "private" or chat_id != sender.id or sender.is_bot: return expired`. So the group sender's linked account (for `/me`) is `User.telegram_chat_id == msg.from_.id`.
- The bind stores `row.team_thread_id = msg.message_thread_id if msg.is_topic_message else None` [VERIFIED: telegram_service.py:761-762] ("Only a forum topic is a thread to post into; a reply thread is not"). Answers must use the same rule for the asking message.
- A broken binding: `BOT_REMOVED = "bot_removed"` [VERIFIED: telegram_service.py:102] is set in `team_last_error` on `left`/`kicked` (lines 840-849). The outbox sets `http_403` / `chat_not_found` (CLAUDE.md).

### Transactions (`api/src/core/db.py`)
- [VERIFIED: api/src/core/db.py:58-61] `@event.listens_for(eng.sync_engine, "begin") def _begin_immediate(conn): conn.exec_driver_sql("BEGIN IMMEDIATE")`. Every session's transaction takes the write lock, reads included. The docstring (lines 3-8) explains why a deferred BEGIN would fail on the read-then-write upgrade.
- **Answer to the key question "can a read-only session avoid BEGIN IMMEDIATE?":** Not without a second engine or a per-connection override, and that would be wrong here. Several read models call `ensure_current`, which may write (`cycle_service.ensure_current` → `_close` → carry-over through `ticket_service`) [VERIFIED: api/src/services/cycle_service.py:303-324]. A deferred transaction upgrading to a write fails at once with "database is locked". Keep `BEGIN IMMEDIATE` and keep the session short. At 9 users `team_status` is "a handful of grouped queries" (`team_query_service.py` docstring, line 4). The other worker reads (`poll_offset`, the fan-out) follow the same open-commit-close pattern.
- Tests run on `sqlite+aiosqlite:///file::memory:?cache=shared&uri=true` [VERIFIED: api/src/tests/conftest.py:22] with one shared connection. Never nest the query session inside the apply session.

### Read models: command → service (signatures read this session)

| Command | Service call(s) | Actor | Calls `ensure_current`? | Cost |
|---------|-----------------|-------|------------------------|------|
| `/t` | `select(Ticket).where(Ticket.id.in_(ids))` (assignees are `lazy="selectin"`, `models/ticket.py:51-54`); `cycle_service.ticket_cycle_info(db, tickets)` (:614); `dependency_service.ticket_block(db, ticket_id)` (:123); `github_service.pr_summaries(db, ids)` (:1787); `roadmap_service.phase_index(db)` (:155); stuck from the memoised `team_status` | none | via `team_status` | ~6 statements per ticket plus one `team_status` per batch |
| `/who` | `team_query_service.team_status(db, *, now)` (:515) → `people: list[PersonRow]` (`user`, `current`, `in_review`, `blocked`, `free`, `suggested_next`) | none | **yes** (:524) | ~12-15 grouped statements |
| `/me` | `team_query_service.my_work(db, *, actor: User, now)` (:692) → `this_week`, `waiting_on_you`, `report`, `reviews`, `cycle_progress` | **the linked User** | **yes** (:699) | ~10 |
| `/week` | `cycle_service.cycle_detail(db, "current", now)` (:426) → `view`, `tickets`, `counts`; progress from `team_status.cycle_progress` or `team_query_service.cycle_progress(db, active)` (:432) | none | **yes** (through `resolve_cycle`, :340) | ~4 |
| `/free` | `cycle_service.cycle_unassigned(db, "current", now)` (:692) → `(Cycle, list[Ticket])`; `dependency_service.row_summaries(db, ids)` (:80) | none | **yes** | ~4 |
| `/stuck` | `team_status.stuck: list[StuckRow]` (`key`, `title`, `status`, `stuck_days`, `assignees`, `reasons`, `daily_blocker`) | none | yes | shared |
| `/blocked` | `cycle_detail("current").tickets` filtered `status == "BLOCKED"` plus `row_summaries` for open not-ready tickets (`ready`, `blocked_by`) | none | yes | ~4 |
| `/review` | `team_status.wip.review` (`ReviewWip` `count`, `limit`, `full`, `over`, `core/wip.py:53-57`) and `team_status.prs_waiting_review: list[TeamPrRow]` | none | yes | shared |
| `/daily` | `daily_service.day_view(db, *, day=None, now)` (:597) → `DayView` (`day`, `posted`, `expected`, `people: tuple[DayPersonView]`, each `user.name` and `post.blocker`) | none | **no** | 2-3 |
| `/meetings` (group) | **new** `meeting_service` team-audience read (see Pattern 5) | none (no actor) | no | 2 |
| `/meetings` (private) | `meeting_service.list_occurrences(db, *, actor=user, from_raw, to_raw, now)` (:890); filter `status in {"scheduled","moved"}`, `[:10]`, like MCP `upcoming_meetings` (`mcp_server/tools/meetings.py`) | the linked User | no | ~6 |
| `/phase N` | `core/phase_nums.normalise_num(raw)` → `roadmap_service.detail(db, num)` (:302; raises `NotFoundError` / `UnprocessableError("invalid_phase_num")`) → `dependency_service.phase_graph(db, *, tickets=...)` (:283) | none | no | `_views` loads every phase, plus 2 |
| `/roadmap` | `roadmap_service.overview(db)` (:263) → `RoadmapView.open` (numbered TODO and IN_PROGRESS) with `progress.done/total` | none | no | 3 |
| `/tz` | `tz_service.overview(db, *, scope="required")` (:249) → `overall: CountsView` (`done_pct`, `linked_pct`, `total`), `uncovered` | none | no | 2 |
| `/find q` | `search_service.search_ticket_ids(db, q, *, limit)` (:147), then load the tickets by id (as the MCP `search` tool does, `tools/tickets.py:470-490`) | none | no | 2-3 |

Notes:
- `team_status` returns the whole roster (members and leads, `is_system` filtered, `team_query_service.py:246-253`). It is the Team page's model, which every member reads, so it holds nothing lead-only. Never call `spec_progress` (it needs a docs actor).
- **No actor for the team chat.** `meeting_service.visible_clause(actor)` with `SYSTEM` returns `true()` (`_sees_all`, `meeting_service.py:201-221`), so `SYSTEM` would leak `selected` meetings and lead-only doc paths. Never pass `SYSTEM` for the group. The other services take no actor.
- `team_query_service` imports `report_service.report_summary` for `my_work`; its docstring says it "never creates a draft" (`team_query_service.py:695-696`).
- `PrSummary` [VERIFIED: api/src/schemas/github.py:17-18, 83-86]: `ReviewState = Literal["none", "review_required", "approved", "changes_requested"]`, `CiState = Literal["none", "pending", "success", "failure"]`; `count: int`, `state: Literal["open", "draft", "merged", "closed"]`, `review: ReviewState`, `ci: CiState`.
- `GitAuthor` [VERIFIED: api/src/schemas/github.py:22-28]: `login: str | None`, `user_id: int | None`, `name: str | None`. Show `name` when mapped, else the GitHub login **without** a leading `@`, and run it through the neutraliser too.
- `RowDeps` [VERIFIED: dependency_service.py:36-44]: `depends_on`, `ready`, `blocked_by`, `blocks_count` (open dependants only). `TicketDepsView` (:57-63): `needs`, `blocks`, `ready`, `blocked_by`. For the card, `Blocks n open tickets` = `sum(1 for b in block.blocks if not b.closed)`, which equals `row_summaries(...).blocks_count`.
- Size: there is **no Python size rule**. The UI rule [VERIFIED: ui/src/shared/lib/tickets/difficulty.ts]: `DIFFICULTIES = ['XS', 'S', 'M', 'L', 'XL']`, `SIZE_PREFIX = 'size:'`, "The first known `size:*` label, case-insensitive". Mirror it in Python as a pure helper (in `telegram_cards.py`, with a comment naming `difficulty.ts`) and test it on the same cases.
- Meeting wording [VERIFIED: api/src/core/meeting_time.py:113-145]: `format_when(at, tz, *, now)` gives `Thu 12 Nov 20:00`; `zone_label(tz, at)` gives `MSK` for `Europe/Moscow` (`ZONE_ABBREVIATIONS = {"Europe/Moscow": "MSK"}`, :38); `describe_for(start, viewer_tz, organizer_tz, *, now)` adds `" (your time) · "` (`_YOUR_TIME`, :85). **Do not use `describe_for` in the group** ("your time" is wrong for a room). Use `f"{format_when(start, TEAM_TZ, now=now)} {zone_label(TEAM_TZ, start)}"` there, and `describe_for(start, user_zone, organizer_tz, now=now)` in private.
- Links [VERIFIED: ui/src/shared/const/router.ts:19] `ticket: '/tickets/:ref'`, and DMs build `"/tickets/" + item.ticket_key` (`telegram_format.py:189`). The MCP base is `_UI_URL = settings.PUBLIC_UI_URL.rstrip("/")` (`mcp_server/serializers.py:31`). Config [VERIFIED: api/src/core/config.py:150] `PUBLIC_UI_URL: str = "http://localhost:5173"`. Other UI paths (router.ts): `/team`, `/cycles`, `/daily`, `/meetings`, `/roadmap`, `/roadmap/<num>`, `/tz`, `/` (My work).

### Format helpers (`api/src/integrations/telegram_format.py`)
- [VERIFIED: telegram_format.py:124-126] `def u16(s: str) -> int: return len(s.encode("utf-16-le")) // 2`.
- [VERIFIED: telegram_format.py:134-148] `cut_words(text, limit=EXCERPT_MAX)` folds whitespace and cuts on a word boundary with `ELLIPSIS = "…"`. The limit is in **code points**, not UTF-16 units, so the final message must still be checked with `u16`.
- `_longest_prefix` / `_cut` / `cut_line` (:275-308) cut by UTF-16 room, never inside a surrogate pair. They are private except `cut_line`, which works on `Line` objects.
- `MIDDLE_DOT = "·"` (:68), `ELLIPSIS = "…"` (:67).
- `digest` (:236) is HTML (`<a href>`), so it is **not** reusable for plain-text answers. Write a plain `fit_lines` in `telegram_cards.py`.
- Purity rule [VERIFIED: api/src/tests/test_layering.py:182-191]: `telegram_format` may import only `allowed = {"__future__", "html", "re", "dataclasses"}`. Give `telegram_cards.py` its own purity test that allows the stdlib plus `integrations.telegram_format`.
- [VERIFIED: api/src/core/config.py:267] `TELEGRAM_TEXT_BUDGET: int = Field(4000, ge=500, le=4096)`; [VERIFIED: :265] `TELEGRAM_STEP_DEADLINE_SECONDS: float = Field(15.0, ge=12, le=28)`.

### Telegram client
- [VERIFIED: api/src/integrations/telegram_client.py:58] `TIMEOUT_SECONDS = 10.0`. `call(method, payload, *, read_timeout=None) -> TgResult` never raises. The outcomes are `ok`, `retry`, `ambiguous`, `throttled`, `forbidden`, `migrated`, `conflict`, `hold` and `permanent`.
- The module docstring says "for the four methods the worker uses". Update it when `setMyCommands` is added. No allow-list enforces the method names.
- The send step claims only while `SEND_TIMEOUT_SECONDS` (= `TIMEOUT_SECONDS`) fits before the deadline [VERIFIED: api/src/worker/telegram_outbox.py:66, 234].

### Test harness
- `tests/telegram_helpers.py` [VERIFIED: lines 33-109]: `FakeBotApi` routes by method name, records `calls`, serves queued `answers[method]`, then defaults (`getMe` names `ulbi_test_bot` with `can_read_all_group_messages: False`; `getUpdates` serves `updates` from the offset; `sendMessage` returns `{"message_id": len(self.calls), ...}`; anything else `ok(True)`, so **`setMyCommands` already works by default**). It also offers `fail_all`, `raise_all`, `answer_all`, `raises`, `methods()`, `bodies(method)` and `sent_to(chat_id)`.
- The builders `private_text`, `group_text(update_id, chat_id, from_id, text, *, chat_type="supergroup", title="Team", thread_id=None, is_topic=False)`, `group_member_status` and `migrate_service` already set `"message_id": update_id`. **Missing:** a `sender_chat` variant (tests set it inline today, `test_telegram_team.py:286-297`) and a bot-sender variant. Add builder keyword args.
- `test_telegram_poll.py` drives `loop.tick(now=..., session_factory=SessionLocal, stop=asyncio.Event(), telegram=client)` inside `_travel(now)`, with an autouse `_fresh_process_state` that monkeypatches `tg_worker._webhook_cleared`, `_getme_at` and `_conflict_warned_at`. **The new limiter and queue state must be reset the same way.**
- Assertions that constrain the design (they pass today and must keep passing):
  - `test_at_most_five_replies_per_tick`: `assert len(api.bodies("sendMessage")) == tg_worker.MAX_REPLIES_PER_TICK == 5` (`test_telegram_poll.py:326`). Raising the constant breaks it.
  - `test_a_bind_confirmation_is_never_replaced_or_dropped_for_help_texts` (`:657-670`): 6 strangers plus a bind plus "thanks!" in the bound chat → `(reply,) = api.sent_to(CHAT)` and the count `== MAX_REPLIES_PER_TICK`. Free text in a **just-linked** private chat must not add a second message in that tick.
  - `test_help_reply_never_echoes_the_input` (`:291-305`): an **unlinked** chat sending `/help` or `/help@ulbi_test_bot` gets exactly `HELP`.
  - `test_telegram_team.py:310-313`, `private_chat` case: the **linked** lead sends `/bindchat@ulbi_test_bot TOKEN` privately and expects `[telegram_service.HELP_TEXT]`. If linked private chats get a new query help for unknown commands, update this expectation deliberately (it is a behaviour change).
  - `test_other_group_text_is_neither_stored_nor_logged` (`test_telegram_team.py:527-545`): in an **unbound** group, a secret text, `/bindchat {secret}…` and `/start@ulbi_test_bot {secret}` → no `sendMessage`, the secret in no log or table. It stays valid, since the group is unbound. Add the same check for the **bound** chat with query arguments.
  - The isolation and secrets tests (`test_telegram_isolation.py:264-284`, `test_telegram_poll.py:396-421`): log lines carry a class name only, no `Traceback`, no token.
- Layering [VERIFIED: api/src/tests/test_layering.py:116-153]: `test_only_the_worker_imports_the_telegram_client` (per file, everything outside `worker/` except the client itself) and `test_the_api_processes_never_load_the_telegram_client_even_transitively` (`import src.main, src.mcp_server.server, src.cli` must not load `src.integrations.telegram_client`, `src.worker.telegram` or `src.worker.telegram_outbox`). The new `services/telegram_query_service.py` and `integrations/telegram_cards.py` must not import the client. `worker/telegram_queries.py` may. Nothing in `src.main`, MCP or the CLI may import the new worker module.

## Architecture Patterns

### System Architecture Diagram

```
Telegram ──getUpdates (no txn)──▶ worker._poll
                                      │ updates
                                      ▼
            ┌──────────── poll txn (BEGIN IMMEDIATE, short) ───────────────┐
            │ apply_updates: per update savepoint                          │
            │  private: /start TOKEN → bind Reply │ /stop → unlink Reply    │
            │           linked user + query cmd → QueryIntent              │
            │           linked user + /help/unknown → help Reply           │
            │           unlinked → HELP_TEXT Reply                         │
            │  group:   migrate │ bind cmd → bind │                        │
            │           bound+unbroken+human+query cmd for us → Intent     │
            │           anything else → dropped unread                     │
            │  offset + last_update_at                                     │
            └─────────────── commit ───────────────────────────────────────┘
                                      │ ApplyResult(replies, intents)
                                      ▼
            worker gate (memory): rate limits (drop + count) → pacing queue
                                      │ due intents (≤1 per chat per tick,
                                      │ team chat ≥3 s apart, cap per tick)
                                      ▼
            ┌──────────── query txn (BEGIN IMMEDIATE, short) ──────────────┐
            │ ensure_current once; re-check gate; per intent savepoint:     │
            │  read models → plain view → telegram_cards.render → text      │
            │  failure → log class only → generic line                     │
            └─────────────── commit, close ────────────────────────────────┘
                                      │ Answers (chat, thread, reply_to, text)
                                      ▼
            send (no txn, REPLY_BUDGET_SECONDS): confirmations → answers → help
                                      ▼
                                   Telegram
   (once per process + daily, after getMe, no txn): setMyCommands ×2 scopes
```

### Recommended Project Structure
```
api/src/
├── core/bot_commands.py              # pure: parse(text, bot_username) -> Command | None; QUERY_COMMANDS; parse_refs
├── integrations/telegram_cards.py    # pure: safe(), size_of(), fit_lines(), one render_* per command, menu list
├── services/telegram_query_service.py# read side: answer(db, intents, now) -> list[Answer]; no network, only flush
├── services/telegram_service.py      # + TgMessage.message_id, QueryIntent, ApplyResult, gate in _on_message
├── services/meeting_service.py       # + team-audience upcoming read (no call_url field)
├── worker/telegram_queries.py        # memory limiter + pacing queue, compute session, send; _reset() for tests
└── worker/telegram.py                # _poll wiring; setMyCommands after getMe
```

### Pattern 1: Intents out of the poll transaction, answers in their own session (D-06)
**What:** `apply_updates` returns plain frozen dataclasses. No ORM object crosses a session.
**Example (proposed; new names are proposals, quoted names are in-repo):**
```python
# services/telegram_service.py  (proposal)
@dataclass(frozen=True)
class QueryIntent:
    chat_id: int
    thread_id: int | None      # msg.message_thread_id only when msg.is_topic_message (bind rule, :761-762)
    reply_to: int | None       # msg.message_id (new TgMessage field)
    scope: str                 # "team" | "private"
    asker: int                 # Telegram from.id: the per-user rate key, memory only, never logged
    user_id: int | None        # the linked tracker user (always in private; when linked in the team chat)
    command: str               # one of core.bot_commands.QUERY_COMMANDS
    args: tuple[str, ...]

@dataclass(frozen=True)
class ApplyResult:
    replies: list[Reply]       # unchanged semantics: ≤1 per chat, highest rank first
    intents: list[QueryIntent] # arrival order

# worker/telegram.py _poll  (proposal, after the existing apply block at :199-201)
async with session_factory() as db:                      # [one txn] binds, offset, intents
    applied = await telegram_service.apply_updates(db, got.result, now=now)
    await db.commit()
due = telegram_queries.admit(applied.intents, busy={r.chat_id for r in applied.replies})
answers = await telegram_queries.compute(session_factory, due, now=now, deadline=deadline)
await telegram_queries.send(client, applied.replies, answers, stop=stop, deadline=deadline)
```
`compute` opens **one** session, calls `cycle_service.ensure_current(db, now)` first, re-checks each intent's gate, runs each handler inside `async with db.begin_nested()` under `try/except Exception`, renders while the session is open, then `await db.commit()` and closes. It returns plain `Answer(chat_id, thread_id, reply_to, text)`. The commit lives in the worker (the adapter), never in `telegram_query_service` (the layering test scans `services/` for `.commit(`).

### Pattern 2: The pure parser (BOTQ-01)
```python
# core/bot_commands.py (proposal)
QUERY_COMMANDS = frozenset({"t","who","me","week","free","stuck","blocked","review",
                            "daily","meetings","phase","roadmap","tz","find","help"})
# ASCII only (\w would accept Unicode letters); a command must start the text; args to the end.
_CMD_RE = re.compile(r"/([A-Za-z0-9_]{1,32})(?:@([A-Za-z0-9_]{5,32}))?(?:\s+(.*))?", re.DOTALL)

def parse(text: str, *, bot_username: str | None) -> Command | None:
    m = _CMD_RE.fullmatch(text.strip())
    if m is None: return None
    name, at, rest = m.group(1).lower(), m.group(2), (m.group(3) or "")
    if at is not None and (not bot_username or at.casefold() != bot_username.casefold()):
        return None                      # another bot's command (copy of telegram_service.py:801-805)
    if name not in QUERY_COMMANDS: return None
    return Command(name, tuple(rest.replace(",", " ").split())[:MAX_ARGS], raw=rest[:200])
```
- `/t`: refs split on spaces and commas. At most 3 (D-10); further refs are ignored and the answer says "up to 3 at a time". Each ref goes through `parse_ticket_ref` (`core/ticket_keys.py:36-52`), which accepts `UL-42`, `ul-42`, `42`, `#42` and raises `UnprocessableError("invalid_ticket_key")` → the usage line.
- `/find`: keep the raw remainder (`raw`, ≤ 200 chars) and check 2..100 characters after strip.
- `/phase`: `normalise_num(arg)` (`core/phase_nums.py:44-54`, only `str`, ASCII `[0-9]` regex) → `UnprocessableError("invalid_phase_num")` → the usage line.
- Run the bind regexes first: `/start` and `/bindchat` are never query commands (they are not in `QUERY_COMMANDS`).
- `/t` is a valid Bot API command name: "1-32 characters. Can contain only lowercase English letters, digits and underscores" [CITED: core.telegram.org/bots/api#botcommand].
- Do not use `message.entities`. The text regex keeps the existing style, and a command that does not start the message is never treated as a query.

### Pattern 3: The access gate in `apply_updates` (BOTQ-02)
Order inside `_on_message` / `_on_group_message`:
1. **Group:** `migrate_to_chat_id` handling stays first. Then the bind regex: bind commands never become queries. Then the query gate: `row.team_chat_id is not None`, `msg.chat.id == row.team_chat_id`, `row.team_last_error is None`, `msg.from_ is not None and not msg.from_.is_bot`, `msg.sender_chat is None`, `msg.text` parses as a query for this bot. Otherwise `return None` with no log line (D-02).
2. **Private:** `/start` and `/stop` handlers stay first (`_PRIVATE_COMMANDS`). Then look up the linked user: `select(User).where(User.telegram_chat_id == msg.chat.id, User.is_active.is_(True), User.is_system.is_(False))`.
   - **Unlinked:** `HELP_TEXT` exactly as today, so unknown commands, `/help` and query commands all get it (no oracle).
   - **Linked with a data command:** an intent.
   - **Linked with `/help`, an unknown command or free text:** a help `Reply` (the command list) at `RANK_HELP`, so a bind confirmation in the same batch outranks it and the per-chat rule keeps one message (this keeps `:657-670` green).
3. **Channel:** unchanged (silent).
4. **`/help` in the team chat:** a `Reply` with `thread_id` and a new optional `reply_to`. Unknown commands in the group stay silent: a bare unknown command may belong to another bot.
5. **Group `/me`:** resolve `user_id` from `User.telegram_chat_id == msg.from_.id` (private chat id equals user id, A18).

Add `reply_to: int | None = None` to `Reply`. When set, `payload()` adds `"reply_parameters": {"message_id": reply_to, "allow_sending_without_reply": True}`. Existing bind replies leave it `None`, so their bodies and tests are unchanged.

### Pattern 4: Limits and pacing in worker memory (D-07)
- Admission at intake, with sliding windows of `time.monotonic` stamps (`deque`) keyed by: the team chat (15 per 60 s), the asker's Telegram id (6 per 60 s), each private chat (10 per 60 s). Over a limit → drop and increment a counter. Log `"telegram: queries dropped by rate limit (%d)"` at most once per 60 s with the count only.
- Pacing at dequeue: at most **one message per chat per tick** (Telegram: "In a single chat, avoid sending more than one message per second" [CITED: core.telegram.org/bots/faq]), and the team chat at least 3 s since its last answer (D-07; with `WORKER_TICK_SECONDS` 5 s this is effectively one per tick, ≤ 12 per minute, under the FAQ's "not … more than 20 messages per minute" per group).
- A chat that already got a `Reply` this tick (a bind or a help text) gets no answer until the next tick.
- Keep paced intents in a small FIFO (proposal: ≤ 3 per chat, ≤ 20 total, dropped once older than ~30 s), so two questions sent within the same 5 s still both get answered. Compute an answer only in the tick it goes out, so the data is fresh. The queue lives in memory: a restart loses it (accepted, like the limits). See Open Question 1: this refines D-07 and does not contradict "over a limit → drop".
- Use the module's own `_clock` seam (as `worker/telegram.py:81`) and a `_reset()` for the tests' autouse fixture.

### Pattern 5: A team-audience meeting read (BOTQ-04)
Add a small function to `meeting_service` (proposal: `team_upcoming(db, *, now, days=7, limit=10)`):
```python
select(Meeting).where(Meeting.audience == "team",
                      or_(Meeting.cancelled_at.is_(None), Meeting.cancelled_at > at - CANCELLED_SHOWN))
```
Then `exceptions = await _exceptions(db, ids)`, `recurrence.expand(rule_of(m), exceptions[m.id], start=, end=, include_skipped=False)` and `occurrence_status(m, occ)`, keeping `scheduled`/`moved`, sorted by start, `[:limit]`. Return a minimal frozen view `(title, kind, start, end, tz, status, series_cancelled)` **with no `call_url`, no doc or notes path and no RSVP**, so the group can never render them. Reuse `CANCELLED_SHOWN`, `rule_of`, `_exceptions`, `occurrence_status` and `cap_occurrences` (`meeting_service.py:71, 223, 878-888, 826-828, 939-953`). Add a case to `test_meetings_visibility.py`: the hidden `selected` 1:1 never appears in `team_upcoming`, and the team meeting does.

### Pattern 6: Rendering (BOTQ-03/04, D-08, D-09)
- One pure renderer per command takes plain dataclasses built by the service (never ORM objects) and returns `str`.
- `safe(s)` neutralises every people-written string (titles, names, blockers, meeting titles, phase titles, ТЗ texts, PR titles, GitHub logins):
  1. `@` → `＠` (U+FF20, recommended: it removes the ASCII `@` the server keys mentions on).
  2. `/` at the start of a word and before a letter → `／` (U+FF0F), so a title like "run /stop" cannot become a tappable `bot_command` entity. In a private chat, tapping it would send `/stop` and unlink the user.
  3. Drop C0/C1 controls and the bidi controls (U+202A..U+202E, U+2066..U+2069).
  4. Fold whitespace (`cut_words`).
- The bot's **own** copy (help text, usage lines) is not neutralised, so `/t UL-123` in the help stays tappable.
- `fit_lines(header, rows, *, more_link, budget, cap)` is plain text. It adds rows while `len(rows_shown) < cap` and `u16(text) <= budget`, then appends `"…and N more → <link>"`. The test asserts `u16(out) <= settings.TELEGRAM_TEXT_BUDGET` with emoji and surrogate titles.

### Anti-Patterns to Avoid
- **Computing answers inside `apply_updates`.** That holds the poll transaction across all read models (violates D-06) and lets a slow query delay the offset commit.
- **Passing `SYSTEM` as the actor for the group.** It sees every meeting and every doc path.
- **Calling `describe_for` in the group.** It says "(your time)".
- **Logging `intent.args`, `msg.text`, a chat id, a Telegram id or a name.** Log only the fixed command name from the allow-list and the exception class.
- **Reusing `telegram_format.digest` or `dm_line`.** They are HTML; answers are plain text with no `parse_mode`.
- **Raising `MAX_REPLIES_PER_TICK`.** That breaks two existing tests. Add a separate answer cap under the same reply deadline instead.
- **Answering the inner `reply_to_message`.** In supergroups a reply to a message carries the replied-to message even when privacy hides it [CITED: Bot API 3.6 changelog]. The parser reads only `msg.text` (`TgMessage` ignores extra fields).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Ticket ref parsing | a new regex | `core/ticket_keys.parse_ticket_ref` | It rejects bools, Unicode digits and more than 9 digits (the SQLite overflow) |
| Phase numbers | `float()` / a regex | `core/phase_nums.normalise_num` | It refuses `999` (the backlog root) and leading zeros |
| Stuck, free, review queue, daily counts | new SQL | `team_query_service.team_status` | One rule for Team page, MCP and bot (D-14 "no per-person numbers") |
| Readiness | ad-hoc link SQL | `dependency_service.row_summaries` / `ticket_block` / `phase_graph` | Open-dependant counting (WR-04) already handled |
| Meeting times | `strftime` | `core/meeting_time.format_when` / `zone_label` / `describe_for` | Locale-proof English and the shared MSK rule |
| UTF-16 length and cuts | `len()` | `telegram_format.u16`, `cut_words`, `cut_line` | Telegram counts UTF-16; `len()` undercounts emoji |
| Search | LIKE queries | `search_service.search_ticket_ids` (FTS5 + exact ref) | `fts_escape` quoting; comment hits included |
| Bot API calls, retries, token redaction | raw httpx | `TelegramClient.call` via `_call_until` | It never raises, has a deadline cut, and keeps the token out of logs |

**Key insight:** every "query" here is already answered by a page. The phase must render those answers, not recompute them, or the bot will disagree with the Team page.

## Common Pitfalls

### Pitfall 1: The lazy week close rolled back
**What goes wrong:** `team_status`, `my_work`, `cycle_detail` and `cycle_unassigned` call `ensure_current`. If the query session rolls back or never commits, the Monday close is undone, re-run and possibly half-applied.
**How to avoid:** call `ensure_current` once at the start of the query session and commit at the end (it is an adapter: "Every handler or tool that calls `ensure_current` commits, GETs included", CLAUDE.md). Per-query savepoints protect it from a failing handler.
**Warning signs:** a test on the Monday 00:00 boundary where `/who` runs before the tick's cycle step shows the old week.

### Pitfall 2: Holding the write lock across network calls
**What goes wrong:** the API sees "database is locked" for up to `busy_timeout` 5 s.
**How to avoid:** render inside the session, return strings, close, then send. Check the deadline **before** opening the query session (skip compute if less than a send's worth of time is left).

### Pitfall 3: Step budget math
**The numbers:**
- `TELEGRAM_STEP_DEADLINE_SECONDS` is 15 s by default (range 12..28).
- The DM sender claims only while `SEND_TIMEOUT_SECONDS` 10 s still fits.
- So the poll must finish by about 5 s into the step, or DMs wait a tick.
- The poll today: `getUpdates` (≤ ~1-2 s) plus the replies (≤ `REPLY_BUDGET_SECONDS` 3.0 s).

**How to avoid:** keep one shared reply deadline for Replies **and** answers (`min(deadline, _clock() + REPLY_BUDGET_SECONDS)`). Add `MAX_ANSWERS_PER_TICK` (proposal: 5) beside `MAX_REPLIES_PER_TICK` 5. Send order: confirmations and expired (rank ≥ `RANK_EXPIRED`), then answers, then help texts (`RANK_HELP`). A send that does not fit in the budget means a dropped answer (best effort, like replies today); a queued intent can wait instead. The query compute itself is local SQLite (milliseconds). Still check `deadline - _clock()` before opening the session.

### Pitfall 4: Bare commands in groups
**What goes wrong:** people type `/who` and nothing happens.
**Why:** under privacy mode a bot gets bare commands only "if the bot was the last bot to send a message to the group" [CITED: core.telegram.org/bots/features]. In a chat where ours is the only bot and it has posted once, that is usually true, but not guaranteed.
**How to avoid:** accept both forms; teach `/t@<bot> UL-123` in `/help`, the Settings hint and deploy/README. Group clients usually append `@bot` when a command is picked from the menu [ASSUMED].

### Pitfall 5: Pings and tappable commands from people-written text
**What goes wrong:** a ticket title "ask @ivan" pings Ivan from the team chat. A title "run /stop" renders as a tappable command.
**Why:** "Mention … generated automatically server-side for @usernames in messages" and "Bot command … For bot /commands" [CITED: core.telegram.org/api/entities].
**How to avoid:** apply `safe()` to every people-written string (Pattern 6). Unit-test the substitution. Verify on the dev bot (D-17, with the lead's yes) that the returned `Message.entities` from `sendMessage` contains no `mention` or `bot_command` entity for neutralised text. `FakeBotApi` cannot prove server behaviour.

### Pitfall 6: Stale gate between intake and send
**What goes wrong:** `/who` then `/stop` in one batch still answers an unlinked chat. A team chat that became broken, or was rebound, mid-queue still gets the answer.
**How to avoid:** re-check in the query session. Private: the user is still linked to that chat, active and non-system. Team: `state.team_chat_id == intent.chat_id and team_last_error is None`. Drop silently otherwise.

### Pitfall 7: Crash windows
- **A crash after the poll commit, before the send:** the intents are lost (the offset already moved). The answer never arrives and is never duplicated: at-most-once. Accepted, like today's replies.
- **A crash before the commit:** the batch is refetched and the intents re-derived; nothing was sent, so no duplicates.
- **An ambiguous send (read timeout):** not retried (best effort), so no duplicate.

Document this in ADR 0028.

### Pitfall 8: Supergroup migration and forum topics
- A `migrate_to_chat_id` service message moves the binding first (`_migrate_team_chat`, savepoint per update). Later messages in the same batch from the new id pass the gate. Messages from the old id fail the gate and are silently dropped.
- Answer only into a **forum topic** (`is_topic_message`). A non-forum reply thread's `message_thread_id` must not be sent (same rule as the bind, `telegram_service.py:761-762`). `reply_parameters` alone places the reply. `message_thread_id` is "for forum supergroups and private chats of bots with forum topic mode enabled only" [CITED: core.telegram.org/bots/api#sendmessage].
- A closed topic answers a 4xx: ignore it (best effort). A 403 on an answer must **not** mark the binding broken. The `my_chat_member` update does that.

### Pitfall 9: The doc bundle tests
**What goes wrong:** `test_every_bundled_file_has_a_case` fails for the new `docs/adr/0028-*.md`.
**How to avoid:** add its `docAnchor.cases.json` case (`name`, `markdown` of the headings only, `anchors`), exactly like the 0027 entry (`ui/src/shared/lib/docAnchor.cases.json:461-470`). Every link in the ADR and ARCHITECTURE must resolve (`test_every_link_in_every_bundled_doc_resolves`).

### Pitfall 10: Requirement wording vs locked copy
**What goes wrong:** REQUIREMENTS BOTQ-04 and ROADMAP SC2 say "ещё N", but D-03 and D-08 (newer, locked) say English "…and N more".
**How to avoid:** use the English copy, and say so in the plan. The verifier should read "ещё N" as the cap-and-link behaviour.

### Pitfall 11: The test DB has one connection
**What goes wrong:** opening the query session while the apply session is open deadlocks the tests (`StaticPool` / shared memory).
**How to avoid:** keep the sessions strictly sequential (the design already does).

## Code Examples

### The reply payload with `reply_parameters`
```python
# Source: core.telegram.org/bots/api#replyparameters (fields message_id, allow_sending_without_reply)
def payload(self) -> dict[str, Any]:
    body: dict[str, Any] = {"chat_id": self.chat_id, "text": self.text,
                            "link_preview_options": {"is_disabled": True}}   # as telegram_service.py:618-622
    if self.thread_id is not None:
        body["message_thread_id"] = self.thread_id
    if self.reply_to is not None:                                           # new field (proposal)
        body["reply_parameters"] = {"message_id": self.reply_to, "allow_sending_without_reply": True}
    return body
```

### `setMyCommands` after `getMe` (D-12)
```python
# Source: core.telegram.org/bots/api#setmycommands, #botcommandscopeallgroupchats
# In _refresh_bot_identity, after the identity session committed (no session open):
for scope in ({"type": "default"}, {"type": "all_group_chats"}):
    got = await _call_until(client, deadline, "setMyCommands",
                            {"commands": telegram_cards.MENU, "scope": scope})
    if got is not None and got.outcome != "ok":
        log.info("telegram: setMyCommands failed: %s", got.error)   # a code, never a URL or text
```
Both calls run only when `_getme_due()` (once per process start, then daily via `BOT_REFRESH`), so the existing second-tick assertion `[m for m, _ in new_calls] == ["getUpdates"]` (`test_telegram_poll.py:135`) still holds. `MENU` is the 15 `{command, description}` pairs: lowercase names, descriptions of 1-256 characters [CITED].

### Per-query isolation in the compute session
```python
# Pattern from telegram_service.apply_updates (:905-910): savepoint + class-only log
for intent in due:
    try:
        async with db.begin_nested():
            text = await telegram_query_service.answer_one(db, intent, ctx=ctx, now=now)
    except Exception as exc:
        log.warning("telegram: query %s failed: %s", intent.command, type(exc).__name__)
        text = telegram_cards.GENERIC_ERROR    # proposal: "Something went wrong. Try again later."
```
(The `try/except` and the commit live in `worker/telegram_queries.py`; `answer_one` only reads and flushes.)

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `reply_to_message_id` plus `allow_sending_without_reply` as top-level `sendMessage` params | `reply_parameters` object | Bot API, Dec 29 2023 changelog [CITED] | Use `reply_parameters` |
| Global command list | `BotCommandScope` per chat type | Bot API 5.3 (Jun 2021) [CITED] | Set `default` and `all_group_chats` |
| — | Ephemeral commands (`BotCommand.is_ephemeral`, `ephemeral_message_parameters`) seen only by the sender | recent Bot API [CITED: core.telegram.org/bots/api] | Out of scope (not in D-01). A possible follow-up for "private answers in a group", but replying to an ephemeral message has a 15 s window |

**Deprecated/outdated:** `reply_to_message_id` on `sendMessage` (replaced by `reply_parameters`).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Telegram's server does not build a `mention` entity from `＠name` (U+FF20) or a `bot_command` entity from `／cmd` (U+FF0F) | Pattern 6, Pitfall 5 | A title still pings someone. Mitigation: the dev-bot probe reads `entities` from the `sendMessage` result before production (D-17) |
| A2 | Group clients append `@bot` when a command is chosen from the menu | Pitfall 4 | Bare commands may not arrive. The help text teaches `/cmd@bot` anyway |
| A3 | A `sendMessage` from the droplet takes about 0.1-0.3 s, so 5 answers plus 5 replies fit `REPLY_BUDGET_SECONDS` 3.0 | Pitfall 3 | Slower sends → later answers are dropped or delayed; the queue softens it |
| A4 | Dropping or deferring excess answers is fine for the team (no "rate limited" reply) | Pattern 4 | Users think the bot is broken. Mitigated by the pacing queue |
| A5 | An in-memory pacing queue (instead of dropping) is within D-07 | Pattern 4 | The lead may prefer strict drop. Confirm (Open Question 1) |
| A6 | The PR number may be shown in `/review` (it is not a chat, user or database id) | D-09 reading | If the lead reads D-09 strictly, show ticket keys and the PR title only |

## Open Questions (RESOLVED)

All four are resolved in 10-CONTEXT.md: 1 → D-18 (bounded per-chat queue), 2 → D-19 (generic line), 3 → D-20 (command list in linked private chats), 4 → D-21 (each result line carries its ticket link).

1. **RESOLVED (D-18): Paced queue vs strict drop for the second question in the same tick.**
   - What we know: D-07 says over a limit → drop. Telegram wants ≤ 1 message/s per chat, and the tick is 5 s. With "1 per 3 s" in the team chat, two quick questions in one tick mean one waits.
   - Recommendation: a bounded in-memory queue (≤ 3 per chat, ~30 s max age), with limits still dropping. If the planner wants zero new state, drop and document it.
2. **RESOLVED (D-19): The generic error line vs silence (D-14).** Recommend the generic line "Something went wrong. Try again later." The asker is authorised, so it is not an oracle, and silence looks like a broken bot.
3. **RESOLVED (D-20): Linked private chat: `/help` and unknown text.** Recommend the new command-list help (a Reply at `RANK_HELP`). This changes `test_telegram_team.py` `private_chat` case expectations (linked lead → command list instead of `HELP_TEXT`). Alternatively keep `HELP_TEXT` for unknown text and answer only `/help` with the list. Either way, update that test deliberately.
4. **RESOLVED (D-21): `/find` link target.** The UI has no `/tickets?q=` search route (verified only that `router.ts` lists none). Link to each ticket's page in the rows, or to the tracker home.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| api venv Python | api suite | ✓ | 3.13.18 (`requires-python >= 3.12`) | — |
| uvx (ruff 0.17.2) | lint | ✓ | uvx 0.13.5 | — |
| Node / npm | ui tests, tsc | ✓ | v26.13.0 / 11.20.0; `ui/node_modules` present | — |
| A real Telegram dev bot and test group | D-17 probe (entities, bare commands, menu) | needs the lead's yes | — | Automated tests on `FakeBotApi` only; the probe is a human checkpoint |

Probe: `test_telegram_poll.py` → 35 passed in 14.44 s (this session).

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`; this section is included because the orchestrator asked for it.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (`asyncio_mode = "auto"`), vitest for ui |
| Config file | `api/pyproject.toml`, `ui/vitest.config.ts` |
| Quick run command | `cd api && .venv/bin/python -m pytest -q src/tests/test_bot_commands.py src/tests/test_telegram_cards.py src/tests/test_telegram_queries.py src/tests/test_telegram_query_poll.py` |
| Full suite command | `cd api && .venv/bin/python -m pytest -q && uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .` then `npm --prefix ui test && (cd ui && npx tsc -b && npx eslint .)` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| BOTQ-01 | Every command with and without `@bot`, another bot ignored, case, commas, refs ≤ 3, malformed, ASCII-only, `/start`/`/bindchat` not queries | unit | `pytest -q src/tests/test_bot_commands.py` | ❌ new |
| BOTQ-02 | Gate matrix: bound/unbroken team chat, broken binding, other group, channel, bot `from`, `sender_chat`, forum topic thread plus `reply_parameters`, unlinked private → `HELP_TEXT`, linked active, deactivated, system user; no log line when silent | integration (tick on `FakeBotApi`) | `pytest -q src/tests/test_telegram_query_poll.py -k gate` | ❌ new |
| BOTQ-03 | Card lines (size, assignees, phase, week plus carried, ✓/✗ readiness with statuses, blocks count, PR line, stuck mark, link), not found, usage, no body | service + pure render | `pytest -q src/tests/test_telegram_queries.py -k card src/tests/test_telegram_cards.py` | ❌ new |
| BOTQ-04 | Each command from seeded data; group `/me` omits mentions and report; group meetings team-only with no `call_url`; private meetings own visibility; caps plus "…and N more"; `u16 <= TELEGRAM_TEXT_BUDGET` | service + pure | `pytest -q src/tests/test_telegram_queries.py` | ❌ new |
| BOTQ-04 | Team-audience meeting read never shows the hidden 1:1 | integration | `pytest -q src/tests/test_meetings_visibility.py` | ✅ (add a case) |
| BOTQ-05 | Read-only (row counts of `activity_events`, `notifications`, `outbound_telegram` unchanged apart from `ensure_current`); a query raises → offset moved, bind in the same batch still binds, a class-only log, no text, chat id or arg in logs; limits drop plus one INFO line a minute; pacing; caps; `setMyCommands` both scopes once per process and after `BOT_REFRESH`; a failure never blocks the poll | integration | `pytest -q src/tests/test_telegram_query_poll.py src/tests/test_telegram_secrets.py src/tests/test_telegram_isolation.py` | ❌ new / ✅ extend |
| BOTQ-05 | Layering: `telegram_cards` and `bot_commands` pure; the query service imports no client and no notification writer | static | `pytest -q src/tests/test_layering.py` | ✅ (add cases) |
| BOTQ-06 | ADR 0028 bundled with an anchor case; links resolve; Settings hint shown | static + ui | `pytest -q src/tests/test_doc_outline.py` ; `npm --prefix ui test -- ConnectTelegram` | ✅ (add case) |

### Sampling Rate
- **Per task commit:** the quick run command plus the touched existing telegram tests (`test_telegram_poll.py`, `test_telegram_team.py`).
- **Per wave merge:** `cd api && .venv/bin/python -m pytest -q src/tests/test_telegram_*.py src/tests/test_layering.py src/tests/test_meetings_visibility.py`.
- **Phase gate:** the full api plus ui suites green, ruff check and format, `npx tsc -b`.

### Wave 0 Gaps
- [ ] `api/src/tests/test_bot_commands.py`: the parser (BOTQ-01)
- [ ] `api/src/tests/test_telegram_cards.py`: renderers, `safe()`, `size_of()`, `fit_lines` budgets
- [ ] `api/src/tests/test_telegram_queries.py`: the read side per command
- [ ] `api/src/tests/test_telegram_query_poll.py`: tick-level gate, limits, isolation, menu
- [ ] `telegram_helpers.py`: builder kwargs `sender_chat=`, `from_bot=`; reset the new worker state in an autouse fixture (also in `test_telegram_poll.py`'s `_fresh_process_state`)

## Security Domain

### Applicable ASVS Categories (Level 1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (indirect) | Identity = Telegram `from.id`/`chat.id` matched to `users.telegram_chat_id`, bound via the existing single-use token flow |
| V3 Session Management | no | No sessions issued (CLAUDE.md: the bot never issues sessions, tokens or links) |
| V4 Access Control | yes | The gate in `apply_updates` plus a re-check in the query session; team chat = bound and unbroken only; no actor-less meeting read except the team-audience one; nothing lead-only |
| V5 Input Validation | yes | Pure parser (ASCII classes, length caps), `parse_ticket_ref`, `normalise_num`, `fts_escape` |
| V6 Cryptography | no | — |
| V7 Error Handling and Logging | yes | Class-only logs, never text, args, chat ids or names; `TokenRedactingFilter` backstop |
| V8 Data Protection | yes | No emails, Telegram handles, chat ids or call links in the group; display names only |
| V11 Business Logic | yes | Per-chat and per-user rate limits, per-tick caps |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Bot added to a foreign group reads tracker data | Information disclosure | Answers only in `team_chat_id` with `team_last_error is None`; silent elsewhere, no log line |
| Anonymous admin or channel posting as the team | Spoofing | `sender_chat is not None` or `from.is_bot` → silent |
| Lead-only data in the group (selected meetings, lead docs, reports) | Information disclosure | Team-audience meeting read, no docs, no report status in the group; a visibility test case |
| `@` ping or tappable `/stop` injection via titles | Tampering | `safe()` neutraliser plus the dev-bot entity probe |
| Query flood | DoS | Sliding-window limits, pacing, per-tick caps, silent drop |
| Message text or token in logs | Information disclosure | No text logging; secrets test extended to the query flow |
| Oracle on why the bot is silent | Information disclosure | No reply outside the gate; unlinked private gets the fixed `HELP_TEXT` |

## Proposed Plan Breakdown (tracer-first)

| Wave | Plan | Content | Requirements |
|------|------|---------|--------------|
| 1 | 10-01 Tracer: `/t` in the team chat | `core/bot_commands.py` (full parser); `TgMessage.message_id`; `Reply.reply_to`; `QueryIntent`/`ApplyResult`; the gate (team plus private); `worker/telegram_queries.py` minimal (compute session with `ensure_current` plus commit, savepoint per query, send after the replies under the shared deadline with `MAX_ANSWERS_PER_TICK`); `telegram_query_service` with `/t` and `/help`; `telegram_cards` with `safe`, `size_of`, `fit_lines`, the card renderer; tests for the parser, the card and the gate; existing tests kept green (update `test_telegram_team.py` `private_chat` only if Open Question 3 says so) | BOTQ-01, -02, -03 |
| 2 | 10-02 Team answers | `/who`, `/stuck`, `/review`, `/daily`, `/week`, `/free`, `/blocked`: one memoised `team_status` per batch; renderers, caps and tests | BOTQ-04 |
| 3 | 10-03 Personal and plan answers | `/me` (group vs private), `/meetings` (new `meeting_service` team-audience read plus visibility case; private via `list_occurrences`), `/phase`, `/roadmap`, `/tz`, `/find`; renderers and tests | BOTQ-04 |
| 4 | 10-04 Limits, pacing, menu, isolation | Sliding-window limits with the INFO counter; pacing queue; `setMyCommands` after `getMe`; failure isolation; a read-only snapshot test; secrets and isolation test extensions; layering cases | BOTQ-05 |
| 5 | 10-05 Docs and UI | ADR 0028 plus the README index plus the 0023 "Amended by" line plus the `docAnchor.cases.json` case; ARCHITECTURE flow 31 and rule 36; CLAUDE.md (Telegram paragraph, key paths); deploy/README "Telegram" (use, `/t@bot`, how to see the menu); CHANGELOG; the Settings → Telegram hint plus a vitest assertion; full suites | BOTQ-06 |
| 6 | 10-06 Human checkpoint (end of phase) | With the lead's yes: dev bot in a test group: neutraliser `entities` probe (A1), bare vs `@bot` command arrival, the menu, a topic reply. Deploy only when asked | D-17 |

Plans 10-02 and 10-03 both edit `telegram_query_service.py` and `telegram_cards.py`, so run them in sequence (waves 2 and 3), or split the renderers per domain if the planner wants them in parallel. 10-04 can run in parallel with 10-03 only if the limiter lives in `worker/telegram_queries.py` and 10-03 does not touch it.

## Sources

### Primary (HIGH confidence)
- Codebase, read this session: `api/src/worker/telegram.py`, `api/src/services/telegram_service.py`, `api/src/core/db.py`, `api/src/worker/loop.py`, `api/src/worker/telegram_outbox.py`, `api/src/integrations/telegram_client.py`, `api/src/integrations/telegram_format.py`, `api/src/services/{team_query_service,cycle_service,dependency_service,github_service,search_service,roadmap_service,tz_service,meeting_service,daily_service}.py`, `api/src/core/{ticket_keys,phase_nums,meeting_time,wip}.py`, `api/src/schemas/github.py`, `api/src/mcp_server/tools/{meetings,tickets}.py`, `api/src/tests/{telegram_helpers,test_telegram_poll,test_telegram_team,test_telegram_isolation,test_layering,test_doc_outline,test_meetings_visibility}.py`, `ui/src/shared/lib/tickets/difficulty.ts`, `ui/src/shared/const/router.ts`
- Context7 `/websites/core_telegram_bots_api`: setMyCommands, BotCommand, BotCommandScopeAllGroupChats, ReplyParameters, sendMessage, MessageEntity, the changelog (Bot API 3.6, 5.3, Dec 2023)

### Secondary (MEDIUM confidence)
- [core.telegram.org/bots/features](https://core.telegram.org/bots/features): the privacy-mode delivery list, command rules
- [core.telegram.org/bots/faq](https://core.telegram.org/bots/faq): 1 msg/s per chat, 20 msgs/min per group
- [core.telegram.org/api/entities](https://core.telegram.org/api/entities): auto-generated mention and bot_command entities, UTF-16 lengths

### Tertiary (LOW confidence)
- Web search (no Telegram source on suppressing mentions with zero-width or full-width characters): [Using the @ and # symbols with a word joiner (Twitter, not Telegram)](https://website-5a6f1g171-maiertech.vercel.app/posts/using-the-at-and-hash-symbols-in-tweets-with-a-word-joiner-character), [Styled text with message entities](https://core.telegram.org/api/entities.md)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. No new packages; the existing client and services were read.
- Architecture: HIGH. The transaction and layering rules come from source and tests.
- Telegram behaviour: MEDIUM. Official docs, but the privacy-mode wording is terse.
- Mention neutralisation: LOW. Needs the dev-bot probe.

**Research date:** 2026-11-13
**Valid until:** 2026-12-13 (the codebase is stable on this branch; the Bot API changes often, so re-check `sendMessage` params at planning if it is later)
