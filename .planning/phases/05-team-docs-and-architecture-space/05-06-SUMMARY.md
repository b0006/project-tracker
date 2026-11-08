---
phase: 05-team-docs-and-architecture-space
plan: 06
subsystem: docs-search-and-deep-links
tags: [docs, fts5, search, sqlite, fastapi, react, antd, anchor, deep-links, a11y]
status: complete

requires:
  - phase: 05-01
    provides: "doc_sections + doc_sections_fts (heading, text; C0 controls stripped), docs_service.visible_clause, DocPage.archived_at"
  - phase: 05-02
    provides: "repo pages can be archived (archived_at); their sections stay, so readers filter"
  - phase: 05-03
    provides: "Markdown headingIds + renderHeadingLink(anchor, text); headings tabIndex -1, scroll-margin-top 80"
  - phase: 05-05
    provides: "DocsPage layout (tree column, Pages drawer), DocMeta banners, LeadOnlyTag, getRouteDoc/getRouteDocs"
provides:
  - "docs_service.DocHit + search_docs(db, *, actor, q, limit): FTS5 MATCH (fts_escape + prefix * on 3+ char terms), bm25(5,1), snippet with U+0002/U+0003, visible_clause + archived_at IS NULL in one query"
  - "GET /api/v1/docs/search?q=(1..200)&limit=(1..50, default 20) -> DocSearchResponse {q, hits: DocSearchHit[]} (handler search_docs, generated useSearchDocsQuery, tag-less via enhanceEndpoints)"
  - "widgets/DocView DocSearchResults {q}: heading, polite count line, rows (deep link, page/path line, 2-line snippet with mark), Lead only tag, limit line, empty/loading/error/too-short states"
  - "widgets/DocView DocOutline {sections, onNavigate?}: nav 'On this page', AntD Anchor of h2/h3 (h3 nested), instant jump + focus + replaceState hash"
  - "widgets/DocView hasOutline(sections), jumpToHeading(anchor, within?) (lib/outline.ts)"
  - "DocView: Copy link button in every h1-h4 (CopyHeadingLink), the hash effect (decode, scroll, focus), the missing-section notice among DocMeta's banners, title focus on page open"
  - "DocsPage: the toolbar on every Docs route (form role=search, Esc/clear return to the start), /docs?q= results, the 200px outline column from xl, On this page button + right drawer below xl"
affects: [05-07, 05-08, 05-09, 05-10, 05-11, 05-12, 05-14, docs-page, mcp-docs-search]

actuals:
  tokens: 16300   # chars/4 over the added lines of the code diff incl. api/openapi.json and the generated client (RED evidence artifacts excluded, ~31000 more)
  tasks: 2
  commits: 3
plan_head_before: 64211def2c838aac6e4b31b0069152b4cb8d66d8
plan_head_after: 799587ee71208bf085e7bd2a3df809e2167c3231

tech-stack:
  added: []
  patterns:
    - "FTS5 from the ORM: a Core `table('doc_sections_fts', column('rowid'))` for the join and `literal_column('doc_sections_fts')` for MATCH, snippet() and bm25(), so visible_clause(actor) stays one ORM expression in the same WHERE"
    - "Snippet highlighting by control-character split into React text and <mark>; no HTML is ever parsed"
    - "One toolbar instance across every Docs route (DocsPage owns the drawers), so focus stays in the search field after Enter; the field follows ?q= by adjusting state during render, not in an effect"
    - "The missing-section notice is derived at render from the server's sections (no setState in an effect, react-hooks/set-state-in-effect); the effect only scrolls and focuses"
    - "Instant outline jumps: Anchor onClick preventDefault + scrollIntoView + focus + replaceState, so AntD's 450ms animated scroll has no distance left"

key-files:
  created:
    - api/src/tests/test_docs_search.py
    - ui/src/widgets/DocView/DocSearchResults.tsx
    - ui/src/widgets/DocView/DocOutline.tsx
    - ui/src/widgets/DocView/DocView.css
    - ui/src/widgets/DocView/lib/outline.ts
    - .planning/phases/05-team-docs-and-architecture-space/05-06-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-06-red-junit.xml
  modified:
    - api/src/services/docs_service.py
    - api/src/api/v1/docs.py
    - api/src/schemas/doc.py
    - api/src/schemas/__init__.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/model/types.ts
    - ui/src/entities/Doc/api/cacheTags.ts
    - ui/src/widgets/DocView/index.ts
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/pages/DocsPage/DocsPage.test.tsx

