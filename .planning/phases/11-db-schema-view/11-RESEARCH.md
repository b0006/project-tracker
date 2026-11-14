# Phase 11: DB Schema View - Research

**Researched:** 2026-11-14
**Domain:** Mermaid rendering in the shared Markdown renderer (React 19 / Vite 7 / strict CSP); a pure Prisma-schema parser and Markdown generator (Python); a worker-driven GitHub fetch writing a read-only Docs page (FastAPI / SQLite / Alembic)
**Confidence:** HIGH for the code seams, the mermaid build and CSP behaviour, the migration mechanics and the mermaid ER grammar edges (all probed this session); MEDIUM for the GitHub behaviour (documented, not called live); LOW only where tagged `[ASSUMED]`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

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

### Deferred Ideas (OUT OF SCOPE)

- Generating from SQL migrations or a live database; diffs between schema versions; per-model pages; schema-change notices; other repos.

Also out of scope (CONTEXT "Phase Boundary"): writing the draft into production (the lead pastes `product/db-schema` himself); editing planktonic; SQL-level schema introspection; diagram editing; new MCP tools; other repos' schemas; notifications on schema change.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DBV-01 | Docs render ` ```mermaid ` fences as diagrams (light and dark), from a lazily loaded bundled `mermaid` chunk pinned to an exact release at least 14 days old; `securityLevel: 'strict'`, no HTML labels, CSP `script-src 'self'` kept and no `unsafe-eval`; a parse error falls back to the code block; diagrams scroll inside their box at 320 px. | Standard Stack (mermaid 12.2.0, `--before` install), Pattern 1-3 (hook in `MdPre`, `MermaidBlock`, config), CSP evidence (built bundle has no `eval`/`new Function`), Pitfalls 1-6, UI Considerations |
| DBV-02 | A pure `schema.prisma` parser and a deterministic Markdown generator (an `erDiagram` plus a table per model and enum, an empty state), tested against a fixture schema. | Pattern 4-5 (grammar subset, relation algorithm), mermaid ER escaping table (probed), fixture schema proposal, golden-file test + real `mermaid.parse` contract test |
| DBV-03 | The worker fetches the schema from planktonic's default branch with the GitHub contents API (no session, no network in a transaction) on a push touching the path, nightly, and on a lead Resync; unchanged writes nothing; a failure keeps the last good page and shows on the lead's status view. | Pattern 6-8 (anonymous-capable `GitHubClient`, commits-by-path + contents, push-touch detection, `db_schema_refresh` network JOB, state row), Pitfalls 7-11 |
| DBV-04 | The generated page is a read-only Docs page (409 like repo pages), team-visible, searchable, commentable, readable over MCP `get_doc` / `list_docs`, showing its source commit and time; no new MCP tool. | Storage decision (`source='generated'`, migration 0023 rebuild, probed), write-path map, read-path map |
| DBV-05 | The draft review lives as the lead-pasted team page `product/db-schema`; its mermaid renders (A); comments work as on any team page. | A covers it with no backend change; the draft's diagram was parsed by the real mermaid 12.2.0 parser this session (Russian labels, self relation, `}o--o{`) |
| DBV-06 | ADR, ARCHITECTURE, CLAUDE.md, deploy/README, CHANGELOG; OpenAPI + codegen if a route changed; full suites green; UAT at 320 px. | Docs map (ADR 0029, flow 32, rule 37), Validation Architecture, plan breakdown |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Directives the plans must honour (from `./CLAUDE.md`, `./.claude/CLAUDE.md` and the user's global file):

- **Workflow:** solo repo; this phase lives on `feat/db-schema-view` (stacked on `feat/telegram-queries`, PR #4). Commit to the branch; deploy only when asked. Before a deploy: `npx tsc -b`, `npx eslint .`, `npx vitest run` in `ui/`, the api suite for `api/` changes.
- **Supply chain:** exact pins, no tool release younger than ~14 days (ADR 0013 note: "exact pins, nothing younger than ~14 days at lock time"). npm from `ui/package-lock.json`, Python from `api/uv.lock`.
- **FSD:** `app → pages → widgets → features → entities → shared`, never reversed; cross-slice imports only through `index.ts`. `shared/ui/Markdown` must not import upward (the existing `shared/lib/theme` → `app` re-export is a documented exception; do not add more).
- **Services flush, adapters commit.** Authorization in services (`require_lead(actor)` first, before existence).
- **No network call inside a transaction.** GitHub calls run with no session open; network jobs commit their `running` claim first.
- **Exactly one worker; new background work is a `JOBS` entry claimed in `scheduled_runs`.** Nothing in the FastAPI lifespan.
- **Migrations deploy-safe and data-preserving**; never batch `tickets` / `comments`; next revision `0023_<slug>.py`; the migration runs in the one-shot `migrate` service while the previous release serves.
- **Docs invariants:** every docs read goes through `docs_service.visible_clause(actor)`; `doc_page_versions` append-only; sections only from `_rebuild_sections` / `core/doc_outline.py`; a new docs read path gets a case in `api/src/tests/test_docs_visibility.py`.
- **Contract:** after any route or schema change export `api/openapi.json` and run codegen; commit both; never hand-edit `ui/src/shared/api/generated/`.
- **No secrets in the repo or docs.** Env key names only. Never log a token or a URL with one.
- **MCP:** 37 tools, cap 37 — no new tool. User/people-written text over MCP wrapped in `untrusted()`.
- **Russia reachability:** the in-app view must not depend on a blocked service. GitHub is reachable from the droplet; the diagram renders client-side from the bundled chunk (no CDN).
- **iCloud:** never delete or replace `ui/node_modules` / `api/.venv` symlinks.
- **Ruff locked:** `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`.
- **Global:** prefer Context7 for library docs (done for mermaid and Prisma).

## Summary

**A (mermaid).** The hook point is `MdPre` in `ui/src/shared/ui/Markdown/Markdown.tsx` (lines 235-257): react-markdown 10 hands it the hast `pre` node, whose `code` child keeps `className: ['language-mermaid']` because the default rehype-sanitize schema allows `/^language-./` on `code` [VERIFIED: ui/node_modules/hast-util-sanitize/lib/schema.js:37 `code: [['className', /^language-./]],`]. Pin **`mermaid@12.2.0`** (published 2026-10-13, 32 days old; 12.3.0 of 2026-11-03 is too young) and install it with `npm install --save-exact mermaid@12.2.0 --before=2026-10-31` so every transitive dependency also predates the cut-off [VERIFIED: npm registry `npm view mermaid time`]. A probe build with the project's own Vite 7.3.2 lazy-loaded mermaid into its own chunks (`mermaid.core` 672 kB / 164 kB gzip, `erDiagram` 10 kB gzip, `dagre` 16 kB gzip) and the built output contains **no `eval(` and no `new Function(`**; the only `Function("return this")` sits behind a `typeof self == "object" && self` guard that short-circuits in a browser, so the CSP stays exactly as it is [VERIFIED: probe build in scratchpad, grep of 62 output chunks]. In `strict` mode mermaid passes its SVG through DOMPurify before returning it [VERIFIED: node_modules/mermaid/dist/mermaid.core.mjs:1386-1395]. Mermaid 12 changed defaults (ELK layout, `neo` look, `redux-color` theme); set `layout: 'dagre'` or an ER diagram pulls the 452 kB-gzip ELK chunk [VERIFIED: config.type.d.ts:83-89 "Defaults to `elk`"; probe build sizes].

**B (generated page).** Store it in `doc_pages` with a new `source = 'generated'`. SQLite cannot alter a CHECK, so migration 0023 rebuilds `doc_pages` with `batch_alter_table(recreate="always")`; `doc_pages` has no triggers and no FTS, but **three tables reference it** (`doc_page_versions`, `doc_sections`, `doc_comments`), which breaks the "nothing references it" condition the notifications rebuilds relied on. A probe of exactly that rebuild with the repo's Alembic 1.20.1 / SQLite 3.54.1 kept every row and id, the child FK clauses, the child triggers, and gave an empty `PRAGMA foreign_key_check` — it works because `alembic/env.py` runs migrations with foreign keys off [VERIFIED: probe; alembic/env.py:70 "No foreign_keys=ON here: batch table rebuilds need foreign keys off."]. That deviation goes in ADR 0029. The no-migration alternative (`source='repo'` under its own root) is worse: `sync_repo_docs` archives every repo page not in the bundle on every docs sync (docs_service.py:360-369), and the UI, MCP author label, history label and the read-only message all key on `source == 'repo'` meaning "from this git repo".

Fetch with **two** GitHub calls, both of which work without a token for a public repo: `GET /repos/{repo}/commits?path=<path>&per_page=1` (the newest commit that touched the schema on the default branch: its sha and date, which become the page's "source commit and time") and, only when that sha differs from the stored one, `GET /repos/{repo}/contents/{path}?ref=<that sha>` (base64 content, `size`, blob `sha`) [CITED: docs.github.com/en/rest/commits/commits#list-commits, docs.github.com/en/rest/repos/contents]. The fetch runs in a new **network** `JOBS` entry (`db_schema_refresh`) whose periods are the nightly date and a request sequence number bumped by the inbox drain (push touching the path) and by the lead's Resync route. The existing `GitHubClient` always sends `Authorization: Bearer` and yields `None` without a token (github_client.py:248-278), so it needs an anonymous mode.

**Primary recommendation:** Six plans in four waves — mermaid in Markdown (A) ∥ the pure parser/generator ∥ storage (migration 0023 + `docs_service.write_generated_page`); then the fetch/refresh worker path; then the lead surface (REST + status + codegen + UI); then docs, full suites and UAT.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Render ` ```mermaid ` fences | Browser / Client (`shared/ui/Markdown`) | CDN / Static (the hashed lazy chunk from nginx `/assets/`) | Mermaid needs a DOM to lay out text; the CSP allows only same-origin scripts, so the chunk is bundled, never fetched from a CDN |
| Light/dark diagram theme | Browser / Client | — | Follows the antd theme token the Markdown already reads |
| Parse `schema.prisma`, generate Markdown | API / Backend (`api/src/core/`, pure) | — | Deterministic, testable, runs in the worker; the api image has no Node, so no Prisma CLI |
| Fetch the schema from GitHub | API / Backend (worker process, network job) | — | DBV-03 says the worker fetches; "no network in a transaction"; one place to rate-limit |
| Detect "push touched the schema" | API / Backend (worker inbox drain, pure helper) | — | The delivery payload is already stored and drained by the worker |
| Store the generated page | Database / Storage (`doc_pages` + versions + sections) | API (`docs_service`, the one writer) | Reuses search, comments, history, MCP reads, `visible_clause` |
| Refuse writes to the generated page | API / Backend (`docs_service._check_writable`, `check_team_path`) | Browser (hide Edit/Archive) | Authorization and rules live in services (MCP has no router) |
| Lead Resync + status | API / Backend (REST, `require_lead` first) | Browser (`/github` Status card) | The existing lead GitHub status surface (D-07) |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `mermaid` | **12.2.0** (exact) | Render ER and other diagrams from ` ```mermaid ` fences | The de-facto Markdown diagram renderer (GitHub, GitLab, Docusaurus); 26 M weekly downloads; ships its own types and an ESM build Vite splits per diagram type [VERIFIED: npm registry; Context7 /mermaid-js/mermaid/mermaid_12.3.0] |

No new Python package. The parser is hand-written on purpose (see Don't Hand-Roll for why this one is the exception).

### Supporting (already in the repo)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| react-markdown | 10.1.0 | Markdown → React; `components.pre` override | The hook for mermaid fences [VERIFIED: ui/node_modules/react-markdown/package.json] |
| rehype-sanitize | ^6.0.0 | Keeps `language-*` on `code`, drops raw HTML | Unchanged |
| httpx | (api lock) | GitHub REST client | New anonymous mode + two read methods |
| Alembic / SQLAlchemy | 1.20.1 / 2.0.55 | Migration 0023 batch rebuild | [VERIFIED: `.venv/bin/python -c "import alembic, sqlalchemy"`] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| mermaid 12.2.0 | mermaid 11.17.2 (2026-08-25) | 11.x keeps dagre as default and a wider browser range, but 12.x is the maintained major; 12 targets ES2024 / Safari 17.4+ and needs Node ≥ 22.12 to install (CI and the Docker image use Node 22, fine). With our try/catch fallback an old browser shows the code block, not a broken page. Recommend 12.2.0. |
| `securityLevel: 'strict'` | `'sandbox'` (iframe) | Sandbox puts the SVG in an iframe whose `src` is a `data:` URL; the CSP `default-src 'self'` (no `frame-src`) blocks data: frames, so sandbox would need a CSP change. Strict + DOMPurify needs none. |
| `dangerouslySetInnerHTML` of mermaid's SVG | `<img src=blob:…svg>` | An `<img>` isolates the SVG completely and `img-src blob:` is allowed, but text is not selectable/searchable, inner text is invisible to screen readers, and the font used to measure (page fonts) differs from the one used to paint inside an image, so labels can overflow. Strict mode's DOMPurify pass is the documented defence. |
| Hand-written Prisma parser | Prisma CLI `prisma format`/DMMF | Needs Node and Prisma engines in the api image (Python-only); far heavier than a 40-line-grammar subset |

**Installation (from `ui/`):**
```bash
npm install --save-exact mermaid@12.2.0 --before=2026-10-31
npm ls mermaid dompurify   # expect mermaid@12.2.0, dompurify@3.4.17 (3.4.18 was published 2026-11-14 and must not appear)
```
`--before` makes npm resolve every new transitive version as of that date [ASSUMED: npm CLI semantics; probe install used it and resolved dompurify 3.4.17, not 3.4.18]. The probe tree is 117 packages, none with an install script (`hasInstallScript` absent in the lock), and only `commander`, `dayjs`, `tinyexec` overlap with the existing lock at different versions (npm nests them) [VERIFIED: scratchpad probe lock].

**Version verification:** `npm view mermaid time` → `12.2.0: 2026-10-13T08:42:16Z`, `12.3.0: 2026-11-03T13:18:31Z` (11 days, too young), `13.0.0-alpha.*` (pre-release) [VERIFIED: npm registry]. `npm view mermaid@12.2.0 engines` → `node >=22.12.0` [VERIFIED]. Local Node is v26.13.0, CI `actions/setup-node` with `node-version: 22`, Docker `node:22-alpine` [VERIFIED: .github/workflows/ci.yml:125-127, ui/Dockerfile.prod:13].

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| mermaid | npm | 12.2.0: 32 days (package since 2014) | 26,026,232/wk | github.com/mermaid-js/mermaid | SUS (`too-new`, about 12.3.0, the latest tag, 11 days old) | Approved at **12.2.0** (≥ 14 days). The SUS reason concerns only the newest release, which we do not install. No postinstall. Same situation as Phase 2's `tzdata`/`time-machine`, which the orchestrator resolved without a blocking checkpoint. |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** `mermaid` (only because the latest tag is < 14 days old; the pinned 12.2.0 is not). Recommendation: no `checkpoint:human-verify` needed beyond checking `npm ls` shows 12.2.0 and dompurify ≤ 3.4.17.

Mermaid was found via Context7 (official docs) and confirmed on the registry with `package-legitimacy check` → `[VERIFIED: npm registry]` for existence and age.

## Architecture Patterns

### System Architecture Diagram

```
 A: rendering (browser)
 ───────────────────────
 Docs/ticket/comment markdown ─► react-markdown ─► rehype-sanitize ─► MdPre(node)
                                                                      │
                                     code.className has language-mermaid?
                                       ├─ no ─► <pre> as today
                                       └─ yes ─► MermaidBlock(source)
                                                   │ source > 50 000 chars? ─► fallback (code + note)
                                                   ▼
                                     loadMermaid() = import('mermaid')  (lazy chunk, once)
                                                   │ load fails ─► fallback ("could not be loaded")
                                                   ▼
                                     initialize(theme from antd token)  ─► render(id, source)
                                                   │ throws ─► fallback ("could not be rendered")
                                                   ▼
                                     DOMPurify-sanitised SVG ─► <div role="img"> scroll box

 B: the generated page (worker)
 ──────────────────────────────
 GitHub org webhook ──push──► POST /github/webhook (HMAC) ─► github_deliveries (inbox)
                                                               │ worker tick, inbox drain
                                                               ▼
                         process_delivery ─► push to DB_SCHEMA_REPO default branch?
                                               touched path / cannot tell ─► state.request_seq += 1
 Lead: POST /github/schema/resync ─(require_lead)─────────────► state.request_seq += 1
 Nightly 03:00 TEAM_TZ ───────────────────────────────────────► period "n:<date>"
                                                               │
                              scheduler.run_due ─► JOBS["db_schema_refresh"] (network job)
                                claim "running" + COMMIT  (no session from here)
                                                               ▼
                 GET /repos/{repo}/commits?path=…&per_page=1  ─► newest commit (sha, date)
                    same sha + same GENERATOR_VERSION + page exists ─► outcome "unchanged"
                 GET /repos/{repo}/contents/{path}?ref=<sha>   ─► size ≤ 512 KB? base64 → UTF-8
                                                               ▼
                 core.prisma_schema.parse ─► core.schema_doc.render (pure, no session)
                                                               ▼
                 short session: docs_service.write_generated_page (body equal ─► no write)
                               + state (checked_at, outcome, error, commit) ─► COMMIT
                 any GitHubError ─► state.error = code, page untouched ─► run "failed" (retry ≤ 3)
                                                               ▼
              Docs (/docs/generated/db-schema), search, comments, MCP get_doc/list_docs
              /github Status card: "DB schema" line + Resync
```

### Recommended Project Structure
```
api/src/
├── core/prisma_schema.py        # pure parser: text -> Schema(models, enums, types, views, datasource)
├── core/schema_doc.py           # pure generator: Schema + source facts -> Markdown; GENERATOR_VERSION
├── services/db_schema_service.py# state row, request_refresh, note_push, status view, apply_result
├── services/docs_service.py     # + write_generated_page, per-source read-only detail, reserved root
├── services/github_parser.py    # + push_touches(payload, path) (pure)
├── integrations/github_client.py# + anonymous mode, latest_commit_for_path, get_file
├── worker/runners.py            # + refresh_db_schema (fetch with no session, then short writes)
├── worker/jobs.py, scheduler.py # + db_schema_refresh JOBS entry (kind="network")
├── models/db_schema.py          # DbSchemaState (one row, id = 1)
├── api/v1/github.py             # + POST /github/schema/resync, status block
└── alembic/versions/0023_db_schema.py
ui/src/
├── shared/ui/Markdown/MermaidBlock.tsx    # lazy render + fallback (same slice as Markdown)
├── shared/ui/Markdown/mermaidLoader.ts    # import('mermaid') once, initialize per theme
├── widgets/GitHubStatus/StatusCard.tsx    # + DB schema line; ResyncCard or a small Resync button
├── widgets/DocView/DocView.tsx            # + generated tag and meta line
└── entities/Doc/lib/buildTree.ts          # + 'generated' group label
```

### Pattern 1: Detect the fence in `MdPre` (not `code`)
**What:** `MdPre` receives `node` (hast `pre`); its first element child is `code` with `properties.className`. Checking at `pre` level keeps inline code untouched and lets the fallback reuse the existing `<pre>` styling.
**When to use:** every Markdown mode (docs, tickets, comments, dailies, agendas). Recommendation: one rule everywhere — the chunk only loads when a fence exists, and `strict` is designed for untrusted input (comments are member-written).
```tsx
// Source: Markdown.tsx MdPre (lines 235-257) + hast shape; hastText already exists in rehypeHeadingIds.ts
const mermaidSource = (node: Props_<'pre'>['node']): string | null => {
  const code = node?.children.find((c) => c.type === 'element' && c.tagName === 'code')
  if (!code || code.type !== 'element') return null
  const cls = code.properties?.className
  const isMermaid = Array.isArray(cls) && cls.some((c) => String(c).toLowerCase() === 'language-mermaid')
  return isMermaid ? hastText(code) : null
}
const MdPre = ({ node, children: inner }: Props_<'pre'>) => {
  const { token, docs } = useMd()
  const source = mermaidSource(node)
  const pre = <pre style={/* unchanged */}>{inner}</pre>
  return source === null ? pre : <MermaidBlock source={source} fallback={pre} />
}
```

### Pattern 2: `MermaidBlock` — lazy, cancellable, debounced, sanitised
```tsx
// Source: Context7 /mermaid-js/mermaid/mermaid_12.3.0 (mermaid.render, RenderResult); config keys
// verified in node_modules/mermaid/dist/config.type.d.ts this session.
let seq = 0
export const MermaidBlock = ({ source, fallback }: { source: string; fallback: ReactNode }) => {
  const { token } = theme.useToken()
  const dark = isDarkColor(token.colorBgContainer)          // pure helper, unit-tested
  const [state, setState] = useState<{ svg?: string; error?: 'load' | 'render' | 'size' }>({})
  useEffect(() => {
    if (source.length > MERMAID_MAX_CHARS) { setState({ error: 'size' }); return }
    let live = true
    const timer = setTimeout(async () => {                  // ~250 ms: editor previews re-render per keystroke
      try {
        const mermaid = await loadMermaid(dark)             // import('mermaid') once; initialize when theme changes
        const { svg } = await mermaid.render(`mmd-${++seq}`, source)  // ids must be valid CSS ids (not useId)
        if (live) setState({ svg })
      } catch (e) {
        if (live) setState({ error: isChunkLoadError(e) ? 'load' : 'render' })
      }
    }, 250)
    return () => { live = false; clearTimeout(timer) }
  }, [source, dark])
  if (state.error) return <>{fallback}<Text type="secondary">{ERROR_COPY[state.error]}</Text></>
  if (!state.svg) return <div aria-busy="true" style={{ minHeight: 120 }}>Rendering diagram…</div>
  return (
    <div className="md-diagram" role="img" aria-label="Diagram"
         style={{ overflowX: 'auto', maxWidth: '100%' }}
         dangerouslySetInnerHTML={{ __html: state.svg }} />   // mermaid's own DOMPurify output only
  )
}
```

### Pattern 3: mermaid configuration
```ts
// Keys verified in node_modules/mermaid/dist/config.type.d.ts (12.2.0) and the defaults in
// chunks/mermaid.core/chunk-DSNLSHJZ.mjs:4672-4699 this session.
mermaid.initialize({
  startOnLoad: false,
  securityLevel: 'strict',            // HTML encoded, clicks off, SVG through DOMPurify
  htmlLabels: false,                  // root key; "takes precedence over diagram-specific settings"
  suppressErrorRendering: true,       // throw instead of injecting a "Syntax error" SVG
  maxTextSize: 50_000,                // the default (5e4), stated explicitly = D-06 cap
  layout: 'dagre',                    // 12.x default is 'elk' (452 kB gzip chunk)
  look: 'classic',                    // 12.x ER default is 'neo'
  theme: dark ? 'dark' : 'default',   // 12.x ER default is 'redux-color'
  er: { useMaxWidth: false },         // natural size; the box scrolls (320 px)
  flowchart: { useMaxWidth: false }, sequence: { useMaxWidth: false },
  class: { useMaxWidth: false }, state: { useMaxWidth: false },
  logLevel: 'fatal',
  // `initialize({secure})` REPLACES the default list, so repeat the defaults:
  secure: ['secure', 'securityLevel', 'startOnLoad', 'maxTextSize', 'suppressErrorRendering',
           'maxEdges', 'htmlLabels', 'dompurifyConfig', 'themeCSS', 'fontFamily'],
})
```
`sanitize()` deletes any secure key a diagram's `%%{init}%%` / front matter tries to set, and also any string option containing `<`, `>` or `url(data:` [VERIFIED: chunk-DSNLSHJZ.mjs:5221-5240]. Directives may still change `theme`/`look`/`layout` per diagram (they outrank `initialize`, chunk-DSNLSHJZ.mjs:5136-5160); harmless.

### Pattern 4: Prisma grammar subset (parser)
Line-and-brace scanner, linear time, never raises on unknown input:
1. Normalise newlines; keep `///` lines as doc comments attached to the next declaration (consecutive lines joined); strip `//` comments **outside string literals** (defaults like `@default("http://x")` contain `//`).
2. Top-level blocks: `(model|enum|type|view|generator|datasource) <Name> {` … matching `}` (count braces outside strings). Anything else at top level: skip to the end of its braces or line.
3. Inside `model` / `view` / `type`: a field line is `name  Type[modifier]  attributes…`; name `[A-Za-z][A-Za-z0-9_]*`; type `Unsupported("…")` or an identifier, then `[]` or `?`. A line starting with `@@` is a block attribute. Join lines while parentheses/brackets are open (multi-line `@@index([a,\n b])`).
4. Attribute scanner: `@` or `@@`, a dotted name (`db.VarChar`), optional balanced `( … )` with string awareness. Keep the raw text for the tables; parse only `@id`, `@unique`, `@default`, `@map`, `@relation(name?, fields: [..], references: [..])`, `@@id([..])`, `@@unique([..])`, `@@index([..])`, `@@map("..")`.
5. `enum`: value lines `VALUE @map("x")` + `@@map`. `datasource`: `provider = "postgresql"` (shown on the page).
6. Classify field types after parsing: a model name → relation field; an enum name → enum field; a `type` name → composite; else scalar.

Prisma facts relied on: `@relation(fields: [authorId], references: [id])` on the side holding the FK; a list on the other side; implicit m-n = lists on both sides with no `fields`; 1-1 = `@unique` FK + optional back-relation; `Unsupported("vector")?` for extension types; `///` doc comments attach to models and fields [CITED: Context7 /prisma/web data-modeling, relational-databases, postgres-extensions, editor-support].

### Pattern 5: Relations → mermaid cardinality
For each relation field `f: N` on model `M` **that carries `fields:`** (the FK side):
- parent side (left, model N): `||` when `f` is required, `|o` when `f` is `N?`;
- child side (right, model M): find the back-relation on N (same `@relation` name, else the only field of type `M`): list → `o{`; singular → `o|` (1-1); none → `o{`;
- emit `"N" <left>--<right> "M" : "<f.name>"`.
Implicit m-n (lists both sides, no `fields`): emit once per pair (sorted, deduped by relation name) as `"A" }o--o{ "B" : "<field>"`. Self relations use the same rule (`"Message" |o--o{ "Message" : "parent"` parses).
Mermaid reading: `CUSTOMER ||--o{ ORDER : places` = each order has exactly one customer; a customer has zero or more orders [CITED: Context7 entityRelationshipDiagram.md "Relationship Syntax"].

### Mermaid `erDiagram` escaping rules (probed with the real 12.2.0 parser under jsdom this session)
| Input | Result | Generator rule |
|---|---|---|
| entity `end`, `style` unquoted | **parse error** | **Always quote entity names**: `"User" { … }`, `"User" ||--o{ "Post" : "posts"` — quoted `"end"`/`"style"` parse OK |
| alias `M1["end"]` in a relationship | parse error | Do not use aliases |
| attribute name `pk`, `fk`, `uk`, `PK`, `FK`, `UK` | **parse error** | Append `_` (`pk_`); the table shows the real name |
| attribute name starting with a digit | parse error | Prisma names never start with a digit; assert |
| type `Unsupported("vector")` | **parse error** | Emit `Unsupported` |
| type `String[]`, `Json?`, `Decimal(10-2)` | OK | Emit `Type` or `Type[]`; omit `?` (the docs' allowed set has no `?`; nullability lives in the table) |
| comment with `"` inside | **parse error** | Do not put doc comments in the diagram (tables carry them); if ever added, replace `"` with `'` |
| comment with `#`, `%%`, `<script>`, Cyrillic | OK | — |
| relationship label `""`, `"a: b"`, Cyrillic | OK | Labels are field names anyway |
| `%%{init: {...}}%%` directive | OK (parsed) | Never emitted; secure keys protect authored ones |
| keys `PK, FK, UK` together | OK | `PK`, `FK`, `UK`, comma-separated |
Evidence: `mermaid.parse` returned OK / "Parse error on line N" for each case [VERIFIED: scratchpad probe parse.mjs / parse2.mjs against mermaid 12.2.0]. `mermaid.render` fails under jsdom with `CSSStyleSheet is not defined` [VERIFIED: probe], so component tests must mock mermaid, while `mermaid.parse` works under jsdom and can be a real contract test.

### Pattern 6: GitHub reads that work with and without a token
```python
# Source: github_client.py:239-296 (constructor, maybe, _send, _get_json) + GitHub REST docs
class GitHubClient:
    def __init__(self, token: str | None, *, transport=None, base_url=API_URL) -> None:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION,
                   "User-Agent": USER_AGENT}
        if token:
            headers["Authorization"] = f"Bearer {token}"     # never sent when anonymous
        ...
    @classmethod
    @asynccontextmanager
    async def public(cls, settings, *, transport=None):       # always yields a client
        token = (settings.GITHUB_TOKEN or "").strip() or None
        client = cls(token, transport=transport)
        try: yield client
        finally: await client.aclose()

    async def latest_commit_for_path(self, repo: str, path: str, ref: str | None) -> tuple[str, datetime] | None:
        """GET /repos/{repo}/commits?path=&per_page=1[&sha=ref]; None when no commit touched it."""
    async def get_file(self, repo: str, path: str, ref: str, *, max_bytes: int) -> FileContent:
        """GET /repos/{repo}/contents/{quoted path}?ref=; type must be 'file', encoding 'base64',
        size <= max_bytes (checked BEFORE decoding: SchemaTooLarge), strict UTF-8 decode."""
```
- Quote each path segment (`quote(seg, safe="")`, joined with `/`), refuse `..`, empty segments, control characters (mirror `_quote_ref`).
- `ref` = the commit sha from step one (validate with `_check_sha`), so the content and the shown commit always match.
- Contents API: files ≤ 1 MB support every feature; 1-100 MB need the raw media type (`content` empty, `encoding: "none"`); `ref` defaults to the default branch [CITED: docs.github.com/en/rest/repos/contents]. Our 512 KB cap stays inside the base64 path.
- Commits API: `sha` "SHA or branch to start listing commits from. Default: the repository's default branch", `path` "Only commits containing this file path will be returned", `per_page` max 100 [CITED: docs.github.com/en/rest/commits/commits#list-commits].
- Rate limits: unauthenticated 60 requests/hour per originating IP; a PAT 5,000/hour; over the limit → 403 or 429 with `x-ratelimit-remaining: 0` [CITED: docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api]. `_raise_for` already maps that to `GitHubRateLimited` (github_client.py:214-232). Fine-grained PATs "always include read-only access to all public repositories" [CITED: docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens], so the production token (if set) reads planktonic without extra grants.

### Pattern 7: Push → "refresh wanted" (pure check, in the inbox transaction)
```python
# github_parser.py (pure). The stored payload is the raw push JSON (inbox_row keeps it for
# handled events of the org, github_service.py:124-158).
def push_touches(payload: dict, *, path: str) -> Literal["yes", "no", "unknown"]:
    if payload.get("deleted"):            return "no"
    commits = payload.get("commits")
    if not isinstance(commits, list):     return "unknown"
    if payload.get("forced") or not commits or len(commits) >= 2048:
        return "unknown"                  # force push / no list / possibly truncated list
    for c in commits:
        for key in ("added", "modified", "removed"):
            files = c.get(key) if isinstance(c, dict) else None
            if not isinstance(files, list): return "unknown"
            if path in files:             return "yes"
    return "no"
```
`process_delivery` (github_service.py:194-210), for `row.event == "push"`, after `apply_parsed`: `await db_schema_service.note_push(db, payload, now=now)`, which checks repo (case-insensitive `repository.full_name`), branch (`ref == "refs/heads/" + (DB_SCHEMA_BRANCH or repository.default_branch)`), then `push_touches` ≠ "no" → `request_refresh(reason="push")`. No network, same transaction as the delivery. The commits array "includes a maximum of 2048 commits" [CITED: docs.github.com/en/webhooks/webhook-events-and-payloads#push].

### Pattern 8: The network job and its state row
- `JOBS["db_schema_refresh"] = Job(name=..., kind="network", run=_run_db_schema, periods=_db_schema_keys, enabled=_db_schema_on, needs="db_schema_enabled")`. `enabled` ignores the token (the runner opens `GitHubClient.public(settings)` when the loop's `client` is `None`); `needs` gets a new literal and `github_service._off_reason` a branch [VERIFIED: scheduler.py:92-113 `needs: Literal["token", "token_and_hook", "daily_reminder_enabled", "meeting_notify_enabled"] | None`].
- `_db_schema_keys(db, now)`: `["n:<TEAM_TZ date>"]` once 03:00 local has passed (reuse `_nightly_key`'s rule), plus `[f"r:{state.request_seq}"]` while `request_seq > handled_seq`. Several clicks/pushes between ticks coalesce into one key.
- Network-job semantics come for free: claim `running` + commit, run with no session, `_finish_network` (scheduler.py:424-545); ≤ 3 attempts per key, 60 s apart.
- Runner `runners.refresh_db_schema(session_factory, *, client, now, stop)`: (1) short session: read state + generated page meta, commit; (2) no session: commits call → maybe contents call → parse → render; (3) short session: `docs_service.write_generated_page(...)` + state update (`checked_at`, `ok_at`, `outcome` ∈ `updated|unchanged|error`, `error`, `commit_sha`, `commit_at`, `blob_sha`, `generator_version`, `handled_seq = seq read in step 1`), commit. On a `GitHubError` or a size/encoding refusal: write only the state (error code), re-raise so `scheduled_runs` shows `failed`. The page is never touched on failure.
- State table: one row, `id = 1` CHECK, "created on first use" like `telegram_state` (`create_all` in tests has no seed row) [VERIFIED: telegram_service.py:7,120 "the one `telegram_state` row, created on first use"].

### Pattern 9: Generated page writer (one function)
```python
# docs_service.py, next to sync_repo_docs (docs_service.py:229-361).
async def write_generated_page(db, *, path, title, body_md, source_ref, now) -> Literal["created", "updated", "unchanged"]:
    page = (await db.execute(select(DocPage).where(DocPage.path == path))).scalar_one_or_none()
    if page is not None and page.source != "generated":
        raise ConflictError("doc_path_taken", ...)   # never overwrite a team or repo page
    # create (visibility 'team', author_id None, source_ref = commit sha) or append a version only
    # when title/body changed; revision += 1; _rebuild_sections(db, page, body_md). Only flushes.
```
`_check_writable` becomes `if page.source != "team": raise ConflictError("doc_read_only", READ_ONLY_DETAILS[page.source])` [VERIFIED: docs_service.py:725-731 today: `READ_ONLY_DETAIL = "This page is maintained in the repo. Change it with a pull request."` / `if page.source == "repo":`]. `check_team_path` also refuses the generated root (like `REPO_ROOTS`, doc_outline.py:216 `REPO_ROOTS = ("conventions", "tracker", "guides")`). `rebuild_team_sections` (docs_service.py:364-371, `where(DocPage.source == "team")`) must include `generated`, so an `OUTLINE_VERSION` bump re-derives its anchors on the next docs sync.

### Anti-Patterns to Avoid
- **`importWithRecovery` for the mermaid chunk:** it reloads the page on a chunk error (lazyWithRetry.ts:60-70). A doc editor with a mermaid fence in its preview would lose unsaved text after a deploy. Show the fallback instead ("Diagram could not be loaded. Reload the page to try again.").
- **React `useId()` as the mermaid id:** React ids contain characters that are not valid in a CSS `#id` selector; mermaid selects by `#${id}`. Use a module counter `mmd-<n>`.
- **`mermaid.run()` / `startOnLoad: true`:** scans the whole document for `.mermaid`; React owns the DOM.
- **Fetch-time in the page body:** it would make every check a new version. Use the commit's own sha and date.
- **Calling GitHub from the API request for Resync:** the requirement says the worker fetches; a request-time fetch also spends the shared anonymous quota from a second process.
- **Writing the page or state inside the inbox transaction with a network call:** the inbox only bumps `request_seq`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| SVG sanitising | Your own SVG/HTML filter | mermaid `securityLevel: 'strict'` (DOMPurify inside) | Mermaid already runs DOMPurify over its output in strict mode (mermaid.core.mjs:1386-1395) |
| Diagram layout | Any graph drawing | mermaid + dagre | — |
| Section anchors / search text for the generated page | A second slugger | `docs_service._rebuild_sections` → `core/doc_outline` | One algorithm (D-08), mirrored in the UI |
| Scheduling, retries, crash recovery of the fetch | A loop or `asyncio.create_task` | A `JOBS` entry (`kind="network"`) | `scheduled_runs` claim, 3 attempts, stale-running reclaim, keepalive (scheduler.py:16-22) |
| Base64/size/redirect handling | Raw httpx calls in the runner | `GitHubClient` methods + `_raise_for` | Error mapping and token hygiene already exist |
| Prisma parsing via the Prisma CLI | Node + engines in the api image | The pure subset parser (D-05) | This is the deliberate exception: the image is Python-only and the grammar subset is small and line-based |

**Key insight:** every hard part of B (scheduling, docs storage, search, history, comments, MCP reads, visibility) already exists; the phase adds a pure transformation and one writer.

## Storage decision (D-04)

| | `source = 'generated'` (migration 0023) — **recommended** | `source = 'repo'` under its own root (no migration) |
|---|---|---|
| Migration | Rebuild `doc_pages` (CHECK widened, `source` VARCHAR(8) → VARCHAR(16)) + create the state table | None (still need the state table → a migration anyway) |
| docs_sync | Untouched: `sync_repo_docs` selects `source == "repo"` only (docs_service.py:271) | **Breaks**: every docs sync archives repo pages not in the bundle (docs_service.py:360-369) unless the sync is changed to skip the root |
| Read-only rule | `_check_writable`: `source != 'team'` | Works, but the message says "Change it with a pull request" (to this repo) |
| UI | `isTeam` is already `source === 'team'` (DocView.tsx:483-484), so Edit/Archive/Restore vanish; add a "Generated" tag and meta line | Shows the "Repo" tag and "Synced from the repo" (DocView.tsx:272-275, 325) — wrong |
| MCP | `_author` → new label; `source` field says `generated` | `author: "Repo"` (tools/docs.py:38), misleading |
| Section rebuild on `OUTLINE_VERSION` | Extend `rebuild_team_sections` to `generated` | Repo sync rebuilds only bundle files: stale |

Since the state table forces a migration anyway, the "no migration" advantage disappears. **Recommend `source='generated'`.**

**Why the rebuild is needed and safe.** SQLite has no `ALTER … CHECK`; Alembic's batch `recreate="always"` copies the table. `doc_pages` has no triggers and no FTS (the FTS triggers are on `doc_sections`) [VERIFIED: alembic/versions/0013_docs.py:101-150, the triggers are `doc_page_versions_no_update/_no_delete` and `doc_sections_ai/_ad/_au`], but it is referenced by `doc_page_versions.page_id`, `doc_sections.page_id`, `doc_comments.page_id` (0013_docs.py:87,114,154). The probe ran the same `batch_alter_table("doc_pages", recreate="always")` with `drop_constraint` / `create_check_constraint` / `alter_column(type_=String(16))` over a parent with child rows and a child trigger: rows and ids kept, the CHECK became `source IN ('repo', 'team', 'generated')`, `ck_doc_pages_repo_visibility` kept (a `generated` + `lead` insert was refused), the child's `REFERENCES doc_pages (id)` intact, `PRAGMA foreign_key_check` empty, child trigger present [VERIFIED: scratchpad probe.py, SQLite 3.54.1, Alembic 1.20.1]. It works because migrations run with foreign keys off (alembic/env.py:67-72). The existing `ck_doc_pages_repo_visibility` CHECK (`source = 'team' OR visibility = 'team'`, doc.py:80-82) already forces a generated page to be team-visible, so it needs no change (and must keep its exact text for `alembic check`).

Model constants to change verbatim [VERIFIED: api/src/models/doc.py:49,72]: `source: Mapped[str] = mapped_column(String(8), nullable=False)` → `String(16)`; `CheckConstraint("source IN ('repo', 'team')", name="ck_doc_pages_source")` → `"source IN ('repo', 'team', 'generated')"`.

**Downgrade:** data-preserving without touching the append-only versions: `UPDATE doc_pages SET source='repo', archived_at=COALESCE(archived_at, <now>) WHERE source='generated'`, then narrow the CHECK and the type back, drop the state table. The old code then treats it as an archived repo page (read-only, hidden from the tree).

**Deploy safety:** the previous release never writes `generated`; widening a CHECK and a VARCHAR is compatible with it; the rebuild of ~100 rows holds the write lock briefly.

### Every docs path the generated page meets

| Path | Function | Behaviour needed |
|---|---|---|
| `GET /docs/tree`, MCP `list_docs` | `list_tree` (visible_clause, not archived) | Listed (team) — no change; MCP docstring names the new source/root |
| `GET /docs/pages/by-path/…`, MCP `get_doc` | `get_page` | Readable; `repo_relpath` only for `repo` (no link rewrite) — no change; MCP `_author` label for `generated` |
| `GET /docs/search`, search tools | `search_docs` | Searchable via its sections — no change |
| Versions list/get | `list_versions`, `get_version` | History works; UI `canRestore` already `source === 'team'` (VersionBanner.tsx:42) |
| Comments (all) | `add_comment` etc. | Allowed (any visible page; docs_service.py:1702-1722) — no change |
| Linked from / ticket doc links | `list_backlinks`, `resolve_doc_links` | Work by path — no change |
| `POST /docs/pages`, MCP `save_doc` create | `create_page` / `preview_save` → `check_team_path` | 422 `invalid_doc_path` under the generated root |
| `PUT /docs/pages/{id}`, MCP `save_doc` edit | `save_page` / `preview_save` → `_check_writable` | 409 `doc_read_only` with the generator's detail |
| archive / unarchive | `_set_archived` → `_check_writable` | 409 `doc_read_only` |
| docs sync | `sync_repo_docs` | Never sees it (selects `repo`) |
| outline rebuild | `rebuild_team_sections` | Must include `generated` |

`test_docs_visibility.py` sweeps lead-only pages; the generated page adds no new read *path*, but add a case asserting it is team-visible on every read path and refused on every write path (a member gets 403 on writes first, a lead 409).

## Common Pitfalls

### Pitfall 1: ELK layout by default in mermaid 12
**What goes wrong:** The first ER diagram downloads the ELK chunk (1.48 MB raw / 453 kB gzip).
**Why:** 12.0 made ELK the bundled default layout [CITED: newreleases.io mermaid@12.0.0 notes; VERIFIED: config.type.d.ts "Defaults to `elk`"].
**How to avoid:** `layout: 'dagre'` in `initialize`. **Warning sign:** an `elk-*.js` request in the network tab.

### Pitfall 2: New look and colours in 12
Without `look: 'classic'` and `theme: 'default'|'dark'`, ER uses `neo` + `redux-color`, which ignores the app's dark mode [VERIFIED: chunk-DSNLSHJZ.mjs ER section `"theme": "redux-color"`, `"look": "neo"`]. Top-level `initialize` keys win over the diagram defaults (siteConfigDelta is checked before defaultConfig, chunk-DSNLSHJZ.mjs:5136-5160).

### Pitfall 3: `secure` replaces the default list
`initialize({ secure: [...] })` overrides the default `['secure','securityLevel','startOnLoad','maxTextSize','suppressErrorRendering','maxEdges']` [VERIFIED: chunk-DSNLSHJZ.mjs:4684-4691]; always repeat those six.

### Pitfall 4: jsdom cannot render
`mermaid.render` throws `CSSStyleSheet is not defined` under jsdom [VERIFIED: probe]. Component tests: `vi.mock('mermaid', () => ({ default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: '<svg data-testid="mmd"/>' })) } }))` (vitest applies module mocks to dynamic `import()` too). A separate contract test may import the **real** mermaid and call `parse` (works under jsdom).

### Pitfall 5: re-render storms in editor previews
DocEditor's preview (features/EditDoc/DocEditor.tsx:607) re-renders the Markdown per keystroke; without a debounce and a stale-result guard every keystroke queues a render (mermaid serialises renders through its own queue, mermaid.core.mjs:1613-1660).

### Pitfall 6: 320 px shrink-to-fit
With the default `useMaxWidth: true` mermaid sets `max-width` and `width: 100%`, so a 40-entity ER becomes unreadably small on a phone. Use `useMaxWidth: false` and an `overflow-x: auto` box (DBV-01 asks for scrolling).

### Pitfall 7: anonymous quota on a shared IP
Without `GITHUB_TOKEN` the droplet's IP has 60 requests/hour shared with anything else on the box calling GitHub anonymously. Each check is 1 call when unchanged, 2 when changed; coalesce requests; the error code `github_rate_limited` shows on the status line; retries are capped at 3 per period.

### Pitfall 8: `GitHubClient.maybe` yields `None` without a token
All existing callers rely on that (the GitHub jobs are "not due" without a token, loop.py:166-167). Add `public()`; do not change `maybe()`.

### Pitfall 9: redirects
`follow_redirects=False`; a renamed repo answers 301 → `GitHubUnavailable` (github_client.py:214-232 maps any non-mapped status). Record it as an error; the lead fixes `DB_SCHEMA_REPO`.

### Pitfall 10: a team page at the generated path
A lead could create `generated/...` before the first run. Reserve the root in `check_team_path`, and make `write_generated_page` refuse (error `doc_path_taken`) instead of overwriting a non-generated page.

### Pitfall 11: Prisma multi-file schemas
Prisma supports a schema folder; planktonic today uses one file (`schema: 'prisma/schema.prisma'` in apps/api/prisma.config.ts) [VERIFIED: local clone ~/Developer/planktonic, Prisma 7.10.1 in pnpm-workspace.yaml]. A move to a folder would make the path 404 → error `schema_not_found`, last page kept. Document it; out of scope to support.

### Pitfall 12: Markdown injection from schema comments
`///` text goes into table cells. Escape `|` (else it splits the cell), `\`, `<`, `>`; collapse newlines; types/attributes/defaults go in code spans with a backtick run longer than any inside. Raw HTML would be dropped anyway (no rehype-raw), links follow the Markdown link rule (no `javascript:`), and MCP wraps the body in `untrusted()` (tools/docs.py:130).

### Pitfall 13: the push hook writes on every planktonic push
Only bump `request_seq` for the configured repo + branch and when `push_touches != "no"`; a no-op otherwise. The rest of `process_delivery` (branch snapshots) is unchanged; the default branch is already skipped there.

### Pitfall 14: `alembic check` drift
The model's CHECK text and VARCHAR length must equal the migration's exactly; keep `ck_doc_pages_repo_visibility` text unchanged.

## Code Examples

### Generated page shape (deterministic)
```markdown
# planktonic database schema

> Generated from [`apps/api/prisma/schema.prisma`](https://github.com/<repo>/blob/<sha>/apps/api/prisma/schema.prisma)
> at commit [`abc1234`](https://github.com/<repo>/commit/<sha>), 2026-11-20 14:03 UTC.
> Read-only: change the schema in planktonic; the tracker refreshes this page after a push.
> Database: postgresql · 9 models · 4 enums

## Diagram

```mermaid
erDiagram
    "User" ||--o{ "Message" : "author"
    "User" {
        String id PK
        String email UK
        Role role
    }
```

## Models

### User

Doc comment of the model. Table: `users`.

| Field | Type | Null | Attributes | Description |
|---|---|---|---|---|
| id | `String` | no | `@id @default(uuid(7)) @db.Uuid` | |
| messages | [`Message[]`](#message) | — | | |

Indexes: `@@index([createdAt])`

## Enums

### Role

| Value | Mapped to | Description |
|---|---|---|
| OWNER | | |
```
Empty state (no models, enums, types or views): the header block plus `No models yet in \`apps/api/prisma/schema.prisma\` at \`abc1234\`.` and no diagram.

Big schemas: if the full `erDiagram` exceeds ~45,000 characters, emit it without attribute blocks (entities and relationships only) and say so under the heading, so it stays under the 50,000 `maxTextSize`.

### Fixture schema for tests (proposed: `api/src/tests/fixtures/prisma/planktonic_sample.prisma`)
Derived from the draft's core (English, ~10 models), covering every grammar case:
```prisma
// Fixture: a slice of the planktonic draft (UL-125 era). Not the real schema.
generator client {
  provider = "prisma-client"
  output   = "../src/generated/prisma"
}

datasource db {
  provider = "postgresql"
}

/// A person who can sign in.
model User {
  id           String    @id @default(dbgenerated("uuidv7()")) @db.Uuid
  email        String    @unique
  name         String
  tz           String    @default("Europe/Moscow") // IANA zone
  tokenVersion Int       @default(0)
  telegramChat BigInt?   @unique @map("telegram_chat_id")
  createdAt    DateTime  @default(now()) @db.Timestamptz(6)
  memberships  WorkspaceMember[]
  messages     Message[] @relation("author")
  sessions     Session[]
  @@map("users")
}

model Session {
  id          String    @id @db.Uuid
  userId      String    @db.Uuid
  user        User      @relation(fields: [userId], references: [id], onDelete: Cascade)
  refreshHash String
  revokedAt   DateTime?
  @@index([userId, revokedAt])
}

model Workspace {
  id       String            @id @db.Uuid
  slug     String            @unique
  members  WorkspaceMember[]
  channels Channel[]
}

enum WorkspaceRole {
  OWNER
  ADMIN
  MEMBER @map("member")
  @@map("workspace_role")
}

model WorkspaceMember {
  workspaceId String        @db.Uuid
  userId      String        @db.Uuid
  role        WorkspaceRole @default(MEMBER)
  workspace   Workspace     @relation(fields: [workspaceId], references: [id])
  user        User          @relation(fields: [userId], references: [id])
  @@id([workspaceId, userId])
}

enum ChannelType {
  PUBLIC
  PRIVATE
  DM
}

model Channel {
  id          String      @id @db.Uuid
  workspaceId String      @db.Uuid
  workspace   Workspace   @relation(fields: [workspaceId], references: [id])
  type        ChannelType
  lastSeq     BigInt      @default(0)
  dmKey       String?     @unique
  messages    Message[]
}

/// One chat message. `seq` only on root messages.
model Message {
  id          String    @id @db.Uuid
  channelId   String    @db.Uuid
  channel     Channel   @relation(fields: [channelId], references: [id])
  authorId    String    @db.Uuid
  author      User      @relation("author", fields: [authorId], references: [id])
  clientMsgId String    @db.Uuid
  seq         BigInt?
  parentId    String?   @db.Uuid
  parent      Message?  @relation("thread", fields: [parentId], references: [id])
  replies     Message[] @relation("thread")
  body        String    @default("") // may contain // and "quotes|pipes"
  tasks       Task[]
  attachment  Attachment?
  embedding   Unsupported("vector(1536)")?
  @@unique([authorId, clientMsgId])
  @@index([channelId, seq(sort: Desc)])
}

model Attachment {
  fileId    String  @id @db.Uuid
  messageId String? @unique @db.Uuid
  message   Message? @relation(fields: [messageId], references: [id])
}

model Task {
  id       String    @id @db.Uuid
  number   Int
  pk       Int       // a field named like a mermaid key
  messages Message[] // implicit many-to-many with Message.tasks
  @@unique([number])
}

model end {          // a model named like a mermaid keyword
  id Int @id
}
```
Covers: doc comments, trailing `//` comments, `//` and `"`, `|` inside strings, `dbgenerated("…")` nested parens, `@db.*`, `@map`/`@@map`, enum `@map`/`@@map`, composite `@@id`, `@@unique`, `@@index` with `sort:`, optional and required FKs, a named 1-n (`author`), a self relation (`thread`), 1-1 (`Attachment.messageId @unique`), implicit m-n (`Task`↔`Message`), `Unsupported(...)?`, a field named `pk`, a model named `end`. Add a tiny second fixture for the empty state (generator + datasource only — the real planktonic file today, verbatim from the local clone). The draft's own `erDiagram` block (Russian labels, `Message |o--o{ Message`, `}o--o{`) is a good **UI** sample; it parsed under 12.2.0 this session; keep any committed sample short and English per CONTEXT ("do not commit it to the repo").

## UI Considerations

| State | Behaviour |
|---|---|
| Loading | A box of fixed min-height (~120 px) with "Rendering diagram…" and `aria-busy="true"`, so the page does not jump |
| Rendered | `<div role="img" aria-label="Diagram">` (or `figure` + visually hidden caption), SVG inside, `overflow-x: auto`; mermaid adds `aria-roledescription` on the SVG |
| Source copyable | Under the diagram a small "Show source" `<details>` with the original `<pre>` (keeps copy/paste, Ctrl-F and screen-reader access to the text) |
| Parse error | The original code block (the existing `MdPre` output) + a secondary note "Diagram could not be rendered." |
| Chunk load error | Same fallback + "Diagram could not be loaded. Reload the page to try again." (no auto-reload) |
| Too long (> 50,000 chars) | Fallback + "This diagram is too large to draw." |
| Dark mode | `theme: 'dark'` when the antd `colorBgContainer` is dark (light `#ffffff`, dark `#2e2e2e` from themeConfig.ts); re-render on toggle |
| 320 px | `useMaxWidth: false` + the scroll box; the page itself must not scroll sideways (check with the AppShell) |
| Very wide diagrams | Horizontal scroll inside the box; no zoom/pan in this phase |
| Old browsers (Safari < 17.4) | Mermaid 12 targets ES2024 [CITED: release notes]; a runtime error lands in the fallback |
| Generated page meta | A "Generated" tag (instead of "Repo") and "Generated from planktonic {time}" instead of "Synced from the repo …" (DocView.tsx:272-275, 325); no Edit/Archive/Restore (already gated on `source === 'team'`) |
| Docs tree | `buildTree.ts` GROUP_LABELS gains `generated: 'Generated'` (or the planner's root) |
| `/github` Status card | A "DB schema:" line after Telegram (on/off; last result with short commit and relative time; error code in words; "checking…" while a request is pending) and a **Resync schema** button for the lead, disabled while pending |
| Jobs card | `jobCopy.ts` gains `{ job: 'db_schema_refresh', name: 'DB schema refresh', schedule: 'nightly, after a planktonic push to the schema, and on Resync' }` |

Dark detection must not import `app/` from `shared/ui`; derive it from the antd token the Markdown already reads (`theme.useToken()`), via a pure `isDarkColor(hex)` helper. `ThemeContext` would throw in the existing Markdown tests, which render without a provider (Markdown.test.tsx renders inside `MemoryRouter` only).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| mermaid 11: dagre layout, classic look | mermaid 12: ELK default, `neo` look, `redux-color` theme | 12.0.0 (2026-09-10) | Set `layout`, `look`, `theme` explicitly |
| `flowchart.htmlLabels` | root `htmlLabels` "takes precedence over any diagram-specific settings" | 11.x/12.x | Use the root key |
| `defaultRenderer` | removed; use `layout` | 12.0.0 | Do not set it |

**Deprecated/outdated:** `mermaid.init`, `mermaid.contentLoaded`, `startOnLoad: true` for SPA use; `securityLevel: 'loose'`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Push payload `commits[].added/modified/removed` list every changed file of each commit (no per-commit truncation documented in the part of the docs read) | Pattern 7 | A schema change hidden in a huge commit would wait for the nightly check (bounded staleness ≤ 24 h) |
| A2 | The org webhook already delivers planktonic `push` events to production (CONTEXT says so; not checked) | Pattern 7 | Only nightly + Resync refresh; detectable in `/github` Deliveries |
| A3 | Production has `GITHUB_TOKEN` set (registration depends on it) | Pitfall 7 | Anonymous 60/h shared quota; still works, errors visible |
| A4 | `npm install --before=<date>` resolves transitive versions as of that date even with an existing lockfile | Installation | A too-young transitive (e.g. dompurify 3.4.18) could sneak in; mitigated by `npm ls` check |
| A5 | Mermaid 12.2.0 ER renders correctly in real browsers with `layout:'dagre'`, `look:'classic'` (parse verified; render not, jsdom cannot) | Pattern 3 | Visual issues found in UAT; config tweak only |
| A6 | Team browsers meet Safari 17.4 / modern Chrome (mermaid 12 target) | UI Considerations | Older iPhones see the code block |
| A7 | React `useId()` output is not a valid CSS id selector for mermaid | Anti-patterns | None if the counter is used anyway |
| A8 | planktonic keeps a single-file schema at the configured path | Pitfall 11 | 404 → error shown, page kept |

## Open Questions (RESOLVED)

All resolved in 11-CONTEXT.md D-12..D-18.

1. RESOLVED (D-12): **Page path.** CONTEXT suggests `planktonic/schema`; recommendation: a reserved root `generated/` with `generated/db-schema` (title "planktonic DB schema"), reserved in `check_team_path` like `REPO_ROOTS`. Alternative: `product/db-schema/generated` next to the draft (better discoverability, but only the exact path can be reserved). Planner picks; both are one constant.
2. RESOLVED (D-13): **Mermaid in tickets and comments too?** Recommendation: yes, one rule in `MdPre` for every mode (lazy, strict). Test one comment-mode case.
3. RESOLVED (D-15): **Env key names.** Recommendation: `DB_SCHEMA_REPO` (default `ulbi-project-group-12/planktonic`; empty = feature off), `DB_SCHEMA_BRANCH` (default empty = the repo's default branch), `DB_SCHEMA_PATH` (default `apps/api/prisma/schema.prisma`); validators like `GITHUB_HOOK_SCOPE` (`_REPO_RE`, a relative path of `[A-Za-z0-9._-]` segments, no `..`, ≤ 255; a branch through `_quote_ref` rules). Also update the `GITHUB_TOKEN` comment in config.py:204-208 ("Empty means the tracker never calls GitHub" stops being true).
4. RESOLVED (D-16): **Resync route shape.** Recommendation: its own route `POST /api/v1/github/schema/resync` → 202 with the schema status block (lead only; 409 `db_schema_off` when `DB_SCHEMA_REPO` is empty); the status block goes into `GET /github/status` as `schema {...}`. One OpenAPI change, one codegen.
5. RESOLVED (D-17): **A CLI helper.** Optional but useful for UAT while planktonic has no models: `python -m src.cli db-schema-preview --file <path>` (pure, prints Markdown, no DB) and `db-schema-refresh` (runs the runner once). Planner decides.
6. RESOLVED (D-18): **Caps.** File 512 KB (D-05) before decoding; diagram source 50,000 characters (mermaid default, D-06); generated body has no team-page cap (`DOC_BODY_MAX` 200,000 applies to team writes only) — consider refusing a generated body over ~1,000,000 characters as `schema_too_large`.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Node.js | UI build/tests, mermaid install (engines ≥ 22.12) | ✓ | v26.13.0 local; 22.x in CI/Docker | — |
| npm registry | installing mermaid | ✓ | — | — |
| Python venv (api) | parser, tests | ✓ | api/.venv (Alembic 1.20.1, SQLAlchemy 2.0.55) | — |
| SQLite | migration | ✓ | 3.54.1 (Python's) | — |
| uv / uvx | ruff 0.17.2 | ✓ | ~/.local/bin | — |
| GitHub API from the droplet | the worker fetch | assumed ✓ (other GitHub jobs run) | — | Status shows the error; page kept |
| Docker | local stack (optional) | ✓ | — | run uvicorn/worker from the venv |

No blocking gaps.

## Validation Architecture

(`workflow.nyquist_validation` is `false` in `.planning/config.json`; included because the orchestrator asked for it.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (api); Vitest 4 + jsdom + Testing Library (ui) |
| Config file | `api/pyproject.toml` (`testpaths = ["src/tests"]`); `ui/vitest.config.ts` |
| Quick run | `cd api && .venv/bin/python -m pytest -q src/tests/test_prisma_schema.py src/tests/test_schema_doc.py` · `npm --prefix ui test -- Mermaid` |
| Full suite | `cd api && .venv/bin/python -m pytest -q` and `npm --prefix ui test` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DBV-01 | fence → MermaidBlock; strict config passed; parse error → code block + note; load error → note; size cap; dark theme on dark token; ids unique; tickets/comments mode too | unit (mocked mermaid) | `npm --prefix ui test -- MermaidBlock Markdown` | ❌ `ui/src/shared/ui/Markdown/MermaidBlock.test.tsx` |
| DBV-01 | lazy chunk, no eval in build | build check | `npm --prefix ui run build && ! grep -lE "new Function\(|[^.a-zA-Z_\$]eval\(" ui/dist/assets/*.js` (expect only the guarded `Function("return this")`) | ❌ (script or plan step) |
| DBV-02 | parser grammar cases; deterministic output; golden file; empty state; escaping table rows | unit (pure) | `cd api && .venv/bin/python -m pytest -q src/tests/test_prisma_schema.py src/tests/test_schema_doc.py` | ❌ both + `src/tests/fixtures/prisma/` |
| DBV-02 | the golden `erDiagram` parses with the real mermaid 12.2.0 | contract (real mermaid under jsdom) | `npm --prefix ui test -- schemaDiagram.contract` | ❌ `ui/src/shared/ui/Markdown/schemaDiagram.contract.test.ts` (reads the api golden file, like docAnchor.cases.json is shared) |
| DBV-03 | push touches / no / unknown; wrong repo or branch ignored; request coalescing | unit + service | `cd api && .venv/bin/python -m pytest -q src/tests/test_db_schema_refresh.py -k push` | ❌ |
| DBV-03 | runner: unchanged writes nothing; changed writes one version; failure keeps the page and records the code; too large; not found; rate limited; anonymous sends no Authorization; no session during the fetch | integration (httpx.MockTransport, `github_helpers.py`) | `cd api && .venv/bin/python -m pytest -q src/tests/test_db_schema_refresh.py` | ❌ |
| DBV-03 | JOBS registry + jobs view list the new job with its `needs` | integration | `cd api && .venv/bin/python -m pytest -q src/tests/test_github_status.py` | ✅ extend |
| DBV-03 | `GitHubClient` new methods: quoting, size check, base64, errors | unit | `cd api && .venv/bin/python -m pytest -q src/tests/test_github_client.py` | ✅ extend |
| DBV-04 | migration 0023: rows/ids kept, FK check empty, all triggers present, CHECK widened, `generated`+`lead` refused, downgrade round trip | migration | `cd api && .venv/bin/python -m pytest -q src/tests/test_migrations.py -k 0023` | ✅ extend |
| DBV-04 | read-only on REST PUT/archive/unarchive/create-under-root and MCP `save_doc` (409/422); team-visible on tree/get/search/MCP; comments work; outline rebuild includes it | integration | `cd api && .venv/bin/python -m pytest -q src/tests/test_docs_generated.py src/tests/test_docs_visibility.py src/tests/test_mcp_docs.py` | ❌ new + ✅ extend |
| DBV-04 | lead-only Resync (member 403 first), 202 + status block; status block in `GET /github/status` | integration | `cd api && .venv/bin/python -m pytest -q src/tests/test_github_status.py src/tests/test_authz_matrix.py src/tests/test_forced_change.py` | ✅ extend (route matrices) |
| DBV-04 | DocView generated tag/meta; StatusCard schema line + Resync | unit | `npm --prefix ui test -- DocView GitHubPage StatusCard` | ✅ extend |
| DBV-05 | draft-style diagram renders in a team page (mocked) | unit | covered by MermaidBlock tests | — |
| DBV-06 | contract drift; lint; types; migrations | CI-equivalent | `cd api && .venv/bin/python -m src.export_openapi openapi.json && cd .. && npm --prefix ui run codegen && git diff --exit-code`; `cd api && uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .`; `cd api && .venv/bin/alembic upgrade head && .venv/bin/alembic check`; `cd ui && npx tsc -b && npx eslint .`; `npm --prefix ui run build` | ✅ |
| DBV-06 | layering: parser/generator pure; only `docs_service` writes generated pages; services import no HTTP client | unit | `cd api && .venv/bin/python -m pytest -q src/tests/test_layering.py` | ✅ extend |
| DBV-06 | 320 px, dark mode, real render, Resync on /github | manual UAT | built-in browser | — |

### Sampling Rate
- **Per task commit:** the quick commands for the touched area.
- **Per wave merge:** full api suite + full ui suite.
- **Phase gate:** full suites, ruff, `tsc -b`, eslint, build, `alembic check`, contract diff, before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `api/src/tests/fixtures/prisma/planktonic_sample.prisma`, `empty.prisma`, `planktonic_sample.expected.md` (golden)
- [ ] `api/src/tests/test_prisma_schema.py`, `test_schema_doc.py`, `test_db_schema_refresh.py`, `test_docs_generated.py`
- [ ] `ui/src/shared/ui/Markdown/MermaidBlock.test.tsx`, `schemaDiagram.contract.test.ts`
- [ ] Install: `cd ui && npm install --save-exact mermaid@12.2.0 --before=2026-10-31`

## Security Domain

### Applicable ASVS Categories (Level 1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (no new auth) | — |
| V3 Session Management | no | — |
| V4 Access Control | yes | `require_lead(actor)` first in `db_schema_service.request_refresh` and the status read; generated page writes refused in `docs_service` (409), creation under the root refused (422); visibility via `visible_clause` unchanged; route added to `test_authz_matrix.py` / `test_forced_change.py` |
| V5 Input Validation | yes | Schema text from GitHub is untrusted: size cap before decode, strict UTF-8, linear parser, Markdown escaping, MCP `untrusted()`; env keys validated at start; repo/path/sha validated before building URLs |
| V6 Cryptography | no | — |
| V12/V13 (files, API) | yes | `follow_redirects=False`; base64 size checked; no URL or token logged (httpx logger at WARNING) |
| V14 Configuration | yes | CSP unchanged (`script-src 'self'`, no `unsafe-eval`) — verified by grep of the built bundle |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| XSS through a mermaid fence in a member's comment or a schema `///` comment | Tampering / Elevation | `securityLevel: 'strict'` (DOMPurify on output), `htmlLabels: false`, extended `secure` list, `suppressErrorRendering`, insert only mermaid's returned SVG; CSP blocks inline scripts anyway |
| Directive override (`%%{init: {"securityLevel":"loose"}}%%`) | Tampering | `securityLevel` is a default secure key; `sanitize()` deletes it (chunk-DSNLSHJZ.mjs:5221-5230) |
| CSP weakening to make mermaid work | Elevation | Not needed (no eval / `new Function` in the build; sandbox mode avoided) |
| Huge or hostile `schema.prisma` (DoS) | DoS | 512 KB cap from `size` before decode; linear scanner (no nested regex quantifiers); diagram fallback over 45k chars |
| Prompt injection via schema comments over MCP | Tampering | `get_doc` already wraps title, headings and body in `untrusted()` |
| SSRF / path tampering in GitHub URLs | Tampering | Repo from validated env only, `_REPO_RE`, segment quoting, `_check_sha`, fixed `api.github.com` base |
| Token leak in logs | Information disclosure | Errors carry code + status only (github_client.py:59-72); anonymous mode sends no header |
| Quota exhaustion by repeated Resync | DoS | Requests coalesce (`request_seq` vs `handled_seq`); button disabled while pending; ≤ 3 attempts per period |
| Overwriting a team page | Tampering | `write_generated_page` refuses non-generated rows at the path; root reserved |
| Migration breaks docs FKs | Integrity | Rebuild with FKs off + `PRAGMA foreign_key_check` assertion in `test_migrations.py` |

## Docs to change (DBV-06)

- **ADR 0029** (next number; `docs/adr/` ends at 0028 [VERIFIED: ls docs/adr]): "DB schema view: mermaid diagrams in Docs and a generated read-only schema page". Records: the mermaid dependency (pin, lazy chunk, strict config, no CSP change, evidence); `doc_pages.source = 'generated'` and the **batch rebuild of a referenced table** (deviation from the "notifications only" batch rule in `_docs/MIGRATIONS.md`:120); anonymous GitHub reads (the tracker now calls GitHub without a token, for one public file); push-triggered refresh through the existing inbox and a network job. Add its case to `ui/src/shared/lib/docAnchor.cases.json` (`test_every_bundled_file_has_a_case`, test_doc_outline.py:61-67) and a row in `docs/adr/README.md`.
- **docs/ARCHITECTURE.md:** a Components row (DB schema view), the data model (`doc_pages.source` values, the state table), **flow 32** "DB schema page: push, nightly, Resync → fetch → generate → page" (flows end at 31, ARCHITECTURE.md:351), **rule 37** (the generated page is written only by `docs_service.write_generated_page` from the worker's `db_schema_refresh` job; no network in a transaction; read-only on every write path) (rules end at 36, ARCHITECTURE.md:435), Known gaps (multi-file Prisma schemas; Safari < 17.4 shows code).
- **CLAUDE.md:** Docs bullet (third source), GitHub bullet (anonymous contents reads, the new route and status block), Worker bullet (new JOBS entry), migrations list (`0023`; next `0024`), Key file paths rows, env key names, MCP `list_docs` source values.
- **deploy/README.md "GitHub":** the three env keys (names only), what the DB schema line means, Resync, the rate-limit note, the planktonic push requirement.
- **_docs/MIGRATIONS.md:** the `0023` row and the batch note extended to `doc_pages` with its three conditions.
- **CHANGELOG.md:** "Unreleased — Phase 11: DB Schema View (migration 0023; MCP 37 of 37)".
- **.env.example:** the three keys, commented.
- MCP docstrings (`list_docs`, `get_doc`) mention the `generated` source; `_docs/MCP-SETUP.md` optional sentence (no tool change, `test_mcp_setup_doc.py` unaffected).

## Proposed plan breakdown (tracer-first)

| Plan | Wave | Scope | Depends on |
|---|---|---|---|
| 11-01 | 1 | **Mermaid in Markdown (A):** install pin; `mermaidLoader.ts`, `MermaidBlock.tsx`, `isDarkColor`; `MdPre` hook (all modes); CSS for the box; tests with mocked mermaid; build + no-eval grep; nginx untouched | — |
| 11-02 | 1 | **Pure parser + generator:** `core/prisma_schema.py`, `core/schema_doc.py` (`GENERATOR_VERSION`), fixtures + golden, determinism and escaping tests, layering purity test | — |
| 11-03 | 1 | **Storage:** migration `0023_db_schema.py` (doc_pages rebuild + `db_schema_state`), model changes, `docs_service.write_generated_page`, per-source read-only detail, reserved root, outline rebuild includes generated, MCP `_author`/docstrings, migration + read-only/visibility tests | — |
| 11-04 | 2 | **Fetch and refresh:** `GitHubClient` anonymous mode + `latest_commit_for_path` + `get_file`; config keys + validators; `push_touches` + `process_delivery` hook; `db_schema_service` (state, request, note_push, status); runner + `db_schema_refresh` JOBS entry + `needs`; MockTransport tests | 11-02, 11-03 |
| 11-05 | 3 | **Lead surface:** `POST /github/schema/resync` (202), `schema` block in `GET /github/status`, authz/forced-change matrices, OpenAPI export + codegen; UI StatusCard line + Resync, jobCopy, DocView generated tag/meta, buildTree label, error copy; the real-mermaid contract test on the golden diagram | 11-01, 11-04 |
| 11-06 | 4 | **Docs + gate + UAT:** ADR 0029, ARCHITECTURE flow 32 / rule 37, CLAUDE.md, deploy/README, MIGRATIONS, CHANGELOG, .env.example, docAnchor case; full suites, ruff, tsc, eslint, build, alembic check, contract diff; human UAT (320 px, dark, draft page diagram, generated page from the fixture on a dev DB, Resync) | all |

11-01 is the tracer for A (visible value with no backend change: the lead can paste `product/db-schema` after it ships); 11-02 → 11-04 is the tracer for B.

## Sources

### Primary (HIGH confidence)
- Context7 `/mermaid-js/mermaid/mermaid_12.3.0` — `mermaid.render`, `RenderResult.bindFunctions`, `parse`/`suppressErrors`, `securityLevel` values, secure keys, ER syntax (cardinality, attributes, keys, comments, quoted names, aliases)
- Context7 `/prisma/web` — relations (`@relation` fields/references, 1-1, implicit m-n), native types, `Unsupported`, `///` doc comments, composite `type`
- npm registry — `npm view mermaid time|dist-tags|engines|dependencies`; `gsd-tools package-legitimacy check`
- Probes this session (scratchpad): Vite 7.3.2 build of a lazy `import('mermaid')` (chunk sizes, no eval/new Function); real `mermaid.parse` under jsdom on ER edge cases; Alembic batch rebuild of a referenced `doc_pages` table
- Repo files read this session: `ui/src/shared/ui/Markdown/Markdown.tsx`, `ui/nginx.conf`, `ui/vite.config.ts`, `ui/package.json`, `ui/src/app/providers/ThemeProvider/*`, `ui/src/shared/lib/lazyWithRetry.ts`, `ui/src/widgets/DocView/DocView.tsx`, `ui/src/entities/Doc/lib/buildTree.ts`, `ui/src/widgets/GitHubStatus/jobCopy.ts`, `api/src/models/doc.py`, `api/alembic/versions/0013_docs.py`, `api/alembic/env.py`, `api/src/services/docs_service.py`, `api/src/core/doc_outline.py`, `api/src/integrations/github_client.py`, `api/src/services/github_parser.py`, `api/src/services/github_service.py`, `api/src/worker/{scheduler,loop,inbox,jobs,runners}.py`, `api/src/api/v1/github.py`, `api/src/mcp_server/tools/docs.py`, `api/src/core/config.py`, `_docs/MIGRATIONS.md`, the planktonic local clone's `schema.prisma` and `prisma.config.ts`, the draft review

### Secondary (MEDIUM confidence)
- docs.github.com: REST contents, list commits, rate limits, push webhook payload, fine-grained PAT public read
- newreleases.io mirror of the mermaid 12.0.0 release notes (ELK default, look/theme changes, ES2024/Safari 17.4, Node 22.12)

### Tertiary (LOW confidence)
- none relied upon

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — registry dates, engines, transitive tree and build output checked
- Architecture: HIGH — every seam read in code; migration mechanics probed
- Pitfalls: HIGH for mermaid (probed) and storage (probed); MEDIUM for GitHub (docs, not live calls)

**Research date:** 2026-11-14
**Valid until:** 2026-12-14 for the code seams; re-check the mermaid pin if planning slips past ~2026-11-17 (12.3.0 becomes eligible then; staying on 12.2.0 is still fine).
