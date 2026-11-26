---
phase: 11-db-schema-view
plan: 01
subsystem: ui/shared (Markdown renderer), ui dependencies
status: complete
tags: [mermaid, markdown, diagrams, csp, supply-chain, lazy-chunk, dark-mode]
requires: []
provides:
  - "mermaid 12.2.0, exact pin, installed with --before=2026-10-31"
  - "shared/ui/Markdown/mermaidLoader: MERMAID_MAX_CHARS, RENDER_DEBOUNCE_MS, mermaidConfig(dark), isDarkColor, loadMermaid, nextDiagramId, MermaidLoadError, __setMermaidImporterForTests, __resetMermaidForTests"
  - "shared/ui/Markdown/MermaidBlock: lazy, debounced, stale-safe diagram with loading, rendered (+ Show source), render / load / size fallbacks"
  - "Markdown MdPre: mermaidSource(node) hands a ```mermaid fence (any case) to MermaidBlock in every mode"
  - "mermaid.contract.test.ts: the real-parser contract file 11-05 extends with the generator's goldens"
affects: [11-05 (the generated page renders through this; adds goldens to mermaid.contract.test.ts), 11-07 (docs describe the renderer), 11-08 (UAT: the browser human-check below)]
tech-stack:
  added: ["mermaid 12.2.0 (exact; 116 lock entries added or changed, all published on or before 2026-10-31, none with an install script)"]
  patterns: ["one memoised dynamic import behind a test seam; a failed import clears the memo", "debounce in an effect keyed on [source, dark] with a live flag that drops stale results", "dark mode derived from antd's colorBgContainer (shared/ui never reads app/ theme context)", "size cap derived during render, so no synchronous setState in an effect"]
key-files:
  created:
    - ui/src/shared/ui/Markdown/mermaidLoader.ts
    - ui/src/shared/ui/Markdown/MermaidBlock.tsx
    - ui/src/shared/ui/Markdown/MermaidBlock.test.tsx
    - ui/src/shared/ui/Markdown/mermaidLoader.test.ts
    - ui/src/shared/ui/Markdown/mermaid.contract.test.ts
  modified:
    - ui/src/shared/ui/Markdown/Markdown.tsx
    - ui/src/shared/ui/Markdown/Markdown.css
    - ui/package.json
    - ui/package-lock.json
decisions:
  - "Package gate (Task 1): the lead answered \"approved\" in chat on 2026-11-14 to installing mermaid@12.2.0, exact pin, with --before=2026-10-31, ~117 packages, no install scripts, lazy chunk, CSP unchanged; the install matched every point"
  - "The diagram box (role img, name Diagram) and the Show source details are siblings, so the source stays reachable to screen readers (children of role img are presentational)"
  - "While a new source or theme re-renders, the previous SVG (or failure note) stays on screen until the new result arrives; only the first render shows the busy box"
  - "The size cap is derived in render (tooLarge), never set in the effect, which keeps eslint-plugin-react-hooks 7's set-state-in-effect rule clean"
  - "isDarkColor uses WCAG relative luminance < 0.5 as the plan says, and also reads #rgba; antd's light #ffffff and dark #141414 / #2e2e2e land on the right side"
metrics:
  duration: "~9 min (21:08-21:17 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 80000
  tasks: 3
actuals:
  tokens: 20758    # chars/4 over the realized diff: 6,347 source + tests + package.json, 14,411 package-lock.json
  tasks: 3
  commits: 3
plan_head_before: f5bdcadfb100adc3c04abf823201da6e9c220f9d
plan_head_after: 1b02e5b60c8b52f4f4aab0a06a5e559c09b56460
---

# Phase 11 Plan 01: Mermaid in the shared Markdown renderer Summary

