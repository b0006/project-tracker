---
phase: 07-meeting-calendar-and-time-zones
plan: 01
subsystem: api
tags: [timezones, tzdata, zoneinfo, alembic, users, fastapi, pydantic]

requires:
  - phase: 05.4-flow
    provides: "migration head 0019_daily, daily_service team day, test_migrations flow tests"
provides:
  - "users.timezone column (VARCHAR(64) NULL, NULL = TEAM_TZ) in the phase's one migration 0020_calendar.py"
  - "core/timezones.py: ACCEPTED, MAX_ZONE_LEN, normalise_zone, stored, effective, zone_names"
  - "UserResponse.timezone (effective, never null) + timezone_is_default on every user read (/auth/me, /users, PATCH answers)"
  - "UserPatchRequest.timezone; user_service.update_profile zone write (self or lead) with one INFO audit line; create_user(..., timezone=None)"
  - "test_migrations: HEAD from *_calendar.py, CAL_PREV, FLOW_REV (flow tests repinned)"
affects: [07-02, 07-03, 07-04, 07-06, 07-08, 07-10, 07-11, 07-13, 07-14, registration, mcp-whoami, cli-create-user]

actuals:
  tokens: 12900
  tasks: 3
  commits: 3
plan_head_before: 07a53349dbe152f5919eb8fbb29b252b0fffa642
plan_head_after: 572c03680e5c176170fd4e324ab8ad7a7c32342f

tech-stack:
  added: []
  patterns:
    - "Accepted zone set read once at import from the tzdata wheel's `zones` resource (never from a host zone-directory scan)"
    - "Stored-vs-effective split: the column is NULL for the team default, every read goes through timezones.effective"
    - "Migration 0020 split into named _<part>_up / _<part>_down helpers; downgrade runs them in reverse"

key-files:
  created:
    - api/alembic/versions/0020_calendar.py
    - api/src/core/timezones.py
    - api/src/tests/test_timezones.py
    - api/src/tests/fixtures/intl_timezones.json
    - api/src/tests/test_user_timezone.py
  modified:
    - api/src/models/user.py
    - api/src/schemas/auth.py
    - api/src/schemas/user.py
    - api/src/services/user_service.py
    - api/src/tests/test_migrations.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Phase 7 zone audit lines use a new logger `tracker.users` (the tracker.* convention), message `user <id> time zone changed by <id>`, only on an effective change"
  - "update_profile validates the zone after require_lead and the lookup but before the savepoint, so an invalid zone saves nothing (including other fields in the same PATCH)"
  - "UserResponse._derived: an ORM row never copies the raw timezone column; a dict without timezone_is_default gets both fields from timezones.effective(raw), a dict that has both passes through"

patterns-established:
  - "Zone validation: one rule (core/timezones.normalise_zone), 422 invalid_timezone with extra field=timezone, detail never echoes the value"

requirements-completed: [PROF-TZ-01, PROF-TZ-02]

coverage:
  - id: D1
    description: "A member sets their own zone over PATCH /users/{id}; /auth/me returns it as the effective zone, a user with none reads TEAM_TZ with timezone_is_default true"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_user_timezone.py#test_tracer_member_sets_their_zone_and_me_returns_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "The zone rule accepts every Node/ICU 79.1 Intl name plus Europe/Kyiv, Asia/Kolkata, America/Nuuk, UTC unchanged and refuses host names, Etc/, offsets, wrong case, spaces, over-long, look-alike and non-string values"
    requirement: PROF-TZ-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_timezones.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "A lead sets/resets any user's zone; a member patching another user's zone is 403 before the body; invalid zones are 422 and save nothing; create_user stores/refuses; one ids-only INFO audit line"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_user_timezone.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "Team-visible user rows carry the effective zone, email stays owner and lead only; team day and cycle key stay on TEAM_TZ for a New York user (D-06)"
    requirement: PROF-TZ-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_user_timezone.py#test_team_rows_carry_every_zone_and_email_stays_hidden"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_user_timezone.py#test_team_day_and_cycle_do_not_move_for_a_user_in_new_york"
        status: pass
    human_judgment: false
  - id: D5
    description: "Migration 0020 adds and drops users.timezone; alembic check clean with one head"
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_adds_and_drops_users_timezone"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-11-09
status: complete
---

