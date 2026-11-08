---
phase: "5"
slug: "team-docs-and-architecture-space"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-11-08"
---

# Phase 5 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. The register was written at plan time (T-05-01..T-05-63, plus the merged supply-chain row T-05-SC) and checked by `gsd-security-auditor` after the three code-review rounds. Each row's evidence names the file:line and the test that proves the mitigation.

---

## Trust Boundaries

| Boundary | Description | Enforced at |
|----------|-------------|-------------|
| repo files → sync | bundled doc files are parsed and stored; their links name other paths | `core/doc_outline.read_bundle` (fixed list + ADR glob, symlink-out refused), `docs_service.sync_repo_docs` (fail-closed `DocsBundleError`) |
| Mac working tree → docker build context / release tarball | whatever `.dockerignore` / `deploy.sh` admits can land in an image or on the box | root `.dockerignore` allow-list, `deploy.sh` tar path list + excludes |
| migrations 0013/0014 → production DB | new tables, two FTS5 indexes, append-only triggers, CHECKs | `alembic/versions/0013_docs.py`, `0014_docs_search_dual_index.py`, mirrored in `tests/conftest.py` |
| authenticated user → docs REST | any active member reads by a caller-chosen path/id; leads write | `get_current_user` on all 15 routes; `require_lead` first in every write service; `visible_clause` / `version_visible_clause` / `comment_visible_clause` in every read |
| member token → MCP docs tools | MCP bypasses FastAPI dependencies | `_actor(db)` first; same `docs_service` functions (authz + visibility in the service) |
| doc text → AI clients | lead/repo/member-written markdown enters model context | `untrusted()` (NFKC look-alike neutralising) on bodies, titles, headings, anchors, snippets, section/rule text, doc_links anchors/titles, spec_progress doc titles |
| AI client → `save_doc` | a model picks write arguments | preview by default, `confirm`, `revision_required` / `stale_doc`, never auto-approved |
| stored markdown → browser DOM / links → navigation | member- and lead-written text rendered by react-markdown | `rehype-sanitize` first, no raw-HTML plugin, `linkTarget` origin/scheme rules, React text for titles |
| URL splat / query / hash → requests and DOM | crafted links drive request paths, editor prefill and focus | `isValidDocPath`, `parseNewDocQuery`, `hashAnchor` + id-equality lookup |

---

## Threat Register

