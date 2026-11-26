---
phase: 10-telegram-bot-queries
plan: 06
subsystem: telegram
tags: [telegram, bot, docs, adr, architecture, runbook, settings, gate]
status: complete

requires:
  - phase: 10-telegram-bot-queries
    provides: "10-01..10-05: the 15 commands, the gate, private chats, the answers' session, pacing and limits, the setMyCommands menu, team_upcoming"
provides:
  - "ADR 0028 Read-only bot queries in the team chat (amends ADR 0023 D-18), indexed, with its docAnchor case"
  - "docs/ARCHITECTURE.md flow 31 and rule 36, Components, Security model, Known gaps, Deviations; amended group-text sentences in flows 21 and 23"
  - "CLAUDE.md bot-queries paragraph, module lists, read-only invariant, key file paths"
  - "deploy/README.md Telegram: the worker's menu replaces BotFather /setcommands, Asking the bot, the D-24 entity probe on the dev bot"
  - "CHANGELOG Phase 10 entry"
  - "Settings → Telegram static hint line (D-16)"
affects: [10-07]

actuals:
  tokens: 41900
  tasks: 3
  commits: 4
plan_head_before: 84da61e1f191560ea62421d7d0f500bf53e37bbf
plan_head_after: aef4f7c33de0ded69c3a0bc2c7bd967b73bd4a9a

tech-stack:
  added: []
  patterns:
    - "A rule change to an earlier ADR is a new ADR plus a one-line 'Amended by' blockquote in the old one and an index status, with the old frontmatter status unchanged"

key-files:
  created:
    - docs/adr/0028-read-only-bot-queries.md
    - .planning/phases/10-telegram-bot-queries/deferred-items.md
  modified:
    - docs/adr/README.md
    - docs/adr/0023-telegram-notifications.md
    - ui/src/shared/lib/docAnchor.cases.json
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - deploy/README.md
    - CHANGELOG.md
    - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
    - ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx

key-decisions:
  - "ADR 0023's frontmatter status stays 'accepted' (docs_sync fails closed on an unknown ADR status); the amendment shows in the index as 'accepted (amended by 0028)' and in a blockquote under the frontmatter"
  - "The Settings hint shows whenever Telegram is on, so also during the waiting, timed-out and expired link states, not only in plain linked / not linked"
  - "The D-24 entity probe prints only the sorted entity types per message (safe -> [], raw -> ['bot_command', 'mention']), never the text, an id or a URL"

requirements-completed: [BOTQ-06]

duration: 35min
completed: 2026-11-14
---

# Phase 10 Plan 06: Docs, the Settings hint and the phase gate Summary

**ADR 0028 records the read-only bot queries and amends ADR 0023's group-text rule; ARCHITECTURE flow 31 and rule 36, CLAUDE.md, the Telegram runbook (the worker's menu instead of BotFather `/setcommands`, how to ask, the silent cases, the two log lines, the dev-bot entity probe) and the CHANGELOG describe the feature as built; Settings → Telegram shows "In the team chat: /t UL-123, /who, /week… — /help for all." while Telegram is on; and the whole phase passes its local gate with no contract, migration or MCP change.**

## Performance

- **Duration:** about 35 min (including a 16 min 40 s api suite)
- **Started:** 2026-11-14T07:43Z
- **Completed:** 2026-11-14T08:20Z
- **Tasks:** 3 (Task 3 as RED + GREEN commits)
- **Files:** 11 (2 created, 9 modified)

## Accomplishments

- **ADR 0028** (accepted, 2026-11-14): Context, the six options (inline mode rejected, mention triggers and card replies deferred, no answers in the poll transaction, one session per batch, spacing instead of dropping), the Decision (D-01, D-02, D-06/D-22, D-07/D-18 with the real constants, D-09/D-24, D-23, nothing lead-only, D-14/D-19, D-12, the D-18 amendment), Consequences (no migration/REST/MCP change, answers at most once, memory-only limits, team-wide data in the bound chat, privacy mode) and Follow-ups (the dev-bot probe for 10-07, the deferred ideas). Linked from ADR 0023's "Amended by" line and the index; its anchor case is in `docAnchor.cases.json`.
- **ARCHITECTURE:** intro sentence and "State as of Phase 10"; Components (Core kernel `bot_commands`, Services `telegram_query_service` and `meeting_service.team_upcoming`, Worker `telegram_queries` and the menu, Integrations `telegram_cards` and `setMyCommands`), "Extended by"; flows 21 and 23 amended; flow 31 in nine steps; rule 36; a Security model bullet; three Known gaps (at most once, memory-only limits, bare commands and privacy mode); ADR 0028 under Deviations.
- **CLAUDE.md:** the four modules in the architecture lists, `setMyCommands` in the worker paragraph, a "Bot queries" part in the Telegram bullet (commands, who may ask, the session, limits, scopes, no pings, the menu, no new env key, the Settings hint), the "Bot queries are read-only" invariant and five key file path rows. MCP stays 37 of 37. `.claude/CLAUDE.md` untouched.
- **deploy/README "Telegram":** the BotFather `/setcommands` block is replaced by the worker-published menu (scopes, overwrite, how to check it); "Asking the bot" (the commands, `/t@ulbi12_bot UL-123`, who gets answers, the silent cases, the limits, no new env key, the log lines); "The D-24 entity probe (once, on the dev bot)" in the A11 probe's form.
- **CHANGELOG:** "Unreleased — Phase 10: Telegram Bot Queries (no migration; MCP 37 of 37)".
- **Settings → Telegram:** one secondary small-font line under the card's content whenever `me.enabled`; none while loading, on a load error or with Telegram off. Static copy, no prop, no API call.

