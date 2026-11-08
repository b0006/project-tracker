---
phase: 05-team-docs-and-architecture-space
plan: 14
subsystem: docs, github-page
status: complete
tags: [docs, architecture, claude-md, changelog, mcp, jobs]
requires:
  - 05-01..05-13 (everything Phase 5 shipped; the handoffs addressed to 05-14 / the docs pass)
provides:
  - docs/ARCHITECTURE.md Docs component, data model rows, flows 14-15, rules 21-24, security notes, known gaps, ADR 0019 link
  - CLAUDE.md Docs bullet, MCP 29 / cap 30, docs invariants, next migration 0014, docs-sync CLI, docs key paths
  - CHANGELOG 0.11.0 (Phase 5)
  - REQUIREMENTS MCP-01 note (ADR 0019)
  - JOB_COPY row docs_sync ("Docs sync") on the lead's /github page
affects:
  - orchestrator (deploy, then the D-20 seed pages; "deployed as release …" in the 0.11.0 heading)
  - every later phase (next migration 0014; new docs read paths go into test_docs_visibility.py)
actuals:
  tokens: 10700
  tasks: 2
  commits: 2
plan_head_before: fdfa51e860e6b1da7f76ad50fa3efa4eaf6b48a7
plan_head_after: 27e00a8bc8831000a52714310eccce4e9df739b9
tech-stack:
  added: []
  patterns:
    - the architecture doc is itself a synced page, so the tracker's own Docs section shows it after docs-sync
key-files:
  created: []
  modified:
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md
    - .planning/REQUIREMENTS.md
    - api/src/core/errors.py
    - ui/src/widgets/GitHubStatus/jobCopy.ts
    - ui/src/widgets/GitHubStatus/JobsCard.tsx
    - ui/src/pages/GitHubPage/GitHubPage.test.tsx
key-decisions:
  - "Docs sync sits second in the Scheduled jobs card (right after Friday drafts, as the plan says); its done line shows the 12-hex bundle key as the period, with no special copy"
  - "invalid_comment gets no getErrorCode line: DocComments shows its own fixed SAVE_FAILED text and never reads the map, so a map entry would change nothing (a handoff, not a change here)"
patterns-established: []
requirements-completed: [DOCS-01, DOCS-02, DOCS-03, DOCS-04]
duration: 10min
completed: 2026-11-08
---

# Phase 5 Plan 14: Docs pass Summary

**ARCHITECTURE.md, CLAUDE.md, CHANGELOG 0.11.0 and the MCP-01 note now match Phase 5: the Docs component, the docs_sync job, migration 0013, 29 MCP tools under the ADR 0019 cap of 30. The /github page lists Docs sync, and a CLI sync of the new ARCHITECTURE.md gives `tracker/architecture` sections `14-docs-sync` and `15-reading-searching-and-linking-docs`.**

## Performance

- Duration: about 10 min (2026-11-08T17:34Z to 17:44Z)
- Tasks: 2 of 2
- Files modified: 8

## What was built

### Task 1: ARCHITECTURE.md and the Docs sync job row (tracer)
- **Intro** now says "State as of Phase 5" and names the Docs section.
- **Components:**
  - New **Docs** row: the two sources, every `/api/v1/docs` route, `visible_clause` and the D-19 404 rule. It also lists the UI slices: `pages/DocsPage`, `widgets/DocsTree`, `widgets/DocView` (with `CommentsSection` and `LinkedFromSection`), `features/EditDoc` (with `ArchiveActions`), `features/DocHistory`, `features/DocComments`, `widgets/TicketDocLinks`, `entities/Doc` and `shared/lib/docAnchor.ts` with its cases fixture. It notes the `MarkdownEditor` `attachments` prop.
  - Changes to existing rows: `doc_outline.py` added to Core. `docs_service` added to Services, and spec progress is marked per caller.
  - MCP row: `tools/docs.py`, `search` scope, `get_ticket.doc_links`, 29 tools under [ADR 0019]. CLI gains `docs-sync`.
  - Migrations are now 0001..0013, next 0014. The Worker job list gains `docs_sync`. The generated client covers `docs` and `entities/Doc` cache tags. `ticket_responses` fills `doc_links` on GET and PATCH only.
