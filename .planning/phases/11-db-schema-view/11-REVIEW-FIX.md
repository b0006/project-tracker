---
phase: 11-db-schema-view
fixed_at: 2026-11-14T23:59:00Z
review_path: .planning/phases/11-db-schema-view/11-REVIEW.md
iteration: 1
findings_in_scope: 11
fixed: 11
skipped: 0
status: all_fixed
---

# Phase 11: Code Review Fix Report

**Fixed at:** 2026-11-14
**Source review:** .planning/phases/11-db-schema-view/11-REVIEW.md
**Iteration:** 1
**Scope:** all warnings and all info findings (IN-05 is the one necessity finding)

**Summary:**
- Findings in scope: 11 (4 warnings, 7 info)
- Fixed: 11
- Accepted without a change: 0
- Skipped: 0

`workflow.use_worktrees` is `false`, so the fixes were edited and committed in the main checkout on `feat/db-schema-view`. No worktree and no temporary branch were created. Verification also ran in the main checkout, so the numbers below can be reproduced from this tree.

| Finding | Status | Commit | Regression test |
|---|---|---|---|
| WR-01 | fixed: requires human verification (logic) | `c3aa7f1b` | `test_an_uncoded_failure_is_internal_error_and_spends_the_request`, `test_an_uncoded_failure_that_cannot_be_recorded_still_raises_the_original` (`api/src/tests/test_db_schema_refresh.py`); the `internal_error` row in `GitHubPage.test.tsx` |
| WR-02 | fixed | `ac6e77bc` | `never removes a heading whose anchor looks like a diagram id (WR-02)` (`MermaidBlock.test.tsx`); `is never a heading slug…` (`mermaidLoader.test.ts`) |
| WR-03 | fixed | `18daf28f` | `test_type_names_like_key_markers_get_the_suffix_in_any_case`, `test_the_sample_diagram_suffixes_an_enum_named_uk` (`test_schema_doc.py`); goldens rewritten; `mermaid.contract.test.ts` (real parser: `Uk country` rejected, `Uk_ country` and the goldens parse) |
| WR-04 | fixed | `6a9ed03b` | `mermaid contract: a diagram cannot loosen the pinned config (WR-04)` (real mermaid 12.2.0, directive and front matter); the secure-list test (12 keys); the `flowchart-elk` block test |
| IN-01 | fixed | `8855a397` | `words a refused request as anonymous, not the server token, when no token is set` (`GitHubPage.test.tsx`) |
| IN-02 | fixed | `c2254af7` | `test_a_page_over_the_page_cap_is_its_own_code_not_the_file_cap`; the `schema_page_too_long` row in `GitHubPage.test.tsx` |
| IN-03 | fixed: requires human verification (logic) | `cd590096` | `test_a_rate_limited_nightly_run_is_not_retried_but_other_failures_are`, `test_a_5xx_nightly_run_is_retried` |
| IN-04 | fixed | `3764f2f2` | `test_a_leading_number_never_starts_an_ordered_list` (6 cases) |
| IN-05 | fixed: requires human verification (necessity: code removed) | `e45f5cdb` | the existing `test_docs_generated.py` and `test_db_schema_refresh.py` suites (green) |
| IN-06 | fixed | `be419089` | `doc_read_only on a repo page / a generated page…` (`EditDoc.test.tsx`); `getErrorCode.test.ts` |
| IN-07 | fixed | `a76bc31f` | OpenAPI re-exported; no drift |

## Fixed Issues

### WR-01: A failed check with no code left the request pending

