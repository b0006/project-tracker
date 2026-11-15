---
phase: 11-db-schema-view
verified: 2026-11-14T18:40:00Z
status: passed
score: 4/6 must-haves verified (2 await the lead's browser UAT; none failed)
covered_files:
  - ".env.example"
  - ".planning/phases/11-db-schema-view/11-01-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-01-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-02-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-02-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-03-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-03-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-04-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-04-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-05-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-05-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-06-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-06-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-07-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-07-SUMMARY.md"
  - ".planning/phases/11-db-schema-view/11-08-PLAN.md"
  - ".planning/phases/11-db-schema-view/11-08-SUMMARY.md"
  - "CHANGELOG.md"
  - "CLAUDE.md"
  - "_docs/MCP-SETUP.md"
  - "_docs/MIGRATIONS.md"
  - "api/alembic/versions/0023_db_schema.py"
  - "api/openapi.json"
  - "api/src/api/v1/github.py"
  - "api/src/cli.py"
  - "api/src/core/config.py"
  - "api/src/core/doc_outline.py"
  - "api/src/core/errors.py"
  - "api/src/core/prisma_schema.py"
  - "api/src/core/schema_doc.py"
  - "api/src/integrations/github_client.py"
  - "api/src/mcp_server/tools/docs.py"
  - "api/src/models/__init__.py"
  - "api/src/models/db_schema.py"
  - "api/src/models/doc.py"
  - "api/src/schemas/__init__.py"
  - "api/src/schemas/github.py"
  - "api/src/services/db_schema_service.py"
  - "api/src/services/docs_service.py"
  - "api/src/services/github_parser.py"
  - "api/src/services/github_service.py"
  - "api/src/tests/conftest.py"
  - "api/src/tests/db_schema_helpers.py"
  - "api/src/tests/fixtures/prisma/empty.prisma"
  - "api/src/tests/fixtures/prisma/planktonic_sample.entities.mmd"
  - "api/src/tests/fixtures/prisma/planktonic_sample.expected.md"
  - "api/src/tests/fixtures/prisma/planktonic_sample.prisma"
  - "api/src/tests/test_authz_matrix.py"
  - "api/src/tests/test_cli.py"
  - "api/src/tests/test_db_schema_refresh.py"
  - "api/src/tests/test_docs_generated.py"
  - "api/src/tests/test_docs_sync.py"
  - "api/src/tests/test_docs_visibility.py"
  - "api/src/tests/test_github_client.py"
  - "api/src/tests/test_github_parser.py"
  - "api/src/tests/test_github_status.py"
  - "api/src/tests/test_layering.py"
  - "api/src/tests/test_mcp_docs.py"
  - "api/src/tests/test_meeting_notify.py"
  - "api/src/tests/test_migrations.py"
  - "api/src/tests/test_prisma_schema.py"
  - "api/src/tests/test_schema_doc.py"
  - "api/src/worker/jobs.py"
  - "api/src/worker/runners.py"
  - "api/src/worker/scheduler.py"
  - "deploy/README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0029-db-schema-view.md"
  - "docs/adr/README.md"
  - "ui/package-lock.json"
  - "ui/package.json"
  - "ui/src/app/providers/router/AppRouter.test.tsx"
  - "ui/src/entities/Doc/index.ts"
  - "ui/src/entities/Doc/lib/buildTree.test.ts"
  - "ui/src/entities/Doc/lib/buildTree.ts"
  - "ui/src/entities/Doc/ui/DocTags.tsx"
  - "ui/src/entities/GitHub/api/cacheTags.ts"
  - "ui/src/entities/GitHub/index.ts"
  - "ui/src/features/DocHistory/DocHistory.test.tsx"
  - "ui/src/features/DocHistory/DocHistoryDrawer.tsx"
  - "ui/src/features/DocHistory/VersionBanner.tsx"
  - "ui/src/features/EditDoc/EditDoc.test.tsx"
  - "ui/src/features/EditDoc/docForm.ts"
  - "ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx"
  - "ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx"
  - "ui/src/features/ResyncGitHub/index.ts"
  - "ui/src/pages/GitHubPage/GitHubPage.test.tsx"
  - "ui/src/shared/api/generated/trackerApi.ts"
  - "ui/src/shared/api/getErrorCode.test.ts"
  - "ui/src/shared/api/getErrorCode.ts"
  - "ui/src/shared/lib/docAnchor.cases.json"
  - "ui/src/shared/lib/docAnchor.test.ts"
  - "ui/src/shared/lib/docAnchor.ts"
  - "ui/src/shared/ui/Markdown/Markdown.css"
  - "ui/src/shared/ui/Markdown/Markdown.tsx"
  - "ui/src/shared/ui/Markdown/MermaidBlock.test.tsx"
  - "ui/src/shared/ui/Markdown/MermaidBlock.tsx"
  - "ui/src/shared/ui/Markdown/mermaid.contract.test.ts"
  - "ui/src/shared/ui/Markdown/mermaidLoader.test.ts"
  - "ui/src/shared/ui/Markdown/mermaidLoader.ts"
  - "ui/src/widgets/DocView/DocView.test.tsx"
  - "ui/src/widgets/DocView/DocView.tsx"
  - "ui/src/widgets/GitHubStatus/StatusCard.tsx"
  - "ui/src/widgets/GitHubStatus/jobCopy.ts"
covered_digest: "v4:sha256:050999e23d1535b11a3b5dbe34d67e5f7f9b740cef07c0f4e091f3bb554b2dcd"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Check 1: open /docs/generated/db-schema (loaded with db-schema-refresh --file) as a member and as the lead, at 320 px and desktop, in light and dark mode"
    expected: "The header names the source; the ER diagram draws legibly in both themes and scrolls sideways only inside its box; the page never scrolls sideways; the Generated tag shows; the lead sees History but no Edit or More; a member can comment; Show source reveals the mermaid text"
    why_human: "Real mermaid SVG rendering, theme contrast and narrow layout need a browser (jsdom tests mock mermaid.render)"
  - test: "Check 2: as the lead, create the team page product/db-schema with a short self-written erDiagram (Cyrillic labels, a self relation, a many-to-many), comment on it with a flowchart fence, and put a mermaid fence in a ticket description and a ticket comment"
    expected: "All four diagrams draw; the editor preview re-renders calmly; comments and versions on the team page work as before (DBV-05)"
    why_human: "The draft review is the lead's own page (out of code scope by D-03); preview feel is visual"
  - test: "Check 3: the fallbacks and XSS probes in ticket comments (unclosed brace, a >50,000-character fence, %%{init securityLevel loose}%%, an <img onerror> label, a click line), DevTools Console and Network open"
    expected: "Broken: code + 'Diagram could not be rendered.'; big: 'This diagram is too large to draw.' with no mermaid load; no alert, no injected element, no CSP violation; mermaid chunks only on pages with a fence; no request with elk in its name"
    why_human: "DOMPurify and CSP behaviour are only observable in a real browser"
  - test: "Check 4: /github as the lead at 320 px and desktop with a local worker; read the DB schema line, press Resync schema twice quickly (and the DB_SCHEMA_REPO-empty variant)"
    expected: "One press queues a check (checking for changes…, button disabled), the second does nothing extra; the line then shows the outcome; Scheduled jobs lists DB schema page; everything wraps at 320 px; off state shows db_schema_off"
    why_human: "Worker timing and narrow layout are visual; the default-repo variant makes an anonymous GitHub read and needs the lead's yes"
  - test: "Check 5 (optional, only with the lead's explicit yes): run db-schema-refresh against the real planktonic repository on the local UAT database"
    expected: "Prints updated with planktonic's commit; the page shows 'No models yet in apps/api/prisma/schema.prisma at <sha>'; a second run prints unchanged"
    why_human: "A real network call to GitHub needs the lead's consent"
  - test: "Check 6: from an AI client on the local MCP endpoint, get_doc generated/db-schema, list_docs, and save_doc on that path"
    expected: "get_doc returns source generated, author Generator, body in untrusted markers; list_docs lists it; save_doc answers (code: doc_read_only)"
    why_human: "The team's real MCP clients format results their own way (the server side is covered by test_mcp_docs)"
---

# Phase 11: DB Schema View Verification Report

**Phase Goal:** As a teammate reviewing the product's database, I want ` ```mermaid ` diagrams to render in the tracker's Docs and a read-only page generated from planktonic's real `schema.prisma` (an ER diagram plus a table per model), so that the team discusses one always-current picture of the schema in the tracker instead of a pasted draft.
**Verified:** 2026-11-14 (branch `feat/db-schema-view`, HEAD 495f5351, phase diff base fc16422b)
**Status:** human_needed
**Re-verification:** No. This is the initial verification.

## Goal Achievement

The code delivers the goal: a mermaid fence renders through one lazy, strict, bundled path; the parser and generator produce a deterministic page; the worker keeps `generated/db-schema` current through push, nightly and Resync, with no network inside a transaction; and the page is read-only on every write surface but readable everywhere. Nothing failed. Two must-haves stay open only because they need the lead's browser UAT, which the lead chose to run later.

### Observable Truths

| # | Truth (roadmap SC / requirement) | Status | Evidence |
|---|---|---|---|
| 1 | SC1 / DBV-01: a mermaid fence on any Docs page renders as a diagram in light and dark, from a lazily loaded bundled chunk (no CDN, CSP unchanged, no `unsafe-eval`), `securityLevel: 'strict'`, no HTML labels; a parse failure falls back to the code block; at 320 px it scrolls in its own box | ✓ VERIFIED (code + tests; the visual pass is human checks 1 and 3) | `ui/src/shared/ui/Markdown/Markdown.tsx:240-273`: `mermaidSource` sends any `language-mermaid` fence (any case) in every mode to `MermaidBlock`. `mermaidLoader.ts:102`: the only runtime import is `import('mermaid')`. `mermaidLoader.ts:40-58` sets strict, `htmlLabels:false`, `suppressErrorRendering`, `maxTextSize 50000`, dagre/classic, a 12-key `secure` list and `theme dark/default`. `MermaidBlock.tsx`: debounced render, `MermaidLoadError` → load copy, other errors → render copy, over 50,000 → size copy (never handed to mermaid), `flowchart-elk` refused, the box has `role=img` + `overflow-x:auto` (and `Markdown.css:34-44`). `ui/package.json` has `"mermaid": "12.2.0"` (exact; lock 12.2.0). `git diff 2db39f3c HEAD -- ui/nginx.conf` is empty. `ui/dist` (built 18:15) has 77 chunks, mermaid in its own (`mermaid.core-*`, `erDiagram-*`, `dagre-*`), and no `eval(` or `new Function(` in any of them. Tests (passed here): `MermaidBlock.test.tsx` (tracer, strict init, dark→light re-render, fallbacks, markup-as-text, the cap, the ELK refusal, scroll box, ticket mode, debounce, stale result) and `mermaid.contract.test.ts` (the real 12.2.0 parser accepts a Cyrillic draft-style ER diagram and the generator goldens; a directive cannot loosen dagre/classic) |
| 2 | SC2 / DBV-02: a pure Prisma parser (models, fields with type/optional/list/attributes, enums, relations) and a deterministic Markdown generator (an `erDiagram` plus one table per model and enum), with an empty state for no models | ✓ VERIFIED | `api/src/core/prisma_schema.py` (651 lines, stdlib only: `re`, `dataclasses`, `typing`), `api/src/core/schema_doc.py` (461 lines, imports only `doc_outline.Slugger` and `prisma_schema`; `render` at :397, the empty state at :409-413 "No models yet in `<path>` at `<sha>`.", the 45k/50k diagram fallback at :387-394). Fixtures under `api/src/tests/fixtures/prisma/`. 133 tests in `test_prisma_schema.py` + `test_schema_doc.py`, including `test_render_equals_the_golden_page`, `test_render_is_deterministic`, `test_the_empty_schema_says_no_models_yet`, `test_parse_never_raises`, `test_parse_survives_the_fixture_cut_anywhere`, `test_fixture_models_enums_and_provider_in_file_order`. `db-schema-preview --file` ran in the smoke and printed an `erDiagram` |
| 3 | SC3 / DBV-03: the worker refreshes on a push touching the schema path on the default branch, nightly, and on a lead Resync; GitHub contents API with no session open; an unchanged schema writes nothing; a failure keeps the last good page and the lead can see it | ✓ VERIFIED (behavior covered by named passing tests) | `worker/scheduler.py:284-310,352-358`: the JOBS entry `db_schema_refresh` (network, `needs="db_schema_enabled"`) with periods `n:<date>` from 03:00 and `r:<request_seq>` while pending. `worker/runners.py` `refresh_db_schema`: `begin_check` + commit, then the session closes before `latest_commit_for_path` / `get_file`, with parse and render outside any session, then one short write; on failure `record_error` writes the code only and never touches the page. `github_service.py:211-212`: `process_delivery` calls `db_schema_service.note_push` for every push (`inbox_row` keeps in-org push payloads). `api/v1/github.py:194-205`: `POST /github/schema/resync` → `request_refresh` (`require_lead` first, 409 `db_schema_off`, 429 floor, no GitHub call). `CheckPlan.unchanged` skips the fetch. Tests (passed here): `test_tracer_nightly_job_writes_the_generated_page`, `test_no_session_is_open_while_github_is_called`, `test_an_unchanged_schema_writes_nothing_but_the_check_time`, `test_a_failure_keeps_the_last_good_page_and_records_the_code`, `test_a_signed_push_drained_by_the_inbox_refreshes_the_page`, `test_a_push_to_the_default_branch_touching_the_schema_asks_once`, `test_a_burst_of_pushes_gives_one_request_and_one_run`, `test_other_pushes_do_not_ask`, `test_the_floor_is_a_429_over_rest_and_changes_nothing`, `test_a_member_or_sub_lead_gets_403_over_rest`, `test_the_token_travels_only_in_the_header_and_never_reaches_a_log`. The lead sees failures on the `/github` line: `StatusCard.tsx:175-205` (`DbSchemaLine`, "the last check failed (…). The page keeps its last good version.") |
| 4 | SC4 / DBV-04: the generated page is read-only (writes refused like repo pages), team-visible, searchable, commentable, readable through MCP `get_doc` / `list_docs`, shows its source commit and time; no new MCP tool (cap 37) | ✓ VERIFIED | `docs_service.py:858-864` `_check_writable` raises 409 `doc_read_only` with `GENERATED_READ_ONLY_DETAIL` and is called by `save_page` (:930), `preview_save` (:1037, which `confirm_save` runs) and `_set_archived` (:1141, archive and unarchive). `write_generated_page` (:383) is the only writer (refuses paths outside `generated/`, never overwrites team or repo pages). Migration `0023_db_schema.py` widens `ck_doc_pages_source` and keeps the visibility CHECK, so a generated page is team-only. Generated header line: "Generated from … at commit […], <time> UTC" (golden); UI meta "Generated from the schema {time}" (`DocView.tsx:272-330`). MCP: `tools/docs.py:37-42` labels the author `Generator`; 37 tool decorators; `test_mcp.py:356` `assert len(names) == 37`. Tests (passed here): `test_tracer_generated_page_is_read_only_on_rest`, `test_archive_and_unarchive_refuse_the_generated_page`, `test_member_reads_searches_and_comments_on_the_generated_page`, `test_no_team_page_under_the_generated_root`, `test_generated_page_is_team_visible_and_read_only_everywhere` (D-19 sweep), `test_list_and_get_doc_show_the_generated_page`, `test_save_doc_refuses_the_generated_page_and_root`, `test_db_schema_migration_rebuilds_doc_pages_and_keeps_every_row`, `test_db_schema_migration_downgrade_parks_the_generated_page`; UI `DocView generated page (Phase 11)` (3 tests) and `offers nothing under the generated root (D-12)` |
| 5 | SC5 / DBV-06: ADR, ARCHITECTURE (flow, rule), CLAUDE.md, deploy/README, CHANGELOG updated; OpenAPI + codegen committed; full suites green; UAT at 320 px | ? UNCERTAIN: the docs, contract and suites parts are verified; **the 320 px UAT is pending (human checks 1-4)** | `docs/adr/0029-db-schema-view.md` (status accepted) and its index row in `docs/adr/README.md:37`. `docs/ARCHITECTURE.md:366` "### 32. DB schema page…" and `:452` rule 37. `CLAUDE.md` on disk says "Migrations `0001..0023` exist", "Next revision is `0024_<slug>`" and has the generated-page invariant. `deploy/README.md:287` "### DB schema page". `CHANGELOG.md:3` Phase 11 entry. `.env.example:115-119` lists the three keys, commented. `_docs/MCP-SETUP.md` and `_docs/MIGRATIONS.md` mention it. OpenAPI: re-exported to a scratch file, `diff -q` against `api/openapi.json` shows no drift (2 `schema/resync` refs). The generated client has `useResyncDbSchemaMutation` and `DbSchemaStatus`. Suites: see "Full-suite results" |
| 6 | DBV-05: the draft review lives as the lead-pasted team page `product/db-schema`; its mermaid renders; comments work as on any team page | ? UNCERTAIN: the capability is verified; **the lead's own page and its live render are pending (human check 2)** | Pasting the page is the lead's job by D-03, so it is out of code scope. Capability: any team page goes through the same `MdPre` → `MermaidBlock` path; `mermaid.contract.test.ts` "parses a draft-style erDiagram with Cyrillic labels, a self and a many-to-many relation" passed with the real 12.2.0 parser; team-page comments are unchanged (DocView comments tests passed) |

**Score:** 4/6 truths verified; 2 await human UAT. None failed, and no truth is behavior-unverified (0).

### Required Artifacts

`gsd-tools verify.artifacts` across 11-01..11-08: **32/32 passed** (exists + contains). Level 2 (substantive) was confirmed by reading the code: the parser is 651 lines, the generator 461, `db_schema_service` 339, the runner path about 120, and `MermaidBlock` and `mermaidLoader` have full state handling. None is a stub. Level 3 (wired): every artifact is imported and used (see the key links).

| Artifact | Status | Details |
|---|---|---|
| `ui/src/shared/ui/Markdown/{mermaidLoader.ts,MermaidBlock.tsx,Markdown.tsx}` | ✓ VERIFIED | wired through `MdPre` in every Markdown mode |
| `ui/package.json` `"mermaid": "12.2.0"` | ✓ VERIFIED | exact pin; lock entry 12.2.0 |
| `api/src/core/prisma_schema.py`, `schema_doc.py`, fixtures + goldens, `cli.py db-schema-preview` | ✓ VERIFIED | the smoke ran the CLI |
| `api/alembic/versions/0023_db_schema.py`, `models/db_schema.py`, `docs_service.write_generated_page`, `test_docs_generated.py` | ✓ VERIFIED | batch rebuild of `doc_pages` only, with a data-preserving downgrade |
| `db_schema_service.py`, `github_client.py` (`public`), `runners.refresh_db_schema`, `scheduler` JOBS entry, `github_parser.push_touches`, `test_db_schema_refresh.py` | ✓ VERIFIED | |
| `DocTags.GeneratedTag`, `DocView` generated branch, `docAnchor.ts` RESERVED_ROOTS, `mermaid.contract.test.ts` | ✓ VERIFIED | |
| `api/v1/github.py` resync + status, `schemas/github.py DbSchemaStatus`, `ResyncSchemaButton.tsx`, `StatusCard.tsx` DB schema line | ✓ VERIFIED | |
| ADR 0029, `docAnchor.cases.json`, ARCHITECTURE `### 32.` | ✓ VERIFIED | |
| `11-uat-smoke.sh`, `11-uat-runbook.md` | ✓ VERIFIED | the smoke ran green here |

### Key Link Verification

`gsd-tools verify.key-links` across all plans: **23/23 verified**. Each link was also read by hand:

| From | To | Via | Status |
|---|---|---|---|
| `Markdown.tsx` | `MermaidBlock.tsx` | `mermaidSource(node)` → `<MermaidBlock source fallback={pre}/>` | WIRED |
| `MermaidBlock.tsx` | `mermaidLoader.ts` | `loadMermaid(dark)` → `mermaid.render(nextDiagramId(), source)` | WIRED |
| `mermaidLoader.ts` | mermaid npm | one dynamic `import('mermaid')`, memo cleared on failure | WIRED |
| `schema_doc.py` | `prisma_schema.py` / `doc_outline.Slugger` | `render(schema)`, `relation_args`, anchors | WIRED |
| `scheduler.JOBS['db_schema_refresh']` | `jobs.db_schema_refresh` → `runners.refresh_db_schema` | network job, claim committed first | WIRED |
| `runners` | `db_schema_service.begin_check / finish_check / record_error` | read, GitHub with no session, write | WIRED |
| `db_schema_service.finish_check` | `docs_service.write_generated_page` | the only writer | WIRED |
| `github_service.process_delivery` | `db_schema_service.note_push` | push events, same transaction | WIRED |
| `api/v1/github.py` | `db_schema_service.request_refresh` / `status_view` | `require_lead` first, commit | WIRED |
| `ResyncSchemaButton` | `POST /github/schema/resync` | generated `useResyncDbSchemaMutation` | WIRED |
| `StatusCard.DbSchemaLine` | `GithubStatusResponse.db_schema` | `status.db_schema` (:313) | WIRED |
| `tools/docs.py` | `docs_service` | `Generator` author label | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|---|---|---|---|---|
| `generated/db-schema` page body | Markdown | GitHub commits-by-path → contents (base64, capped at 512 KB) → `prisma_schema.parse` → `schema_doc.render` → `write_generated_page` | yes (tracer test with a fake transport; smoke via `--file` writes 1 page, source generated, team visibility, a body with `erDiagram` and `### User`; a second run writes no version) | ✓ FLOWING |
| `/github` DB schema line | `db_schema` block | `db_schema_state` row ← `finish_check` / `record_error` ← `status_view` | yes (`test_github_status.py`, StatusCard tests) | ✓ FLOWING |
| Rendered diagram | SVG | `mermaid.render` on the fence text | yes in code; the real browser render is human check 1 | ✓ FLOWING (visual pending) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Targeted backend tests (schema, generated docs, db_schema, migrations, docs visibility) | `.venv/bin/python -m pytest -q src/tests -k "schema or docs_generated or db_schema or migrations or docs_visibility"` | 445 passed, 6444 deselected, 59.7 s | ✓ PASS |
| Targeted UI tests | `npm --prefix ui test -- Mermaid mermaid StatusCard ResyncSchema DocView` | 5 files, 114 tests passed | ✓ PASS |
| Contract drift (OpenAPI) | `python -m src.export_openapi <scratch>/openapi.json && diff -q` with `api/openapi.json` | identical | ✓ PASS |
| CSP unchanged | `git diff 2db39f3c HEAD -- ui/nginx.conf` | empty | ✓ PASS |
| No dynamic code evaluation in the build | grep `eval(` / `new Function(` in `ui/dist/assets/*.js` | no match among 77 chunks | ✓ PASS |
| MCP cap | count of tool decorators in `api/src/mcp_server/tools/` | 37 | ✓ PASS |

### Probe Execution

| Probe | Command | Result | Status |
|---|---|---|---|
| `.planning/phases/11-db-schema-view/11-uat-smoke.sh` | `bash .planning/phases/11-db-schema-view/11-uat-smoke.sh` (temp DB, no network) | `db-schema-refresh: updated from planktonic_sample.prisma`, then `unchanged`; last line `uat smoke: ok`, exit 0 | PASS |

No `scripts/*/tests/probe-*.sh` exist for this phase.

### Full-suite results

These are the orchestrator's runs at ff09a9bd, after the review fixes. The verifier did not re-run the full suites.

- api: **6886 passed, 3 deselected, 0 failed** (10 min 33 s); ruff check + format clean (350 files)
- ui: **161 files / 3332 tests passed** (`--maxWorkers=4`); `tsc -b`, ESLint and `vite build` clean
- Since ff09a9bd only 495f5351 changed anything: one docs line in ARCHITECTURE. The doc bundle tests then passed (135).
- Code review: 11 of 11 findings fixed (`11-REVIEW-FIX.md`, `all_fixed`). Security audit: `secured`, 44/44 threats closed (`11-SECURITY.md`, audited at ff09a9bd).

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| DBV-01 | 11-01, 11-05 | ✓ SATISFIED (visual confirmation in checks 1 and 3) | Truth 1 |
| DBV-02 | 11-02, 11-05 | ✓ SATISFIED | Truth 2 |
| DBV-03 | 11-04, 11-06 | ✓ SATISFIED | Truth 3 |
| DBV-04 | 11-03, 11-05 | ✓ SATISFIED | Truth 4 |
| DBV-05 | 11-01, 11-08 | ? NEEDS HUMAN | Truth 6: capability verified; the lead pastes the page (D-03) and check 2 confirms it |
| DBV-06 | 11-06, 11-07, 11-08 | ? NEEDS HUMAN | Truth 5: docs, contract and suites verified; the 320 px UAT is pending |

No orphaned requirements: REQUIREMENTS.md maps exactly DBV-01..06 to Phase 11, and every one is claimed by a plan.

### Anti-Patterns Found

I scanned all 70 phase-modified `.py`/`.ts`/`.tsx`/`.css` source files. None has a `TBD`/`FIXME`/`XXX` debt marker or a placeholder or stub pattern. The `TODO` hits are ticket status values (`"TODO"`), not comments.

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| `ui/dist/assets/elk-*.js` | n/a | the ELK layout chunk is still emitted by the build | ℹ️ Info | It is never requested: `layout: 'dagre'` is pinned and in `secure`, and `flowchart-elk` is refused in `MermaidBlock`. Human check 3 confirms there is no `elk` request |
| `api/src/services/github_service.py:139-147` | n/a | push payloads are kept only for repos owned by `GITHUB_ORG` | ℹ️ Info | The default `DB_SCHEMA_REPO` (planktonic) is in the org, so pushes trigger a refresh. A repo outside the org would refresh only nightly and on Resync. deploy/README "DB schema page" already says the org hook delivers planktonic's pushes |
| `ui/package-lock.json` (mermaid 12.2.0) | n/a | the release age is not re-checked offline | ℹ️ Info | No network was allowed. The exact pin is verified. The publish date (2026-10-13) and the `--before=2026-10-31` install come from the registry check and the lead's approval recorded in 11-01-SUMMARY |
| `deferred-items.md` | n/a | `test_telegram_test_inside_the_quiet_hours…` fails at minute :59 MSK | ℹ️ Info | A Phase 6 wall-clock test, outside this phase. The final full run passed |

### Human Verification Required

The lead chose to run these later ("test later"). The runbook with exact steps is `11-uat-runbook.md` §Runbook A-F and §Checks 1-6. Results go into `11-UAT.md`.

1. **The generated page at 320 px and desktop, light and dark.** Open `/docs/generated/db-schema` after `db-schema-refresh --file`, as a member and as the lead.
   - Expected: the diagram draws in both themes and scrolls only inside its box; the page never scrolls sideways; the Generated tag shows; the lead sees History only; a member can comment; Show source works.
   - Why human: the real SVG render and the narrow layout need a browser.
2. **The draft-style team page `product/db-schema`, plus mermaid in a comment and a ticket** (DBV-05).
   - Expected: all four diagrams draw, the preview re-renders calmly, and comments and versions work.
   - Why human: it is the lead's own page, and the preview feel is visual.
3. **The fallbacks and the XSS probes** (broken fence, over 50,000 characters, an init directive asking for `loose`, an `<img onerror>` label, a `click` line).
   - Expected: the fallback copy shows; no alert, no injected element, no CSP violation; no `elk` request; no mermaid chunk on a page without a fence.
   - Why human: DOMPurify and CSP behaviour need a real browser.
4. **The `/github` DB schema line and Resync schema** at 320 px and desktop with a local worker, plus the off variant.
   - Expected: one queued check, the second press does nothing extra, the outcome shows, and the line wraps.
   - Why human: worker timing and layout are visual. The default-repo variant makes an anonymous GitHub read and needs the lead's yes.
5. **(Optional, only with the lead's explicit yes.)** One real anonymous `db-schema-refresh` against planktonic.
   - Expected: `updated` with planktonic's commit and the empty state "No models yet in `apps/api/prisma/schema.prisma` at <sha>", then `unchanged` on a second run.
   - Why human: a network call needs the lead's consent.
6. **MCP:** `get_doc generated/db-schema`, `list_docs`, and `save_doc` on that path.
   - Expected: `source: generated`, `author: Generator`, the body in untrusted markers, and `save_doc` → `(code: doc_read_only)`.
   - Why human: the team's real clients format results their own way. The server side is covered by `test_mcp_docs`.

### Gaps Summary

There are no gaps. Every roadmap success criterion and DBV requirement has code and passing tests behind it, except the parts that only a person in a browser can confirm. The remaining items are the six end-of-phase human checks (one of them optional and network-gated). DBV-05 and the "UAT at 320 px" part of DBV-06 stay open until the lead runs them. When they pass, the status becomes `passed` and DBV-05/06 can be ticked in REQUIREMENTS.md.

---

_Verified: 2026-11-14_
_Verifier: Claude (gsd-verifier)_


## UAT (2026-11-15)

All six human checks passed (11-UAT.md). Score after UAT: 6/6. DBV-05 and DBV-06 complete.
