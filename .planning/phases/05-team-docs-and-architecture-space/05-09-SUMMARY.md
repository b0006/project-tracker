---
phase: 05-team-docs-and-architecture-space
plan: 09
subsystem: docs-history
tags: [docs, history, versions, restore, archive, react, antd, rtk-query, fsd]
status: complete

requires:
  - phase: 05-07
    provides: "useListDocVersionsQuery, useGetDocVersionQuery, useSaveDocPageMutation (revision, changed), useArchiveDocPageMutation / useUnarchiveDocPageMutation (idempotent, answer DocPageResponse), 404 not_found for a missing version, 409 stale_doc"
  - phase: 05-08
    provides: "DocView lead actions slot in DocMeta (Edit), save semantics (null keeps, '' clears superseded-by), DocHistory invalidated by create / save, errorMessage('stale_doc')"
  - phase: 05-05
    provides: "DocMeta banners, LeadOnlyTag, DocsPage layout"
  - phase: 05-06
    provides: "DocOutline column / drawer from page.sections, missing-section notice, getRouteDoc(path, anchor?, version?)"
provides:
  - "features/DocHistory: DocHistoryDrawer({page, open, onClose}), VersionBanner({page, version})"
  - "features/EditDoc: ArchiveMenu({page}) (More -> Archive page), UnarchiveButton({page})"
  - "entities/Doc exports useListDocVersionsQuery, useGetDocVersionQuery, useArchiveDocPageMutation, useUnarchiveDocPageMutation and the types DocVersion, DocVersionRow, DocVersionList"
  - "Cache: listDocVersions / getDocVersion provide {DocHistory, id: pageId}; saveDocPage also invalidates {DocHistory, id: page.id}; archive / unarchive upsert getDocPage({path}) and invalidate docs, DocTree, team, {Doc, path}"
  - "DocView: version?: number prop (ignored for members), History for leads on every page, More on team pages, the version view, the missing-version 404, the archived banner; DocMeta banners slot (archived, version) before the missing-section notice"
  - "DocsPage: ?version= (positive integer) reaches DocView only for leads; the outline follows the version's sections"
affects: [05-10, 05-11, 05-14, docs-page, docs-comments]

estimate:
  tokens: 70000
  tasks: 2
actuals:
  tokens: 14200   # chars/4 over the added lines under ui/ (RED evidence artifacts excluded)
  tasks: 2
  commits: 3
plan_head_before: e9b3b5d669867e880d2ff7d4159910f1e1351ed5
plan_head_after: 5555e90937e193e0ca82731ccb58969bfcf8f967

tech-stack:
  added: []
  patterns:
    - "The version view reuses DocView: the page is merged with the version's title, body, sections, status, superseded-by, labels, visibility, author and time (pageAtVersion), so the meta row, title rule, outline and missing-section check stay one implementation"
    - "DocsPage and DocView read the same version query (same args), so the outline costs no extra request"
    - "Restore is a plain save through useSaveDocPageMutation with the page's current revision; a stale_doc invalidates {Doc, path} and {DocHistory, pageId} so the banner stays and the page refetches"
    - "Archive / unarchive answers go straight into the page cache, so the banner appears or disappears at once"

key-files:
  created:
    - ui/src/features/DocHistory/DocHistoryDrawer.tsx
    - ui/src/features/DocHistory/VersionBanner.tsx
    - ui/src/features/DocHistory/index.ts
    - ui/src/features/DocHistory/DocHistory.test.tsx
    - ui/src/features/EditDoc/ArchiveActions.tsx
    - .planning/phases/05-team-docs-and-architecture-space/05-09-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-09-red-junit.xml
  modified:
    - ui/src/entities/Doc/api/cacheTags.ts
    - ui/src/entities/Doc/index.ts
    - ui/src/entities/Doc/model/types.ts
    - ui/src/features/EditDoc/index.ts
    - ui/src/features/EditDoc/EditDoc.test.tsx
    - ui/src/widgets/DocView/DocView.tsx
    - ui/src/widgets/DocView/DocView.test.tsx
    - ui/src/pages/DocsPage/DocsPage.tsx
    - ui/src/pages/DocsPage/DocsPage.test.tsx

