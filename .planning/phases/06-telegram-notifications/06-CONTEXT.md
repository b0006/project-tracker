# Phase 6: Telegram Notifications - Context

**Gathered:** 2026-11-08 (YOLO mode, Lane A. There was no interactive discuss-phase: the main session asked for the full GSD cycle without stopping. At every open question the orchestrator picked the recommended option, grounded in the ROADMAP entry for Phase 6, TG-01..04, the brief relayed by the main session, `.planning/research/` (ARCHITECTURE §5.4 and Pattern 6, PITFALLS P11), the Phase 4 and 5.1 artifacts and the codebase. Later gate decisions are appended under "Gate decisions log".)
**Status:** Ready for UI design contract and planning
**Lane:** A. Built on branch `lane-a/6-telegram` in its own worktree (`~/worktrees/ulbi-tracker-lane-a6`), in parallel with Lane B (Phase 5.2 Roadmap). Nominal migration **`0016_telegram`** and ADR **0022**; Lane B also expects to take 0016 and an ADR after 0021, so whoever merges second renumbers (Alembic `revision`/`down_revision`, ADR file name, every reference).

<domain>
## Phase Boundary

Telegram becomes an **optional add-on channel**. The in-app bell stays the guaranteed one and is never changed in behaviour.

1. **Account linking (TG-01).** Settings → Telegram → **Connect Telegram** opens `https://t.me/<bot>?start=<one-time token>`. The bot, polling with `getUpdates` in the worker, binds the chat when it sees `/start <token>`. The user sees the link as active in Settings, can turn DMs off and on, can **Disconnect** in Settings, or send `/stop` (or block the bot) in Telegram.
2. **"Needs you" DMs (TG-02).** A linked user with DMs on gets a Telegram DM for the bell notices that need them: **assigned**, **@mention**, **review requested**, **blocked on you** (GitHub changes requested or CI failing on a PR of a ticket they are assigned to) and the **Friday report reminder**. Delivery goes through a worker outbox with dedupe, a per-chat digest/rate limit, quiet hours by `TEAM_TZ`, and 429/403 handling.
3. **Team report posting (TG-03).** The lead binds the team chat once (add the bot to the group, lead-only bind command), then on `/report/team` previews and **posts the team Friday report** to that chat in one click, or over MCP with an explicit `confirm`. Long reports arrive as cleanly split messages.
4. **Never break the tracker (TG-04).** Every tracker action succeeds and the bell gets every notification whether Telegram is unreachable, the bot is blocked, the token is missing or the worker's Telegram step fails.

