---
phase: 01-secure-team-onboarding
plan: 09
subsystem: docs
tags: [architecture, adr, claude-md, changelog, plat-03, plat-04]

requires:
  - phase: 01-secure-team-onboarding (01-01..01-08)
    provides: the built system the docs describe (roles, forced change, tv revocation, MCP package, CSP Report-Only, CI, generated client)
provides:
  - docs/ARCHITECTURE.md (components, data model, request flows, deploy topology, rules, security model, known gaps, deviations)
  - docs/adr/0001..0011 + docs/adr/README.md index
  - rewritten CLAUDE.md for the tracker (no Skuware-era statements)
  - CHANGELOG.md 0.7.0 entry for Phase 1
affects: [phase-2-cycles, phase-3-report, phase-4-worker-webhooks, phase-5-docs, phase-6-telegram]

actuals:
  tokens: 16600
  tasks: 3
  commits: 3
plan_head_before: 75a460a9ca3cb4c1d848335b493108b2248c45af
plan_head_after: fd223245ecef72433238afc51d1b037f70ecd76c

tech-stack:
  added: []
  patterns:
    - "docs/ARCHITECTURE.md is updated by every phase that changes a seam; each section names the phase that extends it"
    - "Every pattern-library deviation is an ADR in docs/adr/, next free number, indexed in docs/adr/README.md"

key-files:
  created:
    - docs/ARCHITECTURE.md
    - docs/adr/README.md
    - docs/adr/0001-layer-first-backend-layout.md
    - docs/adr/0002-adr-location.md
    - docs/adr/0003-error-envelope-detail-code.md
    - docs/adr/0004-stateless-jwt-with-token-version.md
    - docs/adr/0005-tests-build-schema-with-create-all.md
    - docs/adr/0006-migrations-in-api-container-command.md
    - docs/adr/0007-rtk-query-codegen-openapi.md
    - docs/adr/0008-migration-file-naming.md
    - docs/adr/0009-english-ui-without-i18n.md
    - docs/adr/0010-two-fixed-roles-no-permission-catalog.md
    - docs/adr/0011-fsd-boundary-lint-deferred.md
  modified:
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "01-09: root CLAUDE.md is the current project brief; .claude/CLAUDE.md stays GSD-generated (refreshes on the next /gsd-map-codebase) and CLAUDE.md says the root file and docs/ARCHITECTURE.md win on conflict"
  - "01-09: CLAUDE.md lint command is uvx ruff@0.17.2 (the CI-locked version), not .venv/bin/ruff (0.17.4 locally)"
  - "01-09: _docs/DEPLOYMENT.md is marked historical (aaPanel recipe for another server); deploy/README.md is the runbook"

patterns-established:
  - "ADR format: pattern library §11 front matter (id, title < 10 words, status, date, deciders) + Context / Options considered / Decision / Consequences (Easier, Harder, Revisit when) / Follow-ups, one page"

requirements-completed: [PLAT-03, PLAT-04]

coverage:
  - id: D1
    description: "docs/ARCHITECTURE.md with Components, Data model, Request flows (webhooks/worker planned, Phase 4), Deploy topology, rules, security model, known gaps (D-36, GSD .claude/CLAUDE.md) and Deviations; every backticked repo path exists"
    requirement: PLAT-03
    verification:
      - kind: other
        ref: "Task 1 <automated> verify (headings + path-existence loop over 56 cited paths) and greps for 'planned, Phase 4' / 'D-36'"
        status: pass
    human_judgment: false
  - id: D2
    description: "ADRs 0001-0011, no gaps or duplicates, each with id/status/date and Context/Options considered/Decision/Consequences; README index in numeric order with status and links"
    requirement: PLAT-04
    verification:
      - kind: other
        ref: "Task 2 <automated> verify (count 11, numbering 0001..0011, section greps, README link count 11)"
        status: pass
    human_judgment: false
  - id: D3
    description: "CLAUDE.md describes this tracker (ulbi.soadap.com, lead/member, set-role, docs/ARCHITECTURE.md, docs/adr/README.md) with no Skuware-era phrases; CHANGELOG has a Phase 1 entry"
    requirement: PLAT-03
    verification:
      - kind: other
        ref: "Task 3 <automated> verify (positive greps + negative grep for skutickr.soadap.com|aaPanel|everyone is admin)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Docs read accurately and usefully for a newcomer (prose quality, no misleading statements)"
    verification: []
    human_judgment: true
    rationale: "Accuracy was checked against the code while writing, but readability and completeness for a new teammate are a human judgment"

