---
phase: 05-team-docs-and-architecture-space
verified: 2026-11-08T19:15:45Z
status: passed
score: 139/139 must-haves verified (133 automated + 6 browser/backstop truths confirmed in 05-UAT.md, 14/14) (4/4 roadmap success criteria; 129/135 plan truths, the other 6 are backstop truths routed to human verification)
covered_files:
  - ".dockerignore"
  - ".planning/phases/05-team-docs-and-architecture-space/05-01-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-01-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-02-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-02-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-03-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-03-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-04-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-04-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-05-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-05-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-06-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-06-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-07-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-07-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-08-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-08-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-09-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-09-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-10-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-10-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-11-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-11-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-12-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-12-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-13-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-13-SUMMARY.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-14-PLAN.md"
  - ".planning/phases/05-team-docs-and-architecture-space/05-14-SUMMARY.md"
  - "CHANGELOG.md"
  - "CLAUDE.md"
  - "_docs/MCP-SETUP.md"
  - "api/alembic/versions/0013_docs.py"
  - "api/alembic/versions/0014_docs_search_dual_index.py"
  - "api/src/api/v1/docs.py"
  - "api/src/cli.py"
  - "api/src/core/doc_outline.py"
  - "api/src/mcp_server/tools/docs.py"
  - "api/src/mcp_server/tools/team.py"
  - "api/src/mcp_server/tools/tickets.py"
  - "api/src/models/doc.py"
  - "api/src/services/docs_service.py"
  - "api/src/services/team_query_service.py"
  - "api/src/tests/test_docs_visibility.py"
  - "api/src/tests/test_mcp.py"
  - "api/src/tests/test_mcp_docs.py"
  - "api/src/worker/scheduler.py"
  - "deploy/scripts/deploy.sh"
  - "deploy/scripts/remote-install.sh"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0019-mcp-tool-budget-30.md"
  - "ui/src/app/providers/router/AppRouter.tsx"
  - "ui/src/features/DocComments/DocComments.tsx"
  - "ui/src/features/DocHistory/DocHistoryDrawer.tsx"
  - "ui/src/features/DocHistory/VersionBanner.tsx"
  - "ui/src/features/EditDoc/ArchiveActions.tsx"
  - "ui/src/features/EditDoc/DocEditor.tsx"
  - "ui/src/pages/DocsPage/DocsPage.tsx"
  - "ui/src/shared/api/attachmentFile.ts"
  - "ui/src/shared/lib/docAnchor.ts"
  - "ui/src/shared/lib/lazyWithRetry.ts"
  - "ui/src/shared/ui/Markdown/Markdown.tsx"
  - "ui/src/shared/ui/Markdown/rehypeHeadingIds.ts"
  - "ui/src/widgets/DocView/CommentsSection.tsx"
  - "ui/src/widgets/DocView/DocOutline.tsx"
  - "ui/src/widgets/DocView/DocSearchResults.tsx"
  - "ui/src/widgets/DocView/DocView.tsx"
  - "ui/src/widgets/DocView/LinkedFromSection.tsx"
  - "ui/src/widgets/DocsTree/DocsTree.tsx"
  - "ui/src/widgets/Sidebar/Sidebar.tsx"
  - "ui/src/widgets/TeamView/SpecProgressPanel.tsx"
  - "ui/src/widgets/TicketDocLinks/TicketDocLinks.tsx"
