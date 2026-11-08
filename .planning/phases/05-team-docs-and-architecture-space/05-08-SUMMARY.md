---
phase: 05-team-docs-and-architecture-space
plan: 08
subsystem: docs-editor
tags: [docs, editor, optimistic-concurrency, react, antd, rtk-query, fsd]
status: complete

requires:
  - phase: 05-03
    provides: "shared/lib/docAnchor isValidDocPath, isReservedDocPath, pathSlug; Markdown docs mode (headingIds, ticketHashRefs=false)"
  - phase: 05-04
    provides: "getRouteDoc, getRouteNewDoc, DocView, DocNotFound"
  - phase: 05-05
    provides: "DocsTree (column / drawer / landing), DocsPage layout, DocMeta"
  - phase: 05-07
    provides: "useCreateDocPageMutation, useSaveDocPageMutation (revision, changed), 409 stale_doc (+revision) / doc_path_taken / doc_read_only, 422 doc codes"
provides:
  - "features/EditDoc: DocEditor({mode: 'create' | 'edit', page?, initial?, onDone(path), onCancel})"
  - "features/EditDoc/docForm (pure): DocFormValues, validateDocForm(values, mode), followPath(prefix, title), toSpecLabel, isUnchanged(values, loaded), valuesFromPage(page), parseNewDocQuery(search), pathError, DOC_COPY"
  - "MarkdownEditor attachments?: boolean (default true; false hides Attach file and ignores pasted / dropped files)"
  - "entities/Doc exports useCreateDocPageMutation, useSaveDocPageMutation, useLazyGetDocPageQuery; create/save invalidate ['docs', 'DocTree', 'DocHistory', 'team', {Doc, path}] on success; a changed save upserts getDocPage({path})"
  - "widgets/DocsTree NewPageButton (lead): top of the tree column, the Pages drawer and the empty tree"
  - "DocView: lead-only page actions slot in DocMeta (Edit on team pages), the in-place edit mode, Create this page on the 404"
  - "DocsPage: /docs/_new (lead create editor beside the tree column, member 403 Leads only), New page in the landing's no-product line"
  - "getErrorCode lines: doc_read_only, stale_doc, invalid_doc_path, doc_path_taken, invalid_doc_status, invalid_spec_labels, doc_too_long, invalid_doc_title, invalid_doc_visibility, invalid_change_note"
affects: [05-09, 05-10, 05-11, 05-12, 05-14, docs-history, docs-archive, ticket-doc-links]

actuals:
  tokens: 21700   # chars/4 over the added lines under ui/ (RED evidence artifacts excluded)
  tasks: 2
  commits: 3
plan_head_before: 1eb76b573d921111db8d920b9fdab06dfab0a8da
plan_head_after: 0ed00b78f39ac1acd044fd19acf0205a82d5b8a4

tech-stack:
  added: []
  patterns:
    - "Controlled form state (useState) inside AntD Form layout items: validateStatus/help per field, no Form store, so auto-follow, prefill and server-code mapping stay plain React"
    - "Edit keeps its own loaded snapshot and revision: a focus refetch of the page never touches the form; only Reload page replaces both"
    - "Save sends the whole form (null keeps a plain page's status, '' clears superseded-by unless superseded)"
    - "A changed save upserts the page cache and invalidates by path, so the view the editor returns to shows the new version at once"

key-files:
  created:
    - ui/src/features/EditDoc/DocEditor.tsx
    - ui/src/features/EditDoc/docForm.ts
    - ui/src/features/EditDoc/index.ts
    - ui/src/features/EditDoc/EditDoc.test.tsx
    - .planning/phases/05-team-docs-and-architecture-space/05-08-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-08-red-junit.xml
  modified:
    - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
    - ui/src/features/MarkdownEditor/MarkdownEditor.test.tsx
    - ui/src/entities/Doc/api/cacheTags.ts
    - ui/src/entities/Doc/index.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/widgets/DocsTree/DocsTree.tsx
    - ui/src/widgets/DocsTree/index.ts
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/pages/DocsPage/DocsPage.test.tsx

key-decisions:
  - "A /docs/_new ?path= ending in / is a prefix the path follows (at most 3 parts); without the slash it is a full path kept as given (Create this page). Reserved roots and invalid paths are ignored, like an invalid ?spec="
  - "Kind Page after ADR moves an untouched prefix back to the original prefix (product/ when the link started under product/adr/)"
  - "No change (client) and changed:false (server) both toast info 'No changes to save.' and close the editor through onCancel (back to the page view)"
  - "Dirty: edit = any versioned field changed or a note typed; create = anything differs from the prefilled start. beforeunload only while dirty"
  - "The Open /docs/{path} link under a taken path opens in a new tab, so the draft survives"
  - "Visible to (Everyone / Leads only) sits after Spec labels with the extra 'Leads only pages are hidden from members everywhere.'"
  - "MarkdownEditor with attachments=true is unchanged (it never handled drops); with false a dropped file is prevented so the browser does not open it over the draft"

