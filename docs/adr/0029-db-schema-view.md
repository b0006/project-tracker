---
id: 0029
title: DB schema view: mermaid diagrams in Docs and a generated read-only schema page
status: accepted
date: 2026-11-14
deciders: Andrew (lead), Claude
---

## Context
- The product team is designing planktonic's database (the public monorepo `ulbi-project-group-12/planktonic`). The lead wrote a review draft with about 40 tables, a mermaid `erDiagram` of the core and open questions. The team wants to discuss it in the tracker's Docs, where a ` ```mermaid ` fence used to show as plain code.
- The real schema will live in planktonic's `apps/api/prisma/schema.prisma`. Today that file holds only a generator and a datasource, with no models yet. Once models land, a hand-drawn picture goes stale with the first change, so the team wants one page that is always generated from the file.
- The constraints were already set. The CSP allows `script-src 'self'` and no `unsafe-eval`. Docs had two sources: read-only repo pages and lead-written team pages. MCP is at its 37-tool cap. GitHub calls happen in the one worker with no session open ([ADR 0016](0016-worker-container-and-migrate-one-shot.md)), and the org webhook already delivers planktonic's pushes ([ADR 0017](0017-github-status-snapshot-recompute.md)).

## Options considered
1. **mermaid 11 or 12:** 11.x is the version antd's dev tooling knows. 12.2.0 (2026-10-13) is the newest release past the 14-day supply-chain rule. Its `layout` and `look` keys can be pinned back to dagre and the classic look. 12.2.0 chosen; 12.3.0 (2026-11-03) was too young.
2. **How diagrams run:**
   - **`strict` mode in the page**, with HTML labels off and the secure key list: no CSP change.
   - **mermaid's `sandbox` mode:** an iframe per diagram, which the CSP's `frame-src` would have to allow.
   - **An `<img>` of a rendered SVG:** needs a server renderer or a blob URL per diagram, and loses the text.

   Strict chosen.
3. **Where the generated page lives:**
   - **`source = 'repo'` under its own root:** no migration, but `sync_repo_docs` would have to tell two kinds of repo page apart forever.
   - **A third source `generated`:** a migration and a table rebuild.

   `generated` chosen: one rule (`source`) decides who writes the page.
4. **How the file is fetched:**
   - **The contents API alone on every check:** a whole file download each time.
   - **Commits by path first** (`per_page=1`), then the contents only when the commit changed: an unchanged schema costs one small request.

   Commits then contents chosen.
5. **When it is fetched:**
   - **At request time:** a member's page view would wait on GitHub and spend its quota.
   - **The worker:** nightly, on a push that may touch the file, and on the lead's Resync.

   The worker chosen.
6. **How the schema is read:**
   - **The Prisma CLI** (`prisma format` / `get-dmmf`): a Node toolchain and a WASM engine in the api image, run on untrusted input.
   - **A small hand-written parser** of the subset the page needs.

   The parser chosen.

## Decision
- **Mermaid in Markdown (D-06, D-13):**
  - `mermaid` 12.2.0 is pinned exactly in `ui/package.json`. It was installed with `--before=2026-10-31`, so every transitive package is at least 14 days old, and none has an install script.
  - It reaches the bundle through one dynamic `import('mermaid')` in `ui/src/shared/ui/Markdown/mermaidLoader.ts`, so a page without a diagram never downloads it. The build emits `mermaid.core` (668 kB, 163 kB gzip) plus `erDiagram` and `dagre` chunks. ELK is emitted but never requested.
  - The config is `startOnLoad: false`, `securityLevel: 'strict'`, root `htmlLabels: false`, `suppressErrorRendering`, `maxTextSize` 50,000, `layout: 'dagre'`, `look: 'classic'`, theme `default` or `dark` from the antd theme, and `logLevel: 'fatal'`. A twelve-key `secure` list (mermaid's six defaults plus `htmlLabels`, `dompurifyConfig`, `themeCSS`, `fontFamily`, `layout` and `look`) stops a diagram's `%%{init}%%` directive or front matter from loosening any of them. A `flowchart-elk` header, whose detector picks ELK past `secure`, shows the code block instead. There is no `sandbox` mode and no `importWithRecovery`.
  - The shared renderer's `MdPre` hands every ` ```mermaid ` fence (any letter case) to `MermaidBlock`. Docs, tickets, comments, dailies and agendas all draw diagrams.
  - `MermaidBlock` waits 250 ms, renders, and shows only mermaid's own sanitised SVG with a **Show source** disclosure. A render error, a failed chunk load or a source over 50,000 characters shows the original code block with one line saying why.
  - **The CSP is unchanged:** a grep of the built chunks finds no `new Function(` and no bare `eval(`, and `ui/nginx.conf` is byte-identical.
