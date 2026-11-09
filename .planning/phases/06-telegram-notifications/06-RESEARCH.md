# Phase 6: Telegram Notifications - Research

**Researched:** 2026-11-08
**Domain:** Telegram Bot API (long polling, HTTP sendMessage, deep links) on the existing FastAPI + SQLite + single-worker stack
**Confidence:** HIGH for the codebase seams and the Bot API facts (official docs, read this session), MEDIUM for the operational limits (FAQ guidance and community reports), LOW only where flagged `[ASSUMED]`

<user_constraints>
## User Constraints (from CONTEXT.md)

Copied verbatim from `06-CONTEXT.md` (`<decisions>` and `<deferred>`). The out-of-scope list of `<domain>` follows them.

### Locked Decisions (CONTEXT `## Implementation Decisions`)

### Data model (migration `0016_telegram`, nominal)
- **D-01:** New columns on `users` through plain `op.add_column` (no batch mode):
  - `telegram_chat_id` (BigInteger, nullable): the private chat id the bot binds (equals the Telegram user id for a private chat). Unique where not null (`uq_users_telegram_chat_id`).
  - `telegram_username` (String(32), nullable): the `@username` Telegram reported at bind time, for display only.
  - `telegram_linked_at` (datetime, nullable).
  - `telegram_notify` (Boolean, NOT NULL, server default true): the per-user DM switch.
  - The Phase 5.1 `telegram_handle` is **unchanged** and stays the user-entered handle. It is a **display and matching hint only, never proof**: binding requires the `/start` token. When the bound Telegram username differs from `telegram_handle` (case-insensitively) Settings shows a neutral hint; nothing is blocked or rewritten.
- **D-02:** New table `telegram_link_tokens`: `id`, `user_id` FK (CASCADE), `purpose` (`user_link` | `team_chat`), `token_hash` (sha256 hex, UNIQUE), `created_at`, `expires_at`, `used_at`, `superseded_at`. Token = `secrets.token_urlsafe(24)` (32 chars, inside the 64-char `[A-Za-z0-9_-]` deep-link limit). **Lifetime 30 minutes, single use**; issuing a new token of a purpose supersedes the user's older unused ones of that purpose. Stored hashed only, never logged. Pruned by the existing `prune` job after 7 days.
- **D-03:** New one-row table `telegram_state` (`id = 1` CHECK): `update_offset` (the next `getUpdates` offset), `notify_watermark` (last `notifications.id` fanned out), `bot_username` and `bot_checked_at` (cached from `getMe`), and the team chat binding `team_chat_id` (BigInteger), `team_thread_id` (nullable, forum topic), `team_chat_title`, `team_bound_by` (FK users, SET NULL), `team_bound_at`. The migration inserts the row with `notify_watermark = COALESCE(MAX(notifications.id), 0)`, so turning Telegram on never replays history.
- **D-04:** New table `outbound_telegram` (mirrors `outbound_emails`): `id`, `kind` (`dm` | `team_report`), `user_id` (nullable FK SET NULL, for `dm`), `notification_id` (nullable FK SET NULL), `dedupe_key` (UNIQUE), `body_html` (nulled after the final outcome), `part` / `parts` (for split reports), `status` (`pending` | `sending` | `sent` | `failed` | `skipped`), `attempts`, `not_before` (quiet hours / digest window / retry), `lease_until`, `last_error` (a short code, never a token or a response body), `created_at`, `sent_at`, `posted_by` (team report, FK SET NULL), `cycle_key` (team report). Index `(status, not_before)`.

### Fan-out: the bell is the source (TG-02, TG-04)
- **D-05:** **The request path is not touched.** `log_event` and `notification_service.notify_user` stay exactly as they are, and remain the only `Notification` writers. A new worker step `telegram_fanout` reads `notifications` with `id > notify_watermark` in id order (bounded batch), and for each one whose **reason is in the Telegram set** and whose user is active, non-system, linked (`telegram_chat_id` not null) and has `telegram_notify = true`, inserts one `outbound_telegram` `dm` row with `dedupe_key = "n:<notification_id>"` (INSERT OR IGNORE). It advances the watermark in the same short transaction. Notices older than `TELEGRAM_DM_MAX_AGE` (default 6 h) are skipped, so a long worker or Telegram outage never floods anyone. Consequence: a Telegram bug cannot fail or slow a tracker write, and the bell is byte-for-byte unchanged.
- **D-06:** **The Telegram set** of reasons: `assigned`, `mention`, `review_requested`, `blocked_on_you`, `report_reminder`. `watching` and `member_joined` stay bell-only.
- **D-07:** **Producing the two reasons that do not exist yet** (through the existing writers only):
  - `review_requested`: today no code path emits it. The GitHub `pull_request.review_requested` action (already accepted by `github_parser.PR_ACTIONS`) gains a notice: when the requested reviewer maps to a tracker user (by `github_user_id`, else `github_login`, through the existing identity helpers), `github_service` writes the GIT_LINK event with `only_recipients={uid: "review_requested"}` for each linked ticket. Team reviewers (`requested_team`) are ignored. No new tracker "reviewer" field (anti-Jira).
  - `blocked_on_you`: the existing D-17 GitHub notices (CI `failure`, review `changes_requested`) that go to the ticket's assignees only change their reason from `watching` to `blocked_on_you`. `REASON_RANK` gains it between `review_requested` and `assigned`. The bell shows the same entry (the UI reason union and any label map gain the value). This is the only bell-visible change and it is additive.
  - Everything else is unchanged: assignment and mention notices already exist; `report_reminder` already exists (Friday 15:00 job).
- **D-08:** DM content (HTML parse mode, every user string through `html.escape`): one line per notice — the reason in words, `UL-42` linked to `https://ulbi.soadap.com/t/UL-42` (or the ticket path the UI uses), the ticket title, and the actor's display name. A mention carries up to 300 characters of the comment text (escaped, cut on a word boundary). The report reminder links `/report`. No email addresses, no tokens, no lead-only data. English UI copy, as the rest of the app (ADR 0009).

### Outbox sender (TG-02, TG-04)
- **D-09:** New worker step `telegram_outbox` after the mail outbox, only when `TELEGRAM_BOT_TOKEN` is set. Claim with a lease and commit; send with **no session open**; record the outcome in a new short transaction (the email outbox pattern, `worker/outbox.py`). At most `TELEGRAM_SENDS_PER_TICK` (default 10) messages and `TELEGRAM_STEP_DEADLINE_SECONDS` (default 15 s) per tick; each HTTP call cut off at 10 s.
- **D-10:** **Digest and rate limit:** per chat, due `dm` rows are collected and sent as **one message** (a digest of up to 10 lines plus "and N more in the tracker"), and a chat gets at most one DM per `TELEGRAM_DM_MIN_INTERVAL_SECONDS` (default 60): rows that arrive inside the window wait (`not_before`) and join the next digest. Team-report parts are sent in order, at least 3 s apart (group limit 20/min).
- **D-11:** **Quiet hours** by `TEAM_TZ`: `TELEGRAM_QUIET_HOURS` (default `22-09`). A `dm` that becomes due inside the window gets `not_before` = the window's end, so the morning brings one digest. The team report is never held (the lead pressed the button).
- **D-12:** **Errors:**
  - 429 → honour `parameters.retry_after`: hold the whole Telegram outbox until then (provider-wide), keep the attempt.
  - 403 (bot blocked, user deactivated the account, bot kicked from the group) on a `dm` → `skipped`, and **unlink** that user (clear `telegram_chat_id`, keep `telegram_handle`), with a bell-free audit log line. On the team chat → `failed`, and the binding is kept but marked broken (`last_error`), shown to the lead.
  - 400 with `parameters.migrate_to_chat_id` (group upgraded to a supergroup) → update `team_chat_id` and retry at once.
  - Other 400 (bad HTML, chat not found) → `failed` permanently (`permanent`), never retried.
  - 5xx, timeouts, network errors → backoff (30 s, 2 min, 10 min, 30 min), at most 5 attempts, then `failed`.
  - `TELEGRAM_BOT_TOKEN` rejected (401) → hold for 5 minutes, keep bodies (like the Resend 401 `hold`).
- **D-13:** **Token hygiene:** the token is in the request URL path, so the client never logs URLs; the `httpx`/`httpcore` loggers are pinned to WARNING in the worker; exceptions are logged by class and status code only; a log filter redacts `bot<digits>:<secret>` patterns as a backstop; a test greps captured logs for the token. The token lives only in the box env file (`TELEGRAM_BOT_TOKEN`), piped from `~/.ulbi/telegram-bot-token`, never echoed.

### Linking and the poller (TG-01)
- **D-14:** **Long polling in the worker**, never a webhook. A worker step `telegram_poll` calls `getUpdates(offset, timeout=0, allowed_updates=["message","my_chat_member"])` once per tick (a short poll every `WORKER_TICK_SECONDS`, so the tick never blocks for long and SIGTERM stays prompt), processes the batch, and stores the new offset in `telegram_state` in the same transaction as the bindings. On start it calls `deleteWebhook` once (drop_pending_updates=false) so a stale webhook can never block `getUpdates`. Replies to `/start` and `/stop` go through the outbox? **No** — replies are sent directly by the poll step after its transaction commits (a short confirmation, best effort, errors swallowed), because they are the user's immediate feedback and carry no tracker data.
- **D-15:** **Bot commands (private chat):**
  - `/start <token>` → if the token is a live `user_link` token: bind `telegram_chat_id`, `telegram_username`, `telegram_linked_at` (`telegram_notify` set true), consume the token, supersede others, and reply "Connected to Ulbi Tracker as <display name>. You'll get a message when work needs you. Send /stop to disconnect." If the chat is already bound to **another** account, that old binding is cleared first (one chat, one account). Invalid/expired/used token → "This link has expired. Open Settings → Telegram in the tracker and press Connect again."
  - `/start` with no token, `/help`, anything else → a short help text pointing to Settings. Never echoes user input.
  - `/stop` → unlink this chat (if bound) and reply "Disconnected. You can connect again from Settings."
  - `my_chat_member` with `status = kicked` in a private chat (the user blocked the bot) → unlink, no reply.
- **D-16:** **The bot username** comes from `getMe`, cached in `telegram_state.bot_username` by the worker (refreshed daily). The API never calls Telegram: `POST /telegram/link` builds the deep link from the cached username, and answers 503 `telegram_unavailable` when Telegram is off (no token) or the worker has not cached the username yet.

### Team chat binding (TG-03)
- **D-17:** **Lead-only bind flow, two ways, one token** (`purpose = team_chat`, 30 min, single use):
  1. **Deep link** `https://t.me/<bot>?startgroup=<token>`: Telegram lets the lead pick a group, adds the bot, and posts `/start@<bot> <token>` in it.
  2. **Command** `/bindchat <token>` typed by the lead inside the group (or inside a forum topic, to post reports into that topic).
  The poller binds the chat only when **all** hold: the token is live and was issued to a user who is **still an active lead**; the message's `from.id` equals that lead's **linked** `telegram_chat_id` (so the lead must link their own Telegram first); the chat type is `group` or `supergroup` (never private, never `channel`). It stores `team_chat_id`, `team_thread_id` (= `message_thread_id` when the command came from a forum topic, else null), the chat title, `team_bound_by`, `team_bound_at`, and replies in the chat "This chat will receive the team's Friday report." A failed check replies nothing in the group (no oracle). A channel is out of scope (would need admin rights); the research gate may revisit.
- **D-18:** **Group privacy mode stays ON** (BotFather default): the bot only needs commands addressed to it; it never reads the team's conversation. Documented in the runbook.
- **D-19:** The lead can **unbind** the team chat from the UI (`DELETE /telegram/team-chat`). Rebinding replaces the old chat. The bot leaving or being kicked (`my_chat_member` for the team chat with `left`/`kicked`) marks the binding broken; it is not silently cleared, so the lead sees why posting stopped.

### Posting the team report (TG-03, MCP-03)
- **D-20:** **REST:** `POST /reports/team/telegram {cycle, confirm}` (lead only, `require_lead` first in the service). Without `confirm` it returns the preview: the exact split messages (`parts`, each as plain text the way Telegram will show it, plus a character count), the target chat title, and `submitted/expected`. With `confirm=true` it queues the parts as `team_report` outbox rows (`dedupe_key = "r:<cycle>:<sha256 of the text>"`) and returns `{queued: n, chat_title}`. Posting the identical text again for the same cycle is 409 `already_posted` (body adds `posted_at`, `posted_by`); a changed text may be posted again. No team chat bound → 409 `team_chat_not_bound`; Telegram off → 503 `telegram_unavailable`; nothing submitted → 422 `nothing_to_post`.
- **D-21:** The text posted is exactly the existing `team_text` (`report_service`, the «Еженедельные отчёты» format the lead already copies), so Copy and Post agree. Rendering: HTML-escape everything, then the section headers bold; **splitting** at ≤ 4096 characters *after* escaping and entity expansion, on member-block boundaries first, then on line boundaries, never inside a tag or an entity; every part after the first starts with "(2/3)"-style numbering. A pure function in `integrations/telegram/format.py`, property-tested.
- **D-22:** **MCP: exactly one new tool, `post_team_report`** (lead-only, `cycle`, `confirm`; preview by default, writes only with `confirm=true`; `_actor(db)` first; report text wrapped by `untrusted()` in the preview). MCP goes **29 → 30**, inside ADR 0019's cap of 30 (Lane B's ADR later raises the cap; this phase takes one slot of it). `test_mcp.py` name lock and `_docs/MCP-SETUP.md` updated (the tool is a write tool: never auto-approved). The bell/DM side has **no** MCP tool (linking needs the Settings UI).
- **D-23:** The lead's **Friday flow** is unchanged otherwise: the Friday 15:00 `friday_drafts` job still writes the bell reminder; that reminder becomes a DM through D-05 for linked members. No automatic posting of the team report: posting is always the lead's explicit action.

### REST surface (all `get_current_user`, contract re-exported)
- **D-24:**
  - `GET /telegram/me` → `{enabled, bot_username, linked, telegram_username, linked_at, notify, handle_mismatch}` (own only).
  - `POST /telegram/link` → `{url, expires_at}` (one-time deep link; 503 `telegram_unavailable` when off; rate limit 10/hour per user).
  - `DELETE /telegram/link` → unlink (idempotent 204).
  - `PUT /telegram/notify {enabled}` → the DM switch.
  - Lead only: `GET /telegram/team-chat` → `{enabled, bound, chat_title, thread, bound_by, bound_at, broken, last_error}`; `POST /telegram/team-chat/token` → `{startgroup_url, command, expires_at}`; `DELETE /telegram/team-chat`.
  - `POST /reports/team/telegram` (D-20).
  - `GET /github/status` gains a `telegram {enabled, team_chat_bound, pending, sent_24h, failed_24h, linked_users}` block (counts only), shown as a Telegram line on the `/github` Status card next to Email.
  - The Users page shows a Telegram **linked** marker per user (lead view; the boolean only, never the chat id).
