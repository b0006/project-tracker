---
phase: 02-weekly-cycles-and-ticket-keys
plan: 03
subsystem: api
status: complete
tags: [cycles, iso-week, alembic, sqlite, mcp, time-machine, carry-over]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: "UnprocessableError, ticket_keys, ticket_to_response, MCP key-first serializers, the guide test (02-01)"
provides:
  - "core/cycle_calendar.py: week_of, bounds, first_last_day, cycle_key, next_week, parse_cycle_key (pure; 422 invalid_cycle_key)"
  - "TEAM_TZ setting (default Europe/Moscow), validated with zoneinfo at startup"
  - "Migration 0009: cycles (uq_cycles_iso_week, ck_cycles_status, ix_cycles_starts_at, uq_cycles_one_active), cycle_tickets (ck_cycle_tickets_outcome, ix_cycle_tickets_ticket_id), tickets.cycle_id (ix_tickets_cycle_id)"
  - "models Cycle, CycleTicket (UTCDateTime); Ticket.cycle_id"
  - "cycle_service: ensure_current, resolve_cycle, view_of, cycle_detail, add_ticket, remove_ticket, close_cycle, cycle_history, list_cycles, ticket_cycle_info (+ _close, _successor, _successor_key, _upsert_row, _get_or_create)"
  - "ticket_service.update_ticket(actor: Actor, cycle_reason=) with a cycle_id patch key -> CYCLE_CHANGE {from, to, reason}"
  - "log_event(notify=False)"
  - "REST GET /cycles, GET /cycles/{cycle}, GET /cycles/{cycle}/history, POST /cycles/{cycle}/close (lead-only)"
  - "Generated hooks useListCyclesQuery, useGetCycleQuery, useCycleHistoryQuery, useCloseCycleMutation; tag type 'cycles'"
  - "MCP cycle_status, list_cycles, cycle_history, close_cycle (16 tools); whoami.cycle; serializers.cycle_dict"
  - "file_db test fixture (two engines on one temp file DB)"
  - "ADR 0013 (time-machine), ADR 0014 (lazy cycle lifecycle on reads)"
affects: [02-04, 02-05, 02-06, phase-3-report, phase-4-worker]

actuals:
  tokens: 50100
  tasks: 4
  commits: 6
plan_head_before: d628eba2aff073ab9ef8027d1b46fee15168dddf
plan_head_after: fbb75b2fb256f041f82890dc107d4c2b3c1ffcbb

tech-stack:
  added:
    - "tzdata==2026.5 (runtime; zoneinfo fallback)"
    - "time-machine==3.5.1 (dev; ADR 0013)"
  patterns:
    - "Lazy lifecycle: ensure_current at the start of every cycle-aware operation, adapters commit (GETs too)"
    - "Close flushed before activate, guarded by a partial unique index (one active cycle)"
    - "Membership history table + current-pointer cache, written only by one service"
    - "Successor rule that never creates past weeks (one carry across any gap)"
    - "Service functions take now= so tests and the future worker control the clock"

key-files:
  created:
    - api/src/core/cycle_calendar.py
    - api/src/models/cycle.py
    - api/alembic/versions/0009_weekly_cycles.py
    - api/src/services/cycle_service.py
    - api/src/schemas/cycle.py
    - api/src/api/v1/cycles.py
    - api/src/mcp_server/tools/cycles.py
    - api/src/tests/test_cycle_calendar.py
    - api/src/tests/test_cycles.py
    - api/src/tests/test_mcp_cycles.py
    - docs/adr/0013-time-machine-instead-of-freezegun.md
    - docs/adr/0014-lazy-cycle-lifecycle-on-read-paths.md
  modified:
    - api/pyproject.toml
    - api/uv.lock
    - api/src/core/config.py
    - api/src/core/errors.py
    - api/src/core/enums.py
    - api/src/models/ticket.py
    - api/src/models/__init__.py
    - api/src/services/ticket_service.py
    - api/src/services/event_logger.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/__init__.py
    - api/src/api/v1/dashboard.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/server.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/tools/__init__.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_authz_matrix.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_setup_doc.py
    - api/openapi.json
    - ui/openapi-config.mjs
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/api/generated/trackerApi.ts
    - _docs/MCP-SETUP.md
    - docs/ARCHITECTURE.md
    - docs/adr/README.md
    - CLAUDE.md
    - CHANGELOG.md
    - .env.example

