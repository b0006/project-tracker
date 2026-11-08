---
phase: 05-team-docs-and-architecture-space
plan: 04
subsystem: ui
tags: [docs, react, rtk-query, codegen, react-router, lazy, antd, markdown]
status: complete

requires:
  - phase: 05-01
    provides: "GET /docs/tree (list_doc_tree), GET /docs/pages/by-path/{path} (get_doc_page) under tag docs; 404 not_found, 422 invalid_doc_path; hidden == missing (D-19)"
  - phase: 05-03
    provides: "Markdown docs mode (headingIds, ticketHashRefs, renderHeadingLink); shared/lib/docAnchor isValidDocPath"
provides:
  - "Generated hooks useListDocTreeQuery / useGetDocPageQuery (docs tag in the codegen filter)"
  - "rtkApi tagTypes docs, Doc, DocTree, DocHistory, DocComments"
  - "entities/Doc: DocPage, DocTreeRow, DocSectionRef, DocRef, DocAuthor; cache tags Doc (id = path) and DocTree"
  - "RoutePaths.docs / docsPage; getRouteDocs(q?), getRouteDoc(path, anchor?, version?), getRouteNewDoc({path, spec})"
  - "The app's first lazy page: pages/DocsPage on /docs and /docs/* for everyone, Skeleton fallback"
  - "widgets/DocView: DocView (loading, error + Reload page, 404, title rule, docs-mode body, document.title) and DocNotFound (the shared 404 Result)"
  - "shared/lib/hooks useDocumentTitle (set while mounted, restore on unmount)"
affects: [05-05, 05-06, 05-08, 05-09, 05-10, 05-11, docs-page]

actuals:
  tokens: 7000   # chars/4 over the added lines of the ui diff incl. the regenerated trackerApi.ts (RED evidence artifacts excluded, ~9000 more)
  tasks: 2
  commits: 4     # measured; includes a8ee8e5 (docs(05) D-20 amendment, committed by the lead during the run, not by this plan). This plan made 3.
plan_head_before: 7ee75ab1bcd64fa9bc20015808d89f1bd86eb240
plan_head_after: 3a3f387ecad39e5167e32f7f0e9954b856b09768

tech-stack:
  added: []
  patterns:
    - "Lazy pages: React.lazy over the named export (`.then((m) => ({ default: m.X }))`) wrapped in a Suspense whose fallback is the page Skeleton"
    - "Per-path page queries read `currentData`, not `data`, so following a link never shows the previous page"
    - "One 404 component for missing, malformed and hidden pages (D-19): nothing in the UI tells them apart"

key-files:
  created:
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/api/cacheTags.ts
    - ui/src/entities/Doc/model/types.ts
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/index.ts
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/pages/DocsPage/index.ts
    - ui/src/pages/DocsPage/DocsPage.test.tsx
    - ui/src/shared/lib/hooks/useDocumentTitle.ts
    - .planning/phases/05-team-docs-and-architecture-space/05-04-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-04-red-junit.xml
  modified:
    - ui/openapi-config.mjs
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/app/providers/router/AppRouter.test.tsx
    - ui/src/shared/lib/hooks/index.ts

key-decisions:
  - "The synthesized title is an h1 (AntD Title level 1 restyled to fontSizeHeading3 / 600 / 1.3333 / margin 0 0 16px, the Markdown h1 style), not a Title level 3 (h3): UI-SPEC Contract 3 calls it a synthesized h1, and an h3 above the body's h2s would break the heading outline"
  - "DocNotFound lives in DocView.tsx (exported through the widget barrel) so the page uses the same Result for an invalid splat without a request"
  - "Go to Docs is a primary AntD Button with href=/docs whose plain click navigates in the app (modifier clicks keep the browser default), so it is a real link"
  - "document.title through a new shared hook useDocumentTitle, reused by later docs surfaces (search, editor)"
  - "No document.title on the 404 and error states (the UI-SPEC names only page and landing); the previous title stays"

patterns-established:
  - "Docs route helpers: getRouteDoc never encodes the path (segments are [a-z0-9-]) and always encodes the anchor; getRouteNewDoc builds its query with URLSearchParams"

