---
phase: 05-team-docs-and-architecture-space
plan: 03
subsystem: ui
status: complete
tags: [docs, markdown, react-markdown, rehype, slugger, anchors, links, csp, fixture]

requires:
  - phase: 05-team-docs-and-architecture-space
    plan: 01
    provides: "core/doc_outline.py: slug/Slugger, outline, read_bundle, strip_front_matter, rewrite_links, GITHUB_BLOB, PATH_RE, REPO_ROOTS"
provides:
  - "ui/src/shared/lib/docAnchor.ts: slugify, createSlugger, DOC_PATH_RE, DOC_PATH_MAX, REPO_ROOTS, isValidDocPath, isReservedDocPath, pathSlug"
  - "ui/src/shared/lib/docAnchor.cases.json: the shared server/browser anchor fixture (22 bundled files + 14 edge cases, 241 anchors)"
  - "ui/src/shared/ui/Markdown/rehypeHeadingIds.ts: rehypeHeadingIds (after rehype-sanitize) and hastText"
  - "Markdown props headingIds, renderHeadingLink(anchor, text), ticketHashRefs"
  - "Link rule in every Markdown mode: in-app router links for single-/ and exact-origin URLs, #anchor plain, http(s)/mailto new tab with noopener noreferrer, everything else no href"
  - "External images render as 'Image: alt|host' links; pre/table scroll boxes; overflow-wrap anywhere"
  - "api/src/tests/test_doc_outline.py: fixture parity, one case per bundled file, unique section anchors, every bundled link resolves"
affects: [05-04, 05-05, 05-06, 05-08, 05-09, 05-11, docs-page, ticket-doc-links]

actuals:
  tokens: 10700   # chars/4 over the added lines of the code diff (fixture JSON included; RED evidence artifacts excluded, ~7000 more)
  tasks: 2
  commits: 3
plan_head_before: fd850143da8aa0f5162e92a74017526a70aa3fcf
plan_head_after: 2e4eff0e20cf8e28c3c2127c7aa2cbb19d5d5cf0

tech-stack:
  added: []
  patterns:
    - "Heading ids are a rehype tree transform after rehype-sanitize with a fresh slugger per run, never slugger state in React render (StrictMode-safe)"
    - "One fixture JSON in ui/ read by both pytest and vitest keeps the two slugger ports identical"
    - "Markdown link targets decided once in inAppPath(): single leading / or exact window.location.origin"

key-files:
  created:
    - ui/src/shared/lib/docAnchor.ts
    - ui/src/shared/lib/docAnchor.test.ts
    - ui/src/shared/lib/docAnchor.cases.json
    - ui/src/shared/ui/Markdown/rehypeHeadingIds.ts
    - api/src/tests/test_doc_outline.py
    - .planning/phases/05-team-docs-and-architecture-space/05-03-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-03-red-junit.xml
  modified:
    - ui/src/shared/ui/Markdown/Markdown.tsx
    - ui/src/shared/ui/Markdown/Markdown.test.tsx
    - docs/pattern-library/backend-and-infra.md

key-decisions:
  - "Protocol-relative //host and /\\host hrefs are never router links and, having no http(s)/mailto scheme, render as plain text (no href); an absolute URL is in-app only when its origin equals window.location.origin exactly"
  - "The fixture stays static per the plan's flagged assumption: pytest checks one case per bundled file and the live files' anchors for uniqueness and link resolution, but a heading edit in a repo doc does not force a fixture regeneration"
  - "Docs-mode styling is applied as inline styles from theme.useToken() in the component overrides (no CSS file, no hex literals); pre/table scroll boxes and overflow-wrap apply in every mode"

patterns-established:
  - "shared/ui/Markdown stays layer-clean: the Copy link node comes in through renderHeadingLink; shared imports nothing above it"

requirements-completed: [DOCS-01]

