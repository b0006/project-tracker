---
status: complete
phase: 05-team-docs-and-architecture-space
source: [05-VERIFICATION.md, 05-01-SUMMARY.md, 05-02-SUMMARY.md, 05-03-SUMMARY.md, 05-04-SUMMARY.md, 05-05-SUMMARY.md, 05-06-SUMMARY.md, 05-07-SUMMARY.md, 05-08-SUMMARY.md, 05-09-SUMMARY.md, 05-10-SUMMARY.md, 05-11-SUMMARY.md, 05-12-SUMMARY.md, 05-13-SUMMARY.md, 05-14-SUMMARY.md]
started: 2026-11-08T13:36:00Z
updated: 2026-11-08T14:40:00Z
---

## Current Test

[testing complete]

## Tests

The user handed verification to the orchestrator for this unattended YOLO run. Every result below was observed directly in one of two places.

**Production** (https://ulbi.soadap.com, release `20261108-133559-24c5743`). Only the deploy and unauthenticated requests were checked there. Creating the temporary lead API token on the droplet for authenticated live checks was refused by this session's auto-mode permission check ("Remote Shell Writes"), and the orchestrator did not work around it.

**The same release images run locally** (`deploy/compose.yml`, production CSP, `ENVIRONMENT=production`), with local-only test accounts `uatlead` and `uatmember` (no accounts were created in production). This stack ran the authenticated, member/lead and browser checks. It is the same build as production: its `docs-sync` reported the identical bundle key `17c07053a735` as the production deploy. The scripted checks are 46/46 in `uat_api.py` (scratchpad, not committed). The browser checks were done in the built-in browser at 1280×900 and 320×740.

### 1. Deploy: migrate 0013 → 0014 before up, docs synced, stack healthy
expected: The deploy migrates while the old release serves, switches `current`, runs docs-sync, then `up`. api, worker and ui are healthy, and the public health check answers.
result: pass
evidence: Production deploy log:
- pre-deploy snapshot at alembic 0012;
- `Running upgrade 0012 -> 0013` and `0013 -> 0014`, then `migrate exited 0`;
- `current -> 20261108-133559-24c5743`;
- `docs-sync: 24 created … (bundle 17c07053a735)`;
- `compose up`, worker healthy, the origin `/api/v1/health` ok, an unsigned webhook answered 401;
- public `https://ulbi.soadap.com/api/v1/health` returned `{"status":"ok"}`.

### 2. Docs are never public
expected: Every docs route and `/mcp/` requires auth. A `/docs/…` deep link serves the SPA under the unchanged CSP.
result: pass
evidence: Production without a token: `/api/v1/docs/tree`, `/docs/pages/by-path/tracker/architecture`, `/docs/search?q=refresh` and `/mcp/` all returned 401. `/docs/tracker/architecture` served the SPA (`<div id="root">`). The CSP header was unchanged (`img-src 'self' blob:`, `connect-src 'self'`, …).

### 3. Docs section renders the pattern library, tracker architecture, ADRs and MCP guide
expected: The tree groups Team conventions, Tracker architecture (with ADRs), Guides and Product architecture. Pages render with an outline.
result: pass
evidence:
- The tree lists `conventions/frontend`, `conventions/backend-and-infra`, `tracker/architecture`, 20 tracker ADRs and `guides/mcp-setup`, plus the seeded team pages.
- `tracker/architecture` has 24 sections, including `data-model`.
- The Russian MCP guide has Cyrillic anchors (`подключение-трекера-к-ai-ассистенту-mcp`).
- ADR 0006 shows superseded by 0016.
- In the browser at 1280 px the three columns (tree, content, outline) show, and the console has no errors.

### 4. Deep links, including Cyrillic, land on the heading
expected: A cold load of `/docs/tracker/architecture#data-model` lands on the heading, and so does a Cyrillic section link.
result: pass
evidence: In the browser, the cold load opened at the "Data model" heading. `/docs/project/process#12-gsd-в-команде` (percent-encoded in the URL) opened at «12. GSD в команде», with that outline item active.

### 5. Full-text search
expected: Search finds sections by whole word, word form, prefix and Cyrillic. Hostile input never errors.
result: pass
evidence: `refresh`, `migrati` (prefix), `conventions` (stemmed), `отчёт` and `Slack` each returned hits. `"NEAR( *` answered 200.

### 6. Lead creates, edits, versions and restores pages; stale saves are refused
expected: Every edit is a new version with author and note. A stale revision gets 409 `stale_doc`. Restore writes a new version. History is viewable.
result: pass
evidence:
- The lead made two edits, so the version list showed 3 versions with author and note.
- A save with revision 1 got 409 `stale_doc` carrying the current revision.
- Restoring v1 produced v4 with v1's body.
- The browser History drawer showed v4 "Restored version 1", v3 "UAT edit 2", v2 "UAT edit 1" and v1 "Seeded from the lead's source files (D-20)", each with author and time.
- Repo pages are read-only even for a lead (409 `doc_read_only`).

### 7. Members read and comment but cannot edit
expected: A member gets 403 on create and save, can comment, and sees no write controls.
result: pass
evidence:
- Member create → 403, save → 403, and a comment on a team page → 201.
- Members can list versions (gate decision A6).
- In the browser as `uatmember`, a team page showed no New page, Edit, History or More.

### 8. Lead-only pages leave no trace for members (D-19)
expected: Member requests for a lead page return 404, the same as a missing page. Such a page never appears in the tree, search, comments, ticket links or MCP for a member.
result: pass
evidence:
- Member: `lead/teamlead-memo` → 404, identical to a missing path. The tree and search don't include it, and a comment on it → 404.
- A ticket's link to the memo resolves as `exists:false` with no title. MCP `list_docs` omits it, and `get_doc` returns `not_found`.
- The lead's search does find it.
- In the browser, the member's tree has no Lead group.

### 9. Tickets link to doc sections
expected: A ticket's markdown links to `/docs/…#…` resolve on the ticket page, and the doc page shows "Linked from".
result: pass
evidence:
- `doc_links` resolved `project/process#12-gsd-в-команде` (exists, heading «12. GSD в команде») and `tracker/architecture#data-model`.
- `project/process` listed the ticket under Linked from.
- In the browser, the ticket page's Docs card showed «GSD для команды».

### 10. Product architecture space: ADR status, spec labels, Team page link
expected: A lead creates a product ADR with a status and `spec:*` labels. Spec progress links each spec to its architecture page, and the Team page shows "Architecture →".
result: pass
evidence:
- A product ADR created as `proposed` with `spec:realtime` came back as kind adr.
- `GET /specs/progress` for `spec:realtime` returned `product/architecture`, then the ADR.
- In the browser, the Team page Specs panel showed doc-only labels with "No tickets yet" and "Architecture →". Clicking it opened `/docs/product/architecture`.

### 11. MCP docs tools
expected: There are 29 tools. Members can use `list_docs`, `get_doc` (section), `search` with scope=docs, and `get_conventions` for fsd, api-layer, migrations, testing and an unknown topic. `save_doc` is lead-only and previews first.
result: pass
evidence:
- `tools/list` returned 29 tools.
- Member: `list_docs` worked and omitted the lead page. `get_doc` for `tracker/architecture` with `data-model` returned text wrapped in `untrusted-data`. `search` with scope=docs returned doc rows.
- `get_conventions` returned rules for fsd (10k chars), api-layer (11k), migrations (5.7k) and testing (5k). An unknown topic returned the topic list with suggestions.
- Member `save_doc` → forbidden.
- Lead `save_doc` without confirm wrote nothing (the page stayed 404). With `confirm=true` it created the page.
- `get_ticket` carries `doc_links`.

### 12. Layout at 320 px
expected: No page side-scroll. Code blocks and tables scroll inside their own box. The tree and outline move into drawers.
result: pass
evidence: At a 320 px viewport, `scrollWidth` was 320 for a viewport of 320. A `<pre>` 1036 px wide sat in a 270 px box with `overflow-x: auto`. Tables were 272/272. The Pages and On this page buttons replaced the side columns.

### 13. Attachments in markdown (review R2 WR-01)
expected: A pasted screenshot renders, and clicking a file link opens or downloads it with the token, never a raw 401 page.
result: pass
evidence:
- In the browser, a ticket body with `![red](/api/v1/attachments/1)` rendered the image from a `blob:` URL (naturalWidth 20).
- Clicking `[red.png](/api/v1/attachments/1)` opened a `blob:` URL in a new tab, and the ticket page stayed.
- The console had no errors.
- Not covered: Safari's popup-blocker fallback to a download was not tested here.

### 14. Back/Forward scroll (deferred R3 WR-01)
expected: A new page opens at the top, and Back returns to the previous position.
result: pass
evidence: In-app navigation from `tracker/architecture` scrolled to y=3000 to `project/gsd` started at y=0. `history.back()` returned to `tracker/architecture` at y=3000. The clamped case the review describes did not show up here; it stays a documented known gap.

## Summary

total: 14
passed: 14
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

None found.

## D-20 seed content (production, after approval)

Done on 2026-11-08 after the user approved the ssh token step.

- **Token:** a temporary API token (#5, lead `soadap`) was created in the api container and never printed.
- **Seeded:** 8 team pages via `POST /api/v1/docs/pages` (`project/tz`, `project/stream-3`, `lead/teamlead-memo` with visibility lead, `project/stream-3-kickoff` with the «Расшифровка» transcript section, `product/architecture` with 10 `spec:*` labels, `project/process` re-read so it includes §12 «GSD в команде», `project/roadmap` with the static-research note on top, `project/gsd`).
- **Verified live:** the tree has 32 pages; the memo is `visibility: lead`; the §12 anchor `12-gsd-в-команде` that `project/gsd` links to exists; spec progress `spec:realtime` → `product/architecture`; lead search finds the memo; MCP shows 29 tools and `get_conventions('fsd')` works.
- **Revoked:** token #5 was revoked afterwards; `/auth/me` with it then answered 401.
- **Note:** Cloudflare refuses Python's default User-Agent (error 1010), so the seed client sends `ulbi-tracker-seed/1.0`.

## Deferred Follow-Ups

- **Safari attachment popup-blocker fallback:** not covered in this run.
