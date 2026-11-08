---
phase: 05-team-docs-and-architecture-space
plan: 01
subsystem: api
tags: [docs, sqlite, fts5, alembic, markdown-it-py, fastapi, append-only, visibility]

requires:
  - phase: 04-github-automation-and-background-worker
    provides: migration head 0012, conftest FTS + append-only trigger mirrors, AppError codes, authz (Actor, SYSTEM, is_lead)
provides:
  - "Migration 0013: doc_pages (visibility CHECKs), append-only doc_page_versions, doc_sections + doc_sections_fts (external content, ai/ad/au triggers), doc_comments"
  - "Models DocPage, DocPageVersion, DocSection, DocComment"
  - "core/doc_outline.py: slug/Slugger, strip_front_matter, outline, sections, section_span, PATH_RE/is_valid_path, FIXED_BUNDLE/ADR_GLOB/repo_relpath/read_bundle, AdrMeta/adr_meta, repo_position, rewrite_links, OUTLINE_VERSION"
  - "docs_service: visible_clause (the one D-19 filter), SyncResult, sync_repo_docs, get_page/PageView, list_tree, check_path"
  - "GET /api/v1/docs/tree (list_doc_tree) and GET /api/v1/docs/pages/by-path/{path} (get_doc_page)"
  - "Error code 422 invalid_doc_path"
affects: [05-02, 05-03, 05-04, 05-05, 05-07, 05-12, 05-13, docs-sync, docs-search, mcp-docs]

actuals:
  tokens: 20300   # chars/4 over the added lines of the code diff incl. api/openapi.json (RED evidence artifacts excluded, ~9300 more)
  tasks: 2
  commits: 3
plan_head_before: d97b53768f157f33f5ed1d414bc58c6718e60809
plan_head_after: 59736675ae10dde32b2f3cb4a8128801b5e9cfb9

tech-stack:
  added: ["markdown-it-py==4.2.0 (direct pin; already locked through typer -> rich, same sdist sha256)"]
  patterns:
    - "One visibility filter: every docs read puts docs_service.visible_clause(actor) in its WHERE; hidden == missing (404 not_found)"
    - "Derived sections: _rebuild_sections deletes and re-inserts a page's doc_sections on every sync/save; FTS follows by triggers"
    - "Repo links rewritten at read time (rewrite_links), never stored in versions"
    - "ADR front matter: flat key: value splitter, number from the filename, unknown status raises before any write"

key-files:
  created:
    - api/alembic/versions/0013_docs.py
    - api/src/models/doc.py
    - api/src/core/doc_outline.py
    - api/src/services/docs_service.py
    - api/src/schemas/doc.py
    - api/src/api/v1/docs.py
    - api/src/tests/test_docs_read.py
    - .planning/phases/05-team-docs-and-architecture-space/05-01-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-01-red-junit.xml
  modified:
    - api/pyproject.toml
    - api/uv.lock
    - api/src/models/__init__.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/__init__.py
    - api/src/core/errors.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/openapi.json

key-decisions:
  - "0013 on-disk shape (one-way door, decided by D-04): doc_pages + append-only doc_page_versions (with superseded_by_path and visibility as versioned fields), derived doc_sections + doc_sections_fts, doc_comments; FKs without ON DELETE; no batch mode"
  - "A 'superseded by NNNN' that names no bundled ADR keeps status superseded with superseded_by_path NULL (no sync failure); an unknown status or a missing title fails the whole sync before any write"
  - "superseded_by and supersedes go through visible_clause too, so a lead-only page can never leak through a supersede link"
  - "rewrite_links leaves absolute (/…) targets, any URL scheme, images and #fragments unchanged; it masks fenced/indented/HTML blocks and code spans, and only rewrites targets markdown-it reports as link tokens or reference definitions"
  - "doc_pages.revision bumps only when the sync appends a new version of an existing page (creation starts at 1)"

patterns-established:
  - "Docs read path: router -> docs_service.get_page/list_tree -> visible_clause in WHERE -> doc_outline for sections and links"
  - "Tests compute expected pages and headings from the files on disk (same glob, same parser), never hardcoded counts"

requirements-completed: [DOCS-01]

