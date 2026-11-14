---
phase: 10-telegram-bot-queries
plan: 04
subsystem: telegram
tags: [telegram, bot, meetings, my-work, roadmap, tz, search, visibility, plain-text]
status: complete

requires:
  - phase: 10-telegram-bot-queries
    provides: "10-01: Batch, HANDLERS, answer, safe; 10-02: private intents with user_id; 10-03: fit_lines, fit_sections, empty_answer, short, TicketRef, PrRow, the _query helper"
provides:
  - "meeting_service.team_upcoming and TeamOccurrenceView (team meetings only, no call link, doc or notes path, RSVP or id)"
  - "telegram_cards: MEETINGS_CAP, MeetingRow, render_meetings; LINK_TO_USE_ME, MeView, render_me; USAGE_PHASE, phase_not_found, PhaseCard, render_phase; RoadmapRow, render_roadmap; render_tz; FIND_CAP, USAGE_FIND, FIND_MORE, FindRow, render_find"
  - "telegram_query_service: handlers me, meetings, phase, roadmap, tz, find; HANDLERS covers all 15 QUERY_COMMANDS"
affects: [10-05, 10-06, 10-07]

actuals:
  tokens: 11900
  tasks: 3
  commits: 5
plan_head_before: 39c7f81144990701f93168600524cf416722b2e9
plan_head_after: dd03ea1699e1a4e899ee9f7a887ff2045921a46f

tech-stack:
  added: []
  patterns:
    - "A team-chat read with no actor filters its own audience and returns a view type that cannot carry private fields (team_upcoming / TeamOccurrenceView)"
    - "Private-only parts of an answer are None in the view for the team scope, so the renderer cannot show them"

key-files:
  created: []
  modified:
    - api/src/services/meeting_service.py
    - api/src/integrations/telegram_cards.py
    - api/src/services/telegram_query_service.py
    - api/src/tests/test_meetings_visibility.py
    - api/src/tests/test_telegram_cards.py
    - api/src/tests/test_telegram_queries.py

key-decisions:
  - "team_upcoming expands [now, now + days) with list_occurrences' overlap rule, so a call already under way is listed; a cancelled series is left out entirely"
  - "/meetings headers: 'Team meetings · next 7 days' in the group, 'Your meetings · next 7 days' in private; a private chat without a resolvable user answers nothing"
  - "/me puts 'Friday report: <status>' under the name line (private only), then the week's status groups, 'Reviews waiting for you:' and 'Mentions:' (private only); a mention row is 'UL-n <title>', never the comment"
  - "/phase answers the usage line for anything but exactly one argument; ready and blocked are counted among the phase's open tickets from phase_graph; the readiness line is left out when it has no open tickets"
  - "/find has no header: rows 'UL-n · STATUS · <title> → <ticket link>', then 'More matches: narrow the search.'; no match answers 'No tickets found.'"
  - "The Cyrillic 'ТЗ' in the /tz line is written as \\N{...} escapes (TZ_NAME)"

patterns-established:
  - "Plan answers (phase, roadmap, tz, find) are built from the same read models the Roadmap, ТЗ and search pages use, through frozen views into pure render_* functions"

requirements-completed: [BOTQ-04]

duration: 25min
completed: 2026-11-14
---

# Phase 10 Plan 04: Personal and plan answers (/me, /meetings, /phase, /roadmap, /tz, /find) Summary

**The bot now answers all 15 query commands. `/meetings` in the team chat comes from a new `meeting_service.team_upcoming`, which filters `audience == "team"` itself and returns a view with no call link, doc or notes path, RSVP or id. A 1:1 never reaches the group, even when its attendee asks. In a linked private chat, `/meetings` lists what the asker's Meetings page shows. `/me` answers from `my_work`; mentions and the Friday report status appear only in private. `/phase`, `/roadmap`, `/tz` and `/find` answer from the roadmap, phase graph, ТЗ overview and ticket search.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-14
- **Tasks:** 3 (Task 1 is a tracer; Tasks 2 and 3 each have a RED commit and a GREEN commit)
- **Files modified:** 6

## Accomplishments

