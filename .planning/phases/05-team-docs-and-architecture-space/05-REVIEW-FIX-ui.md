---
phase: 05-team-docs-and-architecture-space
fixed_at: 2026-11-08T18:26:27Z
review_path:
  - .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-ui-shared.md
  - .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-ui-docs.md
iteration: 1
findings_in_scope: 34
fixed: 29
skipped: 5
status: partial
---

# Phase 5: Code Review Fix Report (UI)

**Fixed at:** 2026-11-08T18:26:27Z
**Source reviews:** `05-REVIEW-ui-shared.md` (1 critical, 9 warnings, 7 info), `05-REVIEW-ui-docs.md` (8 warnings, 9 info)
**Scope:** every Critical and Warning finding, plus the cheap and safe Info findings. The fixer owned `ui/` only.
**Iteration:** 1

**Summary:**
- Findings: 34 (1 critical, 17 warnings, 16 info)
- Fixed: 29. That is 17 of the 18 Critical/Warning findings (every one except ui-docs WR-06) and 12 Info findings, counting ui-shared IN-02 as partly fixed.
- Not fixed, with a disposition: 5. One is ui-docs WR-06, handed off because it needs an ADR rather than a code change. The other four are Info findings: ui-shared IN-05 and IN-06, and ui-docs IN-05 and IN-08.
- Gates were run in the main checkout, with no worktree. The caller had both fixers commit on `main`.
  - `npm --prefix ui test`: 93 files, 1317 tests, all passing. The baseline was 91 files and 1267 tests.
  - `npm --prefix ui run lint`: clean.
  - `npm --prefix ui run build`: passes. The existing chunk-size warning is unchanged.

Logic fixes are marked "fixed: requires human verification" where the change affects behaviour that the tests cannot fully prove in jsdom: scrolling, focus, and reload after a deploy.

## ui-shared (05-REVIEW-ui-shared.md)