key-decisions:
  - "_truncate deletes cycles after tickets, not first: PRAGMA foreign_keys=OFF is a no-op inside the BEGIN IMMEDIATE transaction, so FKs are enforced during the wipe"
  - "An error response from a cycle route (404/409/422) commits nothing, a lazy close included; the next request simply redoes it"
  - "add_ticket does not mark the closing row removed during carry_over; _close marks it carried (no stale removed_at)"
  - "close of an already closed cycle reports to_carry 0, finished = done + wontfix and successor_key = summary carried_to"
  - "summary_json.carried_to is the successor key only when something was carried, else null"
  - "Early-close carry events are attributed to the lead; lazy carries to SYSTEM (actor_id NULL)"
  - "MCP cycle_status rows carry added_mid_cycle and carry_count from ticket_cycle_info at the tool layer; 02-04 puts them on every ticket response"
  - "CYC-06 and MCP-02 left pending in REQUIREMENTS.md: the Carried xN badge is UI (02-06) and plan_cycle (02-04) is the other MCP-02 preview tool"

patterns-established:
  - "Cycle-aware adapter: result = await cycle_service.<fn>(db, ...); await db.commit(); map"
  - "Cycle MCP tool: async with SessionLocal() as db: me = await _actor(db); cycle_service call; commit"
  - "Time in tests: time_machine.travel(aware UTC, tick=False); log in inside the travel block"

requirements-completed: [CYC-01, CYC-05]

coverage:
  - id: D1
    description: "ISO-week bounds incl. 2026-W53, Monday 00:00 MSK edges, Mon-Fri display, W52->W53->2027-W01, parse_cycle_key 422, TEAM_TZ validation, time-machine freeze"
    requirement: CYC-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_cycle_calendar.py"
        status: pass
  - id: D2
    description: "Migration 0009 keeps rows, FTS triggers and MATCH; FK to cycles; one active cycle; CHECKs; tested downgrade; alembic check clean, one head"
    requirement: CYC-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0009_upgrade_from_0008_state_keeps_rows_and_triggers, test_0009_downgrade_drops_only_the_cycle_schema, test_check_and_single_head"
        status: pass
  - id: D3
    description: "The current cycle exists on its own; GET /cycles/current|next|key; 422/404; two racing first requests leave one active cycle"
    requirement: CYC-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles.py#test_ensure_current_creates_and_activates_the_week_once, test_get_current_cycle_over_rest, test_two_racing_first_requests_leave_one_active_cycle"
        status: pass
  - id: D4
    description: "Lazy close at Monday 00:00 MSK carries open work via update_ticket with a NULL-actor CYCLE_CHANGE, no notifications, status/assignees/watchers untouched; repeats write nothing; gap weeks carry once"
    requirement: CYC-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles.py#test_monday_midnight_msk_closes_the_week_and_carries_open_work, test_two_get_requests_after_the_boundary_write_one_set_of_events, test_a_gap_of_weeks_carries_once_and_creates_no_empty_weeks"
        status: pass
  - id: D5
    description: "Manual early close: preview writes nothing, confirm closes and activates the next week, never re-activated, second close idempotent, planned 409, member 403 before parsing"
    requirement: MCP-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles.py#test_manual_early_close_previews_then_closes_and_carries, test_member_cannot_close_a_cycle, test_lead_closing_a_malformed_key_gets_422; api/src/tests/test_authz_matrix.py"
        status: pass
  - id: D6
    description: "carry_count via ticket_cycle_info (x2 across the new year), five-group history, newest-first list"
    requirement: CYC-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles.py#test_carried_through_the_new_year_counts_two, test_history_has_five_groups_and_the_list_is_newest_first"
        status: pass
  - id: D7
    description: "MCP cycle_status/list_cycles/cycle_history/close_cycle with human keys, whoami.cycle, 16 tools, guide lists them, close_cycle never auto-approved"
    requirement: MCP-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_cycles.py; api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_sixteen_and_never_handle_passwords; api/src/tests/test_mcp_setup_doc.py"
        status: pass

duration: ~25min
completed: 2026-11-07
---

# Phase 2 Plan 03: Weekly Cycle Core Summary

**Every ISO week in Moscow time is now a cycle that creates and closes itself. The first cycle-aware request after Monday 00:00 MSK closes the old week and carries its unfinished tickets into the current week through `update_ticket`, with one "Tracker" `CYCLE_CHANGE` event and no notifications. Closing is idempotent and never creates empty past weeks. A lead can close the week early after a preview, and each week keeps a five-group history. All of this is available over REST, as generated RTK hooks and as four new MCP tools.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-07
- **Tasks:** 4 of 4
- **Files:** 44 changed (12 created), +3179 / -52
- **Backend suite:** 549 → 624 passing. UI: 196 passing, build clean, lint has the one known TicketList warning.