covered_digest: "v4:sha256:8af74ddbf70b1875f38b5c0fc837827fd6f3b967f636188ae47f72931b87a325"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "User flow, member: sign in as a member at https://ulbi.soadap.com, open Docs in the sidebar, open Team conventions > Frontend, then Tracker architecture, an ADR, and Guides > MCP setup."
    expected: "Each page renders with the tree on the left (from md), the outline on the right (from xl), the meta row ('Maintained in the repo', 'Synced from the repo ...'), ADR status tags; no Edit, History, More or New page controls for the member."
    why_human: "Needs the live deploy with docs_sync having run (production was at migration 0012 before this phase; 0013 and 0014 must apply and docs-sync must populate the pages)."
  - test: "User flow, lead: create product/login (Kind ADR or Page, spec label spec:login), save an edit with a change note, open History, view version 1, Restore it; then open the Team page Specs panel."
    expected: "Toasts 'Created ...', 'Saved ... as version 2.', 'Restored version 1 as version 3.'; history lists 3 versions with author; the Specs row for spec:login shows 'Architecture →' linking to /docs/product/login (or 'No tickets yet' when it has no tickets)."
    why_human: "End-to-end UI flow on the live stack; unit tests cover each piece with mocked APIs only."
  - test: "At 320px and 375px: open /docs/conventions/backend-and-infra and /docs/tracker/architecture; also a team page with a 200-character title, a 120-character heading and a 300-character URL in the body."
    expected: "Code blocks and tables scroll inside their own box; the page never scrolls horizontally; the long URL wraps; titles, headings and paths ellipsize on one line in tree, breadcrumb and meta, with a title attribute. The '# 1. DB dump' lines in fenced bash get no id, Copy link or outline entry."
    why_human: "Backstop truths (05-03, 05-05): layout at real viewport widths; jsdom has no layout engine."
  - test: "On /docs/guides/mcp-setup click Copy link on «1. Получите личный токен», open the copied link in a new tab; separately cold-load https://ulbi.soadap.com/docs/tracker/architecture#data-model."
    expected: "Both land on the heading, below the fixed header (scroll-margin 80px), focus on the heading, after the lazy chunk and body render."
    why_human: "Backstop truths (05-06): real browser hash handling, percent-encoded Cyrillic, lazy chunk timing."
  - test: "Put an https image (![logo](https://example.org/logo.png)) in a team page body and open it with DevTools open."
    expected: "It renders as an 'Image: logo' link opening in a new tab, and no CSP report reaches /api/v1/csp-report."
    why_human: "Backstop truth (05-03): the link rendering has a vitest test, but the CSP sink staying quiet needs the live CSP."
  - test: "In Safari (and one Chromium browser), open a ticket whose description has a pasted screenshot and a [file.pdf](/api/v1/attachments/N) link; click both."
    expected: "The image shows (loaded with the in-memory token as a blob URL); the PDF opens or downloads (Safari's popup blocker may turn it into a download, accepted R3 IN-04); no 401 page."
    why_human: "R2 UI WR-01 (shared/api/attachmentFile.ts) fetches with the token; there is no unit test for the fetch and the behaviour is browser-specific."
  - test: "Open a long doc page, scroll down, follow an in-app link to another doc, then press Back and Forward."
    expected: "Back does not jump to the top; it may land at a clamped position (R3 WR-01, deferred). Confirm the behaviour is acceptable for now."
    why_human: "Scroll restoration with BrowserRouter is browser behaviour; the residual is a deliberate deferral the lead should accept."
  - test: "From an AI client connected to the deployed /mcp with a member token: list_docs; get_doc('tracker/architecture', section='data-model'); search('migrations', scope='docs'); get_conventions for fsd, api-layer, migrations, testing and an unknown topic; save_doc (expect forbidden). Then with a lead token: save_doc preview, then confirm with the revision."
    expected: "Rows and sections come back with doc text inside <untrusted-data> markers and absolute https://ulbi.soadap.com/docs/... URLs; each topic returns its pattern-library sections; unknown returns the topic list and up to 3 suggestions; the member's save_doc is (code: forbidden); the lead's preview shows action and '+N −M lines', confirm writes a version."
    why_human: "Live MCP over the deployed server (auth, transport, PUBLIC_UI_URL) is outside the test harness."
  - test: "As the lead create a page with Visible to: Leads only; as a member check the tree, the URL, docs search, a ticket linking to it, the Specs panel and MCP list_docs/get_doc."
    expected: "The member sees nothing: 'No page here' 404 on the URL, no search hit, the ticket Docs card shows 'Missing page', no spec row; the lead sees the 'Lead only' tag everywhere."
    why_human: "D-19 is covered by the test_docs_visibility.py sweep (passing); this confirms it on the live deploy with real roles."
