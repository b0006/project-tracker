---
phase: 05-team-docs-and-architecture-space
plan: 05
subsystem: ui
tags: [docs, react, antd, tree, drawer, breadcrumb, tags, fsd]
status: complete

requires:
  - phase: 05-04
    provides: "entities/Doc (useListDocTreeQuery, useGetDocPageQuery, DocPage/DocTreeRow/DocRef types, Doc/DocTree cache tags), widgets/DocView, lazy pages/DocsPage, getRouteDocs/getRouteDoc"
  - phase: 05-01
    provides: "GET /docs/tree rows {path,title,source,kind,status,visibility,spec_labels,position} (non-archived, D-19 filtered); page superseded_by/supersedes/author/updated_at/visibility"
provides:
  - "Sidebar Docs item (ReadOutlined) for everyone after Archive, lit on /docs/..."
  - "entities/Doc buildTree(rows, {currentPath}) -> {groups, expandedKeys}; adrNumber, ancestorKeys, breadcrumbLabels, folderKey, segmentLabel; DocTree/DocTreeGroup/DocTreeNode types"
  - "entities/Doc DocStatusTag, RepoTag (+ tooltip), LeadOnlyTag"
  - "widgets/DocsTree {currentPath?, variant: column|drawer|landing, onNavigate?}: nav 'Docs pages', AntD Tree with router links, ADR numbers, status/Lead only tags, skeleton/empty/error states"
  - "DocsPage: landing = title + intro + tree + no-product-pages line; page = 240px sticky tree column from md, Pages button + left Drawer (size 320, title Docs) below md"
  - "DocView page chrome (data-testid doc-meta): Breadcrumb -> Superseded by alert -> meta row -> Supersedes line, above the title"
affects: [05-06, 05-08, 05-09, 05-10, 05-11, docs-page]

actuals:
  tokens: 13700   # chars/4 over the added lines of the ui diff (RED evidence artifacts excluded, ~10000 more)
  tasks: 2
  commits: 3
plan_head_before: 7efa7ba7705fa27634bc12731f0b80185807d9d6
plan_head_after: 1e1b2eb0b96720b5958b76bfda9fd0e645c9b03e

tech-stack:
  added: []
  patterns:
    - "One pure tree builder (entities/Doc buildTree) feeds the tree, the drawer, the landing and the breadcrumb, so labels never disagree"
    - "Controlled Tree expansion adjusted during render (previous-prop state), not in an effect: the default until the reader toggles, then the current page's folders are merged in on navigation"
    - "A widget that needs tree labels reads the same cached useListDocTreeQuery (RTK dedups); only DocsTree sets the refetch flags"

key-files:
  created:
    - ui/src/entities/Doc/lib/buildTree.ts
    - ui/src/entities/Doc/lib/buildTree.test.ts
    - ui/src/entities/Doc/ui/DocTags.tsx
    - ui/src/entities/Doc/ui/DocTags.test.tsx
    - ui/src/widgets/DocsTree/DocsTree.tsx
    - ui/src/widgets/DocsTree/DocsTree.css
    - ui/src/widgets/DocsTree/DocsTree.test.tsx
    - ui/src/widgets/DocsTree/index.ts
    - .planning/phases/05-team-docs-and-architecture-space/05-05-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-05-red-junit.xml
  modified:
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - ui/src/entities/Doc/index.ts
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/pages/DocsPage/DocsPage.test.tsx
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx

key-decisions:
  - "A folder that has a page at its own path is that page: one node, labelled by the page title, a selectable link, with its children under it. A folder without a page is not selectable. Fixed group labels (Team conventions, Tracker architecture, Guides, Product architecture) and ADRs win over a page title at that path."
  - "Within a level: leaf plain pages by (position, title), then folders (own page position, then label), then ADR folders, then ADR leaf pages by path. Nested plain folders start expanded and only ADR folders start collapsed (unless the current page is inside one)."
  - "Other top-level groups sort A-Z by their label (title or capitalised segment), not by the raw segment."
  - "Folder keys are `dir:<prefix>`; a leaf page's key is its path. selectedKeys carries both the path and dir:path, so a folder-page is selected too."
  - "The breadcrumb uses the separator '›' and aria-label 'Breadcrumb'. A single-segment page has no breadcrumb."
  - "A team page whose author is null reads 'Updated {ts} by Repo' (D-07: the sync author is Repo); a repo page always reads 'Synced from the repo {ts}'."
  - "The Superseded by alert shows only when superseded_by is set. A superseded ADR whose target is not bundled (superseded_by_path NULL, 05-01) shows the Superseded tag without the alert."
  - "The landing shows the no-product-pages line only when the tree has loaded with at least one page and none is under product/. An empty tree shows only 'No docs yet'."