- **D-25:** New error codes: 503 `telegram_unavailable`, 409 `team_chat_not_bound`, 409 `already_posted`, 422 `nothing_to_post`, 429 `rate_limited` (existing). Chat ids are never returned by any route or MCP tool.

### Config and degradation (TG-04)
- **D-26:** Settings (env, names only): `TELEGRAM_BOT_TOKEN` (optional secret), `TELEGRAM_API_BASE` (default `https://api.telegram.org`, the test seam), `TELEGRAM_QUIET_HOURS`, `TELEGRAM_DM_MIN_INTERVAL_SECONDS`, `TELEGRAM_DM_MAX_AGE`, `TELEGRAM_SENDS_PER_TICK`, `TELEGRAM_STEP_DEADLINE_SECONDS`. **Without a token**: the worker skips all three Telegram steps (no fan-out rows are written, the watermark is still advanced so turning it on later does not replay), `GET /telegram/me` says `enabled: false`, Settings shows "Telegram isn't set up on this server yet", the Post button is hidden behind a disabled explanation, `remote-install.sh` only warns. Production never refuses to start without it.
- **D-27:** Worker isolation: each Telegram step runs inside its own try/except that logs a code and moves on, so the inbox, the mail outbox, `ensure_current`, the jobs and the heartbeat run even when every Telegram call fails. A Telegram outage never makes the worker unhealthy.
- **D-28:** Tests use a fake Bot API on `httpx.MockTransport` behind a `telegram_client()` seam (the `github_client()` pattern); no test talks to Telegram. A **separate dev bot token** is recommended for local manual runs (runbook).

### UI (small; FSD)
- **D-29:** **Settings → Telegram** card (new feature slice `features/ConnectTelegram`): not set up / not linked → **Connect Telegram** (opens the deep link in a new tab, then polls `GET /telegram/me` every 3 s for up to 2 minutes, "Waiting for Telegram…" with a Cancel); linked → "Connected as @name since <date>", **DMs on/off** switch, **Disconnect** (Popconfirm), the handle-mismatch hint if any. Copy explains what gets sent (assigned, mentions, review requests, blocked on you, the Friday reminder; quiet hours 22:00–09:00 Moscow).
- **D-30:** **Team report page** (`/report/team`, lead): a **Team chat** line (not connected → **Connect team chat** opens a Modal with the `startgroup` link and the copyable `/bindchat <token>` command plus the three steps; connected → chat title, Change, Disconnect) and a **Post to team chat** button next to Copy: opens a Modal preview of the exact parts, then **Post** (confirm). After posting: "Posted to <chat> at 15:02" and the `already_posted` state.
- **D-31:** `/github` Status card gains a Telegram line; Users page gains a small Telegram linked indicator next to the handle. The bell is unchanged apart from the `blocked_on_you` reason label.

### Docs and ADR
- **D-32:** ADR (nominal **0022**) "Telegram notifications: a worker fan-out from the bell over long polling": the bell is the source, D-05's watermark design instead of an outbox insert in `log_event`, long polling, the team-chat bind, the new reason `blocked_on_you`, the review-request producer, the one MCP tool. `docs/ARCHITECTURE.md` (components, data model, flows, worker steps, known gaps), `CLAUDE.md`, `_docs/MCP-SETUP.md`, `_docs/MIGRATIONS.md`, `CHANGELOG.md`, `deploy/README.md` "Telegram" (BotFather, privacy mode, token file, piping into the env file, dev bot, team-chat bind, disable/rotate) are updated.

### Claude's Discretion (verbatim)
- Exact module names (`services/telegram_service.py`, `integrations/telegram_client.py` + `integrations/telegram_format.py`, `worker/telegram.py`), batch sizes, and whether the three worker steps share one function.
- The digest's exact wording; the UI polling interval.
- Whether `team_report` rows store HTML or plain text plus a render step.

### Deferred Ideas (OUT OF SCOPE, verbatim)

- Posting to a Telegram **channel** (needs admin rights) instead of a group.
- Telegram for the leads' `member_joined` notice and for `watching`.
- Inline buttons ("Open", "Take") and replies from Telegram.
- A stale-work digest to the lead over Telegram.

### Out of scope (verbatim from CONTEXT `<domain>`)

- **Telegram sign-in** (dropped by the lead). The bot never issues sessions, tokens or links that sign anyone in.
- A Telegram webhook endpoint (`setWebhook` is never called; long polling only).
- Inbound actions from Telegram beyond `/start <token>`, `/stop`, `/help` and the lead's team-chat bind command (no ticket edits, no replies-to-comment, no inline buttons that write).
- Per-reason notification preferences, per-ticket mute, email notifications. One on/off switch per user (anti-Jira: no configuration surface).
- Sending temporary passwords, sign-in links or codes over Telegram, ever.
- An LLM anywhere.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description (REQUIREMENTS.md) | Research Support |
|----|-------------------------------|------------------|
| TG-01 | A user can link Telegram with a one-time `/start` deep link from Settings, and can unlink or stop at any time. | Deep-link facts (64 chars, `[A-Za-z0-9_-]`, `/start <payload>`), the poller design (Pattern 3), token storage (Pattern 4), `/stop`, `my_chat_member` `kicked` (private chat = blocked), REST surface, Pitfalls 6-9 |
| TG-02 | A linked user gets a Telegram DM when they are assigned, requested for review or @mentioned. | Fan-out from the bell by watermark (Pattern 5) **with the event-kind filter of A1**, the `review_requested` producer (Pattern 8), `blocked_on_you` (Pattern 8), the sender with digest, interval, quiet hours, 429/403 (Pattern 6), DM HTML (Pattern 7) |
| TG-03 | A lead can post the team Friday report to the team Telegram chat with one click. Long reports are split cleanly. | Group/supergroup/forum-topic support (`message_thread_id`, `is_topic_message`), privacy mode (`/bindchat@<bot>`), migration to supergroup, the splitter (Pattern 7, fuzzed 3000 cases this session), `post_team_report` (REST + MCP 29 → 30) |
| TG-04 | A Telegram failure never breaks a tracker action. The in-app bell always receives every notification. | Request path untouched (D-05), worker isolation (D-27), no Telegram client import outside the worker (layering test), the isolation test with a Bot API that fails every call (Validation Architecture) |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Directives the plan must honour (from `/Users/soadap/worktrees/ulbi-tracker-lane-a6/CLAUDE.md`):

- **Exactly one worker; no scheduler, poller or background task in the FastAPI lifespan.** The Telegram poller and sender are worker steps. New periodic work is a `JOBS` entry in `scheduled_runs`.
- **No network call inside a transaction.** Claim and commit, call Telegram with no session open, record in a new short transaction.
- **Adapters commit, services only flush.** REST handlers, MCP tools and the worker own `commit()`.
- **Every ticket change goes through `ticket_service` / `log_event`; `notification_service.notify_user` is the only other `Notification` writer** (`test_layering.py`). Telegram code never constructs `Notification` or `ActivityEvent` rows.
- **Authorization lives in services** (`require_lead(actor)` first, before existence). MCP bypasses FastAPI dependencies.
- **New routes use `get_current_user`.** `get_current_user_allow_pending` only for `/auth/me` and `/auth/change-password`.
- **Sign-in secrets are stored hashed and never logged** (applies by analogy to link tokens and the bot token). No secrets in the repo or docs: env var names only.
- **The system user is excluded by `is_system`, never by username.** Every new roster, count or fan-out filters `User.is_system`.
- **SQLite transactions are BEGIN IMMEDIATE and short.**
- **Migrations are deploy-safe and data-preserving.** Never batch mode on `tickets` or `comments` (FTS triggers). `notifications` may be rebuilt in batch mode (0012 and 0015 did it). A FK column added to an existing table needs a raw `ALTER TABLE … ADD COLUMN … REFERENCES`. Next revision `0016_<slug>.py` (Lane B may take 0016 first: renumber at merge).
- **Contract:** after any route/schema change, export `api/openapi.json` and run codegen; commit both. Never hand-edit `ui/src/shared/api/generated/`.
- **MCP:** flat verb-named tools, `_actor(db)` first, `untrusted()` around user text, preview by default with `confirm`; `test_mcp.py` locks names and the cap; `_docs/MCP-SETUP.md` must list every tool and never auto-approve a write tool (`test_mcp_setup_doc.py`).
- **FSD import direction** in `ui/src`: `app → pages → widgets → features → entities → shared`; import other slices only through `index.ts`.
- **Supply chain:** no tool release younger than ~14 days, exact pins; Python from `api/uv.lock`.
- **Quality gates:** `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`, pytest, ESLint, vitest, `tsc -b` + build, contract job.
- **iCloud symlinks** (`.venv.nosync`, `node_modules.nosync`): never touch. (This worktree is outside iCloud; the rule still holds for the main checkout.)
- **Deploy only when asked.** Box env file holds the secret; `remote-install.sh` warns on missing optional secrets, never prints them.

## Summary

Everything this phase needs already has a shape in the repo. The mail outbox (`worker/outbox.py` + `email_service.record_result`) is the exact claim / send-without-session / record pattern to mirror, `resend_client.py` and `github_client.py` are the client + `maybe(settings)` + `httpx.MockTransport` pattern, and the worker tick already isolates each step. The Telegram client should be one more small `httpx` client (httpx **0.28.1**, the declared dependency; not `httpx2`, which arrives only transitively through `mcp` 2.3.0). No new dependency is needed. Long polling becomes one `getUpdates` call per tick, `sendMessage` with `parse_mode=HTML` covers every outbound message, and `html.escape(…, quote=False)` is the only escaping required.

The research found **two problems in the locked design that must be fixed before planning** (recorded as assumptions A1 and A2, both with in-repo evidence). First, the bell reason `assigned` is not "you were just assigned": `event_logger._recipients_for` tags **every** assignee `assigned` on **every** event of their ticket (status changes, comments, edits, GitHub moves). A fan-out that keys on the reason alone (D-05/D-06) would DM assignees on every change. The fan-out must also look at the event: `CREATE` with the user in `payload.assignees`, or `ASSIGNEE_CHANGE` where the user is in `to` and not in `from`. Second, the watermark over `notifications.id` is unsafe as is: the table has no SQLite `AUTOINCREMENT`, any member can delete a ticket (which cascades its notifications), and SQLite then hands the deleted top id to the next notification. That id is at or below the watermark, so the notice is never DMed (probe run this session). Migration 0016 should rebuild `notifications` with `sqlite_autoincrement=True` (batch mode is allowed there).

The Bot API facts that shape the design were checked against the official docs this session. The text limit is "1-4096 characters after entities parsing". There are no idempotency keys on `sendMessage`, so a timed-out send may be delivered twice. With privacy mode on, a bot in a group sees only `/command@this_bot`, so the bind command must be `/bindchat@<bot> <token>`. `message_thread_id` alone does not mean a forum topic: use `is_topic_message`. `getUpdates` and a webhook are mutually exclusive. Updates are kept for 24 hours. `update_id` restarts at a random value after a week with no updates. The splitter algorithm was prototyped and fuzzed (3000 random hostile reports, Cyrillic, emoji, `<>&`): every part is at most 4096 UTF-16 units, its visible text equals the plain preview, and nothing is lost. The splitter must take the structured `(header, blocks)` and not re-parse `team_text`, because member sections may contain blank lines.

