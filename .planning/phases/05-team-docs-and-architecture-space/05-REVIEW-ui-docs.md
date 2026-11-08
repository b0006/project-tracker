---
phase: 05-team-docs-and-architecture-space
reviewed: 2026-11-08T00:00:00Z
depth: standard
files_reviewed: 22
files_reviewed_list:
  - ui/src/pages/DocsPage/DocsPage.tsx
  - ui/src/pages/DocsPage/index.ts
  - ui/src/widgets/DocView/DocView.tsx
  - ui/src/widgets/DocView/DocOutline.tsx
  - ui/src/widgets/DocView/DocSearchResults.tsx
  - ui/src/widgets/DocView/CommentsSection.tsx
  - ui/src/widgets/DocView/LinkedFromSection.tsx
  - ui/src/widgets/DocView/lib/outline.ts
  - ui/src/widgets/DocView/DocView.css
  - ui/src/widgets/DocView/index.ts
  - ui/src/widgets/DocsTree/DocsTree.tsx
  - ui/src/widgets/DocsTree/DocsTree.css
  - ui/src/widgets/DocsTree/index.ts
  - ui/src/features/EditDoc/DocEditor.tsx
  - ui/src/features/EditDoc/docForm.ts
  - ui/src/features/EditDoc/ArchiveActions.tsx
  - ui/src/features/EditDoc/index.ts
  - ui/src/features/DocHistory/DocHistoryDrawer.tsx
  - ui/src/features/DocHistory/VersionBanner.tsx
  - ui/src/features/DocHistory/index.ts
  - ui/src/features/DocComments/DocComments.tsx
  - ui/src/features/DocComments/index.ts
findings:
  critical: 0
  warning: 8
  info: 9
  total: 17
  necessity: 1
status: issues_found
---

# Phase 5: Code Review Report (Docs UI)

**Reviewed:** 2026-11-08
**Depth:** standard
**Files Reviewed:** 22
**Status:** issues_found

Severity mapping used here, as the caller asked: **Critical** = Critical; **Warning (High)** / **Warning (Medium)** = High / Medium; **Info** = Low.

## Summary

I reviewed the Docs page, the DocView/DocsTree widgets and the EditDoc/DocHistory/DocComments features against `api/src/api/v1/docs.py`, `api/src/services/docs_service.py` (save, archive, `changed:false`, `stale_doc`), the cache tags in `ui/src/entities/Doc/api/cacheTags.ts`, the shared `Markdown`/`MarkdownEditor`, and the UI-SPEC (U22, U23, U24, U34, U36, Contract 3/6/8).

What holds up:
- The revision handling is correct. The editor sends the revision it loaded with. Reload resets both the form and the revision. Restore sends `page.revision` from the live page cache. Archive and unarchive put the bumped revision straight into the page cache. A save that answers `changed:false` invalidates nothing.
- The D-19 gates are correct. `?version=` is dropped for members both in `DocsPage` and in `DocView`. Members never see Edit, History, More, Unarchive, New page or Create this page.
- No XSS: snippets, titles, labels and paths render as React text, and label links are encoded.

The main defect is that `DocView` is not keyed by path. When the page you open is already cached, the Comments form keeps the previous page's draft, so a comment can be posted to the wrong page. The previous page's comments and backlinks can also show briefly. Other problems:
- In-docs navigation never resets the window scroll.
- When a teammate's edit arrives on tab focus, the reader's scroll or focus jumps.
- **Archive page** is still offered on an archived page.
- The editor's Content textarea has no label.
- Two new feature-to-feature imports break the project's FSD rule.

No Critical issues.

## Warnings

### WR-01: DocView is not keyed by path, so a comment draft carries over to another page (High)

**File:** `ui/src/pages/DocsPage/DocsPage.tsx:239`, `ui/src/widgets/DocView/DocView.tsx:461-512`, `ui/src/widgets/DocView/CommentsSection.tsx:18`, `ui/src/widgets/DocView/LinkedFromSection.tsx:20`, `ui/src/features/DocComments/DocComments.tsx:40`
**Issue:** `DocsPageLayout` renders `<DocView path={path} version={version} />` with no `key`, so one `DocView` instance serves every page path. When the target page is already in the RTK cache (for example Back within `keepUnusedDataFor`), `useGetDocPageQuery` returns `currentData` for the new path in the same render. The `page && shown` branch stays mounted, so `<CommentsSection pageId={page.id} />` and its `<DocCommentForm>` keep their React state:
- `DocCommentForm`'s `body` draft, typed on page B, now sits under page A. **Add comment** posts it to A (`add({ pageId, ... })` uses the new prop). That is data written to the wrong page.
- `CommentsSection` and `LinkedFromSection` read `data`, not `currentData`. `data` is "the latest result regardless of arg", so page B's comments and "Linked from tickets" rows show under page A until A's lists arrive. `isLoading` is false then, so there is no skeleton.
- `DocView`'s own `historyOpen` and `editingPath` also survive navigation. Go to Back while the History drawer is open and the drawer opens for the next page. Leave the editor on A via a tree link, then come back to A, and the editor reopens with the server text: the draft is gone, yet the editor reappears.