requirements-completed: [DOCS-01, DOCS-04]

duration: ~10 min (14:43Z to 14:53Z)
completed: 2026-11-08
---

# Phase 5 Plan 05: Docs sidebar, grouped tree, page meta and ADR status Summary

**Everyone now has a Docs item in the sidebar. The pages show in a grouped tree: on the landing as its body, beside a page in a 240px sticky column, and in a Pages drawer on phones. Each page opens with a breadcrumb, its ADR status, a Superseded by banner or a Supersedes line, the repo / Lead only / spec tags, and when it was synced or who last changed it.**

## Performance

- Duration: about 10 minutes
- Tasks: 2 (1 tracer, 1 TDD)
- Files: 8 created, 7 modified (UI only; backend untouched)

## Accomplishments

- `buildTree` in `entities/Doc` is pure and builds every label: the four fixed groups in order, then the other folders A to Z. A folder is labelled by the title of the page at its path, else by its segment capitalised with dashes as spaces. Both ADR folders read "ADRs", and pages sort by position and then title, ADRs by number. ADR folders start collapsed unless the current page is inside one. `breadcrumbLabels` shares the same label rule.
- `DocsTree` renders the AntD `Tree` inside `nav aria-label="Docs pages"`:
  - Page titles are router links, and Cmd/Ctrl-click opens a new tab.
  - ADR nodes show the number in 12px secondary code text.
  - A Proposed or Superseded ADR gets its status tag, and a superseded title turns secondary. A lead-only page gets the Lead only tag.
  - It has its own loading, empty and error states, with Reload docs.
- `DocsPage`: the landing is the title, the intro, the tree and the member or lead "No product architecture pages yet" line. A page gets the sticky tree column (`top: 88px`, `max-height: calc(100vh - 112px)`, its own scroll) from `md`. Below `md` it gets a **Pages** button, which opens a left `Drawer size={320}` titled "Docs". The drawer closes when a page is opened and on Esc.
- `DocView` shows, above the title in Contract 3 order: the Breadcrumb, the superseded info Alert, the meta row (status, repo, Lead only and spec label tags, then "Synced from the repo {ts}" or "Updated {ts} by {Name}") and the "Supersedes …" line. ADR links show `NNNN Title` as React text.
- The Sidebar shows **Docs** (ReadOutlined) after Archive, for members and leads.

## Task Commits

1. **Task 1 (tracer): sidebar, buildTree, DocsTree, page layout:** `10d914e` (feat)
2. **Task 2 RED: failing tests for tags, meta, supersede links, breadcrumb, tree states:** `023c732` (test)
3. **Task 2 GREEN: DocTags, tree tags and states, DocView page chrome:** `1e1b2eb` (feat)

## TDD Gate Compliance

- **RED** `023c732`: 44 tests in DocView, DocsTree and DocsPage, 17 failing. Evidence is in `05-05-red-evidence.json` and `05-05-red-junit.xml`. `node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence` returned `RED_EVIDENCE_OK`.
  - Target: "DocView meta row > reads Synced from the repo {timestamp} with the RepoTag on a repo page". It failed with "Unable to find an element by: [data-testid="doc-meta"]", because the 05-04 DocView has no page chrome.
  - Semantic assessment: valid RED. Every one of the 17 failures is a planned new behaviour: meta ×6, supersede ×2, breadcrumb ×2, tree tags ×2, tree states ×3, DocsPage empty and tree-error ×2.
  - `DocTags.test.tsx` was committed with RED but left out of the RED run, because its module did not exist yet and it would have failed at import.
- **GREEN** `1e1b2eb`: all tests in the four suites pass (65), and so does the full UI suite.
- **REFACTOR:** none needed.

## Verification

