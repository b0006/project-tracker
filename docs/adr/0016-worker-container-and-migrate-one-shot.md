---
id: 0016
title: Worker container and one-shot migrate
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
supersedes: 0006
---

## Context
- Phase 4 needs background work: the GitHub webhook inbox, the Friday 15:00 MSK drafts and reminder, the nightly GitHub reconcile, the missed-delivery sweep, pruning, and closing the week on time when nobody opens the app.
- Pattern library §6.1 keeps the request process free of schedulers and pollers. §4.3.7 / §4.3.10 run migrations in a separate step, never in the API at startup.
- ADR 0006 kept `alembic upgrade head && uvicorn …` in the api command. Adding a second process from the same image that way means two containers racing to migrate one SQLite file.
- There is one SQLite file, one droplet and no Redis. Host-wide cron is off-limits by the box contract.

## Options considered
1. **Tasks in the FastAPI lifespan:** no new container. They die with every api restart, run once per uvicorn worker, and tie slow GitHub calls to the request process.
2. **APScheduler (or similar) inside the api:** a new dependency with its own job store. It still lives in the request process and still double-runs with more than one api process.
3. **Host cron calling the CLI:** breaks the box contract (no host-wide changes) and adds a schedule outside the repo.
4. **A `worker` container plus a one-shot `migrate` service:** both built from the api image.

## Decision
Option 4 (D-01, D-02). In `deploy/compose.yml`, `migrate` runs `alembic upgrade head` once (`restart: "no"`). `api` and `worker` both wait for `migrate: service_completed_successfully`. The api command is exec-form uvicorn with `--workers 1` and no longer migrates. Exactly one `worker` runs `python -m src.worker` (`api/src/worker/`): one asyncio loop that ticks every `WORKER_TICK_SECONDS` (5 s). Each tick drains the `github_deliveries` inbox, runs `cycle_service.ensure_current`, then the due jobs of the code registry (`friday_drafts`, `prune`, `github_reconcile`, `github_delivery_sweep`), and finally writes the heartbeat `WORKER_HEARTBEAT_PATH`. The compose healthcheck (`python -m src.worker.health`) requires the heartbeat to be younger than 60 s. SIGTERM finishes the current unit of work and exits 0.

## Consequences
**Easier:**
- Jobs are claimed in `scheduled_runs` (`UNIQUE(job, period_key)`, `INSERT … ON CONFLICT DO NOTHING`), so a restart, a catch-up after a deploy or a retry never runs a period twice. Failed runs retry at most 3 times.
- Every unit of work is its own short BEGIN IMMEDIATE transaction. No network call happens inside a transaction: network jobs commit their `running` claim before calling GitHub. A 20 s file-DB load test (`pytest -m load`) shows the api and the worker share SQLite without `database is locked`.
- **A failed migration no longer takes the tracker down.** `remote-install.sh` runs the release's `migrate` service as its own one-off step (`compose run --rm --no-deps migrate`) before `compose up`, while the previous release keeps serving. Only after it exits 0 does `up` replace the api, worker and ui (its own `migrate` then re-runs as a no-op, and the script checks that `ulbi-tracker-migrate-1` is this release's container and exited 0).

**Harder:**
- **Single replica is a rule.** The inbox and the scheduler assume one consumer. A second worker would process deliveries twice; jobs are idempotent only per period. `test_compose_worker.py` forbids replicas.
- **The previous release runs on the new schema for a while.** It keeps serving (and its worker keeps writing) while the migration runs and until `up` replaces it, so every migration must keep working with the previous release's code (expand first, contract in a later release; `_docs/MIGRATIONS.md`). Each revision is its own transaction, so a failed deploy can leave the DB at an intermediate revision when a release ships several.
- **A deploy still restarts the containers.** Compose v5.6.1 stops the old api, worker and ui before it starts the new ones (seen in the 04-20 dry run), so the swap is a few seconds without the api: the time of a no-op `alembic upgrade head` plus startup, no longer the migration itself. Removing that blip would need a second api and a switch in nginx, which one SQLite writer per role does not want.
- A third container to watch: `docker compose ps`, the worker logs and the heartbeat age (`GET /github/status`, the `/github` page).

**Revisit when:** a second api process or a second worker is needed, or jobs outgrow one tick loop.

## Follow-ups
- [x] Run `migrate` before `compose up` in `deploy/scripts/remote-install.sh`, so the old stack keeps serving until the migration has succeeded (04 review fix, surface lane).