**Fix:**
```tsx
// DocsPage.tsx, DocsPageLayout
<DocView key={path} path={path} version={version} />
```
Also key the per-page sections and use `currentData`, so they never show another page's rows:
```tsx
// DocView.tsx
{!viewingVersion && <LinkedFromSection key={page.id} pageId={page.id} />}
{!viewingVersion && <CommentsSection key={page.id} pageId={page.id} />}
// CommentsSection.tsx / LinkedFromSection.tsx
const { currentData: data, isLoading, isError, refetch } = useListDocCommentsQuery({ pageId })
```
Add a test: type a comment on page B, navigate to a cached page A, and assert that the form is empty.

### WR-02: Opening another doc never resets the window scroll (High)

**File:** `ui/src/widgets/DocView/DocView.tsx:385-394`
**Issue:** The window is the scroll container (UI-SPEC line 30), and the tree and outline columns are sticky, so readers click through pages while scrolled deep into the current one. Nothing in the UI resets the scroll on navigation: there is no `scrollTo` or `ScrollRestoration` anywhere in `ui/src`. The effect only focuses the title with `{ preventScroll: true }`. Opening a page from the tree column at the bottom of a long page therefore lands the reader in the middle (or at the end) of the new page, with focus on an h1 that is off screen. This defeats U34 ("screen-reader users start at the content").
**Fix:** In the no-hash branch of the effect, scroll to the top when the page path changes (not on every `shownKey` change):
```tsx
const lastPath = useRef<string | undefined>(undefined)
useEffect(() => {
  ...
  if (hash.length > 1) { ...; return }
  if (lastPath.current !== pagePath) window.scrollTo({ top: 0 })
  lastPath.current = pagePath
  content.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
}, [hash, pagePath, shownKey])
```

### WR-03: A teammate's edit arriving on tab focus moves the reader's scroll and focus (Medium)

**File:** `ui/src/widgets/DocView/DocView.tsx:343-346, 380, 385-394`
**Issue:** The page query uses `refetchOnFocus: true`. The scroll/focus effect depends on `shownKey = path@version`. When the tab regains focus and a teammate (or MCP) has saved a new version, `shownKey` changes and the effect runs again:
- With a hash in the URL, `jumpToHeading` calls `scrollIntoView()` and yanks the reader back to the deep-linked heading, from wherever they had scrolled.
- Without a hash, focus moves to the h1 and the screen reader announces it.

The jump should only happen on navigation, not when fresh data arrives.
**Fix:** Run the jump and focus only when `hash` or `pagePath` changes, or when the shown version changes because the lead opened or left `?version=`. Track the last handled `${pagePath}${hash}${shownVersion}` in a ref and skip the effect when only `page.version` moved.

### WR-04: "Archive page" is still offered on an archived page, and its toast is wrong (Medium)

**File:** `ui/src/widgets/DocView/DocView.tsx:428`, `ui/src/features/EditDoc/ArchiveActions.tsx:23-27`
**Issue:** The More menu renders whenever `isTeam && !viewingVersion`, including when `page.archived` is true and the archived banner (with **Unarchive page**) is already showing. Archiving again goes through the confirm, the server treats it as an idempotent no-op (`_set_archived` returns early, `docs_service.py`), and the UI then toasts "Archived {title}." for an action that did nothing. UI-SPEC "Archived page" pairs an archived page with Unarchive, not Archive.
**Fix:**
```tsx
{isTeam && !viewingVersion && !page.archived && <ArchiveMenu page={page} />}
```

### WR-05: The editor's Content textarea has no accessible label (Medium)

**File:** `ui/src/features/EditDoc/DocEditor.tsx:530-555`
**Issue:** `<Form.Item label="Content" htmlFor={ids.body}>` points at `ids.body`, but no element has that id. `MarkdownEditor` (`ui/src/features/MarkdownEditor/MarkdownEditor.tsx:174-207`) takes no `id` prop and renders its `Mentions`/`TextArea` without one. The label is therefore not associated, and the body textarea, the editor's main field, has no accessible name; `describedBy` only adds a description. The other fields (Title, Path, Status, Spec labels, Change note) are wired correctly.
**Fix:** Add an `id?: string` prop to `MarkdownEditor`, pass it through to `Input.TextArea` and `Mentions`, then pass `id={ids.body}` from `DocEditor`. Add an RTL test with `getByLabelText('Content')`.

