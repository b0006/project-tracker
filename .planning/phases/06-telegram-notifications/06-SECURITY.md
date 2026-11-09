---
phase: "6"
slug: "telegram-notifications"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-11-09"
threats_total: 44
threats_closed: 44
---

# Phase 6 — Security

> Per-phase security contract: threat register, accepted risks and audit trail. The register comes from the 15 PLAN `<threat_model>` blocks: T-06-01..T-06-43, plus T-06-SC in every plan. gsd-security-auditor verified each mitigation in code and tests on 2026-11-09, after three code-review rounds. Those rounds strengthened several mitigations:
> - the binding generation, plus `text_sha256` and `binding_gen` on the post confirm;
> - a lead reset unlinks Telegram and supersedes link tokens;
> - the redaction filter also on the httpx/httpcore loggers;
> - the cooperative step deadline;
> - expiry of old rows.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Worker → Telegram Bot API | `getUpdates` long polling, `sendMessage`, `getMe`, `deleteWebhook` over httpx, with no DB session open. The token is in the URL path. | The bot token (secret); DM and report text; chat ids |
| Telegram → worker (inbound updates) | Updates arrive only through the bot's own authenticated `getUpdates`. There is no webhook route. | `/start <token>`, `/bindchat@bot <token>`, `/stop`, `my_chat_member`; sender and chat ids |
| Signed-in browser → `/telegram/*` REST | Link, unlink and notify (own user only); team-chat token, status and unbind (lead only); `POST /reports/team/telegram` (lead only) | One-time deep links and bind commands (secret until spent); the DM switch |
| MCP client → `post_team_report` | Lead only; preview by default; `confirm` needs `text_sha256` and `binding_gen` | Report text (wrapped as untrusted); chat title (untrusted) |
| Bell (`notifications`) → fan-out | A worker reads notices above a watermark (AUTOINCREMENT ids). The request path is untouched. | Ticket key and title, actor name, comment excerpt (≤ 300 chars) |
| Operator → box env file | `~/.ulbi/telegram-key` is piped into `/etc/ulbi-tracker/ulbi-tracker.env` as `TELEGRAM_BOT_TOKEN`, never echoed | The bot token (secret) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-06-01 | Info disclosure | telegram_client | high | mitigate | httpx/httpcore loggers pinned to WARNING, with the redaction filter on them; redacting `__repr__`; `call` never raises and returns short codes; class names only in logs | closed |
| T-06-02 | Spoofing / replay | `/start` bind | high | mitigate | `token_urlsafe(24)`, stored as sha256; 30 min; single use; superseded on reissue; private chat with chat.id == from.id; active non-system user; the same reply for every failure | closed |
| T-06-03 | Tampering | migration 0016 notifications rebuild | medium | mitigate | Batch rebuild with AUTOINCREMENT; CHECK re-created with the 0015 text; indexes and FKs kept; watermark seeded; downgrade keeps rows | closed |
| T-06-04 | Spoofing | inbound updates | low | accept | Only our own authenticated `getUpdates`; no webhook route; a bad update is skipped per savepoint | closed (accepted, AR-01) |
| T-06-05 | Spoofing | review_requested producer | medium | mitigate | Read-only `_match_accounts` (bound id first; login only when unbound or equal); inactive and system users skipped | closed |
| T-06-06 | Info disclosure | blocked_on_you / review_requested | low | mitigate | `only_recipients` = assignees or mapped reviewers; actor excluded | closed |
| T-06-07 | DoS / abuse | `POST /telegram/link`, team token | medium | mitigate | 10 per hour per user, counted in the DB → 429 `rate_limited`; supersede | closed |
| T-06-08 | Info disclosure | `/telegram/me`, schemas | high | mitigate | No chat or thread id in any schema or in `openapi.json`; token never logged | closed |
| T-06-09 | DoS | bot replies | medium | mitigate | One reply per chat per batch, five per tick within 3 s; fixed help text that never echoes input; no parse mode | closed |
| T-06-10 | EoP | deactivated / reset user | medium | mitigate | Deactivation and lead reset supersede tokens; a reset also unlinks the chat; bind requires an active non-system user | closed |
| T-06-11 | EoP | new routes | high | mitigate | `get_current_user` on every route; forced-change matrix parametrised over `app.routes` | closed |
| T-06-12 | Info disclosure | `TELEGRAM_API_BASE` | high | mitigate | Production refuses any base other than https://api.telegram.org; the error names the setting only | closed |
| T-06-13 | Info disclosure | remote-install.sh, .env.example | high | mitigate | Only an emptiness test on the value, `unset` afterwards, xtrace off around env reads; empty example value | closed |
| T-06-14 | Info disclosure | retention | low | mitigate | Prune after 7 days; hashes only; DM bodies nulled at every final outcome. Failed team parts keep their body until the prune, for an exact re-post (review WR-04) | closed |
| T-06-15 | Info disclosure | deep link in the browser | medium | mitigate | Not cached (`invalidatesTags: []`, `req.reset()`); DevTools redact `url`, `startgroup_url`, `command` | closed |
| T-06-16 | XSS | username, handle | medium | mitigate | React text only | closed |
| T-06-17 | Tampering / disclosure | DM content | high | mitigate | `html.escape(quote=False)` on every user string; path-only links to `PUBLIC_UI_URL`; reason, key, title, actor and a 300-char excerpt only | closed |
| T-06-18 | Disclosure / spam | fan-out eligibility | high | mitigate | A1 filter (`wants_dm`); `may_get_dms` checked at fan-out and again at claim | closed |
| T-06-19 | DoS | flood after an outage | medium | mitigate | `TELEGRAM_DM_MAX_AGE` (6 h); watermark advances without a token; claim-time expiry (DMs 6 h, team parts 24 h) | closed |
| T-06-20 | Spoofing / EoP | team-chat bind | high | mitigate | Group or supergroup only; bots and `sender_chat` refused; live single-use token; still-active lead; `from.id` equals that lead's linked chat; silent in the group, one INFO reason line with no ids | closed |
| T-06-21 | EoP | team-chat routes | high | mitigate | `require_lead` first in the service; authz matrix rows, including the unconfigured lists | closed |
| T-06-22 | Info disclosure | group conversation | medium | mitigate | Privacy mode on; only bind commands are acted on; other text is never stored or logged; no ids in responses | closed |
| T-06-23 | Tampering | supergroup migration, bot removal | low | mitigate | Migrate only for the bound chat (the generation is kept); removal marks the binding broken and fails waiting parts | closed |
| T-06-24 | Info disclosure | worker logging | high | mitigate | Redaction filter: `getMessage()` first, tracebacks redacted, bare token shape; installed on root handlers and the HTTP loggers; real httpx DEBUG test | closed |
| T-06-25 | DoS | tracker under a Telegram outage | high | mitigate | Request path untouched (layering tests, including transitive imports); each sub-step isolated; cooperative deadline; budgets ≤ 40 s; isolation suite (every failure mode equals Telegram off) | closed |
| T-06-26 | DoS / spam | DM rate | medium | mitigate | 60 s per-chat interval; quiet hours by `TEAM_TZ`, re-checked at claim; 10 per tick; provider-wide 429 hold; one digest per chat | closed |
| T-06-27 | Info disclosure | blocked or departed user | medium | mitigate | 403 or chat-not-found → skip and unlink (only if the chat is still theirs); re-check at claim; team lease → `unknown_outcome`, never resent | closed |
| T-06-28 | Info disclosure | startgroup URL, `/bindchat` command | medium | mitigate | Not cached; modal destroyed on close; DevTools redaction; expiry from receipt | closed |
| T-06-29 | XSS | chat title, binder name | medium | mitigate | React text only | closed |
| T-06-30 | EoP | `POST /reports/team/telegram` | high | mitigate | `require_lead` first in `post_team_report` | closed |
| T-06-31 | Repudiation / tampering | duplicate or misdirected posts | medium | mitigate | Preview by default; confirm needs `text_sha256` + `binding_gen` (409 `report_changed` / `team_chat_changed` / `team_chat_broken`); key `r:<gen>:<cycle>:<sha>`; `already_posted`; one posting at a time in confirm order; 3 s gap; ambiguous → `unknown_outcome`; `posted_by` | closed |
| T-06-32 | Tampering | HTML injection in the report | medium | mitigate | Every line escaped, only `<b>`; property test (visible text == plain, tags balanced) | closed |
| T-06-33 | Info disclosure | posted content | low | accept | The post is exactly `team_text`, which the lead already copies (D-21) | closed (accepted, AR-02) |
| T-06-34 | Prompt injection / unintended post | MCP `post_team_report` | high | mitigate | `confirm=False` default; `untrusted()` on parts and titles; no title in error detail; never auto-approved | closed |
| T-06-35 | EoP | MCP bypasses FastAPI deps | high | mitigate | `_actor(db)` first, `require_lead` in the service; MCP authz and forced-change matrices | closed |
| T-06-36 | Spoofing / spam | CLI `telegram-test` | low | mitigate | CLI only; linked, active, non-system, DMs on; fixed text | closed |
| T-06-37 | Double post | confirm button | medium | mitigate | Ref guard and `confirmLoading`; server `already_posted`; OK stays off until a refreshed preview arrives | closed |
| T-06-38 | XSS | report parts, chat title | medium | mitigate | React text node (`ChannelText`) | closed |
| T-06-39 | Info disclosure | `/github/status` Telegram block | medium | mitigate | `require_lead` before `status_counts`; counts and booleans only | closed |
| T-06-40 | Info disclosure | `telegram_linked` on user rows | medium | mitigate | Boolean only; the chat id is never copied | closed |
| T-06-41 | Info disclosure | docs, runbook | high | mitigate | Token piped from `~/.ulbi/telegram-key` with a mode-600 check, never on argv or echoed; leak check from a mktemp file; dev bot advised; only fake tokens in the repo | closed |
| T-06-42 | Operational misuse | runbook | medium | mitigate | Privacy mode stays on; bind as yourself, not as an anonymous admin; second-poller 409; rotate via BotFather `/revoke`, then pipe and recreate | closed |
| T-06-43 | Info disclosure | `TELEGRAM_BOT_TOKEN` setting | medium | mitigate | Empty default; `hide_input_in_errors`; no validator message carries it | closed |
| T-06-SC | Tampering | package installs (all 15 plans) | high | mitigate | No change to pyproject, uv.lock or the package files; httpx 0.28.1 locked; Docker installs `--locked` | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-01 | T-06-04 | Inbound updates come only from the bot's own authenticated `getUpdates`, and no webhook exists. A malformed update is skipped, and the offset still advances. | Lane A orchestrator (YOLO, D-14) | 2026-11-09 |
| AR-02 | T-06-33 | The team chat receives exactly the `team_text` the lead already copies today, posted only on the lead's explicit confirm. | Lane A orchestrator (D-21) | 2026-11-09 |
| AR-03 | review core IN-06 / deploy WR-06 | The api container receives `TELEGRAM_BOT_TOKEN` through the shared env file. It never imports the client (layering test) and uses the value as an on/off switch only. Follow-up: a worker-only env file or an `enabled` flag (ADR 0022). | Lane A orchestrator | 2026-11-09 |
| AR-04 | review outbox IN-02 | A PR naming N tickets sends N review notices: one bell entry per ticket, by design. A product call, not a Telegram defect. | Lane A orchestrator | 2026-11-09 |
| AR-05 | review outbox IN-03 | An out-of-order GitHub snapshot within the same second can re-notify a reviewer once. Low impact. | Lane A orchestrator | 2026-11-09 |
| AR-06 | review outbox IN-06 | CI failing on your own push sends you `blocked_on_you`, matching the bell (D-07). | Lane A orchestrator | 2026-11-09 |
| AR-07 | review R2 IN-05 | A re-post after a partial failure counts every part in the preview and button, while only the failed parts are resent. The chat still ends complete. Known gap in ARCHITECTURE; needs a `resend_parts` field. | Lane A orchestrator | 2026-11-09 |
| AR-08 | research A20 | No `httpx<1` cap in pyproject. `uv.lock` pins 0.28.1, and the image installs `--locked`. Follow-up in ADR 0022. | Lane A orchestrator (research gate) | 2026-11-09 |
| AR-09 | ADR 0022 | Sent does not mean seen. A rare duplicate DM can follow an ambiguous send (one retry, then `unknown_outcome`). Updates older than 24 h are dropped by Telegram. | Lane A orchestrator | 2026-11-09 |
| AR-10 | review R2 IN-08 | A lead's password reset leaves a team chat that account bound in place. The binding is a chat, not a credential, and the lead can unbind it. | Lane A orchestrator | 2026-11-09 |

*Accepted risks do not resurface in future audit runs.*

**Closed operational step (deploy IN-08 / ui IN-05, 2026-11-09):** Cloudflare's edge injected the Web Analytics beacon, which the CSP blocks. The zone's lite Web Analytics ruleset allows one rule only (the catch-all), so ulbi cannot be excluded there without turning analytics off zone-wide; instead the SPA shell sends `Cache-Control: no-store, no-transform`, which stops the injection for ulbi alone (effective with the next deploy; check in `deploy/README.md`).

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-09 | 44 | 44 | 0 | gsd-security-auditor (static, read-only; after review rounds R1–R3) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-09