A ` ```mermaid ` fence now renders as a diagram on every Markdown surface (Docs pages, ticket bodies, comments, dailies, agendas). mermaid 12.2.0 is pinned exactly and loaded lazily from its own chunks. It runs in strict mode with HTML labels off, on dagre and the classic look, and its ten-key secure list blocks directives from loosening the config. Light and dark follow the antd theme. The box scrolls sideways at 320 px, the source sits under the diagram, and render, load and size failures show the code block with one line saying why. The CSP is unchanged.

## Package gate (Task 1, T-11-SC)

- **Approval:** the lead answered "approved" in chat on 2026-11-14 to this exact question: install mermaid@12.2.0 with an exact pin and `--before=2026-10-31`, so every transitive package is older than 14 days (~117 packages, no install scripts, lazy chunk, CSP unchanged).
- **Registry facts checked before the install:** `mermaid@12.2.0` was published 2026-10-13T08:42:16Z from `git+https://github.com/mermaid-js/mermaid.git`, with engines `node >=22.12.0`. It has no `preinstall`, `install`, `postinstall` or `prepare` script. 12.3.0 (2026-11-03) is too young and was not installed.
- **Install:** ran `npm install --save-exact mermaid@12.2.0 --before=2026-10-31` from `ui/`. `ui/package.json` now has `"mermaid": "12.2.0"` with no range character. `npm ls mermaid dompurify --package-lock-only` resolves `mermaid@12.2.0` and `dompurify@3.4.17` (3.4.18 is from 2026-11-14 and was not installed).
- **Lockfile age check:** I compared the lock against `git show HEAD:ui/package-lock.json` with a throwaway scratchpad script. The install added or changed 116 entries and removed none. Two of them changed the version of a top-level package that was already there, and both stay inside their ranges: `dayjs` 1.11.20 → 1.11.23 (2026-08-17) and `tinyexec` 1.1.1 → 1.3.1 (2026-09-03). RESEARCH expected npm to nest these, but it hoisted the new versions instead. I checked every entry with `npm view <name>@<version> time[<version>]`. All 116 were published on or before 2026-10-31; the newest is es-toolkit 1.53.1 (2026-10-30). None has `hasInstallScript` in the lock, and none declares a preinstall, install or postinstall script on the registry. The only install scripts in the lock are esbuild 0.27.7 and fsevents 2.3.3, which HEAD's lock already had.
- **Audit:** `npm audit` reports the same 22 advisories before the install (HEAD's lock) and after it. Nothing new comes from the mermaid tree.

Every added or changed lock entry with its publish date (UTC day):

@antfu/install-pkg@2.1.0 2026-09-15; @braintree/sanitize-url@7.1.2 2026-01-29; @chevrotain/cst-dts-gen@13.2.0 2026-08-01; @chevrotain/gast@13.2.0 2026-08-01; @chevrotain/regexp-to-ast@13.2.0 2026-08-01; @chevrotain/types@13.2.0 2026-08-01; @chevrotain/utils@13.2.0 2026-08-01; @iconify/types@2.0.0 2022-09-08; @iconify/utils@3.1.7 2026-09-06; @mermaid-js/parser@2.0.1 2026-10-02; @types/d3@7.4.3 2023-11-07; @types/d3-array@3.2.2 2025-09-12; @types/d3-axis@3.0.6 2023-11-07; @types/d3-brush@3.0.6 2023-11-07; @types/d3-chord@3.0.6 2023-11-07; @types/d3-color@3.1.3 2023-11-07; @types/d3-contour@3.0.6 2023-11-07; @types/d3-delaunay@6.0.4 2023-11-07; @types/d3-dispatch@3.0.7 2025-07-30; @types/d3-drag@3.0.7 2023-11-07; @types/d3-dsv@3.0.7 2023-11-07; @types/d3-ease@3.0.2 2023-11-07; @types/d3-fetch@3.0.7 2023-11-07; @types/d3-force@3.0.10 2024-06-17; @types/d3-format@3.0.4 2023-11-07; @types/d3-geo@3.1.1 2026-07-31; @types/d3-hierarchy@3.1.7 2024-03-18; @types/d3-interpolate@3.0.4 2023-11-07; @types/d3-path@3.1.1 2025-02-04; @types/d3-polygon@3.0.2 2023-11-07; @types/d3-quadtree@3.0.6 2023-11-22; @types/d3-random@3.0.4 2026-07-02; @types/d3-scale@4.0.9 2025-02-05; @types/d3-scale-chromatic@3.1.0 2024-11-27; @types/d3-selection@3.0.12 2026-09-14; @types/d3-shape@3.2.0 2026-08-21; @types/d3-time@3.0.4 2024-11-25; @types/d3-time-format@4.0.3 2023-11-07; @types/d3-timer@3.0.2 2023-11-07; @types/d3-transition@3.0.9 2024-10-07; @types/d3-zoom@3.0.9 2026-09-29; @types/geojson@7946.0.16 2025-01-23; @types/trusted-types@2.0.7 2023-11-21; @upsetjs/venn.js@2.0.0 2024-11-17; chevrotain@13.2.0 2026-08-01; commander@15.0.0 2026-05-29; commander@7.2.0 2021-03-21; cose-base@1.0.3 2020-05-19; cose-base@2.2.0 2023-01-17; cytoscape@3.34.4 2026-10-15; cytoscape-cose-bilkent@4.1.0 2019-09-09; cytoscape-fcose@2.2.0 2023-01-17; d3@7.9.0 2024-03-12; d3-array@2.12.1 2021-03-24; d3-array@3.2.4 2023-05-30; d3-axis@3.0.0 2021-06-09; d3-brush@3.0.0 2021-06-10; d3-chord@3.0.1 2021-06-05; d3-color@3.1.0 2022-03-28; d3-contour@4.0.2 2023-01-11; d3-delaunay@6.0.4 2023-04-01; d3-dispatch@3.0.1 2021-06-05; d3-drag@3.0.0 2021-06-09; d3-dsv@3.0.1 2021-06-05; d3-ease@3.0.1 2021-06-05; d3-fetch@3.0.1 2021-06-05; d3-force@3.0.0 2021-06-05; d3-format@3.1.2 2026-01-14; d3-geo@3.1.1 2024-03-12; d3-hierarchy@3.1.2 2022-04-02; d3-interpolate@3.0.1 2021-06-05; d3-path@1.0.9 2019-11-16; d3-path@3.1.0 2022-12-19; d3-polygon@3.0.1 2021-06-05; d3-quadtree@3.0.1 2021-06-05; d3-random@3.0.1 2021-06-05; d3-sankey@0.12.3 2019-09-02; d3-scale@4.0.2 2021-09-24; d3-scale-chromatic@3.1.0 2024-03-12; d3-selection@3.0.0 2021-06-07; d3-shape@1.3.7 2019-11-16; d3-shape@3.2.0 2022-12-20; d3-time@3.1.0 2022-12-02; d3-time-format@4.1.0 2021-12-04; d3-timer@3.0.1 2021-06-05; d3-transition@3.0.1 2021-06-09; d3-zoom@3.0.0 2021-06-10; dagre-d3-es@7.0.14 2025-12-03; dayjs@1.11.23 2026-08-17; delaunator@5.1.0 2026-03-23; dompurify@3.4.17 2026-10-12; elkjs@0.9.3 2024-04-16; es-toolkit@1.53.1 2026-10-30; hachure-fill@0.5.2 2023-09-27; iconv-lite@0.6.3 2021-05-24; import-meta-resolve@4.2.0 2025-08-29; internmap@1.0.1 2021-03-10; internmap@2.0.3 2021-09-20; katex@0.18.10 2026-09-30; khroma@2.1.0 2023-10-12; layout-base@1.0.2 2019-10-22; layout-base@2.0.1 2021-06-25; lodash-es@4.18.1 2026-04-01; marked@16.4.2 2025-11-06; mermaid@12.2.0 2026-10-13; package-manager-detector@1.9.0 2026-10-05; path-data-parser@0.1.0 2020-04-11; points-on-curve@0.2.0 2020-04-14; points-on-path@0.2.1 2020-05-01; robust-predicates@3.0.3 2026-03-22; roughjs@4.6.6 2023-11-20; rw@1.3.3 2017-01-20; safer-buffer@2.1.2 2018-04-08; tinyexec@1.3.1 2026-09-03; ts-dedent@2.3.0 2026-06-10; uuid@14.0.3 2026-10-10.

## What was built

- **`mermaidLoader.ts`:** `mermaid` reaches the bundle through a single `import('mermaid')`, and only the types are imported statically. `mermaidConfig(dark)` is RESEARCH Pattern 3 key for key: startOnLoad false, strict, root htmlLabels false, suppressErrorRendering, maxTextSize 50,000, dagre, classic, `dark`/`default`, `useMaxWidth: false` for er/flowchart/sequence/class/state, logLevel fatal, and all ten secure keys. `loadMermaid` memoises the import. A rejected import clears the memo and throws `MermaidLoadError`. It calls `initialize` again only when the theme changes. `nextDiagramId()` returns `mmd-<n>`, and the file also exports `isDarkColor` and two test seams.
- **`MermaidBlock.tsx`:** an effect keyed on `[source, dark]` waits 250 ms, loads mermaid and renders. A `live` flag, cleared on cleanup along with the timer, drops stale results. The component has these states:
  - busy box: `aria-busy`, 120 px min height, "Rendering diagram…"
  - rendered: a `.md-diagram` box with role img, name "Diagram", inline overflow-x auto and max-width 100%. It holds mermaid's own SVG and nothing else. A "Show source" `details` holding the original `pre` sits next to it.
  - failures: the `pre` plus one secondary line per case: "Diagram could not be rendered.", "Diagram could not be loaded. Reload the page to try again." (the page is never reloaded) or "This diagram is too large to draw." (a source over 50,000 characters is never handed to mermaid).
- **`Markdown.tsx`:** `mermaidSource(node)` finds the hast `pre`'s `code` child. If that child's class is `language-mermaid` in any letter case, it returns `hastText(code)`. `MdPre` builds the same `pre` as before and hands it to `MermaidBlock` as the fallback. `BASE_COMPONENTS` keeps `pre: MdPre`, and `DOCS_COMPONENTS` spreads it, so every mode gets diagrams.
- **`Markdown.css`:** base `.markdown-body .md-diagram` rules (block, max-width 100%, overflow-x auto, margin) and `.md-diagram svg` rules (max-width none, height auto, block). It also adds spacing for the source disclosure and the fallback. No new colour variables.
- **Tests (31 new, 100 in the targeted run):**
  - `MermaidBlock.test.tsx` covers every behavior line of Tasks 2 and 3 with mocked mermaid.
  - `mermaidLoader.test.ts` covers isDarkColor, the config and secure list, the import memo, the retry after a failed load, and ids.
  - `mermaid.contract.test.ts` runs the real mermaid 12.2.0 parser. It accepts an erDiagram written for this test (quoted names, Cyrillic labels, a `|o--o{` self relation, a `}o--o{` relation) and rejects an unclosed attribute block.

## Verification

- Task 2: `npm --prefix ui test -- MermaidBlock Markdown` passed (72 tests), and `npx tsc -b` and `npx eslint src/shared/ui/Markdown` were clean. For `npm ls mermaid` see the deviation below. All acceptance greps hit, and exactly one `import('mermaid')` exists, in mermaidLoader.ts.
- Task 3 (TDD):
  - RED commit 48305045: 4 failing (the three failure notes plus the size cap). The other new tests already passed on Task 2's debounce and stale guard.
  - GREEN commit 1b02e5b6: `npm --prefix ui test -- MermaidBlock mermaidLoader mermaid.contract Markdown` passed 5 files and 100 tests; tsc and eslint were clean.
  - `npm run build` succeeded. mermaid ships as its own chunks: `mermaid.core` 668 kB (163 kB gzip), `erDiagram`, `dagre`, and `elk`, which is emitted but never requested under `layout: 'dagre'`. The entry chunk contains only the app's config object and a lazy `import("./mermaid.core-….js")`, with no DOMPurify and no ER parser.
  - The `new Function(` / bare `eval(` grep over `dist/assets/*.js` printed nothing.
  - `git diff --exit-code 2db39f3c -- ui/nginx.conf` was empty, so the CSP is unchanged.
- Tracer gate (Task 2): the mode is interactive with `human_verify_mode: end-of-phase`, and the verify is automated-only. It was re-run, passed, and the plan moved on to Task 3.
- Not run here (per the orchestrator's testing budget): the full UI suite, which plan 11-07 runs as the gate, and the browser human-check, which is listed below for UAT 11-08.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] npm replaced the `ui/node_modules` symlink with a real directory**
- **Found during:** Task 2 (the install)
- **Issue:** Despite the iCloud layout, npm 11.20.0 reified the whole tree into a new real `ui/node_modules` directory instead of writing through the `node_modules -> node_modules.nosync` symlink. The new directory was a complete tree: every old entry was present, plus mermaid's.
- **Fix:** I renamed the old tree to `ui/node_modules.prev-11-01.nosync` (still gitignored by `*.nosync` and skipped by iCloud), moved the new tree to `ui/node_modules.nosync`, and recreated the symlink `node_modules -> node_modules.nosync`. Tests, tsc, eslint and the build all ran on the restored layout. The backup can be deleted once the lead is satisfied. Nothing was committed for this.
- **Files modified:** none tracked

**2. [Rule 3 - Blocking] `npm ls mermaid` prints "invalid" in the symlinked layout**
- **Found during:** Task 2 (verify)
- **Issue:** Through the symlink, npm treats each package as a link target and checks its devDependencies: antd's dev `mermaid ^11.12.2` and @ant-design/icons' dev `antd ^4.8.2`. The plain `npm ls antd` reports antd itself as invalid the same way. This is an artifact of the layout, not of the install. `npm ls` was clean right after the install, while npm's hidden lockfile was fresh.
- **Fix:** I checked the resolved tree with `npm ls mermaid dompurify --package-lock-only`, which shows `mermaid@12.2.0` and `dompurify@3.4.17` with no problems.
- **Files modified:** none

**3. [Note] dayjs and tinyexec were hoisted, not nested**
- RESEARCH expected npm to nest the overlapping packages. Instead it moved the top-level `dayjs` (1.11.20 → 1.11.23) and `tinyexec` (1.1.1 → 1.3.1) within their existing semver ranges. Both are older than 14 days and have no install script, and the tests and build pass on them.

**Orchestrator override:** the plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md, but the orchestrator's success criteria ask for them to be updated. The orchestrator's instruction was followed.

## Human check pending (UAT 11-08)

Run the UI locally against a local api and open a team doc page with a 10+ entity erDiagram. Check it at 320 px and at desktop width, in light and dark mode, with DevTools Network and Console open:
- The diagram is legible in both themes.
- It scrolls sideways only inside its box, and the page never scrolls sideways.
- Show source opens the code.
- The mermaid chunks load only on that page, and no request has `elk` in its name.
- The console shows no CSP violation.

## Known Stubs

None.

## Threat Flags

None. All new surface (member-written fence text into the DOM, a new dependency tree, bundled chunks under the CSP) is already in the plan's threat register: T-11-01..06 are mitigated as planned and tested, and T-11-SC is closed by the lead's approval and the age check above.

## Requirements

- DBV-01: marked complete in REQUIREMENTS.md. The renderer, the pin, the lazy chunk, strict config, the unchanged CSP, the fallbacks and the 320 px box are all built and tested. The visual check in a real browser is in UAT 11-08 (WINDOWS.md entry 20).
- DBV-05: only the rendering half (A) is done. The lead's pasted page and its comments are not this plan's work, so DBV-05 stays open.

## Self-Check: PASSED

All five new source and test files and this SUMMARY exist; commits 078337b8, 48305045 and 1b02e5b6 are ancestors of HEAD.