## Task Commits

1. **Task 1 (tracer): ADR 0028, index, ADR 0023 line, anchor case:** `3e62d86c` (docs)
2. **Task 2: ARCHITECTURE, CLAUDE.md, runbook, CHANGELOG:** `e96adf0a` (docs)
3. **Task 3: the Settings hint:** `9dd0559a` (test, RED), `aef4f7c3` (feat, GREEN)

## TDD Gate Compliance

RED `9dd0559a`: the 4 new tests ran; the two "shown once" cases failed (no hint yet), the two absence cases passed by construction. GREEN `aef4f7c3`: 39 of 39 in `ConnectTelegram.test.tsx`.

## Tracer gate

Task 1's automated verify was re-run after its commit (151 passed; docAnchor 79 passed) before Task 2 started; mode is interactive with `end-of-phase` human verify, so no checkpoint.

## Verification (the phase gate)

| Check | Result |
|---|---|
| Full api suite `pytest -q` | **6393 passed**, 3 deselected (load), 8 warnings, 0 failed, 16 min 40 s |
| `uvx ruff@0.17.2 check .` / `format --check .` | All checks passed / 340 files already formatted |
| Alembic | `heads`: `0022 (head)`; `upgrade head` + `check` on a scratch DB: "No new upgrade operations detected." |
| UI suite `npx vitest run` | **158 files, 3254 tests passed** with `--maxWorkers=4`; see the note below |
| `npx tsc -b` / `npx eslint .` | clean / clean |
| `npm run build` | built (the usual chunk-size warning) |
| Contract | `export_openapi` + `npm run codegen`, then `git diff --exit-code 9b2a0202 -- api/openapi.json ui/src/shared/api/generated api/alembic api/src/mcp_server`: no output |
| Task verifies | Task 1: 151 passed + 79 passed; Task 2: 157 passed (with `test_mcp_setup_doc.py`) + 79 passed; Task 3: 39 passed |

**UI suite note:** at default parallelism (18 cores) three runs each failed 3 to 8 timing tests, different ones each time, all in files this phase did not touch (`TzPage`, `DailyPage`, `PhaseEditor`: `findBy` timeouts). The same files pass alone (180 of 180), and the whole suite passes with 4 workers. Logged in `deferred-items.md`; not fixed (out of scope).

## Deviations from Plan

### Auto-fixed Issues

None.

### Other notes

- ADR 0028's link to `../ARCHITECTURE.md#31-telegram-bot-queries-command-gate-answer` was added in Task 2's commit, because the anchor exists only once flow 31 is written (the link test would fail in Task 1).
- Task 2 also added a "Bot queries" bullet to ARCHITECTURE's Security model and an intro sentence; neither was named in the plan, both describe the built behavior.
- The plan's executor rules say not to edit STATE.md / ROADMAP.md / REQUIREMENTS.md; the orchestrator asked for STATE and ROADMAP updates and the BOTQ-06 mark, so the orchestrator's instruction was followed (as in 10-01..10-05).
- The human check (the hint at 320 px and desktop) is left to the phase's end-of-phase UAT.

## Known Stubs

None.

## Threat Flags

None. No endpoint, auth path or schema change. T-10-30: the docs name env keys only; the added lines were scanned for 7+ digit numbers (none); the probe prints entity types only. T-10-31: ADR 0028 + the "Amended by" line + the index status. T-10-SC: nothing installed.

## Self-Check: PASSED

- FOUND: docs/adr/0028-read-only-bot-queries.md, deferred-items.md and all 9 modified files
- FOUND commits on HEAD: 3e62d86c, e96adf0a, 9dd0559a, aef4f7c3; 4 commits measured from plan_head_before