key-decisions:
  - "Search terms with no letter or digit (e.g. `*`, `(((`, `\"\"\"`) are dropped before MATCH: they tokenize to nothing, and an empty or prefix-only phrase is where FTS5 syntax errors come from. A query of only such terms returns no hits."
  - "Ranking ties break by page path, then section position, so results are stable."
  - "The response echoes q trimmed; a q under 2 characters after trimming is 200 with no hits (the 422 is only for an empty or >200-character q)."
  - "Search results are tag-less (searchDocs providesTags: []), per UI-SPEC Contract 7: a docs write never refetches a result list."
  - "The missing-section notice compares the decoded hash with the server's sections (h1-h4), the canonical anchors; a malformed escape shows nothing. A hash naming an h5/h6 would show the notice while still scrolling to it (h5/h6 are not sections)."
  - "Copy link sets the hash before writing the clipboard, so a refused clipboard still leaves the link in the address bar. The hash is set with history.replaceState keeping history.state (React Router's entry key)."
  - "The toolbar shows on every Docs route, including the landing, search and the 404. The Pages button stays page-only below md; On this page shows only on a page with h2/h3 below xl."
  - "After an outline click in the drawer, focus goes to the heading (deferred past the drawer's own focus return), since that is a deep link (U34); the tree drawer keeps the page-title focus."
  - "Heading accessible names now end with the Copy link button's label ('Data model Copy link to Data model'), as in GitHub's permalink pattern; tests query headings by prefix."

requirements-completed: []

duration: ~25 min (search slice to outline GREEN)
completed: 2026-11-08
---

# Phase 5 Plan 06: Docs search, outline, Copy link and deep links Summary

**A teammate can now search the docs in English or Russian ("refresh", «отчёт» finds «отчёта») and get highlighted section hits from pages they may read. Each hit opens the exact heading. Every h1-h4 has a Copy link that survives any paste target, "On this page" follows the page, and a deep link lands on its heading or says the section is gone.**

## Performance

- Duration: about 25 minutes
- Tasks: 2 (1 tracer, 1 TDD)
- Files: 7 created, 14 modified

## Accomplishments

- **Search service and route (D-10, D-19, A4).** `docs_service.search_docs` reuses `search_service.fts_escape` and adds a trailing `*` to every quoted term of 3+ characters. It runs one select over `doc_sections_fts` joined to `doc_sections` and `doc_pages`. The MATCH is a bound parameter, and `archived_at IS NULL` and `visible_clause(actor)` are in the same WHERE. Results are ordered by `bm25(doc_sections_fts, 5.0, 1.0)`, and the snippet comes from `snippet(doc_sections_fts, -1, char(2), char(3), '…', 12)`. `GET /api/v1/docs/search` caps `q` at 200 characters and `limit` at 1-50 (default 20).
- **Results UI.** `DocSearchResults` shows "Results for “q”" with a polite `{n} sections` count line. Each row has:
  - the heading (or the page title for a top-of-page hit), linking to `/docs/<path>#<encoded anchor>`;
  - a 12px `{page title} · /docs/<path>` line;
  - the snippet, clamped to two lines, with the matches in `<mark>` (`colorWarningBg`);
  - **Lead only** on hits from lead pages.

  It also has the limit line and the empty, loading (3-row skeleton), error (**Search again**) and too-short states.