requirements-completed: [DOCS-01]

coverage:
  - id: D1
    description: "/docs/tracker/architecture loads the lazy DocsPage inside AuthGuard + AppShell for a member (no lead gate), fetches /docs/pages/by-path/tracker/architecture and renders headings with the server anchors as ids (data-model, deviations)"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/app/providers/router/AppRouter.test.tsx#AppRouter: /docs routes"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/DocsPage/DocsPage.test.tsx#renders /docs/tracker/architecture with the server anchors as heading ids"
        status: pass
    human_judgment: false
  - id: D2
    description: "The landing lists every tree page as a link to /docs/<path>, ordered by path, under the Docs title and intro; document.title 'Docs · {APP_NAME}'"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/DocsPage/DocsPage.test.tsx#lists every tree page on /docs as a link, ordered by path"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/DocsPage/DocsPage.test.tsx#titles the landing Docs · {APP_NAME}"
        status: pass
    human_judgment: false
  - id: D3
    description: "Loading Skeleton (title + 8 rows); 500 Alert 'Couldn't load this page.' with Reload page refetching; 404 not_found and 422 invalid_doc_path show 'No page here' with the path as code and a primary Go to Docs link"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/DocView/DocView.test.tsx#DocView states"
        status: pass
    human_judgment: false
  - id: D4
    description: "/docs/Bad_Path, /docs/a/b/c/d/e and /docs/a/../b show the same 404 and send no request; Go to Docs opens the landing in the app"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/DocsPage/DocsPage.test.tsx#shows No page here for %s and sends no request"
        status: pass
    human_judgment: false
  - id: D5
    description: "Title rule: a leading-h1 body shows one h1 (the body's, with its anchor id); any other body gets one synthesized h1 with the title as text (no HTML), tabIndex -1, no id, no button, above the body; document.title '{title} · Docs · {APP_NAME}' restored on unmount"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/DocView/DocView.test.tsx#DocView title rule"
        status: pass
      - kind: automated_ui
        ref: "ui/src/widgets/DocView/DocView.test.tsx#DocView document.title"
        status: pass
    human_judgment: false
  - id: D6
    description: "Visual pass on a real synced page: reading column width, synthesized title spacing on an ADR, skeleton in the shell"
    requirement: DOCS-01
    verification:
      - kind: manual_procedural
        ref: "/gsd-verify-work once 05-05 adds the tree and sidebar item"
        status: unknown
    human_judgment: true

duration: 8min
completed: 2026-11-08
---

# Phase 5 Plan 04: Docs client, lazy Docs page and DocView Summary

**The docs tag joins codegen. `entities/Doc` holds per-path cache tags. `/docs/<path>` is now the app's first lazy page, and it renders the synced body in Markdown docs mode with the server's anchors as heading ids. Loading, error, 404 and an invalid path each get their own state, the path rule runs before any request, and the title shows exactly once.**

## Performance

- **Duration:** about 8 min
- **Started:** 2026-11-08T14:31Z
- **Completed:** 2026-11-08T14:39Z
- **Tasks:** 2 (a tracer and a TDD task)
- **Files:** 10 created, 7 modified (plus the 2 RED evidence artifacts)

## Accomplishments

- `ui/openapi-config.mjs` now includes `'docs'`, and codegen produced `useListDocTreeQuery`, `useGetDocPageQuery` and their lazy variants. `api/openapi.json` was re-exported and is unchanged (the contract command passes).
- `rtkApi` gained the tag types `docs`, `Doc`, `DocTree`, `DocHistory` and `DocComments`. `entities/Doc` provides `{type: 'Doc', id: path}` and `['DocTree']`.
- Router helpers added: `getRouteDocs`, `getRouteDoc` and `getRouteNewDoc`. `AppRouter` loads `DocsPage` lazily on `/docs` and `/docs/*` inside the AuthGuard + AppShell group, with no `RequireLead`.
- `DocView` fetches the page with `refetchOnFocus` and `refetchOnMountOrArgChange` and reads `currentData`. It renders `<Markdown headingIds ticketHashRefs={false}>` in a 760px column, with every UI-SPEC state and the U10 title rule.
- `DocsPage` reads the splat and trims a trailing slash. An empty splat shows the landing (title, intro, tree links). An invalid splat goes to `DocNotFound` without a request. Everything else goes to `DocView`.