# Phase 7 Plan 01: Per-user time zones (column, rule, reads, writes) Summary

**Users now carry an IANA zone. It is stored as NULL when it equals TEAM_TZ, validated against a 519-name set read from the tzdata wheel's `zones` resource, and returned as a non-null effective `timezone` plus a `timezone_is_default` flag on every user read. The owner or a lead writes it through `PATCH /users/{id}`. Team day and cycle logic still run on TEAM_TZ.**

## Performance

- **Duration:** about 25 min
- **Started:** 2026-11-09T19:25:20Z
- **Completed:** 2026-11-09T19:50Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files modified:** 12

## Accomplishments

- `0020_calendar.py` (revision 0020, down 0019) adds `users.timezone` VARCHAR(64) NULL with a plain `add_column`. The file is laid out as `_users_timezone_up` / `_users_timezone_down` helpers so the later Phase 7 plans can add their own parts in order.
- `core/timezones.py`, the one zone rule:
  - `ACCEPTED` holds the wheel's names that contain a `/` and do not start with `Etc/`, plus `UTC`.
  - `normalise_zone` checks the type and ASCII first, then the length (64 or fewer), then membership. The match is exact, with no strip.
  - `stored` maps the team zone to NULL. `effective` maps NULL, or a name no longer accepted, to `(TEAM_TZ, True)`.
  - `zone_names()` returns the sorted list for 07-02's list route.
  - The module never calls `ZoneInfo` on raw input and never uses `available_timezones`.
- `UserResponse` gains `timezone` (required) and `timezone_is_default` (required). Both are filled in `_derived` and never copied from the raw column.
- `user_service.update_profile` writes the zone (owner or lead). The existing `actor.id != user_id → require_lead` check still runs before the body is read. It logs one INFO line with ids only, and only when the value actually changes.
- `user_service.create_user` takes `timezone=None` and validates it before the Argon2 hash and the insert.
- `test_migrations.py` now reads HEAD from `*_calendar.py`. The flow tests are repinned to `FLOW_REV` / `FLOW_PREV` and there is a new calendar up/down/up test.
- The OpenAPI schema is re-exported and the client regenerated. Both are committed.

## Task Commits

1. **Task 1 (tracer): member sets zone, /auth/me returns it**, `16e59966` (feat)
2. **Task 2 (TDD): the zone rule's accept and refuse tables**, `a8abdb24` (test)
3. **Task 3 (TDD): lead and member writes, D-06 guard, audit line**, `572c0368` (test)

## TDD Gate Compliance

Tasks 2 and 3 are `tdd="true"`, but the plan's tracer (Task 1, action steps 3 and 6) already builds the full `core/timezones.py` rule and the `update_profile` / `create_user` writes. So both tasks' new tests passed on their first run, which counts as unexpected green. No genuine RED was available. I did not fake a failing run and did not run the classifier on a green run.

I checked the tests by mutation instead. Each mutant was applied to the committed code, the target file was run, and the file was restored with `git checkout -- <file>`:

- **Task 2 (`test_timezones.py`, 460 cases), all six mutants killed:**

  | Mutant | Failures |
  |---|---|
  | no `Etc/` filter | 3 |
  | `.strip()` the input | 3 |
  | team zone stored as itself | 2 |
  | `effective` trusts any column value | 1 |
  | `localtime` added to `ACCEPTED` | 3 |
  | case-insensitive match | 2 |

- **Task 3 (`test_user_timezone.py`, 14 cases), all five mutants killed:**

  | Mutant | Failures |
  |---|---|
  | body validated before the lead check | 1 |
  | audit line logged on a no-op | 1 |
  | raw value stored instead of `stored()` | 7 |
  | `create_user` ignores the zone | 1 |
  | `daily_service._tz` moved off TEAM_TZ | 1 |

There are no GREEN or REFACTOR commits for Tasks 2 and 3 because no implementation change was needed.

## Decisions Made

See `key-decisions` in the frontmatter. In short:

- The audit logger is `tracker.users`.
- A bad zone is refused before the savepoint, so a PATCH that also renames the user saves nothing.
- A dict passed to `UserResponse` without `timezone_is_default` gets both zone fields from `effective`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The `core/timezones.py` docstring named `available_timezones`.**
- **Found during:** Task 2 (its source check), before the Task 1 commit
- **Issue:** Task 1's acceptance criterion requires `grep available_timezones api/src/core/timezones.py` to find nothing, but my first docstring named the function while explaining why it is not used.
- **Fix:** I reworded it to "a scan of the host's zone directory" before committing Task 1. Task 2 now pins this with `test_the_rule_never_reads_the_host_zone_directory`.
- **Commit:** 16e59966

