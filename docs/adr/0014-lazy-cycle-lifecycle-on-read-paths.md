---
id: 0014
title: Reads may close cycles until the Phase 4 worker
status: accepted
date: 2026-11-07
deciders: Andrew (lead), Claude
---

## Context
- Weekly cycles (D-08..D-14) must close at Monday 00:00 Moscow time and carry unfinished tickets into the next week, with nobody pressing a button.
- There is no worker container until Phase 4, and the deploy contract keeps host-wide cron off the shared droplet.
- The pattern library expects GETs to be read-only. SQLite sessions already start with `BEGIN IMMEDIATE` (`core/db.py`), so every request is a short write transaction anyway.

## Options considered
1. **A cron job or worker container now:** the "right" home, but it is Phase 4 scope, adds a container and a schedule to the box, and still needs the lazy path for the minutes between Monday 00:00 and the first tick.
2. **An app-lifespan background task:** runs in the api process, but one uvicorn worker restart or a sleeping box skips it, and it races the first request anyway.
3. **Lazy lifecycle on cycle-aware operations:** `cycle_service.ensure_current(db, now)` closes, oldest first, every non-closed cycle whose `ends_at <= now` (carrying each into its successor), then returns or creates the active cycle. Every REST handler and MCP tool that calls it commits.

## Decision
Option 3. Reads may close cycles until the Phase 4 worker exists. Every cycle-aware handler (REST and MCP, GETs included) ends with `await db.commit()`; services only flush. The successor is the earliest existing non-closed cycle that is still running or in the future, else the cycle for `now`, so past weeks are never created. Close is idempotent, so the worker can later call the same `ensure_current`.

## Consequences
**Easier:**
- The week runs itself with no infrastructure. The first request after Monday 00:00 MSK closes the old week, and the same code path will serve the worker.

**Harder:**
- A GET can write (cycles, `cycle_tickets`, `CYCLE_CHANGE` events). When nothing is due it costs two indexed queries.
- Concurrent first requests on Monday serialise at `BEGIN IMMEDIATE` (up to `busy_timeout`); the second sees the committed close and does nothing. The partial unique index `uq_cycles_one_active` is the backstop.
- A handler that forgets to commit silently rolls the close back, and the next request repeats it. Tests cover two consecutive requests writing exactly one set of events.

**Revisit when:** Phase 4 adds the worker container; it should call `ensure_current` on a Monday schedule, and reads may then stop closing cycles.

## Follow-ups
- [x] Phase 4: the worker (ADR 0016) now also drives `ensure_current` on every tick (every `WORKER_TICK_SECONDS`, 5 s), in its own short transaction, so a due week closes on time even when nobody opens the app. Reads keep calling it and keep committing; the meaning of this ADR is unchanged. The close is idempotent, and an api request and a worker tick racing on Monday close the week exactly once (`test_worker_loop.py`).
