---
phase: 09-ticket-dependencies
plan: 08
subsystem: docs
tags: [adr, architecture, claude-md, migrations, changelog, runbook, dependencies]
status: complete

requires:
  - phase: 09-ticket-dependencies
    provides: "09-01..09-07: ticket_links and the write rule, the read model and routes, the backfill CLI and dry run, MCP, the ticket card, the Readiness column, the phase graph"
provides:
  - ADR 0027 (accepted) with its index row and docAnchor case
  - docs/ARCHITECTURE.md Dependencies component, ticket_links row, flow 30, rule 35, roles line, known gap, deviations, migrations 0001..0022 (next 0023)
  - CLAUDE.md Dependencies bullet, MCP depends_on, core/services lists, the Dependencies invariant, migrations invariant, the backfill-dependencies CLI line and key file rows
  - _docs/MIGRATIONS.md 0022_ticket_links row, next 0023
  - CHANGELOG Phase 9 entry
  - deploy/README.md "Dependency backfill" runbook (snapshot, preview, apply only after the lead's yes)
affects: [the Phase 9 ship, the production backfill after the lead's yes]

actuals:
  tokens: 13400
  tasks: 2
  commits: 2
plan_head_before: e67f46c8ef43f1c32dd83ada7efc0c61f62c25ec
plan_head_after: f250f216b2db34fa858e68485d8b3a6de05e77b6

tech-stack:
  added: []
  patterns:
    - "An ADR that widens an accepted ADR's scope amends it from the new record, leaving the old body untouched"

key-files:
  created:
    - docs/adr/0027-ticket-dependency-links.md
  modified:
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - _docs/MIGRATIONS.md
    - CHANGELOG.md
    - deploy/README.md

key-decisions:
  - "ADR 0027 amends ADR 0026's scope (the can_assign flag also covers dependency links) without editing 0026"
  - "The ARCHITECTURE anchor case in docAnchor.cases.json gains the flow 30 heading, so the static fixture keeps every heading of the page"
  - "CLAUDE.md's authorization invariant no longer calls the assignment rule 'the one row-dependent check': the dependency rule is placed the same way"
  - "The runbook snapshots with the nightly backup.sh run by hand, since the ТЗ import section has no snapshot step to copy"

requirements-completed: [DEP-07]

duration: 16min
completed: 2026-11-13
---

# Phase 9 Plan 08: Docs and the phase's final local gate Summary

**ADR 0027 records the needs-only `ticket_links` design and widens ADR 0026's sub-lead flag to links. ARCHITECTURE (flow 30, rule 35, the `ticket_links` row), CLAUDE.md, the migrations guide, the changelog and a preview-first backfill runbook now describe the code as built. The whole phase is green locally: 6066 api tests and 3245 UI tests pass, and the contract diff is empty.**

## Performance

- **Duration:** about 16 min (10.5 of them the full api suite)
- **Started:** 2026-11-13T04:02:42Z
- **Completed:** 2026-11-13T04:19Z
- **Tasks:** 2
- **Files:** 8 (1 created, 7 modified)

## Accomplishments

- **ADR 0027** "Ticket dependency links edited by leads and sub-leads" (accepted, five sections). It covers:
  - the options and the choice of one needs table with everything else computed on read;
  - the update order (parse, compare sets, rights, self, cap, existence, loop) and where the rights check sits;
  - the codes, the silent `DEPENDENCY_CHANGE`, the caps (30 needs; tree 30 levels and 200 nodes) and MCP with no new tool;
  - the amendment of ADR 0026's scope, and the silent cascade on delete;
  - the follow-up that the backfill runs on production only after the lead's yes.
  The index row and the anchor case are in place.
- **docs/ARCHITECTURE.md:**
  - the intro now reads "as of Phase 9";
  - the models and migrations row says `0001`..`0022` (next `0023`), and the core kernel, services and CLI rows list the new modules;
  - a new Dependencies component row covers the writer, the read model, `core/dep_graph`, the routes, the codes, MCP and the UI slices;
  - the `ticket_links` data-model row;
  - flow 30 (add or remove, the rule, rows, the tree, the phase graph, MCP, the backfill);
  - rule 35, the Roles line, a known gap (delete drops links with no event), the "Extended by" line and the Deviations entry.
- **CLAUDE.md:**
  - the architecture block's lists and `0001..0022`;
  - a Roles sentence and a Dependencies bullet;
  - the MCP bullet gains `depends_on` and the result fields (still 37 tools);
  - the authorization invariant and a new Dependencies invariant;
  - the migrations invariant (0022, next `0023_<slug>.py`), the `backfill-dependencies` CLI line, and 11 key file rows.
- **_docs/MIGRATIONS.md:** "Twenty-two migrations", a `0022_ticket_links` row (create-table only, deploy-safe with the 0021 code, the downgrade drops the index and the table), and the stale naming note "next: `0021`" is fixed to `0023`.
- **CHANGELOG.md:** a Phase 9 section above Phase 8, with no names, tokens or env values.
- **deploy/README.md:**
  - a Day-to-day pointer;
  - a "Dependency backfill" section: snapshot, preview with `--report -`, compare with `09-BACKFILL-DRYRUN.md`, `--apply` only after the lead's yes, preview again;
  - it states that the backfill is idempotent and silent, never edits a body and never removes a link, and how to undo it.

## Task Commits

1. **Task 1 (tracer): ADR 0027, its index row and anchors, ARCHITECTURE flow 30, rule 35 and the `ticket_links` row**: `3977aaa2` (docs)
2. **Task 2: CLAUDE.md, the migrations guide, the changelog and the backfill runbook**: `f250f216` (docs)

## Final local gate (whole phase)

| Check | Result |
|---|---|
| `alembic upgrade head` on a scratch `DATABASE_URL` | 0001 → 0022 applied |
| `alembic check` | No new upgrade operations detected |
| `alembic heads` | exactly one: `0022 (head)` |
| api `pytest -q` | **6066 passed, 3 deselected** (the load tests), 8 warnings, 10 min 30 s |
| `uvx ruff@0.17.2 check .` / `format --check .` | All checks passed / 330 files already formatted |
| Task 1 doc tests (`test_doc_outline`, `test_docs_bundle`, `test_docs_read`, `test_docs_sync`, `test_mcp_docs`) | 204 passed |
| UI `npm test -- docAnchor` | 78 passed |
| OpenAPI export + codegen, `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated` | empty |
| UI `npx tsc -b` | clean |
| UI `npx eslint .` | clean |
| UI `npx vitest run` | **158 files, 3245 tests passed** |
| UI `npm run build` | built (only the existing chunk-size warning) |
| `grep -rn dangerouslySetInnerHTML` over the new UI slices | nothing |

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

**1. [Rule 2 - Correctness] The ARCHITECTURE anchor case also gains flow 30**
- **Found during:** Task 1.
- **Why:** the `docs/ARCHITECTURE.md` case in `docAnchor.cases.json` lists every heading of the page through flow 29. The fixture is static, so nothing fails without the new heading. I added `### 30. …` and its anchor so the server and the UI are still checked against every section of the page.
- **Commit:** `3977aaa2`

**2. [Rule 1 - Accuracy] Two CLAUDE.md sentences that the new rule made untrue were updated**
- **What changed:** the Roles bullet now says that sub-leads also change dependency links. The authorization invariant no longer calls the assignment rule "the one row-dependent check": the dependency rule is placed the same way.
- **Commit:** `f250f216`

**3. [Note] The runbook's snapshot step**
- The plan says "take a DB snapshot first as the ТЗ import section does", but that section has no snapshot step. The runbook runs the nightly `deploy/scripts/backup.sh` by hand. It writes an integrity-checked `tracker-<date>.sqlite`, and the undo path points at `_docs/MIGRATIONS.md` "Backup + restore".

**4. [Note] ARCHITECTURE intro and "Extended by" line**
- These were not in the plan's list. The intro still said "State as of Phase 7" and the "Extended by" line ended at Phase 7, so both now name Phases 8 and 9.

**Total deviations:** 2 small fixes and 2 notes. Scope is unchanged.

## Issues Encountered

None. The api suite ran in the background (10.5 min) while ruff, the contract check and the UI checks ran.

## Known Stubs

None (documentation only).

## Threat Flags

None. The docs name env keys only, never values or tokens. The CHANGELOG names no teammate. The runbook and ADR 0027 make the order explicit: preview, then the lead's yes, then apply (T-09-35). I ran no `--apply` and no deploy, called no live API and installed no package (T-09-SC).

## User Setup Required

None for this plan. Applying the backfill on production waits for the lead's yes (`deploy/README.md` "Dependency backfill").

## Next Phase Readiness

- Phase 9 is complete on `feat/ticket-deps` and green locally. End-of-phase UAT still has these checks left:
  - the 320 px passes from 09-05, 09-06 and 09-07;
  - the lead's review of the 16 ambiguous backfill findings.
- After that come the merge and deploy (only when asked), then the backfill apply after the lead's yes.

## Self-Check: PASSED
