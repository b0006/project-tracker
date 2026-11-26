---
phase: 11-db-schema-view
plan: 05
subsystem: ui (Docs entity, DocView, DocHistory, EditDoc, shared path rules, mermaid contract test)
status: complete
tags: [docs, generated-page, mermaid, reserved-root, history, contract-test]
requires:
  - "11-01: MermaidBlock behind MdPre; mermaid.contract.test.ts on the real mermaid 12.2.0"
  - "11-02: schema_doc goldens planktonic_sample.expected.md / planktonic_sample.entities.mmd"
  - "11-03: doc_pages.source = 'generated', doc_outline.RESERVED_ROOTS with generated, authorless generator versions with the commit sha in source_ref"
provides:
  - "entities/Doc: GeneratedTag, GENERATED_TAG_TOOLTIP (exported from the barrel)"
  - "DocView: the Generated tag and 'Generated from the schema {time}' for source generated; History only for a lead"
  - "buildTree: the generated/ root as its own 'Generated' group after Product architecture"
  - "shared/lib/docAnchor: GENERATED_ROOT, RESERVED_ROOTS (mirror of doc_outline.RESERVED_ROOTS); isReservedDocPath uses it"
  - "DocHistory: Generator + short sha / 'Generated from the schema' rows; the version banner says 'Generated from the schema on {time}.'"
  - "mermaid.contract.test.ts: the generator's two goldens parsed by the shipped mermaid"
affects: [11-07 (docs describe the generated page in the UI), 11-08 (UAT: the generated page from the fixture on a dev DB)]
tech-stack:
  added: []
  patterns:
    - "a test reads a fixture outside ui/ with node:fs and a path from import.meta.url via dirname/resolve, never new URL(template, import.meta.url), which Vite turns into a glob asset import"
key-files:
  created: []
  modified:
    - ui/src/entities/Doc/ui/DocTags.tsx
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/lib/buildTree.ts
    - ui/src/entities/Doc/lib/buildTree.test.ts
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/shared/lib/docAnchor.ts
    - ui/src/shared/lib/docAnchor.test.ts
    - ui/src/features/EditDoc/docForm.ts
    - ui/src/features/EditDoc/EditDoc.test.tsx
    - ui/src/features/DocHistory/DocHistoryDrawer.tsx
    - ui/src/features/DocHistory/VersionBanner.tsx
    - ui/src/features/DocHistory/DocHistory.test.tsx
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/ui/Markdown/mermaid.contract.test.ts
decisions:
  - "Both generator goldens parse with mermaid 12.2.0 as they are (bare quoted entity lines like \"User\" and the }o--o{ relation included), so schema_doc.py and the goldens are unchanged"
  - "The generated group's breadcrumb reads 'Generated' too (the group label), next to the Generated tag; DocView tests find the tag by its .ant-tag ancestor"
  - "The history drawer takes the page's source to label authorless rows: Generator with a DatabaseOutlined icon on a generated page, Repo with GithubOutlined elsewhere; an authorless generated version with no source_ref (the dev CLI's local file) shows the label alone"
  - "The reserved-path copy keeps the UI-SPEC style: 'conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs. Pick another path, like product/…'"
metrics:
  duration: "~8 min (21:56-22:04 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 70000
  tasks: 3
actuals:
  tokens: 7600    # chars/4 over the realized diff (30,378 chars)
  tasks: 3
  commits: 4
plan_head_before: 1a0a6e367f3a32558b83ca82364d65545126a8d6
plan_head_after: c03b6e751f7992a553f30686d711739bd12262cb
---

# Phase 11 Plan 05: The generated page in the Docs UI Summary

The generated schema page now shows what it is in Docs. It has a focusable `Generated` tag whose tooltip explains where the page comes from, and the meta line reads `Generated from the schema {time}`. A lead gets History and nothing else, and the diagram renders through MermaidBlock. In the tree, `generated/` is its own `Generated` group right after Product architecture. The UI reserves `generated/` like the repo roots, history credits `Generator` with the short commit sha, and the generator's golden diagrams pass the real mermaid 12.2.0 parser.

## What was built

- **Task 1 (tracer), ddfb2110:**
  - `GeneratedTag` / `GENERATED_TAG_TOOLTIP` use the `RepoTag` shape: an outlined Tag, a `DatabaseOutlined` icon with aria-hidden, the word `Generated`, and a focusable span inside a hover/focus Tooltip.
  - DocMeta picks the meta text and the tag from `page.source === 'generated'`.
  - `GROUP_LABELS` gains `generated: 'Generated'` after `product`. It is not a deprecated root.
  - Tests:
    - the tracer: a lead sees the tag and meta line, the buttons are `['History']` only, there is no Edit, More or Unarchive, and mermaid's svg sits inside the `Diagram` img box
    - the tooltip opens on focus
    - a member sees the tag and meta line and no buttons
    - tree group order, `isDeprecatedPath('generated/db-schema') === false` and the breadcrumb
- **Task 2 (TDD):**
  - RED, 8a584601: 6 failing tests.
  - GREEN, a0683500:
    - `GENERATED_ROOT` and `RESERVED_ROOTS = [...REPO_ROOTS, GENERATED_ROOT]`, with `isReservedDocPath` reading them (the header comment names `doc_outline.RESERVED_ROOTS`).
    - `DOC_COPY.pathReserved` names `generated/`, so DocView offers no `Create this page` under `generated/` and the form refuses it.
    - The drawer's `VersionRow` receives `source`. An authorless row of a generated page shows `Generator`, the 7-character sha and `Generated from the schema`. Repo pages keep `Repo` and `Synced from the repo`.