**Primary recommendation:** Mirror `worker/outbox.py` exactly for a new `worker/telegram.py` (poll → fan-out → send), build `integrations/telegram_client.py` as a sibling of `resend_client.py` on httpx 0.28.1, put all rendering and splitting in a pure `integrations/telegram_format.py`, and fix A1 (event-kind filter) and A2 (AUTOINCREMENT on `notifications`) in the plan.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Issue a one-time link token, build the deep link | API / Backend (`telegram_service`, REST) | Database (`telegram_link_tokens`, cached `bot_username`) | The API never calls Telegram (D-16): the link is built from the username the worker cached |
| Receive `/start`, `/stop`, `/bindchat`, `my_chat_member` | Worker (`worker/telegram.py` poll step) | Database (bindings, offset in one txn) | Long polling is a background loop; CLAUDE.md puts every poller in the one worker |
| Decide who gets a DM | Worker (fan-out step) | Database (`notifications` read, `outbound_telegram` insert) | D-05: the bell is the source; the request path is untouched |
| Render DM / report HTML, split long text | Pure module (`integrations/telegram_format.py`) | — | Used by the worker (send) and by the API/MCP (preview) with no I/O, property-tested |
| Send messages, honour 429/403/quiet hours | Worker (send step) | Integration client (`telegram_client.py`) | Network only with no session open |
| Post the team report (preview / confirm) | API / Backend (`telegram_service.post_team_report`, REST + MCP) | Worker (actual send) | The lead's action queues rows; only the worker talks to Telegram |
| Settings card, team chat modal, Post button, bell labels | Browser / Client (FSD features/pages) | API (`/telegram/*`) | UI shows state and one-time values; never sees chat ids |
| Token secrecy | Worker process config + logging | Deploy (env file, `remote-install.sh`) | The token lives in the URL path, so logging is the leak vector |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `httpx` | 0.28.1 (locked) `[VERIFIED: api/uv.lock:545-546 name = "httpx", version = "0.28.1"]` | Async HTTP client for the Bot API, `MockTransport` for the fake Bot API in tests | Already the project's declared outbound client (`pyproject.toml`: `"httpx>=0.28.0"`), used by `resend_client.py` and `github_client.py`; identical pattern, zero new deps |
| Python stdlib `html` | 3.12 | `html.escape(text, quote=False)` for HTML parse mode | Telegram's HTML mode needs only `<`, `>`, `&` replaced in text (official docs) |
| stdlib `secrets`, `hashlib` | 3.12 | `secrets.token_urlsafe(24)` (32 chars, `[A-Za-z0-9_-]`, probed this session), sha256 hex storage | Same as `auth_link_service` link tokens |
| stdlib `zoneinfo` + `tzdata==2026.5` (locked) | — | Quiet hours in `TEAM_TZ` | Already used by `core/cycle_calendar.py` and the `TEAM_TZ` validator |
| SQLAlchemy 2 async + Alembic (locked) | — | Three new tables, four `users` columns, `notifications` AUTOINCREMENT rebuild | Existing stack |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pydantic` (locked) | 2.x | Lenient models of `Update`/`Message`/`ChatMemberUpdated` (`extra="ignore"`) | Parsing `getUpdates` results; a malformed update is skipped, never fatal |
| `time-machine==3.5.1` (dev, locked) | — | Pinned clocks for quiet hours, intervals, expiry | Tests, as `test_outbox.py` does via `_travel` |
| stdlib `random.Random(seed)` | — | Seeded property tests for the splitter | `hypothesis` is **not** in the lock (`grep -c hypothesis uv.lock` = 0); do not add it |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| own `httpx` client | `python-telegram-bot`, `aiogram` | Forbidden by the brief; both bring their own loop/poller and logging, fight the one-tick worker and the token-redaction rules |
| `httpx` 0.28.1 | `httpx2` 2.16.0 (already installed via `mcp`) | Same public names (`AsyncClient`, `MockTransport`, exception classes, probed this session) but **different classes** (`httpx2.AsyncClient is httpx.AsyncClient` → `False`), logs under `httpx2`, not a declared dependency. Mixing the two breaks the shared `MockTransport` test pattern. Use `httpx` |
| HTML parse mode | MarkdownV2 | MarkdownV2 needs 18 characters escaped in ordinary text (`UL-12` alone breaks it, PITFALLS P11); HTML needs three |
| `getUpdates` | `setWebhook` | Out of scope (CONTEXT); would add a public endpoint behind Cloudflare + Caddy |

**Installation:** none. No package is added. Optional hardening (A20): tighten `httpx>=0.28.0` to `httpx>=0.28.0,<1` in `api/pyproject.toml` and re-lock (`uv lock`, the lock stays on 0.28.1). The httpx 1.0 pre-releases are an API-incompatible rewrite. `[CITED: github.com/modelcontextprotocol/python-sdk/pull/2559 "httpx publishes 1.0.dev1/1.0.dev2/1.0.dev3 … a ground-up rewrite with an incompatible public API"]`

**"httpx2 API parity" (ROADMAP research flag), settled:** the flag refers to the two HTTP stacks in the lock. `mcp` 2.3.0 depends on `httpx2` `[VERIFIED: api/uv.lock mcp dependencies list "{ name = "httpx2" }"]`, a pydantic-maintained fork with the httpx 0.28 public API (`AsyncClient(…, base_url, transport, timeout, follow_redirects)`, `MockTransport`, `TimeoutException`, `TransportError`, `ConnectError`, `ConnectTimeout`, `ReadTimeout`, `WriteTimeout`, `PoolTimeout`, `RemoteProtocolError`, all present, probed in `api/.venv`). The app's own clients use `httpx`. The Telegram client must use `httpx` too, write only to the 0.28 API, and pin the loggers `httpx` and `httpcore` (the ones our client logs through) to WARNING. `[VERIFIED: probe in api/.venv this session]`

## Package Legitimacy Audit

No external package is installed or added in this phase.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | No install step |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

`httpx` 0.28.1 and `httpx2` 2.16.0 are already in `api/uv.lock` and the image. Nothing new is fetched.

## Telegram Bot API facts (verified this session)

Source tags: `[CITED: core.telegram.org/bots/api]` = read via Context7 `/websites/core_telegram_bots_api` (sourced from core.telegram.org/bots/api) or WebFetch of the page this session. `[VERIFIED: probe]` = a real HTTP call this session (fake token, no secret).

| # | Fact | Exact wording / evidence | Source |
|---|------|--------------------------|--------|
| F1 | Response envelope | "If 'ok' equals True, the request was successful and the result of the query can be found in the 'result' field. In case of an unsuccessful request, 'ok' equals false and the error is explained in the 'description'. An Integer 'error_code' field is also returned, but its contents are subject to change in the future. Some errors may also have an optional field 'parameters' …" | `[CITED: core.telegram.org/bots/api#making-requests]` |
| F2 | Invalid / revoked token | `{"ok":false,"error_code":401,"description":"Unauthorized"}` with HTTP 401; a malformed token path gives `{"ok":false,"error_code":404,"description":"Not Found"}` with HTTP 404. The HTTP status equals `error_code` | `[VERIFIED: probe, curl to api.telegram.org with a fake token]` |
| F3 | `ResponseParameters` | `migrate_to_chat_id`: "The group has been migrated to a supergroup with the specified identifier … at most 52 significant bits, so a signed 64-bit integer … safe". `retry_after`: "In case of exceeding flood control, the number of seconds left to wait before the request can be repeated" | `[CITED: core.telegram.org/bots/api#responseparameters]` |
| F4 | `getUpdates` `offset` | "Must be greater by one than the highest among the identifiers of previously received updates. By default, updates starting with the earliest unconfirmed update are returned. An update is considered confirmed as soon as getUpdates is called with an offset higher than its update_id." | `[CITED: core.telegram.org/bots/api#getupdates]` |
| F5 | `getUpdates` `timeout` | "Timeout in seconds for long polling. Defaults to 0, i.e. usual short polling. Should be positive, short polling should be used for testing purposes only." | `[CITED: same]` |
| F6 | `getUpdates` `allowed_updates` | "… If not specified, the previous setting will be used. Please note that this parameter doesn't affect updates created before the call to getUpdates, so unwanted updates may be received for a short period of time." | `[CITED: same]` |
| F7 | `getUpdates` notes | "This method will not work if an outgoing webhook is set up." "In order to avoid getting duplicate updates, recalculate offset after each server response." | `[CITED: same]` |
| F8 | Retention, exclusivity | "There are two mutually exclusive ways of receiving updates … Incoming updates are stored on the server until the bot receives them either way, but they will not be kept longer than 24 hours." | `[CITED: core.telegram.org/bots/api#getting-updates]` |
| F9 | `update_id` | "… increase sequentially … If there are no new updates for at least a week, then identifier of the next update will be chosen randomly instead of sequentially." | `[CITED: core.telegram.org/bots/api#update]` |
| F10 | `my_chat_member` | "The bot's chat member status was updated in a chat. For private chats, this update is received only when the bot is blocked or unblocked by the user." `ChatMemberUpdated` fields: `chat`, `from`, `date`, `old_chat_member`, `new_chat_member` | `[CITED: same]` |
| F11 | `ChatMember` statuses | "creator", "administrator", "member", "restricted", "left", "kicked" (six types) | `[CITED: core.telegram.org/bots/api#chatmember]` |
| F12 | `deleteWebhook` | "Use this method to remove webhook integration if you decide to switch back to getUpdates. Returns True on success." `drop_pending_updates`: "Pass True to drop all pending updates" | `[CITED: core.telegram.org/bots/api#deletewebhook]` |
| F13 | `getMe` / `User` | `username` (optional), `can_join_groups`, `can_read_all_group_messages` ("True, if privacy mode is disabled for the bot. Returned only in getMe") | `[CITED: core.telegram.org/bots/api#user]` |
| F14 | `sendMessage` `text` | "Text of the message to be sent, 1-4096 characters after entities parsing" | `[CITED: core.telegram.org/bots/api#sendmessage]` |
| F15 | `sendMessage` `message_thread_id` | "Unique identifier for the target message thread (topic) of a forum; for forum supergroups and private chats of bots with forum topic mode enabled only" | `[CITED: same]` |
| F16 | No idempotency on `sendMessage` | The parameter table has `chat_id`, `message_thread_id`, `text`, `parse_mode`, `entities`, `link_preview_options`, `disable_notification`, `protect_content`, `reply_parameters`, `reply_markup`, …; **no idempotency / dedupe key** | `[CITED: same]` |
| F17 | `link_preview_options` | `LinkPreviewOptions.is_disabled`: "True, if the link preview is disabled" | `[CITED: core.telegram.org/bots/api#linkpreviewoptions]` |
| F18 | HTML parse mode | "All `<`, `>` and `&` symbols that are not a part of a tag or an HTML entity must be replaced with the corresponding HTML entities (`<` with `&lt;`, `>` with `&gt;` and `&` with `&amp;`)." "All numerical HTML entities are supported." "The API currently supports only the following named HTML entities: `&lt;`, `&gt;`, `&amp;` and `&quot;`." Tags: `<b>`/`<strong>`, `<i>`/`<em>`, `<u>`/`<ins>`, `<s>`/`<strike>`/`<del>`, `<tg-spoiler>`, `<a href>`, `<code>`, `<pre>`, `<blockquote>`, … "Only the tags mentioned above are currently supported." | `[CITED: core.telegram.org/bots/api#html-style]` |
| F19 | `Message.message_thread_id` | "Unique identifier of a message thread or forum topic to which the message belongs; for supergroups and private chats only". `is_topic_message`: "True, if the message is sent to a topic in a forum supergroup or a private chat with the bot" | `[CITED: core.telegram.org/bots/api#message]` |
| F20 | `Message.from` | "… if the message was sent on behalf of a chat, the field contains a fake sender user in non-channel chats" (anonymous admins) | `[CITED: same]` |
| F21 | `Chat` | `type`: "private", "group", "supergroup" or "channel"; `id` up to 52 significant bits; `is_forum`: "True, if the supergroup chat is a forum (has topics enabled)" | `[CITED: core.telegram.org/bots/api#chat]` |
| F22 | Deep links | "A-Z, a-z, 0-9, _ and - are allowed." "The parameter can be up to 64 characters long." "We recommend using base64url …". Private: `https://t.me/your_bot?start=airplane` → the bot gets `/start airplane`. Group: `startgroup` lets the user pick a group; the update "will contain text in the form: /start@your_bot spaceship" | `[CITED: core.telegram.org/bots/features#deep-linking]` |
| F23 | Privacy mode | Default on. In groups the bot sees "Commands explicitly meant for them (e.g., /command@this_bot)", "General commands (e.g. /start) if the bot was the last bot to send a message to the group", replies to its messages; regardless of privacy mode: "All service messages", "All messages from private chats". Disabling needs the bot re-added. Admin bots see everything | `[CITED: core.telegram.org/bots/features#privacy-mode]` |
| F24 | Rate limits | "In a single chat, avoid sending more than one message per second." "In a group, bots are not be able to send more than 20 messages per minute." "~30 messages per second" bulk; over the limit → 429 | `[CITED: core.telegram.org/bots/faq]` |
| F25 | No long polling with a webhook | "it's not possible to get updates via long polling while an outgoing Webhook is set." | `[CITED: core.telegram.org/bots/faq]` |
| F26 | Two pollers | 409 `Conflict: terminated by other getUpdates request; make sure that only one bot instance is running` | `[CITED: community reports, e.g. community.home-assistant.io/t/…/177544, dev.to/endykaufman/…-22g8]` (not in the official docs) |
| F27 | Request form | `https://api.telegram.org/bot<token>/METHOD_NAME`, GET or POST, `application/json` accepted | `[CITED: core.telegram.org/bots/api#making-requests]` |
| F28 | 403 descriptions | `Forbidden: bot was blocked by the user`, `Forbidden: user is deactivated`, `Forbidden: bot was kicked from the group chat`, `Forbidden: bot is not a member of the supergroup chat`, `Forbidden: bot can't initiate conversation with a user` | `[ASSUMED]` (training knowledge; F1 says descriptions/codes may change, so the design keys on the 403 status only) |
| F29 | 4096 counted in UTF-16 units | Third-party sources disagree (UTF-16 units vs characters, one claims bytes) | `[ASSUMED]` → design measures **UTF-16 code units of the visible text** with a 4000 budget, which is safe under the UTF-16 and code-point readings. A live probe at UAT settles it (A11) |
| F30 | Bot API version | Latest entry in Recent changes: "Bot API 10.3", "August 24, 2026" | `[CITED: core.telegram.org/bots/api]` |

**Reachability:** `api.telegram.org` answered from the dev machine this session (HTTP 302 on `/`, and the 401/404 probes above). The DigitalOcean droplet was not probed (no ssh without a deploy request). The lead says Telegram works for the team. The worker's first `getMe` in production is the live check (Validation Architecture, UAT). Recipients in Russia may need a VPN: "sent" never means "seen". The bell is canonical (PITFALLS P11).

## Architecture Patterns

### System Architecture Diagram

```
                      (request path: UNCHANGED)
 REST / MCP / CLI / worker GitHub inbox ──► ticket_service / comment_service / github_service
                                              │  log_event / notify_user (only writers)
                                              ▼
                                       notifications (bell)  ◄── UI bell reads (unchanged)
                                              │ id > notify_watermark (AUTOINCREMENT ids, A2)
 ┌──────────────────────────── worker tick (every WORKER_TICK_SECONDS) ───────────────────────────┐
 │ inbox → mail outbox → [telegram] → ensure_current → jobs → heartbeat                            │
 │                        │                                                                        │
 │   (only with TELEGRAM_BOT_TOKEN; each sub-step try/except, logs a code, never fails the tick)   │
 │   1. poll:   getUpdates(offset, timeout, allowed_updates=[message, my_chat_member]) ──► Telegram │
 │              (no session) ──► ONE txn: bind/unlink/team-bind/migrate + new offset ──► commit    │
 │              ──► best-effort replies (/start ok, expired, /stop, help), capped per tick          │
 │   2. fanout: ONE short txn: read notifications > watermark (batch) ──► filter                    │
 │              reason ∈ {assigned*, mention, review_requested, blocked_on_you, report_reminder}    │
 │              (*assigned only for CREATE/ASSIGNEE_CHANGE that added the user, A1)                 │
 │              user active, non-system, linked, notify on, notice younger than MAX_AGE             │
 │              ──► INSERT OR IGNORE outbound_telegram(dm, dedupe "n:<id>", not_before) ──► wm      │
 │              (without a token: only advance the watermark)                                      │
 │   3. send:   [txn1] pick the next due chat (dm digest) or next team_report part, claim lease     │
 │              ──► [no txn] sendMessage(HTML, link previews off, thread id for topics)            │
 │              ──► [txn2] record: sent | retry+backoff | 429 hold-all | 403 unlink/broken |        │
 │                  migrate → update team_chat_id + retry | 401 hold | 400 permanent               │
 └─────────────────────────────────────────────────────────────────────────────────────────────────┘
 REST POST /telegram/link ──► token (hash stored) ──► https://t.me/<cached bot>?start=<token> ──► user taps Start
 REST POST /reports/team/telegram {confirm} ──► telegram_format.split ──► team_report rows ──► step 3
 MCP post_team_report(cycle, confirm) ──► same service
```

### Recommended Project Structure

```
api/src/
├── integrations/telegram_client.py   # httpx client, classify(), TgResult; maybe(settings) yields None without a token
├── integrations/telegram_format.py   # PURE: escape, dm_line, digest, split_report, render parts, u16()
├── services/telegram_service.py      # link tokens, me/notify/unlink, team chat token/unbind/status,
│                                     #   update handlers (DB part), fan-out selection, claim/record,
│                                     #   post_team_report preview/confirm, counts for /github/status
├── worker/telegram.py                # poll_step, fanout_step, send_step, in-memory hold, startup getMe/deleteWebhook
├── api/v1/telegram.py                # /telegram/* routes (+ include in api/v1/__init__.py)
├── schemas/telegram.py
└── models/telegram.py                # TelegramLinkToken, TelegramState, OutboundTelegram
```

(Claude's Discretion allows other names. `integrations/telegram_format.py` sits in `integrations/` because both the worker and the services import it and it has no I/O. `services/` may import it; only `worker/` may import `telegram_client`, see the layering test.)

### Pattern 1: The client (sibling of `resend_client.py`)

**What:** one `httpx.AsyncClient` whose `base_url` carries the token (`https://api.telegram.org/bot<token>/`). `httpx` enforces the trailing slash, and `post("sendMessage")` merges to `…/bot<token>/sendMessage` (probed). A call never raises for an HTTP answer: it returns a `TgResult` with a short, secret-free code.

```python
# Source: pattern of api/src/integrations/resend_client.py (read this session); Bot API F1-F3, F27
Outcome = Literal["ok", "retry", "ambiguous", "throttled", "forbidden", "migrated",
                  "conflict", "hold", "permanent"]

@dataclass(frozen=True)
class TgResult:
    outcome: Outcome
    error: str = ""               # "http_403", "timeout", "transport", "read_timeout", never a description
    retry_after: int | None = None
    migrate_to: int | None = None
    result: Any = None            # the parsed `result` when ok

def classify(response: httpx.Response) -> TgResult:
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get("ok") is True:
        return TgResult("ok", result=data.get("result"))
    status = response.status_code
    code = data.get("error_code") if isinstance(data, dict) and type(data.get("error_code")) is int else status
    params = data.get("parameters") if isinstance(data, dict) and isinstance(data.get("parameters"), dict) else {}
    err = f"http_{code}"
    if type(params.get("migrate_to_chat_id")) is int:
        return TgResult("migrated", err, migrate_to=params["migrate_to_chat_id"])
    if code == 429:
        ra = params.get("retry_after")
        return TgResult("throttled", err, retry_after=ra if type(ra) is int and ra > 0 else 5)
    if code in (401, 404):          # F2: revoked token / malformed token path
        return TgResult("hold", err)
    if code == 403:
        return TgResult("forbidden", err)
    if code == 409:                 # another poller or a webhook (F7, F26)
        return TgResult("conflict", err)
    if status >= 500 or code >= 500:
        return TgResult("retry", err)
    if 400 <= code < 500:
        return TgResult("permanent", err)
    return TgResult("retry", err)   # 1xx/3xx: redirects are never followed

class TelegramClient:
    def __init__(self, token: str, *, transport=None, api_base: str = "https://api.telegram.org"):
        logging.getLogger("httpx").setLevel(logging.WARNING)      # httpx logs request.url at INFO
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        self._http = httpx.AsyncClient(
            base_url=f"{api_base.rstrip('/')}/bot{token}/", timeout=TIMEOUT_SECONDS,
            transport=transport, follow_redirects=False,
            headers={"User-Agent": "ulbi-tracker", "Content-Type": "application/json"},
        )
    def __repr__(self) -> str:
        return "TelegramClient()"

    async def call(self, method: str, payload: dict[str, Any], *, read_timeout: float | None = None) -> TgResult:
        try:
            resp = await self._http.post(method, json=payload,
                                         timeout=None if read_timeout is None else httpx.Timeout(TIMEOUT_SECONDS, read=read_timeout))
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            return TgResult("retry", "connect")       # never reached Telegram: safe to resend
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError, httpx.ReadError):
            return TgResult("ambiguous", "read")      # may have been delivered (F16: no idempotency)
        except httpx.TransportError:
            return TgResult("retry", "transport")
        return classify(resp)
```

`maybe(settings)` yields `None` when `TELEGRAM_BOT_TOKEN` is empty, like `ResendClient.maybe`. A production guard should refuse a `TELEGRAM_API_BASE` other than `https://api.telegram.org` when `ENVIRONMENT=production`, so the test seam can never send the token to another host (security, A27).

### Pattern 2: Worker wiring (keep `tick()` backward compatible)

`loop.tick(…, telegram: TelegramClient | None = None)` adds one step named `"telegram"` after `"outbox"`, which runs `poll → fanout → send` under one `TELEGRAM_STEP_DEADLINE_SECONDS` budget (15 s). Each sub-step is in its own `try/except Exception` that logs `"telegram %s failed: %s"` with the step name and `type(exc).__name__` only. It never logs `exc` text and never uses `log.exception`, because a traceback could hold a `Request` repr. A failing Telegram sub-step does **not** set `ok=False` (D-27). `main()` opens `TelegramClient.maybe(settings)` next to the GitHub and Resend clients, logs only `"telegram: on"` or `"telegram: off (no TELEGRAM_BOT_TOKEN)"`, and pins the loggers.

Existing tests call `tick(now=…, session_factory=…, client=…, stop=…, mailer=…)`. The new keyword defaults to `None`, so they keep passing. The fan-out still runs without a client and only advances the watermark (D-26).

Worst-case tick time: mail ≤ 20 s + Telegram ≤ 15 s + inbox + jobs (which have their own keepalive). That stays under the 60 s heartbeat.

### Pattern 3: The poller (one `getUpdates` per tick)

```python
# Source: Bot API F4-F10, F22-F23; CONTEXT D-14, D-15, D-17
async def poll_step(session_factory, client, *, now, stop) -> None:
    if not _state.webhook_cleared:                           # once per process, retried until it succeeds
        r = await client.call("deleteWebhook", {"drop_pending_updates": False})
        _state.webhook_cleared = r.outcome == "ok"
    if _state.getme_due(now):                                # at start, then daily (D-16)
        me = await client.call("getMe", {})
        async with session_factory() as db:
            await telegram_service.record_bot_identity(db, me, now=now)   # 401/404 → bot_username = NULL
            await db.commit()
    async with session_factory() as db:                      # read the offset, then close the session
        offset = await telegram_service.poll_offset(db, now=now)          # None after 7 days idle (A6)
        await db.rollback()
    payload = {"timeout": POLL_TIMEOUT, "allowed_updates": ["message", "my_chat_member"]}
    if offset is not None:
        payload["offset"] = offset
    r = await client.call("getUpdates", payload, read_timeout=POLL_TIMEOUT + 10)
    if r.outcome == "conflict":
        _log_conflict_hourly(); _state.webhook_cleared = False; return      # F7/F26
    if r.outcome != "ok" or not isinstance(r.result, list):
        return
    async with session_factory() as db:                      # ONE txn: every binding + the new offset
        replies = await telegram_service.apply_updates(db, r.result, now=now)
        await db.commit()
    for reply in replies[:MAX_REPLIES_PER_TICK]:             # best effort, after the commit (D-14)
        if stop.is_set(): break
        await client.call("sendMessage", reply.payload())    # outcome ignored, never logged with text
```

`apply_updates` rules (all inside the one transaction):
- Parse each update with lenient pydantic models. An update it cannot parse or does not handle still moves the offset (`max(update_id) + 1`). Unknown types can arrive briefly (F6).
- **Private `/start <token>`** (regex `^/start(?:@(\w+))?(?:\s+([A-Za-z0-9_-]{1,64}))?\s*$`). Require `chat.type == "private"` **and** `chat.id == from.id` (A18). Then look up `sha256(token)` among `user_link` tokens that are live (`used_at`/`superseded_at` NULL, `expires_at > now`) and owned by an active, non-system user. Clear any other user's binding to this chat, then bind (`telegram_chat_id`, `telegram_username = from.username`, `telegram_linked_at`, `telegram_notify = true`), consume the token and supersede the others. Reply with the D-15 text.
- **`/stop`**: unlink the user bound to this chat. **`/start` without a token, `/help`, anything else in private**: help reply. Never echo the input. At most one reply per chat per batch.
- **`my_chat_member` in private with `new_chat_member.status == "kicked"`** (F10: received only on block/unblock): unlink, no reply. `member` (unblock) does not relink.
- **Group `/start@<bot> <token>`** (from `startgroup`, F22) **or `/bindchat@<bot> <token>`** (A3): bind the team chat only if the token is a live `team_chat` token issued to a user who is still an active lead, `from.id` equals that lead's linked `telegram_chat_id`, and `chat.type ∈ {group, supergroup}`. `team_thread_id = message_thread_id if is_topic_message else None` (A4). On any failed check: no reply (no oracle, D-17). A `@<other_bot>` suffix is ignored.
- **Group service message with `migrate_to_chat_id`** where `chat.id == team_chat_id` → set `team_chat_id = migrate_to_chat_id` (service messages arrive whatever the privacy mode, F23). This complements the 400 `migrate_to_chat_id` path in the sender.
- **`my_chat_member` for the team chat with `left`/`kicked`** → keep the binding, mark it broken (`last_error = "bot_removed"`, D-19).

`POLL_TIMEOUT`: see A5 (recommend `1`; `0` also works).

### Pattern 4: Link tokens

```python
# Source: pattern of services/auth_link_service.py (hash-only storage); CONTEXT D-02, D-24
token = secrets.token_urlsafe(24)                    # 32 chars of [A-Za-z0-9_-] (probed), ≤ 64 (F22)
row = TelegramLinkToken(user_id=actor.id, purpose="user_link",
                        token_hash=hashlib.sha256(token.encode()).hexdigest(),
                        created_at=now, expires_at=now + timedelta(minutes=30))
# supersede: UPDATE telegram_link_tokens SET superseded_at=now
#            WHERE user_id=:u AND purpose=:p AND used_at IS NULL AND superseded_at IS NULL
# rate limit (D-24, 10/hour per user): COUNT(*) of this user's user_link rows with created_at > now-1h,
#            counted in the DB like VERIFY_RESEND_PER_USER_HOUR (survives api restarts) → 429 rate_limited
url = f"https://t.me/{bot_username}?start={token}"   # returned once, never logged, never stored raw
command = f"/bindchat@{bot_username} {token}"        # team_chat purpose (A3)
startgroup_url = f"https://t.me/{bot_username}?startgroup={token}"
```

### Pattern 5: Fan-out from the bell (D-05, fixed by A1 and A2)

```python
# Source: event_logger._recipients_for (read this session) proves `assigned` is per-event, not per-assignment
TELEGRAM_REASONS = {"assigned", "mention", "review_requested", "blocked_on_you", "report_reminder"}

def wants_dm(note: Notification, event: ActivityEvent | None) -> bool:
    if note.reason not in TELEGRAM_REASONS:
        return False
    if note.reason != "assigned":
        return True
    if event is None:
        return False
    p = event.payload_json or {}
    if event.kind == "CREATE":
        return note.user_id in (p.get("assignees") or [])
    if event.kind == "ASSIGNEE_CHANGE":
        return note.user_id in set(p.get("to") or []) - set(p.get("from") or [])
    return False        # a status change, comment or edit on a ticket you own: bell only

async def fanout(db, *, now, enabled: bool) -> int:
    state = await telegram_service.state(db)                 # get-or-create row id=1 (tests use create_all)
    rows = (await db.execute(
        select(Notification, ActivityEvent, User)
        .outerjoin(ActivityEvent, ActivityEvent.id == Notification.event_id)
        .join(User, User.id == Notification.user_id)
        .where(Notification.id > state.notify_watermark)
        .order_by(Notification.id).limit(FANOUT_BATCH))).all()
    for note, event, user in rows:
        if (enabled and wants_dm(note, event) and user.is_active and not user.is_system
                and user.telegram_chat_id is not None and user.telegram_notify
                and note.created_at > now - settings.TELEGRAM_DM_MAX_AGE):
            body = await telegram_format_inputs(db, note, event)   # title, key, actor name, excerpt
            db.execute(sqlite_insert(OutboundTelegram).values(
                kind="dm", user_id=user.id, notification_id=note.id, dedupe_key=f"n:{note.id}",
                body_html=telegram_format.dm_line(body), status="pending", attempts=0,
                not_before=telegram_service.dm_not_before(db, user.id, now), created_at=now,
            ).on_conflict_do_nothing(index_elements=["dedupe_key"]))
        state.notify_watermark = note.id
    await db.flush()     # the worker commits
```

Notes:
- `MAX_AGE` is checked **only here**, against `notifications.created_at`. A row held overnight by quiet hours is 11 h old at send time and must still go (Pitfall 18).
- The mention excerpt: read `Comment.body_md` by `payload.comment_id` (up to 300 chars, cut on a word boundary, D-08). Fall back to `payload.excerpt` (120 chars) when the comment is gone.
- Actor name: `event.actor_id` → `User.name`. The `github` system user reads "GitHub".
- With A2 in place, ids are never reused, so `id > watermark` is exact. Without A2, add the clamp `state.notify_watermark = min(state.notify_watermark, MAX(notifications.id))` at the start of every run (fallback only, it leaves a one-tick race).

### Pattern 6: The sender (mirror of `worker/outbox.py`)

**What:** claim and commit, send with no session, record and commit. Only `ok` and `permanent` continue to the next unit. Every provider-wide answer ends the step (WR-03 rule of the mail outbox).

Per unit:
1. **[txn1]** If an in-memory hold is active (`_hold_until`, from 429 or 401), return. Otherwise pick the next unit:
   - a **team_report** part that is due (`status = pending`, `not_before <= now`), only when every earlier part of the same posting is `sent` and the last group send was ≥ 3 s ago (D-10). The chat comes from `telegram_state` (`team_chat_id`, `team_thread_id`), read **now**, not stored per row.
   - else the **chat** with the oldest due `dm` row. Re-check the user: still active, linked and notify on, else mark that user's rows `skipped`. Re-check quiet hours (D-11): if `now` is inside the window, set `not_before = window end` and continue. Re-check the per-chat interval (`last dm sent_at + TELEGRAM_DM_MIN_INTERVAL_SECONDS`). Then claim **all** due rows of that chat (up to the digest cap): `status = sending`, `lease_until = now + CLAIM_LEASE`, `attempts + 1`, and snapshot plain values.
   - Commit.
2. **[no txn]** Build one message (`telegram_format.digest(lines, more=n)` keeps the message under the budget, A12) and `sendMessage({chat_id, text, parse_mode: "HTML", link_preview_options: {is_disabled: true}, message_thread_id?})`, cut off by `asyncio.timeout(10)`.
3. **[txn2]** Record for every claimed row:
   - `ok` → `sent`, `sent_at`, `body_html = NULL`.
   - `throttled` → return the attempt, `not_before = now + retry_after`, set `_hold_until` (provider-wide, D-12), end the step.
   - `forbidden` → `dm`: `skipped`, unlink the user (clear `telegram_chat_id`, keep `telegram_handle`), log `"telegram: user <id> unlinked: blocked (http_403)"`. `team_report`: `failed`, `telegram_state.last_error = "http_403"` (broken), the remaining parts of that posting `failed` (`previous_part_failed`).
   - `migrated` → `team_chat_id = migrate_to`, return the attempt, due now (D-12).
   - `hold` (401/404) → return the attempt, keep the body, `_hold_until = now + 5 min`, end the step (D-12).
   - `retry` (5xx, connect) → backoff 30 s, 2 min, 10 min, 30 min, then `failed` after 5 attempts (D-12).
   - `ambiguous` (read timeout after the request went out) → `dm`: treat as `retry` (a rare duplicate DM is acceptable). `team_report`: `failed` with `unknown_outcome`, shown to the lead, who may post again (A7, A15).
   - `permanent` → `failed`, body nulled.
   - A `sending` row whose `lease_until` passed belongs to a crashed worker: `dm` back to `pending` (attempt counted), `team_report` → `failed: unknown_outcome` (A8).

The cap is `TELEGRAM_SENDS_PER_TICK` (10) messages, plus the shared step deadline. `stop` is checked between units.

### Pattern 7: Rendering and splitting (pure, `integrations/telegram_format.py`)

**Escaping:** `esc(s) = html.escape(s, quote=False)` for text, and `attr(s) = html.escape(s, quote=False).replace('"', "&quot;")` for `href` values. Do not use the default `quote=True`: it emits `&#x27;` for `'`. Telegram says "All numerical HTML entities are supported", but whether hex is included is not stated. `quote=False` avoids the question (probed: `html.escape("'")` → `&#x27;`).

**Length:** measure the **visible** text (what remains after entity parsing). Our only tags are `<b>` and `<a href="…">`, and every user string is escaped, so the visible text is exactly the plain text before escaping. `u16(s) = len(s.encode("utf-16-le")) // 2`. Budget is `TELEGRAM_TEXT_BUDGET = 4000` (margin under 4096, F14/F29).

**Splitter (fuzzed this session, 3000 random reports with Cyrillic, emoji, `<>&"'`, tabs and sections up to 4500 characters: every part ≤ 4096 UTF-16 units, the visible text of the HTML equals the plain preview, balanced tags, no content lost):**

```python
# Source: prototype run this session (scratchpad tgproto/fmt.py); D-21 rules
@dataclass(frozen=True)
class Line:
    text: str
    bold: bool = False

HEADS = {report_format.HEAD_DONE, report_format.HEAD_PLANNED, report_format.HEAD_PROBLEMS}

def split_report(header: str, blocks: list[str], budget: int = TELEGRAM_TEXT_BUDGET) -> list[list[Line]]:
    """Takes the STRUCTURED report (A9), never re-parses team_text (sections may hold blank lines)."""
    if not blocks:
        return []
    room = budget - u16("(99/99)\n")                       # reserve the numbering prefix
    units = [[Line(header, True)]] + [
        [Line(t, bold=(i == 0) or t in HEADS) for i, t in enumerate(b.split("\n"))] for b in blocks]
    parts, cur = [], []
    size = lambda ls: sum(u16(l.text) for l in ls) + max(len(ls) - 1, 0)
    def flush():
        nonlocal cur
        while cur and cur[-1].text == "": cur.pop()
        if cur: parts.append(cur)
        cur = []
    for unit in units:                                      # 1. member-block boundaries
        sep = [Line("")] if cur else []
        if size(cur + sep + unit) <= room:
            cur = cur + sep + unit; continue
        flush()
        if size(unit) <= room:
            cur = list(unit); continue
        for line in unit:                                   # 2. line boundaries
            for piece in (cut_line(line, room) if u16(line.text) > room else [line]):  # 3. A10
                if size(cur + [piece]) > room: flush()
                cur.append(piece)
    flush()
    return parts

def cut_line(line: Line, room: int) -> list[Line]:
    """A single line longer than the budget: cut at the last space before it, else by code point."""
    ...  # binary search for the longest prefix with u16 <= room; prefer rfind(" ") past room//2

def render(parts) -> list[tuple[str, str]]:
    """(plain text exactly as Telegram shows it, HTML to send); every part after the first starts '(k/n)'."""
    n = len(parts)
    out = []
    for k, lines in enumerate(parts, 1):
        ls = ([Line(f"({k}/{n})")] if k > 1 else []) + lines
        plain = "\n".join(l.text for l in ls)
        html_ = "\n".join(f"<b>{esc(l.text)}</b>" if l.bold and l.text else esc(l.text) for l in ls)
        out.append((plain, html_))
    return out
```

Invariant to assert in tests: `report_format.render_team_text(header, blocks) == team_report.team_text`, so Copy and Post agree (D-21).

**DM line** (D-08; wording is Claude's discretion): `<b>{reason words}</b> · <a href="{PUBLIC_UI_URL}/tickets/UL-42">UL-42</a> {esc(title)} — {esc(actor)}`. The mention adds `\n“{esc(excerpt)}”`. `review_requested` and `blocked_on_you` add the PR number and the state words of `describeEvent`. The report reminder is `<b>Friday report</b> · Your report for {cycle} isn't submitted yet. <a href="{PUBLIC_UI_URL}/report">Open it</a>`. The ticket path is `/tickets/UL-42` `[VERIFIED: ui/src/shared/const/router.ts:19 "ticket: '/tickets/:ref'" and :50-51 "getRouteTicket = (ref: number | string) => \`/tickets/${typeof ref === 'number' ? formatTicketKey(ref) : ref}\`"]`. `PUBLIC_UI_URL` on the box is `https://<host>` `[VERIFIED: deploy/scripts/remote-install.sh:38 "PUBLIC_UI_URL=https://$PUBLIC_HOST"]`.

**Digest:** one line per row, joined, with a header (`<b>Ulbi Tracker · {n} updates</b>`) only when n ≥ 2. At most 10 lines, **and** stop adding lines once the next one would cross the budget (10 mentions of 300 characters plus titles can exceed 4096, A12). Then `…and {rest} more in the tracker` linking `PUBLIC_UI_URL`. Visible length of a stored `body_html` = `html.unescape(re.sub(r"<[^>]+>", "", body_html))`. This is safe because every `<` that came from user text was escaped.

### Pattern 8: The two new reasons (D-07)

**`blocked_on_you`:** `_git_link_event` has one hard-coded reason, `[VERIFIED: api/src/services/github_service.py:508 "only = {u.id: \"watching\" for u in ticket.assignees or []} if notify_assignees else None"]`. Change `"watching"` to `"blocked_on_you"` (every `notify_assignees=True` caller is a D-17 notice: CI `failure` at :1312 and in `apply_pr_snapshot`, review `changes_requested` at :1395). Add `"blocked_on_you": 2` and shift `assigned` and `watching`, keeping the order `mention < review_requested < blocked_on_you < assigned < watching` in `REASON_RANK` `[VERIFIED: api/src/services/event_logger.py:33 "REASON_RANK: dict[str, int] = {\"mention\": 0, \"review_requested\": 1, \"assigned\": 2, \"watching\": 3}"]`. Update the four assertions in `test_github_scenarios.py` (:614, :635, :693, :741 expect `"watching"`). `notifications.reason` is `String(20)` with no CHECK on event rows, so no migration is needed (`"blocked_on_you"` is 14 characters).

**`review_requested`:** the parser accepts the action `[VERIFIED: api/src/services/github_parser.py:561-575 PR_ACTIONS includes "review_requested", "review_request_removed"]`, but `PrSnapshot` carries no `action`, only `requested_reviewers`. So the producer goes in `apply_pr_snapshot` as a **diff** (A16). Inside the per-ticket loop it already computes `base` (prev or sibling) and stores `reviewer_entries(snap.requested_reviewers, base.requested_reviewers_json …)`. A reviewer in `snap.requested_reviewers` who is not in `base.requested_reviewers_json` (numeric id first, then login ignoring case) is new. For each ticket with new reviewers, while the PR is `open` and the snapshot is not stale (stale snapshots already `return {}`), map each new reviewer read-only with the `_authors` rule: `github_user_id`, else `github_login` unbound or equal. Never `resolve_actor`, which binds ids and captures unmapped accounts. Skip the system user and inactive users. Then write one `GIT_LINK` event with `payload {"change": "review_requested", "kind": "pr", "pr", "repo", "ref", "title", "source": "github", "delivery_id"}` and `only_recipients={uid: "review_requested" for uid in mapped}`. The actor is excluded by `log_event`. Team reviewers never appear in `requested_reviewers` (they are `requested_teams`), so D-07's "team reviewers ignored" holds without code. Why a diff: replays and equal-second redeliveries find the reviewer already stored and stay silent, and a missed webhook recovered by the nightly reconcile still notifies (late, then held by quiet hours).

UI: `describeGitLink` gains `case 'review_requested': return pr ? \`PR #${pr}: review requested\` : fallback`, and `NotificationReason` gains `'blocked_on_you'` (UI-SPEC owns the tags).

### Pattern 9: Posting the team report

```python
# Source: report_service.team_report (read this session); CONTEXT D-20..D-23
async def post_team_report(db, *, actor, cycle_ref: str, confirm: bool, now) -> PostPreview | PostQueued:
    require_lead(actor)                                       # first, before anything (authz rule)
    if not telegram_enabled(): raise ServiceUnavailableError("telegram_unavailable", …)
    state = await state_row(db)
    if state.team_chat_id is None: raise ConflictError("team_chat_not_bound", …)
    team = await report_service.team_report(db, actor=actor, cycle_ref=cycle_ref, now=now)
    if not team.blocks: raise UnprocessableError("nothing_to_post", …)
    parts = telegram_format.render(telegram_format.split_report(team.header, team.blocks))
    sha = hashlib.sha256(team.team_text.encode()).hexdigest()
    existing = await rows_for(db, cycle=team.cycle.key, sha=sha)        # dedupe "r:<cycle>:<sha>:<k>"
    if not confirm:
        return PostPreview(parts=[(plain, u16(plain)) for plain, _ in parts], chat_title=…, submitted=…, expected=…,
                           already_posted=existing_summary(existing))
    if existing and not any(r.status == "failed" for r in existing):
        raise ConflictError("already_posted", …, extra={"posted_at": …, "posted_by": …})
    # insert parts (INSERT OR IGNORE on dedupe_key), or re-queue failed parts with a fresh body (A15)
    ...
    return PostQueued(queued=len(parts), chat_title=state.team_chat_title)
```

`report_service.TeamReport` gains `header: str` and `blocks: list[str]` (it already computes both before calling `render_team_text`, `[VERIFIED: api/src/services/report_service.py:718-722 "blocks = [latest[u.id].rendered_text for u in roster + leads if u.id in latest]" … "team_text = report_format.render_team_text(report_format.team_header(cycle.key, first_day, last_day), blocks)"]`). The MCP tool `post_team_report(cycle="current", confirm=False)` in `mcp_server/tools/reports.py` calls the same service after `_actor(db)`, wraps every part's text in `untrusted()`, uses `ToolAnnotations(destructive_hint=False, idempotent_hint=False)` (Claude's call), and commits. Also update the `team_report` tool docstring ("The tracker never posts this text anywhere" stops being true) and the CLAUDE.md line "The tracker never posts the report".

### Pattern 10: Migration 0016 (nominal)

```python
# Source: style of alembic/versions/0015_signin.py (read this session)
revision = "0016"; down_revision = "0015"
def upgrade() -> None:
    op.add_column("users", sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("telegram_username", sa.String(length=32), nullable=True))
    op.add_column("users", _ts("telegram_linked_at", nullable=True))
    op.add_column("users", sa.Column("telegram_notify", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_index("uq_users_telegram_chat_id", "users", ["telegram_chat_id"], unique=True)  # NULLs never collide in SQLite
    op.create_table("telegram_link_tokens", …,
        sa.CheckConstraint("purpose IN ('user_link', 'team_chat')", name="ck_telegram_link_tokens_purpose"),
        sa.UniqueConstraint("token_hash", name="uq_telegram_link_tokens_token_hash"))
    op.create_table("telegram_state", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False), …,
        sa.CheckConstraint("id = 1", name="ck_telegram_state_one_row"))
    op.create_table("outbound_telegram", …,  # notification_id: plain Integer, NO FK (A2)
        sa.CheckConstraint("kind IN ('dm', 'team_report')", name="ck_outbound_telegram_kind"),
        sa.CheckConstraint("status IN ('pending', 'sending', 'sent', 'failed', 'skipped')", name="ck_outbound_telegram_status"),
        sa.UniqueConstraint("dedupe_key", name="uq_outbound_telegram_dedupe_key"))
    op.create_index("ix_outbound_telegram_status_not_before", "outbound_telegram", ["status", "not_before"])
    # A2: ids of notifications never reused (rows, CHECK, indexes and FK cascades survive, as in 0012/0015)
    with op.batch_alter_table("notifications", recreate="always",
                              table_kwargs={"sqlite_autoincrement": True}) as b:
        pass
    op.execute("INSERT INTO telegram_state (id, update_offset, notify_watermark) "
               "SELECT 1, NULL, COALESCE(MAX(id), 0) FROM notifications")
```

The model gets `__table_args__ = (CheckConstraint(…), {"sqlite_autoincrement": True})`. Alembic batch `table_kwargs` exists `[VERIFIED: api/.venv alembic/operations/base.py:248 "table_kwargs: Mapping[str, Any] = util.immutabledict()"]`. A probe this session showed that a deleted top id is reused without AUTOINCREMENT (`max(id)` 3 → new row 3) and not with it (new row 4, even after copying explicit ids). The downgrade drops the three tables, the index and the four columns (SQLite ≥ 3.35 drops in place), and rebuilds `notifications` without AUTOINCREMENT. Bump `HEAD` in `test_migrations.py`. Add an assertion that `sqlite_master.sql` for `notifications` contains `AUTOINCREMENT` and that `telegram_state` holds one row with the watermark equal to `MAX(notifications.id)`.

### Anti-Patterns to Avoid

- **Inserting outbox rows inside `log_event`/`notify_user`:** forbidden by D-05 (a Telegram bug would fail tracker writes).
- **Keying the fan-out on `reason` alone:** spams assignees (A1).
- **Storing the chat id on outbox rows:** a supergroup migration or a relink would strand pending rows. Read it at claim time.
- **Re-parsing `team_text` by `"\n\n"`:** breaks on sections with blank lines (A9).
- **`log.exception` around Telegram calls or `str(exc)` of httpx errors:** tracebacks and reprs can carry the URL, and the URL carries the token.
- **Replying in a group on a failed bind:** an oracle for token guessing (D-17).
- **A plain `/bindchat <token>` in a privacy-mode group:** the bot never sees it unless it was the last bot to speak (F23). Always `/bindchat@<bot>`.
- **Using `httpx2` or mixing its `MockTransport` with `httpx`.**
- **A second poller (lifespan task, a CLI command, a dev laptop on the prod token):** 409s and lost updates (F26).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HTML escaping | a custom replacer / allow-list sanitizer | `html.escape(s, quote=False)`; we never pass user markup through | Telegram needs exactly `<`, `>`, `&` (F18) |
| UTF-16 length | manual surrogate counting | `len(s.encode("utf-16-le")) // 2` | Exact and simple |
| Random tokens | `uuid4`, `random` | `secrets.token_urlsafe(24)` + `hashlib.sha256` | The repo's link-token standard |
| Quiet-hours time math | UTC offsets by hand | `zoneinfo.ZoneInfo(settings.TEAM_TZ)` + `datetime.combine(…, tzinfo=tz)` | DST-correct; `TEAM_TZ` already validated |
| Retry/backoff/lease bookkeeping | a new scheme | the `email_service` shape (`CLAIM_LEASE`, `BACKOFF`, `_return_attempt`, `fail`) | Proven, tested, reviewed in 5.1 |
| Scheduled daily `getMe` | a new scheduler | an in-memory "due" check in the poll step (or a `JOBS` entry) | CLAUDE.md: no new scheduler |
| Bot framework | `python-telegram-bot` / `aiogram` | 4 methods over `httpx` (`getMe`, `deleteWebhook`, `getUpdates`, `sendMessage`) | Brief forbids them; they own the loop and logging |
| Property testing | adding `hypothesis` | seeded `random.Random` loops (as prototyped) | No new dependency |

**Key insight:** the hard parts here are idempotence and secrecy, not HTTP. The repo already solved both for mail. Copy that shape, and spend the new code on the event filter, the splitter and the bind checks.

## Common Pitfalls

### Pitfall 1: `assigned` means "an assignee", not "just assigned" (A1)
**What goes wrong:** every status change, comment, edit or GitHub move on a ticket DMs all its assignees.
**Why it happens:** `[VERIFIED: api/src/services/event_logger.py:90-91 "for u in ticket.assignees or []: _put(recipients, u.id, \"assigned\")"]` runs for every event.
**How to avoid:** `wants_dm` (Pattern 5): `assigned` only on `CREATE` with the user in `payload.assignees`, or `ASSIGNEE_CHANGE` with the user in `to − from` (payload shape `[VERIFIED: api/src/services/ticket_service.py:260 "assignee_change = (current_ids, new_ids)" and :308-309 kind="ASSIGNEE_CHANGE", payload={"from": before, "to": after}]`; CREATE `payload={"title": title, "assignees": deduped}` at :175-176).
**Warning signs:** a test that moves a ticket to IN_REVIEW finds a DM row.

### Pitfall 2: Reused notification ids hide notices from the watermark (A2)
**What goes wrong:** a ticket is created with an assignee (notice id N, fanned out, watermark N), then deleted (cascade deletes N). The next notice gets id N again and is skipped forever.
**Why it happens:** `INTEGER PRIMARY KEY` without `AUTOINCREMENT` reuses `max(rowid)+1` (probe). Any member can `DELETE /tickets/{ref}` `[VERIFIED: api/src/api/v1/tickets.py:240-247 delete_ticket … "await db.delete(ticket)"]`, and `notifications.event_id` is `ondelete="CASCADE"` `[VERIFIED: api/src/models/notification.py event_id … ForeignKey("activity_events.id", ondelete="CASCADE")]`. The repo hit the same issue for tickets (0010 watermark).
**How to avoid:** AUTOINCREMENT rebuild in 0016 (Pattern 10). A test deletes the top-notified ticket, creates a new notice and expects a DM row.

### Pitfall 3: The bot token in logs
**What goes wrong:** `httpx` logs `HTTP Request: POST https://api.telegram.org/bot<TOKEN>/sendMessage` at INFO `[VERIFIED: api/.venv httpx/_client.py:1740-1747 logger.info('HTTP Request: %s %s "%s %d %s"', request.method, request.url, …)]`, and the worker's `basicConfig` is INFO.
**How to avoid:** pin `httpx`/`httpcore` to WARNING in the client constructor and in `worker.main`. Never log exceptions with text. Add a `logging.Filter` on the root handler that rewrites `bot\d+:[A-Za-z0-9_-]+` to `bot<redacted>` (backstop, D-13). Add a test that runs link + DM + post flows under `caplog` at DEBUG and asserts the fake token never appears. `remote-install.sh` reads the token only to test it for emptiness.

### Pitfall 4: Privacy mode hides `/bindchat` (A3)
**What goes wrong:** the lead types `/bindchat TOKEN` in the group and nothing happens.
**Why:** with privacy mode on, the bot sees "Commands explicitly meant for them (e.g., /command@this_bot)", or general commands only if it was the last bot to send a message (F23).
**How to avoid:** the server's `command` field is `/bindchat@<bot_username> <token>`. The `startgroup` path already produces `/start@<bot> <token>` (F22). Accept both forms, and the bare form when it happens to arrive.

### Pitfall 5: `message_thread_id` is not always a topic (A4)
**What goes wrong:** a `/bindchat` sent as a reply in a non-forum supergroup carries a reply-thread `message_thread_id`. Posting with it then fails (`message thread not found`) or lands in the wrong place.
**How to avoid:** `team_thread_id = message_thread_id if message.is_topic_message else None` (F19). A bind in a forum's General topic stores no thread id.

### Pitfall 6: Two pollers or a stale webhook (409)
**What goes wrong:** a dev laptop with the prod token, or someone calling `setWebhook`, makes `getUpdates` return 409 and updates get split between consumers.
**How to avoid:** call `deleteWebhook(drop_pending_updates=false)` at worker start and again after a 409. Log the 409 at most hourly. Keep sending DMs (sends do not conflict). Runbook: a separate dev bot token (D-28). The deploy is safe, because Compose stops the old worker before starting the new one (CLAUDE.md).

### Pitfall 7: `update_id` jumps to a random value after a week of silence (A6)
**What goes wrong:** after ≥ 7 idle days, the next `update_id` may be **below** the stored offset. Calling with `offset = stored` then confirms (drops) it unseen (F4, F9). Plausible for a 9-person team in a quiet week.
**How to avoid:** store `last_update_at` in `telegram_state`. When it is older than 6 days, omit `offset` on the next call (returns from the earliest unconfirmed update). Every earlier update was confirmed by a later call, so nothing replays.

### Pitfall 8: Updates older than 24 h are gone (F8)
**Effect:** after a worker outage over a day, a `/start` is lost. Link tokens expire after 30 minutes anyway, so the UI's "Waiting for Telegram…" times out and the user presses Connect again. Document it. Do not design around it.

### Pitfall 9: Reprocessing after a crash
**What goes wrong:** the worker commits the bindings and the new offset, then dies before the next `getUpdates`. The next call with the stored offset confirms everything. Safe. A crash **before** the commit refetches the same updates and binds then. Safe, because single-use tokens make the bind idempotent per token.
**How to avoid:** bindings and the offset in **one** transaction (D-14). Replies after the commit.

### Pitfall 10: No idempotency on `sendMessage` (A7)
**What goes wrong:** a read timeout after the request went out, then a retry, gives a duplicate (F16). The 5.1 mail outbox relied on Resend's `Idempotency-Key`, and Telegram has none.
**How to avoid:** split httpx errors into connect-phase (safe to retry) and after-send (ambiguous). DMs retry; team-report parts fail as `unknown_outcome` and the lead decides. A crashed `sending` lease is treated the same way (A8).

### Pitfall 11: Measuring the wrong length
**What goes wrong:** measuring the HTML (tags and entities count) wastes room. Measuring `len()` (code points) undercounts emoji if Telegram counts UTF-16 units.
**How to avoid:** measure the visible text in UTF-16 units against a 4000 budget (Pattern 7). A live probe at UAT: post a 4000-Cyrillic-character part on the dev bot (A11).

### Pitfall 12: Escaping
**What goes wrong:** a title like `Fix <script> & "x" 'y'` produces 400 `can't parse entities` and the DM is lost (PITFALLS P11).
**How to avoid:** `html.escape(s, quote=False)` everywhere, `&quot;` in attributes, only our own `<b>`/`<a>`. A hostile-title test suite (`_*[]()~\`>#+-=|{}.!<>&"'`, Cyrillic, emoji, RTL marks). With escaping in place D-12's "permanent on 400" is right.

### Pitfall 13: Report shape assumptions (A9, A10)
**What goes wrong:** splitting `team_text` on `"\n\n"` cuts inside a member block (`normalize_section` keeps inner blank lines), and a single 4000-character line has no line boundary.
**How to avoid:** split the structured `(header, blocks)`, with a third fallback cut at whitespace or by code point (Pattern 7). A member block can be up to `TOTAL_MAX` 10 000 characters `[VERIFIED: api/src/services/report_service.py:56-57 "SECTION_MAX = 4000", "TOTAL_MAX = 10_000"]`.

### Pitfall 14: Digest overflow (A12)
Ten mention lines at 300 characters plus titles can exceed 4096. The digest builder must stop at the budget and count the rest in "and N more".

### Pitfall 15: Group upgraded to a supergroup
The old id dies. Handle both the 400 with `parameters.migrate_to_chat_id` (F3) and the `migrate_to_chat_id` service message (F23). Chat ids can be up to 52 bits (F21): `BigInteger`.

### Pitfall 16: Anonymous admin or wrong sender
A lead posting as an anonymous admin has a fake `from` (F20), so the bind silently fails (no reply by design). Runbook: send `/bindchat` as yourself, after linking your own Telegram.

### Pitfall 17: Quiet hours across midnight and in `TEAM_TZ`
`22-09` wraps midnight. Compute in `ZoneInfo(TEAM_TZ)`: inside the window when `t >= 22:00 or t < 09:00`; the end is today 09:00 if `t < 09:00`, else tomorrow 09:00, converted to UTC. Test 21:59, 22:00, 03:00, 08:59, 09:00 and a DST zone (`Europe/Berlin`).

### Pitfall 18: MAX_AGE applied at send time
The overnight hold makes rows 11 h old. Apply `TELEGRAM_DM_MAX_AGE` only at fan-out (Pattern 5).

### Pitfall 19: Stale eligibility
A row queued before the user unlinked, turned DMs off or was deactivated must not be sent. Re-check at claim time and mark it `skipped`.

### Pitfall 20: The CI load test runs the real worker
`src/tests/load` starts `python -m src.worker`. Without `TELEGRAM_BOT_TOKEN` the client is `None`, the poll and send steps return at once, and the fan-out only moves the watermark. A test asserts no network attempt in that mode.

### Pitfall 21: Missing `telegram_state` row under `create_all`
Tests build the schema from metadata, not migrations, so the row the migration inserts is absent. `telegram_service.state(db)` must get or create it (watermark = `MAX(notifications.id)`, `INSERT … ON CONFLICT DO NOTHING`). Add the three tables to the `conftest._truncate` list before `users`.

### Pitfall 22: Bot spam by strangers
Anyone can message the bot, and each message would cost a help reply. Cap it: at most one reply per chat per batch, at most `MAX_REPLIES_PER_TICK` (5) per tick, no replies in groups except a successful bind.

## Code Examples

### Fake Bot API for tests (the `Recorder` pattern of `test_outbox.py`)

```python
# Source: api/src/tests/test_outbox.py Recorder/mailer (read this session)
FAKE_TOKEN = "123456:TEST_ONLY_not_a_real_token_xxxxxxxxxxxx"

class FakeBotApi:
    """Routes by method name; queue answers per method; remembers every JSON body."""
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.answers: dict[str, list[httpx.Response]] = defaultdict(list)
        self.updates: list[dict] = []
    def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content or b"{}")
        self.calls.append((method, body))
        if self.answers[method]:
            return self.answers[method].pop(0)
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "is_bot": True,
                                   "first_name": "Ulbi", "username": "ulbi_test_bot"}})
        if method == "getUpdates":
            off = body.get("offset", 0)
            batch = [u for u in self.updates if u["update_id"] >= off]
            return httpx.Response(200, json={"ok": True, "result": batch})
        return httpx.Response(200, json={"ok": True, "result": True if method == "deleteWebhook" else {"message_id": 1}})

def tg_client(api: FakeBotApi) -> TelegramClient:
    return TelegramClient(FAKE_TOKEN, transport=httpx.MockTransport(api))

def err(code: int, desc: str, **params) -> httpx.Response:
    body = {"ok": False, "error_code": code, "description": desc}
    if params: body["parameters"] = params
    return httpx.Response(code, json=body)
# e.g. api.answers["sendMessage"].append(err(429, "Too Many Requests: retry after 7", retry_after=7))
#      api.answers["sendMessage"].append(err(400, "Bad Request: group chat was upgraded to a supergroup chat",
#                                            migrate_to_chat_id=-1001234567890))
```

### Quiet hours

```python
# Source: zoneinfo stdlib; D-11
def quiet_end(now: datetime, spec: str, tz: ZoneInfo) -> datetime | None:
    """`spec` like "22-09" (empty = off). The UTC instant the window ends, or None outside it."""
    if not spec:
        return None
    start_h, end_h = (int(x) for x in spec.split("-"))
    local = now.astimezone(tz)
    t = local.hour + local.minute / 60
    inside = (t >= start_h or t < end_h) if start_h > end_h else (start_h <= t < end_h)
    if not inside:
        return None
    day = local.date() if (start_h > end_h and t < end_h) or start_h <= end_h else local.date() + timedelta(days=1)
    return datetime.combine(day, time(end_h), tzinfo=tz).astimezone(UTC)
```

### Settings (names from D-26)

```python
# Source: style of api/src/core/config.py (read this session)
TELEGRAM_BOT_TOKEN: str = ""                               # optional secret; never logged
TELEGRAM_API_BASE: str = "https://api.telegram.org"        # test seam; production must keep the default (A27)
TELEGRAM_QUIET_HOURS: str = "22-09"                        # "HH-HH" in TEAM_TZ, "" = off; validated by regex
TELEGRAM_DM_MIN_INTERVAL_SECONDS: int = Field(60, ge=1, le=3600)
TELEGRAM_DM_MAX_AGE: timedelta = timedelta(hours=6)        # pydantic accepts seconds or ISO 8601 [ASSUMED]
TELEGRAM_SENDS_PER_TICK: int = Field(10, ge=1, le=50)
TELEGRAM_STEP_DEADLINE_SECONDS: float = Field(15.0, gt=0, le=40)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `disable_web_page_preview` | `link_preview_options: {is_disabled: true}` | Bot API 7.0 (Dec 2023) `[ASSUMED date]` | Use `link_preview_options` |
| `reply_to_message_id` | `reply_parameters` | Bot API 7.0 `[ASSUMED date]` | Not needed here |
| httpx only | httpx 0.28 (stable) next to `httpx2` (pydantic fork, used by `mcp` 2.x); httpx 1.0.dev = incompatible rewrite | 2026 | Write to the 0.28 API; consider `<1` cap (A20) |
| `message_thread_id` = forum topics only | Also private chats with bot topic mode (Bot API 9.x) and reply threads in supergroups | 2025–2026 | Use `is_topic_message` (A4); never send a thread id in DMs |

**Deprecated/outdated:** the ARCHITECTURE.md draft's `outbound_messages` table, `TELEGRAM_TEAM_CHAT_ID` env var and `lifespan` poller are superseded by D-03/D-04/D-14 (team chat bound at runtime, poller in the worker).

## Assumptions Log

YOLO mode: each item is the recommended answer to a question that would otherwise go to the user. The orchestrator accepts or rejects them. **A1 and A2 challenge locked decisions with in-repo evidence.**

| # | Claim / Recommendation | Section | Risk if Wrong |
|---|------------------------|---------|---------------|
| A1 | **Challenges D-05/D-06.** The fan-out filter is "reason in set" **plus**, for `assigned`, only `CREATE` (user in `payload.assignees`) and `ASSIGNEE_CHANGE` (user in `to − from`). Evidence: `event_logger._recipients_for` tags every assignee `assigned` on every event | Pattern 5, Pitfall 1 | Without it: DMs on every status change, comment and GitHub move. Users mute the bot |
| A2 | **Challenges D-04/D-05 (integrity).** 0016 rebuilds `notifications` with `sqlite_autoincrement=True` (batch, allowed there), and `outbound_telegram.notification_id` is a plain Integer, no FK (keeps "nothing references notifications"). Fallback if rejected: clamp the watermark to `MAX(id)` every run (leaves a one-tick race) | Pattern 10, Pitfall 2 | Without it: an assignment notice right after a ticket delete is never DMed |
| A3 | The team-chat command is `/bindchat@<bot_username> <token>` (server-built `command` field); `/start@<bot> <token>` from `startgroup` and a bare `/bindchat <token>` are accepted too | Pattern 3, Pitfall 4 | A bare command is invisible under privacy mode; the lead thinks binding is broken |
| A4 | `team_thread_id = message_thread_id` only when `is_topic_message` is true | Pattern 3, Pitfall 5 | Posts fail in non-forum supergroups when bound by a reply |
| A5 | `getUpdates` uses `timeout=1` (`POLL_TIMEOUT`, read timeout +10 s) instead of D-14's `0`: the docs say timeout "Should be positive, short polling should be used for testing purposes only". `0` also works | Pattern 3 | Negligible either way; at most 1 s added per tick |
| A6 | `telegram_state` gains `last_update_at`; offset omitted after 6 idle days | Pitfall 7 | A `/start` after a quiet week could be dropped unseen |
| A7 | **Refines D-12:** read timeouts after the send are `ambiguous`: DMs retry (rare duplicate accepted), team-report parts fail `unknown_outcome`; only connect-phase errors are "safe retry" for team parts | Pattern 1, 6, Pitfall 10 | Silent duplicate report posts in the team chat |
| A8 | `sending` + `lease_until` like D-04; an expired lease = crash: dm → pending, team_report → failed `unknown_outcome` | Pattern 6 | Duplicate or lost team-report parts after a crash |
| A9 | `TeamReport` gains `header` and `blocks`; the splitter takes them, never re-parses `team_text` | Pattern 7, 9 | A member block split mid-section, wrong bolding |
| A10 | A third split fallback: inside a line at whitespace, else by code point | Pattern 7 | A 4000-character single-line section makes the post fail with 400 |
| A11 | Length = UTF-16 units of the visible text, budget 4000; UAT probe on the dev bot with a ~4000-Cyrillic-character part | Pattern 7, F29 | If Telegram counted bytes (one source claims so), Cyrillic parts over ~2000 characters fail; the probe catches it and the budget is a setting |
| A12 | The digest stops adding lines at the budget, not only at 10 | Pattern 7, Pitfall 14 | A digest of long mentions is refused with 400 |
| A13 | The 429/401 hold lives in memory (`worker/telegram.py` module state), not in the DB | Pattern 6 | After a restart, one extra 429 or 401 answer, which re-arms the hold |
| A14 | Bot replies (`/start`, `/stop`, help) are sent directly after the poll commit, capped (one per chat per batch, five per tick) | Pattern 3, Pitfall 22 | Reply spam costs; replies are best effort anyway |
| A15 | `already_posted` (409) applies only when every part of `(cycle, sha)` is `sent`/`pending`/`sending`; if any part failed, Post re-queues the failed parts (body re-rendered) | Pattern 9 | The lead cannot recover from a failed post without changing the text |
| A16 | `review_requested` is produced by diffing `requested_reviewers` in `apply_pr_snapshot` (webhook and reconcile), mapping reviewers read-only (`_authors` rule), open PRs only | Pattern 8 | An action-based producer would need parser changes and would miss reconciled requests |
| A17 | A review request on a closed or merged PR produces no notice | Pattern 8 | Noise on stale PRs |
| A18 | `/start` binds only when `chat.type == "private"` and `chat.id == from.id` (makes D-01's "chat id = user id" checked at runtime) | Pattern 3 | A forwarded or odd chat binding to the wrong id; the D-17 `from.id` check would never match |
| A19 | `GET /telegram/me` also returns `quiet_hours` (e.g. `{"start": "22:00", "end": "09:00", "tz": "Europe/Moscow"}`), which UI-SPEC already reads | REST | The UI falls back to a literal |
| A20 | The Telegram client uses `httpx` 0.28.1; optionally cap `httpx>=0.28.0,<1` in `pyproject.toml` and re-lock (no new dependency) | Standard Stack | A future unbounded upgrade to httpx 1.x breaks every client |
| A21 | Deactivating a user supersedes their unused Telegram link tokens. The binding is kept, but the fan-out and the sender skip inactive users. A team-chat bind needs a still-active lead | Pattern 3, 5 | A deactivated lead's live token binds a chat |
| A22 | One `TELEGRAM_STEP_DEADLINE_SECONDS` covers poll and sends together | Pattern 2 | Tick time creeps towards the 60 s heartbeat |
| A23 | Posting does not require the lead to have linked their own Telegram (only binding does) | Pattern 9 | — |
| A24 | The bind confirmation reply in a topic carries the same `message_thread_id` | Pattern 3 | The reply lands in General |
| A25 | A 403 unlink writes a log line with the user id and code only (no bell notice) | Pattern 6 | — |
| A26 | «Еженедельные отчёты» type: the design supports group, supergroup and forum topic; the lead's bind reveals which. A channel stays deferred (the bind refuses `channel`) | Summary, Pattern 3 | If it is a channel, posting needs the deferred channel work (bot as admin, `channel_post` updates) |
| A27 | Production refuses a `TELEGRAM_API_BASE` other than `https://api.telegram.org` | Pattern 1, Security | The test seam could send the token to a foreign host |
| A28 | `TELEGRAM_DM_MAX_AGE` is a pydantic `timedelta` (seconds or ISO 8601 in env) | Code Examples | Env parsing error at start; trivially fixed by an int seconds field |
| A29 | The droplet reaches `api.telegram.org` (not probed this session; the lead confirmed Telegram works) | Environment | Telegram off in practice. TG-04 holds anyway, and the status card shows failures |
| A30 | The 403 description strings of F28 | Facts | None: the design keys on the status only |
| A31 | Add a CLI-only `telegram-test --username <u>` that queues one plain test DM (`dedupe_key "t:<uuid>"`, `kind = dm`) for a linked user, for UAT and the runbook ("send a test message"). Never over MCP or REST | Validation (UAT) | Without it, live DM verification depends on a GitHub-credited notice |

## Open Questions (resolved as recommendations)

1. **Is «Еженедельные отчёты» a group, a supergroup topic or a channel?**
   - Known: the bind flow handles group, supergroup and forum topic (thread id via `/bindchat@bot` inside the topic). A channel needs the bot as admin and different updates.
   - Recommendation: build for group/supergroup/topic (A26). At UAT the lead binds it. If Telegram reports `channel`, the bind refuses it and the channel case is a follow-up (deferred in CONTEXT).
2. **Group privacy mode?** Keep it ON (D-18). Use `@bot` commands (A3). `getMe.can_read_all_group_messages` should be `false`. Expose it as a boolean on the status card and in the runbook check.
3. **httpx2 parity?** Settled: use `httpx` 0.28.1, not `httpx2` (Standard Stack).
4. **Real reachability?** Settled by design: TG-04 isolation. Live check: the first production `getMe` and one DM to the lead (A29).
5. **Should DMs carry the report reminder for leads?** No. `friday_drafts` reminds members only, and leads are never reminded (existing behaviour).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python venv (api) | all backend work | ✓ | 3.12.13, httpx 0.28.1 | — |
| uv | `uv lock` (only if A20 is taken) | ✓ | 0.13.5 | skip A20 |
| Node / ui deps | UI work, codegen | ✓ | node v26.13.0, `ui/node_modules` present | — |
| `api.telegram.org` from dev machine | manual dev-bot runs | ✓ | HTTP reachable (probes) | — |
| `api.telegram.org` from the droplet | production | not probed | — | Telegram stays off/failing; the bell works (TG-04) |
| Dev bot token (BotFather) | local manual runs (D-28) | ✗ | — | Automated tests need none (fake Bot API); the lead creates one for manual UAT |
| Prod bot token in `~/.ulbi/telegram-bot-token` | deploy (CONTEXT specifics) | ✗ (only `~/.ulbi/resend-api-key` exists) | — | Deploy with Telegram disabled and report what the lead needs to do (CONTEXT specifics) |

**Missing dependencies with no fallback:** none for building and testing.
**Missing with fallback:** both bot tokens. They are needed only for live UAT and the production switch-on.

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`, but the orchestrator asked for this section explicitly.)

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8 + pytest-asyncio (`asyncio_mode = "auto"`), time-machine 3.5.1; vitest (UI) |
| Config file | `api/pyproject.toml` `[tool.pytest.ini_options]`; `ui/vite.config.*` |
| Quick run command | `cd api && .venv/bin/python -m pytest -q src/tests/test_telegram_*.py src/tests/test_mcp.py src/tests/test_github_scenarios.py` |
| Full suite command | `cd api && .venv/bin/python -m pytest -q` ; `npm --prefix ui test` ; `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .` |

The fake Bot API is the `FakeBotApi` above on `httpx.MockTransport`. No test reaches Telegram. Ticks are driven with a pinned `now` (ADR 0013), as in `test_outbox.py`.

### Phase Requirements → Test Map

| Req / Decision | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TG-01, D-02, D-24 | `POST /telegram/link` returns `t.me/<bot>?start=<32 chars>`, stores only sha256, supersedes older tokens, 503 `telegram_unavailable` without token or cached username, 429 after 10/hour | integration (REST) | `pytest -q src/tests/test_telegram_link.py` | ❌ Wave 0 |
| TG-01, D-14, D-15 | A tick with a `/start <token>` update binds chat, username, linked_at, notify=true, consumes the token, replies; expired/used token → expiry reply; another account's chat is moved; offset stored in the same txn; `chat.id != from.id` refused (A18) | integration (worker + fake API) | `pytest -q src/tests/test_telegram_poll.py` | ❌ Wave 0 |
| TG-01 | `/stop` unlinks; `my_chat_member` kicked (private) unlinks without reply; `DELETE /telegram/link` idempotent 204; `PUT /telegram/notify` | integration | `pytest -q src/tests/test_telegram_poll.py src/tests/test_telegram_link.py` | ❌ Wave 0 |
| TG-01, Pitfalls 6-9 | 409 conflict → no binding change, deleteWebhook retried, sends continue; unknown update types advance the offset; `last_update_at` older than 6 days → no offset sent (A6) | unit/integration | `pytest -q src/tests/test_telegram_poll.py -k "conflict or offset"` | ❌ Wave 0 |
| TG-02, D-05, D-06, A1 | Fan-out writes a dm row for: assignment on CREATE, ASSIGNEE_CHANGE adding the user, mention, review_requested, blocked_on_you, report_reminder; **none** for a status change/comment on an assigned ticket, watching, member_joined; none when unlinked/notify off/inactive/system/older than MAX_AGE; watermark advances without a token; dedupe on re-run | integration | `pytest -q src/tests/test_telegram_fanout.py` | ❌ Wave 0 |
| TG-02, A2 | Delete the top-notified ticket, create a new assignment → its notice still gets a dm row; `notifications` DDL has AUTOINCREMENT | integration + migration | `pytest -q src/tests/test_telegram_fanout.py -k reuse src/tests/test_migrations.py` | ❌ Wave 0 / ✅ (update HEAD) |
| TG-02, D-07 | `review_requested`: a PR snapshot adding a mapped reviewer writes GIT_LINK `review_requested` to that reviewer only; replay/equal snapshot silent; team reviewer/unmapped/system/inactive ignored; closed PR silent. `blocked_on_you`: CI failure and changes_requested notices carry the new reason | integration | `pytest -q src/tests/test_github_scenarios.py src/tests/test_telegram_review_requested.py` | ✅ (update 4 asserts) / ❌ |
| TG-02, D-09..D-12 | Sender: digest of N rows in one message (≤ 10 lines, budget-capped, "and N more"), min interval, quiet hours hold to 09:00 TEAM_TZ, 429 holds all and returns the attempt, 403 → skipped + unlink, 401 → hold 5 min with body kept, 5xx backoff 30 s/2 m/10 m/30 m then failed, 400 permanent, lease crash handling (A8), step deadline and per-tick cap, stop flag | integration (worker + fake API, time-machine) | `pytest -q src/tests/test_telegram_outbox.py` | ❌ Wave 0 |
| TG-02, D-08, D-13 | DM HTML: hostile titles render and their visible text equals the input; links to `/tickets/UL-n`; no email/token; captured logs never contain the fake token (caplog DEBUG over link + DM + post flows) | unit + integration | `pytest -q src/tests/test_telegram_format.py src/tests/test_telegram_secrets.py` | ❌ Wave 0 |
| TG-03, D-21 | Splitter property test (seeded random, ≥ 2000 cases): every part ≤ 4096 UTF-16 units of visible text, plain preview == visible text of HTML, balanced `<b>`, content preserved, numbering `(k/n)` from part 2, block > line > in-line fallback order; `render_team_text(header, blocks) == team_text` | unit (pure) | `pytest -q src/tests/test_telegram_format.py -k split` | ❌ Wave 0 |
| TG-03, D-17, D-19 | Team bind via `/start@bot <token>` (startgroup) and `/bindchat@bot <token>` in a topic (`is_topic_message` → thread id) and as a reply in a non-forum supergroup (no thread id); refused silently when: not a lead any more, `from.id` ≠ lead's link, private/channel chat, expired token; migrate service message updates the id; bot kicked → broken; `DELETE /telegram/team-chat` | integration | `pytest -q src/tests/test_telegram_team.py` | ❌ Wave 0 |
| TG-03, D-20, D-25 | `POST /reports/team/telegram`: preview parts and counts; confirm queues n rows; same text again 409 `already_posted` (+ `posted_at`, `posted_by`); failed part → re-post re-queues (A15); 409 `team_chat_not_bound`; 422 `nothing_to_post`; 503 `telegram_unavailable`; member 403; parts sent in order ≥ 3 s apart; 400 migrate → retried on the new id; chat ids never in any response | integration | `pytest -q src/tests/test_telegram_team.py -k post` | ❌ Wave 0 |
| TG-03, D-22 | MCP `post_team_report`: preview by default, `confirm=true` writes, lead-only, parts wrapped in `untrusted()`; tool set == locked set, `len == 30`; MCP-SETUP lists it and never auto-approves it | integration | `pytest -q src/tests/test_mcp.py src/tests/test_mcp_reports.py src/tests/test_mcp_setup_doc.py src/tests/test_authz_matrix.py` | ✅ (update) |
| TG-04, D-26, D-27 | With a fake API that returns 500/raises for **every** call: REST ticket create/assign/comment succeed, bell rows exist exactly as before, the tick writes the heartbeat, the mail outbox and inbox still run; without a token no request is attempted and the watermark advances; no module outside `src/worker/` imports `telegram_client`; `event_logger`/`notification_service` stay the only Notification writers | integration + layering | `pytest -q src/tests/test_telegram_isolation.py src/tests/test_layering.py` | ❌ Wave 0 / ✅ (extend) |
| D-24 status, D-31 | `/github/status` `telegram` block (counts only), Users-page `telegram_linked` boolean (lead view only), never a chat id | integration | `pytest -q src/tests/test_github_status.py src/tests/test_user_contacts.py` | ✅ (extend) |
| Deploy, D-13, D-26 | `remote-install.sh` warns once when `TELEGRAM_BOT_TOKEN` is missing/empty/comment-only and never prints the value; production refuses a non-default `TELEGRAM_API_BASE` (A27) and does not refuse a missing token | unit (script) + settings | `pytest -q src/tests/test_deploy_worker.py src/tests/test_settings_guard.py src/tests/test_compose_worker.py` | ✅ (extend) |
| Routes matrix | New routes appear in the forced-change matrix (automatic from `app.routes`) and the lead-only ones in `LEAD_ONLY_REST` | integration | `pytest -q src/tests/test_forced_change.py src/tests/test_authz_matrix.py` | ✅ (extend) |
| UI (UI-SPEC) | ConnectTelegram polling and states, team chat modal, Post preview/confirm/already_posted, bell `blocked_on_you`/`review_requested` tags, `describeGitLink` `review_requested`, one-time values never in store/storage | unit (vitest) | `npm --prefix ui test` | ❌ Wave 0 (new slices) |
| Contract | `openapi.json` + generated client in sync | CI | `cd api && .venv/bin/python -m src.export_openapi openapi.json && npm --prefix ui run codegen && git diff --exit-code` | ✅ |

**Manual-only (UAT, end of phase):** link the lead's own Telegram with the **dev bot**, then the prod bot. DMs are hard to trigger live without a second person: `log_event` drops the actor, so the lead's own assign, mention or PR never notifies the lead. Use a path credited to someone else. A GitHub-driven notice credited to the `github` system user works: a CI failure, or a review request on a PR whose sender is unmapped. Alternatively take A31, a CLI `python -m src.cli telegram-test --username <u>` that queues one test DM through the real outbox. Bind «Еженедельные отчёты» (this reveals group, supergroup or topic, A26). Preview, then Post a real report with the lead's explicit go-ahead. Run the A11 probe: one part of ~4000 Cyrillic characters on the dev bot. `grep -c "api.telegram.org/bot"` on the worker logs returns 0. No teammate accounts, no DMs to teammates (CONTEXT specifics).

### Sampling Rate
- **Per task commit:** the quick run command for the touched area.
- **Per wave merge:** full api suite + `npm --prefix ui test` + ruff.
- **Phase gate:** full suite green, contract clean, load test green, before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `api/src/tests/telegram_helpers.py`: `FakeBotApi`, `tg_client`, `err`, update builders (`private_start`, `group_command`, `kicked`, `migrate_service`)
- [ ] `test_telegram_format.py`, `test_telegram_link.py`, `test_telegram_poll.py`, `test_telegram_fanout.py`, `test_telegram_outbox.py`, `test_telegram_team.py`, `test_telegram_isolation.py`, `test_telegram_secrets.py`, `test_telegram_review_requested.py`
- [ ] `conftest._truncate`: add `outbound_telegram`, `telegram_link_tokens`, `telegram_state` before `users`
- [ ] No framework install needed

## Security Domain

`security_enforcement: true`, ASVS level 1.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (no Telegram sign-in, CONTEXT) | The bot never issues sessions, links or codes |
| V3 Session Management | no | — |
| V4 Access Control | yes | `require_lead` first in `telegram_service` (team chat, post), own-only `/telegram/me`; MCP tool lead-only in the service; team bind requires an active lead + matching `from.id` |
| V5 Input Validation | yes | Lenient pydantic models for updates; strict command regex; token charset/length check before hashing; `html.escape` for all output; `TELEGRAM_QUIET_HOURS` regex validator |
| V6 Cryptography | yes | `secrets.token_urlsafe(24)`, `hashlib.sha256` hex; never hand-rolled |
| V7 Error handling & logging | yes | Short codes only; token-redacting filter; `httpx`/`httpcore` at WARNING; no `log.exception` around calls |
| V8 Data protection | yes | Chat ids never in any response (D-25); DM content limited to key, title, actor, ≤ 300-char excerpt; no email, tokens or lead-only data |
| V13 API | yes | Per-user link issuance limit (10/hour, DB-counted); `confirm` for the write |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Bot token leaked via logs/tracebacks (URL path) | Information disclosure → full bot takeover | Logger pins, redaction filter, no exception text, caplog test, env-only secret, rotate via BotFather on any leak |
| Token sent to a foreign host through `TELEGRAM_API_BASE` | Information disclosure | Production guard (A27) |
| Link token forwarded or shoulder-surfed → someone else's Telegram receives a member's DMs | Spoofing | 30-min single use, hash-only, supersede on reissue, "Connected as @name" + handle-mismatch hint in Settings, Disconnect |
| Group bind hijack (a member binds the team chat to another group) | Elevation / tampering | Live `team_chat` token of an **active lead** + `from.id` == that lead's linked id + group/supergroup only; silent on failure (no oracle) |
| HTML injection / broken parse via titles or comments | Tampering / DoS of delivery | `html.escape(quote=False)`, only our tags, hostile-title tests |
| Spoofed inbound updates | Spoofing | None possible from outside: no webhook endpoint; updates come only over TLS from api.telegram.org with our token |
| Bot spam / reply amplification | DoS | One reply per chat per batch, five per tick, no group replies except a successful bind |
| Prompt injection through report text in MCP preview | Tampering | `untrusted()` around every part; `confirm` required |
| Notification content to a deactivated or unlinked person | Information disclosure | Eligibility re-checked at claim time; 403 unlink |

## File-by-file Impact List

**New (api):**
- `api/alembic/versions/0016_telegram.py`: 4 `users` columns + `uq_users_telegram_chat_id`, `telegram_link_tokens`, `telegram_state` (+ `last_update_at`, A6), `outbound_telegram` (+ index), `notifications` AUTOINCREMENT rebuild (A2), seed row. Renumber if Lane B merges first.
- `api/src/models/telegram.py` (`TelegramLinkToken`, `TelegramState`, `OutboundTelegram`), exported from `api/src/models/__init__.py`.
- `api/src/integrations/telegram_client.py`, `api/src/integrations/telegram_format.py`.
- `api/src/services/telegram_service.py`.
- `api/src/worker/telegram.py`.
- `api/src/api/v1/telegram.py` (+ `include_router` in `api/src/api/v1/__init__.py`), `api/src/schemas/telegram.py`.
- Tests listed in Wave 0.

**Modified (api):**
- `api/src/models/user.py` (4 columns, index), `api/src/models/notification.py` (`{"sqlite_autoincrement": True}`).
- `api/src/core/config.py` (D-26 settings, quiet-hours validator, `TELEGRAM_API_BASE` prod guard).
- `api/src/worker/loop.py` (client lifecycle, `telegram` step, logger pins, redaction filter), `api/src/worker/jobs.py` (`prune`: link tokens and `sent`/`failed`/`skipped` Telegram rows after 7 days).
- `api/src/services/event_logger.py` (`REASON_RANK` gains `blocked_on_you` only), `api/src/services/github_service.py` (`_git_link_event` reason, `review_requested` producer in `apply_pr_snapshot`).
- `api/src/services/report_service.py` (`TeamReport.header`, `TeamReport.blocks`).
- `api/src/services/user_service.py` (deactivation supersedes Telegram tokens, A21; user views gain `telegram_linked` for leads).
- `api/src/api/v1/reports.py` (`POST /reports/team/telegram`), `api/src/api/v1/github.py` + schema (`telegram` block in `/github/status`), `api/src/api/v1/users.py` / `api/src/schemas/user.py` (`telegram_linked`), `api/src/schemas/event.py` (reason comment).
- `api/src/mcp_server/tools/reports.py` (`post_team_report`; `team_report` docstring).
- `api/src/tests/conftest.py`, `test_mcp.py` (30, `REPORT_TOOLS`), `test_authz_matrix.py`, `test_github_scenarios.py`, `test_migrations.py` (HEAD), `test_layering.py` (telegram import rule), `test_deploy_worker.py`, `test_compose_worker.py`, `test_settings_guard.py`, `test_github_status.py`.
- `api/openapi.json`; `api/.env.example` (TELEGRAM_* names, empty token line). Optional: `api/pyproject.toml` + `api/uv.lock` (A20).

**Deploy:** `deploy/scripts/remote-install.sh` (warn-only `TELEGRAM_BOT_TOKEN` check, the `RESEND_API_KEY` block's parsing); `deploy/README.md` "Telegram" (BotFather, privacy mode stays on, token file `~/.ulbi/telegram-bot-token` piped into the env file like the Resend key, dev bot, `/bindchat@bot` in the topic, not anonymous, disable/rotate). `deploy/compose.yml` needs no change (shared `env_file`).

**UI (per UI-SPEC):** new `ui/src/features/ConnectTelegram/` (+ team-chat and post-report features), `ui/src/pages/SettingsPage/`, `ui/src/pages/TeamReportPage/`, `ui/src/features/CopyTeamReport/` (sibling button), `ui/src/widgets/GitHubStatus/StatusCard.tsx`, `ui/src/pages/UsersPage/`, `ui/src/widgets/NotificationsPanel/`, `ui/src/entities/Notification/model/types.ts` (`blocked_on_you`), `ui/src/entities/Notification/lib/describeEvent.ts` (`review_requested` change), `ui/src/shared/api/getErrorCode.ts` (new codes), `ui/src/shared/api/generated/*` (codegen only).

**Docs:** `docs/adr/0022-telegram-notifications.md` (+ `docs/adr/README.md`; renumber if Lane B lands first), `docs/ARCHITECTURE.md`, `CLAUDE.md` (MCP 30, worker steps, the report is now postable, Telegram keys, hard-invariant note for the AUTOINCREMENT watermark), `_docs/MCP-SETUP.md` (Russian, write tool not auto-approved), `_docs/MIGRATIONS.md`, `CHANGELOG.md`. Repo docs are in-app pages: `test_doc_outline.py` link checks apply.

**Suggested plan split (coarse granularity):**
1. Schema, models, settings, client and format (pure, fuzzed).
2. Poller, linking REST and Settings UI (TG-01).
3. Fan-out, sender, the two producers and bell labels (TG-02, TG-04).
4. Team chat bind, posting REST, MCP tool and Team report UI (TG-03).
5. Status card, Users marker, deploy script, docs, ADR and contract.

## Sources

### Primary (HIGH confidence)
- Codebase, read this session: `api/src/worker/{loop,outbox,jobs,scheduler,health}.py`, `api/src/integrations/{resend_client,github_client}.py`, `api/src/services/{event_logger,notification_service,email_service,github_service,github_parser,report_service,comment_service,ticket_service}.py`, `api/src/core/{config,report_format}.py`, `api/src/models/{notification,user,ticket_key_watermark}.py`, `api/alembic/versions/0015_signin.py`, `api/src/api/v1/tickets.py`, `api/src/mcp_server/tools/reports.py`, `api/src/tests/{test_outbox,test_mcp,test_layering,conftest,test_migrations}.py`, `deploy/compose.yml`, `deploy/scripts/remote-install.sh`, `ui/src/shared/const/router.ts`, `ui/src/entities/Notification/lib/describeEvent.ts`, `api/uv.lock`.
- Probes this session: httpx/httpx2 API and class identity; httpx `base_url` merge; httpx INFO log line source; SQLite id reuse with/without AUTOINCREMENT; `secrets.token_urlsafe(24)` length; `html.escape` output; Bot API 401/404 answers with a fake token; splitter fuzz (3000 cases).
- Context7 `/websites/core_telegram_bots_api` (sourced from core.telegram.org/bots/api): HTML style, sendMessage, ResponseParameters, getUpdates, Update, Message, Chat, User, ChatMemberUpdated, deleteWebhook.

### Secondary (MEDIUM confidence)
- https://core.telegram.org/bots/api (WebFetch: Making requests, getUpdates notes, Recent changes 10.3)
- https://core.telegram.org/bots/features (deep linking, privacy mode, global commands)
- https://core.telegram.org/bots/faq (rate limits, webhook vs long polling)
- https://github.com/modelcontextprotocol/python-sdk/pull/2559 (httpx 1.0.dev incompatibility, `<1.0.0` pin)

### Tertiary (LOW confidence)
- 409 wording: https://community.home-assistant.io/t/help-on-telegram-extension-error-while-getting-updates-conflict-terminated-by-other-getupdates-request-make-sure-that-only-one-bot-instance-is-running-409/177544 , https://dev.to/endykaufman/nestjs-telegram-bot-fix-error-409-conflict-terminated-by-other-getupdates-request-22g8
- 4096 counting unit: https://docs.praison.ai/docs/features/bot-platform-capabilities , https://hexdocs.pm/ex_gram/message-entities.html , https://ithelp.ithome.com.tw/articles/10404219 (conflicting; A11)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. No new deps. httpx/httpx2 relationship probed.
- Architecture: HIGH. Mirrors code read this session. The A1/A2 fixes rest on code plus a probe.
- Bot API facts: HIGH for the documented items (F1-F25, F27), MEDIUM for F26, LOW for F28/F29 (designed around).
- Pitfalls: HIGH for the repo-specific ones (1, 2, 3, 13, 20, 21), MEDIUM for the operational ones.

**Research date:** 2026-11-08
**Valid until:** 2026-12-08 (Bot API moves fast but the four methods used are stable; re-check if the Bot API changelog touches getUpdates/sendMessage)
