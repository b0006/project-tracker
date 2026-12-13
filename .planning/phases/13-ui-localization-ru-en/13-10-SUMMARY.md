---
phase: 13-ui-localization-ru-en
plan: 10
subsystem: ui
tags: [react, i18n, docs, antd, vitest]

requires:
  - phase: 13-ui-localization-ru-en
    provides: "i18n foundation — useLanguageContext()/translate()/TranslationKey, counted(), the docs-adjacent key groups and the English-mock test pattern (plans 13-01 … 13-09)"
provides:
  - "Russian-by-default Docs surface: entity tags, Docs page + tree + doc view, editor, history, doc comments and the markdown editor chrome"
  - "docs.* key group (~180 keys) in en.ts/ru.ts — the largest single group so far"
  - "buildTree/breadcrumbLabels take a language for the fixed tree group labels"
affects: [13-remaining-plans, docs-ui, ui-localization, verifier]

actuals:
  tokens: 22640
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "Pure label builders (buildTree, docForm validation) gain a trailing `language: Language = 'en'` parameter and read keys through translate()"
    - "counted(count, language, forms) for the Russian numeral forms of the docs search result count"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Doc/ui/DocTags.tsx
    - ui/src/entities/Doc/ui/DocTags.test.tsx
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/lib/buildTree.ts
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/widgets/DocsTree/DocsTree.tsx
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/CommentsSection.tsx
    - ui/src/widgets/DocView/DocOutline.tsx
    - ui/src/widgets/DocView/DocSearchResults.tsx
    - ui/src/widgets/DocView/LinkedFromSection.tsx
    - ui/src/features/EditDoc/DocEditor.tsx
    - ui/src/features/EditDoc/ArchiveActions.tsx
    - ui/src/features/EditDoc/docForm.ts
    - ui/src/features/DocHistory/DocHistoryDrawer.tsx
    - ui/src/features/DocHistory/VersionBanner.tsx
    - ui/src/features/DocComments/DocComments.tsx
    - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
    - "…plus the 7 matching test files (language-context mocks)"

key-decisions:
  - "Doc content stays verbatim everywhere: titles, bodies, headings (outline), change notes, author names, `spec:*` labels, doc paths and heading slugs; only chrome is translated"
  - "The `Generator`/`Repo` author labels in the history rows and the stored Restore change note `Restored version {n}` are treated as data (per the plan's no-translate rule) and deliberately not localized; the toasts and note-line wording around them are"
  - "Tree group labels translate with the fixed group keys, but folder labels fall back to a page title or the capitalised path segment — data, never translated"
  - "Server error copy (shared/api errorMessage map, e.g. doc_read_only, stale_doc, invalid_doc_status) stays the static English map — outside this plan's file list and shared by every surface"

patterns-established:
  - "Split-sentence pattern: sentences interrupted by a code chip or a link (the docs 404 sub-title, the Superseded-by alert) become before/after key pairs so word order stays natural in Russian"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "Doc entity tags (ADR status, repo, generated, lead-only) and their tooltips are language-aware"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/entities/Doc/ui/DocTags.test.tsx
        status: pass
    human_judgment: false
  - id: D2
    description: "Docs page, tree (fixed group labels), and doc view (404s, heading links, meta, banners, comments/outline/search/linked-from sections) read docs.* keys"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/pages/DocsPage/DocsPage.test.tsx + ui/src/widgets/DocsTree/DocsTree.test.tsx + ui/src/widgets/DocView/DocView.test.tsx
        status: pass
    human_judgment: false
  - id: D3
    description: "Doc editor, archive actions, validation copy, history drawer, version banner, doc comments and markdown editor chrome are language-aware"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: ui/src/features/EditDoc/EditDoc.test.tsx + ui/src/features/DocHistory/DocHistory.test.tsx + ui/src/features/DocComments/DocComments.test.tsx + ui/src/features/MarkdownEditor/MarkdownEditor.test.tsx
        status: pass
    human_judgment: false
  - id: D4
    description: "English output is byte-identical under `en` across the whole Docs surface (no copy drift)"
    requirement: L10N-02
    verification:
      - kind: integration
        ref: "full ui suite: vitest 168 files / 3399 tests pass; npx tsc -b clean; npm run lint clean"
        status: pass
    human_judgment: false
  - id: D5
    description: "Russian Docs page renders correctly end-to-end in the browser (visual check of tree group labels and the editor under ru)"
    verification: []
    human_judgment: true
    rationale: "Visual layout of longer Russian strings in the narrow tree column and Segmented controls is a human judgment; tests only prove the wording"

---

# Phase 13 Plan 10: Docs Surface Localization Summary

**The full Docs surface — entity tags, page + tree, doc view (comments/outline/search/linked-from), editor + validation, history drawer, version banner, doc comments and the shared markdown editor — now reads Russian by default through a ~180-key `docs.*` group, with English output byte-identical to before.**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-12-13T10:42:00Z
- **Completed:** 2026-12-13T11:07:00Z
- **Tasks:** 3 / 3
- **Files modified:** 27 (incl. dictionaries and tests)

## Accomplishments

