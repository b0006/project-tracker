---
id: 0005
title: Tests build the schema with create_all
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §4.3.4: the test schema is built by `alembic upgrade head`, never `Base.metadata.create_all`, so every run tests the migrations.
- `api/src/tests/conftest.py` uses a shared in-memory SQLite DB, `create_all` plus the FTS5 DDL once per session, and truncates tables between tests. The suite (323 tests) runs in about 30 s.
- Migrations run as subprocesses against file DBs; running them per test session against `:memory:` is awkward.

## Options considered
1. **`alembic upgrade head` in the fixture:** library-standard; slower start, and in-memory SQLite has to be swapped for a temp file.
2. **Keep `create_all`, and guard the migrations separately:** fast suite; the model schema and the migrated schema could drift.

## Decision
Tests keep `create_all`. Drift is caught by `api/src/tests/test_migrations.py` (upgrade from empty, from a 0005-state DB, downgrade/re-upgrade, constraints, `alembic check`, single head) and by the CI `migrations` step (`upgrade head`, `alembic check`, exactly one head). Columns that matter to both carry a `server_default` so `create_all` matches the migration.

## Consequences
**Easier:** fast, simple fixtures.
**Harder:** the conftest FTS DDL must mirror the migration triggers by hand; a migration-only object (trigger, CHECK) is not exercised by ordinary tests.
**Revisit when:** a bug ships that only a migrated schema would have shown, or the suite moves off SQLite.

## Follow-ups
- [ ] When a migration adds a trigger or CHECK, add it to `conftest.py` and to `test_migrations.py` in the same change.
