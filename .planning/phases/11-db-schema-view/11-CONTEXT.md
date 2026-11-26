# Phase 11: DB Schema View - Context

**Gathered:** 2026-11-14 (research in the db-visual session 2026-11-13; the lead chose A + B in one phase; then two answers here: refresh on push + a lead Resync (with a nightly check), the draft review as the team page `product/db-schema` and the generated page separate and read-only). The remaining points take the recommended option.
**Status:** Ready for planning
**Plans against:** branch `feat/db-schema-view`, stacked on `feat/telegram-queries` (PR #4, Phase 10, not merged yet; the PR for this phase targets `main` and lists #4 as its base dependency, or targets `feat/telegram-queries` until #4 merges). Migration head `0022_ticket_links` (next `0023`); ADR next 0029; MCP at its 37-tool cap.

## Why

The product team (planktonic monorepo, `ulbi-project-group-12/planktonic`, public) is designing its database. The lead wrote a review draft (`ulbitv/reports/db-schema-review.md`, outside this repo: ~40 tables, a mermaid `erDiagram` of the core with Russian labels, questions for Denis). The team needs (A) diagrams that render in the tracker's Docs so the draft can be discussed there, and (B) an always-current page generated from the real `apps/api/prisma/schema.prisma` once models land (UL-125), so nobody maintains a picture by hand.

## What exists today

- `ui/src/shared/ui/Markdown/Markdown.tsx`: react-markdown 10 + remark-gfm + rehype-sanitize; no mermaid anywhere in `ui/`. A ` ```mermaid ` fence renders as `<pre><code class="language-mermaid">`; `MdPre` / `components.code` is the hook point. The same component renders tickets, comments and Docs.
- CSP in `ui/nginx.conf`: `script-src 'self'` (mermaid must be bundled as a lazy chunk; no CDN), `style-src 'self' 'unsafe-inline'`, `img-src 'self' blob:`; no `unsafe-eval`.
- Docs (`docs_service`, ADR/flows in `docs/ARCHITECTURE.md`): `doc_pages.source IN ('repo','team')` (CHECK `ck_doc_pages_source`; `ck_doc_pages_repo_visibility`), repo pages read-only (409 `doc_read_only`) synced by `sync_repo_docs` under the roots `conventions/`, `tracker/`, `guides/` (`doc_outline.REPO_ROOTS`); team pages lead-edited with versions, comments (no notifications), search (`doc_sections_fts` + stem), `visible_clause`. MCP `list_docs`, `get_doc`, `get_conventions`, `save_doc`.
- GitHub: the org webhook (`GITHUB_HOOK_SCOPE=org`) already delivers planktonic `push` events into `github_deliveries`; `github_parser.parse_push` builds branch snapshots; the worker applies them. `GitHubClient` (httpx, optional `GITHUB_TOKEN`) has no contents call yet. The worker's JOBS registry has `github_reconcile` (nightly after 03:00 MSK, token only) and `docs_sync`.
- planktonic `apps/api/prisma/schema.prisma` today: generator + datasource only, no models.

## Phase Boundary

**In scope:** A — mermaid rendering in the shared Markdown renderer (Docs first; tickets and comments get it too if it is the same component, planner decides and tests), lazy bundled chunk, strict security config, dark theme, parse-error fallback, 320 px. B — a pure Prisma parser and Markdown generator; a GitHub contents fetch; a worker refresh path (push touching the schema path on the default branch, nightly, lead Resync); a read-only generated Docs page; the lead's status/Resync surface; tests with a fixture schema; docs.
**Out of scope:** writing the draft into production (the lead pastes `product/db-schema` himself); editing planktonic; SQL-level schema introspection; diagram editing; new MCP tools; other repos' schemas; notifications on schema change.

## Implementation Decisions

- **D-01: A + B in one phase (LOCKED, the lead).**
- **D-02: Refresh (LOCKED, the lead: "Push + the lead's button").** On a `push` to planktonic's default branch whose commits touch the schema path (or when the push payload cannot tell, e.g. too many commits), plus a nightly check and a lead **Resync** (REST, lead-only, `require_lead` first). Fetch with the GitHub contents API (`GET /repos/{repo}/contents/{path}?ref=<sha or branch>`), no session open during the call, never inside a transaction; works without `GITHUB_TOKEN` for the public repo (unauthenticated rate limits; planner checks), uses the token when present. Same-content (sha or hash) writes nothing.
- **D-03: Pages (LOCKED, the lead).** The draft review: the team page `product/db-schema`, pasted by the lead (normal team page; comments, versions); this phase only makes its mermaid render. The generated page: a separate read-only page, suggested path `planktonic/schema` (planner may pick, e.g. under a new read-only root), team-visible, never lead-only.
- **D-04: How the generated page is stored (recommended, planner confirms).** Reuse `doc_pages` so search, comments, `visible_clause`, MCP `get_doc` / `list_docs`, history and "Linked from" work unchanged. A new `source` value (e.g. `'generated'`) needs migration `0023` widening `ck_doc_pages_source` (and the visibility CHECK: generated pages are team-only) — data-preserving and deploy-safe per `_docs/MIGRATIONS.md`; check whether `doc_pages` can be rebuilt in batch mode (it is NOT `tickets` / `comments`; confirm no FTS triggers on it) or whether SQLite needs a table rebuild. Alternative without a migration: store it as `source='repo'` under its own root with a distinct `source_ref`; the researcher weighs both. Writes through a single `docs_service` function (like `sync_repo_docs`), which rebuilds sections via `_rebuild_sections`; any write path from REST/MCP answers 409 `doc_read_only` (new detail text naming the generator).
- **D-05: Parser and generator (pure, `api/src/core/`).** Prisma subset: `model`, `enum`, field lines (name, type, `?`, `[]`), attributes `@id`, `@unique`, `@default(...)`, `@relation(fields:[..], references:[..])`, `@map`, block attributes `@@id`, `@@unique`, `@@index`, `@@map`, comments (`//`, `///` doc comments shown as descriptions). Unknown constructs are kept or skipped, never crash; the output is deterministic. Mermaid `erDiagram`: entity per model with its scalar fields (PK/FK/UK markers), relationships from `@relation` with cardinality from optional/list; model and field names escaped for mermaid. Tables per model (field, type, nullable, attributes, description) and per enum. Empty state: "No models yet in `apps/api/prisma/schema.prisma` at <sha>." A size cap on the fetched file (e.g. 512 KB) refuses larger input safely.
- **D-06: Mermaid security (from research).** Exact pin of a `mermaid` release ≥ 14 days old (supply-chain rule), `securityLevel: 'strict'`, `htmlLabels: false` (flowchart and globally), `startOnLoad: false`, render via `mermaid.render` into a sandboxed container; output SVG inserted only from mermaid's own sanitised render; theme follows the app's light/dark; a parse error shows the original code block plus a small "Diagram could not be rendered" note; a size cap on the source (e.g. 50 KB). Verify the production build needs no `unsafe-eval` (CSP unchanged); if mermaid needs a CSP change, stop and record it as a decision for the lead.
- **D-07: Failure visibility.** The last fetch result (time, commit, ok / error code) is shown to the lead on the existing `/github` Status card (or the Docs page's header for leads), counts and codes only; a failure never deletes the last good page.
- **D-08: Repo and path config.** Env keys with defaults: the repo `ulbi-project-group-12/planktonic`, the branch (the repo's default branch, or `main`), the path `apps/api/prisma/schema.prisma`; validated at start like the other GitHub keys; names only in docs.
- **D-09: No new MCP tool (cap 37).** MCP reads the page through `get_doc` / `list_docs`; `save_doc` on it answers `doc_read_only`.
- **D-10: Language.** UI copy English; the generated page's headings English; model/field names as in the schema.

### Claude's Discretion

- Module and job names, the exact page path, whether the Resync is its own route or a parameter of an existing GitHub resync, mermaid theme variables, the cap values.

## Canonical refs

- `CLAUDE.md` (Docs, GitHub, worker, migrations, contract/codegen, supply-chain rule, no network in a transaction, no batch on tickets/comments)
- `docs/ARCHITECTURE.md`, `docs/adr/README.md` (next 0029), `_docs/MIGRATIONS.md`
- `api/src/services/docs_service.py`, `api/src/core/doc_outline.py`, `api/src/models/doc*.py`, `api/alembic/versions/0013_docs.py`, `0014_docs_search_dual_index.py`
- `api/src/services/github_service.py`, `github_parser.py`, `api/src/integrations/github_client.py`, `api/src/worker/scheduler.py`, `jobs.py`
- `ui/src/shared/ui/Markdown/`, `ui/src/widgets/DocView/`, `ui/nginx.conf`
- `api/src/tests/test_docs_visibility.py` (a new docs read path gets a case), `test_doc_outline.py`, `test_docs_bundle.py`
- Research notes: `/Users/soadap/Library/Application Support/Claude/side-session-notes/local_c5257522-f64e-46d4-a891-45b5c17951e4/db-schema-view-notes.md`; the draft `/Users/soadap/Library/Mobile Documents/com~apple~CloudDocs/Developer/ulbitv/reports/db-schema-review.md` (a realistic mermaid sample for tests; do not commit it to the repo)

## Deferred Ideas

- Generating from SQL migrations or a live database; diffs between schema versions; per-model pages; schema-change notices; other repos.

## Decisions after research (2026-11-14, recommended options; the lead delegated the rest)

- **D-11: Storage.** `source='generated'` with migration `0023` rebuilding `doc_pages` in batch mode (FKs are off during migrations; probed: rows, ids, child FKs and triggers kept, `foreign_key_check` empty). This bends the `_docs/MIGRATIONS.md` "nothing references it" condition, so ADR 0029 records it and the migration test proves the rebuild keeps every row. `sync_repo_docs` never touches `generated` pages.
- **D-12: Path.** A reserved root `generated/`, the page `generated/db-schema`; team pages may not be created there (refused like the repo roots). Title "Database schema (planktonic)".
- **D-13: Mermaid scope.** One rule in the shared Markdown code-block renderer, so tickets and comments render mermaid too; the chunk loads only when a diagram is present. Pin `mermaid@12.2.0` exactly (installed with `--before=2026-10-31` so transitive deps are ≥ 14 days old), `layout: 'dagre'`, `look: 'classic'`, theme `default`/`dark`, `securityLevel: 'strict'`, `htmlLabels: false`, the full `secure` key list, no `sandbox` mode, no `importWithRecovery` (a failed chunk shows the code block). CSP unchanged.
- **D-14: Fetch.** `GitHubClient` gains a public (token-optional) mode; the network job `db_schema_refresh` (worker JOBS, claimed in `scheduled_runs`, running claim committed first) calls commits-by-path (`per_page=1`) and fetches the contents only when the sha changed; nightly plus whenever a request counter rises (a push that `push_touches` answers yes/unknown, or the lead's Resync).
- **D-15: Env keys.** `DB_SCHEMA_REPO` (default `ulbi-project-group-12/planktonic`; empty turns the feature off), `DB_SCHEMA_BRANCH` (empty = the repo's default branch), `DB_SCHEMA_PATH` (default `apps/api/prisma/schema.prisma`); the `GITHUB_TOKEN` comment in `config.py` updated.
- **D-16: Resync and status.** `POST /github/schema/resync` (lead-only, `require_lead` first, 202; 409 `db_schema_off` when off) and a `schema` block on `GET /github/status` (last check time, commit, ok/error code); the `/github` Status card shows it with a Resync button. OpenAPI + codegen committed.
- **D-17: CLI.** `db-schema-preview --file <path>` (prints the generated Markdown, no DB) and `db-schema-refresh` (runs the job once) for UAT while planktonic has no models.
- **D-18: Caps.** 512 KB file cap checked before decoding; 50,000-character diagram cap; above ~45,000 characters the diagram drops field lists (entities and relations only) and says so.

## Plan check (2026-11-14)
1 blocker (research open questions not marked RESOLVED — fixed: each cites D-12..D-18), 1 warning (11-04, 11-05, 11-06 touch 15-19 files, mostly tests and generated contract files — accepted; 3 tasks each), 1 info (11-04/11-05 coupling through `schema_doc` — moot: `workflow.use_worktrees` is false, so plans run one at a time in plan order, 11-04 before 11-05; 11-05's executor re-runs 11-04's tests after changing the generator).