- **`meeting_service.team_upcoming(db, now=, days=7, limit=10)`** reads only the `team` meetings that are not cancelled. It expands them over `[now, now + days)`, keeps scheduled and moved occurrences, sorts by start and then meeting id, applies `cap_occurrences`, and returns `TeamOccurrenceView(title, kind, start, end, tz, status)`. The module docstring now records that the group never goes through `visible_clause(SYSTEM)`.
- **`test_meetings_visibility.py`** has a new case, `test_the_team_chat_read_leaves_the_hidden_meeting_out`. It checks that the hidden 1:1 is absent, the team sync is present, and no view field name contains "call", "doc", "notes", "rsvp" or "id". The module docstring lists the bot as an outside reader.
- **`/meetings`**: in the group each row is `Thu 12 Nov 20:00 MSK · Thursday sync` in TEAM_TZ. In private each row uses `describe_for` in the user's effective zone, e.g. `Thu 12 Nov 18:00 (your time) · 20:00 MSK · Thursday sync`. With nothing in the window it answers `No meetings in the next 7 days.` and the link. No handler reads `call_url`.
- **`/me`**: an unlinked sender in the team chat gets `Link Telegram in Settings to use /me.` A linked sender gets their name and week, the status groups and `Reviews waiting for you:` (keys, PR title, author; never a PR number or URL). In private the answer also has `Friday report: <status>` and `Mentions:`. With nothing assigned it answers `Nothing assigned to you this week.`
- **`/phase 9`**: the title line, `<STATUS> · D of T tickets done`, `Ready to start: R · Blocked: B`, `Depends on: … · Blocks: …` (only the parts the phase has) and `<base>/roadmap/9`. A malformed number, `999`, no argument or more than one argument all get `Usage: /phase 9`. A well-formed unknown number gets `Phase 99: not found`.
- **`/roadmap`**: `Roadmap · N open phases`, then rows `Phase 5.2 · <title> · IN_PROGRESS · 3 of 8 done`. It never lists backlog or DONE phases. The list is capped at 15 with `…and N more → <base>/roadmap`.
- **`/tz`**: `ТЗ coverage (required items): Covered P% · Planned Q% · N items without a ticket`, then `<base>/tz`.
- **`/find`**: accepts 2 to 100 characters after trimming, otherwise the usage line. It calls `search_ticket_ids(limit=11)`, so an exact ref comes first, and shows at most 10 rows with their ticket links plus `More matches: narrow the search.` The query is never echoed, and docs are never read.
- **`test_every_command_has_a_handler`** asserts `set(HANDLERS) == QUERY_COMMANDS`.

## Task Commits

1. **Task 1: Tracer, `/meetings@bot` lists team meetings only, through the real tick:** `bd018e92` (feat)
2. **Task 2: `/me`:** `d97e1f49` (test, RED), `e48e0c85` (feat, GREEN)
3. **Task 3: `/phase`, `/roadmap`, `/tz`, `/find` and the handler lock:** `366d1232` (test, RED), `dd03ea16` (feat, GREEN)

## Files Created/Modified

- `api/src/services/meeting_service.py`: `TeamOccurrenceView`, `team_upcoming` and a docstring line.
- `api/src/integrations/telegram_cards.py`: the renderers for meetings, me, phase, roadmap, tz and find. The imports are unchanged (stdlib, `telegram_format`, `bot_commands`).
- `api/src/services/telegram_query_service.py`: the six handlers and the complete `HANDLERS` table.
- `api/src/tests/test_meetings_visibility.py`: the team-chat read case.
- `api/src/tests/test_telegram_cards.py`: tests for the renderers, usage and constants, the report words, and the budget with emoji titles.
- `api/src/tests/test_telegram_queries.py`: the `/meetings` tick tracer (bob attends the 1:1 and asks in the group), the cancelled/skipped/cap cases, private zones, `/me` in both scopes plus a private tick, phase, roadmap, tz, the find cases with a lead-only doc page, and the handler lock.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

None in the code. Notes:

- The plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md, but the orchestrator asked for STATE and ROADMAP updates and a REQUIREMENTS mark for what this plan completes. I followed the orchestrator, as in 10-01 to 10-03.
- I marked BOTQ-04 complete: all the team, personal and plan answers now exist. BOTQ-02 was already marked by 10-02. The `/me` and meetings parts of it are delivered here.
- The tracer behavior lines that are service-level (cancelled, skipped, the first 10 by start, a neutralised title, private zones) live in `test_telegram_queries.py` beside the tick tracer. `test_meetings_visibility.py` has only the visibility case.

## Verification

- `pytest -q test_meetings_visibility.py test_meetings.py test_mcp_meetings.py test_telegram_queries.py test_telegram_cards.py`: 259 passed (Task 1).
- `pytest -q test_telegram_cards.py test_telegram_queries.py test_team_status.py`: 132 passed (Task 2).
- `pytest -q test_telegram_cards.py test_telegram_queries.py test_bot_commands.py test_roadmap_phases.py test_tz_coverage.py test_meetings_visibility.py`: 307 passed (Task 3).
- `pytest -q test_layering.py test_telegram_query_poll.py test_meetings.py test_mcp_meetings.py test_telegram_isolation.py`: 1031 passed. These were read-only runs; none of those files was edited.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `git diff 9b2a0202 -- api/openapi.json api/src/mcp_server api/alembic`: empty.
- I did not run the full api suite (orchestrator testing budget; plan 10-06 runs the phase gate).

## Threat Flags

None. There are no new endpoints, tables or log lines. T-10-19 to T-10-23 are mitigated as planned:
- `team_upcoming` filters the audience itself, its view has no private fields, and a visibility case covers it.
- `/me` leaves out mentions and the report outside private, and a test asserts they are absent.
- `/find` reads only tickets, and a test uses a matching lead-only page.
- Usage lines are fixed text, and only a `normalise_num`-checked number is echoed.
- No handler reads `call_url`.

## Issues Encountered

None.

## Next Phase Readiness

- Every command has a handler, so 10-05 (limits, menu) and 10-06 (the phase gate and docs) can treat the command set as complete.

## Self-Check: PASSED

- All 6 modified files exist. Commits bd018e92, d97e1f49, e48e0c85, 366d1232 and dd03ea16 are on HEAD, and 5 commits are measured from plan_head_before.