**Pre-task (folded in, already done in `ccc49f0`):** `static.cloudflareinsights.com` dropped from the SPA CSP (5.1 UAT #6); `test_nginx_csp.py` asserts `script-src 'self'` only.

**Out of scope:**
- **Telegram sign-in** (dropped by the lead). The bot never issues sessions, tokens or links that sign anyone in.
- A Telegram webhook endpoint (`setWebhook` is never called; long polling only).
- Inbound actions from Telegram beyond `/start <token>`, `/stop`, `/help` and the lead's team-chat bind command (no ticket edits, no replies-to-comment, no inline buttons that write).
- Per-reason notification preferences, per-ticket mute, email notifications. One on/off switch per user (anti-Jira: no configuration surface).
- Sending temporary passwords, sign-in links or codes over Telegram, ever.
- An LLM anywhere.

</domain>

<decisions>
## Implementation Decisions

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

### Claude's Discretion
- Exact module names (`services/telegram_service.py`, `integrations/telegram_client.py` + `integrations/telegram_format.py`, `worker/telegram.py`), batch sizes, and whether the three worker steps share one function.
- The digest's exact wording; the UI polling interval.
- Whether `team_report` rows store HTML or plain text plus a render step.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/ROADMAP.md` § Phase 6 (goal, SC1..SC4, notes), `.planning/REQUIREMENTS.md` TG-01..TG-04 and the notes on MENT-01, REP-05, PLAT-06.
- `.planning/research/ARCHITECTURE.md` §5.4, Pattern 6, anti-pattern 3; `.planning/research/PITFALLS.md` Pitfall 11 and the Telegram rows of the integration tables.
- `CLAUDE.md` (hard invariants: one worker, no network in a transaction, adapters commit, `log_event` and `notify_user` the only Notification writers, contract export, no secrets).
- `api/src/services/event_logger.py`, `api/src/services/notification_service.py`, `api/src/worker/outbox.py` (the email outbox to mirror), `api/src/worker/loop.py`, `api/src/worker/jobs.py`, `api/src/services/github_service.py` (`_git_link_event`, D-17 notices), `api/src/services/report_service.py` (`team_text`), `api/src/integrations/resend_client.py` and `github_client.py` (client + seam patterns), `api/src/mcp_server/tools/reports.py`.
- `ui/src/pages/SettingsPage/`, `ui/src/features/EditProfile/`, `ui/src/pages/TeamReportPage/`, `ui/src/features/CopyTeamReport/`, `ui/src/widgets/GitHubStatus/`, `ui/src/widgets/NotificationsPanel/`, `ui/src/entities/Notification/`.
- Telegram Bot API: `getUpdates`, `sendMessage` (HTML parse mode, 4096 limit), deep links `start`/`startgroup`, `my_chat_member`, `ResponseParameters.retry_after` / `migrate_to_chat_id`, bot FAQ rate limits.

</canonical_refs>

<code_context>
## Existing Code Insights

- The worker already has the exact shape needed: inbox drain, mail outbox with lease/claim/commit/send-without-session/record, `ensure_current`, `JOBS` in `scheduled_runs`, heartbeat. Telegram adds three steps to the same tick.
- `review_requested` exists in `REASON_RANK` and the UI union, but **nothing emits it today**; GitHub's `review_requested` action is accepted by the parser but only re-snapshots.
- The D-17 GitHub notices use `only_recipients={assignee: "watching"}` in `github_service._git_link_event`.
- `notifications.reason` is `String(20)` with a CHECK only on event-less rows, so `blocked_on_you` needs no migration of `notifications`.
- `users.telegram_handle` (5.1) exists with `uq_users_telegram_lower`; Settings → Profile edits it (`features/EditProfile`).
- `report_service` already renders `team_text` for the lead's Copy button.

</code_context>

<specifics>
## Specific Ideas

- The lead confirmed Telegram works for the team; treat it as reachable, but every design choice still assumes it can fail.
- Done means: Phase 6 `[x]` on `main`, deployed, verified live, CI green. Live UAT DMs go only to the lead's own Telegram once they link it. Create no teammate accounts and message no real teammates.
- At deploy time the lead puts the BotFather token in `~/.ulbi/telegram-bot-token`; it is piped into the box env as `TELEGRAM_BOT_TOKEN` and never printed. Without it, deploy with Telegram disabled and report what the lead needs to do.

</specifics>

<deferred>
## Deferred Ideas

- Posting to a Telegram **channel** (needs admin rights) instead of a group.
- Telegram for the leads' `member_joined` notice and for `watching`.
- Inline buttons ("Open", "Take") and replies from Telegram.
- A stale-work digest to the lead over Telegram.

</deferred>

## Gate decisions log

- 2026-11-08: CONTEXT written YOLO by the Lane A orchestrator.
</content>
</invoke>
- 2026-11-08: UI-SPEC approved (78361df + gate edit; checker 7/7, FLAGs only). Gate accepted the researcher picks T1..T26 and resolved the 4 open items: (1) the team-report preview carries optional `posted {posted_at, posted_by}`; (2) `GET /telegram/team-chat` `bound_by` is a display name; (3) `GET /telegram/me` adds `quiet_hours` (display string from `TELEGRAM_QUIET_HOURS` + `TEAM_TZ`); (4) t.me reachable. User rows gain `telegram_linked: bool` (owner/lead/team: boolean only). Connect is two clicks (Connect issues, Open Telegram is a real anchor: popup blockers). `review_requested` also gets a bell tag. New FSD slices entities/Telegram, features/ConnectTelegram, ConnectTeamChat, PostTeamReport.
- 2026-11-08: Research gate (06-RESEARCH.md a7e1a45). **Accepted A1..A31 except A20**, as recommended:
  - **A1 accepted (amends D-05/D-06):** `assigned` is DMed only for a `CREATE` event with the user in `payload.assignees` or an `ASSIGNEE_CHANGE` with the user in `to − from`; every other event that tags an assignee `assigned` stays bell-only.
  - **A2 accepted (amends D-03/D-04):** 0016 rebuilds `notifications` in batch mode with `sqlite_autoincrement=True` (allowed on that table: no FTS, no triggers, nothing references it), keeping the CHECK `ck_notifications_event_or_reminder` text and every index; `outbound_telegram.notification_id` is a plain Integer, no FK.
  - A3 (`/bindchat@<bot> <token>`; `/start@<bot> <token>` and a bare `/bindchat <token>` also accepted), A4 (`is_topic_message`), A5 (`timeout=1`), A6 (`last_update_at`), A7/A8 (ambiguous outcomes: DMs retry, team parts fail `unknown_outcome`), A9/A10 (structured `header`+`blocks`, in-line fallback), A11 (UTF-16 visible length, budget 4000, a setting; UAT probe), A12, A13 (holds in memory), A14, A15 (re-queue failed parts), A16/A17 (review_requested by diffing `requested_reviewers` in `apply_pr_snapshot`, open PRs only), A18, **A19 (`quiet_hours` is an object `{start, end, tz, label}`; `label` is the display string such as "22:00–09:00 Moscow time", which the UI interpolates — supersedes the UI gate's "string")**, A21..A30, **A31 (CLI-only `telegram-test --username <u>`)**.
  - **A20 rejected for now:** no `pyproject`/lock change in this phase (httpx stays 0.28.1 as locked); noted as a follow-up.
- 2026-11-08: PLANNING DONE. 15 plans / 8 waves (7c58bc3). Checker r1: 0 B / 1 W (06-01 too big → split into 06-01 schema + 06-02 tracer); r2: 0 B / 0 W / 1 INFO (06-11 at 12 files: watch during execution). Probes (verify paths, failing directions) clean. Planner decision coverage 32/32. ROADMAP/STATE left untouched on the branch (merge-time edit).
- 2026-11-08 (from the main session): the lead created the production bot **@ulbi12_bot** ("Ulbi Project Team 12 Bot"); `can_join_groups=true`, **privacy mode on**. The token file is **`~/.ulbi/telegram-key`** (one line, mode 600) — supersedes `~/.ulbi/telegram-bot-token` in D-13/Specific Ideas. The bind design (D-17 as amended by A3: `/bindchat@<bot> <token>`, `/start@<bot> <token>` from `startgroup`) already works under privacy mode. The runbook (06-15) uses the new path.