## Accomplishments

- **Calendar (Task 1, D-11 first):** `core/cycle_calendar.py` is pure, with no SQLAlchemy, settings or clock. Its boundary tests pin the RESEARCH table: 2026-W53 is `[2026-12-27T21:00Z, 2027-01-03T21:00Z)`, Sunday 20:59:59Z belongs to the old week and 21:00:00Z to the new one, and `2027-W53`, `W54`, `W00`, `abc`, `2026-46` and `""` are all 422 `invalid_cycle_key`. `TEAM_TZ` fails at startup for an unknown zone.
- **Dependencies:** `tzdata==2026.5` (runtime) and `time-machine==3.5.1` (dev extra) are pinned in `pyproject.toml` and `uv.lock`, and `uv lock --check` is clean. Lock audit:
  - `tzdata 2026.5`: registry pypi.org, uploaded 2026-10-03T09:23Z (sdist + wheel), source github.com/python/tzdata.
  - `time-machine 3.5.1`: registry pypi.org, uploaded 2026-09-08T22:18–22:19Z (sdist + cp wheels), source github.com/adamchainz/time-machine.
  - Both are before the lock's `exclude-newer = 2026-10-23T00:00:00Z`.
- **Local venv:** synced with `VIRTUAL_ENV="$PWD/.venv.nosync" uv sync --locked --extra dev --active`. `api/.venv -> .venv.nosync` is intact. Python stays 3.13.18. The sync moved the local packages to the locked versions (fastapi 0.162.0 → 0.161.1, sqlalchemy 2.0.57 → 2.0.55, starlette 1.10.0 → 1.9.0, pytest 9.2.0 → 9.1.1, ruff 0.17.4 → 0.17.2 and others). The full suite stayed green at 549 right after the sync, so nothing broke.
- **Schema (Task 2):** migration 0009 creates `cycles` and `cycle_tickets` and adds `tickets.cycle_id` with a raw `ALTER TABLE … REFERENCES cycles (id)`. It uses no batch mode and no `ondelete`. Tests show that the tickets FTS triggers, the existing rows and MATCH all survive the upgrade, that the FK is present, that a second `active` cycle fails UNIQUE while two `closed` ones are fine, and that `archived` and `lost` fail the CHECKs. The downgrade drops only the cycle schema. `alembic check` is clean, with exactly one head.
- **Lifecycle:** `ensure_current(db, now)` closes, oldest first, every non-closed cycle with `ends_at <= now`, binding the Python `now`. It then returns the active cycle, or gets-or-creates the calendar week's cycle and activates it. A closed week is never re-activated. Two racing first requests on a real file DB leave one cycle row, which is the active one.
- **Close and carry (Task 3):**
  - `_close` sets `done`/`wontfix` outcomes and carries every other ticket through `add_ticket` → `update_ticket(cycle_reason="carry_over")` → `log_event(notify=False)`. It then marks leftover open rows `removed`, writes `summary_json` and flushes `closed` before anything is activated.
  - The successor is the earliest non-closed cycle that has not ended; failing that, the week after the closing one during an early close; failing that, the cycle for `now`. A three-week gap therefore gives exactly one carry.
- **Manual close:** `close_cycle` runs `require_lead` first, then `ensure_current`, then `resolve_cycle`.
  - A closed cycle returns its stored summary with `already_closed`.
  - A planned cycle is 409 `cycle_not_active`.
  - On the active cycle, a call without `confirm` is a preview with no writes. With `confirm`, the cycle closes early, the next week is activated at once, and the carries are attributed to the lead.
