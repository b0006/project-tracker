---
phase: 05-team-docs-and-architecture-space
reviewed: 2026-11-08T17:58:00Z
depth: standard
files_reviewed: 26
files_reviewed_list:
  - ui/src/shared/ui/Markdown/Markdown.tsx
  - ui/src/shared/ui/Markdown/rehypeHeadingIds.ts
  - ui/src/shared/lib/docAnchor.ts
  - ui/src/shared/lib/hooks/useDocumentTitle.ts
  - ui/src/shared/lib/hooks/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/const/router.ts
  - ui/openapi-config.mjs
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/entities/Doc/api/cacheTags.ts
  - ui/src/entities/Doc/index.ts
  - ui/src/entities/Doc/lib/buildTree.ts
  - ui/src/entities/Doc/model/types.ts
  - ui/src/entities/Doc/ui/DocTags.tsx
  - ui/src/entities/Comment/api/commentApi.ts
  - ui/src/entities/Ticket/index.ts
  - ui/src/entities/Ticket/model/types.ts
  - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/src/widgets/TicketDocLinks/TicketDocLinks.tsx
  - ui/src/widgets/TicketDocLinks/DocLinkRow.tsx
  - ui/src/widgets/TeamView/SpecProgressPanel.tsx
  - ui/src/widgets/GitHubStatus/jobCopy.ts
  - ui/src/widgets/GitHubStatus/JobsCard.tsx
  - ui/src/pages/TicketPage/TicketPage.tsx
findings:
  critical: 1
  warning: 9
  info: 7
  total: 17
  necessity: 1
status: issues_found
---

# Phase 5: Code Review Report (UI shared, entities, widgets)

**Reviewed:** 2026-11-08T17:58:00Z
**Depth:** standard
**Files Reviewed:** 26
**Status:** issues_found

## Summary

I reviewed the Phase 5 diff `d97b537..HEAD` for the 26 listed files. The co-located tests were read as context. Each Markdown claim below was checked by rendering it through the real component in a throwaway vitest probe, which was deleted afterwards. The probe confirmed CR-01, WR-01, WR-04, WR-05 and WR-09. The prototype-key label in WR-06 was confirmed the same way.

What holds up:
- rehype-sanitize runs before `rehypeHeadingIds`, so the ids come from the slug and no raw HTML gets through.
- `javascript:` and `data:` links are stripped by the sanitizer, and `EXTERNAL` only allows http(s) and mailto.
- A protocol-relative `//host` href is refused.
- Backslash hosts cannot reach the component: `mdast-util-to-hast` runs `normalizeUri`, which encodes `\` as `%5C`.
- External images render as links.
- The slugger is created fresh on each run, so StrictMode double renders are safe.
- FSD direction and barrel-only imports are respected everywhere. No deep slice imports were found.
- Comment writes now invalidate the ticket, as D-09 requires.

The main defect is the new in-app link rule. It sends every `/…` href through the router. Attachment links (`/api/v1/attachments/{id}`, which the editor inserts for non-image uploads) now bounce to My work instead of downloading. This breaks every ticket and comment that has a file attached (CR-01).

The same rule has an open-redirect gap. A same-origin absolute URL with a `//host` path becomes a same-tab off-site link (WR-01).

Other problems:
- Empty-slug headings corrupt the address bar when their Copy link is used (WR-02).
- The component map is rebuilt on every render, so every heading remounts and loses focus (WR-03).
- Nested anchors, silently dropped relative links and broken footnotes (WR-04, WR-05, WR-09).
- A prototype-key lookup in the tree builder (WR-06).
- An unmapped `invalid_comment` code (WR-07).
- The new lazy route has no chunk-load recovery (WR-08).

## Critical Issues