coverage:
  - id: D1
    description: "Migration 0013 creates the docs schema (append-only versions, FTS index with triggers, visibility CHECKs), upgrades from a seeded 0012 DB keeping rows and triggers, downgrades to 0012 dropping only the docs schema; alembic check clean, one head"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0013_upgrade_from_0012_creates_the_docs_schema"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0013_downgrade_drops_only_the_docs_schema"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
    human_judgment: false
  - id: D2
    description: "After a repo sync, any member reads tracker/architecture over REST with its h1-h4 outline (GitHub anchors such as data-model, deviations), version 1, author null; fenced '#' lines are never sections; a second sync writes no version"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_member_reads_the_architecture_page"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_fenced_hash_lines_are_not_sections"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_second_sync_writes_no_version_and_rebuilds_sections"
        status: pass
    human_judgment: false
  - id: D3
    description: "GET /docs/tree lists every repo doc at its fixed path (one page per ADR file, never the README); unknown path 404 not_found, malformed path 422 invalid_doc_path, no token 401"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_tree_lists_every_repo_doc_at_its_fixed_path"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_unknown_path_is_404_and_malformed_path_is_422"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_docs_routes_need_a_token"
        status: pass
    human_judgment: false
  - id: D4
    description: "D-19: a lead-only team page is in the lead's tree and readable by the lead, absent from a member's tree, and a member's read is the same 404 body as a missing path; a repo page can never be lead-only"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_lead_page_is_hidden_from_members"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_a_repo_page_can_never_be_lead_only"
        status: pass
    human_judgment: false
  - id: D5
    description: "ADR pages carry kind adr, the front-matter title and status; 0006 superseded by 0016 is linked both ways; adr_meta keeps 0016 a string and refuses a bogus status"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_adr_0006_is_superseded_by_0016_both_ways"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_every_adr_title_is_its_front_matter_title"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_adr_front_matter_is_never_a_section"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_docs_read.py#test_adr_meta_parses_status_number_and_refuses_a_bogus_status"
        status: pass
    human_judgment: false
  - id: D6
    description: "Links between repo docs are rewritten on read (/docs, /docs/tracker/adr/…, GitHub blob URLs, escapes to text, titles and reference definitions kept, code untouched); stored versions keep the raw source"
    requirement: DOCS-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_architecture_links_are_rewritten_on_read_not_in_history"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_docs_read.py#test_adr_links_point_at_doc_pages"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_docs_read.py#test_rewrite_links_leaves_code_and_external_links_alone"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_docs_read.py#test_rewrite_links_maps_bundled_files_readme_and_fragments"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_docs_read.py#test_rewrite_links_sends_other_repo_files_to_github_and_drops_escapes"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_docs_read.py#test_rewrite_links_keeps_titles_and_rewrites_reference_definitions"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-11-08
status: complete
---

# Phase 5 Plan 01: Docs schema, outline module, repo sync and REST reads Summary

**Migration 0013 with the full docs schema (append-only versions, FTS5 section index, lead-only visibility), a pure markdown-it-py outline module with GitHub-identical anchors, an idempotent repo sync and the `/docs/tree` and `/docs/pages/by-path/{path}` reads, including ADR status, supersede links both ways and read-time link rewriting.**

## Performance

- **Duration:** about 20 min
- **Started:** 2026-11-08T13:38:51Z
- **Completed:** 2026-11-08T13:59Z
- **Tasks:** 2 (Task 1 tracer, Task 2 TDD)
- **Files modified:** 18 (7 new code/test files, 9 modified, 2 RED evidence artifacts)

## Accomplishments

- Migration 0013 creates `doc_pages` (CHECKs `ck_doc_pages_source/kind/status/visibility/repo_visibility`), `doc_page_versions` (append-only by `doc_page_versions_no_update/no_delete`), `doc_sections` with the external-content `doc_sections_fts` and `doc_sections_ai/ad/au` triggers, and `doc_comments`. New tables only, no batch mode, `alembic check` clean, one head. `conftest.py` mirrors the FTS table and every trigger, and `_truncate` clears the docs tables.
- `core/doc_outline.py` is the one outline algorithm. It provides the github-slugger port (Unicode categories, duplicate loop), a flat front-matter splitter, a fence-safe heading walk over h1-h6, h1-h4 sections plus a level-0 "top" row with C0 controls stripped, `section_span`, path rules, the fixed bundle plus the ADR glob, `read_bundle` (which never follows a symlink out of the root), `adr_meta`, `repo_position` and `rewrite_links`.
- `docs_service.sync_repo_docs` upserts every bundled file by its fixed path. It appends a version only when title, body, status or superseded_by changed, always rebuilds the derived sections, and never touches team pages. It parses every ADR before the first write.
- `visible_clause(actor)` is the single D-19 filter. The tree, the page read and both supersede-link queries use it, so a lead page and a missing page return the same 404 body to a member.
- REST: `GET /api/v1/docs/tree` and `GET /api/v1/docs/pages/by-path/{path}`, both behind `get_current_user`. Malformed paths return 422 `invalid_doc_path`. `api/openapi.json` is exported, and the generated UI client is unchanged (the `docs` tag joins the codegen filter in 05-04).

