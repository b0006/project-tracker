---
phase: 04-github-automation-and-background-worker
plan: 24
subsystem: docs
tags: [adr, architecture, claude-md, changelog, migrations, worker, github]
requires:
  - phase: 04-github-automation-and-background-worker
    provides: "every Phase 4 SUMMARY (04-01..04-23): what shipped, names, routes, codes, settings, jobs; 04-20's load-test gate (pytest marker) and the Compose v5.6.1 recreate-before-migrate finding"
provides:
  - "ADR 0016 worker container + one-shot migrate (supersedes 0006), ADR 0017 GitHub status by snapshot + recompute, ADR 0018 github system user + is_system"
  - "ADR 0006 marked superseded by 0016; ADR 0014 worker note; ADR index next number 0019"
  - "docs/ARCHITECTURE.md as of Phase 4: worker / migrate / integrations components, the Phase 4 tables, flows 6 and 11-13, topology, rules 16-20, gaps"
  - "_docs/MIGRATIONS.md: migrate one-shot, 0001..0012, the 0012 notifications batch rebuild, next 0013"
  - "CLAUDE.md: 25 MCP tools, POST /api/v1/github/webhook in Public routes, worker + GitHub bullets, new invariants, next revision 0013_, quick commands, CI load step, deploy paragraph, key file paths"
  - "CHANGELOG 0.10.0"
affects: [phase-4-verification, phase-5, phase-6, deploy-review-fix]
actuals:
  tokens: 17700
  tasks: 2
  commits: 2
plan_head_before: 1388dff6b7a90562b7fedcd412ca5fed4762a924
plan_head_after: dfcf121224900ac9e6e8db0d1c6d0bd944864993
tech-stack:
  added: []
  patterns:
    - "Docs record current deploy behaviour (Compose recreates before migrate) as behaviour, with the fix as an ADR follow-up, not as a decision"
key-files:
  created:
    - docs/adr/0016-worker-container-and-migrate-one-shot.md
    - docs/adr/0017-github-status-snapshot-recompute.md
    - docs/adr/0018-github-system-user.md
  modified:
    - docs/adr/0006-migrations-in-api-container-command.md
    - docs/adr/0014-lazy-cycle-lifecycle-on-read-paths.md
    - docs/adr/README.md
    - docs/ARCHITECTURE.md
    - _docs/MIGRATIONS.md
    - CLAUDE.md
    - CHANGELOG.md
key-decisions:
  - "04-24: the Compose v5.6.1 recreate-before-migrate outage is written as current behaviour in ADR 0016 (Consequences + a follow-up to run migrate before `up`), ARCHITECTURE Deploy topology and Known gaps, MIGRATIONS and CLAUDE.md Deploy; no deploy script was changed"
  - "04-24: _docs/MIGRATIONS.md is in English (not Russian), so it was updated in English; its SkuTickr-era sections (docker exec skutickr-api, volumes) were left as they are, only the migration list, where migrations run, the batch-mode note and the naming line changed"
  - "04-24: ADR 0006 keeps its body and gets status `superseded by 0016` plus a banner; the ADR index row says `superseded by 0016`, the new 0016 row says `accepted (supersedes 0006)`"
patterns-established:
  - "ADRs that replace a decision carry `supersedes: NNNN` in the front matter"
requirements-completed: [PLAT-05, PLAT-06]
duration: 9min
completed: 2026-11-08
status: complete
---

# Phase 4 Plan 24: Phase 4 docs, ADRs 0016-0018, brief and changelog Summary

**The repo now describes Phase 4 as it shipped. There are three new ADRs: the worker container with a one-shot migrate (superseding 0006), GitHub status by snapshot and recompute, and the `github` system user. ARCHITECTURE covers the worker, the four new tables, the webhook, jobs, resync and reminder flows, and the migrate → api + worker topology, including today's deploy outage. CLAUDE.md says 25 MCP tools, lists the public webhook route, adds the new invariants and gives `0013_` as the next migration. CHANGELOG has a 0.10.0 entry. No values are written anywhere.**

## Performance

- **Duration:** about 9 min
- **Started:** 2026-11-08T07:44:46Z
- **Tasks:** 2 of 2
- **Files:** 10 (3 created, 7 modified)

## Accomplishments

- **ADRs** (in the 0015 template):
  - 0016 "Worker container and one-shot migrate". Options: lifespan tasks, APScheduler, host cron, worker + one-shot. Consequences: single replica, heartbeat, idempotent `scheduled_runs`, no network inside a transaction. It also records the 04-20 finding as **current behaviour**: Compose v5.6.1 stops the old api, worker and ui before `migrate` runs, so each deploy is a short outage and a failed migration leaves the stack down until rollback. A follow-up suggests running migrate before `up`.
  - 0017 "GitHub status by snapshot and recompute": action-driven vs snapshot, the pure `desired_status`, the guards, the transition-gated backward move, the partial uniques, staleness per dimension, inbox dedupe, and reconcile + sweep as recovery.
  - 0018 "A github system user marked is_system": attribution without `actor_id=None`, and every exclusion path (sign-in, admin actions, rosters and pickers) with the `system_user` refusals.
  - 0006 is `superseded by 0016` (with a banner, and its follow-up ticked). 0014 has a ticked follow-up saying the worker drives `ensure_current` every tick, meaning unchanged. The index lists 0016-0018, and the next number is `0019-…`.
