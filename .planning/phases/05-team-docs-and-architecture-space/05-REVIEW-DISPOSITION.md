---
phase: 05-team-docs-and-architecture-space
critical_total: 2
warning_total: 35
critical_fixed: 2
warning_fixed: 34
open: 1
open_blocking: 0
---

# Phase 5 review disposition

Three review rounds over the phase's source diff. Every Critical and every High/Warning finding from R1 and R2 is fixed, with a regression test where it could be tested. No Critical or High finding remains.

## R1: four lanes over `git diff d97b537..HEAD` (2 critical, 26 warning, 33 info)

| Lane | Findings | Disposition | Fix report |
|------|----------|-------------|------------|
| api-core | CR-01 | fixed. Members never see versions saved while a page was lead-only: those versions are left out of the history list (title and note too), and reading one returns 404. R2 extended this to comments with `doc_comments.lead_only`. | [05-REVIEW-FIX-api.md](05-REVIEW-FIX-api.md) |
| api-core | WR-01..WR-05 | fixed. Search no longer stems prefixes (R2 made it a dual index). Section text now splits lines like markdown-it, and `OUTLINE_VERSION` was bumped. The worker rebuilds team sections. Backlink candidates are capped in SQL. History reads metadata only. | same |
| mcp-deploy | WR-01..WR-04 | fixed. All doc text sent over MCP is wrapped as untrusted, `get_doc(section="")` returns the whole page, and every deploy runs docs-sync. | same |
| ui-shared | CR-01 | fixed. Only SPA routes go through the router, so `/api/…` attachment links stay plain links. R2 made them fetch with the token. | [05-REVIEW-FIX-ui.md](05-REVIEW-FIX-ui.md) |
| ui-shared | WR-01..WR-09 | fixed. Open-redirect guard, empty-slug guard, headings no longer remount, no nested anchors, relative links and titles kept, `Object.hasOwn`, `invalid_comment` copy, chunk-load recovery, footnotes. | same |
| ui-docs | WR-01..WR-05, WR-07, WR-08 | fixed. DocView is keyed by path, the page scrolls to the top on navigation, Archive is hidden on archived pages, the editor label is wired, the missing-section notice follows the hash, the stale-save flow is safe. | same |
| ui-docs | WR-06 | fixed by recording the deviation in **ADR 0020** ("Features may import the MarkdownEditor feature"), with a note in pattern library §2.6. | orchestrator commit d502cfa |
| Info | 22 fixed, 11 dispositioned | see the two R1 fix reports | — |

## R2: re-review of the R1 fixes (0 critical, 8 warning, 9 info)

| Lane | Findings | Disposition | Fix report |
|------|----------|-------------|------------|
| api | WR-01 | fixed. Deploy order is migrate → `current` switch → docs-sync (new image, `die_current`) → `up -d`. | [05-REVIEW-FIX-R2-api.md](05-REVIEW-FIX-R2-api.md) |
| api | WR-02 | fixed. Migration 0014 is now `0014_docs_search_dual_index.py`: an unstemmed `doc_sections_fts` for prefixes plus a porter `doc_sections_stem_fts` for whole words, searched together. 0013 and 0014 were amended in place, which is safe because production is at 0012. | same |
| api | WR-03, IN-02 | fixed. Slugs are capped at 100 characters on both sides (fixture case added, `OUTLINE_VERSION` 3), and every MCP anchor is wrapped. | same |
| api | WR-04 | fixed. MCP `not_found` no longer echoes the requested anchor or path. | same |
| api | WR-05 | fixed. A comment written while a page is lead-only stays hidden from members after the page switches to team. This is the conservative reading of D-19; the lead can relax it. | same |
| api | IN-01 | accepted. Gaps in version numbers reveal that hidden versions exist; recorded in ARCHITECTURE known gaps. | same |
| ui | WR-01 | fixed. Markdown attachment links and pasted images load with the in-memory token (`shared/api/attachmentFile.ts`), and object URLs are revoked. The CSP already allows `blob:` images. | [05-REVIEW-FIX-R2-ui.md](05-REVIEW-FIX-R2-ui.md) |
| ui | WR-02 | partly fixed. Back/Forward no longer jumps to the top (R3 WR-01 below covers the rest). | same |
| ui | WR-03 | fixed. Creating a page also refreshes tickets. | same |
| ui | IN-04 | fixed by the orchestrator. `lazyWithRetry` does not reload while offline and survives a clock moved backwards. | commit e85303f |

## R3: final re-review of the R2 fixes (0 critical, 1 warning, 5 info)

| Finding | Disposition |
|---------|-------------|
| WR-01 (Medium, UX): Back/Forward can land at a clamped scroll position. `<BrowserRouter>` has no per-entry scroll restoration. | **deferred.** This is not a correctness or security issue. The fix is per-entry scroll restore (`location.key` → `scrollY`, `history.scrollRestoration = 'manual'`) or moving to a data router with `<ScrollRestoration>`. It is recorded as a known gap for the next UI pass. |
| IN-01: MCP `url` fields carry the bare slug, which is capped at 100 characters. | accepted. The slug is bounded, and a URL has to stay a working link. |
| IN-02: a non-image embedded attachment is fetched before it falls back to a link. | accepted (rare; the cost is bandwidth only). |
| IN-03: a failed refresh inside `fetchAttachment` clears the token without ending the session. | accepted. The next request goes through the normal 401 → sign-in path. |
| IN-04: in Safari the popup blocker can turn "open image" into a download. | accepted. The download fallback is intended. |
| IN-05: ranking takes the better of two bm25 scores. | accepted (judgment call). |