**Files modified:** `api/src/worker/runners.py`, `api/src/services/db_schema_service.py`, `api/src/schemas/github.py`, `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`, `ui/src/widgets/GitHubStatus/StatusCard.tsx`, `ui/src/pages/GitHubPage/GitHubPage.test.tsx`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/adr/0029-db-schema-view.md`, `deploy/README.md`, `api/src/tests/test_db_schema_refresh.py`
**Commit:** c3aa7f1b
**Applied fix:**
- Added a dedicated code, `internal_error`, to `ERROR_CODES`, the `DbSchemaStatus` Literal, the Status card copy ("the check hit an unexpected error; see the worker logs") and the runbook table.
- When an exception has no code, `refresh_db_schema` now records `internal_error`. This marks the request handled. The original exception is then re-raised, so its traceback is still logged. Recording is best effort: if it fails too (for example, the database is still locked), the record error is logged by class name only and the original exception still propagates.
- `record_error`'s fallback for an unknown code is now `internal_error` instead of `github_unavailable`.
- The test was confirmed to fail on the old runner.

### WR-02: mermaid render ids could collide with Docs heading anchors

**Files modified:** `ui/src/shared/ui/Markdown/mermaidLoader.ts`, `mermaidLoader.test.ts`, `MermaidBlock.test.tsx`
**Commit:** ac6e77bc
**Applied fix:**
- `nextDiagramId()` now returns `mermaidSvg-<n>`. Slugs are lower-case, so none of `id`, `d<id>` and `i<id>` can equal an anchor.
- The block test renders the headings `mmd 1`, `dmmd 1`, `mermaidsvg 1` and `dmermaidsvg 1` next to a diagram. Its render mock removes ids the way mermaid's `removeExistingElements` does. The test was confirmed to fail with the old `mmd-N` ids.

### WR-03: erDiagram parse error for a type named pk, fk or uk

**Files modified:** `api/src/core/schema_doc.py`, `api/src/tests/fixtures/prisma/planktonic_sample.prisma`, `planktonic_sample.expected.md` (rewritten with `UPDATE_SCHEMA_GOLDEN=1`), `api/src/tests/test_schema_doc.py`, `api/src/tests/test_prisma_schema.py`, `ui/src/shared/ui/Markdown/mermaid.contract.test.ts`, `docs/adr/0029-db-schema-view.md`
**Commit:** 18daf28f
**Applied fix:**
- In the diagram, a type whose lower-case form is pk, fk or uk now gets the `_` suffix, before `[]`. The tables keep the schema's own names.
- `GENERATOR_VERSION` is now 2.
- The sample gains `enum Uk` and `Workspace.country Uk`. The page now shows "3 enums", and the parser fixture test lists the new enum.
- The UI contract test (the real mermaid parser) now asserts `Uk_ country` in the golden and parses it. It also shows directly that `Uk country` is rejected and `Uk_ country` parses.
- `entities.mmd` did not change.

### WR-04: `layout` and `look` were not secure keys

**Files modified:** `ui/src/shared/ui/Markdown/mermaidLoader.ts`, `MermaidBlock.tsx`, `mermaidLoader.test.ts`, `MermaidBlock.test.tsx`, `mermaid.contract.test.ts`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/adr/0029-db-schema-view.md`
**Commit:** 6a9ed03b
**Applied fix:**
- `SECURE_KEYS` now has 12 keys: mermaid's six defaults plus `htmlLabels`, `dompurifyConfig`, `themeCSS`, `fontFamily`, `layout` and `look`.
- A probe against real mermaid 12.2.0 showed the bug and the fix:
  - Before: `%%{init: {"layout":"elk","look":"neo"}}%%` and front matter both set `layout: elk`.
  - After: dagre and classic stay.
- The optional part was also done: a `flowchart-elk` header shows the code block and is never handed to mermaid, because its detector picks ELK past `secure`.
- The new contract test was confirmed to fail without the two keys.

### IN-01: anonymous 403 worded as "the server token"

**Files modified:** `ui/src/widgets/GitHubStatus/StatusCard.tsx`, `ui/src/pages/GitHubPage/GitHubPage.test.tsx`
**Commit:** 8855a397
**Applied fix:** With `token_configured: false`, the `github_token_rejected` line now reads "GitHub refused the anonymous request, likely a rate limit or blocked access". With a token, the copy is unchanged. The code itself is unchanged, so the contract does not change.

### IN-02: an oversize generated body was reported as the 512 KB file cap

**Files modified:** `api/src/worker/runners.py`, `api/src/services/db_schema_service.py`, `api/src/schemas/github.py`, `api/openapi.json`, the generated client, `StatusCard.tsx`, `GitHubPage.test.tsx`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, the ADR, `deploy/README.md`, `test_db_schema_refresh.py`
**Commit:** c2254af7
**Applied fix:** The new code `schema_page_too_long` ("the generated page would be over 1,000,000 characters") is mapped from `write_generated_page`'s `doc_too_long`. It has its own runbook row. `schema_too_large` now means only the file cap.