- **Data model:** rows for `doc_pages`, `doc_page_versions` (append-only triggers), `doc_sections` + `doc_sections_fts` (derived, `porter unicode61`) and `doc_comments`. The `scheduled_runs` period key now includes the bundle key, and the last migration is 0013.
- **Flows:**
  - New flow 14, Docs sync: bundle mapping, once per bundle key, fail closed, upsert by fixed path, archive or unarchive, the CLI.
  - New flow 15, reading, searching and linking docs: read-time link rewriting, anchors and the shared fixture, `visible_clause`, prefix search, lead writes with `revision`, doc links and Linked from, comments, per-caller spec progress, and the four MCP docs tools.
  - Flow 11 lists `docs_sync` and the page's Docs sync row. Flow 3 says there is no docs archive or delete tool.
- **Deploy topology:** the repo-root api build context, the allow-list `.dockerignore`, `/app/repo-docs` and the dev-image note.
- **Rules 21-24:** repo pages are read-only, versions are append-only, sections are derived (bump `OUTLINE_VERSION`), and every docs read goes through `visible_clause` (new read paths go into `test_docs_visibility.py`).
- **Security model:** lead-only doc pages, and doc text treated as untrusted over MCP.
- **Known gaps:**
  - search does not fold ё/е, and punctuation-only terms are dropped
  - doc comments send no notifications
  - docs after a rollback need the `docs-sync` CLI
  - `doc_links` are resolved only on GET and PATCH
  - `?version=n` is lead-only in the UI (A6)
- **Deviations** names Phase 5 [ADR 0019](../../../docs/adr/0019-mcp-tool-budget-30.md), linked as `adr/0019-mcp-tool-budget-30.md` in ARCHITECTURE.md.
- **jobCopy.ts:** `{ job: 'docs_sync', name: 'Docs sync', schedule: 'once per release, when the docs change' }`, placed after `friday_drafts`. A new GitHubPage test serves `docs_sync`. It checks the order (Friday drafts, Docs sync, Nightly GitHub resync, Missed delivery sweep), the schedule text, and the bundle key shown as the period. The JobsCard docstring was updated to match.

### Task 2: CLAUDE.md, CHANGELOG, REQUIREMENTS
- **CLAUDE.md:**
  - Architecture block: `doc_outline`, `docs_service`, migrations 0001..0013, and the synced repo docs.
  - MCP bullet: 29 tools with a cap of 30 under ADR 0019; `list_docs`, `get_doc`, `get_conventions` and `save_doc` (lead-only, `confirm`, `revision` to edit); the `search` scope; `get_ticket.doc_links`.
  - New **Docs** bullet: the two sources, `docs_sync` and `docs-sync`, team pages, comments without notifications, search, doc links, the editor's `attachments={false}`, and every docs code including `invalid_comment` and `revision_required`.
  - Team views: spec progress is per caller, with `docs` rows and 0/0 doc-only labels, and MCP wraps the titles. The Worker job list gains `docs_sync`.
  - Hard invariants gain the docs rules and the `test_docs_visibility.py` instruction. The migration line now reads 0001..0013 and "Next revision is `0014_<slug>.py`".
  - Quick commands gain `python -m src.cli docs-sync`. The Deploy section notes the repo-root build context and the allow-list.
  - Key paths gain 11 rows: service, outline, REST, MCP, migration, `.dockerignore`, the sweep test and the UI slices. The migrations row now names `0013_docs.py`.
- **CHANGELOG 0.11.0 (Phase 5, migration 0013, 29 MCP tools):** nine bullets:
  - the Docs section
  - the bundle and sync
  - lead pages with versions
  - lead-only pages
  - comments
  - ticket doc links and Linked from
  - the product architecture space and spec progress
  - the MCP docs tools and ADR 0019
  - schema, deploy and docs, with `DOCS_SOURCE_DIR` named by key only
- **REQUIREMENTS MCP-01:** "(Phase 5: 29 tools; ADR 0019 raised the cap to 30.)". The DOCS checkboxes were left alone.

## Task Commits

| Task | Commit | Message |
|------|--------|---------|
| 1 | 75b0b75 | docs(05-14): describe the Docs component in ARCHITECTURE.md and show Docs sync on /github |
| 2 | 27e00a8 | docs(05-14): bring CLAUDE.md, the changelog and MCP-01 up to Phase 5 |

