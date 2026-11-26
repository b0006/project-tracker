---
phase: 11-db-schema-view
reviewed: 2026-11-14T12:00:00Z
depth: standard
files_reviewed: 33
files_reviewed_list:
  - api/alembic/versions/0023_db_schema.py
  - api/src/core/config.py
  - api/src/core/doc_outline.py
  - api/src/core/errors.py
  - api/src/core/prisma_schema.py
  - api/src/core/schema_doc.py
  - api/src/integrations/github_client.py
  - api/src/mcp_server/tools/docs.py
  - api/src/models/db_schema.py
  - api/src/models/doc.py
  - api/src/schemas/github.py
  - api/src/api/v1/github.py
  - api/src/services/db_schema_service.py
  - api/src/services/docs_service.py
  - api/src/services/github_parser.py
  - api/src/services/github_service.py
  - api/src/worker/jobs.py
  - api/src/worker/runners.py
  - api/src/worker/scheduler.py
  - api/src/cli.py
  - ui/src/shared/ui/Markdown/Markdown.tsx
  - ui/src/shared/ui/Markdown/MermaidBlock.tsx
  - ui/src/shared/ui/Markdown/mermaidLoader.ts
  - ui/src/shared/ui/Markdown/Markdown.css
  - ui/src/widgets/GitHubStatus/StatusCard.tsx
  - ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx
  - ui/src/widgets/DocView/DocView.tsx
  - ui/src/features/DocHistory/DocHistoryDrawer.tsx
  - ui/src/features/DocHistory/VersionBanner.tsx
  - ui/src/entities/Doc/
  - ui/src/shared/lib/docAnchor.ts
  - ui/src/features/EditDoc/docForm.ts
  - ui/package.json
findings:
  critical: 0
  warning: 4
  info: 7
  total: 11
  necessity: 1
status: issues_found
---

# Phase 11: Code Review Report

**Reviewed:** 2026-11-14T12:00:00Z
**Depth:** standard
**Files Reviewed:** 33 (the non-test source of `git diff fc16422b..HEAD`; the generated client and the lockfile delta were checked only for the mermaid pin and its install scripts)
**Status:** issues_found

## Summary

The review covered the mermaid renderer, the Prisma parser and page generator, migration 0023, the read-only rule on every docs write path, the worker refresh, the GitHub client, the Resync route, the status block and the UI.

**What holds up (checked against the code, not just assumed):**

- **Mermaid security.** The `secure` list does what it claims. mermaid 12.2.0's own `sanitize` (`chunk-DSNLSHJZ.mjs:5221`) removes every secure key, at every level, from `%%{init}%%` directives and front matter. `sanitizeDirective` also limits `themeVariables` to `[\d "#%(),.;A-Za-z]`. In `strict` mode the SVG always goes through DOMPurify (`mermaid.core.mjs:1391`) before `dangerouslySetInnerHTML`. No XSS path was found.
- **Prisma parser.** It is linear. Every regex is anchored, and the scanners always move forward. No input was found that makes it raise.
- **GitHub fetch.**
  - The size cap is checked before the base64 decode.
  - Repo, branch and path come only from validated settings. Path segments are quoted, and the contents `ref` is the sha GitHub just returned. Push payloads are only compared with settings, never used to build a request.
  - No session is open during a GitHub call, and the error text is the code only.
- **Migration 0023.** Every CHECK, the UNIQUE, the indexes and the child FKs survive the rebuild. I confirmed this by running `alembic upgrade head` on a scratch DB and dumping the `doc_pages` DDL.
- **Read-only rule.** Every REST and MCP docs write goes through `_check_writable` or `check_team_path`.
- **Resync route.** The order is right: `require_lead`, then 409, then pending, then 429.

**What is wrong:**

- **WR-01:** a failed check that has no error code can leave a request pending until the next successful nightly check. While it is pending, Resync changes nothing and the button stays disabled.
- **WR-02:** mermaid's render ids can collide with Docs heading anchors. mermaid then deletes the matching heading from the DOM behind React's back.
- **WR-03:** the generated `erDiagram` fails to parse when an enum is named pk, fk or uk (any case). I reproduced this against the bundled ER parser.
- **WR-04:** `layout` and `look` are not secure keys, so a diagram's own directive can undo the ADR's pinned dagre and classic look.

Necessity: the rubric was read. There is one finding (IN-05).

## Warnings

### WR-01: A failed check with no error code leaves the request pending until the next good nightly check; Resync can't clear it

**File:** `api/src/worker/runners.py:765-767`, `api/src/worker/scheduler.py:282-288`, `api/src/services/db_schema_service.py:178-179`, `ui/src/widgets/GitHubStatus/StatusCard.tsx` (`DbSchemaLine`, `disabled={!schema.enabled || schema.pending}`)