### WR-06: Feature-to-feature imports break the FSD same-layer rule (Medium)

**File:** `ui/src/features/EditDoc/DocEditor.tsx:28`, `ui/src/features/DocComments/DocComments.tsx:12`
**Issue:** Both new features import `@/features/MarkdownEditor`. `docs/pattern-library/frontend.md:182` says: "No imports between slices on the same layer. A feature never imports another feature." Every deviation needs an ADR (CLAUDE.md). There is precedent (`features/EditTicket/TitleAndBody.tsx:5` and `features/CommentForm/CommentForm.tsx:4` do the same), but this phase adds two more instances and there is no ADR. The ESLint boundaries rule is deferred (`ui/eslint.config.*`: "FSD boundary rules ... are deferred"), so nothing catches it.
**Fix:** Move `MarkdownEditor` down to `shared/ui` (it depends only on shared APIs plus the users list; inject the mentions source through a prop), or record the exception in an ADR and in `frontend.md`. Do not let the precedent grow silently.

### WR-07: Outline and Copy-link hash changes are invisible to the router, so the missing-section notice goes stale (Medium)

**File:** `ui/src/widgets/DocView/DocOutline.tsx:53`, `ui/src/widgets/DocView/DocView.tsx:178, 348, 374-379`
**Issue:** `DocOutline` and `CopyHeadingLink` set the hash with `window.history.replaceState`. `<BrowserRouter>` does not observe `replaceState`, so `useLocation().hash` keeps the old value. Example: open `/docs/a#renamed-section`, which shows "That section isn't on this page anymore…". Then click a valid outline item. The address bar now says `#intro`, but `missingSection` is still computed from `#renamed-section`, so the notice keeps claiming the section is missing. `closedFor` is keyed by the stale hash too. The hash effect and the outline never agree with the URL until the next router navigation.
**Fix:** Use the router to replace the hash, so `location` stays the source of truth:
```tsx
const navigate = useNavigate()
navigate({ hash: `#${encodeURIComponent(anchor)}` }, { replace: true, preventScrollReset: true })
```
The DocView effect then handles the jump itself, so the manual `jumpToHeading` call can go. Alternatively, keep `replaceState` and also clear the notice (`setClosedFor(...)`) when an outline item is followed.

### WR-08: In the stale-save flow Save stays enabled, and Reload discards every field except the body (Medium)

**File:** `ui/src/features/EditDoc/DocEditor.tsx:306-330, 373-390, 599-606`
**Issue:** After a 409 `stale_doc`:
1. **Save page** stays enabled with the same `revision`, so every retry is a guaranteed 409. Each one also re-runs `setProblem('stale')` with no visible change, and the lead may think the save is hanging.
2. **Copy my text** copies only `values.body` (line 308). **Reload page** then replaces the whole form (title, status, superseded-by, spec labels, visibility, change note) with no confirm. Any edits to fields other than the body are lost, even though the banner says "Your text is still here".

**Fix:** Disable Save while `problem === 'stale'`, so the action is Reload. Before `reload()` overwrites a dirty form, confirm with "Discard your changes?". Alternatively, merge on reload: take the server's `revision` and keep the lead's edited fields, then let the lead save again.

## Info

### IN-01: Long unbroken paths in `Text code` can force a horizontal scroll at 320px (Low)

**File:** `ui/src/widgets/DocView/DocView.tsx:88`, `ui/src/features/EditDoc/DocEditor.tsx:419`
**Issue:** The 404 subtitle renders the URL splat as code. Invalid paths of any length reach `DocNotFound`. A long run of characters with no dash or space has no break opportunity, and there is no `overflow-wrap` on these elements and no global rule (`ui/src` has no `overflow-wrap` in CSS). UI-SPEC line 410 says no horizontal page scroll on any Docs route.
**Fix:** Add `style={{ overflowWrap: 'anywhere' }}` (or `wordBreak: 'break-all'`) to these `Text code` elements.

### IN-02: VersionBanner reaches past the Doc entity for cache tags (Low)

**File:** `ui/src/features/DocHistory/VersionBanner.tsx:5, 66-71`
**Issue:** It imports `trackerApi` from `@/shared/api` and hardcodes the `{ type: 'Doc', id: path }` / `{ type: 'DocHistory', id }` tag shapes. `entities/Doc/index.ts` says the rest of the UI reaches docs endpoints "only through this barrel", and the tag scheme lives in `entities/Doc/api/cacheTags.ts`. If the tag ids change there, this code silently stops refetching.
**Fix:** Export a `refreshDocPage(page)` thunk or action creator from `entities/Doc` and call that.

### IN-03: The "body has its own h1" check misses valid h1 forms (Low)

**File:** `ui/src/widgets/DocView/DocView.tsx:462`
**Issue:** `body_md.trimStart().startsWith('# ')` misses `#\tTitle` and a setext h1 (`Title\n=====`). Bodies like these get the synthesized title as well, which gives two h1s (U10 says the title shows once). It also treats a leading `# ` inside a fenced block correctly only by accident.
**Fix:** Decide from the server's sections instead, using a heading at level 1 at position 0, for example `shown.sections[0]?.level === 1`. That holds if the sections are ordered and the body starts with that heading; confirm this against `doc_outline`.