## Task Commits

1. **Task 1 (tracer): docs schema, outline, sync and the read routes:** `cea5f44` (feat)
2. **Task 2 RED: failing tests for ADR status, supersede links, link rewriting, 0013 up/down:** `1b5368d` (test)
3. **Task 2 GREEN: ADR status and supersede links, repo links rewritten on read:** `5973667` (feat)

REFACTOR was not needed. Plan metadata is in the docs commit that follows this SUMMARY.

## TDD Gate Compliance (Task 2)

- **RED:** `cd api && .venv/bin/python -m pytest src/tests/test_docs_read.py -q -p no:cacheprovider --junitxml=…/05-01-red-junit.xml` exited 1 with 9 failed and 10 passed. The target was `test_adr_0006_is_superseded_by_0016_both_ways`, which failed with `AssertionError: assert None == 'superseded'`. Classifier `gsd-tools check tdd-red-evidence`: **RED_EVIDENCE_OK** (`target_test_failed`, format junit). Evidence: `05-01-red-evidence.json`, `05-01-red-junit.xml`.
- **Semantic assessment:** valid RED. The target ran and failed on its first planned assertion, not on setup or import. The other new behaviour tests also failed on missing behaviour: assertion failures where bodies were not yet rewritten, and AttributeError where `adr_meta`, `repo_position` and `rewrite_links` did not exist yet. `test_adr_front_matter_is_never_a_section` and the two 0013 migration tests passed at RED, as expected, because Task 1 already stripped front matter and shipped the migration.
- **GREEN:** the same files gave 42 passed (`test_docs_read.py` + `test_migrations.py`). The full suite gave 2035 passed.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2035 passed**, 3 deselected (baseline 2002; +12 docs read tests, +2 migration tests, plus the new routes picked up automatically by the route-matrix tests).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- On an empty DB, `alembic upgrade head`, `alembic check` and `heads` gave "No new upgrade operations detected." and exactly 1 head (0013).
- `uv lock --locked` passed, and the markdown-it-py sdist sha256 `04a21681…8d49` is still in `uv.lock` (the lock diff only adds the direct dependency lines).
- Contract: `api/openapi.json` exported, `npm --prefix ui run codegen` run, and `git diff --exit-code -- ui/src/shared/api/generated` is clean.
- UI: not touched (no UI files changed and the generated client is unchanged), so the UI suite, lint and build were not re-run. The baseline stays ui 937 passed.
- MCP: unchanged, 25 tools.

## Decisions Made

- **Reversibility (one-way door, recorded with no checkpoint):** the 0013 on-disk shape follows D-04, plus `superseded_by_path` and `visibility` on versions (both listed as flagged assumptions in the plan). Once production team pages exist, reshaping it needs a data migration.
- If "superseded by NNNN" names an ADR that is not in the bundle, the page keeps status `superseded` with `superseded_by_path` NULL. An unknown status or a missing title still fails the whole sync before any write.
- Supersede links are filtered by `visible_clause` too.
- `rewrite_links` leaves absolute `/…` targets, all URL schemes, images and fragment-only links unchanged.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing downgrade tests compared trigger sets that now include the docs triggers**
- **Found during:** Task 1 (first `test_migrations.py` run after HEAD became 0013)
- **Issue:** `test_0009_downgrade…`, `test_0010_downgrade…` and `test_0012_downgrade…` downgrade from head and assert the trigger set equals the pre-downgrade set minus the 0011 triggers. Downgrading past 0013 also drops the five docs triggers.
- **Fix:** I moved the `DOCS_TRIGGERS` constant from Task 2 into Task 1 and subtracted it in those three assertions.
- **Files modified:** `api/src/tests/test_migrations.py`
- **Verification:** `test_migrations.py` 21/21, then 23/23 with the Task 2 tests.
- **Committed in:** `cea5f44`

**2. [Rule 2 - Missing critical] Documented the new `invalid_doc_path` code in the `core/errors.py` code catalog**
- **Found during:** Task 1
- **Issue:** the errors module docstring is the contract list of codes. The plan adds a new 422 code without listing `errors.py` in its file list.
- **Fix:** I added one line to the 422 list in the docstring. There is no code change.
- **Files modified:** `api/src/core/errors.py`
- **Committed in:** `cea5f44`