key-decisions:
  - "?version= counts only as a positive integer (1-9 digits); anything else (abc, 0, -1) is ignored and the current page shows"
  - "Restore this version is hidden when the URL names the current version (restoring it would change nothing); a server changed:false on a restore toasts info 'No changes to save.' and opens the current page"
  - "History stays visible while an old version is shown (only Edit, More and Comments hide)"
  - "Repo rows always read 'Synced from the repo' as line 3; a team version without a note reads 'No note'"
  - "The archived banner shows on archived repo pages too, without Unarchive (a repo page leaves the tree through the sync, and unarchiving it would hit doc_read_only)"
  - "The drawer loads only while open and refetches on each opening; every version is listed, no paging (planner assumption: revisit with 'Show older versions' past 100)"

requirements-completed: []

duration: 12min
completed: 2026-11-08
---

# Phase 5 Plan 09: History, old versions, Restore and Archive Summary

**A lead now opens History on any page and sees every version, newest first, with its author (or Repo and the short ref), time, note and Lead only tag. View opens an old version at `?version=n` with its own title, labels, body and outline under an info banner. Restore this version saves that version as a new one with the note "Restored version n" and the current revision. More → Archive page takes a team page out of the tree and search behind a non-destructive confirm. Everyone sees the archived banner, a lead undoes it with one click, and nothing anywhere deletes a page. Members see none of these controls, and their `?version=` is ignored.**

## Performance

- **Duration:** about 12 min
- **Started:** 2026-11-08T15:56:55Z
- **Completed:** 2026-11-08T16:08Z
- **Tasks:** 2 (one tracer, one TDD)
- **Files:** 5 new and 9 modified under ui/, plus 2 RED evidence artifacts

## Accomplishments

- **History drawer (lead, `HistoryOutlined`, small):** next to Edit on team pages. Repo pages get History only. It is a right `Drawer`, `size={400}` from `sm` and `"100%"` below. The title is **History** with the page title under it in 12px secondary.
  - Each row has **Version {n}** (strong) and `Current` on the latest. Line 2 is the author line in 12px secondary: `UserAvatar` 16 and the name, or `GithubOutlined` **Repo** with a 7-character `Text code` ref for a sync, then the timestamp. Line 3 is the note, else `No note`; repo rows read `Synced from the repo`. A version saved as lead-only gets `Lead only`.
  - **View** (link button, `aria-label="View version {n}"`) closes the drawer and opens `/docs/<path>?version={n}`.
  - States: loading shows `Skeleton active` with 4 rows; an error shows **Couldn't load the history.** with **Reload history**; a page with one version shows the single Current row and "This is the first version.".
- **Version view (`?version=n`, lead):**
  - The info banner (not closable) reads "You're viewing version {n} of {current}." with "Saved by {Name} on {timestamp}." (repo: "Synced from the repo on {timestamp}."), **Back to the current version** (`ArrowRightOutlined`) and, on team pages, **Restore this version** (`RollbackOutlined`).
  - The banner sits in DocMeta's banners after the Breadcrumb and before the missing-section notice. The title, status, labels, body, meta and outline are the version's.
  - Edit and More are hidden; History stays.
  - A missing version shows the 404 **No page here** with "This page has no version {n}." and a primary **Go to the current version**.
- **Restore:**
  - The confirm reads "Restore version {n}?" / "Its content is saved as a new version {current+1}. Nothing in the history is lost." (OK **Restore version**, Cancel **Keep current version**, not danger).
  - It saves the version's `title`, `body_md`, `status`, `superseded_by` (path, or `""`), `spec_labels` and `visibility` with `change_note: "Restored version {n}"` and `page.revision`. It then opens the current page and toasts "Restored version {n} as version {m}.".
  - On `stale_doc` it shows the warning toast "Someone else saved this page. Reload to see their version.", the banner stays, and the page and history refetch.