### IN-04: Unused barrel exports (Low)

**File:** `ui/src/widgets/DocsTree/index.ts:1` (`NewPageButton`), `ui/src/features/EditDoc/index.ts:3` (`DocFormValues`, `NewDocPrefill`)
**Issue:** No consumer outside the slice. A grep finds only the slice itself and its tests.
**Fix:** Drop them from the public API until a caller needs them.

### IN-05: Already-defended-elsewhere: member `?version` filter is duplicated in DocView (Low)

**File:** `ui/src/widgets/DocView/DocView.tsx:351`
**Category:** necessity
**Issue:** `shownVersion = isLead ? version : undefined` guards against a member receiving a `version`. `DocView` has exactly one call site (`DocsPage.tsx:239`), and that call site already passes `version = isLead ? parseVersion(...) : undefined` (`DocsPage.tsx:323`). The guarded state cannot occur today. This is a judgment call: the widget might gain a second caller.
**Fix:** Either drop the second filter and document the contract on the `version` prop, or keep it deliberately and say so in the comment.

### IN-06: Focus is lost after Stop editing or "No changes to save" (Low)

**File:** `ui/src/widgets/DocView/DocView.tsx:385-394, 457-458`
**Issue:** Closing the editor without a new version leaves `shownKey` unchanged, so the focus effect does not run. The focused **Stop editing** button unmounts and focus falls to `document.body`. Keyboard and screen-reader users lose their place.
**Fix:** On `onCancel`/`onDone`, move focus back to the **Edit** button (keep a ref) or to the title.

### IN-07: Server anchors used as raw DOM ids can collide with app ids (Low)

**File:** `ui/src/widgets/DocView/lib/outline.ts:13`, `ui/src/widgets/DocView/CommentsSection.tsx:50-51`, `ui/src/widgets/DocView/LinkedFromSection.tsx:24`
**Issue:** Heading ids are set after sanitising without the `user-content-` prefix (`rehypeHeadingIds.ts`). A heading slugged `root` (the app mount node) or `doc-comments-12` / `doc-linked-from-12` duplicates an existing id:
- `getElementById` returns the app element, so DocView's `within` check fails and the deep link silently does nothing.
- `DocOutline` (no `within`) scrolls to the wrong element.
- `aria-labelledby` resolves to the body heading.

**Fix:** Give the app's own ids a prefix the slugger cannot produce, such as `_` or `:` (the path alphabet and slugger exclude them). In `jumpToHeading`, query within the content element (`content.querySelector('#' + CSS.escape(anchor))`) instead of the document.

### IN-08: Keyboard Enter in the tree does nothing (Low)

**File:** `ui/src/widgets/DocsTree/DocsTree.tsx:171-178`
**Issue:** AntD `Tree` has its own keyboard model: arrow keys move the active node, and Enter selects it through `onSelect`. No `onSelect` is wired, so arrow-and-Enter navigation never opens a page. Only Tab through the inner links works, and the tree then has two competing focus models.
**Fix:** Add `onSelect={(_, { node }) => node.doc.page && navigate(getRouteDoc(node.doc.page.path))}` and call `onNavigate?.()`. Alternatively, make the inner links `tabIndex={-1}` and rely on the tree's own keyboard model.

### IN-09: The phone drawers' open state survives navigation (Low)

**File:** `ui/src/pages/DocsPage/DocsPage.tsx:328-329, 387-421`
**Issue:** `outlineOpen` and `pagesOpen` are never reset on a path change. Close the page with Back or swipe while the "On this page" drawer is open and land on a page without an outline: the drawer unmounts with `outlineOpen` still true. The next page that has an outline opens the drawer without the user asking.
**Fix:** Reset both flags when `splat` changes, using the same adjust-during-render pattern as `DocsSearchField`.

---

_Reviewed: 2026-11-08_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
