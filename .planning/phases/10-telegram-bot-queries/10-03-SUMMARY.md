---
phase: 10-telegram-bot-queries
plan: 03
subsystem: telegram
tags: [telegram, bot, team-status, cycles, daily, plain-text]
status: complete

requires:
  - phase: 10-telegram-bot-queries
    provides: "10-01: Batch (memoised team_status), HANDLERS, answer, safe, size_of, LIST_CAP, the PR word maps, telegram_query_helpers"
provides:
  - "telegram_cards: fit_lines(header, rows, cap=, link=, budget=), fit_sections, Section, more_line, empty_answer, TITLE_IN_LIST, BLOCKER_MAX, TicketRef, short"
  - "telegram_cards: render_who, render_stuck, render_review, render_daily, render_week, render_free, render_blocked and their frozen views"
  - "telegram_query_service: handlers who, stuck, review, daily, week, free, blocked"
affects: [10-04, 10-05, 10-06, 10-07]

actuals:
  tokens: 13600
  tasks: 3
  commits: 5
plan_head_before: 977c5fbd887223b7561f093344c8d1584ac1cfef
plan_head_after: 9aed1619ff2b8f10a0a837f681a05bdbec2f6700

tech-stack:
  added: []
  patterns:
    - "List answers: header, at most 15 rows that fit the budget, then '…and N more → <link>' or the bare link; section headings are not rows and never stand alone"
    - "Empty list answers: one plain sentence and the page link"

key-files:
  created: []
  modified:
    - api/src/integrations/telegram_cards.py
    - api/src/services/telegram_query_service.py
    - api/src/tests/test_telegram_cards.py
    - api/src/tests/test_telegram_queries.py

key-decisions:
  - "fit_lines takes (header, rows, cap, link, budget) as the plan specifies; 10-01's (lines, budget) fitter used by the /t card is renamed fit_text"
  - "fit_sections reserves the longest possible closing line while adding rows, cuts only a first row longer than the room, and runs fit_text last as a backstop, so the budget always holds"
  - "/review keeps its queue header above 'No PRs waiting for review.' (the queue count is still the answer); a blank PR title is '(no title)', no author 'unknown author'"
  - "/daily omits 'Not posted yet' when everyone posted, cuts that names line at 600 characters, and shows the 'Blockers:' heading only above a blocker"
  - "/blocked lists a BLOCKED ticket only under Blocked (with its open needs as 'waits for'); 'Waiting on other tickets' rows show the status and the needs, not the assignees"
  - "Assignee names in /stuck, /week and /blocked are sorted case-insensitively, as on the /t card"

patterns-established:
  - "A team handler builds a frozen view from one read model and passes ready strings (ISO dates) to a pure render_* function"

requirements-completed: []

duration: 15min
completed: 2026-11-14
---

# Phase 10 Plan 03: Team answers (/who, /stuck, /review, /daily, /week, /free, /blocked) Summary

**Seven team commands now answer in the team chat and in linked private chats. `/who`, `/stuck` and `/review` read the batch's one memoised `team_status`, `/daily` reads `day_view` (blockers only), and `/week`, `/free` and `/blocked` read `cycle_detail`, `cycle_unassigned`, `cycle_progress` and `row_summaries`. Every list is capped at 15 rows, ends with "…and N more → link" when cut, and fits the UTF-16 budget. Every people-written field goes through `safe`.**

## Performance

- **Duration:** about 15 min
- **Completed:** 2026-11-14
- **Tasks:** 3 (Tasks 2 and 3 each as a RED commit and a GREEN commit)
- **Files modified:** 4

## Accomplishments

- `fit_sections` / `fit_lines`: a header, rows up to the cap while they fit, then the closing line. Headings (statuses, "Blocked", "Blockers:") don't count toward the cap and appear only above a shown row. A single row longer than the room is cut with `cut_line`.
- `/who`: one row per person in the Team page's order, for example `Alice: UL-1 Login form (IN_PROGRESS); in review UL-2 Signup page` or `Bob: free · next UL-3 Docs pass`. It shows no WIP numbers, and a test checks that the only digits next to a person are inside ticket keys.
- `/stuck`: `UL-5 <title> · IN_PROGRESS · stuck 4 days · Alice` and `… · daily blocker (Bob, 2026-11-11) · Unassigned`. When nothing is stuck it answers "Nothing is stuck."
- `/review`: `Review queue: N of L` plus ` · full` or ` · over the limit`. Each PR row has the keys, the title, the author (name, else login) and the review and CI words. It never shows a PR number, repo or URL.
- `/daily`: `Daily · <day> · posted X of Y`, `Not posted yet: …`, then `Blockers:` with one `Name: …` line per blocker cut at 120 characters. A test checks that Progress and Help texts never appear.
- `/week`: `Week <key> · D of T done` from `cycle_progress` (WONTFIX not counted), then IN_PROGRESS, IN_REVIEW, BLOCKED and TODO groups with assignee names.
- `/free`: the week's unassigned open tickets, ready ones first and then by id. Each row shows the size and either `✓ ready` or `✗ waits for UL-x, …`.
- `/blocked`: a "Blocked" section, then "Waiting on other tickets" (open, not BLOCKED, not ready). Each ticket appears once, and closed tickets never appear.