- **A third doc source (D-04, D-11, D-12):**
  - Migration `0023_db_schema` widens `ck_doc_pages_source` to `source IN ('repo', 'team', 'generated')` and `source` to VARCHAR(16). `ck_doc_pages_repo_visibility` keeps its text, so a generated page is always team-visible.
  - SQLite cannot alter a CHECK in place, so `doc_pages` is rebuilt in batch mode (`recreate="always"`). This is **a deviation from [`_docs/MIGRATIONS.md`](../../_docs/MIGRATIONS.md)'s rule** that only `notifications` may be rebuilt because nothing references it: `doc_page_versions`, `doc_sections` and `doc_comments` all reference `doc_pages.id`.
  - The rebuild is safe for three reasons. Migrations run with foreign keys off (`alembic/env.py`), so dropping the old table neither fails nor cascades. The children's `REFERENCES doc_pages (id)` clauses name the table, not the copy, so they point at the rebuilt table once it is renamed. And `doc_pages` has no trigger and no FTS index of its own: the append-only triggers live on `doc_page_versions` and the FTS5 triggers on `doc_sections`, and neither table is rebuilt.
  - `test_migrations.py` proves it both ways. Every docs row and id, the child FK clauses, the triggers, both docs FTS indexes and an empty `PRAGMA foreign_key_check` all survive. `tickets` and `comments` stay forbidden.
  - The downgrade parks a generated page as an archived `repo` page, and the next upgrade brings it back.
  - The same migration adds the one-row `db_schema_state`: the request and handled counters, the last check's time, outcome and error code, the source key, the commit and blob shas, the commit time and the generator version.
- **The reserved root `generated/` (D-12):**
  - `doc_outline.RESERVED_ROOTS` is the three repo roots plus `generated`, mirrored in `ui/src/shared/lib/docAnchor.ts`. No team page may be created there.
  - The one page is `generated/db-schema`, titled "Database schema (planktonic)". Only `docs_service.write_generated_page` writes it. That function creates the page, appends a version only when the title or body changed (the commit sha goes in `source_ref`), unarchives an archived generated page, rebuilds its sections and only flushes. It refuses a body over 1,000,000 characters (422 `doc_too_long`) and never overwrites a team or repo page at the path.
  - Every REST and MCP write path refuses a generated page with 409 `doc_read_only` and a detail that names the generator. `sync_repo_docs` never selects it.
  - Reads, search, comments, history, "Linked from", `visible_clause`, MCP `list_docs` and `get_doc` all work unchanged. MCP credits its versions to `Generator`.
- **The generator (D-05, D-18):**
  - `core/prisma_schema.py` is a pure, linear-time parser of the Prisma subset: models, views, composite types, enums, field types with `?` and `[]`, field and block attributes, and `///` doc comments. It never raises; anything it cannot read is counted and skipped.
  - `core/schema_doc.py` renders the page: the source line linking the file and the commit, `## Diagram` with one quoted, mermaid-safe `erDiagram`, then a table per model and per enum, with escaped doc comments and type links on the server's own anchors.
  - Bump `GENERATOR_VERSION` (2 since the review fixes: a type named pk, fk or uk gets the same `_` suffix as such a field name, and a doc comment starting `1.` or `1)` no longer starts a list) whenever the output changes, and the next check regenerates the page.
  - Caps: the file is refused above 512 KB before it is decoded. A diagram over 45,000 characters drops its field lists (entities and relations only) and says so. Over 50,000 the diagram is left out with a note pointing at the tables.
