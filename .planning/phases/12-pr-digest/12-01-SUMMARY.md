---
phase: 12-pr-digest
plan: 01
subsystem: database
tags: [alembic, sqlite, sqlalchemy, telegram, github, migration]
status: complete

requires:
  - phase: 11-db-schema-view
    provides: migration 0023 (the down revision)
  - phase: 06-telegram
    provides: the outbound_telegram outbox (0017) and its 0020 meeting columns
provides:
  - "migration 0024_pr_digest: github_pull_requests, telegram_destinations, telegram_subscriptions"
  - "one outbound_telegram batch rebuild: kind gains 'pub', new destination_id (FK SET NULL) and topic"
  - "models GithubPullRequest, TelegramDestination, TelegramSubscription; OUTBOUND_TELEGRAM_KINDS with pub"
  - "test truncation order for the new tables; ORM constraint tests; migration tests both ways"
affects: [12-02, 12-03, 12-04, 12-05, 12-06]

actuals:
  tokens: 10920
  tasks: 2
  commits: 2
plan_head_before: 133c3cf797c15af7fe2db2b547c73919545412ae
plan_head_after: efe3d9d2276b0afdbfaec64ca87c15647ee1adaa

tech-stack:
  added: []
  patterns:
    - "topic -> subscription -> destination: a new topic is code (no CHECK on topic), a new destination kind is rows"
    - "a user_dm publication is a dm outbox row with destination_id and topic; pub reserved for chat destinations"

key-files:
  created:
    - api/alembic/versions/0024_pr_digest.py
    - api/src/tests/test_pr_digest_schema.py
  modified:
    - api/src/models/github.py
    - api/src/models/telegram.py
    - api/src/models/__init__.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py

key-decisions:
  - "ck_telegram_destinations_chat is (kind = 'channel') = (chat_id IS NOT NULL): chat ids of user DMs and the team chat are never copied into telegram_destinations"
  - "Only two partial unique indexes on telegram_destinations (one user_dm per user, one channel per chat id), as the plan says; no team_chat uniqueness index"
  - "The round-trip migration test compares each object's DDL as sorted clauses, because a batch rebuild reorders the table's constraint clauses (same text, same set)"

patterns-established:
  - "Migration test seeds outbound_telegram with exactly the previous release's column list and reads it back to prove deploy safety"

requirements-completed: []

coverage:
  - id: D1
    description: "Migration 0024 creates the PR store and the generic publication schema and rebuilds the outbox keeping every row, id, index and FK"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_pr_digest_migration_rebuilds_outbound_telegram_and_keeps_every_row"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
  - id: D2
    description: "The 0023 release's rows insert and read back after the upgrade; the downgrade drops only waiting topic rows and pub rows and restores 0017's kind CHECK"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_pr_digest_migration_accepts_the_previous_release_rows"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_pr_digest_migration_downgrade_drops_waiting_publications_only"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_pr_digest_migration_round_trip_restores_the_same_schema"
        status: pass
  - id: D3
    description: "The schema admits a channel destination and any topic with no migration; the ORM enforces the PR, destination, subscription and outbox constraints"
    requirement: PRD-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_pr_digest_schema.py"
        status: pass

duration: 8min
completed: 2026-11-25
---

# Phase 12 Plan 01: PR store and generic publication schema Summary

**Migration 0024 adds `github_pull_requests` (one row per org PR, no body), the `telegram_destinations` / `telegram_subscriptions` publication model, and one `outbound_telegram` batch rebuild (`pub` kind, `destination_id`, `topic`) with a data-preserving downgrade.**

## Performance

