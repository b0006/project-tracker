---
phase: 07-meeting-calendar-and-time-zones
plan: 02
subsystem: api
tags: [timezones, registration, cli, mcp, openapi, codegen]

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01 core/timezones.py (zone_names, stored, effective), users.timezone, user_service.create_user(timezone=)"
provides:
  - "Public GET /api/v1/meta/timezones (tag meta, handler list_timezones -> useListTimezonesQuery): {team_timezone, zones: [{name, utc_offset_minutes}]}, Cache-Control public, max-age=86400, no DB and no auth dependency"
  - "schemas/meta.py: TimezoneOption, TimezoneListResponse"
  - "RegisterRequest.timezone (optional); RegistrationInput.timezone / PreparedRegistration.timezone; validate() runs timezones.stored before Argon2 and GitHub"
  - "CLI create-user --timezone"
  - "MCP whoami: me.timezone (effective) and top-level team_timezone"
  - "ui/openapi-config.mjs GENERATED_TAGS gains 'meta' and 'meetings'"
affects: [07-03, 07-04, 07-06, 07-20, registration-page, mcp-whoami, cli-create-user]

actuals:
  tokens: 7746
  tasks: 2
  commits: 3
plan_head_before: 4c15e35be76162bf0c9fa7ffcd3933adc92eb49c
plan_head_after: e190e52ffbfb0d9d2e03e60e6d4ecaac47b0c046

tech-stack:
  added: []
  patterns:
    - "A public, DB-free read under its own `meta` tag, cacheable for a day; the route's dependant has no sub-dependencies (pinned by a test)"
    - "Optional zone on every account-creation path validated by the one rule (timezones.stored) before any expensive or network step"

key-files:
  created:
    - api/src/schemas/meta.py
    - api/src/api/v1/meta.py
    - api/src/tests/test_timezone_surfaces.py
  modified:
    - api/src/api/v1/__init__.py
    - api/src/schemas/signin.py
    - api/src/services/registration_service.py
    - api/src/cli.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/tests/test_register.py
    - api/src/tests/test_forced_change.py
    - ui/openapi-config.mjs
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "The zone list's offset is computed per name with now.astimezone(ZoneInfo(name)).utcoffset() at request time; names come only from zone_names(), so ZoneInfo never sees client input"
  - "RegistrationInput and PreparedRegistration take timezone as a defaulted last field (None), so existing constructors stay valid"
  - "The test module reuses test_register.FakeGitHub/_body and test_cli._run by import (the existing cross-test import pattern) and defines its own github fixture that also lifts and resets the register rate limits"

patterns-established:
  - "A new public route gets an ALLOWED_FOR_PENDING row plus a test that a pending-forced-change user can read it"

requirements-completed: [PROF-TZ-01, PROF-TZ-02]

coverage:
  - id: D1
    description: "Anonymous GET /meta/timezones is 200 with Cache-Control public, max-age=86400, team_timezone = TEAM_TZ, names exactly zone_names() in order, Asia/Kolkata = 330; registering with Asia/Kolkata lands the member in it (/auth/me)"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_tracer_registration_lists_zones_and_registers_with_one"
        status: pass
    human_judgment: false
  - id: D2
    description: "The zone list has no DB and no auth dependency, and a user with a pending forced change can read it"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_the_zone_list_has_no_db_and_no_auth_dependency"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_a_user_with_a_pending_forced_change_can_read_the_zone_list"
        status: pass
    human_judgment: false
  - id: D3
    description: "Registration with no zone, null or the team zone stores NULL; UTC+3 (and 4 other junk forms) is 422 invalid_timezone field=timezone before Argon2 and GitHub, with no account"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_register.py#test_no_zone_or_the_team_zone_registers_on_the_team_default"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_register.py#test_an_invalid_zone_is_refused_before_argon2_and_github"
        status: pass
    human_judgment: false
  - id: D4
    description: "create-user --timezone Asia/Kolkata stores it; no flag or the team zone stores NULL; junk exits 1 with invalid_timezone and creates nobody"
    requirement: PROF-TZ-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_create_user_with_a_zone_stores_it"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_create_user_without_a_zone_or_with_the_team_zone_stores_null"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_create_user_with_a_junk_zone_fails_and_creates_nobody"
        status: pass
    human_judgment: false
  - id: D5
    description: "MCP whoami returns me.timezone (effective) and team_timezone; teammates and other _user objects carry no zone"
    requirement: PROF-TZ-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_whoami_names_the_callers_zone_and_the_team_zone"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_timezone_surfaces.py#test_other_tools_user_objects_carry_no_zone"
        status: pass
    human_judgment: false
  - id: D6
    description: "The generated client exports useListTimezonesQuery; openapi-config lists meta and meetings; schema and client have no drift"
    verification:
      - kind: other
        ref: "export_openapi + codegen + git diff --exit-code (run after the Task 1 commit)"
        status: pass
    human_judgment: false