- **Fetch and triggers (D-02, D-14, D-15):**
  - The env keys are `DB_SCHEMA_REPO` (default `ulbi-project-group-12/planktonic`; empty turns the page off), `DB_SCHEMA_BRANCH` (empty means the repository's default branch) and `DB_SCHEMA_PATH` (default `apps/api/prisma/schema.prisma`, since 2026-11-25 `apps/api/prisma/schema`, see Follow-ups). They are validated at start.
  - `GitHubClient` gains a token-optional mode. Without `GITHUB_TOKEN` it reads the public repository anonymously; with a token it sends it.
  - The worker's network job `db_schema_refresh` is claimed in `scheduled_runs` with its `running` claim committed first. Its periods are `n:<TEAM_TZ date>` from 03:00 (nightly, and on the first tick after a deploy) plus `r:<request_seq>` while a request is pending. It runs whenever `DB_SCHEMA_REPO` is set, with or without a token.
  - A run reads the state in one short session. With no session open it asks GitHub for the newest commit of the path (commits by path, `per_page=1`). It fetches the contents at that commit only when the commit, `GENERATOR_VERSION`, the repo, branch and path, or the page's presence changed. It then parses and renders, and writes the page and the state in one short session. An unchanged schema writes only the check time.
  - Requests:
    - A stored `push` delivery to the configured repo and branch asks for a check (`note_push`, in the inbox transaction, no network) unless `github_parser.push_touches` can tell the file did not change.
    - The lead's Resync is `POST /api/v1/github/schema/resync`: `require_lead` first, 202 with the status block, 409 `db_schema_off` while the page is off. While a request is pending the call is answered as it is. Within 30 s of the last request it is 429 `rate_limited`. It never calls GitHub.
    - Requests coalesce: `bump` does nothing while one is pending, and a run handles every request up to the counter it read.
  - **Failures** record one of nine codes and keep the last good page: `schema_not_found`, `schema_too_large` (the file over 512 KB), `schema_page_too_long` (the file under the cap, but its page over 1,000,000 characters), `schema_not_text`, `github_rate_limited`, `github_token_rejected`, `github_unavailable`, `page_path_taken`, and `internal_error` for a failure with no code of its own (a lock, a generator bug), whose traceback is logged. Every failure marks the request handled, so a later push or Resync asks again. The job logs the code, never GitHub's text, a URL or the token.
- **Status and CLI (D-07, D-16, D-17):**
  - `GET /github/status` carries a lead-only `db_schema` block. It holds the configured repo, path and branch (null while off), `pending`, and the last check's time, outcome, error code, commit, commit time and last success. Counts and codes only.
  - The `/github` Status card shows a `DB schema page` line with a **Resync schema** button.
  - The CLI has `db-schema-preview --file <path>` (prints the page, no database, no network) and `db-schema-refresh [--file <path>]`. Without `--file` it runs one check now; `--file` writes the page from a local file in development and is refused in production.
- **No new MCP tool (D-09):** MCP stays at 37 of 37. `get_doc generated/db-schema` reads the page, and `save_doc` on it is `doc_read_only`.

## Consequences
**Easier:**
- The team discusses diagrams where the work lives: a lead pastes the draft into a team page (`product/db-schema`), and its `erDiagram` renders there with comments and versions.
- Once planktonic's schema has models, the page follows each merge to the default branch within a tick of the push, or overnight if a delivery is lost. Nobody maintains a picture by hand.
- Search, comments, history and MCP reads cover the generated page with no new code path. The api never calls GitHub for it, and a member's page view never waits on GitHub.

**Harder:**
- `doc_pages` is now a table that a migration has rebuilt while other tables reference it. Any later rebuild must repeat the same three checks and the migration test (`_docs/MIGRATIONS.md`).
- Safari before 17.4 cannot run mermaid 12's code and sees the code block with the "could not be loaded" line.
- Multi-file Prisma schemas (a `prisma/schema/` folder) are not supported. The configured path then answers 404 and records `schema_not_found`.
- Without `GITHUB_TOKEN` the checks share GitHub's anonymous quota of 60 requests an hour per IP with nothing else. Coalesced requests, skipping the fetch when the commit is unchanged and the 30 s Resync floor keep it to a few a day. A shared IP can still run out, which records `github_rate_limited` until the hour resets. A rate-limited run is not retried 60 s later (that would spend more of the same hour's quota); the next push, Resync or nightly check tries again.
- The UI's contract test (`mermaid.contract.test.ts`) parses the generator's goldens from `api/src/tests/fixtures/prisma/`. A change that touches only the generator and its goldens does not run the CI `ui` job, so run `npm --prefix ui test -- mermaid.contract` locally after any generator change.
- The bundle grows by the lazy mermaid chunks, and only pages with a diagram load them.

## Follow-ups
- mermaid 12.3.0 becomes eligible under the 14-day rule on 2026-11-17. Upgrade it in a dependency-hygiene task, with the same age check and the contract test.
- Deferred:
  - generating from SQL migrations or a live database
  - diffs between schema versions
  - per-model pages
  - schema-change notices
  - other repositories' schemas
  - multi-file Prisma schemas (done 2026-11-25, see Follow-ups)

- **2026-11-25, multi-file schema:** planktonic moved its schema to the folder `apps/api/prisma/schema/` (Prisma's multi-file schema), so production recorded `schema_not_found`. `DB_SCHEMA_PATH` now defaults to that folder; when the contents API answers a directory listing, the client reads every `.prisma` file directly in it at the same commit, in name order, joined as one schema (at most 50 files, sharing the one 512 KB cap; no `.prisma` file is `schema_not_text`). The source line links `tree/` for a folder. `GENERATOR_VERSION` 3.