## Tracer gate (Task 1)

The `<verify>` was run end to end on the committed slice. `test_doc_outline.py` and `test_docs_read.py` passed (103). That includes `test_every_link_in_every_bundled_doc_resolves`, so the new ADR 0019 link resolves.

Next, a fresh scratch DB was taken to `alembic upgrade head`, followed by `python -m src.cli docs-sync`, which printed "23 created, 0 updated, 0 unchanged, 0 archived (bundle 7b338df9a83e)". On that DB, 5 sections of `tracker/architecture` mention `docs_sync`, and the anchors `14-docs-sync` and `15-reading-searching-and-linking-docs` exist.

Vitest for GitHubPage and GitHubStatus passed (48), and the build and lint were clean.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2305 passed**, 3 deselected (the load tests).
- `npm --prefix ui test`: **1267 passed** (91 files; baseline 1266 + 1 new Docs sync test). `npm --prefix ui run lint` printed no errors, and `npm --prefix ui run build` built.
- Ruff check and format pass on `api/src/core/errors.py`.
- Task 2 grep gate: CLAUDE.md contains `0014_`, `ADR 0019` and `29 tools`. CHANGELOG contains `Phase 5`, and REQUIREMENTS contains `ADR 0019`. No token-like value or assigned secret appears in the three docs. CLAUDE.md has no `Next revision is \`0013_` line, and `visible_clause` appears three times.
- Alembic head is still 0013. No route or schema changed, so no export or codegen was needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing documentation] `invalid_comment` was missing from the error-code contract docstring**
- **Found during:** Task 2 (building the CLAUDE.md code list)
- **Issue:** `api/src/core/errors.py` says it lists the codes in use. 05-11 added the 422 `invalid_comment` code without adding it there.
- **Fix:** added it to the 422 list. The change is a docstring only.
- **Files modified:** `api/src/core/errors.py`
- **Commit:** 27e00a8

**2. [Rule 1 - Stale comment] JobsCard docstring named only three jobs**
- **Found during:** Task 1
- **Fix:** the docstring now mentions the docs sync and notes that a job shows only when the server lists it. The change is a comment only.
- **Files modified:** `ui/src/widgets/GitHubStatus/JobsCard.tsx`
- **Commit:** 75b0b75

Neither file is in the plan's `files_modified`. Both changes are comment or docstring text only.

## Known Stubs

None.

## Threat Flags

None. These are docs, one copy row and one test. No new endpoint, auth path or schema. T-05-62 was checked by the secret grep.

## Handoffs

- **Orchestrator (deploy):**
  - Add "deployed as release …" to the 0.11.0 heading after the deploy, as in earlier entries.
  - The first worker tick after the deploy publishes this ARCHITECTURE.md as `tracker/architecture`. The `/github` page then shows a Docs sync row with a 12-hex period.
  - The D-20 seed pages (`project/tz`, `project/stream-3…`, `lead/teamlead-memo`) are still orchestrator work.
- **Phase verification:** tick DOCS-01..04 in REQUIREMENTS.md. They were left unticked as instructed.
- **`invalid_comment` copy:** `features/DocComments` shows its fixed "Couldn't save the comment. Try again." for every save error and never reads `getErrorCode`. An exact message for this code needs a change in DocComments (map the code to "A comment is 1 to 100,000 characters."), not just a map entry.
- **`docAnchor.cases.json`:** the fixture case for `docs/ARCHITECTURE.md` is static by design (05-03, as with 05-12's MCP-SETUP edit). The new headings live only in the live file, and the live-file checks pass. Regenerate the case if the fixture should cover flows 14-15.
- **`.claude/CLAUDE.md`** is still GSD-generated and stale. It was not edited.

## Self-Check: PASSED

- FOUND: docs/ARCHITECTURE.md, CLAUDE.md, CHANGELOG.md, .planning/REQUIREMENTS.md, ui/src/widgets/GitHubStatus/jobCopy.ts, ui/src/pages/GitHubPage/GitHubPage.test.tsx
- FOUND: 75b0b75, 27e00a8 (ancestors of HEAD)