## Task Commits

1. **Task 1: Tracer, `/who@bot` through the real tick:** `86f33dcd` (feat)
2. **Task 2: `/stuck`, `/review`, `/daily`:** `b045ee8c` (test, RED), `7c5ce064` (feat, GREEN)
3. **Task 3: `/week`, `/free`, `/blocked`:** `30351c6b` (test, RED), `9aed1619` (feat, GREEN)

## Files Created/Modified

- `api/src/integrations/telegram_cards.py`: the list fitter, the seven renderers and their frozen views. It still imports only the stdlib, `telegram_format` and `bot_commands`.
- `api/src/services/telegram_query_service.py`: the seven handlers, registered in `HANDLERS`.
- `api/src/tests/test_telegram_cards.py`: fitter, renderer, neutralising and 40-row emoji budget tests.
- `api/src/tests/test_telegram_queries.py`: the `/who` tick tracer, service-level tests for each command, a check that all seven are registered, and the generic `_query` helper.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `fit_lines` already existed with another signature**
- **Found during:** Task 1
- **Issue:** 10-01 shipped `fit_lines(lines, budget)` for the `/t` card. This plan (and 10-04's interface list) needs `fit_lines(header, rows, *, cap, link, budget)`.
- **Fix:** the card fitter is renamed `fit_text` and `render_cards` calls it. `fit_lines` now has the planned signature, and the module docstring lists both. Nothing outside the module used the old name.
- **Files modified:** `api/src/integrations/telegram_cards.py`
- **Commit:** `86f33dcd`

### Other notes

- Some empty-state wording wasn't fixed by the plan, so I chose it: `/week` with no open ticket answers "No open tickets this week." under its header, and `/review` keeps the queue header above "No PRs waiting for review."
- The tick tracer seeds over REST inside a frozen clock (`_travel(NOW)`), so it doesn't depend on the real date.
- The plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md, but the orchestrator asked for STATE and ROADMAP updates. I followed the orchestrator, as in 10-01 and 10-02. BOTQ-04 is not marked complete: `/me`, `/meetings`, `/phase`, `/roadmap`, `/tz` and `/find` come in 10-04.

## Verification

- `pytest -q src/tests/test_telegram_cards.py src/tests/test_telegram_queries.py src/tests/test_telegram_query_poll.py src/tests/test_cycles.py`: 158 passed.
- `pytest -q src/tests/test_layering.py src/tests/test_telegram_isolation.py src/tests/test_telegram_secrets.py src/tests/test_bot_commands.py`: 941 passed.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- I did not run the full api suite (orchestrator testing budget; plan 10-06 runs the phase gate).
- Acceptance greps all match: `def fit_lines`, `def render_who`, `more →`, the six other `render_*`, `BLOCKER_MAX = 120`, `day_view`, `prs_waiting_review`, `cycle_detail`, `cycle_unassigned`, `row_summaries`, `cycle_progress`, and the seven registrations.

## Threat Flags

None. There are no new endpoints, tables or log lines. T-10-15..T-10-18 are mitigated as planned: no WIP or lead-only fields are read, `safe` is applied to every people-written field, `fit_sections` enforces the budget, and the daily handler passes only names and blocker texts.

## Issues Encountered

None.

## Next Phase Readiness

- 10-04 can reuse `fit_lines`, `fit_sections`, `empty_answer`, `short`, `TicketRef`, `TITLE_IN_LIST` and the `_query` helper in `test_telegram_queries.py`.

## Self-Check: PASSED

- All 4 modified files exist. Commits 86f33dcd, b045ee8c, 7c5ce064, 30351c6b and 9aed1619 are on HEAD, and 5 commits are measured from plan_head_before.