**Issue:** `refresh_db_schema` marks the request handled only for coded failures. When `_db_schema_code(exc)` is `None`, it re-raises without calling `record_error`, so `handled_seq` stays below `request_seq`. Examples: `sqlite3.OperationalError: database is locked` in `finish_check` under write load, the `ValueError` guard in `write_generated_page`, or any bug in the renderer.

What follows:

1. The `r:<seq>` period is retried at most `MAX_ATTEMPTS` (3) times, 60 s apart, and then never again.
2. `pending()` stays true:
   - `bump` adds nothing, so later pushes are dropped.
   - `request_refresh` answers 202 "as it is" and asks for nothing.
   - The UI disables **Resync schema**.
3. Only a successful nightly `n:` run, or `db-schema-refresh` from the CLI, moves `handled_seq` forward. If the nightly run hits the same fault, it stays stuck for days. Meanwhile the status line keeps saying "checking for changes…".

**Fix:** Always mark the request handled. One way: in `refresh_db_schema`, record a generic code before re-raising an uncoded exception, so the request is spent:

```python
    except Exception as exc:
        code = _db_schema_code(exc)
        if code is None:
            try:
                async with session_factory() as db:
                    await db_schema_service.record_error(db, plan=plan, code="github_unavailable", now=now)
                    await db.commit()
            finally:
                raise
```

A dedicated `internal_error` code in `ERROR_CODES`, the `DbSchemaStatus` Literal and the UI copy would be clearer than `github_unavailable`. Another option is to let `request_refresh` re-bump a request whose `requested_at` is older than a few minutes.

### WR-02: mermaid render ids (`mmd-N`) can collide with Docs heading anchors; mermaid then deletes the React-owned heading

**File:** `ui/src/shared/ui/Markdown/mermaidLoader.ts:132`, `ui/src/shared/ui/Markdown/MermaidBlock.tsx:49`

**Issue:** In Docs mode (`rehypeHeadingIds`) a heading's id is its bare slug, with no `user-content-` prefix. `slugify("mmd 3")` gives `mmd-3`, and `slugify("dmmd 3")` gives `dmmd-3`.

Before drawing, `mermaid.render(id, …)` runs `removeExistingElements(document, id, "d" + id, "i" + id)` (`mermaid.core.mjs`, `renderDiagram`), which calls `document.getElementById(id)?.remove()` on the whole document. So a heading whose slug equals the next counter value is removed from the DOM without React knowing. A later re-render or unmount of that page (for example, navigating away) can then throw `NotFoundError: Failed to execute 'removeChild'` and take down the view.

After that, the injected SVG carries `id="mmd-N"` too, so links to that heading's anchor go to the diagram, and the `#mmd-N …` rules in the SVG's `<style>` apply to whichever element holds the id.

This needs a lead-written heading such as "MMD 1", "mmd-2" or "DMMD 3", so it is unlikely but deterministic.

**Fix:** Use an id that the slugger can never produce. Slugs are lower-cased, so any upper-case letter is enough:

```ts
export const nextDiagramId = (): string => `mermaidSvg-${++counter}` // slugs are lower-case: no anchor can equal it
```

Add a test that renders a Docs page with a heading "mmd 1" next to a diagram.

### WR-03: The generated `erDiagram` fails to parse when a field's enum type is named pk, fk or uk (any case)

**File:** `api/src/core/schema_doc.py:232-237`

**Issue:** The generator protects field **names** that equal pk, fk or uk (it adds `_`), but not field **types**. In mermaid's ER lexer, block state rule 23, `/\b((?:PK)|(?:FK)|(?:UK))\b/i`, comes before `ATTRIBUTE_WORD`, so a type token `Uk`, `PK` or `fk` is read as a key marker and the whole diagram is a parse error.

I checked this against the bundled parser (`erDiagram-KYQIGQAA.mjs`):

- `"User" { Uk country }` → `Parse error on line 2`
- `"User" { Role country }` → `ok`

A schema with `enum UK { … }` or `enum Pk` (plausible for a country or locale enum) is valid Prisma, but every viewer gets the "Diagram could not be rendered." fallback. The module docstring claims the diagram is mermaid-safe.

**Fix:** Apply the same suffix to types, and add a golden case for it:

```python
type_name = "Unsupported" if f.unsupported else f.type
if type_name.lower() in _KEY_NAMES:
    type_name += "_"
if f.list:
    type_name += "[]"
```

Bump `GENERATOR_VERSION`, since the output changes.

### WR-04: `layout` and `look` are not secure keys, so a diagram's directive undoes the pinned dagre and classic look

**File:** `ui/src/shared/ui/Markdown/mermaidLoader.ts:22-33, 42-43`

**Issue:** ADR 0029 and D-13 pin `layout: 'dagre'` and `look: 'classic'` ("ELK is emitted but never requested"; `neo` "ignores the theme"). But `SECURE_KEYS` leaves both keys out, and mermaid's `sanitizeDirective` allows any known config key. So anything a member writes can override them:

