---
id: 0022
title: Telegram notifications from the bell over long polling
status: accepted
date: 2026-11-09
deciders: Andrew (lead), Claude
---

## Context
- The team already chats in Telegram, and the lead pasted the Friday team report into the «Еженедельные отчёты» chat by hand. Teammates saw the in-app bell only when they opened the tracker (TG-01..TG-04).
- The bell is the guaranteed channel and must not change. Telegram must stay optional: every tracker action has to succeed, and the bell has to get every notice, whether Telegram is unreachable, the bot is blocked or the token is missing (TG-04).
- The tracker already has one background worker ([ADR 0016](0016-worker-container-and-migrate-one-shot.md)) with a mail outbox that claims a row, sends with no session open and records the outcome (ADR 0021). The GitHub notices to assignees come from [ADR 0017](0017-github-status-snapshot-recompute.md). MCP had 29 tools under the cap of 30 ([ADR 0019](0019-mcp-tool-budget-30.md)).
- Two facts in the code shaped the design (research A1, A2). The bell reason `assigned` tags every assignee on every event of their ticket, not only on the event that assigned them. And `notifications` had no SQLite `AUTOINCREMENT`, so deleting a ticket could free the top notification id for the next notice.

## Options considered
1. **Where the DMs come from:** an outbox insert inside `log_event` and `notify_user`, or a worker fan-out that reads the bell after the fact. An insert in `log_event` puts Telegram code in every tracker write, so a Telegram bug could fail or slow one. Fan-out chosen.
2. **How the bot receives:** a webhook, or long polling. A webhook needs a public endpoint behind Cloudflare and Caddy, a second secret and a second process path. Long polling in the one worker chosen.
3. **The client:** a bot framework (`python-telegram-bot`, `aiogram`), or four Bot API methods over the `httpx` 0.28 the app already uses. The frameworks bring their own loop, poller and logging, which fight the one-tick worker and the token-redaction rules. `httpx` chosen, with no new dependency.
4. **Message format:** MarkdownV2 or HTML parse mode. MarkdownV2 needs 18 characters escaped in plain text (`UL-12` alone breaks it). HTML needs three. HTML chosen.
5. **Where the team report goes:** a channel or a group. A channel needs the bot as an admin and other update types. A group, a supergroup or a forum topic chosen; channels deferred.

## Decision
**The bell is the source; `log_event` is untouched.** `log_event` and `notification_service.notify_user` stay the only `Notification` writers and import nothing Telegram (`test_layering.py`). The worker's fan-out reads `notifications` above the watermark `telegram_state.notify_watermark`, in id order and in batches of 200. For each notice in the Telegram set it inserts one `outbound_telegram` `dm` row (`dedupe_key` `n:<notification id>`, insert-or-ignore) and moves the watermark, all in one short transaction. Migration 0016 rebuilds `notifications` in batch mode with `AUTOINCREMENT` (A2; allowed there: no FTS, no triggers, nothing references it), so an id is never handed out twice and the watermark is exact. The migration seeds the watermark at `MAX(notifications.id)`, and without `TELEGRAM_BOT_TOKEN` the fan-out writes no rows and jumps the watermark to the top, so turning Telegram on never replays history. Notices older than `TELEGRAM_DM_MAX_AGE` (6 h) are skipped.

**The Telegram set:** `assigned`, `mention`, `review_requested`, `blocked_on_you` and `report_reminder`; `watching` and `member_joined` stay bell-only. `assigned` is DMed only for a `CREATE` event with the user in `assignees` or an `ASSIGNEE_CHANGE` with the user in `to − from` (A1). Two reasons are new or newly produced, both through `log_event`:
- `blocked_on_you`: the D-17 GitHub notices to a ticket's assignees (CI turned `failure`, a review asked for changes) carry it instead of `watching`. `REASON_RANK` is `mention` > `review_requested` > `blocked_on_you` > `assigned` > `watching`; the bell shows a neutral "Blocked on you" tag.
- `review_requested`: `apply_pr_snapshot` diffs the PR's `requested_reviewers` against the stored snapshot and notifies each newly requested reviewer who maps to an active teammate, once per linked ticket, for open PRs only. A replay stays silent and the nightly reconcile still notifies. On a ticket's first link every requested reviewer counts as new, and a re-request after a removal notifies again. Team reviewers and bots are ignored.

**Long polling in the one worker, never a webhook.** The worker's Telegram step runs after the mail outbox, as three sub-steps under one `TELEGRAM_STEP_DEADLINE_SECONDS` (15 s) budget, each in its own try/except that logs the class name only: `poll`, `fanout` and `send`. The poll calls `deleteWebhook` once per process (and again after a 409), `getMe` daily (the cached bot username builds the deep links, so the api never calls Telegram), then one `getUpdates` per tick with no session open. It applies the batch and the new offset in one transaction and replies after the commit. A 409 means a second poller.

**Linking:** `POST /telegram/link` issues a 30-minute, single-use token (`secrets.token_urlsafe(24)`, stored only as its sha256 in `telegram_link_tokens`, at most 10 an hour) inside `https://t.me/<bot>?start=<token>`. `/start <token>` in a private chat binds the chat to the token's active owner (one chat, one account). `/stop`, blocking the bot, Disconnect in Settings or a 403 unlinks.