---

# Phase 5: Team Docs and Architecture Space Verification Report

**Phase Goal:** As a team member, I want to read the team's conventions and the tracker and product architecture in the tracker and from my AI client, so that my code follows the agreed patterns and architecture.
**Mode:** mvp (user story format validated: role "team member", outcome "my code follows the agreed patterns and architecture")
**Verified:** 2026-11-08T19:15:45Z
**Status:** human_needed
**Re-verification:** No, initial verification

## User Flow Coverage

User story: «As a team member, I want to read the team's conventions and the tracker and product architecture in the tracker and from my AI client, so that my code follows the agreed patterns and architecture.»

| Step | Expected | Evidence | Status |
|------|----------|----------|--------|
| Open Docs | Sidebar "Docs" for every user leads to /docs | `ui/src/widgets/Sidebar/Sidebar.tsx:92` (`getRouteDocs()`, ReadOutlined, no lead gate); `AppRouter.tsx:49,125,133` lazy `DocsPage` on `/docs` and `/docs/*` | VERIFIED |
| Read conventions and tracker architecture | Repo pages synced into one store at fixed paths and rendered with heading ids | `doc_outline.FIXED_BUNDLE` (frontend, backend-and-infra, ARCHITECTURE, MCP-SETUP) plus `ADR_GLOB`; `docs_service.sync_repo_docs`; worker `JOBS['docs_sync']`; `remote-install.sh:175-180` runs docs-sync after migrate; `DocView.tsx:570-572` (`headingIds`, `ticketHashRefs={false}`) | VERIFIED (live sync: human) |
| Find and link | Tree, full-text search, deep links, ticket doc links | `DocsTree` + `buildTree`; `docs_service.search_docs` (dual FTS index, 0014); Copy link `renderHeadingLink`; `resolve_doc_links` + `TicketDocLinks` on `TicketPage.tsx:121` | VERIFIED |
| Read product architecture | Lead-kept product pages/ADRs with status and spec labels, reached from spec progress | `create_page`/`save_page` (status, spec_labels, visibility); `team_query_service.spec_progress` `SpecDoc` rows via `visible_clause`; `SpecProgressPanel.tsx:38-62` "Architecture →" / "No architecture page yet" / lead "Create one" | VERIFIED |
| From the AI client | list/get/search docs and get_conventions over MCP | `mcp_server/tools/docs.py` (`list_docs`, `get_doc`, `get_conventions`, `save_doc`), `tools/tickets.py:327-368` (`search` scope), `CONVENTION_TOPICS` covers fsd, api-layer, migrations, testing (+13 more); `test_every_convention_anchor_exists` | VERIFIED (live MCP: human) |
| Outcome: code follows agreed patterns | The AI gets the actual pattern-library rule text per topic, wrapped as untrusted data, with deep links | `docs_service.get_conventions` returns `section_span` of the current repo version; `test_get_conventions_fsd_returns_the_whole_fsd_section` passes | VERIFIED |

## Goal Achievement