## Task Commits

1. **Task 1 (tracer): a teammate follows /docs/tracker/architecture and reads the page**: `6f79c21` (feat)
2. **Task 2 (TDD): loading, failures, unknown paths and the title rule**
   - RED: `b62022e` (test)
   - GREEN: `3a3f387` (feat)

The tracer gate passed. The tracer `<verify>` (vitest paths, build, lint, contract) was re-run end to end before expanding.

## TDD Gate Compliance

- **RED** `b62022e`: 14 tests, 10 failing. Evidence: `05-04-red-evidence.json` + `05-04-red-junit.xml`. The classifier (`node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence`) returned `RED_EVIDENCE_OK`. Target: "DocView states > says it could not load the page on a 500, and Reload page fetches again". It failed because the Alert is missing (the Task 1 DocView renders nothing without data).
  - Semantic assessment: valid RED. All 10 failures are the planned new behaviours: the skeleton, the error, the 404 ×2, the path rule ×3, the synthesized title, and `document.title` ×2.
  - The 4 passes were already true at RED: the three tracer tests, plus the leading-h1 rule, since Task 1 synthesizes nothing.
- **GREEN** `3a3f387`: all 15 tests in the two files pass, and the full UI suite passes.
- **REFACTOR:** none needed.

## Files Created/Modified

- `ui/openapi-config.mjs`: adds the docs tag and extends the comment with the future docs handler names.
- `ui/src/shared/api/generated/trackerApi.ts`: regenerated, never hand-edited.
- `ui/src/shared/api/rtkApi.ts`: five new tag types.
- `ui/src/shared/const/router.ts`: `docs`, `docsPage`, and the three helpers.
- `ui/src/app/providers/router/AppRouter.tsx`: lazy `DocsPage` and a `PageFallback` Suspense wrapper.
- `ui/src/app/providers/router/AppRouter.test.tsx`: test for the member route on `/docs/tracker/architecture`.
- `ui/src/entities/Doc/*`: barrel, cache tags, type aliases.
- `ui/src/widgets/DocView/*`: `DocView`, `DocNotFound`, tests.
- `ui/src/pages/DocsPage/*`: page and landing, tests.
- `ui/src/shared/lib/hooks/useDocumentTitle.ts` (+ barrel export).

## Decisions Made

See `key-decisions` in the frontmatter. The main one: the synthesized title is a real h1 in the 24/600 style, not an h3.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] The synthesized title is an h1, not `Title level={3}`**
- **Found during:** Task 2
- **Issue:** `Title level={3}` renders an `<h3>`. UI-SPEC Contract 3 calls the title a "synthesized h1", and an h3 above the body's h2s breaks the heading outline (screen-reader navigation).
- **Fix:** `Title level={1}` restyled with `token.fontSizeHeading3`, 600, line height 1.3333 and margin `0 0 16px`. This matches the Markdown h1 exactly, still 24/600 and token-only.
- **Files modified:** `ui/src/widgets/DocView/DocView.tsx`
- **Commit:** `3a3f387`

**2. [Rule 2 - Missing functionality] `currentData` instead of `data`**
- **Found during:** Task 2
- **Issue:** RTK Query's `data` keeps the last result across arguments. Following a link from page A to page B would show A under B's URL until B loaded.
- **Fix:** `DocView` reads `currentData`.
- **Commit:** `3a3f387`

**3. [Rule 3 - Blocking/structure] Extra files: `shared/lib/hooks/useDocumentTitle.ts` and `AppRouter.test.tsx`**
- `document.title` is needed on two surfaces now (page, landing) and on more in later plans (search, editor), so it became one shared hook with restore-on-unmount.
- `AppRouter.test.tsx` gained a `/docs` route test, which the plan's flagged assumption anticipated. It also makes the `src/app/providers/router` verify path exercise the lazy route.
- **Commits:** `6f79c21`, `3a3f387`