duration: 7min
completed: 2026-11-07
status: complete
---

# Phase 1 Plan 09: Architecture Doc, ADRs and De-Skuware'd CLAUDE.md Summary

**`docs/ARCHITECTURE.md` traces the UI/REST, mutation, MCP, attachment and CSP-report flows to real files and records the rules later phases must keep. ADRs 0001–0011 record every pattern-library deviation from this phase. `CLAUDE.md` now describes the lead/member tracker at ulbi.soadap.com instead of Skuware-era SkuTickr.**

## Performance

- **Duration:** about 7 min
- **Started:** 2026-11-07T03:49:51Z
- **Completed:** 2026-11-07T03:57:12Z
- **Tasks:** 3 of 3
- **Files modified:** 15 (13 created, 2 modified)

## Accomplishments

- **ARCHITECTURE.md (PLAT-03):**
  - Components table (api, routers, deps, core, services, the `src/mcp_server/` package with 12 tools, CLI, migrations 0001–0006, OpenAPI export, UI/FSD, generated client, nginx, CI jobs; worker planned, Phase 4).
  - Data model: `users` (role CHECK, `uq_users_username_lower`, `must_change_password`, `token_version`), `api_tokens`, tickets + assignees, comments, watchers, events + notifications, attachments, FTS5 with the triggers restored in 0006. Cycles are planned, Phase 2.
  - Six request flows: (1) UI → nginx → REST with `check_session` (`tv`) and the forced-change gate, plus the UI's 401/403 handling; (2) mutation → service → `log_event`; (3) MCP → `_TokenInPath` → `ApiTokenVerifier` → `mcp_adapter` → `_actor` → service; (4) attachment upload/download with sniffing and rollback before streaming; (5) CSP report; (6) webhooks/worker planned, Phase 4.
  - Deploy topology: Cloudflare → Caddy edge → nginx → api, compose project, `deploy.sh`, migrations in the api command, `ENVIRONMENT: production`, the uv.lock image, data bind mount and backups.
  - 11 rules every phase keeps, the security model (including the API-token rules and Report-Only → enforced CSP), and the known gaps: D-36, the GSD-generated `.claude/CLAUDE.md`, CSP not yet enforced, the FSD lint gap, npm audit, the stale app title, and the hand-written RTK endpoints.
  - Each section names the later phase that extends it.
- **ADRs (PLAT-04):** 0001 layer-first layout · 0002 `docs/adr/` location · 0003 `{detail, code}` · 0004 token_version JWTs + 12 h TTL · 0005 `create_all` tests guarded by `test_migrations.py` · 0006 migrations in the api command until Phase 4 · 0007 rtk-query codegen · 0008 `NNNN_slug` naming · 0009 English UI, no i18n · 0010 two fixed roles + `selectIsLead` · 0011 FSD boundary lint deferred. The README index lists them in numeric order with status.
- **CLAUDE.md:** what the tracker is and where it runs, an architecture summary linking the two docs, roles, accounts and the forced change, public routes, hard invariants (including the `.nosync` symlinks), quick commands (pytest, ruff, alembic, vitest/lint/build, export + codegen, CLI `create-user`/`reset-password`/`set-role`/`seed`), CI jobs, deploy, live API calls with a placeholder token, and key paths. Every Skuware-era statement is gone. The stale `view=current|icebox` and `"area":"UI"` examples were corrected to `active|backlog|archive` and `FRONTEND`.
- **CHANGELOG.md:** a 0.7.0 Phase 1 entry covering security hardening, accounts and roles, CI, the generated client, MCP and the docs, plus the one-time logout on deploy.

## Task Commits

1. **Task 1 (tracer): architecture doc** - `de322a9` (docs)
2. **Task 2: ADRs 0001–0011 + index** - `ca21bea` (docs)
3. **Task 3: CLAUDE.md rewrite + CHANGELOG entry** - `fd22324` (docs)

Tracer gate: auto mode is off, `human_verify_mode` is end-of-phase, and the tracer's verify is automated-only. I re-ran it (headings plus the path-existence loop), it passed, and Task 2 followed.