- **Task 3 (TDD), c03b6e75:** the contract test reads both goldens from `api/src/tests/fixtures/prisma/`:
  - it takes the single mermaid fence of `planktonic_sample.expected.md` and the whole `.mmd` file
  - it asserts that `"end"`, `Int pk_`, `Unsupported embedding`, the `Message |o--o{ Message` self relation, `}o--o{` and the bare `"User"` / `"end"` entity lines are in the text it parses
  - `mermaid.parse` resolves both as `er`
  - Both passed on the first run, so the generator needed no fix and the api files are untouched. Its RED was characterization only: the behaviour already existed.

## Verification

- `npm --prefix ui test -- DocView buildTree docAnchor DocHistory EditDoc mermaid.contract getErrorCode`: 8 files and 392 tests passed.
- `cd ui && npx tsc -b && npx eslint .`: clean.
- `cd api && .venv/bin/python -m pytest -q src/tests/test_schema_doc.py src/tests/test_prisma_schema.py`: 124 passed. `uvx ruff@0.17.2 check .` and `format --check .` were clean. The api was unchanged; these ran as Task 3's verify.
- `git diff --exit-code 2db39f3c -- api/openapi.json ui/src/shared/api/generated`: empty, so there is no contract change.
- Tracer gate (Task 1): the mode is interactive with `end-of-phase` and the verify is automated-only. It was re-run, passed, and the plan expanded.
- All acceptance greps hit: `export const GeneratedTag` and `GENERATED_TAG_TOOLTIP`, `Generated from the schema` in DocView, `generated: 'Generated'`, `RESERVED_ROOTS` and `GENERATED_ROOT`, `generated/` in docForm, `Generator` in the drawer, and both golden names in the contract test.
- Full suites were not run here; 11-07 runs the gate.

## TDD Gate Compliance

- Task 2: RED commit 8a584601 (`test(...)`) had 6 failures: the docAnchor reserved root, the docForm copy, the getErrorCode copy, DocView's Create under `generated/`, the drawer's Generator row and the banner. GREEN commit a0683500 (`feat(...)`) passed all of them.
- Task 3: the tests passed at once because the behaviour already existed: the 11-02 generator emits a valid erDiagram. This is a characterization test and needs no GREEN commit. The plan expected this ("If nothing needs fixing, the api files stay untouched").

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] The version banner credited the repo for generated versions**
- **Found during:** Task 2
- **Issue:** `VersionBanner.tsx` (opened from History → View) said `Synced from the repo on {time}.` for any authorless version. A generated page's old version would still credit the repo, which is the T-11-28 repudiation case the plan mitigates in the drawer.
- **Fix:** a generated page now reads `Generated from the schema on {time}.`. A test was added, and Restore stays hidden.
- **Files modified:** ui/src/features/DocHistory/VersionBanner.tsx, ui/src/features/DocHistory/DocHistory.test.tsx
- **Commits:** 8a584601, a0683500

**2. [Rule 2 - Missing critical functionality] The `invalid_doc_path` error copy did not name `generated/`**
- **Found during:** Task 2
- **Issue:** `shared/api/getErrorCode.ts` maps the server's `invalid_doc_path` (which 11-03 also raises for `generated/`) to copy that named only the three repo roots.
- **Fix:** the copy now reads `… conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs.`, with its test updated.
- **Files modified:** ui/src/shared/api/getErrorCode.ts, ui/src/shared/api/getErrorCode.test.ts
- **Commits:** 8a584601, a0683500

**3. [Rule 3 - Blocking] Vite turned the fixture URL into a glob import**
- **Found during:** Task 3
- **Issue:** `new URL(`…/${name}`, import.meta.url)` was rewritten by Vite into an asset glob over the fixtures directory. That failed with `Denied ID …/empty.prisma?url`, because the directory is outside the ui fs allow-list.
- **Fix:** the test resolves the path with `dirname(fileURLToPath(import.meta.url))` and `resolve`, then reads it with `readFileSync`.
- **Files modified:** ui/src/shared/ui/Markdown/mermaid.contract.test.ts
- **Commit:** c03b6e75

**Orchestrator override:** the plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md, but the orchestrator's success criteria ask for them to be updated. The orchestrator's instruction was followed.

### Noted, not changed

`doc_read_only` copy in `getErrorCode.ts` still says "This page is maintained in the repo." The UI never offers a write on a generated page, so a lead could only meet it in a race with an MCP `save_doc` preview. 11-03 gives the server a per-source detail; the static UI line can be generalised in 11-07 if wanted.

## Known Stubs

None.

## Threat Flags

None. The changes are presentation and path rules only. T-11-27 (`isReservedDocPath`, form and DocView), T-11-28 (Generator in the drawer and banner) and T-11-29 (goldens parsed by the real mermaid) are mitigated as planned, and T-11-SC holds: no package was installed.

## Requirements

- DBV-01 and DBV-04 were already marked complete (11-01, 11-04). This plan adds their UI side: the generated page renders its diagram and is read-only and labelled in Docs.
- **DBV-02 is marked complete here.** 11-02 built the parser and generator with goldens, 11-03 and 11-04 store and refresh the page, and this plan proves the generator's output parses with the shipped mermaid.

## Self-Check: PASSED

All 16 modified files exist; commits ddfb2110, 8a584601, a0683500 and c03b6e75 are ancestors of HEAD.
