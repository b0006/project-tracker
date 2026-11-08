---
phase: 05-team-docs-and-architecture-space
fixed_at: 2026-11-08T18:53:49Z
review_path: .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-R2-ui.md
iteration: 2
findings_in_scope: 10
fixed: 8
skipped: 2
status: partial
---

# Phase 5: Code Review Fix Report, Round 2 (UI)

**Fixed at:** 2026-11-08T18:53:49Z
**Source review:** `05-REVIEW-R2-ui.md` (3 warnings, 7 info)
**Iteration:** 2
**Scope:** WR-01..WR-03, plus the cheap and safe Info items IN-02, IN-03, IN-05 (part), IN-06 and IN-07. IN-01 and IN-04 are left with a disposition. The fixer owned `ui/` only. It did not touch `ui/src/shared/lib/docAnchor.ts` or `docAnchor.cases.json`, which the parallel API fixer owned.

**Summary:**
- Findings in scope: 10
- Fixed: 8 (IN-05 only partly)
- Skipped with a disposition: 2 (IN-01, IN-04)

## Verification

The gates ran in the **main checkout** (`workflow.use_worktrees: false`), with the parallel API fixer's commits up to `65f471e` in the tree:
- `npm --prefix ui test`: 94 files, 1344 tests passed.
- `npm --prefix ui run lint`: exit 0.
- `npm --prefix ui run build` (`tsc -b` + `vite build`): exit 0. Only the usual chunk-size warning.

The new WR-02 test was checked against the old code: it fails with the old `if (newPage)` line and passes with the fix.

## Fixed Issues

### WR-01: Attachment links in markdown still did not download

**Files modified:** `ui/src/shared/api/attachmentFile.ts` (new), `ui/src/shared/api/index.ts`, `ui/src/shared/ui/Markdown/AttachmentFile.tsx` (new), `ui/src/shared/ui/Markdown/Markdown.tsx`, `ui/src/shared/ui/Markdown/Markdown.test.tsx`
**Commit:** bdf42b3
**Status:** fixed: requires human verification (check a real browser: new tab, popup blocker, Safari)

**Applied fix:**
- `shared/api/attachmentFile.ts` holds the shared helpers:
  - `attachmentPath` matches `/api/v1/attachments/{id}`.
  - `fetchAttachment` fetches with the in-memory Bearer token. On a 401 it refreshes once through `refreshAccessToken` and retries. A failure throws `{status, data}`, which `getErrorCode` maps. The blob type comes only from the server's sniffed type, and only for PNG, JPEG, GIF and WebP. Anything else becomes `application/octet-stream`.
  - `saveBlob` saves the file and revokes the URL on the next tick.
  - `openAttachment` opens an inline image in a new tab from a blob URL, revoked after 60 s. Any other file downloads under its `Content-Disposition` name. So does an image when the popup blocker refuses the tab.
  - These live in `shared` because `shared` cannot import `entities/Attachment`.
- **Links.** A same-origin attachment link, relative or absolute (`${origin}/api/v1/attachments/7?x=1`), renders as `AttachmentLink`. The href stays the real path. A click or middle click calls `preventDefault` and opens or downloads the file. Errors show as a mapped `message.error`.
- **Images.** A same-origin attachment image, such as a pasted screenshot, renders as `AttachmentImage`. It fetches the file with the token and shows it from an object URL. The URL is revoked on unmount and when the path changes. If the file is not an inline type, or the fetch fails, it shows as a link to the file instead (plain text inside a link).
- **CSP.** It stays as it is. `ui/nginx.conf` already allows `img-src 'self' blob:`, and `connect-src 'self'` covers the fetch. `nginx.conf` is unchanged.
- **Tests:**
  - the click calls `fetch` with `Authorization: Bearer …`, is `defaultPrevented`, and downloads under the server's name;
  - an absolute same-origin URL behaves the same;
  - an image opens a new tab with a blob typed `image/png`;
  - a 403 shows "Only a lead can do that." and saves nothing;
  - an expired token refreshes once and the fetch retries with the new token;
  - a screenshot renders from a blob URL, revoked on unmount;
  - a non-image falls back to a link;
  - a non-attachment same-origin image is still a plain `<img>`.