- **Archive (lead, team pages):** **More** (`EllipsisOutlined`, `aria-label="More actions for {title}"`) → **Archive page** (`InboxOutlined`) → "Archive {title}?" with the UI-SPEC content (OK **Archive page**, Cancel **Keep page**, not danger) → toast "Archived {title}.". The page stays where it is with the banner, and the tree refetches.
- **Archived banner:** a warning Alert, not closable, the first of the page banners: "This page is archived." / "It's hidden from the tree and search, but links to it still work." Everyone sees it. A lead on a team page gets **Unarchive page** (`UndoOutlined`, no confirm), which toasts "{title} is back in the tree and search.". Errors toast the U35 copy.

## Task Commits

1. **Task 1 (tracer): History, version view, Restore:** `88045e9` (feat)
2. **Task 2 (TDD): Archive / Unarchive / archived banner:** RED `edc7da8` (test), GREEN `5555e90` (feat)

## TDD Gate Compliance

- **RED** `edc7da8`: 87 tests over EditDoc and DocView, 11 of them failing, and all 11 are planned Task 2 behaviours. Five are ArchiveMenu / UnarchiveButton behaviours: confirm copy and Keep page, the archive request with its toast and tree refetch, the archive error toast, unarchive with no confirm plus its toast and tree refetch, and the unarchive error toast. Six are DocView behaviours: the Edit / History / More order, archive showing the banner, the banner for everyone with a lead-only Unarchive, Unarchive bringing the page back, the archived repo page with no Unarchive, and no delete control.
  - **Target:** `ArchiveMenu > Archive page archives, toasts and refetches the tree`. It failed with `Unable to find an accessible element with the role "button" and name "More actions for Login flow"`.
  - **Classifier:** `node ~/.claude/gsd-core/bin/gsd-tools.cjs check tdd-red-evidence` returned `RED_EVIDENCE_OK` (`05-09-red-evidence.json` / `05-09-red-junit.xml`).
  - **Semantic assessment:** valid RED. `ArchiveActions.tsx` was an interface-only stub that rendered null, so the suites loaded and failed on the planned assertions, not on an import. The archive tests that passed in RED are negatives that already held: no More on a repo page or for a member, and no More while an old version is shown.
- **GREEN** `5555e90`: all pass, and the full suite is green. The RED commit's stub tripped two `no-unused-vars` lint errors. GREEN replaced the stub, so lint is clean again.
- **REFACTOR:** none separate.

## Verification