**3. [Rule 1 - Bug] Reference definitions with non-ASCII targets would not have matched**
- **Found during:** Task 2 GREEN
- **Issue:** markdown-it stores reference hrefs percent-encoded, so comparing them to the raw source target would skip Cyrillic or space-containing definitions.
- **Fix:** both sides are compared through `MarkdownIt.normalizeLink`, the same way the inline links are matched.
- **Files modified:** `api/src/core/doc_outline.py`
- **Committed in:** `5973667`

---

**Total deviations:** 3 auto-fixed (1 blocking, 1 missing documentation, 1 bug). **Impact:** no scope creep. The test-constant move only changed when it happened.

## Issues Encountered

- While running the RED classifier I mistakenly ran `source` on the markdown resolver reference. A bare `bash` inside the resulting backtick substitution waited on stdin until I killed it. It had no side effects (the file only defines shell functions). I then ran the classifier directly with `node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence`.

## Known Stubs

- `SyncResult.archived` is always 0 in this plan, and a repo page whose file vanished is not archived yet. This is intentional: 05-02 adds archive/unarchive and the fail-closed bundle checks. No user-facing data is stubbed.

## Threat Flags

None. The new surface (two authenticated GET routes, the bundle reader and the link rewriter) is what the plan's threat register covers (T-05-01..07, T-05-SC), and every mitigation is in place:
- the bundle reader skips paths whose resolved location is outside the root (with a symlink test);
- the append-only triggers are covered by migration tests;
- both routes use `get_current_user`;
- the rewriter emits only `/docs/…` or the fixed blob base;
- the front matter is read by a flat parser, with no yaml import;
- `PATH_RE` is checked before any query;
- `visible_clause` is applied, with the 404 bodies compared in a test;
- the lock is verified.

## Handoffs

- **05-02 (sync job, CLI, bundle):** `sync_repo_docs(db, *, root, source_ref)` already parses every file, including `adr_meta`, before the first write. Put the fail-closed checks (missing fixed file, empty ADR set) at the top, before `contents = [...]`. Archiving belongs to the existing loop: select `DocPage.source == "repo"` rows whose path is not in the bundle. `source_ref` is truncated to 64 characters. `OUTLINE_VERSION = 1` is in `core/doc_outline.py`.
- **05-03 (UI anchors):** the Python slugger is `doc_outline.slug` / `Slugger`. Headings are taken as text plus `code_inline`, with soft and hard breaks as `\n`, and image alt and raw HTML excluded. The `../research_notes/…` link in `backend-and-infra.md` currently rewrites to a GitHub blob URL (`docs/research_notes/backend_stack_inventory.md`), which will 404. 05-03 removes that link (gate decision A5).
- **05-04 (UI client):** the operation ids are `list_doc_tree` and `get_doc_page`, under the `docs` tag. Add the tag to the codegen filter.
- **05-05 (search):** the `doc_sections` rows include a level-0 row (anchor `""`, heading = page title) whenever there is text before the first heading or the page has no h1. All ADRs have one. C0 controls are already stripped, so `char(2)`/`char(3)` snippet delimiters are safe.
- **05-07 (team writes):** `check_path` raises `invalid_doc_path`. Reserved roots are `doc_outline.REPO_ROOTS`. `_rebuild_sections(db, page, body_md)` rebuilds the derived rows after a save. Bump `revision` on every page write.
- **05-12 (MCP):** use `rewrite_links(relpath, body, base=settings.PUBLIC_UI_URL)` and `section_span(body, anchor)`. `repo_relpath(path)` gives the source file of a repo page.
- **Every later read path** must put `docs_service.visible_clause(actor)` in its WHERE.

## User Setup Required

None. No external service configuration is required.

## Next Phase Readiness

Ready for 05-02 (worker `docs_sync` job, CLI `docs-sync`, `DOCS_SOURCE_DIR`, image bundle). No blockers.

## Self-Check: PASSED

All 7 created code/test files exist; commits cea5f44, 1b5368d and 5973667 are ancestors of HEAD; every acceptance-criteria grep of both tasks passes; DOCS-01 stays open in REQUIREMENTS.md because later Phase 5 plans also declare it (requirements.ready-ids: 0/1 ready).

---
*Phase: 05-team-docs-and-architecture-space*
*Completed: 2026-11-08*