- **History and badge data:** `cycle_history` returns planned, added_mid_cycle, done, slipped (with the `carried_to` key) and removed (with `removed_at`). `list_cycles` is newest first. `ticket_cycle_info` returns `cycle_key`, `added_mid_cycle` and `carry_count` in two batched queries; a ticket carried W52 → W53 → 2027-W01 has `carry_count` 2.
- **Event plumbing:** `update_ticket` accepts `SYSTEM` (`actor_id` NULL, which the `_add_watcher` guard also uses) and a `cycle_id` patch key. `TicketPatch` and `BulkPatchItem` still have no cycle field, so a generic `PATCH {"cycle_id": …}` is ignored. `log_event` gains `notify`. The dashboard's watched updates use `IS DISTINCT FROM`, so Tracker events show.
- **Contract:** the `cycles` tag is in `filterEndpoints` and in `tagTypes`. Codegen emits `useListCyclesQuery`, `useGetCycleQuery`, `useCycleHistoryQuery` and `useCloseCycleMutation` with no name collisions. Re-running export and codegen leaves no diff.
- **MCP (Task 4):** `cycle_status`, `list_cycles` and `cycle_history` are tagged `read_only_hint`. `close_cycle` is tagged `destructive_hint` and defaults to `confirm=False`. Every tool calls `_actor` first and commits. `whoami` returns `cycle {key, first_day, last_day, status}`. The server instructions name the cycle keys and the confirm rule. There are 16 tools.
- **Docs:**
  - `_docs/MCP-SETUP.md` (Russian) gains a «Циклы» section, the four tools with examples, and the read tools added to both auto-approve arrays. Its `close_cycle` preview → confirm flow is marked lead-only and never auto-approved.
  - `docs/ARCHITECTURE.md` covers the components, the `cycles` and `cycle_tickets` tables and `tickets.cycle_id`. It adds flow "7. Lazy cycle lifecycle", rule 14, a security-model bullet, two known gaps and ADRs 0013/0014.
  - `CLAUDE.md` has 16 tools, a Cycles bullet, a cycle-membership invariant, `0009_weekly_cycles.py`, next `0010_<slug>.py`, and key paths. `CHANGELOG.md` has the 0.8.0 cycles bullet.

## Task Commits

1. **Task 1: ISO-week math first, pins, TEAM_TZ, ADRs.** `c9398ea` (feat)
2. **Task 2 (tracer): migration 0009 → ensure_current → GET /cycles/current.** `bc55a81` (feat). After the commit I re-ran the tracer gate end to end: the listed tests, the full suite and the migration trio all passed before I expanded.
3. **Task 3: close, carry-over, early close, history, list, hooks.** RED `8b1a654` (test), GREEN `6163fdd` (feat)
4. **Task 4: MCP cycle tools, whoami.cycle, guide and docs.** RED `23c8ed1` (test), GREEN `fbb75b2` (feat)

## TDD Gate Compliance

- **Task 3:** `test(02-03)` `8b1a654` was committed with 11 failing tests, then `feat(02-03)` `6163fdd`.
- **Task 4:** `test(02-03)` `23c8ed1` was committed with 10 failing tests, then `feat(02-03)` `fbb75b2`.
- **Task 1:** I wrote the test first and watched it fail (collection ImportError, because `cycle_calendar` did not exist yet). The test and the module then went into one `feat` commit, `c9398ea`, so **there is no separate RED commit for Task 1.** I am flagging that per the TDD gate rules. No REFACTOR commits were needed.

## Decisions Made

- An error response from a cycle route commits nothing, including a lazy close that ran before the error. The next request repeats it. Services cannot commit, and committing on errors would risk persisting partial writes.
- During `carry_over`, `add_ticket` leaves the closing cycle's row for `_close` to mark `carried`, so it never writes a stale `removed_at` first.
- Closing an already closed cycle reports `to_carry` 0, `finished` = done + wontfix, and `successor_key` = `summary.carried_to`.
- `summary_json.carried_to` is set only when something was carried.
- On REST, `GET /cycles?status=` is a `Literal` (FastAPI returns 422 for other values). The service also refuses unknown statuses with `invalid_input`.
- In the tool layer, the `cycle_status` ticket rows carry the badges (`added_mid_cycle`, `carry_count`) from `ticket_cycle_info`. Plan 02-04 puts them on every ticket response.
- I marked only CYC-01 and CYC-05 complete. CYC-06 needs the "Carried ×N" badge in the UI (02-06), and MCP-02 also covers `plan_cycle` (02-04). Both later plans list those IDs too.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_truncate` order: `cycles` after `tickets`, not at the front**
- **Found during:** Task 3
- **Issue:** The plan says to put `cycle_tickets` and `cycles` at the front of the wipe list. But `PRAGMA foreign_keys=OFF` in `_truncate` runs inside the `BEGIN IMMEDIATE` transaction, where SQLite ignores it. Foreign keys therefore stay enforced, and deleting `cycles` before `tickets` failed with `FOREIGN KEY constraint failed` once tickets pointed at cycles.
- **Fix:** `cycle_tickets` goes first and `cycles` goes right after `tickets`, with a comment explaining why.
- **Files modified:** `api/src/tests/conftest.py`
- **Commit:** 8b1a654

**2. [Rule 3 - Blocking] MCP missing-user matrix tests filtered to user cases**
- **Found during:** Task 4
- **Issue:** `test_member_is_forbidden_on_mcp_for_a_missing_user` and `test_lead_gets_not_found_on_mcp_for_a_missing_user` parametrize over all of `LEAD_ONLY_MCP`. `close_cycle` has no user argument, so the lead case could never be `not_found`.
- **Fix:** I added `LEAD_ONLY_MCP_USERS` (the cases with `{other}`), mirroring how the REST matrix already filters. `close_cycle` is still in `LEAD_ONLY_MCP` for the forbidden and allowed tests.
- **Files modified:** `api/src/tests/test_authz_matrix.py`
- **Commit:** 23c8ed1

**3. [Rule 3 - Blocking] ruff RUF001/RUF002 on "Monday–Friday" and "×N"**
- **Found during:** Tasks 1–4
- **Issue:** ruff flags the en dash and the multiplication sign in Python strings and docstrings.
- **Fix:** In code I wrote "Monday to Friday" and "xN", including the server-instruction sentence the plan gave as "Monday–Friday". The Russian guide and the Markdown docs keep the original characters.
- **Files modified:** `cycle_calendar.py`, `schemas/cycle.py`, `cycle_service.py`, `mcp_server/server.py`, `serializers.py`, `tools/cycles.py`

**4. [Rule 2 - Missing] `.env.example` names `TEAM_TZ`**
- **Found during:** Task 1
- **Issue:** The new deploy setting would not appear in the env template (RESEARCH Pattern 3 asks for it).
- **Fix:** I added a commented `# TEAM_TZ=Europe/Moscow` line. It is a key name and default only, with no value change.
- **Commit:** c9398ea