**4. [Tooling] RED classifier invocation**
- `gsd_run` on PATH (`/opt/homebrew/bin/gsd_run`) is a different GSD install. Its classifier returned `zero_tests_discovered` for a JUnit report that the local `~/.claude/gsd-core` classifier parses as 14 tests (05-03's evidence gets the same result there).
- The RED run was repeated with `COLORS=false`, which keeps testing-library's ANSI DOM dumps out of the XML, and classified with `node ~/.claude/gsd-core/bin/gsd-tools.cjs`: `RED_EVIDENCE_OK`.
- **Later plans:** call `node ~/.claude/gsd-core/bin/gsd-tools.cjs` rather than `gsd_run`.

## Verification

- UI: `npm --prefix ui test`: **84 files, 1038 passed** (baseline 1022, +16). `npm --prefix ui run build`: green (a separate lazy chunk is emitted; the >500 kB main-chunk warning was already there). `npm --prefix ui run lint`: clean.
- Contract: `python -m src.export_openapi openapi.json`, then `codegen`, then `git diff --exit-code -- api/openapi.json` passes, and `useGetDocPageQuery` is in the generated client.
- API: not touched (the baseline of 2141 passed was not re-run; no `api/` file changed).
- Acceptance greps: all pass. `'docs'` is in the filter, the four tags are in rtkApi, `lazy(` is in AppRouter, RequireLead appears 0 times in DocsPage, all three helpers exist, no generated import in the widget or page, both copy strings are in `DocView.tsx`, `isValidDocPath` is in DocsPage, and there are no hex colors or `fontSize: 12`.

## Known Stubs

None. The landing is a flat link list by design until 05-05 replaces it with the grouped tree, and it shows no empty or error state of its own yet. 05-05 owns "No docs yet" and "Couldn't load the docs." for the tree.

## Threat Flags

None beyond the register:
- **T-05-17:** `isValidDocPath` runs before any request (tested with `Bad_Path`, five segments and `..`).
- **T-05-18:** titles render as React text (a test confirms `<b>` is not rendered), and bodies go only through the sanitised Markdown.
- **T-05-19:** 404 and 422 render the same `DocNotFound` as an invalid path.
- **T-05-SC:** no packages added, and `package-lock.json` is unchanged.

## Handoffs

- **05-05 (tree, sidebar, meta):**
  - Replace `DocsLanding` in `ui/src/pages/DocsPage/DocsPage.tsx` with the grouped tree, and add the tree load-error and empty states.
  - Put the column layout around `DocView` in the page. `DocView` itself is the 760px content column.
  - Meta, breadcrumb and banners go above the title inside `DocView`, in the order of Contract 3.
  - `useDocumentTitle` is at `@/shared/lib/hooks`.
- **05-06 (Copy link, outline, search, deep links):**
  - Pass `renderHeadingLink` in `DocView`'s `<Markdown>` call. The synthesized title must not get one.
  - Run the deep-link effect after `currentData` renders, with `decodeURIComponent(location.hash.slice(1))`.
  - `getRouteDocs(q)` already builds `/docs?q=`. Search lives on the `/docs` route, so `DocsPage` branches on `?q`.
- **05-08 (editor):**
  - `/docs/_new` currently reaches `DocNotFound`, because `_new` fails `isValidDocPath`. Branch on `splat === '_new'` before the path check.
  - Add the lead's "Create this page" to `DocNotFound` (valid, non-reserved paths only; `isReservedDocPath`). DocsPage's invalid-path branch must keep it hidden for invalid paths.
  - `getRouteNewDoc({ path, spec })` exists.
- **Any plan writing a doc:**
  - Invalidate `{type: 'Doc', id: path}` and `'DocTree'`. `DocHistory` and `DocComments` are declared but nothing provides them yet.

## User Setup Required

None.

## Next Phase Readiness

Ready for 05-05. No blockers.

## Self-Check: PASSED

All 10 created code/test files and both RED artifacts exist. Commits `6f79c21`, `b62022e` and `3a3f387` are ancestors of HEAD. Every acceptance grep of both tasks passes. DOCS-01 stays open in REQUIREMENTS.md because later Phase 5 plans also declare it.