- **docs/ARCHITECTURE.md:**
  - New in the components table: Worker, Migrate and Integrations rows; the GitHub routes, services, `github_keys` and MCP `tools/github.py`; 25 tools; the CLI `github-reconcile`; migrations `0001`..`0012` with next `0013`; the Phase 4 UI slices.
  - Data model: `scheduled_runs`, `github_deliveries`, `ticket_git_links` (columns checked against `models/github.py`), `github_unmapped_accounts`, the `users` GitHub columns plus `is_system`, and the `notifications` rebuild.
  - Flows: flow 6 is now "GitHub webhook → inbox → worker → recompute". New flows: 11 "Scheduled jobs", 12 "Resync and the delivery sweep", 13 "Friday reminder". Flows 7, 9 and 10 now mention the worker and the PR rows.
  - Deploy topology: the migrate → api + worker order, the current outage behaviour, the worker health and webhook checks, and the GitHub keys by name only.
  - Rules 16-20: exactly one worker; no network inside a transaction; recompute is the only GitHub writer; `notify_user` is the only other Notification writer; `is_system` exclusion.
  - Security model: webhook, token, untrusted GitHub text, system user.
  - Known gaps: deploy outage; check suites over a fine-grained PAT; repo hook until `admin:org_hook`; Telegram reminder in Phase 6; early CI/review facts; SQLite write ceiling. The stale "PR slots empty" and "worker close lands in Phase 4" gaps are gone.
- **_docs/MIGRATIONS.md:** the migration table now covers 0001..0012 (next 0013). "Where migrations run (since Phase 4)" explains the `migrate` one-shot, the Dockerfile `CMD` that compose overrides, and the Compose behaviour. A note explains the one allowed batch rebuild, on `notifications` in 0012, and why it was safe; tickets and comments stay forbidden.
- **CLAUDE.md** (the handoffs):
  - "23 tools, final for Phase 3" is now 25 tools, listing `ticket_dev_status` and `link_pr`, with `link_pr` named a preview/confirm tool.
  - "The api command runs `alembic upgrade head` before uvicorn (until Phase 4)" is replaced: the migrate one-shot runs first, then the api with `--workers 1` and one worker, and the paragraph names the current Compose outage.
  - Public routes gain `POST /api/v1/github/webhook` (HMAC, fail-closed).
  - New Worker and GitHub bullets, with routes and codes. The Friday job is added to the report bullet, and the team-views line now says Phase 4 filled the PR slots.
  - Five new hard invariants. Migrations `0001..0012`, "Next revision is `0013_<slug>.py`".
  - Quick commands gain `python -m src.worker`, `pytest -m load -q src/tests/load` and `github-reconcile [--ticket UL-n]`. The CI paragraph has the Load test step.
  - The architecture summary has `src/worker/` and `src/integrations/`, and there are 14 new key-file rows.
- **CHANGELOG.md:** `## 0.10.0 — Phase 4: GitHub Automation and Background Worker (unreleased; migration 0012; 25 MCP tools)`. It has 11 bullets: worker + migrate, Friday drafts + reminder, webhook automation, identity + unmapped, Development panel + badges + team PRs, report facts, resync + sweep, the GitHub page, MCP 25, the load test, deploy + docs.

## Task Commits

1. **Task 1: The three design decisions of the phase are recorded as ADRs** - `6970feb` (docs)
2. **Task 2: The architecture, migrations guide, project brief and changelog describe the phase that shipped** - `dfcf121` (docs)

## Verification

- Task 1 verify: the three ADR files exist, the index names `0019`, and 0006 says `Superseded`. `grep -c "0016\|0017\|0018" docs/adr/README.md` gives 4, `ensure_current` is in ADR 0014, and the `KEY=value` grep over `docs/adr` prints nothing.
- Task 2 verify: `test_mcp_setup_doc.py` + `test_ci_contract.py` gave **9 passed**. `0013_`, `github/webhook` and `25 tools` are in CLAUDE.md, `0.10.0` is in CHANGELOG, and ARCHITECTURE matches `ticket_git_links|github_deliveries|scheduled_runs` 13 times. The `(SECRET|TOKEN)=[A-Za-z0-9]{8,}` grep over `docs CLAUDE.md CHANGELOG.md _docs` prints nothing (exit 1).
- Sanity, no code changed: backend `pytest -q` gave **1938 passed, 3 deselected** (the load tests) in 116 s. UI vitest gave **895 passed (79 files)**. No route or schema changed, so OpenAPI/codegen were not needed.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

None. The plan was executed as written. Two notes:

- **[Scope note] `_docs/MIGRATIONS.md` is English.** The plan said "Russian where it already is", and this file is not Russian, so it was updated in English. Its old SkuTickr-era operational sections (`docker exec skutickr-api`, named volumes) are out of scope and were left alone; `deploy/README.md` is the current runbook.
- **[Orchestrator handoff] Compose outage wording.** As instructed, the recreate-before-migrate behaviour is phrased as current behaviour in ADR 0016, ARCHITECTURE, MIGRATIONS and CLAUDE.md, and ADR 0016 carries a follow-up to run `migrate` before `up`. No deploy script was changed. If the review-fix stage changes `remote-install.sh`, update those four places and tick the ADR 0016 follow-up.

## Known Stubs

None.

## Threat Flags

None. T-04-57: docs name keys only, and the grep above confirms there are no values. T-04-SC: no package was added.

## User Setup Required

None.

## Next Phase Readiness

The phase docs are complete for the phase gate. `.claude/CLAUDE.md` (generated by GSD) still describes the Skuware-era tracker and was not hand-edited, as the plan says; it refreshes on the next `/gsd-map-codebase`.

## Self-Check: PASSED

- FOUND: docs/adr/0016-worker-container-and-migrate-one-shot.md, docs/adr/0017-github-status-snapshot-recompute.md, docs/adr/0018-github-system-user.md
- FOUND: 6970feb, dfcf121 (ancestors of HEAD)
