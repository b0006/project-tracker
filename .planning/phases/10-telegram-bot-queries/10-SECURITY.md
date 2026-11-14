---
phase: "10"
slug: "telegram-bot-queries"
status: secured
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
threats_total: 37
threats_closed: 37
accepted: 1
open_non_blocking: 0
asvs_level: 1
block_on: high
created: "2026-11-14"
audited_head: "fa954f43"
---

# Phase 10 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. The register was written at plan time: T-10-01..T-10-36, plus the T-10-SC supply-chain row that each of the seven plans carries. The gsd-security-auditor checked every mitigation in the code on `feat/telegram-queries` (diff base 9b2a0202, HEAD fa954f43). That check included the code that WR-01..WR-04 and IN-01, IN-03, IN-05..IN-08 changed after the plans (10-REVIEW-FIX.md). Verdict: **SECURED**, 37/37 closed, 0 open.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Telegram → worker poll | Updates from any chat reach `apply_updates`; only the bound team chat (unbroken) and linked, active, non-system private chats pass the gate | Command text (untrusted), sender and chat ids (never logged) |
| Worker answers → Telegram chat | Read-model data rendered as plain text into the team chat or a private chat | Ticket keys and titles, names, statuses, team-audience meeting titles and times, daily blocker lines |
| Read models → group scope | Lead-only and per-person data must not reach the group | Meetings (team audience only via `team_upcoming`), `/me` (no mentions or report status in the group), docs (never searched) |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Evidence (summary) | Status |
|-----------|----------|-----------|----------|-------------|--------------------|--------|
| T-10-01 | Info disclosure | intake gate | high | mitigate | `telegram_service.py:875-878`; re-check `telegram_query_service.py:93-96`; unbound / other group / broken binding tests | closed |
| T-10-02 | Spoofing | intake gate | medium | mitigate | `is_bot` / `sender_chat` refusal `telegram_service.py:877`; silence matrix | closed |
| T-10-03 | Tampering | `telegram_cards.safe` | high | mitigate | `safe` on every people-written field; `test_safe`, `test_people_written_text_never_pings`, hidden-character tests | closed |
| T-10-04 | Tampering | `Reply.payload` | medium | mitigate | no `parse_mode`; tracer assertions | closed |
| T-10-05 | Info disclosure | logging | high | mitigate | five new log lines carry code / class / count / allow-listed command only; `QueryIntent.__repr__` | closed |
| T-10-06 | DoS | answers session | high | mitigate | savepoint per query, outer catch; failing-query tests keep bind and offset | closed |
| T-10-07 | DoS | write lock | medium | mitigate | one session per batch, time checked before each intent, cap 5 | closed |
| T-10-08 | Tampering | `ensure_current` | medium | mitigate | runs first, worker commits; Monday week-boundary test | closed |
| T-10-09 | EoP | parser | medium | mitigate | ASCII `re.A`, `parse_ticket_ref` only, `MAX_REFS=3`, `RAW_MAX=200` | closed |
| T-10-10 | Info disclosure | private gate | high | mitigate | `_linked_private_user`; deactivated / system / foreign-sender cases | closed |
| T-10-11 | Info disclosure | oracle | medium | mitigate | fixed `HELP_TEXT` for unlinked chats, no group log line | closed |
| T-10-12 | Info disclosure | forum topics | low | mitigate | thread rule + `reply_parameters`; topic tests | closed |
| T-10-13 | EoP | same-batch revocation | medium | mitigate | `still_allowed` in the answers session; `/stop` and bot-removed tests | closed |
| T-10-14 | Info disclosure | non-query text | medium | mitigate | never stored or logged; log + 4-table scan test | closed |
| T-10-15 | Info disclosure | `/who` | medium | mitigate | no WIP numbers; test | closed |
| T-10-16 | Tampering | every renderer | high | mitigate | `safe` per field with `@`/`/word` tests (author login shares the same path) | closed |
| T-10-17 | DoS | message budget | medium | mitigate | `fit_sections` / `fit_lines` / `fit_text`, emoji and surrogate tests | closed |
| T-10-18 | Info disclosure | `/daily` | low | mitigate | only name, posted flag, blocker; secret Progress/Help absent | closed |
| T-10-19 | Info disclosure | `/meetings` group | high | mitigate | `team_upcoming` filters `audience == "team"`; `TeamOccurrenceView` has no call/doc/notes/RSVP/id; `test_meetings_visibility.py` case | closed |
| T-10-20 | Info disclosure | `/me` group | medium | mitigate | mentions and report status private only | closed |
| T-10-21 | Info disclosure | `/find` | medium | mitigate | tickets/comments FTS only, never docs | closed |
| T-10-22 | Tampering | echo | medium | mitigate | only normalised phase numbers echoed; `/find` never echoes | closed |
| T-10-23 | Info disclosure | call links | low | mitigate | no handler reads `call_url` | closed |
| T-10-24 | DoS | rate limits | high | mitigate | 15/6/10 per minute, queue 5/20, 60 s age | closed |
| T-10-25 | DoS | pacing | medium | mitigate | 3 s team spacing, one answer per chat per tick, reply budgets | closed |
| T-10-26 | Info disclosure | log sweep | high | mitigate | DEBUG sweep with httpx pinned and unpinned: no token, text, ids or names | closed |
| T-10-27 | Tampering | read-only | high | mitigate | every handler writes no tracker row; import lock in `test_layering.py` | closed |
| T-10-28 | DoS | `setMyCommands` | low | mitigate | logged by code, never raises, after the identity session closes | closed |
| T-10-29 | EoP | layering | medium | mitigate | api, MCP and CLI never load `worker.telegram_queries` | closed |
| T-10-30 | Info disclosure | docs | medium | mitigate | added docs carry key names only | closed |
| T-10-31 | Repudiation | ADR trail | low | mitigate | ADR 0028, ADR 0023 "Amended by", index rows | closed |
| T-10-32 | Info disclosure | Settings hint | low | accept | static copy plus the public bot username, only while Telegram is on | closed (accepted) |
| T-10-33 | DoS | real-bot check | high | mitigate | dev bot only (10-07 plan gate; runbook) | closed (plan gate; 10-07 not executed) |
| T-10-34 | Spoofing | real-bot check | high | mitigate | blocking-human checkpoint before any send | closed (plan gate; 10-07 not executed) |
| T-10-35 | Info disclosure | entity probe | high | mitigate | probe prints entity types only; no token or id committed | closed (plan gate; 10-07 not executed) |
| T-10-36 | Tampering | `＠`/`／` on real Telegram | high | mitigate | probe + fallback in 10-07; runbook "do not deploy" on failure | closed (plan gate; 10-07 not executed) — **reopen as OPEN/high if Phase 10 ships before the probe passes** |
| T-10-SC | Tampering | supply chain | high | mitigate | no dependency, lockfile, Dockerfile, contract, migration or MCP change since 9b2a0202 | closed |

