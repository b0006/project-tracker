# Phase 5: Team Docs and Architecture Space - Research

**Researched:** 2026-11-08
**Domain:** In-app docs (markdown outline + FTS5 + versioning) on FastAPI/SQLite, MCP tools, React 19 / AntD 6 docs UI, Docker image bundling
**Confidence:** HIGH (codebase reads and executed probes); MEDIUM only where marked (droplet Compose version, GitHub-parity edge cases)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Source of truth (the discuss-phase question in ROADMAP)
- **D-01:** Two sources, one store. **Repo pages** (`source = 'repo'`): `docs/pattern-library/*.md`, `docs/ARCHITECTURE.md`, `docs/adr/*.md` (not the README index, which the tree replaces) and `_docs/MCP-SETUP.md`. The repo is their source of truth: they change only through a PR + deploy, and are **read-only** in the UI and over MCP (write → 409 `doc_read_only`, copy "This page is maintained in the repo. Change it with a pull request."). **Team pages** (`source = 'team'`): created and edited by a lead in the UI or over MCP; the DB is their source of truth. Both live in the same tables, so the tree, search, comments, deep links and MCP treat them alike.
- **D-02:** The repo docs are bundled into the api image at build time (the planner picks the mechanism: Compose `additional_contexts` / a docs build context, or `deploy.sh` staging a copy beside `api/`; CI and the local dev stack must find the same files, via a `DOCS_SOURCE_DIR` setting that defaults to the repo root in dev/tests and to the bundled dir in the image). A sync (`docs_service.sync_repo_docs`) upserts each bundled file by its fixed path, writing a new version only when the content hash changed and archiving repo pages whose file disappeared. It runs as a worker `JOBS` entry `docs_sync` claimed once per bundle content hash (period key = short hash) — so every release syncs exactly once and a restart is a no-op — and as a CLI command `python -m src.cli docs-sync` (dev, tests, recovery). It never touches team pages.
- **D-03:** Fixed repo paths (the tree's top level, ordered): `conventions/frontend`, `conventions/backend-and-infra` (title "Team conventions"); `tracker/architecture`, `tracker/adr/<NNNN-slug>` ("Tracker architecture", ADRs nested and ordered by number, status parsed from the front matter: `accepted`, `superseded by NNNN` → superseded with a link); `guides/mcp-setup` ("Guides"). Team pages may use any other path; the default home for product work is `product/…` ("Product architecture"), with product ADRs under `product/adr/…`. Paths are lowercase `[a-z0-9-]` segments joined by `/`, at most 4 deep; the repo roots `conventions/`, `tracker/`, `guides/` are reserved for repo pages (a lead page there → 422 `invalid_doc_path`).

#### Data model and versioning (DOCS-02)
- **D-04:** Migration `0013_docs.py` (no batch mode on `tickets`/`comments`; new tables only): `doc_pages(id, path UNIQUE, title, source 'repo'|'team', kind 'page'|'adr', status NULL|'proposed'|'accepted'|'superseded', superseded_by_path NULL, spec_labels JSON list, position INT, current_version INT, revision INT, archived_at NULL, created_at, updated_at, created_by NULL, updated_by NULL)`; `doc_page_versions(id, page_id FK, version INT, title, body_md, status, spec_labels, author_id NULL (repo sync → NULL with `source_ref` = the bundle hash / git sha), change_note NULL, created_at, UNIQUE(page_id, version))`, **append-only** (UPDATE/DELETE refused by DB triggers, mirrored in `tests/conftest.py` like `weekly_report_submissions`); `doc_sections(id, page_id FK, anchor, heading, level, position, text)` + an FTS5 index over sections (heading + text) for search; `doc_comments(id, page_id FK, author_id FK, body_md, created_at, updated_at, deleted_at NULL)`. The current body is the latest version (`doc_pages.current_version`); `doc_sections` is rebuilt by the service on every save/sync (derived data, never edited by hand).
- **D-05:** Every lead write is a new version with author and an optional change note; saves use optimistic concurrency like reports: the client sends the `revision` it loaded, a mismatch is 409 `stale_doc` (body carries the current revision), the UI says "Someone else saved this page. Reload to see their version." A save with no content change creates no version. "Restore" = save an older version's content as a new version (history is never rewritten). Leads may archive a team page (soft, reversible; archived pages leave the tree and search but keep their URL with an "Archived" banner); there is **no hard delete** anywhere (REST or MCP). Members get 403 on every doc write except comments.
- **D-06:** Comments: any active member or lead comments on any page (repo or team); authors edit or delete (soft) their own; a lead may delete any. Plain markdown, rendered with the existing sanitised `Markdown`. **No notifications** for doc comments or edits (the `notifications` CHECK and `log_event`'s ticket-only scope stay as they are; recorded as deferred).
- **D-07:** Authorization in `docs_service` (`require_lead` before existence for writes, ADR 0010 roles), every route with `get_current_user`; MCP calls the same service. The `github` system user never appears as an author or commenter; versions from the repo sync show "Repo" as author.

#### Sections, deep links, ticket links (DOCS-01)
- **D-08:** One server-side markdown outline (Python, `markdown-it-py` — already in the lock transitively; the planner pins it directly at an exact, ≥14-day-old version) produces the sections: headings h1–h4 outside fenced code, GitHub-style anchors (lowercase, punctuation stripped, spaces → `-`, duplicates suffixed `-1`, `-2`). The API returns the outline with the page (`sections: [{anchor, heading, level}]`), and the UI renders heading ids **from the same algorithm** (a small TS port with a shared fixture test so both sides agree on the repo docs' real headings, including Cyrillic headings in MCP-SETUP.md) — the researcher confirms the exact slug rules against GitHub's. Deep link format: `/docs/<path>#<anchor>`; each heading shows a "Copy link" control.
- **D-09:** Tickets link to doc sections with ordinary markdown links in the description or a comment — relative `/docs/<path>#<anchor>` or the absolute `https://ulbi.soadap.com/docs/…`. Ticket reads resolve them on read (no new table): `GET /tickets/{ref}` gains `doc_links: [{path, anchor, page_title, section_heading, exists}]` (deduped, at most 20), shown as a "Docs" card on the ticket page; MCP `get_ticket` returns the same list. The doc page shows "Linked from" tickets (a bounded `LIKE` over ticket descriptions and comments for `/docs/<path>`; at most 20, newest first) — the planner may drop "Linked from" if it cannot be made cheap and correct, recording it as deferred.

#### Search (DOCS-01, DOCS-03)
- **D-10:** `GET /docs/search?q=&limit=` runs FTS5 over doc sections (archived pages excluded) and returns section-level hits `{path, page_title, anchor, heading, snippet}` ranked by bm25, with the same query sanitising as ticket search (`search_service`). The Docs UI has a search box (results list → deep link). The global quick-open/search keeps searching tickets; docs search lives in the Docs section (one more result group in quick-open is the planner's call).

#### MCP (DOCS-02, DOCS-03) and the tool budget
- **D-11:** MCP grows **25 → 29**: `list_docs()` (the tree: path, title, source, kind, status, spec labels; read-only), `get_doc(path, section=None)` (the page body, or one section when `section` is an anchor; outline; status; spec labels; latest version + author; read-only), `get_conventions(topic)` (read-only, below), and `save_doc(path, title=None, body_md=None, status=None, spec_labels=None, superseded_by=None, change_note=None, revision=None, confirm=False)` (lead only; creates when the path is new, edits otherwise and then `revision` is required; **preview by default** — returns what would change (created/edited, the changed fields, a line-count diff summary) and writes only with `confirm=true`; repo pages → `doc_read_only`). Docs search goes into the existing `search` tool: a new `scope` argument `tickets | docs | all` (default `all`), each row tagged `kind: ticket | doc`; ticket rows keep their current shape. No delete or archive tool. Doc bodies, titles and comments are wrapped with `untrusted()` like all user text.
- **D-12:** The D-24 cap of 25 is raised to **30** by a new **ADR 0019** ("MCP tool budget raised to 30"): docs are a new domain, merging or retiring Phase 2–4 tools would break clients configured from `_docs/MCP-SETUP.md`, and 30 leaves exactly one slot for Phase 6's report posting. `test_mcp.py` locks the 29 names and asserts `len <= 30`; `MCP-01`'s "about 20–25" gets a note pointing at ADR 0019. `_docs/MCP-SETUP.md` (Russian) documents the 4 tools and the `search` scope; `save_doc` is a write tool and is not auto-approved (`test_mcp_setup_doc.py` enforces it).
- **D-13:** `get_conventions(topic)`: a curated topic map in code (`docs_service.CONVENTION_TOPICS`), each topic → an ordered list of `(path, anchor)` sections of the pattern library (and, where relevant, `_docs/MIGRATIONS.md`-style repo docs if bundled), returning their text (each wrapped as untrusted), the deep links, and the list of all topics. Required topics: `fsd`, `api-layer`, `migrations`, `testing`; the researcher maps them plus a few more obvious ones (`errors`, `auth`, `background-jobs`, `forms`, `routing`, `state`, `theming`, `deploy`, `adr`) to real anchors in the current files. Topic matching is case-insensitive with aliases (`rtk-query` → `api-layer`, `alembic` → `migrations`, `tests` → `testing`). An unknown topic returns no rules, the topic list and the top 3 section hits from docs search (not an error). A test fails if any mapped anchor stops existing in the synced repo docs, so a doc edit cannot silently break a topic. Lead-edited "Conventions" overrides are out of scope (conventions live in the repo).

#### Product architecture space (DOCS-04)
- **D-14:** Product pages are team pages (`source = 'team'`) with `kind = 'page' | 'adr'`. ADR pages have `status` proposed / accepted / superseded (required for kind adr, NULL for plain pages); superseding needs `superseded_by` = another ADR's path and shows "Superseded by …" both ways. Any team page can carry `spec_labels` (each must match `spec:[a-z0-9-]+`, at most 10; unknown labels are allowed — the spec may have no tickets yet). Repo ADRs show their parsed status read-only.
- **D-15:** `GET /specs/progress` (and MCP `spec_progress`, `team_query_service`) rows gain `docs: [{path, title, kind, status}]` — the non-archived pages linked to that label, plain pages first, then ADRs by path. The Team page's Spec progress panel links each spec to its first architecture page ("Architecture →", or "No architecture page yet" muted, with a lead-only "Create one" that opens a new page prefilled with the label). A spec label with linked pages but no tickets still appears in spec progress with 0/0. Ticket label chips for `spec:*` stay as they are.

#### UI (DOCS-01, DOCS-02, DOCS-04) — the UI-SPEC fixes the details
- **D-16:** New lazy page `/docs` and `/docs/*` (FSD: `pages/DocsPage`, `widgets/DocsTree`, `widgets/DocView` (render + outline + comments), `features/EditDoc` (reuses `features/MarkdownEditor`), `features/DocHistory`, `entities/Doc`), a "Docs" item in the sidebar for everyone. Desktop: tree left, content centre, outline right (AntD `Anchor`); below `md` the tree and outline move into drawers, no page side-scroll at 320 px. Lead-only controls: New page, Edit, History (list of versions with author/date/note; view any version; Restore), status and spec labels, Archive. Members see the same page without them. Repo pages show a "Maintained in the repo" tag and no Edit. English UI strings (ADR 0009); repo docs render as written (MCP-SETUP is Russian).
- **D-17:** Rendering uses the existing `shared/ui/Markdown` (react-markdown + remark-gfm + rehype-sanitize, raw HTML stays sanitised) extended with heading ids/anchors (D-08), in-app routing for `/docs/…` links, and the current CSP (no new script/style sources, no Mermaid). Relative links between repo docs (`../adr/0017-….md`, `./frontend.md#…`) are rewritten to their `/docs/<path>` equivalents by the sync (or the renderer), so links inside the synced docs work.

#### Docs and repo hygiene
- **D-18:** Docs: `docs/ARCHITECTURE.md` (the docs component, the two sources, sync job, data model, MCP 29), ADR 0019 (tool budget), `CLAUDE.md` (MCP 29 tools / cap 30, the docs invariants: repo pages read-only, versions append-only, sections derived, next migration 0014), `_docs/MCP-SETUP.md`, `CHANGELOG.md`, `deploy/README.md` (docs bundle + `docs_sync` job). After route/schema changes: export OpenAPI, run codegen, commit both.

### Claude's Discretion
- Exact module names, the bundling mechanism (D-02), the FTS table shape (external-content vs contentless) and its trigger/explicit-maintenance strategy (must survive `create_all` in tests the way `tickets_fts` does), whether spec labels are a JSON column or a join table, the diff summary format in `save_doc` previews, ordering/`position` rules in the tree, whether "Linked from" ships (D-09), the plan split (ROADMAP suggests 2 plans; the plan-checker's file-count rule may split further).

### Deferred Ideas (OUT OF SCOPE)
- Notifications for doc comments and edits (needs a new bell reason and the notifications CHECK change) — later phase or Phase 6 with Telegram.
- Editing repo docs from the UI (would need a PR-writing GitHub integration).
- Lead-curated convention overrides for `get_conventions`.
- Images/attachments uploaded into doc pages.
- A visual diff between versions beyond the summary (unless cheap with existing deps).

### Gate decisions (from CONTEXT.md log)
- Tool budget → ADR 0019 (cap 30, 29 used). UI-SPEC approved; picks U1..U36 in 05-UI-SPEC.md (three columns only at xl+, history lead-only, heading ids set after rehype-sanitize via `shared/lib/docAnchor.ts` with a shared fixture, `/docs/_new?path=&spec=`, no in-app route blocking, external images shown as links, CSP unchanged).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DOCS-01 | Docs section: page tree, full-text search, deep links to sections, tickets link to a doc section; renders pattern library, tracker architecture, ADRs, MCP setup guide | Bundling (Q1), outline + slug rules verified on all 22 bundled files (Q2), FTS5 design + Cyrillic probe (Q3), link rewriting (Q8), `doc_links` (Q9), UI Markdown/router/sidebar/ticket slot (Q11) |
| DOCS-02 | Lead creates/edits pages in UI or MCP; every edit versioned with author and history; members read and comment | Append-only versions pattern (Q4), `stale_doc` revision pattern, `save_doc` preview/confirm (Q6), route matrices (Q10) |
| DOCS-03 | AI client lists, gets, searches docs over MCP; `get_conventions(topic)` returns pattern-library rules | Tool registration + lock 25→29 (Q6), `search` scope, topic map with computed anchors (Q7) |
| DOCS-04 | Product architecture pages and ADRs with proposed/accepted/superseded, linked to `spec:*`; spec progress links to its architecture page | `team_query_service.spec_progress` extension (Q9), SpecProgressPanel (Q11), ADR front-matter parsing pitfall (Pitfall 2) |
</phase_requirements>

## Summary

Everything this phase needs already has a precedent in the codebase: external-content FTS5 with sync triggers (`tickets_fts`), append-only tables enforced by triggers and mirrored in `conftest.py` (`weekly_report_submissions`), optimistic `revision` + 409 (`stale_draft`), period-keyed worker jobs (`scheduled_runs`), preview/confirm MCP tools, and `untrusted()` wrapping. The new parts are a markdown outline (markdown-it-py, already locked at 4.2.0), a GitHub-compatible slugger ported to TS, and getting the repo docs into the api image.

Probes run in this session settled the risky unknowns. The Python and TS slug ports give **identical output on all 170 real headings** of the bundle, Cyrillic included. markdown-it-py skips the 11 `#` lines that sit inside fenced code in `backend-and-infra.md` (48 `^#` lines, 37 real headings). Every internal `#fragment` link in the bundle resolves with the slugger. The repo docs contain only **5 markdown links in total** (one `#fragment`, two ADR→ADR, one to `adr/README.md`, one to a path that does not exist). Four findings change the plan:
1. **ADR front matter must be stripped before parsing.** In CommonMark, `deciders: …\n---` parses as a setext h2.
2. **PyYAML reads `id: 0016` as the integer 14** (octal). Don't use `yaml.safe_load` for front matter.
3. **FTS5 `porter unicode61` neither stems Russian nor folds ё→е**, even with `remove_diacritics 2`. Prefix queries are the practical fix.
4. **`deploy.sh` ships only `api ui deploy`**, so the docs never reach the box today. CI never builds the image.

`shared/ui/Markdown` does **not** use rehype-raw. CONTEXT says it does, but `Markdown.tsx:1-3` imports only remark-gfm and rehype-sanitize. So raw-HTML headings never become headings on either side, and parity is easier than feared.

**Primary recommendation:** Build the api image from the repo-root context (`build: {context: .., dockerfile: api/Dockerfile}`) with an allow-list root `.dockerignore`, copying `docs/` and `_docs/MCP-SETUP.md` to `/app/repo-docs` (`ENV DOCS_SOURCE_DIR=/app/repo-docs`). Do one pure `core/doc_outline.py` (front-matter strip, markdown-it-py outline, slugger, link rewrite) mirrored by `shared/lib/docAnchor.ts`, with a shared markdown-cases fixture. Use an external-content `doc_sections_fts` with triggers, mirrored in conftest. Store repo versions as raw source (front matter stripped) and rewrite links **at read time**.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Bundling repo docs | Build (Dockerfile / compose / deploy.sh) | — | D-02: files baked into the image; worker + api share the image |
| Repo sync (`docs_sync`) | Worker (JOBS) + CLI | API/Backend service | Invariant: no background work in the FastAPI lifespan (CLAUDE.md) |
| Outline, anchors, link rewrite | API/Backend (pure `core/`) | Browser (TS port for heading ids) | One algorithm, two runtimes; server is the source for `sections` |
| Versioning, revision, authz | API/Backend (`docs_service`) | Database (append-only triggers) | Authz lives in services (MCP has no router); DB refuses UPDATE/DELETE on versions |
| Search | Database (FTS5) | API (`docs_service.search`, query sanitising) | Same as ticket search |
| `doc_links`, Linked from | API/Backend (computed on read) | — | D-09: no new table |
| Spec → architecture link | API (`team_query_service`) | Browser (SpecProgressPanel) | One read model for REST + MCP |
| Rendering, deep-link scroll, Copy link | Browser | — | CSP unchanged; sanitised markdown |
| MCP tools | API (MCP adapter) | — | Thin adapters over `docs_service` |

## Project Constraints (from CLAUDE.md)

- FSD import direction `app → pages → widgets → features → entities → shared`; slices only through `index.ts`.
- **Adapters commit, services only flush.** REST handlers, MCP tools and CLI commands own `commit()`. Worker DB jobs run inside the scheduler's claim transaction and only flush.
- **Authorization lives in services:** `require_lead(actor)` checked before existence. The CLI passes `SYSTEM`.
- **New routes use `get_current_user`** (forced-change gate).
- **Exactly one worker; no scheduler, poller or background task in the FastAPI lifespan.** New background work is a `JOBS` entry claimed in `scheduled_runs`.
- **No network call inside a transaction.** (The docs sync needs no network.)
- **The system user is excluded by `is_system`, never by username.** Docs authors and commenters must filter it.
- **SQLite transactions are BEGIN IMMEDIATE and short.**
- **Migrations are deploy-safe and data-preserving.** Never batch mode on `tickets`/`comments`. Next revision `0013_<slug>.py`; migrations run in the one-shot `migrate` service. Every migration must work with the previous release's code (new tables only: safe).
- **Contract:** after any route/schema change, export OpenAPI + codegen, commit both; never hand-edit `ui/src/shared/api/generated/`.
- **MCP conventions:** flat verb-named tools, `_actor(db)` first in every tool, key-first results, `untrusted()` for user text, preview by default with `apply`/`confirm`, no delete tools, `test_mcp.py` locks names, `test_mcp_setup_doc.py` requires every tool in `_docs/MCP-SETUP.md` and no write tool auto-approved.
- **No secrets in the repo or in docs.**
- **iCloud symlinks** `api/.venv`, `ui/node_modules`: never delete or replace; never commit.
- Supply chain: no tool release younger than ~14 days, exact pins. `api/pyproject.toml` has `exclude-newer = "2026-10-23T00:00:00Z"`.
- Ruff `0.17.2` (CI-locked), line length 100. Deploy only when asked.
- English UI strings (ADR 0009). Error copy through `errorMessage(getErrorCode(e))`.

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| markdown-it-py | 4.2.0 (locked, uploaded 2026-05-07) [VERIFIED: api/uv.lock:657-666 `version = "4.2.0"`] | Server outline: heading tokens outside fences, section line ranges (`token.map`) | Already installed via `typer → rich → markdown-it-py` [VERIFIED: uv.lock dependents]; CommonMark-compliant; ran successfully in `api/.venv` this session |
| SQLite FTS5 | bundled with Python's sqlite (3.54.1 local) [VERIFIED: probe] | Section search, `snippet()`, `bm25()` | Same engine as `tickets_fts` |
| react-markdown / remark-gfm / rehype-sanitize | 10.1.0 / 4.0.1 / 6.0.0 (hast-util-sanitize 5.0.2) [VERIFIED: ui/node_modules package.json] | Rendering, unchanged | Existing `shared/ui/Markdown` |
| antd `Anchor`, `Tree`, `Drawer` | 6.3.6 [VERIFIED: node_modules/antd/package.json] | Outline, tree, drawers | Locked design system |
| Python stdlib `unicodedata`, `difflib`, `hashlib`, `urllib.parse` | 3.12 (CI/image) | Slugger, `save_doc` diff summary, bundle hash, anchor decode | No new deps |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| PyYAML | 6.0.3 (transitive via uvicorn) | **Do not use for front matter** | Only if the planner insists. Then `yaml.load(text, Loader=yaml.BaseLoader)` (all strings). See Pitfall 2 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| markdown-it-py outline | regex over `^#` lines | Regex counts the 11 fenced `#` lines in backend-and-infra.md (48 vs 37 headings, verified) |
| local TS slugger | `github-slugger` npm package | UI-SPEC "Registry Safety": no new npm deps; a local port is ~10 lines and verified identical to the Python port |
| repo-root build context | Compose `additional_contexts` | Needs Compose ≥ 2.17 + BuildKit on the droplet [ASSUMED]; the box version is unverified (deploy notes say v5.6.1 was "checked locally") |

**Installation (api):** add `"markdown-it-py==4.2.0"` to `[project].dependencies` in `api/pyproject.toml`, run `uv lock` (exclude-newer keeps 4.2.0), and commit `uv.lock`. No UI packages.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| markdown-it-py | PyPI | 4.2.0 published 2026-05-07 (6 months) | unknown (PyPI exposes none) | github.com/executablebooks/markdown-it-py | [SUS] (reason: `unknown-downloads` only) | Approved with checkpoint. It is already in `uv.lock` with sha256 hashes as a transitive dependency of typer→rich; pinning it directly adds no new code |
| pyyaml | PyPI | 6.0.3 published 2025-09-25 | unknown | pyyaml.org | [SUS] (`unknown-downloads`) | Not recommended (not needed); already transitive via uvicorn |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** markdown-it-py (SUS only because PyPI publishes no download counts). The planner adds a light `checkpoint:human-verify`: confirm that `uv lock` keeps `markdown-it-py 4.2.0` with the same hash as `uv.lock:665`.

## Settled Unknowns (orchestrator questions 1–11)

### Q1. Bundling repo docs into the api image

**Evidence:**
- `deploy/compose.yml:43` `build: ../api`. `migrate` and `worker` reuse `image: ulbi-tracker-api:${RELEASE:-latest}` with `pull_policy: never` (compose.yml:16-17, 37, 63). The worker therefore runs the **same image** and sees the same bundled files and `ENV` [VERIFIED: deploy/compose.yml].
- `api/Dockerfile:17-25`: `COPY pyproject.toml uv.lock ./` … `COPY alembic.ini .`, `COPY alembic ./alembic`, `COPY src ./src`. The context is `api/` [VERIFIED].
- `deploy/scripts/deploy.sh:71-78`: the tarball is `api ui deploy` only, so **`docs/` and `_docs/` never reach the box** [VERIFIED].
- `remote-install.sh:111` builds on the box: `RELEASE="$REL" $DC build --pull -q` [VERIFIED].
- `.github/workflows/ci.yml` has jobs `api`, `ui`, `contract`, and **no image build** [VERIFIED: ci.yml:19-123]. A broken Dockerfile COPY would only show at deploy time.
- `remote-install.sh:132` comment: "Compose (v5.6.1, checked locally)". Phase 4 04-20-SUMMARY:201: "The droplet's compose version may differ". The droplet version is **not verified** [VERIFIED: repo text]. Local: Docker 29.9.2, Compose v5.6.1, buildx 0.38.1 [VERIFIED: probe].
- No `.dockerignore` exists anywhere (`ls` probe) [VERIFIED].
- `api/src/tests/test_compose_worker.py:55` asserts `api["build"] == "../api"`. This test must change with any mechanism [VERIFIED].
- The root `docker-compose.yml:3` dev build is `build: ./api` [VERIFIED].

**Recommendation: build from the repo root, with an allow-list root `.dockerignore`.** It works with any Compose v2 and with BuildKit or the classic builder, needs no named contexts, and keeps dev, CI and the droplet on one path.
- `deploy/compose.yml` api: `build: {context: .., dockerfile: api/Dockerfile}`. Dev `docker-compose.yml`: `build: {context: ., dockerfile: api/Dockerfile}`.
- `api/Dockerfile`: prefix every COPY with `api/`, and add:
  ```dockerfile
  COPY docs/ARCHITECTURE.md /app/repo-docs/docs/ARCHITECTURE.md
  COPY docs/pattern-library /app/repo-docs/docs/pattern-library
  COPY docs/adr /app/repo-docs/docs/adr
  COPY _docs/MCP-SETUP.md /app/repo-docs/_docs/MCP-SETUP.md
  ENV DOCS_SOURCE_DIR=/app/repo-docs
  ```
  The **repo-relative layout is kept inside the bundle**, so the same link-rewrite code works on the repo root (dev, tests, CI) and on `/app/repo-docs` (image).
- The root `.dockerignore` is an allow-list: `*`, then `!api/pyproject.toml`, `!api/uv.lock`, `!api/alembic.ini`, `!api/alembic`, `!api/src`, `!docs/ARCHITECTURE.md`, `!docs/pattern-library`, `!docs/adr`, `!_docs/MCP-SETUP.md`, then `**/__pycache__`, `**/*.pyc`, `**/._*`. It keeps `.git`, `.planning`, `ui/node_modules` and the iCloud symlinks out of the context. The ui build context (`../ui`) is unaffected.
- `deploy.sh:77`: ship `api ui deploy docs _docs/MCP-SETUP.md .dockerignore`. Update the dry-run echo at :57 and the header comment at :8.
- `DOCS_SOURCE_DIR` in `core/config.py`: default `""`, resolved by a helper to `Path(__file__).resolve().parents[3]` (the repo root from `api/src/core/config.py`). Inside the image that path would be `/`, so the Dockerfile `ENV` is mandatory. A test should assert it.
- Dev compose (`docker-compose.dev.yml`) may add `- ./docs:/app/repo-docs/docs:ro` and `- ./_docs/MCP-SETUP.md:/app/repo-docs/_docs/MCP-SETUP.md:ro` to `x-dev-api` volumes for live edits. Optional.
- Add a static test (like `test_compose_worker.py`): compose build context/dockerfile, the Dockerfile COPY lines plus `ENV DOCS_SOURCE_DIR`, the `.dockerignore` allow-list entries, and the deploy.sh tar list. Also add one local `docker build -f api/Dockerfile .` verification step to the plan (Docker is available locally).

### Q2. Outline and slug rules

**GitHub-compatible slug, verified source:** `github-slugger` `slug()` is `value.toLowerCase().replace(regex, '').replace(/ /g, '-')` [CITED: raw.githubusercontent.com/Flet/github-slugger/master/index.js]. The removal set holds the Unicode categories `Other_Number, Close_Punctuation, Final_Punctuation, Initial_Punctuation, Open_Punctuation, Other_Punctuation, Dash_Punctuation, Symbol, Control, Private_Use, Format, Unassigned, Separator`, minus the `Alphabetic` property, `' '` and `'-'` [CITED: github-slugger script/generate-regex.js]. It keeps letters (incl. Cyrillic), marks, decimal and letter numbers, `_` (Connector_Punctuation), space and hyphen. Duplicates: an occurrence map; the second `x` becomes `x-1`, then `x-2`, with a loop so a literal `x-1` heading cannot collide [CITED: index.js `BananaSlug.slug`].

**Port (both sides, verified identical):**
- Python: lowercase with `str.lower()`. Drop every char whose `unicodedata.category(c)` is in `{"No","Pd","Ps","Pe","Pi","Pf","Po","Sm","Sc","Sk","So","Cc","Cf","Co","Cn","Zs","Zl","Zp"}` unless it is `" "` or `"-"`. Then turn `" "` into `"-"`.
- TS: `v.toLowerCase().replace(/[\p{No}\p{Pd}\p{Ps}\p{Pe}\p{Pi}\p{Pf}\p{Po}\p{S}\p{Cc}\p{Cf}\p{Co}\p{Cn}\p{Z}]/gu, c => (c === ' ' || c === '-' ? c : '')).replace(/ /g, '-')`.
- **Probe:** both ports ran over all 170 headings of the bundle plus 7 edge cases. The output was **IDENTICAL** (`diff` empty; node 26.13.0 / Unicode 18 vs Python 3.13.18 / Unicode 15.1) [VERIFIED: scratchpad probe].
- **Accepted deviation from GitHub:** Python's stdlib has no `Alphabetic` property, so both ports drop alphabetic Symbols such as `Ⓐ` (GitHub keeps them). None occur in the bundle [VERIFIED: probe output `-circled`]. In-app parity is what matters. GitHub parity holds for every real heading, and ARCHITECTURE.md's own `[Deviations](#deviations)` link resolves [VERIFIED: link probe, `BAD []`].
- **Heading text input** = the inline text in document order: `text` + `code_inline` content. `softbreak` becomes `"\n"` (the slugger then removes it as Cc, like GitHub's textContent). **Exclude** `image` alt and `html_inline`. In TS, the plain text is collected from hast `text` nodes only, recursively. Real examples: `` ### 2. REST mutation → service → `log_event` `` → `2-rest-mutation--service--log_event`; `` ### 3. MCP → `ApiTokenVerifier` → `_actor` → tool → service `` → `3-mcp--apitokenverifier--_actor--tool--service`; `## 1. Получите личный токен` → `1-получите-личный-токен` [VERIFIED: probe].
- **Run the slugger over every heading level (h1–h6)** so the duplicate counters match GitHub. Store only h1–h4 as sections. The bundle has no h5/h6 [VERIFIED: grep count 0].
- markdown-it-py preset: `MarkdownIt("commonmark").enable("table").enable("strikethrough")`. Walk **all** `heading_open` tokens (headings inside blockquotes and lists count, as in mdast). `fence` and `code_block` tokens never yield headings [VERIFIED: backend-and-infra.md has 48 `^#` lines but 37 parsed headings; `# 4. Rotate: keep newest KEEP_DAYS day-dirs` and `# Affini/.husky/pre-commit` are fenced].
- `token.map` gives `[start_line, end_line)` for each heading. Use it to store each section's line span. A section's **own text** runs to the next heading of any level (FTS); its **span** runs to the next heading of level ≤ its own (`get_doc(section=…)`, `get_conventions`).

**Fixture plan (shared):** `ui/src/shared/lib/docAnchor.cases.json`, `[{ "markdown": "## 2.5 Public API: `index.ts` (rule)", "anchors": ["25-public-api-indexts-rule"] }, …]`.
- Each case is **markdown source**, not text, so both sides also test heading-text extraction.
- Seed it with every real heading of the bundle (≈170, from the outlines in this research), plus multi-heading duplicate cases (`## A\n## A\n## A-1`), an inline-code/emphasis/link heading, a heading with an image, a setext heading, a fenced `# not a heading`, Cyrillic with ё, `→`, `/`, `&amp;`, and `Ⓐ`.
- pytest reads it via `Path(__file__).resolve().parents[3] / "ui/src/shared/lib/docAnchor.cases.json"`. vitest imports the JSON. Test files are excluded from `tsc -b` (`ui/tsconfig.app.json` `"exclude": ["src/**/*.test.ts", "src/**/*.test.tsx", "src/test"]`) [VERIFIED].
- The TS test renders each case through `<Markdown headingIds>` and compares the `h1`–`h6` ids.
- A separate Python-only test parses every bundled file, asserts unique anchors, and asserts every rewritten internal link resolves (the probe in this session found 0 broken).

**Real outlines** (computed this session with the port; anchors used by Q7):
- `docs/pattern-library/frontend.md`: `frontend-pattern-library`, `0-tldr`, `1-recommended-stack-and-why`, `2-fsd-structure` (h3 `21-reference-tree` … `25-public-api-indexts-rule`, `26-import-direction-rule`, `27-cross-entity-references-x-rule`, `28-enforcement`), `3-api-layer-rtk-query` (h3 `31-shape`, `32-base-url-helper`, `33-root-api`, `34-entity-endpoints-with-tag-invalidation`, `35-token-storage`, `36-refresh-single-flight-with-three-outcomes`, `37-error-handling`), `4-state-management` (`41-store` … `44-what-goes-where`), `5-routing` (`51-route-constants-ulbi-style`, `52-route-config-with-guard-metadata`, `53-lazy-pages-rule-every-page`, `54-guards`), `6-providers-and-app-composition`, `7-theming-antd-6`, `8-i18n`, `9-forms-antd`, `10-testing`, `11-lint-format-hooks-commits-ci` (`111-scripts-template-packagejson`, `112-prettier-rule-config-committed`, `113-pre-commit`, `114-commits-rule`, `115-branching-rule`, `116-ci-github-actions-one-job-per-pr`), `12-good-first-tasks-for-juniors`, `13-anti-patterns-seen-in-the-projects-do-not-repeat`, `14-things-to-borrow-by-project`.
- `docs/pattern-library/backend-and-infra.md`: `backend-database-architecture-and-infra-pattern-library`, `1-recommended-backend-stack` (`if-the-team-prefers-jsts-nestjs-alternative`), `2-project--directory-layout`, `3-request-lifecycle-essentials-from-royalcrm`, `4-database-patterns` (`41-schema-conventions-team-standard`, `42-least-privilege-db-role-from-kopkocrm`, `43-migrations-workflow-alembic`, `44-seeding`, `45-database-library-reusable-tables-he-already-has`), `5-api-conventions` (`51-auth-pattern`, `52-error-handling-and-response-envelope`, `53-pagination`, `54-openapi--frontend-types-febe-contract`), `6-background-jobs-file-storage-email` (`61-background-jobs`, `62-transactional-outbox-emailsmswebhooks-out`, `63-file-storage`, `64-email`), `7-testing-strategy-lint-type-checks-pre-commit` (`71-testing`, `72-lint-and-types`, `73-pre-commit`), `8-infra-docker-compose-dev--prod` (`81-dev`, `82-prod`, `83-dockerfile`), `9-reverse-proxy-and-tls-caddy`, `10-secrets-deploy-to-a-single-vps-backups-monitoring` (`101-env-and-secrets` … `105-monitoring-and-observability`), `11-architecture-decision-records`, `12-anti-patterns-observed-avoid`.
- `docs/ARCHITECTURE.md`: `architecture-project-tracker`, `components`, `data-model`, `request-flows` (13 h3 flows, e.g. `11-scheduled-jobs`), `deploy-topology`, `rules-every-phase-keeps`, `security-model`, `known-gaps`, `deviations`.
- `_docs/MCP-SETUP.md`: `подключение-трекера-к-ai-ассистенту-mcp`, `1-получите-личный-токен`, `2-выберите-клиент`, `3-проверка`, `ключи-задач`, `циклы`, `github`, `инструменты` (`чтение-можно-автоподтверждать`, `изменения-подтверждайте-вручную`), `предпросмотр-и-подтверждение`, `пятничный-отчёт`, `недоверенный-текст`, `примеры-запросов`, `правила`.
- ADRs: `context`, `options-considered`, `decision`, `consequences`, `follow-ups` (h2 only, **no h1** — the title comes from the front matter).

### Q3. FTS5 for doc sections

**Precedent:** `0002_tickets_and_friends.py:111-172` creates `tickets_fts USING fts5(title, body_md, content='tickets', content_rowid='id', tokenize='porter unicode61')` plus `tickets_ai/ad/au` triggers. `conftest.py:42-71` mirrors the identical DDL with `IF NOT EXISTS`, and `_init_db` runs it after `create_all` (`conftest.py:90-98`). `_truncate` deletes the base tables, then runs `DELETE FROM tickets_fts` (`conftest.py:137-139`). Alembic ignores the FTS tables through `alembic/env.py:54-57` (`return not (type_ == "table" and name and (name.endswith("_fts") or "_fts_" in name))`) [VERIFIED].

**Recommendation: external-content FTS5 with triggers, exactly the tickets pattern.**
```sql
CREATE VIRTUAL TABLE doc_sections_fts USING fts5(heading, text, content='doc_sections', content_rowid='id', tokenize='porter unicode61');
-- doc_sections_ai / _ad / _au mirroring tickets_ai/_ad/_au with (heading, text)
```
- The name **must end in `_fts`**, so alembic `check` ignores it and its shadow tables.
- Add the DDL to `conftest._FTS_DDL`. Add `doc_comments`, `doc_sections`, `doc_page_versions` and `doc_pages` to `_truncate` before `users`, plus `DELETE FROM doc_sections_fts`.
- Add `doc_sections` to `core/migration_guard.py` `FTS_TABLES = frozenset({"tickets", "comments"})` (line 18), so batch mode can never drop its triggers.
- Why not contentless or explicit maintenance: sections are rebuilt with DELETE plus INSERT on every save/sync, which triggers handle with zero service code. An external-content `snippet()` reads from `doc_sections` [VERIFIED: probe returned snippets via the content table].

**Query:** reuse `search_service.fts_escape` (`search_service.py:78-83`, quotes each token). Then:
```sql
SELECT s.page_id, s.anchor, s.heading, p.path, p.title,
       snippet(doc_sections_fts, -1, char(2), char(3), '…', 12) AS snippet,
       bm25(doc_sections_fts, 5.0, 1.0) AS rank
FROM doc_sections_fts JOIN doc_sections s ON s.id = doc_sections_fts.rowid
JOIN doc_pages p ON p.id = s.page_id
WHERE doc_sections_fts MATCH :q AND p.archived_at IS NULL
ORDER BY rank LIMIT :limit
```
- Use column `-1` (best column). With column `1`, a heading-only match returned an unmarked snippet [VERIFIED: probe].
- Ticket search uses `'<b>'` markers (`search_service.py:31`). Docs use `char(2)/char(3)` per UI-SPEC. Strip C0 control characters from section text when building it, so a body can never contain the delimiters.

**Cyrillic probe** (`porter unicode61`, also with `remove_diacritics 2`): `"отчёт"` matches `отчёт` only. `"отчет"` → 0 hits. `"елка"` vs `Ёлка` → 0 hits. `"отчёта"` matches only that form. `"отч"*` matches `отчёта`. `"refresh"` matches `refreshing` (porter works for English) [VERIFIED: probe]. **Recommendation:** for docs, add a prefix `*` to every quoted token of 3+ characters (`"отчёт"*`). It costs nothing and covers Russian inflection. ё/е folding stays a known gap (document it). Tickets keep their current behaviour.

### Q4. Append-only versions

Precedent `0011_reports_and_mentions.py:74-83`:
```
"CREATE TRIGGER weekly_report_submissions_no_update BEFORE UPDATE ON weekly_report_submissions BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;"
"CREATE TRIGGER weekly_report_submissions_no_delete BEFORE DELETE ON weekly_report_submissions BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;"
```
Mirror: `conftest.py:75-87` defines `_APPEND_ONLY_TRIGGERS` and `_APPEND_ONLY_DDL`. `_truncate` **drops them before its DELETEs and re-creates them after** (`conftest.py:111-112`, `135-136`) [VERIFIED].
- Do the same for `doc_page_versions_no_update` / `doc_page_versions_no_delete`: extend both tuples and drop downgrade triggers first.
- FKs without `ON DELETE` (the 0011 rationale): a cascade would collide with the DELETE trigger, and pages are never hard-deleted anyway.
- Add migration tests in `test_migrations.py` style (`test_0013_upgrade_…_keeps_rows_and_triggers`, `test_0013_downgrade_drops_only_the_docs_schema`, and a test that UPDATE/DELETE on `doc_page_versions` raise).

### Q5. Worker `docs_sync` job

**Registry** (`scheduler.py:194-215`): `JOBS: dict[str, Job]` with `"friday_drafts"`, `"prune"`, `"github_reconcile"`, `"github_delivery_sweep"`. `Job(name, kind: Literal["db","network"], run, periods, enabled=_always, needs=None)` (`scheduler.py:83-97`).
- A DB job claims and runs in **one transaction** (`_run_db_job`, `scheduler.py:294-320`): `_claim` inserts `status="done"`, `attempts=1` with `ON CONFLICT(job, period_key) DO NOTHING`. A failure rolls back and records `failed`, retried after `RETRY_AFTER` up to `MAX_ATTEMPTS = 3`.
- `period_key` is `String(64)` (`models/scheduled_run.py:32`) [VERIFIED].

**Add:** `"docs_sync": Job(name="docs_sync", kind="db", run=_run_docs_sync, periods=_docs_bundle_key)`. Append it **last**, because `test_github_status.py:256` asserts `list(jobs) == ["friday_drafts", "prune", "github_reconcile", "github_delivery_sweep"]` and must be extended.
- `_docs_bundle_key` returns `[sha256(sorted(relpath + "\0" + bytes))[:12]]`. Memoize per process on a `(relpath, size, mtime_ns)` signature, so the 5 s tick does not rehash ~290 KB. The probe hashed and parsed all 22 files in 43 ms [VERIFIED].
- `run` calls `docs_service.sync_repo_docs(db, bundle, source_ref=period_key)`, which flushes only.
- `GET /system/jobs` lists jobs via `scheduler.JOBS.values()` (`api/v1/github.py:145`). The UI `JOB_COPY` (`ui/src/widgets/GitHubStatus/jobCopy.ts:6-18`) renders only listed jobs, so `docs_sync` stays hidden unless a row is added (optional: `{ job: 'docs_sync', name: 'Docs sync', schedule: 'once per release' }`).
- **CLI `docs-sync`**: always syncs (no claim), as `SYSTEM`, commits, and prints created/updated/unchanged/archived counts. This is also the recovery path for Pitfall 6.
- **Tests:** follow `test_worker_scheduler.py`, i.e. `scheduler.run_due(SessionLocal, now=…, stop=asyncio.Event())`, then filter outcomes by job name. Its `_run` helper already filters `o.job == "friday_drafts"` (lines 33-37), so existing scheduler tests tolerate a new job. Assert: the first run syncs and writes `done`, a second run is a no-op, a changed bundle (`tmp_path` `DOCS_SOURCE_DIR`) gives a new period and new versions, an unchanged file gives no new version, a removed ADR file is archived, team pages are untouched, and a missing fixed file makes the job **fail, not archive** (Pitfall 5).

### Q6. MCP

- **Registration:** `@mcp.tool()` (or `@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))`, as in `tools/team.py`), then `@mcp_adapter`, then an `async def` whose docstring is the tool description. A new module `api/src/mcp_server/tools/docs.py` is imported in `tools/__init__.py:5` (`from . import cycles, github, reports, team, tickets, users`) and re-exported in `mcp_server/__init__.py:13-71` [VERIFIED].
- Every tool opens `async with SessionLocal() as db:`, then `await _actor(db)` first.
- `mcp_adapter` maps `AppError` → `ToolError(f"{e.detail} (code: {e.code})")` (`server.py:52-64`) [VERIFIED].
- **`untrusted(text)`** returns `f"{UNTRUSTED_OPEN}{_neutralise(text or '')}{UNTRUSTED_CLOSE}"` (`serializers.py:112-114`). Wrap: doc body, section text, comment bodies, search snippets, change notes. Titles and headings in list rows stay plain, by the existing convention ("Titles in list rows … come without markers", `server.py` instructions). Add the docs tools to that instructions sentence and add a docs paragraph.
- **Typing:** `TicketRefInput = Annotated[Any, WithJsonSchema({"anyOf": [{"type": "string"}, {"type": "integer"}]})]` (`schemas/ticket.py:15-17`) exists so that `true`/`3.0` reach the strict parser. For docs, `path: str` and `section: str | None` are fine: pydantic v2 does not coerce numbers to `str` [ASSUMED]. The service validates `^[a-z0-9-]+(/[a-z0-9-]+){0,3}$` → 422 `invalid_doc_path`. `revision: int | None` and `confirm: bool` follow `submit_weekly_report` (`tools/reports.py:113-114`). `scope: Literal["tickets", "docs", "all"] = "all"`.
- **Lock:** `test_mcp.py:312-319` asserts `names == ALL_TOOLS`, `len(names) == 25` and `18 <= len(names) <= 25`. Change it to add `DOC_TOOLS = {"list_docs", "get_doc", "get_conventions", "save_doc"}`, `len == 29` and `len <= 30`, with a docstring citing ADR 0019.
- **Setup doc test:** `test_mcp_setup_doc.py:20-35` `AUTO_APPROVE_OK` gains `list_docs`, `get_doc` and `get_conventions` (never `save_doc`). `test_guide_lists_every_tool` requires each name backticked in `_docs/MCP-SETUP.md` [VERIFIED].
- **Forced-change matrix** (`test_forced_change.py:117-140`) is generic: it fills required args by JSON type (`"string": "x"`), so the new tools are covered automatically, provided `_actor` is first [VERIFIED].
- **Authz matrix** (`test_authz_matrix.py:21-61`) is a hand-written list. Add `("save_doc", {"path": "product/x", "title": "X", "body_md": "y", "confirm": False})` to `LEAD_ONLY_MCP` (a preview: the lead case succeeds and writes nothing), and REST lead-only routes to `LEAD_ONLY_REST` / `LEAD_ONLY_REST_BY_ID` (missing id → lead 404, member 403) [VERIFIED].
- **`search` today** (`tools/tickets.py:299-324`): returns `[_ticket_brief(...)]` from `search_service.search_ticket_ids`. Extending it: ticket rows gain `kind: "ticket"` and are otherwise unchanged. Doc rows are `{kind: "doc", path, page_title, anchor, heading, url, snippet: untrusted(...)}`. With `scope="all"`: ticket rows first (current order), then doc rows. bm25 ranks from two FTS tables are not comparable, so don't interleave. Total `limit` split: tickets up to `limit`, docs up to `max(5, limit//2)` [ASSUMED: planner's call].
- **Tests that must be amended:** `test_mcp.py:376-379` asserts every `search` row has `row["key"].startswith("UL-")`. Restrict that check to `kind == "ticket"` rows (doc tables are empty there unless synced). `test_mcp_untrusted.py:188-193` checks that ticket rows keep plain titles; it is unaffected.
- **`save_doc` preview diff:** use `difflib.unified_diff` and count `+`/`-` lines → `"+12 −3 lines"` plus the changed field names.

### Q7. `get_conventions` topic map (anchors computed with the port, Q2)

Paths per D-03. F = `conventions/frontend`, B = `conventions/backend-and-infra`. Each entry returns the section **span** (heading up to the next heading of equal or higher level, so `#2-fsd-structure` includes 2.1–2.8).

| Topic | Aliases | Sections (path#anchor, in order) |
|---|---|---|
| `fsd` | `feature-sliced`, `structure`, `layers` | F#2-fsd-structure |
| `api-layer` | `rtk-query`, `rtk`, `api`, `codegen` | F#3-api-layer-rtk-query, B#54-openapi--frontend-types-febe-contract |
| `migrations` | `alembic`, `migration` | B#43-migrations-workflow-alembic, B#41-schema-conventions-team-standard |
| `testing` | `tests`, `test` | F#10-testing, B#71-testing |
| `errors` | `error-handling` | B#52-error-handling-and-response-envelope, F#37-error-handling |
| `auth` | `authentication`, `tokens` | B#51-auth-pattern, F#35-token-storage, F#36-refresh-single-flight-with-three-outcomes, F#54-guards |
| `background-jobs` | `jobs`, `worker`, `outbox` | B#61-background-jobs, B#62-transactional-outbox-emailsmswebhooks-out |
| `forms` | — | F#9-forms-antd |
| `routing` | `router`, `routes` | F#5-routing |
| `state` | `redux`, `store` | F#4-state-management |
| `theming` | `theme`, `antd` | F#7-theming-antd-6 |
| `deploy` | `infra`, `docker`, `caddy` | B#8-infra-docker-compose-dev--prod, B#9-reverse-proxy-and-tls-caddy, B#10-secrets-deploy-to-a-single-vps-backups-monitoring |
| `adr` | `adrs`, `decisions` | B#11-architecture-decision-records |
| `lint` (optional) | `format`, `pre-commit` | F#11-lint-format-hooks-commits-ci, B#72-lint-and-types |
| `git` (optional) | `commits`, `branching` | F#114-commits-rule, F#115-branching-rule |
| `backend-layout` (optional) | `project-layout` | B#2-project--directory-layout |
| `anti-patterns` (optional) | — | F#13-anti-patterns-seen-in-the-projects-do-not-repeat, B#12-anti-patterns-observed-avoid |

- Every anchor above was produced by the verified port from the current files [VERIFIED: probe outlines].
- **Do not** add tracker ADRs (`tracker/adr/…`) to topics. They record the *tracker's* deviations (e.g. ADR 0001 layer-first layout, ADR 0005 create_all), and an AI coding the product would follow the wrong rule.
- `_docs/MIGRATIONS.md` is not bundled (D-01's list), so it is not referenced.
- Matching: `topic.strip().lower()` → alias map → topic.
- The required test syncs the repo docs (`DOCS_SOURCE_DIR` = repo root) and asserts that every `(path, anchor)` in `CONVENTION_TOPICS` exists in `doc_sections`.

### Q8. Relative link rewriting

**Every markdown link in the bundle (5 total)** [VERIFIED: markdown-it link_open probe]:
| File:line | href | Resolves to | Mapping |
|---|---|---|---|
| docs/ARCHITECTURE.md:3 | `#deviations` | own anchor | keep |
| docs/ARCHITECTURE.md:263 | `adr/README.md` | docs/adr/README.md (not a page, D-01) | `/docs` (the tree replaces the index) |
| docs/adr/0006-…:9 and :29 | `0016-worker-container-and-migrate-one-shot.md` | bundled ADR | `/docs/tracker/adr/0016-worker-container-and-migrate-one-shot` |
| docs/pattern-library/backend-and-infra.md:5 | `../research_notes/backend_stack_inventory.md` | `docs/research_notes/…`, **missing** (the file lives outside the repo) | GitHub blob URL (will 404), or fix the doc link in this phase. Flag for the planner |

No `../../CLAUDE.md`, no `./frontend.md#…` and no absolute `http(s)` markdown links exist today. Bare URLs such as `https://ulbi.soadap.com` are plain text and get GFM-autolinked in the UI.

**Rules (pure `rewrite_links(source_relpath, body_md)`):**
1. `http(s):`, `mailto:` or `#…` → unchanged.
2. Otherwise, `normpath(join(dirname(source_relpath), path))`:
   - in the bundle map (`docs/pattern-library/frontend.md` → `conventions/frontend`, `docs/pattern-library/backend-and-infra.md` → `conventions/backend-and-infra`, `docs/ARCHITECTURE.md` → `tracker/architecture`, `docs/adr/NNNN-slug.md` → `tracker/adr/NNNN-slug`, `_docs/MCP-SETUP.md` → `guides/mcp-setup`) → `/docs/<path>` plus the original `#fragment` (anchors are identical, same slugger);
   - `docs/adr/README.md` → `/docs`;
   - inside the repo but not bundled → `https://github.com/ulbi-project-group-12/project-tracker/blob/main/<relpath>` (+ fragment);
   - escaping the repo root (starts with `..`) → leave the text, drop the link.
3. Collect the hrefs from markdown-it `link_open` tokens, then replace only the exact `](href)` / `](href "title")` occurrences of those hrefs. This never touches code. Also handle reference definitions `[x]: href` (none exist today).
4. Apply it **at read time** for `source='repo'` (REST `GET` and MCP `get_doc`), not to the stored version (Pitfall 7). For MCP, turn `/docs/…` into absolute `settings.PUBLIC_UI_URL + "/docs/…"`.

### Q9. `doc_links` and spec progress `docs`

- `GET /tickets/{ticket_ref}` (`api/v1/tickets.py:208-218`) returns `ticket_response(db, ticket)`. That is `(await tickets_to_responses(db, [t]))[0]` (`api/v1/ticket_responses.py:56-57`), the **same mapper the list routes use**. `TicketResponse` (`schemas/ticket.py:174-198`) is shared by list rows.
  - Recommendation: add `doc_links: list[DocLink] = []` to `TicketResponse`, and fill it **only in `ticket_response()`** (single ticket: GET, PATCH, take) via `docs_service.resolve_doc_links(db, ticket)`. List rows keep `[]`.
  - `TicketResponse` is in the generated types (cycles' `takeTicket` returns it), so expect contract drift → codegen. Also add it to the hand-written `ui/src/entities/Ticket/model/types.ts` `Ticket`.
- MCP `get_ticket` (`tools/tickets.py:262-296`): add `out["doc_links"]` from the same service function.
- **Extraction:** scan the description, then comments (oldest first), with a regex anchored on a boundary: `(?:(?<=[\s(<\[])|^)(?:<PUBLIC_UI_URL>)?/docs/([a-z0-9-]+(?:/[a-z0-9-]+){0,3})(?:#([^\s)>\]"'`]+))?`. Use `settings.PUBLIC_UI_URL` (`config.py:77`, default `http://localhost:5173`; prod `https://ulbi.soadap.com`), never a hardcoded host. `urllib.parse.unquote` the anchor (the UI copies percent-encoded Cyrillic anchors). Dedupe by `(path, anchor)`, keep the first 20.
  - `exists`: the page exists (archived still counts; its URL works) and, if an anchor is given, the anchor exists in `doc_sections`.
  - Run 2 queries max: pages by path IN, sections by page_id IN.
- **Linked from (ships):** `SELECT … FROM tickets WHERE body_md LIKE :pat` plus the same over comments joined to tickets, with `:pat = '%/docs/<path>%'`. The path alphabet `[a-z0-9-/]` has no LIKE metacharacters. Confirm every candidate with the regex (so `/docs/product/login` does not match `/docs/product/login-flow`), newest first, limit 20. A full scan at team scale is cheap.
- **Spec progress:** `team_query_service.spec_progress` (`services/team_query_service.py:298-323`) groups `json_each(Ticket.labels)` with `substr(value,1,5) == "spec:"` into `SpecRow(label, closed, total)` (`:133-140`), sorted `(r.open == 0, -r.open, r.label)`.
  - Extend it: query non-archived `doc_pages` with `json_each(spec_labels)`, group by label (`docs` ordered plain pages first, then ADRs by path), union the labels, and give doc-only labels `SpecRow(label, 0, 0)`. Rows gain `docs: list[SpecDoc]` (dataclass + `SpecProgressRow.docs` in `schemas/team.py:104-113`, mapped in `spec_progress_response`, `:243-246`).
  - 0/0 rows sort among "open == 0" (the server decides, per UI-SPEC). REST (`api/v1/team.py:42-51`) and MCP (`tools/team.py` `spec_progress`) both go through `spec_progress_response` → no adapter changes beyond the schema.

### Q10. Route matrices and contract

- `test_forced_change.py` builds `GATED_ROUTES` from `app.routes` via `iter_route_contexts` (`:36-50`). Only `ALLOWED_FOR_PENDING` (`:24-33`) escapes, so new docs routes are gated automatically if they use `get_current_user`. `_concrete` replaces `{…}` with `1` [VERIFIED].
- `test_authz_matrix.py` is hand-maintained (`LEAD_ONLY_REST`, `LEAD_ONLY_REST_BY_ID`, `LEAD_ONLY_MCP`) [VERIFIED]. Add every lead-only docs write.
- Operation ids = handler names (`main.py:106` `generate_unique_id_function=lambda route: route.name`) [VERIFIED], so handler names become hook names. Use distinct names: `list_doc_tree`, `get_doc_page`, `search_docs`, `create_doc_page`, `save_doc_page`, `list_doc_versions`, `get_doc_version`, `archive_doc_page`, `unarchive_doc_page`, `list_doc_comments`, `add_doc_comment`, `edit_doc_comment`, `delete_doc_comment`.
- Codegen: `ui/openapi-config.mjs:24-27` filter `['auth', 'users', 'cycles', 'reports', 'team', 'github']` → add `'docs'`. `rtkApi.ts:141-161` `tagTypes` → add `'docs'` (generated tag) plus `'Doc'`, `'DocTree'`, `'DocHistory'`, `'DocComments'` (provided via `trackerApi.enhanceEndpoints` in `entities/Doc/api/cacheTags.ts`, the pattern of `entities/GitHub/api/cacheTags.ts:28-77`) [VERIFIED].
- The generated client interpolates path params raw (`trackerApi.ts:235` `` url: `/tickets/${queryArg.ticketRef}/development` ``), so a `{path:path}` param `product/login` reaches the server unencoded and intact [VERIFIED].
- **Route shape (Pitfall 4):** put verb segments **before** the path, and use int ids for sub-resources:

| Method + path | Handler | Who |
|---|---|---|
| GET `/docs` | `list_doc_tree` | all |
| GET `/docs/search?q=&limit=` | `search_docs` | all |
| GET `/docs/pages/{path:path}` (`?version=n` optional) | `get_doc_page` | all (version view: lead in UI; server may allow all) |
| POST `/docs/pages` | `create_doc_page` | lead (409 `doc_path_taken`) |
| PUT `/docs/pages/{page_id:int}` | `save_doc_page` (`revision` required) | lead |
| GET `/docs/pages/{page_id:int}/versions` and `/versions/{version}` | `list_doc_versions`, `get_doc_version` | lead (D-16) or all, planner's call |
| POST `/docs/pages/{page_id:int}/archive` and `/unarchive` | `archive_doc_page`, `unarchive_doc_page` | lead |
| GET/POST `/docs/pages/{page_id:int}/comments` | `list_doc_comments`, `add_doc_comment` | all |
| PATCH/DELETE `/docs/comments/{comment_id}` | `edit_doc_comment`, `delete_doc_comment` | author; lead delete |

  `{page_id:int}` routes must be declared **before** `GET /docs/pages/{path:path}`, or the greedy path converter swallows `5/versions`. Alternatively give sub-resources their own prefix, e.g. `/docs/page-ids/{page_id}/…`. Register the router in `api/v1/__init__.py` (`router.include_router(docs.router, prefix="/docs", tags=["docs"])`).

### Q11. UI internals

- **`shared/ui/Markdown/Markdown.tsx`:** `remarkPlugins={[remarkGfm]}`, `rehypePlugins={[rehypeSanitize]}`, **no rehype-raw** (`:1-3, 21-24`). `a` always gets `target="_blank" rel="noreferrer"` (`:28-30`). `p`/`li` run `autolinkTickets` with `TICKET_RE = /(?<![\w#-])(?:UL-|#)([0-9]+)(?!\w)/gi` (`:56`). The empty state uses raw `#999` (`:17`) [VERIFIED]. rehype-raw is in package.json but imported nowhere (grep) [VERIFIED].
  - hast-util-sanitize's default schema has `clobber: ['ariaDescribedBy', 'ariaLabelledBy', 'id', 'name']`, `clobberPrefix: 'user-content-'` (`schema.js:139-140`) [VERIFIED], so ids must be added **after** sanitize.
  - **Recommendation:** a tiny local rehype plugin `rehypeHeadingIds` placed **after** `rehypeSanitize` in `rehypePlugins` when `headingIds` is on. It walks the hast tree in order, assigns `properties.id` from a fresh `createSlugger()` per run, and sets ids on h1–h6. The h1–h4 overrides then read `props.id` for the Copy-link slot. This is **not** done inside the component overrides (Pitfall 9: StrictMode).
- **`features/MarkdownEditor/MarkdownEditor.tsx`:** props `value, onChange, ticketId?, commentId?, rows?, placeholder?, mentions?, describedBy?` (`:16-27`). Uploads warn when neither id is set (`:108-114`), and the "Attach file" row is disabled without an id (`:191`) [VERIFIED]. Add `attachments?: boolean` (default `true`) that hides the row and ignores pasted files.
- **Router:** `shared/const/router.ts:3-23` `RoutePaths` (no docs yet). `AppRouter.tsx` imports **every page eagerly**, so there is no `React.lazy`/`Suspense` anywhere (grep) [VERIFIED]. DocsPage is the first lazy page: `const DocsPage = lazy(() => import('@/pages/DocsPage').then(m => ({ default: m.DocsPage })))` inside `<Suspense fallback={<Skeleton …/>}>`. Add `<Route path="/docs/*">` (and `/docs`) inside the AuthGuard/AppShell group.
- **Sidebar:** items at `widgets/Sidebar/Sidebar.tsx:80-96`. Prefix match `pathname.startsWith(k)` (`:99-105`) lights Docs on `/docs/…`. Insert `{ key: getRouteDocs(), icon: <ReadOutlined />, label: 'Docs' }` after Archive (`:88`). Update `Sidebar.test.tsx:137-153` (the full lead list) and `:202-206` [VERIFIED].
- **TicketPage:** sidebar column `<Col xs={24} lg={7}>` (`pages/TicketPage/TicketPage.tsx:105`), then `TicketSidebar` (`:107`), then `<Card size="small" title="Activity">` (`:120`). Insert `widgets/TicketDocLinks` between them [VERIFIED].
- **SpecProgressPanel:** `SpecRow` (`widgets/TeamView/SpecProgressPanel.tsx:11-43`) ends with the count `Text` (`:38-40`); add the trailing link there. The empty copy is at `:77` [VERIFIED].
- **Comment cache:** `entities/Comment/api/commentApi.ts:22-25` add-comment invalidates `{type:'Ticket', id: ticketId}`, but edit/delete (`:32-45`) do not. Add `{ type: 'Ticket', id: ticketId }` to both, or `doc_links` goes stale after editing a comment that holds a doc link [VERIFIED].
- **AntD Anchor:** resolves targets with `document.getElementById(sharpLinkMatch[1])` using the raw text after `#` (`antd/es/anchor/Anchor.js:34, 119-123, 164-168`) [VERIFIED]. Outline `href`s must be `#${anchor}` **unencoded**. The deep-link effect must `decodeURIComponent(location.hash.slice(1))` (try/catch `URIError`) before `getElementById`.

## Architecture Patterns

### System Architecture Diagram

```
 repo (docs/, _docs/MCP-SETUP.md)
   │ deploy.sh tar (api ui deploy docs _docs/MCP-SETUP.md .dockerignore)
   ▼
 docker build (context = repo root) ──► image ulbi-tracker-api:REL  (/app/repo-docs, ENV DOCS_SOURCE_DIR)
   │                                         │ same image
   ▼                                         ▼
 api container (REST + MCP)            worker container: tick → run_due → JOBS["docs_sync"]
   │                                         │ period = sha256(bundle)[:12]  (claim in scheduled_runs)
   │                                         ▼
   │                                docs_service.sync_repo_docs ──► doc_outline (pure): strip front matter →
   │                                         │                     markdown-it outline → slug → sections
   ▼                                         ▼
 Browser /docs/* ──GET /api/v1/docs/...──► docs_service (authz: require_lead on writes)
 AI client ──MCP list_docs/get_doc/       │   ├─ doc_pages / doc_page_versions (append-only triggers)
   get_conventions/save_doc/search ─────► │   ├─ doc_sections ──triggers──► doc_sections_fts (FTS5)
                                          │   └─ doc_comments
 Ticket page ──GET /tickets/{ref}──► ticket_response → docs_service.resolve_doc_links (regex + 2 queries)
 Team page ──GET /specs/progress──► team_query_service.spec_progress (+ docs per spec label)
 Read path for repo pages: stored raw body → rewrite_links (read time) → body_md + sections → UI Markdown
   (rehypeSanitize → rehypeHeadingIds(docAnchor) → overrides: Copy link, in-app Link for /docs/…)
```

### Recommended Project Structure
```
api/src/core/doc_outline.py            # pure: strip_front_matter, parse_front_matter, outline(), slug(), Slugger, rewrite_links(), bundle_files()
api/src/models/doc.py                  # DocPage, DocPageVersion, DocSection, DocComment
api/src/schemas/doc.py                 # request/response models, DocLink, SpecDoc
api/src/services/docs_service.py       # sync_repo_docs, tree, get_page, save/create (preview), versions, archive, comments, search, resolve_doc_links, linked_from, CONVENTION_TOPICS, get_conventions
api/src/api/v1/docs.py                 # REST adapter
api/src/mcp_server/tools/docs.py       # list_docs, get_doc, get_conventions, save_doc (+ search scope in tools/tickets.py)
api/alembic/versions/0013_docs.py
ui/src/shared/lib/docAnchor.ts (+ .test.ts, docAnchor.cases.json)
ui/src/entities/Doc/  widgets/DocsTree/  widgets/DocView/  widgets/TicketDocLinks/
ui/src/features/EditDoc/  features/DocHistory/  features/DocComments/  pages/DocsPage/
docs/adr/0019-mcp-tool-budget-30.md
```

### Pattern 1: Optimistic revision (copy `report_service`)
`report_service._check_revision` raises `ConflictError("stale_draft", "This draft changed somewhere else. …")` when `revision != report.revision` (`services/report_service.py:518-522`) [VERIFIED].
- Docs: `ConflictError("stale_doc", "Someone else saved this page. Reload to see their version.", extra={"revision": page.revision})`. ADR 0015: `extra` fields are merged into the REST body (`core/errors.py:36-58`).
- Order: `require_lead` → existence (404) → `doc_read_only` (409) → revision (409) → validation (422) → no-change check (no new version).
- `revision` bumps on every page write (save, archive, unarchive). `current_version` bumps only on a content change.

### Pattern 2: Repo sync (idempotent, derived sections)
1. Load the bundle from `DOCS_SOURCE_DIR` (fixed manifest; ADRs by glob `docs/adr/[0-9][0-9][0-9][0-9]-*.md`, excluding README).
2. For each file: strip and parse front matter, compute the content hash of the raw file.
3. Upsert the page by fixed path; title from front matter `title` (ADRs) or the first h1.
4. Add a version (`author_id NULL`, `source_ref` = bundle short hash) only when the hash changed.
5. **Always** rebuild sections, so an outline-code change applies without a content change (Pitfall 6).
6. Archive repo pages whose ADR file vanished; never archive a fixed-manifest page (missing → raise).
7. Never touch `source='team'`. The service flushes only.

### Anti-Patterns to Avoid
- **Regex heading scan:** counts fenced `#` lines.
- **`yaml.safe_load` front matter:** `0016` → 14.
- **Rewriting links into the stored version:** freezes the rewrite rules into history and makes hashes drift.
- **Slugger state in React render:** StrictMode double render.
- **Interleaving ticket and doc bm25 ranks:** different corpora.
- **Tracker ADRs in `get_conventions`:** wrong rules for product code.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Markdown heading detection | line regex | markdown-it-py tokens (`heading_open`, `.map`) | fences, setext, indented code, lists/blockquotes |
| Full-text search, snippets, ranking | LIKE scans | FTS5 `MATCH`, `snippet()`, `bm25()` | existing engine and sanitiser |
| Append-only enforcement | service-only checks | `BEFORE UPDATE/DELETE` triggers | the DB refuses rewrites, like 0011 |
| Once-per-release scheduling | lifespan task / ad-hoc flag | `JOBS` + `scheduled_runs` claim | single worker invariant, retries |
| Diff summary | custom line diff | `difflib.unified_diff` | stdlib |
| HTML sanitising | custom filter | existing rehype-sanitize | XSS |
| Prompt-injection wrapping | ad-hoc markers | `serializers.untrusted()` | NFKC lookalikes, linear time |
| FTS query escaping | new escaper | `search_service.fts_escape` (+ prefix `*`) | D-10 |

## Runtime State Inventory

Not a rename/refactor phase. New tables only (migration 0013), plus one new `scheduled_runs` job key `docs_sync` (rows appear after the first worker tick on the new release). Nothing existing is renamed. Explicitly:
- **Stored data:** none to migrate (verified: no existing docs tables in 0001..0012).
- **Live service config:** none.
- **OS-registered state:** none (cron/backup unchanged).
- **Secrets/env vars:** new non-secret `DOCS_SOURCE_DIR`, set by the Dockerfile `ENV`. The box env file needs no change.
- **Build artifacts:** the image now contains `/app/repo-docs`. The tarball shape changes (adds `docs/`, `_docs/MCP-SETUP.md`, `.dockerignore`).

## Common Pitfalls

### Pitfall 1: The docs never reach the box
**What goes wrong:** the image builds without docs, the sync finds nothing, and the Docs section is empty in production.
**Why:** `deploy.sh:77` ships only `api ui deploy`, and CI never builds the image.
**Avoid:** the tar list change, the root context and a static test (Q1). Also run a local `docker build` in the plan.
**Warning signs:** `docs-sync` in the container logs "0 files"; `/docs` landing shows "No docs yet".

### Pitfall 2: ADR front matter becomes a heading / octal ids
**What goes wrong:** markdown-it (and remark in the UI) parses the `---` closing line after `deciders: …` as a **setext h2**, so ADR pages get a junk first section. `yaml.safe_load('id: 0016')` → `14` [VERIFIED: probe `{'id': 14, 'x': '0018', 'date': datetime.date(2026, 11, 8), …}`].
**Avoid:** strip `\A---\n(.*?)\n---\n` before storing and parsing. Parse it with a flat `key: value` splitter (or `yaml.BaseLoader`, all strings). Take the ADR number from the **filename**. Status: `accepted` / `proposed` / `superseded by NNNN` → `superseded` + `superseded_by_path` = the ADR whose filename starts `NNNN-`. `supersedes: NNNN` gives the reverse link. An unknown status makes the sync fail, and a test parses all 18 ADRs.

### Pitfall 3: Russian search misses obvious words
**What goes wrong:** `отчет` finds nothing in a page that says `отчёт`; `отчёт` does not find `отчёта`.
**Avoid:** prefix-match tokens ≥ 3 chars for docs; document the ё/е gap.

### Pitfall 4: The greedy `{path:path}` swallows sub-routes
**What goes wrong:** `GET /docs/{path:path}` declared first matches `/docs/product/login/versions`, and a page whose last segment is `versions` collides with the versions route.
**Avoid:** verb prefixes before the path, int ids for sub-resources, and declare-order discipline (Q10).

### Pitfall 5: A broken bundle archives every repo page
**What goes wrong:** a wrong `DOCS_SOURCE_DIR` (e.g. `/` inside the image without `ENV`) means zero files, and "archive pages whose file disappeared" archives everything.
**Avoid:** the fixed manifest (ARCHITECTURE, two pattern-library files, MCP-SETUP) must exist or the job fails. Only ADRs may disappear, and never more than N at once without failing (planner's call).

### Pitfall 6: Stale derived data after a code-only change
**What goes wrong:** the period key is the content hash. A release that changes only the slugger or rewrite code has the same hash, so `docs_sync` does not run and the sections keep old anchors. A rollback to earlier content (hash A → B → A) also never re-syncs A, because period A is already `done`.
**Avoid:** include an `OUTLINE_VERSION` constant in the hashed input (bump it when outline code changes). Rewrite links at read time. Document the rollback recipe (`docker compose … exec worker python -m src.cli docs-sync`) in deploy/README "Rollback". The CLI always syncs and also rebuilds team-page sections (derived data only).

### Pitfall 7: Link rewriting baked into history
**Avoid:** versions store the raw source (front matter stripped). `rewrite_links` runs on read for repo pages, in REST and MCP.

### Pitfall 8: Existing tests break on new behaviour
These tests change:
- `test_github_status.py:256` (job list);
- `test_mcp.py:312-319` (25-tool lock) and `:376-379` (search rows must have keys);
- `test_compose_worker.py:55` (`build == "../api"`);
- `Sidebar.test.tsx:137-153`, `:202-206` (menu order);
- the SpecProgressPanel empty copy test, if asserted.

`run_due` callers (test_worker_loop, test_worker_scheduler, test_github_reconcile, test_github_sweep, load) now also run `docs_sync` against the repo docs. That costs ~0.1 s each and their outcome filters tolerate it (verified `_run` filters by job). Truncate the new tables in `_truncate`, or doc rows leak between tests.

### Pitfall 9: Duplicate anchors in dev only (StrictMode)
**What goes wrong:** `main.tsx` wraps the app in `<StrictMode>` [VERIFIED]. A slugger mutated inside heading component overrides runs twice per heading in dev, so the first heading becomes `x-1`.
**Avoid:** assign ids in a rehype plugin (a pure tree transform, fresh slugger per run).

### Pitfall 10: Cyrillic deep links
**What goes wrong:** the browser percent-encodes `location.hash`, and `getElementById` needs the decoded id. Copy link encodes on purpose (UI-SPEC).
**Avoid:** decode in the hash effect; unencoded Anchor hrefs; server `unquote` in `resolve_doc_links` and `get_doc(section=)`.

### Pitfall 11: Snippet delimiters in content
**Avoid:** strip C0 controls from section text, and render snippets as React text split on `\u0002`/`\u0003`. MCP replaces the delimiters before wrapping.

### Pitfall 12: The system user and authorship
**Avoid:** comments and versions authored by `is_system` users are never possible: the service refuses `actor.is_system`. Repo versions have `author_id NULL` and render as "Repo". Roster joins filter `User.is_system`.

## Code Examples

### Outline + slugger (pure Python, verified behaviour)
```python
# Source: this session's probe (api/.venv, markdown-it-py 4.2.0); github-slugger rules (CITED)
import re, unicodedata
from markdown_it import MarkdownIt

_REMOVE = {"No","Pd","Ps","Pe","Pi","Pf","Po","Sm","Sc","Sk","So","Cc","Cf","Co","Cn","Zs","Zl","Zp"}
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")

def slug(text: str) -> str:
    low = text.lower()
    return "".join(c for c in low if c in " -" or unicodedata.category(c) not in _REMOVE).replace(" ", "-")

class Slugger:
    def __init__(self) -> None:
        self._seen: dict[str, int] = {}
    def slug(self, text: str) -> str:
        base = result = slug(text)
        while result in self._seen:
            self._seen[base] += 1
            result = f"{base}-{self._seen[base]}"
        self._seen[result] = 0
        return result

def _plain(inline) -> str:
    out = []
    for t in inline.children or []:
        if t.type in ("text", "code_inline"):
            out.append(t.content)
        elif t.type in ("softbreak", "hardbreak"):
            out.append("\n")          # removed by slug() as Cc, like GitHub's textContent
    return "".join(out)               # image alt and html_inline are excluded

def outline(body_md: str) -> list[dict]:
    tokens, s, out = _MD.parse(body_md), Slugger(), []
    for i, t in enumerate(tokens):
        if t.type == "heading_open":
            level, text = int(t.tag[1]), _plain(tokens[i + 1])
            anchor = s.slug(text)        # every level, for GitHub-equal duplicate counters
            if level <= 4:
                out.append({"anchor": anchor, "heading": text, "level": level, "line": t.map[0]})
    return out
```

### TS slugger (verified identical on 170 real headings)
```ts
// Source: this session's node 26 probe; github-slugger rules (CITED)
const REMOVE = /[\p{No}\p{Pd}\p{Ps}\p{Pe}\p{Pi}\p{Pf}\p{Po}\p{S}\p{Cc}\p{Cf}\p{Co}\p{Cn}\p{Z}]/gu
export const slugify = (v: string) =>
  v.toLowerCase().replace(REMOVE, (c) => (c === ' ' || c === '-' ? c : '')).replace(/ /g, '-')
export const createSlugger = () => {
  const seen = new Map<string, number>()
  return (text: string) => {
    const base = slugify(text)
    let result = base
    while (seen.has(result)) {
      const n = (seen.get(base) ?? 0) + 1
      seen.set(base, n)
      result = `${base}-${n}`
    }
    seen.set(result, 0)
    return result
  }
}
```

### Worker job entry
```python
# Source: api/src/worker/scheduler.py:83-97, 194-215 (VERIFIED)
"docs_sync": Job(name="docs_sync", kind="db", run=_run_docs_sync, periods=_docs_bundle_key),
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| ADR index README as the entry point | Docs tree in the app (README excluded from the bundle) | Phase 5 | `adr/README.md` links map to `/docs` |
| MCP cap 25 (D-24) | cap 30 (ADR 0019) | Phase 5 | `test_mcp.py` lock 29, `<= 30` |
| All pages eager in AppRouter | First lazy page (DocsPage) | Phase 5 | needs `Suspense`; pattern library §5.3 "Lazy pages (rule: every page)" |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Compose `additional_contexts` needs Compose ≥ 2.17 + BuildKit; the droplet's version is unknown | Standard Stack / Q1 | Only matters if the planner picks additional_contexts instead of the root context |
| A2 | pydantic v2 lax mode does not coerce int → `str` for MCP `path`/`section` args | Q6 | `path=3` would reach the service as "3" → still 422 by the path regex (low risk) |
| A3 | `search` scope=all split (tickets first, docs `max(5, limit//2)`) | Q6 | UX only |
| A4 | Prefix matching for doc search is acceptable under D-10's "same query sanitising" | Q3 | If rejected, Russian docs search is exact-form only |
| A5 | Fixing or GitHub-linking the dead `../research_notes/…` link in backend-and-infra.md is in scope | Q8 | A 404 link in one doc |
| A6 | Version list/view routes may be readable by members on the server (the UI hides them) | Q10 | Planner/authz choice; D-16 says History is a lead-only control |

## Open Questions (RESOLVED)

All three are resolved in the 05-CONTEXT.md gate decisions log (2026-11-08, after RESEARCH): Q1 → A6, Q3 → the size cap, Q2 → recommendation adopted and planned in 05-12 (`get_doc` returns archived pages with `archived: true`; `list_docs` and search exclude them).

1. **Versions readable by members over REST/MCP?**
   - What we know: D-16 puts History among the lead-only UI controls; DOCS-02 says "viewable history".
   - Recommendation: the server allows all authenticated users to read versions (read-only, no secrets); the UI shows History to leads only. Add a matrix entry either way.
2. **`get_doc` for archived pages over MCP?**
   - Recommendation: return them with `archived: true` (their URL works in the UI); exclude them from `list_docs` and search.
3. **Body size cap for team pages.**
   - What we know: ARCHITECTURE.md is 70 KB.
   - Recommendation: 200 000 characters → 422 `doc_too_long` (UI-SPEC already has the copy); repo pages exempt.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Docker / buildx / Compose (local) | local image build check | ✓ | 29.9.2 / 0.38.1 / v5.6.1 | — |
| Docker Compose on the droplet | deploy build | unverified | — | the root-context mechanism needs no special version |
| uv | lock update | ✓ | 0.13.5 | — |
| Python (api/.venv) | tests | ✓ | 3.13.18 locally; CI and image 3.12 | — |
| Node / npm | UI tests/build | ✓ | 26.13.0 / 11.20.0 locally; CI node 22 | — |
| SQLite FTS5 | search | ✓ | 3.54.1 (local Python) | — |

**Missing dependencies with no fallback:** none.

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`; this section is included because the orchestrator asked for it.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8 + pytest-asyncio (`asyncio_mode = "auto"`), vitest 4 (jsdom) |
| Config file | `api/pyproject.toml [tool.pytest.ini_options]`, `ui/vitest.config.ts` |
| Quick run command | `cd api && .venv/bin/python -m pytest -q src/tests/test_docs*.py src/tests/test_mcp*.py`; `npm --prefix ui test -- docAnchor Markdown` |
| Full suite command | `cd api && .venv/bin/python -m pytest -q && uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`; `npm --prefix ui test && npm --prefix ui run lint && npm --prefix ui run build`; contract export + codegen + `git diff --exit-code` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DOCS-01 | outline skips fences, slug parity with fixture, all internal links resolve | unit | `pytest src/tests/test_doc_outline.py -x` | ❌ Wave 0 |
| DOCS-01 | TS slugger + Markdown heading ids equal fixture; in-app `/docs` links; Cyrillic hash decode | unit | `npm --prefix ui test -- docAnchor` | ❌ Wave 0 |
| DOCS-01 | sync creates pages/versions/sections; idempotent; archive vanished ADR; fixed-file missing fails; front matter stripped | integration | `pytest src/tests/test_docs_sync.py -x` | ❌ |
| DOCS-01 | FTS search ranks, excludes archived, prefix works for Cyrillic, snippet delimiters | integration | `pytest src/tests/test_docs_search.py -x` | ❌ |
| DOCS-01 | `doc_links` on GET ticket (relative, absolute, encoded anchor, missing section/page, dedupe ≤ 20); Linked from | integration | `pytest src/tests/test_docs_links.py -x` | ❌ |
| DOCS-02 | create/save/versions/restore/stale_doc/no-change/doc_read_only/archive; member 403; append-only triggers | integration | `pytest src/tests/test_docs_pages.py -x` | ❌ |
| DOCS-02 | matrices: forced-change (auto), authz (lead-only docs routes + `save_doc`) | integration | `pytest src/tests/test_forced_change.py src/tests/test_authz_matrix.py -x` | ✅ (extend) |
| DOCS-02 | migration 0013 up/down, triggers, alembic check | integration | `pytest src/tests/test_migrations.py -k 0013 -x` | ✅ (extend) |
| DOCS-03 | 29 tools locked ≤ 30; list/get/section/get_conventions (every mapped anchor exists); save_doc preview vs confirm; search scope; untrusted wrapping | integration | `pytest src/tests/test_mcp_docs.py src/tests/test_mcp.py src/tests/test_mcp_setup_doc.py -x` | ❌ / ✅ |
| DOCS-03 | worker `docs_sync` job once per hash; `/system/jobs` lists it | integration | `pytest src/tests/test_docs_sync.py src/tests/test_github_status.py -x` | ❌ / ✅ |
| DOCS-04 | spec progress `docs` field, doc-only label 0/0, order | integration | `pytest src/tests/test_spec_progress.py -x` | ✅ (extend) |
| DOCS-04 | SpecProgressPanel Architecture → / Create one / No tickets yet | unit | `npm --prefix ui test -- SpecProgressPanel` | ✅ (extend) |
| Build | compose root context, Dockerfile COPY + ENV, .dockerignore, deploy.sh tar list | static | `pytest src/tests/test_compose_worker.py src/tests/test_docs_bundle.py -x` | ✅ / ❌ |

### Sampling Rate
- **Per task commit:** the quick commands above for the touched area.
- **Per wave merge:** full api + ui suites.
- **Phase gate:** full suite + contract drift + local `docker build -f api/Dockerfile .` + live verify (CONTEXT "Specifics") before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `ui/src/shared/lib/docAnchor.cases.json`: shared markdown cases (seed with the ~170 real headings + edge cases).
- [ ] `api/src/tests/test_doc_outline.py`, `ui/src/shared/lib/docAnchor.test.ts`.
- [ ] conftest: `doc_sections_fts` DDL + triggers in `_FTS_DDL`, `doc_page_versions` triggers in the append-only tuples, new tables in `_truncate`.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (inherited) | `get_current_user` on every route; MCP `_actor` |
| V3 Session Management | no change | — |
| V4 Access Control | yes | `require_lead` in `docs_service` before existence; author-only comment edit; lead delete; `doc_read_only`; authz matrix rows |
| V5 Input Validation | yes | path regex + reserved roots, title 1–200, spec labels `spec:[a-z0-9-]+` ≤ 10, status/superseded rules, body cap, `fts_escape`, strict `int`/`bool` args |
| V6 Cryptography | no | sha256 only for content hashing (not security) |
| V12 Files | yes (bundle) | the sync reads only the fixed manifest + ADR glob under `DOCS_SOURCE_DIR`; link rewriting is string-only (never opens files named by doc content) |
| V14 Config | yes | CSP unchanged (`img-src 'self' blob:`, `ui/nginx.conf:57`); external images rendered as links |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Stored XSS via doc body/comment/title/snippet | Tampering | rehype-sanitize; titles/headings/snippets as React text; snippet split on control chars, never HTML |
| Prompt injection through docs to AI clients | Tampering / EoP | `untrusted()` on bodies, sections, comments, snippets, notes; server instructions extended |
| Member writes a page via MCP | EoP | service-level `require_lead`; `save_doc` in `LEAD_ONLY_MCP` |
| Rewriting history | Repudiation | append-only triggers on `doc_page_versions`; restore = new version |
| Open redirect via in-app link rule | Spoofing | router `Link` only for `/…` (not `//`) or exact `window.location.origin` |
| FTS query syntax abuse / DoS | DoS | `fts_escape` quoting, limit ≤ 50, body cap |
| Path traversal in sync | Tampering | fixed manifest; `normpath` in the rewriter only produces URLs |
| Bundle mismatch archives content | Integrity | fail on a missing fixed file (Pitfall 5) |

## Sources

### Primary (HIGH confidence)
- Codebase reads this session: `deploy/compose.yml`, `api/Dockerfile`, `deploy/scripts/deploy.sh`, `deploy/scripts/remote-install.sh`, `.github/workflows/ci.yml`, `api/alembic/versions/0002_…`, `0011_…`, `api/alembic/env.py`, `api/src/core/migration_guard.py`, `api/src/tests/conftest.py`, `api/src/services/search_service.py`, `api/src/worker/scheduler.py`, `api/src/mcp_server/{server,serializers,__init__}.py`, `tools/{tickets,team,reports}.py`, `api/src/schemas/{ticket,team}.py`, `api/src/services/team_query_service.py`, `api/src/api/v1/{__init__,tickets,team,ticket_responses}.py`, `api/src/main.py`, tests (`test_mcp.py`, `test_mcp_setup_doc.py`, `test_forced_change.py`, `test_authz_matrix.py`, `test_compose_worker.py`, `test_github_status.py`, `test_worker_scheduler.py`), UI (`Markdown.tsx`, `MarkdownEditor.tsx`, `router.ts`, `AppRouter.tsx`, `Sidebar.tsx`, `TicketPage.tsx`, `SpecProgressPanel.tsx`, `rtkApi.ts`, `openapi-config.mjs`, `commentApi.ts`, `jobCopy.ts`, `vitest.config.ts`, `tsconfig.app.json`), `antd/es/anchor/Anchor.js`, `hast-util-sanitize/lib/schema.js`.
- Executed probes: outline + slug over the 22 bundled files; link enumeration; TS vs Python slug parity (170 headings, identical); FTS5 Cyrillic/porter/snippet; PyYAML octal; parse/hash timing (43 ms).
- Context7 `/websites/docker_compose`: additional_contexts and BuildKit in Compose v2.

### Secondary (MEDIUM confidence)
- github-slugger `index.js` and `script/generate-regex.js` (via WebFetch of raw GitHub; summarised by the fetch tool, not quoted in full).

### Tertiary (LOW confidence)
- Compose ≥ 2.17 requirement for `additional_contexts` (training knowledge, A1).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. Everything is in the lock or node_modules, verified.
- Architecture: HIGH. Every pattern has an in-repo precedent, read this session.
- Pitfalls: HIGH for the probed ones (front matter, YAML, FTS Cyrillic, fences, StrictMode, Anchor); MEDIUM for deploy-box behaviour.

**Research date:** 2026-11-08
**Valid until:** 2026-12-08 (stable stack; re-check if the docs' headings change, which the fixture/topic tests catch)
