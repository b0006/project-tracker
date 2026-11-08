# Phase 5: Team Docs and Architecture Space - Context

**Gathered:** 2026-11-08 (YOLO mode — no interactive discuss-phase. The user asked for the full GSD cycle without stopping; the orchestrator picked the recommended option at every open question, grounded in the ROADMAP notes for Phase 5, DOCS-01..04, the Phase 1–4 artifacts and the codebase. Later gate decisions are appended under "Gate decisions log".)
**Status:** Ready for planning

<domain>
## Phase Boundary

Add a **Docs** section to the tracker: a page tree, rendered markdown with deep links to every section, full-text search over sections, and comments. It shows the repo-maintained docs (the pattern library, `docs/ARCHITECTURE.md`, the tracker ADRs, the MCP setup guide), synced read-only from the repo on every release, next to lead-edited team pages. Lead pages are versioned (author, history, restore). Product architecture pages and product ADRs carry a proposed / accepted / superseded status and link to `spec:*` labels; the Team page's spec progress leads to the matching architecture page. Tickets link to doc sections with ordinary markdown links, shown on the ticket page. Over MCP a member's AI client lists, gets and searches docs, and `get_conventions(topic)` returns the pattern-library rules for a topic; the lead creates and edits pages over MCP with a preview/confirm step.

Out of scope (anti-Jira, ROADMAP note "not a wiki"): spaces, page permissions beyond lead-edits/member-reads, WYSIWYG, real-time co-editing, page locking, drafts/approval workflows, attachments inside doc pages (images by URL only), editing repo docs from the UI (they change through PRs), notifications for doc comments or edits (bell reasons stay ticket-only plus `report_reminder`), Telegram (Phase 6), an LLM anywhere.

</domain>

<decisions>
## Implementation Decisions

