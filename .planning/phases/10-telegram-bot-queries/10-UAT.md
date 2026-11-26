---
status: partial
phase: 10-telegram-bot-queries
source: [10-VERIFICATION.md]
started: 2026-11-14T17:30:58Z
updated: 2026-11-14T17:30:58Z
deferred_by: the lead, 2026-11-14 ("test will do later, after phase 11")
---

## Current Test

number: 1
name: Dev-bot walk-through (plan 10-07, Tasks 1-2)
expected: |
  See test 1 below.
awaiting: the lead's yes (deferred until after Phase 11)

## Tests

### 1. Dev-bot walk-through (plan 10-07 Task 1 checkpoint, then Task 2)
On a DEV bot only (never @ulbi12_bot, never the production team chat), privacy mode on, in a test supergroup with Topics bound as the team chat through the local stack: `/t@<devbot> UL-n` in a topic, `/help@<devbot>`, open the `/` menu, a bare `/t UL-n` right after the bot posted; then in a linked private chat `/me`, `/meetings`, `/help`.
expected: the card arrives as a reply in the same topic with every D-10 line; /help lists the 15 commands in the `/cmd@<devbot>` form; the menu shows English descriptions (group 15, private 15 + stop); the bare-command result is recorded either way; private /me shows mentions and the report status, /meetings the user's own meetings in their zone with no call link, the private help ends with "Send /stop to disconnect."
result: pass (private chat)
evidence: 2026-11-26, after the deploy of release 20261125-221208-00078b24, the lead asked @ulbi12_bot in their linked private chat (`/t UL-157`, `/help`, `/me`, the `/` menu) and reported "bot answer is ok!"; the worker's `telegram_state.last_update_at` moved to 04:30:50 UTC and its log shows no `telegram: query … failed` line. By the lead's choice this ran on the production bot instead of a dev bot. The team-chat part (`/who@ulbi12_bot` in a topic) was not run: no team chat is bound on production (`team_chat_id` empty).

### 2. The D-24 entity probe (plan 10-07 Task 3) — DEPLOY PRECONDITION
Run the snippet in `deploy/README.md` "Telegram" ("The D-24 entity probe") on the dev bot only. Also include a string like `тест/stop` (verifier note: `safe` leaves a `/` after a non-ASCII letter).
expected: `safe -> []` and `raw -> ['bot_command', 'mention']`; the result is recorded in ADR 0028 Follow-ups and a 10-07 SUMMARY, with no token, chat id or Telegram id. On failure: the 10-07 fallback neutraliser, then the probe again. Until it passes, threat T-10-36 counts as OPEN/high and Phase 10 is not deployed.
result: pass
evidence: 2026-11-26 on the production bot (the lead's choice), two plain-text messages to the lead's own private chat sent from the worker container with no `getUpdates`: `safe -> []`, `raw -> ['bot_command', 'mention']`. Recorded in ADR 0028 Follow-ups (562bb7c8).

### 3. Settings → Telegram hint, visual
At 320 px and on desktop, Telegram on (linked and not linked), with a long bot username.
expected: one secondary line under the card that wraps cleanly, never overflows, and is absent while Telegram is off.
result: [pending]

## Summary

total: 3
passed: 2
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps

None found by automated verification (10-VERIFICATION.md: human_needed, 5/7, 0 failed). Resume with `/gsd-verify-work 10` after the lead's yes.
