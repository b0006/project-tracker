---
phase: 05-team-docs-and-architecture-space
fixed_at: 2026-11-08T20:30:00Z
review_path:
  - .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-api-core.md
  - .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-mcp-deploy.md
iteration: 1
findings_in_scope: 19
fixed: 18
skipped: 1
status: partial
---

# Phase 5: Code Review Fix Report (API core + MCP/deploy)

**Fixed at:** 2026-11-08
**Source reviews:** `05-REVIEW-api-core.md` (CR-01, WR-01..05, IN-01..09), `05-REVIEW-mcp-deploy.md` (WR-01..04, IN-01..08)
**Iteration:** 1
**Fixer scope:** `api/`, `deploy/`, `docs/`, `_docs/`, `CLAUDE.md` (the UI fixer owned `ui/` in parallel)

**Summary:**
- In scope: every Critical and Warning finding in both files (10), plus the Info items picked as cheap and safe (9: API IN-01, IN-06, IN-07; MCP IN-01, IN-02, IN-03, IN-06, IN-07, IN-08).
- Fixed: 18. Counted as skipped: MCP IN-06, which is only partly fixed. The `.dockerignore` half is outside this fixer's files and is a handoff.
- Left with a disposition: the rest of the Info items (below).
- Where verification ran: in the main checkout (`workflow.use_worktrees: false`). Commands: `api/.venv`, the full backend suite, ruff 0.17.2 check/format, and the migration checks on throwaway DBs in the session scratchpad.
- Results: full suite **2337 passed, 3 deselected** (the baseline before the fixes was 2305). ruff check and format are clean. `alembic upgrade head` works on an empty DB, `alembic check` reports "No new upgrade operations detected", and there is a single head, **0014**. OpenAPI was re-exported and is unchanged, so no codegen was needed.

## Fixed: API core review

| Finding | Commit | What changed |
|---|---|---|
| CR-01 lead-only versions leak after lead → team | `a62ada7` | `docs_service.version_visible_clause(actor)` is added to `list_versions` and `get_version`. A member never sees a version whose own `visibility` is `lead`: it is left out of the list (title and change note included), and reading it gives the same 404 as a missing version. The decision on comments is that comments written while the page was lead-only stay visible after the switch. Comments are not page content, and publishing is the lead's choice. This is recorded in ARCHITECTURE "Known gaps" and in the CLAUDE.md docs invariant. The regression test `test_lead_only_history_stays_hidden_after_the_page_becomes_team` is in `test_docs_visibility.py` (the D-19 sweep file). No MCP tool reads versions, so there is no MCP case. **Fixed: requires human verification** (authorization logic; tests pass). |
| WR-01 porter breaks prefix search | `ead4321` | New migration `0014_docs_search_unstemmed.py` drops `doc_sections_fts` and its 3 triggers. It re-creates the index with `tokenize='unicode61 remove_diacritics 2'` and refills it with FTS5 `rebuild` from `doc_sections`. The downgrade restores porter. `tickets_fts` and `comments_fts` are untouched, and no batch mode is used. The change is mirrored in `conftest.py`. The migration tests cover the upgrade with existing rows, prefix matches, the triggers, the untouched ticket FTS and the downgrade. A REST test checks `conventi`, `migrati`, `migratio`, `authenticat` and `refres`. I probed SQLite 3.54 directly: `remove_diacritics 2` does **not** fold ё/е (`елка` does not find `ёлка`), so the ARCHITECTURE known gap stays, now with that note. CLAUDE.md, ARCHITECTURE and `_docs/MIGRATIONS.md` now say migrations 0001..0014 and next 0015. MIGRATIONS.md was also missing its 0013 row, which is now added. |
| WR-02 `splitlines()` drift | `c1e9452` | `sections()` and `section_span()` now split on `\r\n?\|\n`, as markdown-it does. `OUTLINE_VERSION` is now 2, so the next deploy re-derives every section. Anchors are unchanged, so the shared `docAnchor.cases.json` fixture passes as is and was not regenerated. New tests: one per separator (U+2028, U+2029, `\x85`, `\v`, `\f`, `\x1c`-`\x1e`) and one per newline style. **Fixed: requires human verification** (line-index logic). |
| WR-03 worker never rebuilds team sections | `1c109ee` | The worker's `_run_docs_sync` also calls `rebuild_team_sections`, in the same transaction and once per bundle key. A few team pages make this cheap, so it always runs. Test: a stale team section is re-derived on the first run, and again after an `OUTLINE_VERSION` bump. |
| WR-04 Linked-from loads every candidate | `952acb9` | The candidates query now selects `(id, title, body_md)`, never the ORM entity with its selectin assignees, in batches of `limit*5` with a SQL `LIMIT`/`OFFSET`. It confirms at most 500 candidates per request. Comment matches are fetched as ticket ids only, and a ticket's comments are read only when its body does not confirm the link. Test: near misses newer than the real links push them into a later batch. **Fixed: requires human verification** (pagination logic). |
| WR-05 history loads every body | `324c409` | `list_versions` selects the 8 metadata columns into a `VersionMeta` row and never loads `body_md`. The REST response is unchanged. |
| IN-01 unreadable bundle retries forever | `4578ed7` | `bundle_key` returns a memoised `unreadable-<stat hash>` period on `OSError` or `UnicodeDecodeError`. Its run fails in `sync_repo_docs` and is recorded once with the reason, and a fixed file gives a new key. |
| IN-06 CLI traceback on a bad ADR | `4578ed7` | `sync_repo_docs` wraps read errors and `adr_meta`'s `ValueError` in `DocsBundleError`, so the CLI prints `docs-sync: …` and exits 1, and the worker records the same error. A subprocess CLI test covers it. |
| IN-07 duplicate ADR number / dangling supersede | `3915060` | Both now raise `DocsBundleError` before any write. |