## Files Created/Modified

- `docs/ARCHITECTURE.md`: the architecture of record (PLAT-03)
- `docs/adr/0001`–`0011-*.md`, `docs/adr/README.md`: the deviation ADRs and their index (PLAT-04)
- `CLAUDE.md`: the project brief for Claude, rewritten
- `CHANGELOG.md`: the Phase 1 entry
- `.planning/phases/01-secure-team-onboarding/deferred-items.md`: 3 new open items (committed with this SUMMARY)

## Decisions Made

See `key-decisions` in the frontmatter. In Task 1, the ADR index link in ARCHITECTURE.md is written as a markdown link, not a backticked path, so Task 1's path-existence check passes before Task 2 creates the file. The file exists now.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Stale examples in the old CLAUDE.md**
- **Found during:** Task 3
- **Issue:**
  - The old file used `view=current|icebox`, but the API's `VIEWS` are `active|backlog|archive`.
  - Its sample POST used `"area":"UI"`, which is not in `AREAS`.
  - It listed `.venv/bin/ruff`, which is 0.17.4 locally, while CI locks 0.17.2.
- **Fix:** The rewritten CLAUDE.md uses the real view names, `FRONTEND` and `uvx ruff@0.17.2`.
- **Files modified:** `CLAUDE.md`
- **Committed in:** fd22324

**2. [Rule 2 - Accuracy] Extra known gaps found while tracing flows**
- **Found during:** Task 1
- **Issue:** Three gaps the plan did not list:
  - `DELETE /tickets/{id}` deletes in the router, with no service and no event (part of D-36).
  - The FastAPI title and description still say "SkuTickr … no roles", and that text is in `openapi.json`.
  - `_docs/DEPLOYMENT.md` and `_docs/MIGRATIONS.md` are partly SkuTickr-era.
- **Fix:** All three are recorded in ARCHITECTURE.md known gaps, CLAUDE.md marks DEPLOYMENT.md as historical, and all three are logged in `deferred-items.md`. They are not fixed: the title change needs export + codegen, and the doc refresh is out of scope.
- **Committed in:** de322a9, fd22324 (and the docs commit for deferred-items)

**3. [Process] Commits on `main`**
- Per the orchestrator's sequential instructions and `branching_strategy: none`. Nothing was force-moved.

**Total deviations:** 2 auto-fixed (1 bug, 1 accuracy) and 1 process note.
**Impact on plan:** None on scope. Every planned file, heading and verify command is delivered.

## Issues Encountered

None.

## Known Stubs

None. The docs contain no placeholder sections. `TOKEN=...` in CLAUDE.md is a deliberate placeholder (T-01-35).

## Threat Flags

None. These are docs only, with no new surface. T-01-35: no `.env` values, tokens or secrets were copied; the docs name env keys only. T-01-36: the negative grep and the path check pass.

## User Setup Required

None.

## Next Phase Readiness

- Phase 1's plans are all summarized. Two items remain before invites:
  - the post-bake commit that flips the CSP to enforced;
  - the deploy and UAT backstops recorded in 01-07 and 01-08.
- A later `/gsd-map-codebase` refreshes `.claude/CLAUDE.md`. Until then it still says "everyone is admin" (recorded in known gaps).
- Phases 2–6 have a defined home for their changes in ARCHITECTURE.md (the "Extended by" lines and the planned flows) and should take ADR 0012 onward.

## Verification

- Task 1 verify: all four headings present, no missing paths (56 unique backticked paths); `planned, Phase 4` ×3, `D-36` ×1, Known gaps + Deviations present.
- Task 2 verify: 11 files numbered 0001..0011, every required key and section present, README link count 11.
- Task 3 verify: positive greps pass, and the negative grep finds nothing.
- `cd api && .venv/bin/python -m pytest -q`: 323 passed. `cd ui && npm test` 94/94, `npm run lint` 0 errors (the pre-existing warning remains), `npm run build` green.

## Self-Check: PASSED

- FOUND: docs/ARCHITECTURE.md, docs/adr/README.md, docs/adr/0001..0011 (11 files), CLAUDE.md, CHANGELOG.md
- FOUND commits: de322a9, ca21bea, fd22324 (ancestors of HEAD; `git rev-list --count 75a460a..HEAD` = 3)

*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*