- **Toolbar.** `form role="search"` holds a visually hidden **Search docs** label and an `Input.Search` that shows `?q=`. Enter with 2+ characters navigates to `/docs?q=…` and remembers where the search started. A refined search keeps that starting point. Clear or Esc goes back to it. Under 2 characters, nothing is sent and the field says "Type at least 2 characters." From `md` it is one row with the field at max 400px; below `md` the field has its own row.
- **Copy link (D-08).** Every h1-h4 gets a `LinkOutlined` text button inside the heading, with `aria-label` "Copy link to {heading}" and the tooltip "Copy link". It is hidden until its heading is hovered or the button is focused, always visible under `hover: none`, and 32px below `md`. A click sets the hash with `replaceState` and copies `origin + /docs/<path>#<encodeURIComponent(anchor)>`, then shows the success or failure toast.
- **Deep links.** After the body renders, and on every hash change, `decodeURIComponent(hash)` (in a try/catch) → `getElementById` inside the content column → `scrollIntoView()` (instant) → focus. A hash that names no section shows the closable info notice among DocMeta's banners. A page opened without a hash focuses its title.
- **Outline (D-16).** `DocOutline` is `nav aria-label="On this page"` with the 12px label and an AntD `Anchor` (`affix={false}`, `targetOffset={80}`, `replace`). Its items are the h2 sections with their h3 sections nested, and the hrefs are unencoded. From `xl` it is a 200px sticky right column (`top: 88px`, `max-height: calc(100vh - 112px)`). Below `xl` an **On this page** button (`ProfileOutlined`) opens a right `Drawer size={320}`, which closes on a click. There is no outline on the landing, on search, or on pages without h2/h3.

## Task Commits

1. **Task 1 (tracer): docs search end to end:** `c9f0526` (feat)
2. **Task 2 RED: failing tests for Copy link, deep links, outline, title focus:** `4e1ab7d` (test)
3. **Task 2 GREEN: DocOutline, Copy link, hash effect, outline column/drawer:** `799587e` (feat)

## TDD Gate Compliance

- **RED** `4e1ab7d`: 60 tests in DocView and DocsPage, 12 of them failing, all on planned assertions:
  - Copy link x4: the button per heading, the tooltip, copy + hash + toast, the refused clipboard.
  - Deep links x3: the Cyrillic hash scroll and focus, the missing-section notice, the title focus.
  - Outline x5: the xl column, the instant jump, the md-xl drawer, the phone button row, the focus after tree navigation.

  The target `DocView Copy link > copies the absolute, percent-encoded link, sets the hash and says so` failed on `Unable to find role="button" and name "Copy link to 1. Получите личный токен"`. `node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence` returned `RED_EVIDENCE_OK`, and the evidence is in `05-06-red-evidence.json` / `05-06-red-junit.xml`. The tests that already passed in RED are the negative cases that already held (no outline on the landing, search or flat pages; a malformed hash does nothing).
