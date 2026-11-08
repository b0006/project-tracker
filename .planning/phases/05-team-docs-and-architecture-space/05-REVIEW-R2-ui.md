---
phase: 05-team-docs-and-architecture-space
reviewed: 2026-11-08T19:40:00Z
depth: standard
round: 2
diff_base: df7a4b6
files_reviewed: 31
files_reviewed_list:
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/entities/Doc/api/cacheTags.ts
  - ui/src/entities/Doc/index.ts
  - ui/src/entities/Doc/lib/buildTree.test.ts
  - ui/src/entities/Doc/lib/buildTree.ts
  - ui/src/entities/Doc/ui/DocTags.tsx
  - ui/src/features/DocComments/DocComments.test.tsx
  - ui/src/features/DocHistory/VersionBanner.tsx
  - ui/src/features/EditDoc/DocEditor.tsx
  - ui/src/features/EditDoc/EditDoc.test.tsx
  - ui/src/features/EditDoc/index.ts
  - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
  - ui/src/pages/DocsPage/DocsPage.test.tsx
  - ui/src/pages/DocsPage/DocsPage.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/lib/docAnchor.cases.json
  - ui/src/shared/lib/lazyWithRetry.test.ts
  - ui/src/shared/lib/lazyWithRetry.ts
  - ui/src/shared/ui/Markdown/Markdown.test.tsx
  - ui/src/shared/ui/Markdown/Markdown.tsx
  - ui/src/shared/ui/Markdown/rehypeHeadingIds.ts
  - ui/src/test/setup.ts
  - ui/src/widgets/DocView/CommentsSection.tsx
  - ui/src/widgets/DocView/DocOutline.tsx
  - ui/src/widgets/DocView/DocView.test.tsx
  - ui/src/widgets/DocView/DocView.tsx
  - ui/src/widgets/DocView/LinkedFromSection.tsx
  - ui/src/widgets/DocView/lib/outline.test.ts
  - ui/src/widgets/DocView/lib/outline.ts
  - ui/src/widgets/DocsTree/index.ts
  - ui/src/widgets/TicketDocLinks/DocLinkRow.tsx
findings:
  critical: 0
  warning: 3
  info: 7
  total: 10
  necessity: 0
status: issues_found
---

# Phase 5: Code Review Report, Round 2 (UI fixes)

**Reviewed:** 2026-11-08T19:40:00Z
**Depth:** standard
**Files Reviewed:** 31 (every `ui/` file in `git diff --name-only df7a4b6..HEAD`, without `shared/api/generated/`)
**Status:** issues_found

## Summary

This round re-reviews the UI fixes for `05-REVIEW-ui-shared.md` and `05-REVIEW-ui-docs.md`, as reported in `05-REVIEW-FIX-ui.md`, and checks the 05-UI-SPEC contracts they touch.

**Method:**
- I ran two throwaway vitest probes and deleted both afterwards. `git status` is clean.
  - The first rendered about 30 hrefs through the real `Markdown` with the window at `/docs/team/a`. It also covered footnotes in default and docs mode, two Markdown instances on one page, and `importWithRecovery` with storage that throws, a timestamp from the future, and an offline-style failure.
  - The second was a copy of `DocsPage.test.tsx` with a Back (`navigate(-1)`) case added.
- The related suites pass: 22 files and 515 tests across `shared`, `DocView`, `DocsPage`, `EditDoc`, `DocComments`, `DocHistory`, `entities/Doc`, `TicketDocLinks` and `MarkdownEditor`. `tsc -b` is clean, and so is ESLint on the touched folders.

**Every round-1 Critical and Warning is fixed in code.** ui-docs WR-06 is resolved by ADR 0020 and `frontend.md:183`. The new link rule checks out:
- **App routes:** every route in `AppRouter.tsx` comes from `RoutePaths`, so every in-app route still routes in-app: `/docs/x`, `/`, `/health`, `/tickets/UL-1`, and relative references such as `../guides/x` and `?a=1`.
- **Server paths:** `/api/…`, `/mcp`, `/healthz` and `/docs/../api/v1/attachments/5` (normalised by the URL parser) become plain same-tab `<a>` links.
- **Other hosts:** `//evil.com`, `${origin}//evil.com/x` and `/.//evil.com` render as text. `/\evil.com` reaches the component as `/%5Cevil.com`, which stays on this origin.
- **Schemes:** `javascript:`, `data:` and raw HTML are dropped.
- **External links:** they keep `title`, and a badge inside a link renders as a single link.
- **Footnotes:** ids and hrefs line up: `user-content-fnref-1` → `#user-content-fn-1`, and the back-reference points back the same way. The sr-only label is hidden, and docs mode gives it no anchor.