duration: 40min
completed: 2026-11-09
status: complete
---

# Phase 7 Plan 02: Zone list, registration zone, CLI flag and whoami zones Summary

**A public, cacheable `GET /api/v1/meta/timezones` now lists exactly the 519 zones the server accepts, each with its current UTC offset, plus the team zone. `/auth/register` takes an optional `timezone`, checked by `timezones.stored` before Argon2 or GitHub runs. `create-user --timezone` sets a zone from the CLI. MCP `whoami` returns `me.timezone` and `team_timezone`.**

## Performance

- **Duration:** about 40 min (most of it two full api suite runs of about 7 min each)
- **Started:** 2026-11-09T19:49:09Z
- **Completed:** 2026-11-09T20:29Z
- **Tasks:** 2 (1 tracer, 1 TDD)
- **Files modified:** 13

## Accomplishments

- **`GET /meta/timezones`** (new `meta` tag, handler `list_timezones`):
  - No `get_db` and no auth dependency. A test pins that the route's dependant has no sub-dependencies.
  - Returns `team_timezone = settings.TEAM_TZ` and `zones` in `zone_names()` order. Each zone's `utc_offset_minutes` is computed at request time.
  - Sends `Cache-Control: public, max-age=86400`.
  - Listed in `ALLOWED_FOR_PENDING`, and a test proves a user with a pending forced change can read it.
- **Registration:**
  - `RegisterRequest.timezone` is optional (`max_length=200`).
  - `registration_service.validate` stores `timezones.stored(data.timezone)` in `RegistrationInput`. That happens after the password rules, inside the no-DB step, so a bad zone is 422 `invalid_timezone` (`field: timezone`) before the Argon2 hash and before any GitHub call.
  - The zone is carried through `PreparedRegistration` into `create_member`'s `User(...)`.
  - The gate order did not change.
- **CLI:** `create-user --timezone` is passed through `_create_user` into `user_service.create_user(timezone=)`. An invalid zone goes through the existing `_fail`: exit 1 with `error: Pick a time zone from the list. (code: invalid_timezone)`, and no row is created.
- **MCP `whoami`:**
  - `me` is `{**_user(me), "timezone": timezones.effective(me.timezone)[0]}`, and the result gains a top-level `team_timezone`.
  - The description names both fields in one sentence and names no city.
  - `_user` is unchanged for every other caller.
- **Codegen:**
  - `GENERATED_TAGS` gains `'meta'` and `'meetings'`, with a comment noting that `listTimezones` collides with no hand-written endpoint.
  - The OpenAPI schema is re-exported and the client regenerated, and both are committed. `useListTimezonesQuery` is exported.

## Task Commits

1. **Task 1 (tracer): zone list and the zone at registration**, `a6f43f05` (feat)
2. **Task 2 RED: failing tests for create-user --timezone and whoami zones**, `0f7782e6` (test)
3. **Task 2 GREEN: create-user --timezone and whoami zones**, `e190e52f` (feat)

## TDD Gate Compliance

Task 2 (`tdd="true"`) had a real RED, unlike 07-01's tasks.

- **RED** (`0f7782e6`): `test_timezone_surfaces.py` was run with `--junitxml`: 4 of 9 tests failed and the 5 tests from Task 1 passed. I submitted two records to `gsd-tools check tdd-red-evidence`, and both returned `RED_EVIDENCE_OK` (`format: junit`):
  - Target `test_whoami_names_the_callers_zone_and_the_team_zone` failed with `KeyError: 'timezone'` on `r["me"]["timezone"]`. Semantic check: the test ran and failed because `whoami` returned only `_user(me)`, which is the intended reason.
  - Target `test_create_user_with_a_zone_stores_it` failed on `assert 2 == 0`, with Typer's `No such option: --timezone`. Semantic check: the test ran and failed on its exit-code assertion because the flag did not exist yet, which is the intended reason. The other two CLI failures had the same cause.
  - Evidence records (gitignored, kept locally): `api/.pytest_cache/red/t2-record.json`, `api/.pytest_cache/red/t2-record-cli.json`, and the report `api/.pytest_cache/red/t2.xml`.
- **GREEN** (`e190e52f`): all 9 tests pass, and `test_cli.py` and `test_mcp.py` stay green.
- **REFACTOR:** nothing to clean up, so there is no commit.