| Finding | Status | Commit | Applied fix |
|---|---|---|---|
| CR-01 attachment links go to My work | fixed | 23ce4e7 | Router `<Link>` is used only when the path's first segment is an app route, using an allow-list built from `RoutePaths` (`docs`, `tickets`, `board`, ..., plus `/`). `/api/…`, `/mcp…` and every other same-origin path stay a plain same-tab `<a href>`, so the router no longer bounces them to My work. **Correction (R2 WR-01):** this alone did not make downloads work: the attachment route is Bearer-only and a plain link got a 401. Fixed in bdf42b3, see `05-REVIEW-FIX-R2-ui.md`. Tests cover an attachment link in a ticket body, in a comment-style list item, and in `/mcp` and unknown paths, and check the app routes too. |
| WR-01 same-origin `//host` open redirect | fixed | 23ce4e7 | The `//` and `/\` guard now runs on the parsed path of same-origin absolute URLs and of resolved relative references. Tests cover `${origin}//evil` and `/.//evil`. |
| WR-02 empty slug gives `id=""` and a broken Copy link | fixed | d2db1ca | `rehypeHeadingIds` still slugs every heading, so the counters stay aligned with the server's `-1`, but it sets no id for `''`. The link slot renders only for a non-empty id. `CopyHeadingLink` only replaces the hash when there is one. |
| WR-03 components rebuilt on every render remount headings | fixed: requires human verification | 830218f | The components now live at module scope and read the token, mode, ticket regex and `renderHeadingLink` from a context. DocView memoizes `renderHeadingLink`. A test checks that the heading and button nodes and the focus survive re-renders. |
| WR-04 linked badge gives nested `<a>` | fixed | 028f12b | An external image inside a link renders as text (through an `InLink` context), so the result is one link to the outer target. |
| WR-05 relative links and titles dropped | fixed | 23ce4e7 | Relative references resolve against `window.location.href`, the same way a browser resolves them, and then go through the same rule. `title` is kept on router, plain and external links. |
| WR-06 prototype-key folder label | fixed | 354bea4 | `Object.hasOwn` in `labelFor` (buildTree) and in `DocStatusTag`. Tests cover `constructor`, `toString`, `__proto__` and `hasOwnProperty` folders. |
| WR-07 `invalid_comment` has no copy | fixed | 85ebdcb | Added "A comment needs some text, up to 100,000 characters." The limit comes from the server's `COMMENT_MAX_CHARS = 100_000`; the review said 10,000. The DocComments add and edit forms already resolve errors through `errorMessage(getErrorCode(e))`, falling back to their own line only for unmapped codes. That changed after the 05-14 note. The tests now check that the mapped copy shows. |
| WR-08 no chunk-load recovery | fixed: requires human verification | 3638a69 | New `shared/lib/lazyWithRetry`. A failed dynamic import or preload reloads the page once. The last reload time is kept in `sessionStorage`, inside try/catch. A repeat within 30 s, or a storage that throws, rethrows to the boundary, so it cannot loop. `DocsPage` uses it. There are unit tests for the guard. |
| WR-09 footnotes broken, sr-only label visible | fixed | 028f12b | Links pass through `id`, `className`, `aria-*` and `data-*`. List items keep `id` and `className`. remark-rehype now uses `clobberPrefix: ''`: rehype-sanitize already adds `user-content-`, and with both the ids came out double-prefixed. Footnote hrefs get the same prefix. The footnotes section takes no docs anchor, and its `sr-only` label is visually hidden with no link slot, in docs and default mode. DocView does not report a `user-content-*` hash as a missing section. |
| IN-01 doc writes leave the ticket Docs card stale | fixed | 2388bc8 | Save (only when changed), archive and unarchive also invalidate `Ticket`. Only ticket queries that are mounted refetch. |
| IN-02 Copy link inside the heading; h5/h6 not focusable | partly fixed | 028f12b | Docs-mode h5 and h6 now have `tabIndex=-1`. Not changed: the Copy link button is still inside the heading, so the heading's accessible name includes "Copy link to …". Moving it out is a layout change against UI-SPEC Contract 5. |
| IN-03 app ids collide with heading ids | fixed | 88d1a78 | Same change as ui-docs IN-07, below. |
| IN-04 missing-link tooltip is hover-only | fixed | 88e7b6e | The tooltip now uses `trigger={['hover', 'focus']}`. |
| IN-05 "Create one" fails WCAG 2.5.3 | not fixed | – | The accessible name is prescribed by UI-SPEC line 357. Changing it needs a UI-SPEC change first (orchestrator or UI-SPEC owner). |
| IN-06 `\p{Cn}` makes anchors depend on the Unicode version | not fixed | – | The slugger is ported on both sides (`api/src/core/doc_outline.py` and `ui/src/shared/lib/docAnchor.ts`) and checked against the shared fixture, so changing only the UI port would break anchor parity. Handoff: change both ports together and bump `OUTLINE_VERSION`, or record the accepted drift. |
| IN-07 dead `'docs'` invalidations | fixed | 2409bab | Removed `'docs'` from the create, save, archive and unarchive invalidations. The comment now says a new docs query needs its own `providesTags` entry. `'docs'` stays in `tagTypes` because the generated client references it. |

## ui-docs (05-REVIEW-ui-docs.md)