**2. [Rule 3 - Blocking] Ruff RUF001/RUF003 rejected the Cyrillic look-alike literal.**
- **Found during:** Task 1's pre-commit ruff run, which also scans the untracked Task 2 file
- **Fix:** I wrote the case as `"Europe/Мoscow"` and reworded the comment.
- **Commit:** a8abdb24

**3. [Fact correction] `ACCEPTED` has 519 names, not RESEARCH's 507.**
- **Cause:** the pinned `tzdata==2026.5` wheel, out of 598 zone names in its `zones` file.
- **Impact:** still inside the plan's 450–600 bound. All 422 fixture names are accepted (0 missing). Nothing changed; this is noted for 07-02's list route and the UI-SPEC copy.

**4. [Test-fixture adjustment] The migration test filters out the system user.**
- **Cause:** after `upgrade 0019` the `users` table also holds the built-in `github` system user.
- **Fix:** the calendar migration test asserts on `andrew` / distinct values instead of the whole table.

---

**Total deviations:** 2 auto-fixed, 2 notes. **Impact:** none on scope.

## Issues Encountered

None.

## Verification

- **Full api suite:**
  - After Task 1: 4232 passed, 3 deselected.
  - After Task 3: 4705 passed, 3 deselected (Task 2 adds 460 cases, Task 3 adds 13). Both runs took about 7.5 min.
- **Ruff:** `check` and `format --check` are clean after every task.
- **Tracer re-verify after its commit:**
  - The targeted tests pass, 38 of them.
  - Re-exporting the schema and running codegen leaves no diff.
  - `timezone_is_default` is present in both `api/openapi.json` and `trackerApi.ts`.
- **UI:**
  - `npm --prefix ui run build` and `npm --prefix ui run lint` are clean.
  - Full vitest: 135 files, 2580 tests passed.
- **Migrations:** `test_check_and_single_head` and the new calendar up/down/up test pass.

## Hand-offs for Later Plans

- **07-02:**
  - Use `timezones.zone_names()` for `GET /api/v1/meta/timezones`. Add the route to `ALLOWED_FOR_PENDING` and the CLAUDE.md public list.
  - Add CLI `create-user --timezone`, which passes `timezone=` to `user_service.create_user` (already supported).
  - Add MCP `whoami` `me.timezone` and `team_timezone`, both from `timezones.effective(user.timezone)`.
  - Registration (`RegisterRequest.timezone`, `registration_service`) is not done yet. Use `timezones.stored` / `normalise_zone`.
- **07-04 (UI):**
  - The generated `UserResponse` now requires `timezone` and `timezone_is_default`. Typed UI fixtures that build a `UserResponse` literal will need both fields. The current build and tests pass without changes.
  - Add an `invalid_timezone` entry to `getErrorCode.ts`.
- **07-06, 07-08, 07-10, 07-11, 07-13, 07-14:**
  - Extend `0020_calendar.py` with `_<part>_up` / `_<part>_down` helpers: add each `_up` to `upgrade()` in order, and its `_down` at the top of `downgrade()`.
  - `test_migrations.py` already has `HEAD` / `CAL_PREV` and an `# ── Calendar` section to extend.
- **Meeting `tz`:** validate it with `timezones.normalise_zone`. Never call `ZoneInfo` on raw input.
- **Logging:** whether `tracker.*` INFO lines reach the api container logs depends on the process's logging setup (the same as the existing `tracker.signin` lines). I did not check this here.

## Known Stubs

None.

## Next Phase Readiness

The zone column, the rule and the reads are in place, so 07-02 can build on them. Nothing blocks it.

## Self-Check: PASSED

- All five created files exist: `api/alembic/versions/0020_calendar.py`, `api/src/core/timezones.py`, `api/src/tests/test_timezones.py`, `api/src/tests/fixtures/intl_timezones.json`, `api/src/tests/test_user_timezone.py`.
- All three commits are ancestors of HEAD: 16e59966, a8abdb24, 572c0368.