Task 1 is a tracer, not TDD. I still mutation-checked its new tests against the code, and both mutants were killed:

| Mutant | Failures |
|---|---|
| `validate` stores the raw zone (no `timezones.stored`) | 6 (all 5 junk-zone cases plus the team-zone-stores-NULL case) |
| `create_member` writes `timezone=None` | 1 (the tracer) |

## Decisions Made

See `key-decisions` in the frontmatter. In short:

- Offsets are computed only for names from `zone_names()`.
- The new dataclass fields are defaulted, so existing constructors are unchanged.
- The tests reuse the `test_register` GitHub fake and the `test_cli` subprocess runner by import.

## Deviations from Plan

### Auto-fixed Issues

None. The plan was executed as written.

### Notes

- **Extra test coverage (not a scope change):** the plan asked for the anonymous read, the registration cases and the CLI and whoami cases. I also added two tests: the route has no dependencies (for the plan's "no DB and no auth dependency" prohibition), and a pending-forced-change user can read the list (the plan's truth). The junk-zone registration test also asserts that Argon2 never ran, by counting calls to `user_service._hash`.
- **CLI test env:** the CLI subprocess tests pass `TEAM_TZ=Europe/Moscow` explicitly, so "the team zone stores NULL" does not depend on a developer's local `.env`.
- **Process slip, recovered before any commit:** during the Task 1 mutation check I restored the mutated file with `git checkout -- api/src/services/registration_service.py`. That also discarded my uncommitted Task 1 edits to the file. I re-applied the same edits from the same script, kept a scratch backup for the second mutant, and ran the targeted tests, ruff and the full suite on the re-applied file before the Task 1 commit. No committed work was affected.

---

**Total deviations:** 0 auto-fixed, 3 notes. **Impact:** none on scope.

## Issues Encountered

None.

## Verification

- **Full api suite:**
  - After Task 1: 4722 passed, 3 deselected (7 min).
  - After Task 2: 4728 passed, 3 deselected (7 min 9 s). The baseline before this plan was 4705.
- **Ruff:** `check` and `format --check` are clean after both tasks.
- **Tracer re-verify after its commit:**
  - Re-exporting the schema and running codegen leaves no diff.
  - `"/meta/timezones"` is in `api/openapi.json`, and `useListTimezonesQuery` is in `trackerApi.ts`.
- **Acceptance greps:**
  - The `get_db` / `get_current_user` grep finds nothing in `meta.py`.
  - These all match: `prefix="/meta"`, the allow-list row, the `'meta'` and `'meetings'` tags, `timezones.stored`, `"--timezone"` and `"team_timezone"`.
  - `test_timezone_surfaces.py` has 8 `def test_` functions (the plan asks for at least 4).
- **UI:**
  - `npm --prefix ui run build` and `npm --prefix ui run lint` are clean.
  - Full vitest: 135 files, 2580 tests passed.

## Hand-offs for Later Plans

- **07-03 (picker / registration UI):**
  - Use `useListTimezonesQuery()`. It is public, so it works on `/group12` before sign-in.
  - The body is `{team_timezone, zones: [{name, utc_offset_minutes}]}` and has 519 names.
  - `POST /auth/register` takes `timezone` (optional; null or absent means the team default). A bad value is 422 `invalid_timezone` with `field: "timezone"`.
- **07-04:** add `invalid_timezone` to `getErrorCode.ts` (still open from 07-01).
- **07-06:** the `meetings` tag is already in `GENERATED_TAGS`, so the meeting routes just need `tags=["meetings"]`, and their handler names must not collide with hand-written endpoints.
- **07-20 (docs):**
  - Add `GET /api/v1/meta/timezones` to CLAUDE.md's "Public routes" list. It is already in `ALLOWED_FOR_PENDING`.
  - Mention `create-user --timezone` in the CLI quick commands.
  - Mention whoami's `me.timezone` / `team_timezone` in the MCP section and in `_docs/MCP-SETUP.md` if tools' fields are described there.
  - The MCP tool count is unchanged (36), since no tool was added.
- **Rate limit:** none on the zone list, as the plan flagged. Like `/health`, it does no DB or session work.

## Known Stubs

None.

## Next Phase Readiness

The server side of the zone picker and every account-creation path are in place, so 07-03 can build the picker on the generated hook.

## Self-Check: PASSED

- All three created files exist: `api/src/schemas/meta.py`, `api/src/api/v1/meta.py`, `api/src/tests/test_timezone_surfaces.py`.
- All three commits are ancestors of HEAD: a6f43f05, 0f7782e6, e190e52f.