- `npm --prefix ui test`: **87 files, 1091 passed** (baseline 1038; +53)
- `npm --prefix ui run build`: passes (`tsc -b` + vite)
- `npm --prefix ui run lint`: clean
- Backend not touched (api 2141 passed baseline, unchanged; alembic head 0013; MCP 25)
- Acceptance greps: all found. These printed nothing, as required: `width=` in DocsPage, `@/entities/Team` in entities/Doc, and hex / `fontSize: 12` in entities/Doc, widgets/DocsTree and widgets/DocView.
- Tracer gate: Task 1's `<verify>` passed again end to end before Task 2 started.
- Not yet checked: the long-text backstop at 320px and 375px (a 200-character title and a 120-character heading in the tree, breadcrumb and meta). It is a manual check for `/gsd-verify-work`. In code, the tree titles, breadcrumb crumbs and meta text are one-line ellipsis with a `title` attribute, and `DocsTree.css` lets the AntD node shrink.

## Decisions Made

See `key-decisions` in the frontmatter. The main one: a folder with its own page is one selectable node labelled by that page, so the title never shows twice.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added `ui/src/widgets/DocsTree/DocsTree.css` (not in files_modified)**
- **Found during:** Task 1
- **Issue:** AntD's tree node content wrapper keeps `min-width: auto`, so a long title would widen the 240px column instead of ellipsizing (the long-text truth).
- **Fix:** A small scoped stylesheet (`.docs-tree …`) that sets `min-width: 0` and `overflow: hidden` on the node, its wrapper and its title. It uses no colours and no spacing values.
- **Commit:** `10d914e`

**2. [Rule 2 - Coverage] Added `ui/src/entities/Doc/ui/DocTags.test.tsx` (not in files_modified)**
- **Found during:** Task 2
- **Issue:** The first behaviour line ("DocStatusTag … renders the preset, icon and word") is best tested at the component itself.
- **Fix:** A unit test file for the three tags: presets, icons with `aria-hidden`, the words and the repo tooltip.
- **Commit:** `023c732`

**3. [Rule 2] Added a member full-list Sidebar test**
- **Issue:** The plan says "the member and lead full lists gain Docs", but only a lead full list existed.
- **Fix:** Added a member full-list test and a "lights Docs on /docs and /docs/…" test.
- **Commit:** `10d914e`

**4. [Rule 1] DocView's test helper routes `/docs/tree` apart**
- **Issue:** DocView now reads the cached tree for the breadcrumb labels. The 05-04 helper handed out page responses in order to any URL, so a tree request would have taken one.
- **Fix:** `/docs/tree` answers its own `tree` argument and never takes a page response.
- **Commit:** `023c732`

## Known Stubs

None. The lead's **New page** button (landing no-product line, the top of the tree column and the drawer) lands with the editor in 05-08, as the plan says. The lead line already reads "No product architecture pages yet."

## Threat Flags

None. No new network surface; the threat register mitigations are in place:
- T-05-20: every title, label and name renders as React text. Tests show a markup title as literal text in the tree, and `buildTree` keeps it as is.
- T-05-21: Lead only renders only from the row's `visibility`.
- T-05-22: spec label links are `getRouteBoard()?label=encodeURIComponent(label)`.
- T-05-SC: no package added.

## Handoffs

- **05-06 (Copy link, outline, search, deep links):**
  - The page layout is in `DocsPageLayout` (`ui/src/pages/DocsPage/DocsPage.tsx`).
  - The outline column (200px from `xl`) goes inside the `Flex gap={24}` after the content column.
  - The toolbar has a row only below `md`, holding the Pages button. Search and **On this page** join that row.
  - `DocView`'s chrome is the `DocMeta` block (`data-testid="doc-meta"`). The missing-section Alert belongs among its banners, after the Breadcrumb.
  - Search on `/docs?q=` should keep the landing's tree-less layout.
- **05-08 (editor):**
  - Add the lead's **New page** (`PlusOutlined`) in three places: the top of the tree column, the top of the Pages drawer (both in `DocsPageLayout`) and the landing's `NoProductPages` (`getRouteNewDoc({ path: 'product/' })`).
  - The editor keeps the tree column.
- **05-09 (history/versions):** the version banner belongs among `DocMeta`'s banners.
- **05-10 (archive):** the archived banner too. Archived pages are already absent from the tree, because the server filters them.
- **Any search hit UI:** reuse `LeadOnlyTag` and `adrNumber` from `@/entities/Doc`.

## User Setup Required

None.

## Self-Check: PASSED

- Created files exist: buildTree.ts, buildTree.test.ts, DocTags.tsx, DocTags.test.tsx, DocsTree.tsx, DocsTree.css, DocsTree.test.tsx, DocsTree/index.ts, 05-05-red-evidence.json, 05-05-red-junit.xml.
- Commits on HEAD: `10d914e`, `023c732`, `1e1b2eb`.