### Source of truth (the discuss-phase question in ROADMAP)
- **D-01:** Two sources, one store. **Repo pages** (`source = 'repo'`): `docs/pattern-library/*.md`, `docs/ARCHITECTURE.md`, `docs/adr/*.md` (not the README index, which the tree replaces) and `_docs/MCP-SETUP.md`. The repo is their source of truth: they change only through a PR + deploy, and are **read-only** in the UI and over MCP (write → 409 `doc_read_only`, copy "This page is maintained in the repo. Change it with a pull request."). **Team pages** (`source = 'team'`): created and edited by a lead in the UI or over MCP; the DB is their source of truth. Both live in the same tables, so the tree, search, comments, deep links and MCP treat them alike.
- **D-02:** The repo docs are bundled into the api image at build time (the planner picks the mechanism: Compose `additional_contexts` / a docs build context, or `deploy.sh` staging a copy beside `api/`; CI and the local dev stack must find the same files, via a `DOCS_SOURCE_DIR` setting that defaults to the repo root in dev/tests and to the bundled dir in the image). A sync (`docs_service.sync_repo_docs`) upserts each bundled file by its fixed path, writing a new version only when the content hash changed and archiving repo pages whose file disappeared. It runs as a worker `JOBS` entry `docs_sync` claimed once per bundle content hash (period key = short hash) — so every release syncs exactly once and a restart is a no-op — and as a CLI command `python -m src.cli docs-sync` (dev, tests, recovery). It never touches team pages.
- **D-03:** Fixed repo paths (the tree's top level, ordered): `conventions/frontend`, `conventions/backend-and-infra` (title "Team conventions"); `tracker/architecture`, `tracker/adr/<NNNN-slug>` ("Tracker architecture", ADRs nested and ordered by number, status parsed from the front matter: `accepted`, `superseded by NNNN` → superseded with a link); `guides/mcp-setup` ("Guides"). Team pages may use any other path; the default home for product work is `product/…` ("Product architecture"), with product ADRs under `product/adr/…`. Paths are lowercase `[a-z0-9-]` segments joined by `/`, at most 4 deep; the repo roots `conventions/`, `tracker/`, `guides/` are reserved for repo pages (a lead page there → 422 `invalid_doc_path`).

### Data model and versioning (DOCS-02)
- **D-04:** Migration `0013_docs.py` (no batch mode on `tickets`/`comments`; new tables only): `doc_pages(id, path UNIQUE, title, source 'repo'|'team', kind 'page'|'adr', status NULL|'proposed'|'accepted'|'superseded', superseded_by_path NULL, spec_labels JSON list, position INT, current_version INT, revision INT, archived_at NULL, created_at, updated_at, created_by NULL, updated_by NULL)`; `doc_page_versions(id, page_id FK, version INT, title, body_md, status, spec_labels, author_id NULL (repo sync → NULL with `source_ref` = the bundle hash / git sha), change_note NULL, created_at, UNIQUE(page_id, version))`, **append-only** (UPDATE/DELETE refused by DB triggers, mirrored in `tests/conftest.py` like `weekly_report_submissions`); `doc_sections(id, page_id FK, anchor, heading, level, position, text)` + an FTS5 index over sections (heading + text) for search; `doc_comments(id, page_id FK, author_id FK, body_md, created_at, updated_at, deleted_at NULL)`. The current body is the latest version (`doc_pages.current_version`); `doc_sections` is rebuilt by the service on every save/sync (derived data, never edited by hand).
- **D-05:** Every lead write is a new version with author and an optional change note; saves use optimistic concurrency like reports: the client sends the `revision` it loaded, a mismatch is 409 `stale_doc` (body carries the current revision), the UI says "Someone else saved this page. Reload to see their version." A save with no content change creates no version. "Restore" = save an older version's content as a new version (history is never rewritten). Leads may archive a team page (soft, reversible; archived pages leave the tree and search but keep their URL with an "Archived" banner); there is **no hard delete** anywhere (REST or MCP). Members get 403 on every doc write except comments.
- **D-06:** Comments: any active member or lead comments on any page (repo or team); authors edit or delete (soft) their own; a lead may delete any. Plain markdown, rendered with the existing sanitised `Markdown`. **No notifications** for doc comments or edits (the `notifications` CHECK and `log_event`'s ticket-only scope stay as they are; recorded as deferred).
- **D-07:** Authorization in `docs_service` (`require_lead` before existence for writes, ADR 0010 roles), every route with `get_current_user`; MCP calls the same service. The `github` system user never appears as an author or commenter; versions from the repo sync show "Repo" as author.

### Sections, deep links, ticket links (DOCS-01)
- **D-08:** One server-side markdown outline (Python, `markdown-it-py` — already in the lock transitively; the planner pins it directly at an exact, ≥14-day-old version) produces the sections: headings h1–h4 outside fenced code, GitHub-style anchors (lowercase, punctuation stripped, spaces → `-`, duplicates suffixed `-1`, `-2`). The API returns the outline with the page (`sections: [{anchor, heading, level}]`), and the UI renders heading ids **from the same algorithm** (a small TS port with a shared fixture test so both sides agree on the repo docs' real headings, including Cyrillic headings in MCP-SETUP.md) — the researcher confirms the exact slug rules against GitHub's. Deep link format: `/docs/<path>#<anchor>`; each heading shows a "Copy link" control.
- **D-09:** Tickets link to doc sections with ordinary markdown links in the description or a comment — relative `/docs/<path>#<anchor>` or the absolute `https://ulbi.soadap.com/docs/…`. Ticket reads resolve them on read (no new table): `GET /tickets/{ref}` gains `doc_links: [{path, anchor, page_title, section_heading, exists}]` (deduped, at most 20), shown as a "Docs" card on the ticket page; MCP `get_ticket` returns the same list. The doc page shows "Linked from" tickets (a bounded `LIKE` over ticket descriptions and comments for `/docs/<path>`; at most 20, newest first) — the planner may drop "Linked from" if it cannot be made cheap and correct, recording it as deferred.

### Search (DOCS-01, DOCS-03)
- **D-10:** `GET /docs/search?q=&limit=` runs FTS5 over doc sections (archived pages excluded) and returns section-level hits `{path, page_title, anchor, heading, snippet}` ranked by bm25, with the same query sanitising as ticket search (`search_service`). The Docs UI has a search box (results list → deep link). The global quick-open/search keeps searching tickets; docs search lives in the Docs section (one more result group in quick-open is the planner's call).

### MCP (DOCS-02, DOCS-03) and the tool budget
- **D-11:** MCP grows **25 → 29**: `list_docs()` (the tree: path, title, source, kind, status, spec labels; read-only), `get_doc(path, section=None)` (the page body, or one section when `section` is an anchor; outline; status; spec labels; latest version + author; read-only), `get_conventions(topic)` (read-only, below), and `save_doc(path, title=None, body_md=None, status=None, spec_labels=None, superseded_by=None, change_note=None, revision=None, confirm=False)` (lead only; creates when the path is new, edits otherwise and then `revision` is required; **preview by default** — returns what would change (created/edited, the changed fields, a line-count diff summary) and writes only with `confirm=true`; repo pages → `doc_read_only`). Docs search goes into the existing `search` tool: a new `scope` argument `tickets | docs | all` (default `all`), each row tagged `kind: ticket | doc`; ticket rows keep their current shape. No delete or archive tool. Doc bodies, titles and comments are wrapped with `untrusted()` like all user text.
- **D-12:** The D-24 cap of 25 is raised to **30** by a new **ADR 0019** ("MCP tool budget raised to 30"): docs are a new domain, merging or retiring Phase 2–4 tools would break clients configured from `_docs/MCP-SETUP.md`, and 30 leaves exactly one slot for Phase 6's report posting. `test_mcp.py` locks the 29 names and asserts `len <= 30`; `MCP-01`'s "about 20–25" gets a note pointing at ADR 0019. `_docs/MCP-SETUP.md` (Russian) documents the 4 tools and the `search` scope; `save_doc` is a write tool and is not auto-approved (`test_mcp_setup_doc.py` enforces it).
- **D-13:** `get_conventions(topic)`: a curated topic map in code (`docs_service.CONVENTION_TOPICS`), each topic → an ordered list of `(path, anchor)` sections of the pattern library (and, where relevant, `_docs/MIGRATIONS.md`-style repo docs if bundled), returning their text (each wrapped as untrusted), the deep links, and the list of all topics. Required topics: `fsd`, `api-layer`, `migrations`, `testing`; the researcher maps them plus a few more obvious ones (`errors`, `auth`, `background-jobs`, `forms`, `routing`, `state`, `theming`, `deploy`, `adr`) to real anchors in the current files. Topic matching is case-insensitive with aliases (`rtk-query` → `api-layer`, `alembic` → `migrations`, `tests` → `testing`). An unknown topic returns no rules, the topic list and the top 3 section hits from docs search (not an error). A test fails if any mapped anchor stops existing in the synced repo docs, so a doc edit cannot silently break a topic. Lead-edited "Conventions" overrides are out of scope (conventions live in the repo).

### Product architecture space (DOCS-04)
- **D-14:** Product pages are team pages (`source = 'team'`) with `kind = 'page' | 'adr'`. ADR pages have `status` proposed / accepted / superseded (required for kind adr, NULL for plain pages); superseding needs `superseded_by` = another ADR's path and shows "Superseded by …" both ways. Any team page can carry `spec_labels` (each must match `spec:[a-z0-9-]+`, at most 10; unknown labels are allowed — the spec may have no tickets yet). Repo ADRs show their parsed status read-only.
- **D-15:** `GET /specs/progress` (and MCP `spec_progress`, `team_query_service`) rows gain `docs: [{path, title, kind, status}]` — the non-archived pages linked to that label, plain pages first, then ADRs by path. The Team page's Spec progress panel links each spec to its first architecture page ("Architecture →", or "No architecture page yet" muted, with a lead-only "Create one" that opens a new page prefilled with the label). A spec label with linked pages but no tickets still appears in spec progress with 0/0. Ticket label chips for `spec:*` stay as they are.

### UI (DOCS-01, DOCS-02, DOCS-04) — the UI-SPEC fixes the details
- **D-16:** New lazy page `/docs` and `/docs/*` (FSD: `pages/DocsPage`, `widgets/DocsTree`, `widgets/DocView` (render + outline + comments), `features/EditDoc` (reuses `features/MarkdownEditor`), `features/DocHistory`, `entities/Doc`), a "Docs" item in the sidebar for everyone. Desktop: tree left, content centre, outline right (AntD `Anchor`); below `md` the tree and outline move into drawers, no page side-scroll at 320 px. Lead-only controls: New page, Edit, History (list of versions with author/date/note; view any version; Restore), status and spec labels, Archive. Members see the same page without them. Repo pages show a "Maintained in the repo" tag and no Edit. English UI strings (ADR 0009); repo docs render as written (MCP-SETUP is Russian).
- **D-17:** Rendering uses the existing `shared/ui/Markdown` (react-markdown + remark-gfm + rehype-sanitize, raw HTML stays sanitised) extended with heading ids/anchors (D-08), in-app routing for `/docs/…` links, and the current CSP (no new script/style sources, no Mermaid). Relative links between repo docs (`../adr/0017-….md`, `./frontend.md#…`) are rewritten to their `/docs/<path>` equivalents by the sync (or the renderer), so links inside the synced docs work.

### Docs and repo hygiene
- **D-18:** Docs: `docs/ARCHITECTURE.md` (the docs component, the two sources, sync job, data model, MCP 29), ADR 0019 (tool budget), `CLAUDE.md` (MCP 29 tools / cap 30, the docs invariants: repo pages read-only, versions append-only, sections derived, next migration 0014), `_docs/MCP-SETUP.md`, `CHANGELOG.md`, `deploy/README.md` (docs bundle + `docs_sync` job). After route/schema changes: export OpenAPI, run codegen, commit both.

### Lead-only pages and seed content (scope addition from the lead, 2026-11-08)
- **D-19:** Team pages (`source='team'`) get a `visibility` column with the values `team` (the default) or `lead`, as a CHECK in 0013 on `doc_pages`. Repo pages are always `team`. A `lead` page is invisible to members on every path: the tree / `list_docs`, page reads / `get_doc`, version reads, comments (list and create), docs search / FTS, the doc rows of MCP `search`, the `get_conventions` fallback hits, the `docs` rows in spec progress (REST and MCP), "Linked from", and ticket `doc_links` resolution (a member sees such a link as `exists: false`, with no title). A member gets **404 `not_found`, never 403**, so the page's existence does not leak. Member doc writes stay 403 `forbidden` before any existence check (D-07 order), so they leak nothing. A member commenting on a lead page gets 404. Only a lead can set or change `visibility` (UI editor + `save_doc(visibility=…)`). It is part of the versioned fields and is shown in history. The filter lives in `docs_service`, in one helper used by every read query, so REST, MCP, search and spec progress share it. Tests cover both the member and the lead case in `test_authz_matrix.py` / the docs authz tests and in the MCP tests (`list_docs`, `get_doc`, `search scope=docs`, spec progress). The UI shows a "Lead only" tag on those pages (tree node, page header, search hits) and a visibility control in the lead's editor ("Visible to: Everyone / Leads only"). Members never see either.
- **D-20:** Seed content is created **after the deploy is verified**. It is orchestrator work, not a plan task. The pages are created over REST/MCP `save_doc` with a temporary lead API token (`python -m src.cli create-api-token`, revoked afterwards) from the source files in `../sources/`:
  - `project/tz`: «3 поток. ТЗ – Аналог Slack», visibility team, Russian as written;
  - `project/stream-3`: stream-3 launch facts, visibility team;
  - `lead/teamlead-memo`: the organizer's memo for team leads, visibility **lead**.

  If a source file is missing when we get there, that page is skipped and reported. Plans only need the general-purpose creation path to accept these paths: the `project/` and `lead/` roots are not reserved, and Cyrillic titles and bodies are fine.

### Claude's Discretion
- Exact module names, the bundling mechanism (D-02), the FTS table shape (external-content vs contentless) and its trigger/explicit-maintenance strategy (must survive `create_all` in tests the way `tickets_fts` does), whether spec labels are a JSON column or a join table, the diff summary format in `save_doc` previews, ordering/`position` rules in the tree, whether "Linked from" ships (D-09), the plan split (ROADMAP suggests 2 plans; the plan-checker's file-count rule may split further).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` §Phase 5 — goal, 4 success criteria, notes (source of truth, "not a wiki")
- `.planning/REQUIREMENTS.md` — DOCS-01..04 (and MCP-01..03 for the tool conventions)
- `CLAUDE.md` — hard invariants (FSD direction, adapters commit, authz in services, no batch mode on tickets/comments, next migration 0013, contract/codegen, MCP conventions, `untrusted()`)
- `docs/ARCHITECTURE.md`, `docs/adr/README.md` (+ 0010, 0014, 0015, 0016), `docs/pattern-library/frontend.md`, `docs/pattern-library/backend-and-infra.md` — the docs being surfaced; next ADR is 0019
- `_docs/MCP-SETUP.md`, `_docs/MIGRATIONS.md`
- `api/src/services/search_service.py` (FTS5 query sanitising), `report_service.py` (revision / `stale_draft` pattern), `team_query_service.py` (spec progress), `authz.py`, `ticket_service.py`
- `api/src/mcp_server/` (tools, serializers `untrusted()`), `api/src/tests/test_mcp.py`, `test_mcp_setup_doc.py`, `test_forced_change.py`, `test_authz_matrix.py`, `tests/conftest.py` (FTS + append-only trigger mirrors)
- `api/src/worker/` (JOBS registry, `scheduled_runs` claim), `api/src/cli.py`
- `deploy/compose.yml`, `api/Dockerfile`, `deploy/scripts/deploy.sh`, `deploy/scripts/remote-install.sh`, `.github/workflows/ci.yml`
- `ui/src/shared/ui/Markdown/`, `ui/src/features/MarkdownEditor/`, `ui/src/widgets/TeamView/SpecProgressPanel.tsx`, `ui/src/widgets/Sidebar/`, `ui/src/app/providers/router/`, `ui/nginx.conf` (CSP)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `shared/ui/Markdown` (react-markdown 10, remark-gfm, rehype-raw + rehype-sanitize) and `features/MarkdownEditor` (ticket description editing).
- `search_service` FTS5 query building; `tickets_fts`/`comments_fts` creation mirrored in `tests/conftest.py`.
- `report_service` optimistic `revision` + 409 `stale_draft`; append-only triggers on `weekly_report_submissions` mirrored in conftest.
- Worker `JOBS` registry + `scheduled_runs` (`UNIQUE(job, period_key)`) — the `docs_sync` job fits as a period-keyed job.
- `team_query_service.spec_progress` (labels with the `spec:` prefix), `widgets/TeamView/SpecProgressPanel.tsx`.
- `markdown-it-py` 4.2.0 is already installed transitively (rich); PyYAML is available for ADR front matter.

### Integration Points
- `api/src/api/v1/__init__.py` (new `docs` router), `api/src/core/config.py` (`DOCS_SOURCE_DIR`), `api/src/models/`, `api/alembic/versions/0013_docs.py`, `api/src/worker/scheduler.py` (JOBS), `api/src/cli.py` (`docs-sync`).
- Route matrices (`test_forced_change.py`, `test_authz_matrix.py`) must list every new route.
- Contract: `api/openapi.json` + `ui/src/shared/api/generated/` after route changes; codegen filter + `rtkApi.tagTypes` gain `docs` tags.
- Build: the api image needs the repo docs (D-02) — `api/Dockerfile` build context is `api/` today.
- UI: router config + `RequireLead` for nothing new (docs are for everyone; lead-only controls are hidden by `selectIsLead`, the server enforces), sidebar item, TicketPage sidebar slot for the Docs card.

</code_context>

<specifics>
## Specific Ideas

- Production has no teammates yet (only the lead account), so the MCP surface can grow without migrating anyone's client config; the setup guide is what new members will follow.
- The pattern library is in English; `_docs/MCP-SETUP.md` is in Russian with Cyrillic headings — anchors must work for both.
- `docs/pattern-library/backend-and-infra.md` has `#` lines inside fenced bash blocks (e.g. "# 1. DB dump") — the outline must skip fenced code.
- Live verify: open `/docs`, follow a deep link from a ticket, search "refresh", edit a product page twice and view history, `get_conventions("fsd")` over MCP with a temporary CLI token (revoked after), the Team page "Architecture →" link for a `spec:*` label.

</specifics>

<deferred>
## Deferred Ideas

- Notifications for doc comments and edits (needs a new bell reason and the notifications CHECK change) — later phase or Phase 6 with Telegram.
- Editing repo docs from the UI (would need a PR-writing GitHub integration).
- Lead-curated convention overrides for `get_conventions`.
- Images/attachments uploaded into doc pages.
- A visual diff between versions beyond the summary (unless cheap with existing deps).

</deferred>

## Gate decisions log

- 2026-11-08 (orchestrator): Context written in YOLO mode; tool budget decision → ADR 0019 (cap 30, 29 used).
</content>
</invoke>
- 2026-11-08 (orchestrator): UI-SPEC approved after 1 revision (checker: bare "Cancel" labels → specific labels). Researcher picks U1..U36 live in 05-UI-SPEC.md "Researcher picks"; notable: three columns only at xl+, history lead-only, heading ids set after rehype-sanitize via shared/lib/docAnchor.ts (shared fixture with the server slugger), /docs/_new?path=&spec= for new pages, no in-app route blocking (BrowserRouter), external images shown as links (CSP unchanged).
- 2026-11-08 (orchestrator, after RESEARCH): open questions resolved —
  - **Bundling:** build the api image from the repo root (`build: {context: .., dockerfile: api/Dockerfile}`) with an allow-list root `.dockerignore`. The docs go into `/app/repo-docs` with `DOCS_SOURCE_DIR` set there, so D-02 is settled this way. `deploy.sh` must ship `docs/` and `_docs/MCP-SETUP.md` too.
  - **A6:** members may read page versions through REST and MCP, because reads are harmless and history is useful context for AI clients. The History UI stays lead-only, as U-picks and D-16 require.
  - **Size cap:** team page bodies are limited to 200,000 characters, enforced as 422 `doc_too_long`.
  - **A4:** doc search uses `search_service` sanitising plus prefix matching on each term. This still counts as "the same sanitising" for D-10.
  - **A5:** fix the dead `../research_notes/…` link in `docs/pattern-library/backend-and-infra.md` by removing the link and keeping its text. Any repo link that still cannot be resolved becomes a GitHub link to `ulbi-project-group-12/project-tracker` on `main`.
  - **Links:** repo-doc links are rewritten when a page is read, never stored in versions.
  - **Sync key:** the `docs_sync` period key is the content hash plus `OUTLINE_VERSION`. The sync refuses to archive anything when a fixed repo file is missing; it fails the run instead.
  - **ADR front matter:** parsed by a flat `key: value` parser, never PyYAML, with the ADR number taken from the filename.
  - **Dependency:** the `markdown-it-py` direct pin is the version already locked (4.2.0, older than 14 days), so no human checkpoint is needed.

- 2026-11-08 (orchestrator): scope addition from the lead via the parent session — D-19 lead-only visibility, D-20 seed pages after deploy.
- 2026-11-08 (orchestrator): D-20 amended (from the lead, via the parent session): fourth seed page `project/stream-3-kickoff` (visibility team) = sources/stream-3-kickoff-summary.md + a closing section «Расшифровка» with the full transcript from sources/stream-3-kickoff-meeting.subtitles.txt; if that exceeds the 200k body cap, the transcript becomes its own page `project/stream-3-kickoff-transcript` linked from the summary.
- 2026-11-08 (orchestrator): D-20 amended again (from the lead, via the parent session). Three more seed pages, created after the deploy is verified:
  - `product/architecture` (kind page, visibility team) from `reports/Slack analog architecture and stack.md`, with up to 10 central `spec:*` labels from `slack-analog-roadmap.json`, starting with realtime, chat and access;
  - `project/process` from `reports/Процесс команды Slack analog.md`;
  - `project/roadmap` from `reports/Slack analog roadmap.md`, with a top note: static research version, the live roadmap will be the Phase 5.2 Roadmap page.

  A source over the 200k cap is split into `…/part-N` sub-pages instead of being truncated.
  - Seed labels for `product/architecture` (the roadmap has no `spec:chat` or `spec:access`): spec:realtime, spec:realtime-proto, spec:messaging, spec:auth, spec:workspaces, spec:channels, spec:threads-reactions, spec:files, spec:notifications, spec:search. All three sources are under 200k characters (the largest is 139 KB), so none needs splitting.
- 2026-11-08 (orchestrator): D-20 amended (from the lead): seed page `project/gsd` «GSD для команды» (team, Russian) from `guides/GSD для команды.md`; its links to `project/process` must resolve. `project/process` is re-read at seed time because it gained §12 «GSD в команде».