Other fixes also hold:
- **lazyWithRetry** cannot loop: it reloads at most once per 30 s, and a storage that throws means no reload.
- **`key={path}`** drops per-page state with no extra fetches. `refetchOnMountOrArgChange` was already on, and Back still shows cached `currentData` straight away.
- **The `id` prop on `MarkdownEditor`** defaults to `undefined`. None of the existing callers (EditTicket, CommentForm, CommentsFeed, DocComments) sits inside a named `Form.Item`, so no field id leaks onto their textareas.

**New problems:**
- **WR-01:** the CR-01 fix stops the router bounce, but markdown attachment links still do not download. The attachment route accepts only a Bearer token, so the plain same-tab link now leaves the app for a raw 401. The fix report's "downloads work again" is not true.
- **WR-02:** the WR-02 scroll reset also fires on Back/Forward and on reload, so going Back loses the reader's place. The probe confirmed this.
- **WR-03:** the IN-01 Ticket invalidation leaves out `createDocPage`. That is exactly the "Create this page" path that starts from a ticket's missing doc link.

The remaining items are Info-level edge cases.

## Round-1 findings → resolved?

| Round-1 finding | Fix commit | Resolved? | Evidence / note |
|---|---|---|---|
| ui-shared CR-01 attachment links go to My work | 23ce4e7 | **Partly.** The router bounce is gone, but the download still fails (WR-01 below) | Probe: `[a](/api/v1/attachments/5)` → `<a href="/api/v1/attachments/5">` with no `data-discover`. `GET /api/v1/attachments/{id}` is Bearer-only (`api/src/core/deps.py:32`, `HTTPBearer`), so a plain navigation gets a 401. |
| ui-shared WR-01 same-origin `//host` open redirect | 23ce4e7 | Yes | Probe: `${origin}//evil.com/x` → text; `/.//evil.com` → text; `//evil.com` → text. `sameOriginPath` guards the parsed path (`Markdown.tsx:50-54`). |
| ui-shared WR-02 empty slug `id=""` / broken Copy link | d2db1ca | Yes | `rehypeHeadingIds.ts:44-45` sets no id for `''` but still advances the counter. The link slot renders only when there is an id (`Markdown.tsx:289`). `CopyHeadingLink` runs `if (anchor) replaceHash(anchor)`. |
| ui-shared WR-03 components rebuilt every render | 830218f | Yes | `BASE_COMPONENTS` and `DOCS_COMPONENTS` live at module scope, and their inputs come through `MdContext`. DocView's `renderHeadingLink` is `useCallback([linkPath])`. |
| ui-shared WR-04 nested `<a>` for a linked badge | 028f12b | Yes | Probe: one `<a href="https://github.com/x" target="_blank" rel="noopener noreferrer">Image: CI</a>`. |
| ui-shared WR-05 relative links and titles dropped | 23ce4e7 | Yes | Probe: `../guides/x` → `/docs/guides/x` (router link), `?a=1` → `/docs/team/a?a=1`, and `title="T"` is kept. See IN-05 for a side effect. |
| ui-shared WR-06 prototype-key folder label | 354bea4 | Yes | `Object.hasOwn` in `buildTree.ts:74` and `DocTags.tsx:27`, with tests. |
| ui-shared WR-07 `invalid_comment` copy | 85ebdcb | Yes | `getErrorCode.ts:80`. |
| ui-shared WR-08 no chunk-load recovery | 3638a69 | Yes | `lazyWithRetry.ts`. Probe: storage that throws → rejects with no reload; a repeat inside 30 s → rejects. Caveats in IN-04. |
| ui-shared WR-09 footnotes broken / sr-only label visible | 028f12b | Yes | Probe: ids and hrefs pair up, the sr-only h2 is visually hidden, and docs mode gives it no anchor. Caveat: ids collide across instances (IN-02). |
| ui-shared IN-01 doc writes leave the ticket Docs card stale | 2388bc8 | **Partly** | Save, archive and unarchive invalidate `Ticket`; create does not (WR-03). |
| ui-shared IN-02 Copy link inside the heading; h5/h6 not focusable | 028f12b | Partly (as reported) | h5 and h6 get `tabIndex=-1`. The button is still inside the heading, by UI-SPEC decision. |
| ui-shared IN-03 / ui-docs IN-07 app ids collide with heading ids | 88d1a78 | Mostly | `doc:comments:<id>` and `doc:linked-from:<id>`; `jumpToHeading` searches inside `[data-doc-body]`. AntD Anchor still uses `document.getElementById` (IN-01). |
| ui-shared IN-04 missing-link tooltip is hover-only | 88e7b6e | Yes | `trigger={['hover', 'focus']}` on a focusable `<Link>`. |
| ui-shared IN-05 "Create one" fails WCAG 2.5.3 | – | No (handed off) | Waiting on a UI-SPEC change. |
| ui-shared IN-06 `\p{Cn}` depends on the Unicode version | – | No (handed off) | Both ports have to change together. |
| ui-shared IN-07 dead `'docs'` invalidations | 2409bab | Yes | Removed from every write. |
| ui-docs WR-01 DocView not keyed by path | 7c1c750 | Yes | `<DocView key={path}>` (`DocsPage.tsx:241`). Both sections are keyed by `page.id` and read `currentData`. |
| ui-docs WR-02 no scroll reset on navigation | 3f8420b | Yes, but it regresses Back/Forward | See WR-02 below. |
| ui-docs WR-03 refetch moves scroll and focus | 3f8420b | Yes | The `handledNav` key is `navKey\|pagePath\|shownVersion`, so a new `page.version` from a refetch does not re-run the jump. |
| ui-docs WR-04 Archive offered on an archived page | f9e91c2 | Yes | `!page.archived` gate (`DocView.tsx:495`). |
| ui-docs WR-05 Content textarea unlabelled | c430284 | Yes | `id={ids.body}` passed to `MarkdownEditor`, then to TextArea or Mentions. |
| ui-docs WR-06 feature → feature `MarkdownEditor` imports | d502cfa (ADR) | Yes | `docs/adr/0020-features-may-import-markdown-editor.md`; `docs/pattern-library/frontend.md:183`. No other `@/features/*` import inside `features/`. |
| ui-docs WR-07 missing-section notice stale after `replaceState` | 440ba67 | Yes | `replaceHash` fires `hashchange`, and `useLiveHash` follows it. |
| ui-docs WR-08 stale-save flow | 75cb6dc | Yes | Save is disabled while `problem === 'stale'`, and Reload asks "Discard your changes?" when the form is dirty. Copy covers most fields but not all (IN-06). |
| ui-docs IN-01 long paths in `Text code` | 88d1a78, 420fe57 | Yes | `overflowWrap: 'anywhere'`. |
| ui-docs IN-02 VersionBanner hardcodes tag shapes | 0c17919 | Yes | `refreshDocPage` from the `entities/Doc` barrel. |
| ui-docs IN-03 h1 detection misses forms | cba0989 | Mostly | Edge cases remain (IN-07). |
| ui-docs IN-04 unused barrel exports | ecd3427 | Yes | |
| ui-docs IN-05 duplicate member `?version` filter | – | Kept deliberately | |
| ui-docs IN-06 focus lost after Stop editing | 43e5ec9 | Yes | `refocusEdit` plus the callback ref on Edit. |
| ui-docs IN-08 Enter in the tree does nothing | – | No (handed off) | |
| ui-docs IN-09 drawers stay open across navigation | 9857150 | Yes | |

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: Attachment links in markdown still do not download. The plain same-tab link now leaves the app for a raw 401.

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:56-60, 184-188` (also `MdImg`, `Markdown.tsx:146-147`)

**Issue:** The CR-01 fix renders `/api/v1/attachments/{id}` as `<a href>` with no `target`. The fix report says this means "downloads work again". It does not:
- `GET /api/v1/attachments/{id}` depends on `get_current_user`. That reads only an `Authorization: Bearer` header (`api/src/core/deps.py:32` `HTTPBearer`, and `_authenticate` at lines 98-124). There is no cookie or query-token path.
- The access token lives only in memory (`shared/api/tokenManager.ts`), and there is no service worker.
- So a click navigates the whole tab to a 401 JSON body, and the user leaves the SPA in the middle of the ticket.
- The same holds for every pasted screenshot. `MarkdownEditor.tsx:130-133` inserts `![name](/api/v1/attachments/n)`, and `MdImg` renders a plain `<img src>`, which cannot authenticate, so the image is broken in the body.

`widgets/AttachmentsPanel/AttachmentsPanel.tsx:18-23` already documents this limitation and works around it with a blob fetch. Round 1's premise that "before Phase 5 … the API served the file" was wrong. The problem predates Phase 5, so this fix did not cause it, but the fix did not resolve CR-01's real complaint either: an attachment link in a ticket or comment does not give you the file.

**Fix:** Treat attachment URLs on this origin as their own link kind, and fetch them with the token, as `AttachmentsPanel` does. Move the blob download helper down to `entities/Attachment` (or `shared/api`) so the shared `Markdown` can use it:
```tsx
const ATTACHMENT = /^\/api\/v1\/attachments\/(\d+)(?:[?#]|$)/
// in MdLink, before the plain <a>:
if (target.kind === 'server' && ATTACHMENT.test(target.href)) {
  return <a {...rest} href={target.href} onClick={(e) => { e.preventDefault(); void authedDownload(target.href) }}>{inner}</a>
}
// in MdImg: render through an AuthedImage (fetch with Bearer → object URL), as AttachmentsPanel does.
```
At the very least, give `server` links `target="_blank"` so the app tab survives. Also correct the claim in `05-REVIEW-FIX-ui.md`, and add a test that clicking an attachment link calls `fetch` with an `Authorization` header.

### WR-02: Back/Forward and reload now always scroll to the top, so the reader's position is lost

**File:** `ui/src/widgets/DocView/DocView.tsx:446-457`

**Issue:** `DocView` is now keyed by path (WR-01), so it remounts on every page change. That leaves `lastPath.current` `null`, so `newPage` is true on the first handled navigation of every mount, including a POP.

Example: the reader scrolls deep into page A, follows a link to B, then presses Back. A remounts from the cache, the effect runs `window.scrollTo({ top: 0 })`, and the reader is back at the top of A. A reload (also a POP in React Router) does the same once the data arrives, which overrides the browser's own scroll restoration.

The probe confirmed it. After `navigate(-1)` back to the cached `/docs/tracker/architecture`, `scrollTo` was called with `[{"top":0}]`. Round 1's WR-02 asked for a reset when another page is *opened*, not when the reader goes back to one.

**Fix:** Reset only on PUSH/REPLACE navigations:
```tsx
const navType = useNavigationType()
...
if (newPage && navType !== 'POP') window.scrollTo({ top: 0 })
```
Add a DocsPage test: open A, open B, `navigate(-1)`, and assert that `scrollTo` was not called.

### WR-03: Creating a page does not invalidate `Ticket`, so after "Create this page" from a ticket's missing link the Docs card still says the doc is missing

**File:** `ui/src/entities/Doc/api/cacheTags.ts:65-67`

**Issue:** IN-01's fix added `'Ticket'` to save, archive and unarchive, but not to `createDocPage`. A ticket's `doc_links[].exists` is resolved on read.

The flow designed for missing links goes like this:
1. The ticket's Docs card shows a missing link (`DocLinkRow`).
2. The link opens `DocNotFound`, which offers **Create this page** (`DocView.tsx:82-101`) → `/docs/_new?path=…`.
3. The lead creates the page.
4. Back on the ticket, the card still shows the warning icon and the "isn't there anymore" tooltip.

`getTicket` uses the default `keepUnusedDataFor` (60 s) and no `refetchOnMountOrArgChange` (`TicketPage.tsx:44`), so the stale card shows for up to a minute. This is the case IN-01 was about, and the fix report counts IN-01 as fixed.

**Fix:**
```ts
createDocPage: {
  invalidatesTags: (result) =>
    result ? ['DocTree', 'DocHistory', 'team', 'Ticket', { type: 'Doc', id: result.path }] : [],
},
```
Extend the IN-01 test so it covers create.

## Info

### IN-01: The AntD Anchor in the outline still looks up ids across the whole document (IN-07 is only partly fixed)

**File:** `ui/src/widgets/DocView/DocOutline.tsx:64-72`; `node_modules/antd/es/anchor/Anchor.js:123,168`; `AnchorLink.js:35-42`

**Issue:** `jumpToHeading` now searches inside `[data-doc-body]`, but AntD's `AnchorLink.handleClick` still calls its own `scrollTo(href)` after `onClick`, even when the event is `defaultPrevented`. It also finds the active link with `document.getElementById`. A heading slugged `root`, the app's mount node and a plausible "## Root" heading, therefore makes Anchor scroll towards `#root` (the top) after the instant jump, and highlights the wrong item.

**Fix:** Pass `getCurrentAnchor` and `getContainer`, or drop AntD's scroll by giving it a no-op `targetOffset`/`bounds` target. Simpler: give the app root an id the slugger cannot produce (`app:root`).

### IN-02: Footnote ids collide when several Markdown instances share a page

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:161-173, 366`

**Issue:** With `clobberPrefix: ''`, every instance produces the same `user-content-fn-1`, `user-content-fnref-1` and `user-content-footnote-label`. The probe rendered two instances and got the six ids duplicated pairwise. Footnotes in a comment then jump to the ticket body's (or doc body's) footnote, and `aria-describedby` points at the first label. Before the fix, footnotes did not work at all, so this is the new edge.

**Fix:** Use a per-instance prefix: `const uid = useId()` and `remarkRehypeOptions={{ clobberPrefix: `${uid.replace(/:/g, '')}-` }}`. Footnote hrefs then carry the same prefix (`#user-content-<uid>-fn-1`).

### IN-03: Excluding every `user-content-*` hash from the missing-section check is broader than needed

**File:** `ui/src/widgets/DocView/DocView.tsx:421-422`

**Issue:** A heading such as "User content fn 1" slugs to `user-content-fn-1`, which is the same id as the footnote target (probe). Any stale deep link whose anchor starts with `user-content-` never shows the "That section isn't on this page anymore" notice.

**Fix:** Skip the notice only when an element with that id exists in the body (`findById`), or match only `^user-content-fn(ref)?-`.

### IN-04: lazyWithRetry reloads on a network failure, and a clock that moves backwards turns recovery off

**File:** `ui/src/shared/lib/lazyWithRetry.ts:17-18, 39-50`

**Issue:** The two failure modes:
- **Offline:** "Failed to fetch dynamically imported module" also fires when the network is down. On a flaky connection (the team is mostly in Russia, behind Cloudflare), opening Docs reloads the tab into the browser's offline page instead of showing the in-app error.
- **Clock skew:** a stored timestamp in the future (the clock moved back) makes `now - last` negative, which is always `< 30 000`, so no recovery reload happens for the rest of the session. The probe confirmed this.

**Fix:** `if (navigator.onLine === false) return false` before reloading, and treat `last > now` as stale (`Math.abs(now - last) < RELOAD_WINDOW_MS`).

### IN-05: Relative links and images resolve against the current URL, so the Preview disagrees with the saved page, and relative images break

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:79, 146-147`

**Issue:** This is browser semantics, but it has visible effects:
- **Preview:** the doc editor's Preview at `/docs/_new?path=product/a` resolves `[x](y)` to `/docs/y`, while the saved page at `/docs/product/a` resolves it to `/docs/product/y`.
- **Images:** `![i](img.png)` becomes `<img src="/docs/team/img.png">` (probe). The SPA fallback returns `index.html`, so the image is always broken.
- **Case:** `/Docs/x` is outside the case-sensitive allow-list, so it does a full page load even though the router would match it.

**Fix:** In the editor, resolve against the target path (`/docs/${values.path}`) through a `baseHref` prop. Render relative images as alt text, the way unresolvable images are. Lowercase the segment before the `APP_SEGMENTS` lookup.

### IN-06: "Copy my text" leaves out the ADR status, superseded-by and visibility

**File:** `ui/src/features/EditDoc/DocEditor.tsx:306-317`

**Issue:** The fix commit says "Copy and Reload keep every field". Reload deliberately keeps nothing (it confirms, then replaces the form). Copy includes the title, labels, change note and body, but not the status, superseded-by or visibility. A lead who changed an ADR to Superseded or made a page lead-only loses those changes silently after Reload.

**Fix:** Add `Status:`, `Superseded by:` and `Visible to:` lines when they differ from `loaded`. Alternatively, keep the picker fields across Reload and replace only the text fields.

### IN-07: `startsWithOwnTitle` edge cases

**File:** `ui/src/widgets/DocView/DocView.tsx:113-117`

**Issue:** Three cases go wrong:
- A bare `#` h1 followed by more lines (`#\n\nBody`) is missed: `$` without the `m` flag only matches at the end of the input.
- A CRLF setext heading (`Title\r\n===\r\n`) is missed.
- A fence line directly followed by `===` (```` ```\n=== ````) counts as a setext h1.

The first two give two h1s. The third hides the page title.

**Fix:** Normalise `\r\n` to `\n`, use `(?:[ \t]|\n|$)` after `#`, and leave fence openers (`` ` ``/`~` runs of 3+) out of the setext branch.

---

_Reviewed: 2026-11-08T19:40:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