- `npm --prefix ui test`: **1223 passed** (89 files; baseline 1185, +38).
- `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: OK. The >500 kB main-chunk warning predates this plan.
- **Backend untouched:** no api/ file changed, so the api suite was not re-run (baseline **2202 passed**). There was no route or schema change, so no OpenAPI export or codegen was needed. Alembic head is still 0013 and MCP still has 25 tools.
- **Tracer gate:** Task 1's `<verify>` (vitest paths 124 passed, build, lint) passed before Task 2 started.
- **Acceptance greps, all PASS:**
  - `Restored version` and `page.revision` in VersionBanner.
  - The four drawer state lines in DocHistoryDrawer.
  - `selectIsLead` gating `version` in DocsPage.
  - No `width=` in `features/DocHistory`.
  - `More actions for`, `Keep page` and `is back in the tree and search.` in ArchiveActions.
  - `This page is archived.` in DocView.
  - No `delete page` / `DeleteOutlined` in `features/EditDoc` or `features/DocHistory`.
  - No hex colours in the new files.

## Decisions Made

See `key-decisions` in the frontmatter. The one with the most effect downstream: **the version view is DocView with the page merged with the version (`pageAtVersion`).** Any later chrome (Comments in 05-11, Linked from tickets) must check `viewingVersion` to hide itself while an old version is shown.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Archive / unarchive put the answer into the page cache**
- **Found during:** Task 2
- **Issue:** Invalidation alone left the old page on screen until the refetch landed, and archive bumps `revision`. A Restore or Edit in that gap would send a stale revision.
- **Fix:** Both mutations now upsert `getDocPage({path})` with the returned page, as `saveDocPage` does, and also invalidate the page, tree, `docs` and `team`.
- **Commit:** `5555e90`

**2. [Scope] Entity type aliases**
- **Found during:** Task 1
- **Issue:** The features need the version types, and FSD allows them only through the entity barrel.
- **Fix:** `entities/Doc/model/types.ts` (not in the plan's file list) now aliases `DocVersion`, `DocVersionRow` and `DocVersionList` to the generated types.
- **Commit:** `88045e9`

**3. [Rule 2] Defence in depth for `version`**
- **Found during:** Task 1
- **Issue:** Only DocsPage was meant to drop a member's `?version=`.
- **Fix:** DocView also ignores its `version` prop for members, so no other caller can show a member an old version.
- **Commit:** `88045e9`

**4. [Unspecified state] Restore of the current version / a no-change restore**
- **Found during:** Task 1
- **Issue:** The UI-SPEC does not cover a restore of the current version or a restore that changes nothing.
- **Fix:** Restore is hidden when the URL names the current version. A server `changed: false` toasts info "No changes to save." (the 05-08 copy) and opens the current page.
- **Commit:** `88045e9`

**5. [Test update] Task 1's button-order test**
- **Found during:** Task 2 (GREEN)
- **Issue:** Task 1's button-order test expected `['Edit', 'History']`, but GREEN adds More.
- **Fix:** The test now expects `['Edit', 'History', 'More actions for Login flow']`.
- **Commit:** `5555e90`

**Total deviations:** 5, all small and within the plan's surfaces. **Impact:** no change to scope.

## Issues Encountered

- AntD's `modal.confirm` renders the title twice in jsdom (the hidden accessible title and the visible one), so `findByText` sees two matches. The tests read the open dialog the way 05-08's tests do (`openDialogs()`, with the `-leave` filter).

## Known Stubs

None. The RED-only `ArchiveActions.tsx` stub was replaced in GREEN.

## Threat Flags

None. There is no new endpoint, auth path or storage.
- **T-05-39:** Restore is a normal save (new version, author, note).
- **T-05-40:** members never get `version`, in DocsPage and in DocView.
- **T-05-41:** notes, names and refs render as React text, and version bodies go through the same sanitised docs-mode Markdown.
- **T-05-42:** archive is confirmed and reversible, and there is no delete control (grep and a test).
- **T-05-SC:** no package was added.

## Handoffs

- **05-10 (ticket doc links):** nothing UI-side from this plan. 05-08's handoff named 05-10 for **More → Archive page**, but this plan (Task 2) shipped it: `ArchiveMenu`, `UnarchiveButton`, the cache rules and the archived banner. A link to an archived page still resolves, and the page shows its banner.
- **05-11 (Comments, Linked from tickets):** hide both while an old version is shown (DocView's `viewingVersion`), per UI-SPEC U24. Archived pages keep comments open (U26). Put Comments after the body inside DocView's content (where `content` is built for `page && shown`).
- **05-14 (docs pass):** add `features/DocHistory` (History drawer, version banner, Restore) and `features/EditDoc/ArchiveActions` to the CLAUDE.md key-paths table and ARCHITECTURE.md. Note that `?version=n` is lead-only in the UI while the server lets members read versions of pages they can see (gate decision A6).
- **Visual check:** verified by tests only. The 400px drawer, the full-width phone drawer and the banners with their actions have not been looked at in a browser at 320 px and 1280 px.

## Next Phase Readiness

Ready for 05-10. No blockers.

## Self-Check: PASSED