coverage:
  - id: D1
    description: "Browser and server compute identical anchors for every heading of every bundled doc and the edge cases (duplicates + literal A-1, inline code/emphasis/link, image alt excluded, setext, fenced '# not a heading', Cyrillic with ё, →, /, &amp;, Ⓐ, h5/h6 counting toward duplicates, blockquote/list headings)"
    requirement: DOCS-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py#test_fixture_case_anchors_match_the_server"
        status: pass
      - kind: automated_ui
        ref: "ui/src/shared/lib/docAnchor.test.ts#docAnchor.cases.json: rendered heading ids equal the server anchors"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py#test_every_bundled_file_has_a_case"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py#test_section_anchors_are_unique_in_every_bundled_file"
        status: pass
    human_judgment: false
  - id: D2
    description: "Docs mode sets ids after sanitising (no user-content- prefix), tabIndex -1 and the renderHeadingLink slot on h1-h4; ticket/comment headings keep no id; a raw script is not rendered; fenced '#' lines produce no heading"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/shared/ui/Markdown/Markdown.test.tsx#Markdown docs mode"
        status: pass
    human_judgment: false
  - id: D3
    description: "Link rule in every mode: /docs and exact same-origin links are router links in the same tab; //host and external hosts never are; external http(s)/mailto open in a new tab with noopener noreferrer; #anchor plain; javascript: no href"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/shared/ui/Markdown/Markdown.test.tsx#Markdown link rule (every mode)"
        status: pass
    human_judgment: false
  - id: D4
    description: "ticketHashRefs false keeps #42 as text and still links UL-42; default links both"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/shared/ui/Markdown/Markdown.test.tsx#Markdown ticketHashRefs"
        status: pass
    human_judgment: false
  - id: D5
    description: "External images render as an 'Image: alt|host' new-tab link and no img (CSP unchanged); same-origin attachments render inline"
    requirement: DOCS-01
    verification:
      - kind: automated_ui
        ref: "ui/src/shared/ui/Markdown/Markdown.test.tsx#Markdown images"
        status: pass
    human_judgment: false
  - id: D6
    description: "Every link in every bundled repo doc resolves after rewrite_links (bundled page + existing anchor, /docs, own anchor, GitHub blob of an existing repo file, or external); the dead research_notes link is plain text (A5)"
    requirement: DOCS-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py#test_every_link_in_every_bundled_doc_resolves"
        status: pass
    human_judgment: false
  - id: D7
    description: "Backstops: no page side-scroll at 320/375px with backend-and-infra.md bash lines and ARCHITECTURE.md tables; a 300-char URL wraps; fenced '# 1. DB dump' gets no Copy link/outline entry; an external https image shows as a link with a quiet CSP sink"
    requirement: DOCS-01
    verification:
      - kind: manual_procedural
        ref: "/gsd-verify-work once the Docs page exists (05-04/05-05)"
        status: unknown
    human_judgment: true

duration: 12min
completed: 2026-11-08
---

# Phase 5 Plan 03: Slugger port, Markdown docs mode and the in-app link rule Summary

**A TypeScript port of the server slugger, held to the server by one fixture JSON that pytest and vitest both read; a `rehypeHeadingIds` plugin after rehype-sanitize; a docs mode for `shared/ui/Markdown`; and a link rule for every markdown surface. Under that rule, `/docs/…` links open in the app, external links open safely in a new tab, and external images never hit the CSP. A bundle-wide pytest check confirms every link in the repo docs resolves.**

## Performance

- **Duration:** about 12 min
- **Started:** 2026-11-08T14:16Z
- **Completed:** 2026-11-08T14:28Z
- **Tasks:** 2 (Task 1 tracer, Task 2 TDD)
- **Files:** 10 (5 new code/test files, 3 modified, 2 RED evidence artifacts)

## Accomplishments