### Observable Truths (roadmap success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Docs section with page tree, full-text search, deep links to sections, tickets link to a doc section; renders the pattern library (frontend, backend and infra), tracker architecture, ADRs, MCP setup guide | VERIFIED | Bundle map `doc_outline.py:224-233`; `list_tree`/`get_page` with `visible_clause`; `search_docs` (`docs_service.py:1205`) over `doc_sections_fts` (unstemmed prefix) and `doc_sections_stem_fts` (porter) per 0014; slugger port `docAnchor.ts` with `SLUG_MAX = 100` matching `doc_outline.SLUG_MAX`, shared `docAnchor.cases.json`; `resolve_doc_links` wired into ticket GET/PATCH and MCP `get_ticket` (`tools/tickets.py:286`); `test_doc_outline.py` checks every bundled link resolves. Tests: test_docs_read, test_docs_sync, test_docs_search, test_docs_links, DocsTree/DocView/DocsPage/TicketDocLinks vitest suites all pass |
| 2 | Lead creates/edits pages in UI or MCP; every edit versioned with author and viewable history; members read and comment but cannot edit | VERIFIED | `save_page` (`docs_service.py:775`): `require_lead` first, then 404, `doc_read_only`, `stale_doc` with revision, append-only version with author; MCP `save_doc` preview/confirm via the same `create_page`/`save_page`; `DocEditor`, `DocHistoryDrawer`, `VersionBanner` restore; comments `add_comment` for any visible page (`lead_only` recorded at creation, R2 WR-05); `test_authz_matrix.py:48-75` lists the docs write routes; append-only triggers in 0013 and mirrored in conftest |
| 3 | AI client can list, get, search docs over MCP; get_conventions(topic) for fsd, api-layer, migrations, testing returns the pattern-library rules | VERIFIED | `tools/docs.py:57,76,151`; `search(scope=tickets|docs|all)`; `CONVENTION_TOPICS` (`docs_service.py:1307`) + aliases; unknown topic returns topics + 3 search suggestions; every anchor wrapped in `untrusted()`; `test_mcp.py:323-324` locks 29 tools, cap 30 (ADR 0019); `test_mcp_setup_doc.py` keeps `save_doc` off auto-approve |
| 4 | Lead keeps product architecture pages and ADRs with proposed/accepted/superseded status linked to spec:* labels; spec progress on the dashboard leads to its architecture section | VERIFIED | `validate_fields` (ADR statuses, `superseded_by` must be another ADR, `SPEC_LABEL_RE`, max 10); `spec_progress` adds `docs` per label through `visible_clause` (`team_query_service.py:318-360`), doc-only labels as 0/0; REST and MCP both use `spec_progress_response`; `SpecProgressPanel` links "Architecture →" to `getRouteDoc(doc.path)`. Note: the link goes to the label's first architecture **page**, which is how CONTEXT D-15 locked "architecture section" |

### Plan must-have truths (14 plans, 135 truths)