requirements-completed: [DOCS-02, DOCS-04]

duration: 16min
completed: 2026-11-08
---

# Phase 5 Plan 08: Doc editor (create, edit, stale-safe saves) Summary

**A lead now creates and edits team pages in the browser: New page (tree column, Pages drawer, empty tree, landing line, Create this page on a 404) opens `/docs/_new` with the path following the title, Kind / ADR status / Superseded by / spec labels / Visible to, and Write / Preview. Edit swaps the page view for the same editor, sends the loaded revision, and never loses text: a stale save keeps the form with Copy my text and Reload page, a repo page offers only Back to page, Discard confirms, and a dirty editor guards reloads. Members see none of it and get a 403 on `/docs/_new`.**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-08T15:37:50Z
- **Completed:** 2026-11-08T15:54Z
- **Tasks:** 2 (one tracer, one TDD)
- **Files:** 4 new and 12 modified under ui/, plus 2 RED evidence artifacts

## Accomplishments

- **Create (`/docs/_new`):** heading **New page**; Title; Path with the `/docs/` prefix in `fontFamilyCode`, following the title under the prefix until typed in ("Login flow" → `product/login-flow`, a Cyrillic title → `product/` and a path error on submit); Kind Page / ADR (ADR moves an untouched prefix to `product/adr/` and starts Proposed); Status and Superseded by (other ADRs as `NNNN · Title`, searchable, required when Superseded); Spec labels as a tags Select fed by spec progress (typing `login` adds `spec:login`); Visible to Everyone / Leads only; Content with Write (MarkdownEditor without attachments or mentions, 20 rows from `md`, 12 below) / Preview (the same docs-mode Markdown, sanitised, no Copy link; "Nothing to preview yet."). **Create page** navigates to the new page (replacing the editor in history) and toasts "Created {title}.".
- **Prefill:** `?path=product/&spec=spec:login` prefills the prefix and the label; `?spec=bad`, invalid paths and repo roots are ignored; a path under `product/adr/` makes an ADR.
- **Edit (lead, team pages):** **Edit** (`EditOutlined`, small) right of the meta row; the editor replaces the page in the content column (the tree stays). "Edit {title}", Path and Kind as read-only lines, **What changed (optional)** (max 200, placeholder "Fixed the token example"). **Save page** sends the form with the loaded revision and toasts "Saved {title} as version {n}."; the view shows the new version at once.
- **No change** (the note alone is not one) sends nothing, toasts "No changes to save." and closes; a server `changed: false` does the same.
- **stale_doc:** warning Alert "Someone else saved this page." with **Copy my text** (toast "Your text is copied.") and **Reload page** (refetch, form and revision reset, Alert closes). **doc_read_only:** error Alert with the repo line and only **Back to page**.
- **Discard draft / Stop editing:** with changes, the "Discard your changes?" confirm (**Discard changes** danger, **Keep editing**); without, they leave at once (Discard draft goes back, or to `/docs` when the editor was the first page). A dirty editor registers `beforeunload`.
- **Validation** mirrors the server; server codes land on Path (`invalid_doc_path`, `doc_path_taken` with **Open /docs/{path}**), Spec labels, Status and Title; others toast the U35 copy.
- **Members:** no New page, Edit, Create this page or visibility control anywhere; `/docs/_new` shows Result 403 **Leads only** with **Go to Docs**.
- **MarkdownEditor `attachments`** (default true): false hides the Attach file row and ignores pasted and dropped files. Ticket and comment editors are unchanged.

## Task Commits

1. **Task 1 (tracer): New page → create → land on it:** `5f8cca4` (feat)
2. **Task 2 (TDD): safe editing, Discard, members:** RED `ef2754d` (test), GREEN `0ed00b7` (feat)

## TDD Gate Compliance

- **RED** `ef2754d`: 179 tests over EditDoc, DocView, DocsPage and shared/api, 28 failing, all planned Task 2 behaviours (10 error-copy lines, 15 DocEditor edit-mode behaviours, 3 DocView ones). The target `DocEditor edit > Save page sends the form with the loaded revision and toasts the new version` failed with `Unable to find a label with the text of: What changed (optional)`. `node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence` returned `RED_EVIDENCE_OK` (`05-08-red-evidence.json` / `05-08-red-junit.xml`). The tests that passed in RED are Task 1 behaviours and negatives that already held (no Edit for members or on repo pages, no Create this page under a repo root or for members, the member 403 and the prefill from Task 1, the create-mode Discard confirm).
- **GREEN** `0ed00b7`: all pass, full suite green.
- **REFACTOR:** none separate.

## Verification