- **GREEN** `799587e`: all 60 pass, and so does the full UI suite.
- **REFACTOR:** none needed. The helpers went into `lib/outline.ts` within GREEN, because `react-refresh/only-export-components` forbids non-component exports from `.tsx`.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2164 passed**, 3 deselected (baseline 2141; +21 in `test_docs_search.py`, +2 from the route matrices that pick up the new GET route).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- The OpenAPI export and codegen were committed with Task 1, and `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated` is clean.
- `npm --prefix ui test`: **1119 passed** (87 files; baseline 1091).
- `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: no `error TS`, built.
- Acceptance greps all hit:
  - `async def search_docs` and `fts_escape` in docs_service;
  - `"/search"` and `le=50` in docs.py;
  - `useSearchDocsQuery` in the generated client and the entity barrel;
  - `role="search"` in DocsPage;
  - `decodeURIComponent` and `replaceState` in DocView, plus the missing-section copy;
  - `targetOffset={80}` in DocOutline.

  `grep -rn innerHTML ui/src/widgets/DocView` and `grep -c "'smooth'" DocView.tsx` both come back empty (0).
- Alembic head stays 0013 and MCP stays at 25 tools (no migration, no tool added).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `'"""'` and other punctuation-only terms**
- **Found during:** Task 1
- **Issue:** `fts_escape` leaves `""` or `"*"` phrases, and with the prefix `*` on 3+ characters, `"((("*` becomes a prefix on an empty phrase. That is exactly the FTS syntax error D-10 forbids.
- **Fix:** `_match_expression` drops terms that contain no letter or digit before adding prefixes. Tests cover `"foo" OR (bar`, `*`, `NEAR(`, `NEAR(refresh worker)`, `"""`, `a AND`, `-x`, `(((` and `^refresh`.
- **Commit:** `c9f0526`

**2. [Rule 1 - Bug] The missing-section notice is derived, not set in an effect**
- **Found during:** Task 2
- **Issue:** The plan's "no element → the Alert" needs `setState` inside the hash effect, which `react-hooks/set-state-in-effect` rejects as a lint error.
- **Fix:** The notice compares the decoded hash with the server's `sections` at render. Those are the canonical anchors, and 05-03's fixture proves the body ids match them. The effect only scrolls and focuses. Closing the notice is stored per page and hash.
- **Commit:** `799587e`

**3. [Rule 1 - Bug] AntD `Alert` object `closable` without `closeIcon` renders no close button (antd 6.3.6)**
- **Fix:** `closable` plus `onClose`.
- **Commit:** `799587e`

**4. [Rule 2 - Correctness] Instant outline scrolling**
- **Issue:** AntD `Anchor` always runs its own 450ms animated scroll, which contradicts UI-SPEC Contract 14 ("scrolling to anchors is instant").
- **Fix:** The outline's `onClick` prevents the default, jumps with `scrollIntoView()`, focuses the heading and sets the hash with `replaceState`. AntD's animation then starts and ends at the same place.
- **Commit:** `799587e`

**5. [Test-only] Heading name queries**
- **Issue:** The Copy link button sits inside the heading (05-03's slot), so a heading's accessible name now includes "Copy link to …".
- **Fix:** The existing DocsPage/DocView tests query h2 headings by prefix (`/^Data model/`). One Esc-return assertion uses `findByText(…, { selector: 'h2' }, { timeout: 3000 })`. It flaked twice under load with the default 1s, while the page refetched from the cache.
- **Commit:** `4e1ab7d`

**Total deviations:** 4 auto-fixed (3 bugs, 1 correctness) plus 1 test adjustment. **Impact:** no scope change.

## Threat Flags

None. The only new surface is `GET /api/v1/docs/search`, which is in the plan's threat model:
- T-05-23: escaped terms and a bound MATCH, with syntax tests.
- T-05-24: visibility and archive filters in the same query, with member/lead and archived tests.
- T-05-25: React-text snippets, with an XSS test for `<img onerror>`, `<script>` and `<b>`.
- T-05-26: the `q`/`limit` caps, Enter-only search and the 2-character minimum.
- T-05-27: the decode runs in try/catch, and only an existing element inside the content column gets focus.
- T-05-SC: no package added.

## Known Stubs

None.

## Backstops (verify time, by hand on the dev stack or the live box)

- Copy the link to «1. Получите личный токен» on `/docs/guides/mcp-setup` and open it in a new tab. It should land on that heading below the header. The unit test covers the encoded-hash path in jsdom.
- A cold load of `/docs/tracker/architecture#data-model` should land on the heading after the lazy chunk and the body render.
- A title and a snippet holding `<img onerror>` should render as text (covered by the DocsPage XSS test). A body `<script>` should be dropped (rehype-sanitize, 05-03).
- In a real browser: hover shows the Copy link button, keyboard Tab reaches it, and on a touch device it is always visible.

## Handoffs

- **05-09 (versions):** the outline should use the version's sections while `?version=n` is shown (UI-SPEC Contract 6). `DocsPage` reads `useGetDocPageQuery({ path })` for the outline; switch it to the version response there. The missing-section notice in `DocView` checks `page.sections`, so pass the version's sections too.
- **05-09 / 05-10 (banners):** DocMeta's banner order is now Breadcrumb → missing section → superseded. Put the archived and version banners before the missing-section one (Contract 3 order: archived / version / missing section / superseded).
- **05-12 (MCP search over docs):** call `docs_service.search_docs(db, actor=…, q=…, limit=…)`. `DocHit.snippet` carries U+0002/U+0003, so replace them before `untrusted()` wrapping (Pitfall 11). An empty `anchor` means the top of the page.
- **05-14 (ARCHITECTURE "Known gaps"):** there is no ё/е folding, because FTS5 `unicode61` does not fold it. Prefix terms only cover inflection: `отчет` does not find `отчёт`. Punctuation-only terms are dropped.
- **05-08 (editor) / any page writer:** search results are tag-less, so nothing needs invalidating for search after a save.
- **Any new Docs route:** the toolbar is rendered by `DocsPage` above every body, and drawers live in `DocsPage`. Add buttons through `DocsToolbar`'s `actions`.

## User Setup Required

None.

## Self-Check: PASSED

- All 7 created files exist on disk.
- `c9f0526`, `4e1ab7d` and `799587e` are ancestors of HEAD.
- `git rev-list --count 64211de..HEAD` = 3, before this docs commit.
- DOCS-01 stays open in REQUIREMENTS.md, because later Phase 5 plans also declare it.
