---
id: 0006
title: Migrations run in the api command until Phase 4
status: superseded by 0016
date: 2026-11-06
deciders: Andrew (lead), Claude
---

> **Superseded by [ADR 0016](0016-worker-container-and-migrate-one-shot.md)** (Phase 4): migrations now run in the one-shot `migrate` service, and the api command no longer runs Alembic.

## Context
- Pattern library §4.3.7 and §4.3.10: migrate in a throwaway container of the new image before the swap; only the migrate step runs migrations, never the API at startup.
- `deploy/compose.yml` runs `alembic upgrade head && uvicorn …` in the api command. There is one api replica and one SQLite file.
- Phase 4 rewrites compose anyway to add the `worker` container and a one-shot `migrate` service.

## Options considered
1. **Add a `migrate` one-shot now:** library-standard; a compose and deploy-script change in a phase that is about security.
2. **Keep migrations in the api command until Phase 4:** no deploy change now; a failed migration stops the new api container instead of leaving the old one running.

## Decision
Migrations keep running in the api container command until Phase 4 introduces the one-shot `migrate` service. Alembic is transactional per revision with BEGIN IMMEDIATE (`api/alembic/env.py`), so a failed revision rolls back, and the nightly SQLite backup plus the release history allow a rollback.

## Consequences
**Easier:** no deploy-pipeline change in Phase 1.
**Harder:** a failed migration means downtime until a fix or a rollback; a second api replica would race the migration (there is none).
**Revisit when:** Phase 4 adds the worker, or anyone adds a second api replica.

## Follow-ups
- [x] Phase 4: one-shot `migrate` service, api command without `alembic upgrade head`; superseded by [ADR 0016](0016-worker-container-and-migrate-one-shot.md).