**The team-chat bind:** a lead's 30-minute `team_chat` token, as the `startgroup` link or as `/bindchat@<bot> <token>`. The poll binds only when the token is live, its issuer is still an active lead, the message's `from.id` equals that lead's linked chat, and the chat is a `group` or `supergroup` (the thread is kept when the command came from a forum topic). Group privacy mode stays on: the bot sees only commands addressed to it. A failed check answers nothing in the group (no oracle). A supergroup upgrade moves the binding; a removed bot marks it broken (`bot_removed`), and a refused part marks it broken (`http_403`).

**Posting the team report:** `POST /reports/team/telegram {cycle, confirm}` and the one new MCP tool `post_team_report` (lead-only, preview unless `confirm=true`) share `telegram_outbox_service.post_team_report`. The text is exactly the `team_text` the lead copies. A pure splitter takes the structured report (header and member blocks) and cuts on member blocks, then lines, then inside a line, to at most `TELEGRAM_TEXT_BUDGET` (4000) UTF-16 units of visible text, numbering parts after the first "(K/N)". The parts are queued with `dedupe_key` `r:<cycle>:<sha256 of the text>:<K>` and sent in order, at least 3 s apart, to the chat bound at claim time, never held by quiet hours. The same text twice for a week is 409 `already_posted`. MCP goes from 29 to 30 tools, inside ADR 0019's cap.

**Sending:** claim with a lease and commit, send with no session open, record in a new transaction. Per chat one digest of up to 10 lines, at most one DM per `TELEGRAM_DM_MIN_INTERVAL_SECONDS` (60), DMs held through the quiet hours `TELEGRAM_QUIET_HOURS` (`22-09` in `TEAM_TZ`). A 429 or a refused token holds the whole outbox in memory with the attempt returned; a 403 unlinks the user; 5xx and timeouts back off (30 s, 2 min, 10 min, 30 min, then failed after 5 attempts); other 400s fail at once. Bodies are nulled at the final outcome.

**Token hygiene:** the token sits only in the client's base URL. The client never logs a URL, `httpx` and `httpcore` log at WARNING, errors are logged by class and code only, a filter formats each record's whole message and then rewrites `bot<digits>:<secret>` to `bot[redacted]` and a bare `<digits>:<secret>` to `[redacted]`; it sits on every root handler and on the `httpx` and `httpcore` loggers themselves. A test runs the link, DM and team-post flows with the httpx pin in place and again with it undone after every client build, so httpx's real request lines are captured, and asserts the token never appears. Production refuses a `TELEGRAM_API_BASE` other than `https://api.telegram.org`. Chat ids are never in a response or an MCP result; user rows carry only `telegram_linked`.

## Consequences
**Easier:**
- A teammate who links Telegram hears about work that needs them without opening the tracker, and the lead posts the Friday report in one click with the bytes they would have copied.
- No tracker write depends on Telegram: an outage, a blocked bot or a missing token changes no bell row, REST answer, inbox, mail or heartbeat (`test_telegram_isolation.py`).

**Harder:**
- Three new worker sub-steps, three tables, four `users` columns and a third batch rebuild of `notifications` (0016) to keep in mind. The one-worker rule now also means one poller: a second one (a laptop on the production token) makes `getUpdates` answer 409.
- **Accepted risks:**
  - Sent is not seen: Telegram confirms delivery to its servers, never that anyone read it. The bell stays the source of truth.
  - `sendMessage` has no idempotency key, so a DM whose send timed out after it left is retried and may arrive twice. A team-report part in that state is failed as `unknown_outcome` instead, and the lead decides.
  - Telegram keeps updates for 24 hours, so a `/start` or bind sent during a longer worker outage is lost; the user presses Connect again.
  - The api process holds the token as well: Compose gives the one env file to migrate, the api and the worker, and the api reads `TELEGRAM_BOT_TOKEN` only as an on/off switch. A leak through the internet-facing api (a debug route, SSRF, a pasted `docker inspect`) would expose it.

**Revisit when:** the team chat becomes a channel, a second worker is ever needed, or Telegram's 4096 limit turns out to count something other than UTF-16 units.

## Follow-ups
- Cap `httpx` below 1.0 in `api/pyproject.toml` (`httpx>=0.28.0,<1`) and re-lock; the 1.0 pre-releases are an incompatible rewrite (A20, deferred: no lock change in this phase).
- Posting to a Telegram channel (bot as admin, `channel_post` updates).
- Give the token to the worker only: a worker-only env file (for example `/etc/ulbi-tracker/telegram.env`, root 0600, piped by the same recipe) or a non-secret "enabled" flag the worker publishes in `telegram_state` for the api (deploy review WR-06, core IN-06; deferred).
- The UTF-16 budget probe (A11): three `sendMessage` calls through the dev bot (4000 and 4097 Cyrillic characters, 2049 emoji) and the result recorded; the procedure is in `deploy/README.md` "Telegram" ("The A11 probe"). `TELEGRAM_TEXT_BUDGET` is a setting if the budget must shrink.
- Parts queued before a team-chat unbind go to the next chat bound; failing them on unbind would be a `telegram_service.unbind_team_chat` change. See [ARCHITECTURE.md](../ARCHITECTURE.md) "Known gaps".