- The false "downloads work again" claim in `05-REVIEW-FIX-ui.md` (CR-01 row) now carries a correction note.
- Not changed: `widgets/AttachmentsPanel` keeps its own copy of the blob fetch, because its tests mock the `@/shared/api` barrel export by export. Moving it to `fetchAttachment`/`saveBlob` is a small follow-up.

### WR-02: Back/Forward and reload scrolled to the top

**Files modified:** `ui/src/widgets/DocView/DocView.tsx`, `ui/src/pages/DocsPage/DocsPage.test.tsx`
**Commit:** 4dcf034
**Status:** fixed: requires human verification (logic)

**Applied fix:**
- `DocView` reads `useNavigationType()`. The scroll to the top runs only when `newPage && navigationType !== 'POP'`, so Back, Forward and a reload leave the scroll to the browser. A deep-link hash still jumps, and the title still gets focus.
- New DocsPage test: open A, open B (scrolls to the top), go Back with `navigate(-1)`. It asserts that `scrollTo` is not called.

### WR-03: createDocPage did not invalidate Ticket

**Files modified:** `ui/src/entities/Doc/api/cacheTags.ts`, `ui/src/entities/Doc/api/cacheTags.test.ts` (new)
**Commit:** 0f59039

**Applied fix:**
- `createDocPage` now also invalidates `'Ticket'`, and the tag-scheme comment names the create.
- New store-level test: a probe query provides `{type: 'Ticket'}`. Each of create, save, archive and unarchive must refetch it. The probe avoids importing `entities/Ticket`.

### IN-02: Footnote ids collided across Markdown instances

**Files modified:** `ui/src/shared/ui/Markdown/Markdown.tsx`, `ui/src/shared/ui/Markdown/footnoteIds.ts` (new), `ui/src/shared/ui/Markdown/index.ts`, `ui/src/shared/ui/Markdown/Markdown.test.tsx`
**Commit:** 1e3aa95

**Applied fix:**
- **Prefixes.** Each instance passes its own remark-rehype `clobberPrefix`. Default mode uses `Md<useId>-`. A doc body uses a fixed `Doc-`, so a footnote deep link still lands after a reload. The sanitiser still adds `user-content-` in front.
- **Label id.** remark-rehype does not prefix the footnotes label id, so `MdLink` and the sr-only h2 rename `user-content-footnote-label` to the instance's own label id. That covers the id and `aria-describedby`.
- **No collision with headings.** Both prefixes start with a capital letter, and a heading slug is always lowercase. `isFootnoteAnchor` exports that rule from the Markdown barrel.
- **Test:** three instances on one page (two default, one docs) render 9 unique ids. Every reference resolves inside its own body.

### IN-03: Every `user-content-*` hash skipped the missing-section notice

**Files modified:** `ui/src/widgets/DocView/DocView.tsx`, `ui/src/widgets/DocView/DocView.test.tsx`
**Commit:** 9d71457

**Applied fix:**
- The exemption is now `isFootnoteAnchor(anchor)`, which follows from IN-02's prefixes. `#user-content-fn-1` (a possible heading slug) gets the notice again. `#user-content-Doc-fn-1` does not.
- Tested both ways.

### IN-05 (partly): `/Docs/x` did a full page load; relative images were broken

**Files modified:** `ui/src/shared/ui/Markdown/Markdown.tsx`, `ui/src/shared/ui/Markdown/Markdown.test.tsx`
**Commit:** 8bf55df