| Plan | Truths | Result | Notes |
|------|--------|--------|-------|
| 05-01 repo sync, read API, D-19 helper | 8 | 8 VERIFIED | `visible_clause` is the one filter (`docs_service.py:88`); 0013 CHECKs on visibility; repo pages team-only |
| 05-02 docs_sync job, CLI, bundle | 7 | 7 VERIFIED | `JOBS['docs_sync']`, `docs-sync` CLI, `.dockerignore` allow-list, `DOCS_SOURCE_DIR=/app/repo-docs`; deploy order now migrate → `current` → docs-sync → `up -d` (R2 WR-01) |
| 05-03 anchors, Markdown link rule | 10 | 8 VERIFIED, 2 human | Fenced-heading backstop has fixture evidence (`docAnchor.cases.json:406`), external-image link has a vitest test; code/table scroll and long-URL wrap at 320/375px are human |
| 05-04 DocsPage, DocView, codegen | 8 | 8 VERIFIED | Lazy via `lazyWithRetry` (wraps `React.lazy`; the plan's `lazy\(` grep misses the indirection, wiring confirmed manually) |
| 05-05 tree, tags, sidebar | 13 | 12 VERIFIED, 1 human | 320px ellipsis backstop is human |
| 05-06 search, Copy link, outline | 16 | 14 VERIFIED, 2 human | XSS backstop has a passing held-out test (`DocsPage.test.tsx:431-443`); Cyrillic new-tab and cold-load deep link are human. Search now uses the 0014 dual index; the plan's single-index wording is superseded by the review disposition and the intent (prefix + Russian inflection) holds |
| 05-07 writes, versions, archive | 9 | 9 VERIFIED | |
| 05-08 editor | 12 | 12 VERIFIED | EditDoc.test.tsx |
| 05-09 history, restore, archive UI | 10 | 10 VERIFIED | DocHistory.test.tsx |
| 05-10 ticket doc links | 8 | 8 VERIFIED | test_docs_links.py, TicketDocLinks.test.tsx |
| 05-11 comments, Linked from | 10 | 10 VERIFIED | `list_backlinks` confirms with `_doc_link_re` via `_links_to` (the plan's `_DOC_LINK_RE` name changed; same regex as `extract_doc_links`) |
| 05-12 MCP docs tools | 10 | 10 VERIFIED | test_mcp_docs.py, test_mcp.py, test_mcp_setup_doc.py |
| 05-13 spec progress, D-19 sweep | 8 | 8 VERIFIED | `test_member_sees_no_trace_of_a_lead_page` covers tree, page, versions, version, comments list/add/edit/delete, linked-from, search, ticket doc_links, spec progress, MCP list_docs/get_doc/search/get_conventions/spec_progress/get_ticket |
| 05-14 docs and CLAUDE.md | 6 | 6 VERIFIED | CLAUDE.md now says 0001..0014, next 0015 (supersedes the plan's "next 0014" after the review added 0014) |

**Score:** 133/139 truths verified (0 present-but-behavior-unverified; 6 backstop truths need human evidence)

### Required Artifacts

`gsd-tools verify.artifacts` over all 14 plans: 47/47 artifacts exist and are substantive (no stubs). Key files: `api/alembic/versions/0013_docs.py`, `0014_docs_search_dual_index.py`, `api/src/core/doc_outline.py` (461 lines), `api/src/services/docs_service.py` (1768 lines), `api/src/api/v1/docs.py` (16 routes, all `get_current_user`), `api/src/mcp_server/tools/docs.py`, and the UI slices listed in `covered_files`.

### Key Link Verification

`gsd-tools verify.key-links`: 40/43 by pattern; the three misses were checked by hand and are wired.

| From | To | Status | Details |
|------|----|--------|---------|
| AppRouter.tsx | DocsPage | WIRED | `lazyWithRetry(() => import('@/pages/DocsPage'))` (line 49), which calls React `lazy`; Suspense fallback is the Skeleton |
| docs_service.list_backlinks | doc-link regex | WIRED | `_links_to` uses `_doc_link_re(settings.PUBLIC_UI_URL)`, the same pattern builder `extract_doc_links` uses |
| test_mcp.py | ADR 0019 | WIRED | Docstring cites `docs/adr/0019-mcp-tool-budget-30.md`; asserts `len(names) == 29` and `<= 30` (the tool could not parse the pattern) |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| DocView | page body, sections | `useGetDocPageQuery` → `GET /docs/pages/by-path` → `get_page` (DocPage + current DocPageVersion, `visible_clause`) | Yes | FLOWING |
| DocsTree | tree rows | `GET /docs/tree` → `list_tree` | Yes | FLOWING |
| DocSearchResults | hits | `GET /docs/search` → `search_docs` (FTS5 over both indexes) | Yes | FLOWING |
| TicketDocLinks | `doc_links` | ticket GET/PATCH → `resolve_doc_links` (description + comments, pages and sections queries) | Yes | FLOWING |
| SpecProgressPanel | `row.docs` | `GET /specs/progress` → `team_query_service.spec_progress` (DocPage rows by label, `visible_clause`) | Yes | FLOWING |
| MCP get_conventions | rule text | `CONVENTION_TOPICS` → current repo version → `section_span` | Yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full backend suite (one run) | `cd api && .venv/bin/python -m pytest -q` | 2352 passed, 3 deselected (load), 0 failed, 199.9 s | PASS |
| Full UI suite (one run) | `npm --prefix ui test -- --run` | 94 files, 1347 tests passed | PASS |
| User story format | `gsd-tools query user-story.validate` | valid: true | PASS |

### Probe Execution

No probes declared in the plans and no `scripts/*/tests/probe-*.sh` in the repo. Step 7c: not applicable.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DOCS-01 | 05-01..06, 05-10, 05-11, 05-14 | Docs section renders pattern library, tracker architecture, ADRs, MCP guide; page tree, full-text search, deep links; tickets link to a doc section | SATISFIED | SC 1 above |
| DOCS-02 | 05-07, 05-08, 05-09, 05-11, 05-12, 05-14 | Lead creates and edits in UI or MCP; versioned with author and history; members read and comment | SATISFIED | SC 2 above |
| DOCS-03 | 05-12, 05-14 | MCP list/get/search; get_conventions(topic) | SATISFIED | SC 3 above |
| DOCS-04 | 05-05, 05-07, 05-08, 05-13, 05-14 | Product architecture pages and ADRs with status, edited by the lead, linked to spec:* labels, spec progress links to architecture | SATISFIED | SC 4 above |

All four IDs mapped to Phase 5 in REQUIREMENTS.md are claimed by at least one plan. No orphaned requirements. REQUIREMENTS.md still shows them as `[ ]` / Pending; the orchestrator updates the traceability table after verification.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (148 phase-changed files) | - | TBD / FIXME / XXX | none | Only hits are the TODO/BACKLOG status names and a historical CHANGELOG line describing an old import; no debt markers |
| CHANGELOG.md | 3, 13 | Phase 5 entry names only migration 0013 | Info | Migration 0014 (`docs_search_dual_index`, R2 WR-02) is not mentioned in the changelog; CLAUDE.md and ARCHITECTURE.md do describe it |
| 05-REVIEW-DISPOSITION.md | R3 WR-01 | "recorded as a known gap for the next UI pass" | Info | The Back/Forward scroll gap is not recorded in `docs/ARCHITECTURE.md` known gaps or any backlog item; only in the disposition file |

### Human Verification Required

See the `human_verification` frontmatter (9 items). In short:

1. **Member user flow** on the live site: Docs in the sidebar, conventions, architecture, an ADR, the MCP guide; no write controls.
2. **Lead user flow:** create product/login with spec:login, edit, History, Restore; Team page "Architecture →".
3. **320px and 375px layout:** code and table scroll inside their box, long URL wraps, ellipsis in the tree, breadcrumb and meta, no ids on fenced headings.
4. **Cyrillic deep link in a new tab** and a **cold load** of `/docs/tracker/architecture#data-model`.
5. **External image** renders as a link and the CSP sink stays quiet.
6. **Attachment fetch in Safari** (and Chromium): a pasted image shows, a file link opens or downloads, no 401.
7. **Back/Forward scroll:** confirm the deferred R3 WR-01 residual is acceptable.
8. **Live MCP** over the deployed `/mcp`: list_docs, get_doc section, search scope=docs, get_conventions for 4 topics plus an unknown one, save_doc forbidden for a member, preview and confirm for the lead.
9. **D-19 live:** a lead-only page leaves no trace for a member.

### Gaps Summary

No gaps. Every roadmap success criterion and requirement (DOCS-01..04) has substantive, wired code that a test exercises, and both full suites pass (backend 2352, UI 1347). The code matches the post-review behaviour: the 0014 dual FTS index, the 100-character slug cap on both sides (`OUTLINE_VERSION` 3), `doc_comments.lead_only` with `comment_visible_clause`, the migrate → current → docs-sync → up deploy order, and the token fetch for attachments. The status is human_needed because 6 backstop truths need a real browser, and because the live deploy (migrations 0013 and 0014 on a database at 0012, the first docs-sync, MCP over the deployed server) has not been checked yet. Two Info items: the CHANGELOG does not mention migration 0014, and the deferred Back/Forward scroll gap is recorded only in the review disposition.

---

_Verified: 2026-11-08T19:15:45Z_
_Verifier: Claude (gsd-verifier)_