- `npm --prefix ui test`: **1185 passed** (88 files; baseline 1119, +66).
- `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: OK (the >500 kB main-chunk warning predates this plan).
- Backend untouched: no api/ file changed, so the api suite was not re-run (baseline **2202 passed**); no route or schema change, so no OpenAPI export or codegen; alembic head still 0013; MCP still 25 tools.
- Tracer gate: Task 1's `<verify>` (vitest paths, build, lint) passed before Task 2 started.
- Acceptance greps (both tasks): `attachments?: boolean`; Create page / Discard draft / Visible to / Leads only in DocEditor; the four docForm exports; `selectIsLead` in DocsTree and DocsPage; every new code in getErrorCode; the stale / Copy my text / Discard / Keep editing / No changes lines and `beforeunload` in DocEditor; Create this page in DocView; Leads only in DocsPage; no hex colours or `fontSize: 12` in `features/EditDoc`. All PASS.

## Decisions Made

See `key-decisions` in the frontmatter. The one with the most effect downstream: **the editor owns its loaded snapshot and revision.** A refetch of the page (focus, invalidation) never resets the form; only Reload page does, so 05-09's Restore can reuse the same save path with the page's current revision.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Footer buttons reused across states**
- **Found during:** Task 2 (GREEN)
- **Issue:** After a failed save, React reused the **Save page** button element for **Back to page**. It kept the loading icon's leave state, so the button's accessible name was "loading Back to page".
- **Fix:** The footer buttons are keyed (`save`, `back`), so a state change mounts a new button.
- **Files modified:** ui/src/features/EditDoc/DocEditor.tsx
- **Commit:** `0ed00b7`

**2. [Scope placement] "No docs yet" New page lives in DocsTree**
- **Found during:** Task 1
- **Issue:** The plan put the empty-state New page in `DocsPage` (Task 2). The empty state is rendered by `DocsTree`.
- **Fix:** `NewPageButton` was added to the `Empty` in `DocsTree`, for leads, in every variant. The top-of-column button is hidden while the tree is empty, so no second button appears. It is covered by a DocsPage test in Task 2.
- **Commit:** `5f8cca4`

**3. [Rule 2 - Missing critical] DocHistory invalidation**
- **Found during:** Task 1
- **Issue:** UI-SPEC Contract 8 says a successful write invalidates `DocHistory`, but the plan's tag list left it out.
- **Fix:** `DocHistory` was added to the create and save invalidations, so the 05-09 history drawer refetches after a save.
- **Commit:** `5f8cca4`

**Total deviations:** 3 (1 bug, 1 placement, 1 missing invalidation). **Impact:** none on scope; all within the plan's files.

## Issues Encountered

- jsdom never finishes AntD's loading-icon leave motion, so a button that was `loading` keeps a "loading" prefix in its accessible name. One test matches `/Save page$/` with a comment saying why.

## Known Stubs

None. "Nothing to preview yet." is the specified empty Preview copy, not a stub.

## Threat Flags

None. No new endpoint, auth path or storage. Lead-only controls render only with `selectIsLead`, and the server's `require_lead` stays the gate (T-05-35). Preview uses the sanitised docs-mode Markdown, and a script tag in the body is dropped (T-05-36, tested). `parseNewDocQuery` keeps only a valid team path or prefix and a `spec:[a-z0-9-]+` label (T-05-37, tested). The form survives `stale_doc`, Copy my text comes before Reload page, and the Discard confirm and `beforeunload` guard the draft (T-05-38, tested). No package was added (T-05-SC).

## Handoffs

- **05-09 (History / versions / Restore):**
  - Add **History** (`HistoryOutlined`) next to **Edit** in the `actions` slot of `DocMeta` (in `DocView`). Repo pages get History only, so build `actions` for `isLead` on both sources.
  - Restore can call `useSaveDocPageMutation` with the page's current `revision`. On `stale_doc`, reuse the same copy (`errorMessage('stale_doc')`).
  - `DocHistory` is already invalidated by every create and save, so provide it from the versions query.
  - While `?version=n` is shown, hide **Edit** or make it edit the current version.
- **05-10 (Archive):** **More** → **Archive page** goes in the same `actions` slot after History. Invalidate `{type: 'Doc', id: path}` and `'DocTree'`, as `createDocPage` / `saveDocPage` do in `entities/Doc/api/cacheTags.ts`.
- **05-11 (Team page "Create one" / ticket Docs card):** link to `getRouteNewDoc({ path: 'product/', spec: 'spec:<label>' })`. `parseNewDocQuery` prefills the label and drops any invalid one.
- **05-12 (MCP `save_doc`):** nothing UI-side. The editor sends the whole form with the semantics 05-07 defined (null keeps, `""` clears superseded-by).
- **05-14 (docs pass):** add `features/EditDoc` (create/edit editor, `/docs/_new`) to the CLAUDE.md key-paths table and ARCHITECTURE.md. `MarkdownEditor` now has an `attachments` prop.
- **Visual check:** the editor was verified by tests only. It has not been looked at in a browser at 320 px and 1280 px, so a quick look is worthwhile before release.

## Next Phase Readiness

Ready for 05-09. No blockers.

## Self-Check: PASSED