## Accepted Risks Log

1. **T-10-32 (low):** the Settings → Telegram command hint (static copy plus the public bot username).
2. **IN-02:** `/find` also matches ticket bodies and comments, so anyone in the team chat can test whether a word appears in them. Every member can already read every ticket; D-11 locks `search_ticket_ids`.
3. **IN-04:** answers are not spaced against team-report parts to the same chat, and a 429 on a reply is ignored (replies are best effort by ADR 0023; report parts have their own backoff). Residual of T-10-25.
4. **IN-09:** with `TELEGRAM_TEXT_BUDGET` near its 500 minimum, `/t` can drop whole trailing cards; the answer still fits. Residual of T-10-17.
5. **ADR 0028 design trade-offs:** an answer goes out at most once (a crash after the poll commit loses the question); limits and the queue live in memory (one worker); binding the team chat to a group with outsiders shows team data to them.

## Unregistered flags (non-blocking)

- **IN-03:** a deactivated person who stays in the team chat keeps read access (D-02: anyone in the chat). Process control only: `deploy/README.md` "Telegram" Off-boarding says to remove them from the chat.
- **IN-02:** the `/find` body/comment matching above (T-10-21 covers docs only).

## Deploy precondition

T-10-36 and the A1 assumption behind T-10-03 are closed only by plan 10-07's blocking checkpoint and the runbook line. Nothing in `deploy/scripts/deploy.sh` enforces it. **Do not deploy Phase 10 until the 10-07 entity probe passes on the dev bot with the lead's yes and its result is recorded in ADR 0028's Follow-ups.**

## Audit Trail

| Date | Event | By |
|------|-------|----|
| 2026-11-14 | Register authored at plan time (10-01..10-07) | gsd-planner |
| 2026-11-14 | Code review fixes WR-01..WR-04, IN-01, IN-03, IN-05..IN-08 | gsd-code-fixer |
| 2026-11-14 | Mitigations verified at fa954f43: SECURED, 37/37 closed, 0 open | gsd-security-auditor |