**5. [Note] `view_of` and `CycleView` added to `cycle_service`**
- Not listed in the plan. They are the shared "is_current / is_next" flags that both the REST mapper and the MCP serializer need. Without them, each adapter would recompute the flags.

---

**Total deviations:** 4 auto-fixed (1 bug, 2 blocking, 1 missing) plus 1 note. No scope creep, and no architectural changes.

## Issues Encountered

- A first draft of the 404 test also asserted that the current cycle had been created. It had not, because the 404 rolls the request back. I changed the test to assert that the requested week was not created; that matches the decision above.

## Threat Flags

None. The threat surface is the plan's `<threat_model>`:
- **T-02-10:** `require_lead` runs first in `close_cycle`. The REST and MCP matrix rows pass, and a member on `abc` gets `forbidden`.
- **T-02-11:** the close loop is bounded, and the repeat tests write nothing.
- **T-02-12:** raw ALTER with no batch mode; the triggers, rows and MATCH survive under test; the downgrade is tested.
- **T-02-13:** NULL actor for lazy closes, the lead for early closes, and `reason` in the payload.
- **T-02-15:** partial unique index, flush ordering, and the file-DB race test.
- **T-02-SC:** exact pins, upload times before `exclude-newer`, and the sources recorded above.

## Known Stubs

None. The MCP rows have the badge fields, but `TicketResponse` does not have the cycle fields yet. That is by design: plan 02-04 adds them to every ticket response.

## User Setup Required

None. No deploy was done. Migration 0009 runs automatically at the next deploy (`alembic upgrade head` in the api command), and `deploy.sh` takes a backup first.

## Next Phase Readiness

- **Plan 02-04:** it can build `plan_cycle`, `take_ticket`, the IN_PROGRESS auto-add and the `cycle=` filters on `cycle_service.add_ticket` / `remove_ticket` / `resolve_cycle` and `ticket_cycle_info`.
  - `update_ticket` already handles `cycle_reason="plan"` (it notifies) and `"auto_add"` (it does not).
  - The MCP tool-count test pins 16, so it must be updated when 02-04 adds `plan_cycle` and `take_ticket`. Their guide entries must keep them out of the auto-approve arrays.
- **Plans 02-05/02-06:** they can use the generated cycle hooks and the `'cycles'` tag. `EventKind` in the UI does not have `CYCLE_CHANGE` yet; 02-06 adds it with `describeEvent`.

## Self-Check: PASSED

- All 12 created files exist.
- Commits `c9398ea`, `bc55a81`, `8b1a654`, `6163fdd`, `23c8ed1` and `fbb75b2` are ancestors of HEAD.
- Gates:
  - backend suite: 624 passed;
  - ruff check and format: clean;
  - `uv lock --check`: clean;
  - migrations: `upgrade head` on an empty DB, `alembic check` clean, one head;
  - UI: 196 tests passed, build clean, lint shows only the known warning;
  - contract re-export and codegen: no drift.