### CR-01: The in-app link rule breaks every attachment link in tickets and comments. Clicking one goes to My work.

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:34-35, 104-107`

**Issue:** `inAppPath` returns any href that starts with one `/` as a router path, and the `a` override renders it as `<Link to={path}>`.

Non-image uploads are inserted as `[file.pdf](/api/v1/attachments/{id})`. The URL comes from `api/src/services/attachment_service.py:79`, and the editor inserts it at `features/MarkdownEditor/MarkdownEditor.tsx:131`.

Those links now render as router links. The probe output was `<a href="/api/v1/attachments/5" data-discover="true">`. A click therefore navigates on the client side. No app route matches, so `AppRouter.tsx:137` (`path="*"` → `<Navigate to="/">`) redirects the user to My work. The file never downloads.

Before Phase 5 the default `<a href>` did a full navigation, and the API served the file. This is a regression on all existing ticket and comment markdown, not only docs.

The UI-SPEC is inconsistent here. Line 424 says "`href` starting with `/`". Line 20 and U29 scope the rule to links to `/docs/…`. The implementation followed the broader wording.

**Fix:** Route only SPA paths through the router. Let server paths do a normal same-tab navigation:
```tsx
const SERVER_PATH = /^\/(api|mcp)(\/|$|\?|#)/
// in `a`:
const path = inAppPath(href)
if (path !== null) {
  return SERVER_PATH.test(path) ? <a href={path}>{inner}</a> : <Link to={path}>{inner}</Link>
}
```
Or limit `<Link>` to the documented scope (`/docs/…` plus known `RoutePaths`). Add a test for `[f](/api/v1/attachments/5)` that asserts a plain `<a>` with no `data-discover`.

## Warnings

### WR-01: A same-origin absolute URL with a `//` path becomes an off-site link in the same tab (open redirect)

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:36-39`

**Issue:** The `//` / `/\` guard only runs on relative hrefs. For an absolute same-origin URL, `new URL('https://ulbi.soadap.com//evil.com/login').pathname` is `//evil.com/login`. A path of `/.//evil.com` behaves the same way.

The origin check passes, and the returned path `//evil.com/login` goes to `<Link to>`. React Router's `parseToInfo` (react-router 7.14.2) treats `//…` as absolute. It sees a different origin and renders a plain `<a href="//evil.com/login">`, with no `target` and no `rel`. The probe confirmed this.

So a link that looks internal leaves the app in the same tab. This bypasses the "external links open in a new tab with noopener" rule (UI-SPEC line 424) and the stated `//` guard.

**Fix:** Apply the same guard to the parsed path:
```ts
const url = new URL(href)
if (url.origin !== window.location.origin) return null
const path = `${url.pathname}${url.search}${url.hash}`
return path.startsWith('//') || path.startsWith('/\\') ? null : path
```
Add a test with `${origin}//evil.com/x`.

### WR-02: A heading whose slug is empty gets `id=""` and a Copy link that rewrites the address bar to the wrong page

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:159`, `ui/src/shared/ui/Markdown/rehypeHeadingIds.ts:36` (effect in `ui/src/widgets/DocView/DocView.tsx:177-178`)

**Issue:** `slugify` removes symbols and punctuation, so headings like `## ✅`, `## 🚀` or `## !!!` slug to `''`. `rehypeHeadingIds` sets `id: ''`, which is an invalid empty id. The heading component's `id !== undefined` test passes, so `renderHeadingLink('', …)` renders a Copy link.

In `CopyHeadingLink`, `getRouteDoc(path, '')` has no `#`, because the empty anchor is falsy. `route.slice(route.indexOf('#'))` then becomes `route.slice(-1)`, the last character of the route. `history.replaceState(…, 's')` turns `/docs/team/notes` into `/docs/team/s` behind the router's back. A reload or a shared URL then opens the wrong page, and the copied link has no anchor.

A duplicate empty heading gets `-1`, which works but is meaningless.

**Fix:** In Markdown, render the link slot only for a non-empty id: `{id ? renderHeadingLink?.(id, …) : null}`. In `rehypeHeadingIds`, skip setting `id` when the slug is `''`, but still call `slug()` so the duplicate counters stay aligned with the server. Also guard `CopyHeadingLink`: `const i = route.indexOf('#'); if (i >= 0) replaceState(…, route.slice(i))`.

### WR-03: The component map is rebuilt on every render, so each parent re-render remounts every heading, its Copy link and every paragraph

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:89-183`

**Issue:** `components` and the per-heading arrow functions are created inside render. react-markdown uses them as element types. Every render of `Markdown` therefore gives React new component types, and it unmounts and remounts the whole rendered body.

DocView's page query uses `refetchOnFocus: true` (`DocView.tsx:345`), and `renderHeadingLink` is a new inline function on each render (`DocView.tsx:499`). So returning to the tab re-renders DocView twice, through `isFetching`, and replaces every heading node.

Focus on a Copy link button, or on a heading that `jumpToHeading` just focused (`tabIndex={-1}`), drops to `<body>`. That is an accessibility regression for keyboard and screen-reader users. The `p`/`li` overrides had this pattern before, but headings now hold interactive, focus-target content, which makes it user-visible.

**Fix:** Define the components once at module scope, or `useMemo` them on stable inputs. Pass `token`, `headingIds`, `ticketRe` and `renderHeadingLink` through a small React context, or keep `renderHeadingLink` in a ref, so the component identities never change:
```tsx
const MdCtx = createContext<{ token: Token; renderHeadingLink?: …; ticketRe: RegExp }>(…)
const H2 = ({ node, id, children }: …) => { const c = useContext(MdCtx); return <h2 …>{children}{id && c.renderHeadingLink?.(id, hastText(node))}</h2> }
const COMPONENTS: Components = { h2: H2, … }
```

### WR-04: A linked external image (a README badge) renders as nested `<a>` elements

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:90-103, 104-117`

**Issue:** `[![CI](https://img.shields.io/x.svg)](https://github.com/x)` renders `<a href="https://github.com/x" …><a href="https://img.shields.io/x.svg" …>Image: CI</a></a>`, which the probe confirmed. Nested interactive content is invalid HTML, and React warns about it ("<a> cannot be a descendant of <a>"). The click goes to the inner image URL, not the outer link target, and assistive technology announces two links.

Badge-in-link is very common in repo markdown that `docs_sync` imports.

**Fix:** In the `a` override, inspect `node`. When its only child is an `img`, render one link: `<a href={href} {...NEW_TAB}>Image: {alt || hostOf(src)}</a>`. Alternatively, have `img` render plain text `Image: …` when it is inside a link, by passing an `inLink` flag through context.

### WR-05: Relative links and link titles are now silently dropped in all markdown

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:104-117`

**Issue:** Anything that is not a `/` path, a same-origin URL, `#…`, http(s) or mailto falls through to `<>{inner}</>`. The probe showed `[rel](docs/x.md)` and `[q](?a=1)` rendering as plain text. The `title` attribute is also dropped: `[t](https://e.com "Title")` loses it.

Before Phase 5 these were real `<a href>` links in tickets and comments. A lead writing a team page with `[next](../guides/x)` gets text with no warning. The sync rewrites relative links only for repo pages (UI-SPEC line 425), not for team pages.

UI-SPEC line 424 says only "any other **scheme** is dropped by the sanitiser". A relative reference is not a scheme.

**Fix:** Resolve relative references against `window.location.href`, then run the result through `inAppPath`. That turns `../guides/x` on `/docs/team/a` into `/docs/guides/x` as a router link. Pass `title` through on both `<a>` and `<Link>`.

### WR-06: Prototype-key lookup in `labelFor`: a page under `constructor/` gets the `Object` function as its folder label

**File:** `ui/src/entities/Doc/lib/buildTree.ts:73`

**Issue:** `GROUP_LABELS[prefix]` is a plain object lookup. `constructor` is a valid doc path segment (`[a-z0-9-]`, not reserved), and `GROUP_LABELS['constructor']` is `Object`, which is truthy.

A probe confirmed it: `buildTree` and `breadcrumbLabels` return `typeof label === 'function'` for `constructor/notes`. The tree node and the breadcrumb then render a function as a React child, so the label is empty and React logs a warning. `byTitle(a.label, …)` calls `.localeCompare` on that label, which throws whenever the function ends up as the left operand of the sort comparator.

`DocTags.tsx:27` (`STATUS[status]`) uses the same pattern. It is guarded today only because the server validates `status`.

**Fix:** `if (!prefix.includes('/') && Object.hasOwn(GROUP_LABELS, prefix)) return GROUP_LABELS[prefix]`, or use a `Map`. Do the same in `DocStatusTag`. Add a `constructor/x` case to the buildTree tests.

### WR-07: The docs service's `invalid_comment` code has no copy, so doc-comment validation errors show the generic message

**File:** `ui/src/shared/api/getErrorCode.ts:65-79`

**Issue:** `docs_service._comment_body` raises `422 invalid_comment` for an oversized comment (`api/src/services/docs_service.py:1477`). It is the only new docs error code missing from `ERROR_COPY`. U35 requires one static line for each new code. `errorMessage('invalid_comment')` returns `GENERIC_ERROR`, so the author never learns that the comment was too long. DocComments has no client-side length cap.

**Fix:** Add `invalid_comment: 'A comment needs text and must be under 10,000 characters.'`, using the actual `COMMENT_MAX_CHARS`.

### WR-08: The first lazy route has no chunk-load recovery, so after any deploy, open tabs crash to the app-wide error screen on Docs

**File:** `ui/src/app/providers/router/AppRouter.tsx:47`

**Issue:** `lazy(() => import('@/pages/DocsPage'))` loads a hashed chunk. A deploy replaces the UI container's `dist`, so a tab opened before the deploy asks for a chunk that no longer exists. The import rejects, `AppErrorBoundary` replaces the whole app, sidebar included, with "Something went wrong on this page". `React.lazy` caches the rejection, so every later visit to Docs in that tab fails the same way until a manual reload.

Earlier pages were eager, so this failure mode is new in Phase 5.

**Fix:** Reload once on a preload or chunk error:
```ts
window.addEventListener('vite:preloadError', (e) => {
  if (!sessionStorage.getItem('chunk-reload')) { sessionStorage.setItem('chunk-reload', '1'); e.preventDefault(); location.reload() }
})
```
Or wrap the import in a retry that calls `location.reload()` on failure.

### WR-09: Footnotes break: the `a` override drops `id` and `aria-*`, and in docs mode the hidden footnote label turns into a visible, linkable section

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:104-117, 155-161`

**Issue:** remark-gfm footnotes produce `<a id=… aria-describedby="footnote-label" data-footnote-ref>`. The `a` override rebuilds the anchor with only `href`, which the probe confirmed (`<a href="#user-content-fn-1">1</a>`). The `↩` back-reference therefore has no target, and the reference loses its description. This affects tickets and comments too.

In docs mode, the generated `<h2 id="footnote-label" class="sr-only">Footnotes</h2>` goes through `rehypeHeadingIds`, which overwrites the id with `footnotes`. It also goes through the h2 override, which drops `className`. The screen-reader-only label becomes a visible styled h2 with a Copy link, and that anchor is not one of the server's sections.

**Fix:** Pass through the remaining props in `a`:
```tsx
a: ({ node: _n, href, children: inner, ...rest }) => { …; return <a {...rest} href={href}>{inner}</a> }
```
In `rehypeHeadingIds`, skip elements inside `section[data-footnotes]`. Keep `className` in the heading override, and render no link slot when `className` includes `sr-only`.

## Info

### IN-01: Doc writes never invalidate `Ticket`, so the ticket Docs card can be stale for up to 60 s

**File:** `ui/src/entities/Doc/api/cacheTags.ts:61-113`, `ui/src/pages/TicketPage/TicketPage.tsx:44`

**Issue:** `doc_links[].exists`, `page_title` and `section_heading` are resolved server-side when the ticket is read. Archiving a page, renaming a heading or changing visibility does not invalidate `Ticket`, and `useGetTicketQuery` has no `refetchOnMountOrArgChange`. Going back to a ticket within `keepUnusedDataFor` shows the old titles and "exists".

**Fix:** Add `'Ticket'` (the list-wide tag) to the save, archive and unarchive invalidations, or use `refetchOnMountOrArgChange: true` on the ticket query.

### IN-02: The Copy link button sits inside the heading, and h5/h6 are not focusable

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:155-161`

**Issue:** The heading's accessible name becomes "Overview Copy link to Overview", which pollutes screen-reader heading navigation. `tabIndex={-1}` is set only on h1-h4, but `rehypeHeadingIds` gives h5/h6 server anchors too. A ticket deep link to an h5 section scrolls to it, but `jumpToHeading`'s `focus()` does nothing there.

**Fix:** Render the button as a sibling, or wrap the heading text in a span and set `aria-labelledby` on it. Set `tabIndex={-1}` on h5/h6 too, via a pass-through override in docs mode.

### IN-03: Unprefixed heading ids can collide with the app's own ids

**File:** `ui/src/shared/ui/Markdown/Markdown.tsx:189`, `ui/src/widgets/DocView/CommentsSection.tsx:50`, `ui/src/widgets/DocView/LinkedFromSection.tsx:24`

**Issue:** Running after sanitize removes the `user-content-` clobber prefix by design (D-08). A heading "Doc comments 42" on page 42 produces `id="doc-comments-42"`, which comes earlier in tree order, so the Comments section's `aria-labelledby` points at the body heading. I searched for an exploitable global-clobbering sink (`typeof process`/`global` checks, `getElementById` lookups) and found none beyond this collision.

**Fix:** Namespace the app's own ids with a character the slug can never produce. `slugify` keeps `_` (Pc) but `:` is removed, so `useId()`-style ids such as `:r1:` or a `doc:comments:42` prefix are safe.

### IN-04: The missing-link tooltip opens on hover only

**File:** `ui/src/widgets/TicketDocLinks/DocLinkRow.tsx:40`

**Issue:** The explanation ("This link points to a doc that isn't there anymore…") is not reachable by keyboard. `RepoTag` uses `trigger={['hover', 'focus']}` for the same reason.

**Fix:** Add `trigger={['hover', 'focus']}`, or put the text in the link's `aria-describedby`.

### IN-05: The "Create one" button fails WCAG 2.5.3 (label in name)

**File:** `ui/src/widgets/TeamView/SpecProgressPanel.tsx:60`

**Issue:** The visible text is "Create one", but the accessible name is "Create an architecture page for spec:login", which does not contain the visible text. A voice-control user saying "click Create one" gets no match. The UI-SPEC prescribes this name (line 357).

**Fix:** Start the accessible name with the visible label, for example `aria-label={`Create one: architecture page for ${row.label}`}`, and update the UI-SPEC.

### IN-06: `\p{Cn}` makes anchors depend on the Unicode version

**File:** `ui/src/shared/lib/docAnchor.ts:12`

**Issue:** "Unassigned" is defined by each runtime's Unicode tables: Python's `unicodedata` versus the browser's ICU. A letter assigned in a newer Unicode version (for example CJK Extension I in 15.1) is removed by one port and kept by the other. The anchors then differ, so a ticket deep link reports "Missing section". The shared cases file cannot catch this, because CI runs a single Node version.

**Fix:** Remove only the explicitly listed categories (drop `\p{Cn}`) on both sides, or record the accepted drift in the docAnchor docstring.

### IN-07: Already-defended-elsewhere: invalidating the generated `'docs'` tag does nothing

**File:** `ui/src/entities/Doc/api/cacheTags.ts:63, 69, 92, 104`
**Category:** necessity

**Issue:** All seven generated docs queries have their `providesTags` overridden in this file: getDocPage, listDocTree, searchDocs, listDocVersions, getDocVersion, listDocComments and listDocBacklinks (lines 30-53). No query provides `'docs'` any more (generated file lines 129-217), so `'docs'` in the create, save, archive and unarchive invalidations never matches anything. It can only affect a future generated docs query that is not overridden.

**Fix:** Remove `'docs'` from the invalidation lists. Alternatively, keep it and document that it is a catch-all for un-enhanced future endpoints. That intent is a judgment call, which is why this is Info.

---

_Reviewed: 2026-11-08T17:58:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