- `docs.*` key group added to both dictionaries (ru covers every key; `ru.ts` type-check proves it).
- `DocStatusTag`, `RepoTag`, `GeneratedTag`, `LeadOnlyTag` language-aware; the dead `REPO_TAG_TOOLTIP`/`GENERATED_TAG_TOOLTIP` constant exports are gone (tooltips are translated per render).
- DocsPage (landing intro, search field, drawers, 403, document titles), DocsTree (empty/error states, New page, nav aria) and DocView (404 sub-title split around the code chip, Copy-link, meta lines, banners, Supersedes/Superseded-by around ADR links) localized.
- `buildTree`/`breadcrumbLabels` gained a trailing `language` parameter: the fixed group labels (Project, Product architecture, Generated, Guides, Team conventions, Tracker architecture, Deprecated, ADRs) translate; page titles and path-derived folder labels never do.
- Editor, archive menu, history, comments and the markdown editor localized; `validateDocForm`/`pathError` take `language` and the old `DOC_COPY` table was folded into the dictionaries (identical English).
- Docs search count uses `counted()` Russian numeral forms (`1 раздел / 2 раздела / 5 разделов`).
- Verification: plan vitest files, the whole ui suite (3399 tests), `npx tsc -b` and `npm run lint` all green.

## Task Commits

1. **Task 1: Translate the Doc entity tags** — `1b2d53c9` (feat)
2. **Task 2: Translate the Docs page, tree and doc view** — `4598e324` (feat)
3. **Task 3: Translate the doc editor, history, comments and markdown editor** — `0307752d` (feat)

## Files Created/Modified

See frontmatter `key-files`. The dictionary pair (`en.ts`/`ru.ts`) carries the new `docs.*` group appended after `meetings.*`.

## Decisions Made

- Per the plan's content-verbatim rule, the history `Generator`/`Repo` author labels (the generator's and the repo bot's names, as `list_docs` exposes them) and the version `change_note` written by Restore (`Restored version {n}`) stay verbatim in every language; surrounding wording ("Generated from the schema", "No note", the restored toast) is translated.
- Language-neutral example values (the `product/login` path placeholder, the `/docs/` prefix, `spec:login`, `https://` call examples) stay as typed values, not keys.
- MarkdownEditor is shared chrome, but its strings were placed in the `docs.*` group per the plan; ticket editors that used its English default now get localized defaults as a side effect (their tests already pin the English wording through the language mock).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Tree group labels live in `buildTree.ts`, not in the listed files**
- **Found during:** Task 2 (Docs page, tree and doc view)
- **Issue:** The task requires "tree labels" to translate, but every fixed group label is produced by the pure `entities/Doc/lib/buildTree.ts` (`GROUP_LABELS`, `DEPRECATED_LABEL`, `'ADRs'`), which was not in the plan's file list; translating only the widget would leave the group headers, the Pages drawer and the breadcrumb English under `ru`.
- **Fix:** `buildTree(rows, { currentPath, language })` and `breadcrumbLabels(path, rows, language)` gained defaulted `language` parameters reading `docs.group*` keys; English defaults keep `buildTree.test.ts` untouched and byte-identical.
- **Files modified:** `ui/src/entities/Doc/lib/buildTree.ts`, call sites in `DocsTree.tsx`/`DocView.tsx`
- **Verification:** `buildTree.test.ts`, `DocsTree.test.tsx`, `DocView.test.tsx` pass.
- **Committed in:** `4598e324`

**2. [Rule 3 - Blocking] Validation copy lives in `docForm.ts`, and the tooltip constants were barrel-exported**
- **Found during:** Task 3 (doc editor and friends)
- **Issue:** The task requires validation messages to translate, but they are the pure `DOC_COPY` table + `pathError`/`validateDocForm` in `ui/src/features/EditDoc/docForm.ts` (not listed); and `DocTags`'s exported tooltip constants were re-exported by `entities/Doc/index.ts`, which had to change when the constants died in Task 1.
- **Fix:** `DOC_COPY` was folded into the dictionaries (byte-identical English), `pathError`/`validateDocForm` take `language`, `DocEditor` passes it; the barrel dropped `GENERATED_TAG_TOOLTIP`.
- **Files modified:** `ui/src/features/EditDoc/docForm.ts`, `ui/src/entities/Doc/index.ts`
- **Verification:** `EditDoc.test.tsx` (docForm unit block asserts the exact English strings) passes; full suite green.
- **Committed in:** `1b2d53c9`, `0307752d`

---

**Total deviations:** 2 auto-fixed (both Rule 3 — blocking, wording the plan asked for lived in unlisted pure helpers)
**Impact on plan:** No scope creep: the added files are exactly where the plan's own required strings are generated. All English output verified unchanged (full suite + targeted tests).

## Issues Encountered

- None blocking. The `en`/`ru` key parity was machine-checked after every dictionary edit (node key-set diff), catching one leftover key before `tsc`.

## Known Stubs

None — every key added is wired at a call site; no placeholder or TODO strings were introduced.

## Threat Flags

None — UI copy only; no new endpoints, auth paths, storage or schema changes (matches the plan's threat model).

## Self-Check: PASSED

- Files verified present: `ui/src/entities/Doc/ui/DocTags.tsx`, `ui/src/entities/Doc/lib/buildTree.ts`, `ui/src/pages/DocsPage/DocsPage.tsx`, `ui/src/widgets/DocsTree/DocsTree.tsx`, `ui/src/widgets/DocView/DocView.tsx`, `ui/src/features/EditDoc/DocEditor.tsx`, `ui/src/features/DocHistory/DocHistoryDrawer.tsx`, `ui/src/features/DocComments/DocComments.tsx`, `ui/src/features/MarkdownEditor/MarkdownEditor.tsx`, `ui/src/shared/lib/i18n/en.ts`, `ui/src/shared/lib/i18n/ru.ts`
- Commits verified ancestors of HEAD: `1b2d53c9`, `4598e324`, `0307752d`