**Applied fix:**
- The app-segment lookup is lowercased, so `/Docs/x` is a router link, matching the router's case-insensitive matching.
- A relative image src (`img.png`) renders as its alt text instead of an `<img>` that always hits the SPA fallback. Rooted paths and absolute URLs are unchanged.
- **Not done:** resolving relative links in the doc editor's Preview against the target path through a `baseHref` prop. See Handoffs.

### IN-06: Copy my text left out the status, superseded-by and visibility

**Files modified:** `ui/src/features/EditDoc/DocEditor.tsx`, `ui/src/features/EditDoc/EditDoc.test.tsx`
**Commit:** f8385ec

**Applied fix:**
- `myText()` adds `Status:`, `Superseded by:` and `Visible to:` lines, with the UI labels, when they differ from the loaded version.
- Tests cover a changed ADR and an untouched ADR, which gets no extra lines.

### IN-07: `startsWithOwnTitle` edge cases

**Files modified:** `ui/src/widgets/DocView/DocView.tsx`, `ui/src/widgets/DocView/DocView.test.tsx`
**Commit:** 3c50b71
**Status:** fixed: requires human verification (regex logic)

**Applied fix:**
- `\r\n?` is normalised to `\n` before the test.
- `#` may be followed by a newline.
- The setext branch refuses a first line that opens a fence (`` ``` `` or `~~~`).
- New table cases:
  - a bare `#` followed by lines → one h1;
  - a CRLF setext heading → one h1;
  - a backtick or tilde fence over `===` → the title is synthesized.

## Skipped Issues

### IN-01: AntD Anchor still looks up ids across the whole document

**File:** `ui/src/widgets/DocView/DocOutline.tsx:64-72`
**Reason:** Disposition: deferred.
- The safe fix needs changes in more than one layer. One option is to give the app root an id that no slug can produce, which touches `index.html`/`main.tsx` and any CSS or tests that use `#root`. The other is to replace AntD Anchor's own scroll and active-link tracking with `getContainer`/`getCurrentAnchor`.
- The only realistic trigger is a heading slugged `root`.
- Hint for the follow-up: IN-02 showed that an id with a capital letter can never collide with a slug. So `id="App-root"` (with `main.tsx` updated) is the smallest fix.

**Original issue:** AntD `AnchorLink.handleClick` scrolls with `document.getElementById` after `onClick`, so a `## Root` heading scrolls towards the app's `#root` mount node and highlights the wrong item.

### IN-04: lazyWithRetry reloads when offline; a clock that moves back disables recovery

**File:** `ui/src/shared/lib/lazyWithRetry.ts:17-18, 39-50`
**Reason:** Disposition: out of this round's requested scope, left for a follow-up. The fix is two lines and safe: `if (navigator.onLine === false) return false` before the reload, and `Math.abs(now - last) < RELOAD_WINDOW_MS`, with two cases added to `lazyWithRetry.test.ts`.
**Original issue:** an offline chunk failure reloads the tab into the browser's offline page. A stored timestamp in the future blocks recovery for the rest of the session.

## Handoffs

- **IN-05 rest (UI-SPEC decision):** the doc editor's Preview resolves `[x](y)` against `/docs/_new?path=…` and the saved page resolves it against `/docs/<path>`. Fixing that needs a `baseHref` prop on `Markdown`, passed by `DocEditor` as `/docs/${values.path}`.
- **AttachmentsPanel dedupe:** move `widgets/AttachmentsPanel` onto `fetchAttachment`/`saveBlob` from `@/shared/api`, and update its barrel mock. This would also give it the refresh-on-401 behaviour.
- **Dev only, no action in prod:** in dev the API runs on another origin (`VITE_API_BASE_URL`), so `Content-Disposition` cannot be read without `Access-Control-Expose-Headers`, and downloads fall back to `attachment-<id>`. In prod, nginx serves the same origin and the real name is used. Exposing the header would be an `api/` CORS change, which belongs to the API fixer if anyone wants it.
- **No nginx.conf change was needed.** `img-src 'self' blob:` already allows the object-URL images.

---

_Fixed: 2026-11-08T18:53:49Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