- A comment, ticket, daily or doc with `%%{init: {"layout": "elk"}}%%` (or the `flowchart-elk` header, whose detector sets `config.layout = "elk"`) makes every reader download the ELK chunk (about 450 kB gzip, `elkLayoutLoaders` in `chunk-EJLWFMJV.mjs:65`).
- `look: "neo"` or `look: "handDrawn"` gives a diagram that ignores the dark theme (unreadable on dark), and `handDrawn` pulls in roughjs.

This is not XSS, but the configuration the ADR treats as fixed can be changed by the people writing diagrams.

**Fix:** Add `'layout'` and `'look'` to `SECURE_KEYS`, keeping the six mermaid defaults. Optionally treat a `flowchart-elk` header as a render failure. Update the contract test.

## Info

### IN-01: `github_token_rejected` is recorded and shown as "GitHub refused the server token" when there is no token

**File:** `api/src/worker/runners.py:732`, `ui/src/widgets/GitHubStatus/StatusCard.tsx:143`

**Issue:** Without `GITHUB_TOKEN`, a 403 from GitHub that is not a rate limit (`GitHubForbidden`: access blocked, a repo disabled for a DMCA notice, abuse detection) maps to `github_token_rejected`. The lead then reads "GitHub refused the server token" on a server that has no token.

**Fix:** Map `GitHubForbidden` to `github_unavailable` when the client is anonymous. Or word the copy "GitHub refused the request".

### IN-02: `doc_too_long` is reported as `schema_too_large` ("the schema file is over 512 KB")

**File:** `api/src/worker/runners.py:738-739`, `ui/src/widgets/GitHubStatus/StatusCard.tsx:139`

**Issue:** A schema under 512 KB can still render to more than 1,000,000 characters. `md_cell` expands `&` into `&amp;` and `<` into `&lt;`, and each field appears in both the table and the diagram. A doc-comment-heavy file near the cap can get there. The lead is then told the file is over 512 KB when it is not.

**Fix:** Either add a separate code (`schema_page_too_long`) with its own copy, or reword the copy to "the schema is too large to show".

### IN-03: The `github_rate_limited` copy says "it tries again tonight", but the scheduler retries within minutes

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:141`, `api/src/worker/scheduler.py:70-71`

**Issue:** A rate-limited `n:` run is `failed`, so it is retried twice more, `RETRY_AFTER` (60 s) apart. A push or a Resync also triggers a run. The copy is wrong, and the two quick retries spend anonymous quota inside the same rate-limit hour.

**Fix:** Say "it tries again later". Optionally skip the retries for a run whose recorded code is `github_rate_limited`.

### IN-04: `md_paragraph` does not stop a leading number from starting an ordered list

**File:** `api/src/core/schema_doc.py:86-92`

**Issue:** The docstring says the text "can never start a heading, a list, …". But `out[0].isalnum()` is true for digits, so a doc comment `/// 1. Primary account` renders as an `<ol>`. Harmless, but it contradicts the stated contract.

**Fix:** Escape the dot or paren after a leading digit run (`re.sub(r"^(\d+)([.)])", r"\1\\\2", out)`).

### IN-05: Impossible-state guard: an existing generated page without a version (and it is handled wrongly anyway)

**File:** `api/src/services/docs_service.py:436-473`, `api/src/services/db_schema_service.py:219`
**Category:** necessity

**Issue:** The state cannot occur:

- `write_generated_page` inserts the page and its version 1 in the same flush.
- `doc_page_versions` rows cannot be deleted (append-only triggers, migration 0013).
- The 0023 downgrade and upgrade keep versions.

So `begin_check`'s `page.current_version > 0` check and the `current is None` branch for an existing page never run.

If such a page did exist, the branch would also be wrong. `outcome` starts as `"unchanged"`, and the `current is not None` guard stops it from becoming `"updated"`. The function then returns at line 473 before `db.flush()` and `_rebuild_sections`: a version is added but its sections are never built.

**Fix:** Drop the `current_version > 0` clause and the special case. Or, if it is kept as defence, set `outcome = "updated"` whenever `changed` is true.

### IN-06: The `doc_read_only` UI copy says "maintained in the repo" for generated pages

**File:** `ui/src/shared/api/getErrorCode.ts:91`

**Issue:** The UI maps the error code to fixed copy and ignores the server's `GENERATED_READ_ONLY_DETAIL`. A stale tab that tries to save, archive or unarchive a generated page is told to open a pull request. The UI hides these actions, so only a race reaches this.

**Fix:** Make the copy cover both sources ("This page is read-only here: it is maintained in a repository."), or prefer the server `detail` for this code.

### IN-07: The `GithubStatusResponse` docstring still says "never … a file path"

**File:** `api/src/schemas/github.py:234-236`

**Issue:** `db_schema.path` (and the repo and branch) are now part of the response. The class docstring, which ends up in the OpenAPI description, contradicts that.

**Fix:** Reword it to "Configuration is booleans only, except `db_schema`'s public repo, branch and path names".

---

_Reviewed: 2026-11-14T12:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