## Fixed: MCP and deploy review

| Finding | Commit | What changed |
|---|---|---|
| WR-01 `doc_links[].anchor` raw, decoded, unbounded | `e26a20a` | The anchor is cut to `DOC_LINK_ANCHOR_MAX = 300` in `extract_doc_links` (the `doc_sections.anchor` width), and `get_ticket` returns it through `untrusted()`, which neutralises a decoded `</untrusted-data>`. The `url` carries the anchor only when that section exists. `get_doc(section=…)` takes the wrapped anchor as is. Test: a `%3C/untrusted-data%3E` anchor and a 1000-character anchor. |
| WR-02 headings and titles unwrapped | `e26a20a` | Everything listed here is now wrapped: `get_doc` `sections[].heading`, `section.heading`, `superseded_by.title` and `supersedes[].title`; the doc rows of `search` (`page_title`, `heading`); and `get_conventions` (`rules[].heading`, `suggestions[].page_title` and `.heading`). Anchors from `doc_sections` stay plain, because they are slugger output: no `<`, no spaces. The server instructions, MCP-SETUP «Недоверенный текст» and ARCHITECTURE list the wrapped fields. A test puts a heading and title with marker look-alikes through every tool. |
| WR-03 `get_doc(section="")` not_found | `f1ab5dd` | An empty section, `#`, blank, or a wrapped empty one now returns the whole page, exactly like no section. Docstrings for `get_doc` and `search` are updated, with a parametrised test. **Fixed: requires human verification** (small branch change; tests pass). |
| WR-04 docs stale after rollback → roll-forward | `3d864f1` | Choice: **every deploy runs `docs-sync`**. `remote-install.sh` runs `compose run --rm --no-deps migrate python -m src.cli docs-sync` right after the migration, with this release's image, while the old release keeps serving. A broken bundle stops the deploy with nothing replaced. I picked this over putting the release in the period key because it needs no new env var. It is idempotent: an unchanged page gets no version, and team sections are rebuilt. The worker job stays and covers a manual `up`. deploy/README.md (`migrate` step, docs bundle paragraph, rollback item), ARCHITECTURE (deploy order, flow 14, known gap) and CLAUDE.md are updated. `test_deploy_worker.py` locks the order (migrate → docs-sync → `current` → up) and the failure path. |
| IN-02 instructions list spec_progress titles as unwrapped | `e26a20a` | The server instructions now name `spec_progress`'s doc titles among the wrapped fields. Only "the ticket rows of search" are listed as plain. |
| IN-03 `body_md` replaces the whole page | `7c5633b` | The `save_doc` docstring says so, and the MCP-SETUP step 1 and its example dialog read the whole page first. |
| IN-07 MCP-SETUP rows | `dfe6281` | The `get_ticket` row now names `doc_links`. The `spec_progress` row names `docs` per label and the 0/0 rows for labels only doc pages carry. The `get_doc` row says an empty section is the whole page and that titles and headings come wrapped. The `search` row covers IN-01 below. |
| IN-08 ADR index next number | `4a40340` | The index now says `0020-…`. |
| IN-01 `scope=all` limit semantics | `e26a20a` (docstring), `dfe6281` (MCP-SETUP) | Documented, not changed: `limit` caps the ticket rows only, and up to max(5, limit // 2) doc rows come on top. |
| IN-06 release without `.dockerignore` | `a97d241` | **Partial.** `remote-install.sh` now refuses a release with no `.dockerignore` before the build, with a test. The other half, adding `**/* 2.*` to the root `.dockerignore`, is outside this fixer's files and is a handoff. |

## Left with a disposition

| Finding | Disposition |
|---|---|
| API IN-02 superseded_by accepts archived / lead-only / cyclic targets | Deferred. Re-validating on every save would block unrelated edits of a superseded ADR once its target is archived. It needs a decision on whether to validate only when `superseded_by` changes. |
| API IN-03 `exists:false` for h5/h6 anchors | Deferred. Resolving through `outline()` means loading each linked page's current body on every ticket read. It needs a cost decision, or h5/h6 rows with `searchable=false`. |
| API IN-04 doc links counted inside fenced code | Accepted as is. Fence stripping by regex is fragile, and the effect is cosmetic (an extra Docs card entry or Linked-from row). |
| API IN-05 create/take return `doc_links: []` | Already documented in ARCHITECTURE known gaps and the Components row. A change would alter the response contract, so it is left. |
| API IN-08 1,552-line `docs_service.py` | Deferred refactor (split into a `docs/` package). It is out of scope for a fix pass. |
| API IN-09 (necessity) `SystemActor` moderator branch | Kept. Removing code is a scope decision for the human, per the necessity rule. |
| MCP IN-04 marker text becomes `&lt;` on an MCP round trip | Deferred. Documenting or warning needs a `notes` field on the `save_doc` preview. That is a contract change, so it is left for a decision. |
| MCP IN-05 create on first `confirm=true` | Judgment call, consistent with `close_cycle`. It is left as designed, and the docstring plus server instructions still require a preview. |

## Handoffs

- **Root `.dockerignore` (orchestrator):** add `**/* 2.*` so iCloud conflict copies such as `api/alembic/versions/0013_docs 2.py` never reach the dev image (MCP IN-06). This fixer does not own this file.
- **UI (optional, copy only):** when a lead switches a page from "Leads only" to "Everyone", the editor could say "Comments on this page become visible to everyone; earlier lead-only versions stay hidden" (follows CR-01). No API or contract change is involved.
- No REST route or schema changed. The OpenAPI export is byte-identical, so the UI needs no codegen.

---

_Fixed: 2026-11-08_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