| Finding | Status | Commit | Applied fix |
|---|---|---|---|
| WR-01 DocView not keyed by path | fixed | 7c1c750 | `<DocView key={path}>`. The Linked from and Comments sections are keyed by `page.id` and read `currentData`. A test types a comment on page B, goes back to the cached page A, and checks the form is empty; that test failed before the fix. |
| WR-02 no scroll reset on navigation | fixed: requires human verification | 3f8420b | Opening another page scrolls the window to the top. That happens when the page has no hash, or when the hash's heading is not on the page. The test setup stubs jsdom's unimplemented `window.scrollTo`. |
| WR-03 refetch moves scroll and focus | fixed: requires human verification | 3f8420b | The jump and focus effect runs once per navigation (router key, page path and shown version), tracked in a ref. A refetch with a new version re-jumps nothing. A test covers this using a tag invalidation. |
| WR-04 Archive offered on an archived page | fixed | f9e91c2 | The More menu is hidden when `page.archived` is true, so the page shows only Unarchive. |
| WR-05 Content textarea unlabelled | fixed | c430284 | `MarkdownEditor` takes an optional `id` (default `undefined`) on the TextArea and on Mentions. DocEditor passes `ids.body`. A test finds the field with `getByLabelText('Content')` in create and in edit mode. |
| WR-06 feature-to-feature `MarkdownEditor` imports | handoff (not fixed in code) | – | As instructed, `MarkdownEditor` was not moved. The precedents are EditTicket and CommentForm. An ADR (plus a note in `docs/pattern-library/frontend.md`) is needed to record `features/* → features/MarkdownEditor` as the accepted exception. `docs/` belongs to the API fixer and orchestrator, so this is a handoff to the orchestrator. |
| WR-07 missing-section notice goes stale after replaceState | fixed | 440ba67 | New `replaceHash()` in `widgets/DocView/lib/outline.ts`: `replaceState` plus a `hashchange` event. The outline and Copy link use it. DocView keeps the address bar's hash in state: it resets on every navigation and updates on `hashchange`, including native `#anchor` clicks. The notice and its closed-for key come from that hash. Tests cover an outline click that clears a stale notice, and a `hashchange` that shows one. |
| WR-08 stale save flow | fixed | 75cb6dc | Save page is disabled while the stale banner shows. Copy my text copies the title, spec labels, change note and body. Reload page asks "Discard your changes?" first when the form is dirty. |
| IN-01 long paths in `Text code` | fixed | 88d1a78 (404), 420fe57 (editor) | Added `overflowWrap: 'anywhere'`. The DocView half went into the IN-07 commit because both touched the same file. |
| IN-02 VersionBanner hardcodes tag shapes | fixed | 0c17919 | `refreshDocPage(page)` now sits next to the tag scheme in `entities/Doc/api/cacheTags.ts`, exported from the barrel. VersionBanner dispatches it. |
| IN-03 h1 detection misses forms | fixed | cba0989 | A CommonMark-aware first-line check: ATX with a space, a tab or bare `#`, up to 3 leading spaces, setext `===`, and leading blank lines. Indented-code and fenced `# lines` and `#hashtag` text do not count. The server's sections were not used: they carry no line positions, so they cannot show that no text comes before the h1. |
| IN-04 unused barrel exports | fixed | ecd3427 | Removed `NewPageButton` from the DocsTree barrel, and `DocFormValues` and `NewDocPrefill` from the EditDoc barrel. |
| IN-05 duplicate member `?version` filter | not fixed (kept deliberately) | – | Defence in depth if DocView gets a second caller. The review calls it a judgment call. |
| IN-06 focus lost after Stop editing | fixed | 43e5ec9 | Closing the editor (Stop editing, No changes to save, or a save) focuses the Edit button again when it remounts. |
| IN-07 server anchors collide with app ids | fixed | 88d1a78 | The app's ids are now `doc:comments:<id>` and `doc:linked-from:<id>`; the slugger drops `:`. `jumpToHeading` matches the exact id inside `[data-doc-body]` or the given scope, without building a selector, so a heading slugged `root` still works. There are unit tests. |
| IN-08 Enter in the tree does nothing | not fixed | – | Wiring `onSelect` to navigate would run together with the inner `<Link>` click and push two history entries. Picking one focus model (the tree's keys or the inner links) is an a11y design decision for UI-SPEC. |
| IN-09 drawers stay open across navigation | fixed | 9857150 | Both drawers reset when `splat` changes, adjusted during render. There is a test. |

## Handoffs

1. **ui-docs WR-06 (orchestrator):** write an ADR, and a `docs/pattern-library/frontend.md` note, that accepts `features/{EditDoc,DocComments,EditTicket,CommentForm} → features/MarkdownEditor` as the one allowed same-layer import. The other option is to plan moving MarkdownEditor to `shared/ui` with an injected mentions source.
2. **ui-shared IN-06 (API fixer / orchestrator):** decide whether `\p{Cn}` stays in the slugger. Any change must land in `api/src/core/doc_outline.py` and `ui/src/shared/lib/docAnchor.ts` together, with a fixture case and an `OUTLINE_VERSION` bump.
3. **ui-shared IN-05 (UI-SPEC owner):** change the prescribed accessible name in UI-SPEC line 357 so it starts with the visible "Create one". The UI change after that is one line in `widgets/TeamView/SpecProgressPanel.tsx`.

---

_Fixed: 2026-11-08T18:26:27Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