- **`shared/lib/docAnchor.ts`:** `slugify` and `createSlugger` port `doc_outline.slug` and `Slugger` (same Unicode-category removal set and the same duplicate loop). The module also has `DOC_PATH_RE`, `DOC_PATH_MAX` and `REPO_ROOTS`, plus `isValidDocPath`, `isReservedDocPath` and `pathSlug`. `pathSlug` serves the 05-08 editor's path auto-follow; a Cyrillic title gives an empty slug.
- **`docAnchor.cases.json`:** 36 cases with 241 anchors. There is one case per bundled file, named by its relpath: 4 fixed files and 18 ADRs. Each holds the file's heading source lines, and the generator re-checked that `outline()` of the joined markdown equals the file's anchors. The 14 edge cases are the ones the plan lists, plus h5/h6 duplicate counting, headings inside a blockquote and a list, `_` kept, and punctuation with numbers. A throwaway script generated it from the real bundle; the script stays in the session scratchpad and is not committed.
- **`rehypeHeadingIds`:** runs after `rehypeSanitize` and uses a fresh slugger per run. It sets the id on h1-h6 from the descendant text nodes, so inline code counts and image alt does not. In docs mode the h1-h4 overrides render `id`, `tabIndex={-1}` and `renderHeadingLink(id, plainText)`.
- **Link rule (`inAppPath`):**
  - a single leading `/` (not `//` or `/\`), or an absolute http(s) URL whose origin is exactly `window.location.origin`, becomes a router `Link` to path + search + hash;
  - `#…` stays a plain anchor;
  - other http(s) and mailto links open in a new tab with `rel="noopener noreferrer"`;
  - anything else, `//host` included, renders only its children.
- **Images:** same-origin images render inline as before. Any other http(s) image becomes a new-tab link `Image: {alt or host}` with no `img` element, so the CSP stays `img-src 'self' blob:`.
- **`ticketHashRefs={false}`:** only `UL-n` autolinks (a separate `TICKET_KEY_RE`). The default keeps `TICKET_RE` unchanged.
- **Overflow, every mode:** `pre` has `overflow-x: auto` and `max-width: 100%`. Tables sit inside an `overflow-x: auto` div. Paragraphs, list items and the body use `overflow-wrap: anywhere`.
- **Docs typography:** applied only when `headingIds` is on, all through `theme.useToken()`:
  - h1 `fontSizeHeading3`/600, h2 `fontSizeLG`/600 with the `colorBorderSecondary` bottom border and 8px padding, h3 `fontSize`/600, h4 `fontSize`/600 in `colorTextSecondary`;
  - the UI-SPEC margins and `scroll-margin-top: 80px` on headings;
  - code blocks in `fontFamilyCode` at `fontSizeSM` on `colorFillTertiary`, with a border, `borderRadiusSM` and 16px padding;
  - table cells with `colorBorderSecondary` borders and `4px 8px` padding, header cells on `colorFillTertiary`;
  - blockquote with a 4px `colorBorder` bar and `colorTextSecondary` text;
  - `strong` at 600.

  The empty state's `#999` is now `colorTextTertiary`.
- **A5:** in `docs/pattern-library/backend-and-infra.md`, the `../research_notes/backend_stack_inventory.md` link is now its plain code text. Nothing else in the file changed.

## Task Commits

1. **Task 1 (tracer): docs-mode heading ids, slugger port, shared fixture:** `1a7a42c` (feat). The tracer gate re-ran its `<verify>` (UI paths, build, lint, the outline test, the full api suite, ruff), which passed. Expansion followed.
2. **Task 2 RED: failing tests for the link rule, images, scroll boxes and bundle link resolution:** `092ce74` (test)
3. **Task 2 GREEN: link rule, images, `ticketHashRefs`, docs typography, A5 fix:** `2e4eff0` (feat)

No REFACTOR was needed. The plan metadata goes into the docs commit that follows this SUMMARY.

## TDD Gate Compliance (Task 2)

- **RED:** `cd ui && NO_COLOR=1 FORCE_COLOR=0 npx vitest run src/shared/ui/Markdown/Markdown.test.tsx --reporter=junit --outputFile.junit=../.planning/…/05-03-red-junit.xml` exited 1: 10 failed, 19 passed.
  - **Target:** `Markdown link rule (every mode) > renders a /docs link as an in-app router link with no target`. It failed on `expect(element).not.toHaveAttribute("target")`.
  - **Classifier:** `gsd-tools check tdd-red-evidence` returned **RED_EVIDENCE_OK** (`target_test_failed`, junit). Evidence is in `05-03-red-evidence.json` and `05-03-red-junit.xml`.
  - **pytest side:** at RED, `test_every_link_in_every_bundled_doc_resolves[docs/pattern-library/backend-and-infra.md]` failed on the dead research_notes GitHub blob URL.
- **Semantic assessment:** this is a valid RED. The target ran and failed on its planned assertion, which caught the old always-new-tab rule; nothing failed in setup or import.
  - The other 9 failures are the other new behaviours.
  - The 19 passing tests were already true at RED: the existing autolinks, `javascript:` dropped by the sanitizer, mailto in a new tab, inline same-origin images, the raw script and fenced-heading cases, and the docs-mode ids from Task 1.
- **GREEN:** Markdown + `shared/lib` gave 8 files and 176 tests passed. `test_doc_outline.py` + `test_docs_read.py` gave 100 passed.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2141 passed**, 3 deselected. The baseline was 2060; this plan adds 81 tests in `test_doc_outline.py`. The 4 warnings were already there; the new file emits none.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `npm --prefix ui test`: **1022 passed**, 82 files. The baseline was 937; this plan adds 85 tests: 66 in `docAnchor.test.ts` (30 unit tests and 36 fixture renders) and 19 new Markdown tests.
- `npm --prefix ui run build`: clean (no `error TS`). `npm --prefix ui run lint`: clean.
- **Acceptance greps:** all four exports are found. The plugin order is `rehypeSanitize, rehypeHeadingIds`. These all print 0:
  - `user-content-` in the plugin;
  - `rehype-raw`/`rehypeRaw` in Markdown;
  - hex literals in Markdown;
  - `fontSize: 12`;
  - `](../research_notes` in backend-and-infra.md.

  `test_every_bundled_file_has_a_case` exists and passes. Both `noopener noreferrer` and `window.location.origin` are present.
- **Unchanged:** `ui/package.json`, `ui/package-lock.json`, `api/uv.lock` and `ui/nginx.conf` are untouched (no new dependency, same CSP). Alembic head is still 0013. The MCP server still has 25 tools. There was no route or schema change, so there was no codegen.

## Decisions Made

- `//host` and `/\host` never become router links. They also have no http(s) or mailto scheme, so they render as text with no href, following the plan's "anything else renders its children only".
- The fixture stays static, as the plan's flagged assumption says. I considered a stricter "case equals the live file" test and dropped it: it would force a fixture regeneration on every heading edit in a repo doc. The live files are still checked for unique anchors and resolving links.
- Docs styling is inline styles from tokens inside the overrides. The project has no markdown stylesheet, and adding one is out of scope.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Also refused `/\host` as an in-app path**
- **Found during:** Task 2 GREEN
- **Issue:** browsers read `/\evil.example` as `//evil.example`. The plan's rule only excludes `//`.
- **Fix:** `inAppPath` returns null when the second character is `/` or `\`. micromark already percent-encodes a markdown `\` in a destination, so this is defence in depth.
- **Files modified:** `ui/src/shared/ui/Markdown/Markdown.tsx`
- **Committed in:** `2e4eff0`

**2. [Rule 2 - Missing critical] An extra test that an external host with an in-app-looking path stays external**
- **Found during:** Task 2 GREEN
- **Fix:** I added `https://evil.example/docs/...` to the link-rule tests; it keeps `target="_blank"`.
- **Committed in:** `2e4eff0`

---

**Total deviations:** 2 auto-fixed hardening additions. **Impact:** no scope creep and no behaviour outside the plan's link rule.

## Not Done / Notes

- "The first heading of the body has no top margin" (UI-SPEC Typography) is not enforced inside `Markdown`. Inline styles cannot see sibling position. It matters little because h1 already has a 0 top margin and repo docs start with an h1. If ADR pages show a gap under the synthesized title, 05-04/05-05 can trim it in the DocView container (for example `& > .markdown-body > :first-child { margin-top: 0 }` through a token-driven style).
- `renderHeadingLink` is called only for h1-h4. h5/h6 get ids but no slot, which matches the server: only h1-h4 are sections.

## Known Stubs

None.

## Threat Flags

None. The surface is the one the threat register covers:
- **T-05-13:** sanitize first, no raw plugin, the script test.
- **T-05-14:** `inAppPath` with tests for `//evil`, `javascript:`, same-origin and external hosts.
- **T-05-15:** external images rendered as links, CSP unchanged.
- **T-05-16:** accepted; ids are slug characters only.
- **T-05-SC:** no packages added.

## Handoffs

- **05-04 / 05-05 (DocView, Docs page):** render bodies with `<Markdown headingIds ticketHashRefs={false} renderHeadingLink={(anchor, text) => <CopyLink …/>}>`.
  - The ids are raw slugs, Cyrillic unencoded. AntD `Anchor` hrefs must be `#${anchor}` unencoded. The deep-link effect must `decodeURIComponent(location.hash.slice(1))`; a router `Link` to a Cyrillic hash produces a percent-encoded href.
  - Headings have `tabIndex={-1}` for focus after a deep link and `scroll-margin-top: 80px`.
  - The Copy-link hover/opacity CSS belongs to the widget; Markdown only places the node after the heading text.
  - The first-heading margin note above applies.
- **05-08 (editor):** `pathSlug(title)` for the path auto-follow (Cyrillic → `''`, so fall back to manual entry). `isValidDocPath` and `isReservedDocPath` mirror the server's `PATH_RE` and `REPO_ROOTS`. The Preview tab should use the same docs-mode props.
- **05-11 (ticket Docs card) and any ticket/comment surface:** `/docs/...` links in ticket bodies and comments already open in the app (same tab). No change is needed there.
- **New ADR or bundled file:** `test_every_bundled_file_has_a_case` fails until a case named by its relpath is added to `docAnchor.cases.json`. The module docstring of `test_doc_outline.py` says how to build the case.
- **Docs pass (whichever plan owns ARCHITECTURE.md/CLAUDE.md updates):** add the Markdown link rule (in-app `/docs` links, external images as links) to the frontend notes if desired.

## User Setup Required

None.

## Next Phase Readiness

Ready for 05-04. No blockers.

## Self-Check: PASSED

All 5 created code/test files exist; commits 1a7a42c, 092ce74 and 2e4eff0 are ancestors of HEAD; every acceptance grep of both tasks passes; DOCS-01 stays open in REQUIREMENTS.md because later Phase 5 plans also declare it.

---
*Phase: 05-team-docs-and-architecture-space*
*Completed: 2026-11-08*