| threat_id | category | component | severity | disposition | status | evidence |
|-----------|----------|-----------|----------|-------------|--------|----------|
| T-05-01 | Tampering / Info disclosure | `doc_outline.read_bundle` path traversal | medium | mitigate | CLOSED | `api/src/core/doc_outline.py:264-290` (only `FIXED_BUNDLE` + `ADR_GLOB`, `candidate.resolve().is_relative_to(root)`); rewriter string-only `:359-376,396+`; test `test_docs_read.py:226 test_read_bundle_stays_inside_the_root` (symlink) |
| T-05-02 | Repudiation / Tampering | `doc_page_versions` history | high | mitigate | CLOSED | triggers `alembic/versions/0013_docs.py:101-110` (BEFORE UPDATE/DELETE RAISE ABORT); 0014 does not touch them; mirror `api/src/tests/conftest.py:108-129`; test `test_migrations.py:864-901` asserts both abort; restore = new version (`ui/src/features/DocHistory/VersionBanner.tsx:57`) |
| T-05-03 | Elevation of privilege | docs routes vs forced-change gate | medium | mitigate | CLOSED | every route `Depends(get_current_user)` `api/src/api/v1/docs.py:91,116,141,154,180,209,223,236,267,319,331,346,362,374`; `test_forced_change.py:37-40,80-104` walks live `app.routes`; MCP tools `:121,136-137` |
| T-05-04 | Spoofing | rewritten repo links | low | mitigate | CLOSED | `doc_outline.py:336` fixed `GITHUB_BLOB`, `:359-376` emits only `{base}/docs/...`, blob URL or `_DROP`; `base` = "" (REST) or `settings.PUBLIC_UI_URL` (MCP); tests `test_docs_read.py:358,366,380,387` |
| T-05-05 | Tampering (integrity) | ADR front matter | medium | mitigate | CLOSED | flat parser `doc_outline.py:118-128`, number from filename + unknown status raises `:314-331`; no yaml import in `src/core`/`src/services`; sync wraps ValueError as `DocsBundleError` `docs_service.py:264-267`; tests `test_docs_read.py:271,281,299`, `test_docs_sync.py:245` |
| T-05-06 | Info disclosure | path input on `GET /docs/pages/by-path/{path}` | low | mitigate | CLOSED | `check_path` before any query `docs_service.py:390-395,439-440`; `PATH_RE`/`PATH_MAX` `doc_outline.py:214-220`; tests `test_docs_read.py:138,150` (422 / needs token) |
| T-05-07 | Info disclosure (enumeration) | lead-only pages on tree and page reads (D-19) | high | mitigate | CLOSED | `visible_clause` `docs_service.py:88-93`, in WHERE at `:400` (page) and `:470` (tree), same 404 detail `:402-404`; CHECK `0013_docs.py:79-82` (repo pages always team); tests `test_docs_read.py:184,207`, `test_docs_visibility.py:85-103` (bodies compared) |
| T-05-08 | Info disclosure | root build context `.dockerignore` | high | mitigate | CLOSED | `.dockerignore:6-23` (`*` first, 5 api sources + 4 bundle paths, `**/.env*` last); `api/Dockerfile:24-35` copies only those; tests `test_docs_bundle.py:29,85,102,111,117`; in-image check (no `/app/.env`) recorded `05-02-SUMMARY.md:108` (manual, not CI) |
| T-05-09 | Tampering (integrity) | `sync_repo_docs` on broken/empty bundle | high | mitigate | CLOSED | `docs_service.py:236-279` (unreadable, missing fixed file, duplicate ADR number, empty ADR set → `DocsBundleError` before any write); worker records failed `worker/scheduler.py:201-208`; CLI exit 1 `cli.py:253-260`; deploy stops before `up` `deploy/scripts/remote-install.sh:175-180`; tests `test_docs_sync.py:191,203,210,223,256,470` |
| T-05-10 | Tampering | `DOCS_SOURCE_DIR` unset in image | medium | mitigate | CLOSED | `api/Dockerfile:35` `ENV DOCS_SOURCE_DIR=/app/repo-docs`; test `test_docs_bundle.py:80`; image sync recorded `05-02-SUMMARY.md:108` |
| T-05-11 | Denial of service | 5 s tick rehashing bundle | low | mitigate | CLOSED | stat-signature memo `docs_service.py:108-153`; period = bundle key, claimed once in `scheduled_runs` `scheduler.py:196-199,233`; tests `test_docs_sync.py:132,313,320` |
| T-05-12 | Info disclosure | `deploy.sh` tar list | medium | mitigate | CLOSED | `deploy/scripts/deploy.sh:73-80` adds only `docs _docs/MCP-SETUP.md .dockerignore`, keeps `api/.env`, `*.db`, `._*` excludes; test `test_docs_bundle.py:133` (no bare `_docs`) |
| T-05-13 | Tampering (stored XSS) | `shared/ui/Markdown` docs mode | high | mitigate | CLOSED | `ui/src/shared/ui/Markdown/Markdown.tsx:385-386` (`rehypeSanitize` first, `rehypeHeadingIds` after); ids from slug only `rehypeHeadingIds.ts:37-50`; no `rehype-raw`/`dangerouslySetInnerHTML`/`innerHTML` in non-test `ui/src` (grep 0; `rehype-raw` is an unused pre-existing dep); test `Markdown.test.tsx:202` |
| T-05-14 | Spoofing (open redirect / `javascript:`) | the `a` override | high | mitigate | CLOSED | `Markdown.tsx:43-87` (`//`, `/\`, `\` refused; same-origin app routes only → router `Link`; other schemes no href; external → `NEW_TAB` `noopener noreferrer` `:31,203-206`); tests `Markdown.test.tsx:57,64,69,78,99,141,147` |
| T-05-15 | Info disclosure / CSP | external images | medium | mitigate | CLOSED | `Markdown.tsx:148-170` (external http image → "Image: …" link, never `img`); `ui/nginx.conf:57,67` unchanged since phase base `d97b537`; tests `Markdown.test.tsx:185,194`, `test_nginx_csp.py:77-98` |
| T-05-16 | Tampering (DOM clobbering) | heading ids without `user-content-` prefix | low | accept | CLOSED (accepted) | rationale verified: slugger keeps letters/digits/marks/`_`/`-` only (`ui/src/shared/lib/docAnchor.ts:16-29`); the only id lookup outside docs is `main.tsx:5` `getElementById('root')`, run once at boot before any markdown renders. Must be recorded in SECURITY.md accepted-risks log |
| T-05-17 | Tampering | splat → `/docs/pages/by-path/{path}` | low | mitigate | CLOSED | `ui/src/pages/DocsPage/DocsPage.tsx:344-346` (`isValidDocPath` → `skip`), `:367` invalid → `DocNotFound`; server re-validates (T-05-06) |
| T-05-18 | Tampering (XSS) | titles and bodies in `DocView` | high | mitigate | CLOSED | titles as React text, body only via `<Markdown headingIds>` `ui/src/widgets/DocView/DocView.tsx:569-575`; test `DocView.test.tsx:200-207` (`<b>` literal) |
| T-05-19 | Info disclosure | lead-only pages for members (UI) | medium | mitigate | CLOSED | `DocView.tsx:58,470-471` same `DocNotFound` for `not_found` and `invalid_doc_path`; server 404 (T-05-07) |
| T-05-20 | Tampering (XSS) | tree titles, breadcrumb, meta, spec tags | high | mitigate | CLOSED | React text only (no HTML sink in `ui/src`); test `ui/src/widgets/DocsTree/DocsTree.test.tsx:176-178` (`<img onerror>` literal) |
| T-05-21 | Info disclosure | "Lead only" tag | low | mitigate | CLOSED | tag only from `visibility === 'lead'` `entities/Doc/ui/DocTags.tsx:51-56`, `DocView.tsx:318`, `DocsTree.tsx:132`; members never receive lead rows (T-05-07) |
| T-05-22 | Spoofing | spec label links | low | mitigate | CLOSED | `DocView.tsx:169` / `widgets/TeamView/SpecProgressPanel.tsx:13` `getRouteBoard()?label=encodeURIComponent(label)`; no other raw label href (grep) |
| T-05-23 | Tampering (FTS injection) | `search_docs` MATCH | medium | mitigate | CLOSED | `search_service.fts_escape` `api/src/services/search_service.py:78-83`; `_match_terms` drops non-alnum terms, adds only trailing `*` `docs_service.py:1191-1202`; bound via `.op("MATCH")` `:1231,1241,1257-1258`; test `test_docs_search.py:127` (quotes, AND, `(((`, `^`, NEAR…) |
| T-05-24 | Info disclosure | lead-only pages via search (D-19) | high | mitigate | CLOSED | `visible_clause` + `archived_at IS NULL` in the same outer query as both MATCHes `docs_service.py:1263-1284` (unchanged by the 0014 dual index); tests `test_docs_search.py:158,203`, `test_docs_visibility.py:122-123,162-164` |
| T-05-25 | Tampering (XSS) | snippets and result headings | high | mitigate | CLOSED | `ui/src/widgets/DocView/DocSearchResults.tsx:17,27-35,87-93` (U+0002/U+0003 split into text + `mark`); C0 stripped from stored sections `doc_outline.py:76-78,175-196`; test `DocsPage.test.tsx:433-443` |
| T-05-26 | Denial of service | search requests | low | mitigate | CLOSED | `docs.py:113-114` (`q` ≤ 200, `limit` 1..50); 2-char min `docs_service.py:1158,1216-1218`, UI `DocSearchResults.tsx:13,116-120`; submit-only `DocsPage.tsx:159-169` (`Input.Search onSearch`); test `test_docs_search.py:136,140` |
| T-05-27 | Tampering | hash → DOM lookup / focus | low | mitigate | CLOSED | `DocView.tsx:214-219` decode in try/catch; `widgets/DocView/lib/outline.ts:19,31-35` id-equality over `[id]` inside the doc body, no selector built from the hash |
| T-05-28 | Elevation of privilege | create/save/archive/unarchive | high | mitigate | CLOSED | `require_lead` first: `docs_service.py:641` (create), `:795` (save), `:1006` (archive/unarchive), `:898` (`preview_save`, so `confirm_save` too); matrix rows `test_authz_matrix.py:45-75` (all four routes), tests `:128,158`; `test_docs_pages.py:83,528` |
| T-05-29 | Info disclosure (enumeration) | member reads of lead pages and versions | high | mitigate | CLOSED | `_visible_page_by_id` `docs_service.py:715-722` used by `list_versions` `:1089` / `get_version` `:1117`, plus review-era `version_visible_clause` `:1073-1080,1103,1123`; tests `test_docs_visibility.py:104-108,138-148,224-269` |
| T-05-30 | Tampering | repo pages via write routes | medium | mitigate | CLOSED | `_check_writable` `docs_service.py:729-731` in save `:797`, archive `:1008`, preview `:904`; reserved roots `check_team_path` `:504-513` at create `:642` and preview-create `:927`; tests `test_docs_pages.py:104,508`, `test_mcp_docs.py:448` |
| T-05-31 | Repudiation / Tampering | version history | high | mitigate | CLOSED | `_add_version` with `author_id` + `change_note` `docs_service.py:604-622`; append-only triggers (T-05-02); no page/version delete route or service delete (only `DocSection` rebuild `:214`). Note: the only `@router.delete` (`docs.py:358`) is the soft comment delete added in 05-11 (D-06), so the 05-07 literal "count 0" no longer applies; intent holds. Tests `test_docs_pages.py:158,253` |
| T-05-32 | Tampering (lost update) | concurrent edits | medium | mitigate | CLOSED | `docs_service.py:798-799` (`stale_doc` with `extra.revision`); MCP `revision_required` `:981-988`; tests `test_docs_pages.py:183`, `test_mcp_docs.py:409` |
| T-05-33 | Denial of service | huge bodies and label lists | medium | mitigate | CLOSED | `docs_service.py:478-483,537-592` (title 200, body 200,000 `doc_too_long`, 10 labels, note 200); sections rebuilt only on a changed save `:813-827`; tests `test_docs_pages.py:442,454` |
| T-05-34 | Spoofing | github system user as author | low | mitigate | CLOSED | `require_lead` (`authz.py:25-34`, role member) refuses it; repo versions `author_id=None` `docs_service.py:322`; test `test_docs_pages.py:537` |
| T-05-35 | Elevation of privilege | lead-only UI controls | low | mitigate | CLOSED | `selectIsLead` gating `DocView.tsx:72,380,476-480`, `DocsTree.tsx:80`, `DocsPage.tsx:50,276,323`; server gate T-05-28 |
| T-05-36 | Tampering (XSS) | editor Preview | high | mitigate | CLOSED | `ui/src/features/EditDoc/DocEditor.tsx:607-609` (`<Markdown headingIds>` sanitised docs mode); test `EditDoc.test.tsx:379-384` (script dropped) |
| T-05-37 | Tampering | prefill from query string | low | mitigate | CLOSED | `features/EditDoc/docForm.ts:158-175` (valid path/prefix only, `SPEC_LABEL_RE` `:34`); test `EditDoc.test.tsx:225-229` |
| T-05-38 | Tampering (lost work) | stale saves | medium | mitigate | CLOSED | `DocEditor.tsx:107-109,184-185,303,430` (form kept, Copy my text, beforeunload); test `EditDoc.test.tsx:507-541` |
| T-05-39 | Repudiation | Restore | medium | mitigate | CLOSED | `VersionBanner.tsx:57` (normal save, note "Restored version n"); server append-only (T-05-02); test `test_docs_pages.py:253` |
| T-05-40 | Info disclosure | `?version=` for members | low | accept | CLOSED (accepted) | rationale verified: `DocsPage.tsx:324-325` and `DocView.tsx:382` ignore `version` for members; server lets members read versions of visible pages (gate A6) and, since review CR-01, never versions saved while lead-only (`version_visible_clause`). Must be recorded in SECURITY.md accepted-risks log |
| T-05-41 | Tampering (XSS) | history notes, author names, version bodies | high | mitigate | CLOSED | `features/DocHistory/DocHistoryDrawer.tsx:63-92` (names/notes as `<Text>` children); bodies via the same `DocView` Markdown docs mode; no HTML sink in `ui/src` |
| T-05-42 | Tampering (data loss) | page removal | low | mitigate | CLOSED | `features/EditDoc/ArchiveActions.tsx:17,33` (archive only, `modal.confirm`); no page delete control (`DocView.tsx:479`) or route |
| T-05-43 | Info disclosure | `doc_links` for lead-only pages | high | mitigate | CLOSED | `resolve_doc_links` `docs_service.py:1535-1568` (`visible_clause`; hidden = `exists:false`, no title/heading; sections only for visible ids); wired `api/src/api/v1/ticket_responses.py:60-75`, MCP `tools/tickets.py:286-295`; tests `test_docs_links.py:138`, `test_docs_visibility.py:124-133,167-169` |
| T-05-44 | Denial of service | extraction regex | low | mitigate | CLOSED | one bounded regex `docs_service.py:1465-1475`; `DOC_LINK_LIMIT` 20 `:1451,1512`; anchor cap `:1456,1506`; list rows skip `ticket_responses.py:1-10,60`; tests `test_docs_links.py:74,201` |
| T-05-45 | Spoofing | absolute links | low | mitigate | CLOSED | only `settings.PUBLIC_UI_URL` host `docs_service.py:1470-1473,1498`; UI router links via `getRouteDoc` `widgets/TicketDocLinks/DocLinkRow.tsx:35`; test `test_docs_links.py:243` |
| T-05-46 | Tampering (XSS) | Docs card titles/headings | high | mitigate | CLOSED | React text; test `TicketDocLinks.test.tsx:73-75` (`<img onerror>` / `<b>` literal) |
| T-05-47 | Tampering (stored XSS) | comment bodies | high | mitigate | CLOSED | bodies via `Markdown` (`features/DocComments/DocComments.tsx:15`), names as text; cap `schemas/comment.py:9,13,17` + `docs_service.py:1667-1673`; tests `DocComments.test.tsx:189-196`, `test_docs_comments.py:104,111` |
| T-05-48 | Elevation of privilege | comment edit/delete | medium | mitigate | CLOSED | `docs_service.py:1746-1768` (author-only edit, author-or-lead delete); no MCP comment tool (call-site enumeration); tests `test_docs_comments.py:182,213` |
| T-05-49 | Info disclosure | comments and backlinks of lead-only pages | high | mitigate | CLOSED | `_visible_page_by_id` in `list_comments` `:1688`, `add_comment` `:1709`, `list_backlinks` `:1608`; `_visible_comment` joins `visible_clause` + `comment_visible_clause` `:1725-1743` (review-era `lead_only`); tests `test_docs_comments.py:235`, `test_docs_links.py:317`, `test_docs_visibility.py:104-121,270-283` |
| T-05-50 | Spoofing | github system user as commenter | low | mitigate | CLOSED | `docs_service.py:1707-1708` (403 for `SystemActor` / `is_system`); test `test_docs_comments.py:136` |
| T-05-51 | DoS / spam | notification fan-out | low | mitigate | CLOSED | no `log_event` / `Notification` / `notification_service` in `docs_service.py` (only the docstring at :47); tests `test_docs_comments.py:125,255` |
| T-05-52 | Tampering (LIKE injection) | `list_backlinks` | low | mitigate | CLOSED | needle from stored validated path `docs_service.py:1609`, bound via `.like()` `:1613,1624,1637`, each candidate confirmed by `_links_to` `:1572-1581,1642`; SQL LIMIT/scan cap `:1594-1595,1617-1648`; tests `test_docs_links.py:262,330` |
| T-05-53 | Tampering / EoP (prompt injection) | `get_doc`, `get_conventions`, `search` doc rows | high | mitigate | CLOSED | `untrusted()` with NFKC look-alike neutralising `api/src/mcp_server/serializers.py:40-115`; applied `tools/docs.py:102-145,168-188`, `tools/tickets.py:292-295,374-378`, `tools/team.py:69`; instructions `mcp_server/server.py:112-124`; no MCP output carries change notes; tests `test_mcp_docs.py:122,284,509,534,558,608` |
| T-05-54 | Elevation of privilege | `save_doc` by a member | high | mitigate | CLOSED | `require_lead` first in `preview_save` `docs_service.py:898` (`confirm_save` calls it first `:962`); `LEAD_ONLY_MCP` row `test_authz_matrix.py:79-87`; test `test_mcp_docs.py:481` (existing, missing, repo, invalid path × preview/confirm) |
| T-05-55 | Info disclosure | lead-only pages over MCP | high | mitigate | CLOSED | `list_docs`→`list_tree`, `get_doc`→`get_page`, `search`→`search_docs`, `get_conventions`→`get_conventions` (`docs_service.py:1415,1425`), `get_ticket`→`resolve_doc_links`, `spec_progress`→`team_query_service.py:351-352`; not_found never echoes the anchor `tools/docs.py:130-138`; tests `test_docs_visibility.py:150-173`, `test_mcp_docs.py:168,328` |
| T-05-56 | Tampering | AI client writing without consent | medium | mitigate | CLOSED | `tools/docs.py:243-253` (preview unless `confirm`), `revision_required` / `stale_doc` `docs_service.py:981-999`, `tools/docs.py:256-264`; `save_doc` absent from `AUTO_APPROVE_OK` `test_mcp_setup_doc.py:20-38,55-60` |
| T-05-57 | Tampering | MCP argument types | low | mitigate | CLOSED | typed signatures `tools/docs.py:76,199-210`, `scope: Literal[...]` `tools/tickets.py:327`; `check_path` in `get_page` / `preview_save`; section validated by outline `tools/docs.py:129-138`; `test_forced_change.py:121-137` covers every tool |
| T-05-58 | Denial of service | tool budget creep | low | mitigate | CLOSED | `test_mcp.py:323-324` (`== 29`, `<= 30`); `docs/adr/0019-mcp-tool-budget-30.md` |
| T-05-59 | Info disclosure | spec progress `docs` and doc-only labels | high | mitigate | CLOSED | `api/src/services/team_query_service.py:342-355` (`archived_at IS NULL`, `docs_service.visible_clause`); tests `test_docs_visibility.py:134-136,165-166,205-218` |
| T-05-60 | Info disclosure (cross-path enumeration) | every docs read path | high | mitigate | CLOSED | sweep `api/src/tests/test_docs_visibility.py:93-173` (tree, page, versions, version, comments list/add/edit/delete, linked-from, search, doc_links, spec progress, MCP list_docs/get_doc/section/search docs+all/get_conventions/spec_progress/get_ticket; writes 403 for any id) + `:224-295` (review-era version/comment history); call-site enumeration found no docs table read outside `docs_service` except `team_query_service` (filtered) |
| T-05-61 | Tampering (XSS) | page titles in Specs panel | medium | mitigate | CLOSED | `widgets/TeamView/SpecProgressPanel.tsx:26,38-40,58` (titles only in attributes/text; links via `getRouteDoc` / `getRouteNewDoc`, `URLSearchParams` `shared/const/router.ts:61-69`); test `TeamView.test.tsx:409-425` |
| T-05-62 | Info disclosure | docs and changelog text | high | mitigate | CLOSED | auditor grep for `skut_…`, `ghp_`, `github_pat_`, `sk-`, `KEY/TOKEN/SECRET/PASSWORD=<value>`, PEM headers over `CLAUDE.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`, `deploy/README.md`, `_docs/MCP-SETUP.md`, `docs/adr/*.md`, `docs/pattern-library/*.md`: 0 matches |
| T-05-63 | Tampering (integrity) | stale instructions | medium | mitigate | CLOSED | `CLAUDE.md:28` (29 tools, cap 30), `CLAUDE.md:58` ("Migrations 0001..0014", "Next revision is `0015_<slug>.py`": 0014 was added by review R2, so 0015 is the correct current value); no "Next revision is 0013/0014" or "0001..0012" line remains (grep) |
| T-05-SC | Tampering (supply chain) | markdown-it-py pin (05-01, medium); npm/pip installs (05-02..05-14, low) | medium | mitigate | CLOSED | `api/pyproject.toml:28` `markdown-it-py==4.2.0` = locked `api/uv.lock:657-658`; `git diff d97b537..HEAD` touches only `pyproject.toml` (+2) and `uv.lock` (+2 dependency lines), no new package; `ui/package.json` / `package-lock.json` unchanged; image installs the hash-pinned `uv export --locked` (`api/Dockerfile:18-21`); gate decision "Dependency" in `05-CONTEXT.md` gate log (no human checkpoint needed) |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*

---

## Accepted Risks Log

| Threat ID | Severity | Risk | Reason accepted (verified) |
|-----------|----------|------|----------------------------|
| T-05-16 | low | Heading ids are rendered without the `user-content-` prefix, so a heading could clobber a DOM id | Needed so anchors match GitHub and the server outline. Ids hold only slug characters (letters, digits, marks, `_`, `-`; `docAnchor.ts:16-29`), and the app reads no element by id at runtime except `getElementById('root')` once at boot (`main.tsx:5`), before any markdown exists. |
| T-05-40 | low | `?version=` in a member's URL | The UI ignores it for members (`DocsPage.tsx:324-325`, `DocView.tsx:382`). Members may read versions of pages they can already see (gate decision A6, history is useful AI context); lead-only pages stay 404, and since review CR-01 versions saved while a page was lead-only stay 404 too. |

Residual risk accepted during code review (not a T-05 register row, recorded for completeness): R2 IN-01, version-number gaps show that hidden versions exist (only the fact of a lead-only edit, never its title, note or body); recorded in `docs/ARCHITECTURE.md:297` known gaps.

Also accepted during code review (not a register row): 05-REVIEW-R2-api IN-01. Gaps in version numbers show members that hidden versions exist. Recorded in `docs/ARCHITECTURE.md` known gaps. Accepted by the orchestrator (YOLO), 2026-11-08.

---

## Unregistered Flags

None. Every SUMMARY `## Threat Flags` section (05-01..05-14) reports "None" and maps its surface to registered IDs.

---

## Review-era Changes: Mitigation Regression Check

| Change (05-REVIEW-DISPOSITION.md) | Effect on mitigations |
|-----------------------------------|-----------------------|
| CR-01 / R2 WR-05 version and comment lead-only filtering | strengthens T-05-29/49/60 (`version_visible_clause`, `comment_visible_clause`, `doc_comments.lead_only`) |
| WR-01..04 / R2 WR-03/04 `untrusted()` on all MCP doc text, anchors, no echo in errors | strengthens T-05-53/55; `list_docs` row titles stay plain by documented design (`tools/docs.py:8-9`, `server.py:120-121`), as for other list tools |
| R2 WR-01 attachment token fetch (`shared/api/attachmentFile.ts`) | preserves the attachment rule: token sent only to `API_BASE_URL` + `/api/v1/attachments/\d+`; non-PNG/JPEG/GIF/WebP become `application/octet-stream` and download; only image blobs open in a tab |
| UI CR-01 / WR-01 link rule | strengthens T-05-14 (`//`, `/\`, `\` refused; only SPA routes become router links) |
| R2 WR-02 dual FTS index (0014) | preserves T-05-23/24: both MATCHes use the escaped terms and sit in one query with `visible_clause` + `archived_at`; append-only triggers untouched |
| R2 WR-01 deploy order (migrate → `current` → docs-sync → up) | preserves T-05-09: a broken bundle stops the deploy before `up` (`remote-install.sh:142-187`) |

Informational (not findings): FTS5 bm25 uses corpus-wide statistics, so hidden sections can slightly change the ranking order of visible hits; no hidden text, snippet or count is returned (T-05-24 stays CLOSED). The T-05-08 in-image `.env` check is a recorded manual check, not a CI test; the static allow-list tests are automated.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-08 | 64 | 64 (62 mitigate, 2 accept) | 0 | gsd-security-auditor (ASVS L1, block_on high), after code review R3 |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-08