- **Duration:** about 8 min
- **Completed:** 2026-11-25
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- `0024_pr_digest.py` (revision `0024`, down `0023`): the three new AUTOINCREMENT tables with their CHECKs, unique constraints and indexes, and the single batch rebuild of `outbound_telegram`. The migration has no app import and writes no data row.
- The models mirror the migration name for name. `alembic check` reports "No new upgrade operations detected" and there is exactly one head.
- The migration tests prove that every outbox row, id and value survives in both directions, along with the status CHECK, the unique dedupe key, the drain index, both users FKs and an empty `foreign_key_check`. `tickets`, `comments`, `notifications` and `ticket_git_links` keep their DDL unchanged. Rows written with the 0023 release's column list still insert and read back. The downgrade restores 0017's kind CHECK exactly.

## Task Commits

1. **Task 1 (tracer): the schema, the models, truncation order, ORM tests** - `ed7d2bf0` (feat)
2. **Task 2: migration tests both ways and previous-release compatibility** - `efe3d9d2` (test)

## Files Created/Modified

- `api/alembic/versions/0024_pr_digest.py`: the migration.
- `api/src/models/github.py`: `GithubPullRequest`.
- `api/src/models/telegram.py`: `TelegramDestination`, `TelegramSubscription`, `OutboundTelegram.destination_id` and `topic`, `OUTBOUND_TELEGRAM_KINDS` with `pub`, plus `TELEGRAM_DESTINATION_KINDS`.
- `api/src/models/__init__.py`: the three exports.
- `api/src/tests/conftest.py`: `github_pull_requests` next to `github_deliveries`, and `telegram_subscriptions` then `telegram_destinations` after `outbound_telegram`.
- `api/src/tests/test_pr_digest_schema.py`: the tracer plus four constraint tests.
- `api/src/tests/test_migrations.py`: `HEAD` = 0024, `PRD_REV` / `PRD_PREV`, and five `test_pr_digest_*` tests.

## Decisions Made

See `key-decisions` in the frontmatter. They are all inside the plan's spec. The only judgement call was in the round-trip test.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Round-trip schema comparison was order-sensitive**
- **Found during:** Task 2
- **Issue:** after downgrade and re-upgrade, `outbound_telegram`'s DDL held the same clauses but in a different order, because the batch rebuild moved `ck_outbound_telegram_status`. A text comparison failed even though the schema was the same.
- **Fix:** the round-trip test compares each object's DDL as a sorted list of clauses. Text and set must still match exactly. The migration did not change.
- **Files modified:** api/src/tests/test_migrations.py
- **Commit:** efe3d9d2

### Notes

- The orchestrator's `pin.sh` guard file was missing from the scratchpad. Before every edit and commit I ran an equivalent inline check instead: the toplevel must equal the pinned root and the branch must be `feat/pr-digest`.
- Ruff run on the whole tree reports N999 on five untracked iCloud duplicates (`* 2.py`), which predate this plan and are out of scope. Ruff with `--extend-exclude "* 2.py"` is clean on every tracked file.
- TDD note for Task 2: the migration was committed in Task 1 (the tracer), so the new migration tests passed as soon as they were written. The RED step was the move of `HEAD` to 0024: before the update, the existing `test_upgrade_from_empty` failed (`'0024' == '0023'`).
- Requirements PRD-01 and PRD-03 are not marked complete. This plan delivers only their schema part; the store writer (12-02/12-03) and the publication path come later.

## Issues Encountered

None beyond the deviation above.

## User Setup Required

None.

## Next Phase Readiness

- 12-02 and 12-03 can write `github_pull_requests` and queue `user_dm` publications into `outbound_telegram` (as `dm` rows with `destination_id` and `topic`).
- No REST, MCP or OpenAPI change (`git diff 87149fd2 -- api/openapi.json ui/src/shared/api/generated` is empty).

## Self-Check: PASSED

- FOUND: api/alembic/versions/0024_pr_digest.py, api/src/tests/test_pr_digest_schema.py
- FOUND: commits ed7d2bf0, efe3d9d2 (ancestors of HEAD)
- Verify: scratch-DB `alembic upgrade head`, `alembic check` clean, one head; `test_migrations.py` and `test_pr_digest_schema.py` 59 passed; ruff check and format clean (tracked files)