### IN-03: rate-limit copy did not match the retries

**Files modified:** `api/src/worker/scheduler.py`, `api/src/services/db_schema_service.py` (`NO_RETRY_CODES`), `StatusCard.tsx`, `GitHubPage.test.tsx`, `CLAUDE.md`, the ADR, `deploy/README.md`, `test_db_schema_refresh.py`
**Commit:** cd590096
**Applied fix:**
- Took the "back off" option. A `db_schema_refresh` run that fails with `github_rate_limited` is finished with `attempts = MAX_ATTEMPTS` (`_finish_network(..., final=True)`), so it is not retried 60 s later inside the same rate-limit hour.
- The request is already handled, so the next push, Resync or nightly period tries again. The copy now says exactly that: "GitHub's rate limit is used up; the next push, Resync or nightly check tries again".
- Other failures keep their two retries, and a test pins this.

### IN-04: a leading "N." in a doc comment started a list

**Files modified:** `api/src/core/schema_doc.py`, `api/src/tests/test_schema_doc.py`, the ADR
**Commit:** 3764f2f2
**Applied fix:**
- `md_paragraph` escapes the marker after 1 to 9 leading digits when a space or the end of the text follows: `1\. Primary`, `2\) Second`, `7\.`.
- `3.5 kg`, `2026 was…` and `v1.` are unchanged.
- The goldens are unchanged. The change rides the unreleased `GENERATOR_VERSION` 2.

### IN-05: impossible-state guard (necessity)

**Files modified:** `api/src/services/docs_service.py`, `api/src/services/db_schema_service.py`
**Commit:** e45f5cdb
**Applied fix:**
- Dropped the `page.current_version > 0` clause in `begin_check`.
- In `write_generated_page`:
  - An existing generated page now asserts its current version exists.
  - It is `updated` exactly when its title or body changed, with a revision bump.
  - Every write still flushes and rebuilds the sections.
  - The wrong branch (a version added, then an early `unchanged` return before `_rebuild_sections`) is gone.
- If the assertion ever fires in the worker, WR-01 records it as `internal_error`.

### IN-06: `doc_read_only` copy pointed generated pages at a pull request

**Files modified:** `ui/src/shared/api/getErrorCode.ts`, `getErrorCode.test.ts`, `ui/src/features/EditDoc/EditDoc.test.tsx`
**Commit:** be419089
**Applied fix:** The copy is now neutral for both sources: "This page is read-only here: it is maintained in a repository." The EditDoc read-only alert test runs for both a repo page and a generated page, and the archive toast test was updated deliberately.

### IN-07: `GithubStatusResponse` docstring

**Files modified:** `api/src/schemas/github.py`, `api/openapi.json`
**Commit:** a76bc31f
**Applied fix:** The docstring now says configuration is booleans only, except `db_schema`'s public repository, branch and file path names. OpenAPI was re-exported; the generated client has no change.

## Verification

All of it ran in the main checkout.

- **API:**
  - `cd api && .venv/bin/python -m pytest -q src/tests -k "schema or docs or github or worker or db_schema or cli or layering"`: 2,792 passed, 4,097 deselected.
  - `uvx ruff@0.17.2 check .` and `uvx ruff@0.17.2 format --check .`: clean.
- **UI:**
  - `npm --prefix ui test -- Markdown Mermaid mermaid StatusCard ResyncSchema EditDoc getErrorCode DocView GitHubPage`: 10 files, 463 tests passed.
  - `npx tsc -b` and `npx eslint .`: clean.
- **Contract:** re-exported `api/openapi.json` and ran codegen; `git diff --exit-code` shows no drift.
- **Goldens:** `UPDATE_SCHEMA_GOLDEN=1` rewrote `planktonic_sample.expected.md`, and `mermaid.contract.test.ts` (the real mermaid parser over the goldens) passes.

Human checks:
- **WR-01, IN-03:** they change scheduler and refresh state handling. Their tests cover the intended paths; a reviewer should confirm the no-retry rule for `github_rate_limited` is wanted.
- **IN-05:** removes code.

---

_Fixed: 2026-11-14_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
