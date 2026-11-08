---
phase: 05-team-docs-and-architecture-space
fixed_at: 2026-11-08T13:10:00Z
review_path: .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-R2-api.md
iteration: 2
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 5: Code Review Fix Report, round 2 (API, MCP and deploy)

**Fixed at:** 2026-11-08T13:10:00Z
**Source review:** .planning/phases/05-team-docs-and-architecture-space/05-REVIEW-R2-api.md
**Iteration:** 2 (fix scope: all, with the orchestrator's decisions applied)

**Summary:**
- Findings in scope: 7 (WR-01..WR-05, IN-01, IN-02)
- Fixed: 7 (IN-02 together with WR-03; IN-01 by disposition: accepted and documented)
- Skipped: 0

**Migration head:** `0014`, file `api/alembic/versions/0014_docs_search_dual_index.py` (renamed from `0014_docs_search_unstemmed.py`; the revision id is unchanged). Next revision is still `0015_<slug>.py`. 0013 and 0014 were amended in place because production is at 0012. A local dev DB that is already at 0013 or 0014 needs `alembic downgrade 0012 && alembic upgrade head` to pick up `doc_comments.lead_only` and `doc_sections_stem_fts`.

## Fixed Issues

### WR-01: a failed deploy-time docs-sync left `current` on the old release with the DB at the new head

**Status:** fixed: requires human verification (deploy ordering; checked statically and by tests only, not on the box)
**Files modified:** `deploy/scripts/remote-install.sh`, `api/src/tests/test_deploy_worker.py`, `deploy/README.md`, `docs/ARCHITECTURE.md`, `CLAUDE.md`
**Commit:** 03a5c6f
**Applied fix:** The order is now migrate → `current` + `release.env` switch → docs-sync → `up -d`. The `compose run --rm --no-deps migrate python -m src.cli docs-sync` step runs with this release's image after the switch, and fails with `die_current` ("nothing was replaced yet and the old containers keep serving"). A later `$DC up` therefore starts the new release, whose `migrate` matches the schema. The order test now pins `migrate → current → release.env → die_current() → docs-sync → up`. The failure test, renamed `test_a_failed_docs_sync_dies_as_current_before_anything_is_replaced`, asserts `die_current` and no plain `die`. Updated: README "Deploy checks, in order", the `migrate` and docs-bundle paragraphs, the ARCHITECTURE deploy order and CLI flow, and the CLAUDE.md deploy paragraph.

### WR-02: dropping porter regressed whole-word English inflections

**Status:** fixed: requires human verification (search ranking is a judgment call)
**Files modified:** `api/alembic/versions/0014_docs_search_dual_index.py`, `api/src/services/docs_service.py`, `api/src/tests/conftest.py`, `api/src/core/migration_guard.py` (comment), `api/src/models/doc.py` (docstring), `api/src/tests/test_docs_search.py`, `api/src/tests/test_migrations.py`, `CLAUDE.md`, `_docs/MIGRATIONS.md`, `docs/ARCHITECTURE.md`
**Commit:** 31da5c0. The `git mv` rename itself landed in the parallel UI fixer's 0f59039, which committed while the rename was staged. It is a pure R100 rename, so its tree was consistent.
**Applied fix:** 0014 now keeps `doc_sections_fts` unstemmed (`unicode61 remove_diacritics 2`). It adds `doc_sections_stem_fts` (`porter unicode61 remove_diacritics 2`, external content on `doc_sections`) with its own triggers `doc_sections_stem_ai/_ad/_au`, and refills both. The downgrade drops the stem index and its triggers and restores porter on `doc_sections_fts`. The conftest mirror and `_truncate` cover the new table. `FTS_TABLES` already lists `doc_sections`, so only its comment changed. The `_fts` suffix keeps the table out of `alembic check`.

`search_docs` behaviour:
- **Matching:** every term must match in either index. That is its prefix (`"term"*` for 3+ characters) in the unstemmed index, or the whole word in the porter index. Terms are ANDed, and the two indexes are ORed per term.
- **Ranking:** the rank is the better of the two bm25 scores (heading 5, text 1), each computed over the terms ORed in a `MATERIALIZED` CTE per index.
- **Snippet:** it comes from the index that gave the rank.
- **Deduplication:** a section is one row, because the outer query is over `doc_sections`.

New tests cover:
- `conventions` → "convention";
- `deployed` / `deploying` → "deploys";
- `migration` and `migrati` → "migrations";
- `conventi`;
- the Cyrillic prefix `отчёт` → «отчёты»;
- a section found by both indexes giving one hit;
- the AND across terms.

The 0014 migration test covers both indexes, their triggers, the refill, and the downgrade followed by re-upgrade.

### WR-03 + IN-02: anchors were plain and unbounded over MCP; a link to a long heading never resolved

**Status:** fixed
**Files modified:** `api/src/core/doc_outline.py`, `ui/src/shared/lib/docAnchor.ts`, `ui/src/shared/lib/docAnchor.cases.json`, `ui/src/shared/lib/docAnchor.test.ts`, `api/src/services/docs_service.py`, `api/src/mcp_server/tools/docs.py`, `api/src/mcp_server/tools/tickets.py`, `api/src/mcp_server/server.py`, `api/src/tests/test_mcp_docs.py`, `CLAUDE.md`, `_docs/MCP-SETUP.md`, `docs/ARCHITECTURE.md`
**Commit:** 37b0a14
**Applied fix:**
- **Cap in both sluggers:** `doc_outline.slug` and `docAnchor.ts` `slugify` cut the slug to `SLUG_MAX = 100` code points (JS uses `Array.from`, so an astral letter is never split), and the duplicate suffix comes after the cut. `OUTLINE_VERSION` is 3.
- **Shared fixture:** a new case, "long headings are cut at 100 before the duplicate suffix", covers English, Cyrillic, an astral letter and a literal `x…-1` collision. Both pytest and vitest read it. Vitest also has unit cases for the cut.
- **Doc-link width:** `DOC_LINK_ANCHOR_MAX = doc_outline.SLUG_MAX + 20`. Every stored anchor, suffix included, fits within it, so a link to a long heading resolves (IN-02 test).
- **Wrapping over MCP:** every anchor field is now `untrusted()`: `get_doc` `sections[].anchor` and `section.anchor`, `search` doc rows, and `get_conventions` rules and suggestions. URLs keep the bare anchor, now bounded. `get_doc` still accepts a wrapped or a bare anchor (tested both ways). The docstrings and the server instructions name anchors among the wrapped fields.
- **Scope:** the REST responses are unchanged (OpenAPI has no drift).

### WR-04: get_doc's not_found echoed the member-written anchor

**Status:** fixed
**Files modified:** `api/src/mcp_server/tools/docs.py`, `api/src/mcp_server/tools/tickets.py`, `api/src/services/docs_service.py`, `api/src/tests/test_mcp_docs.py`
**Commit:** 65f471e
**Applied fix:**
- The message is now the generic "This page has no such section. Use one of the anchors in its outline …".
- The only other docs error that echoed caller text, `invalid_doc_status` "`<path>` is not an ADR", no longer echoes the path. No test pinned it.
- The `get_ticket` docstring now says to follow a doc link only when `exists` is true.
- The new test passes an injection anchor (wrapped, unwrapped and percent-encoded) from `get_ticket` to `get_doc`, and asserts that the error contains neither "ignore" nor `set_user_role`.

### WR-05: comments written while a page was lead-only went public on a lead → team switch

**Status:** fixed: requires human verification (D-19 conservative reading per the orchestrator decision; the lead should confirm)
**Files modified:** `api/alembic/versions/0013_docs.py`, `api/src/models/doc.py`, `api/src/services/docs_service.py`, `api/src/tests/test_docs_visibility.py`, `api/src/tests/test_migrations.py`, `CLAUDE.md`, `_docs/MIGRATIONS.md`, `docs/ARCHITECTURE.md`
**Commit:** f84e709
**Applied fix:**
- **Schema:** `doc_comments.lead_only` is `Boolean NOT NULL DEFAULT false`, in the unreleased 0013's `create_table` and in the model, so `create_all` matches and `alembic check` is clean. `add_comment` sets it to `page.visibility == "lead"` and never changes it.
- **Filter:** `comment_visible_clause(actor)` (members: `lead_only IS false`) is added to `list_comments` and to `_visible_comment`, which serves edit and delete. A member gets 404 `not_found`, the same as for a missing comment. Linked-from is unaffected: it reads ticket comments, not doc comments.
- **Regression test:** `test_lead_only_history_stays_hidden_after_the_page_becomes_team`:
  - a member lists only the comment written after the switch;
  - PATCH and DELETE on the lead-only comment equal a missing-id 404;
  - the visible comment still answers 403 to a non-author member;
  - the lead lists both comments.
- **Docs:** the migration test asserts the column. ARCHITECTURE "Known gaps" replaces the "comments become visible" note with the new rule, and flow 15, the `doc_comments` row and CLAUDE.md are updated.
- **REST:** not exposed in the schemas, so there is no OpenAPI change.

### IN-01: gaps in version numbers show that hidden versions exist

**Status:** fixed (disposition: accepted, documented)
**Files modified:** `docs/ARCHITECTURE.md` (Known gaps)
**Commit:** f84e709 (same doc edit as WR-05)
**Applied fix:** No code change. A Known gaps entry says that a member can see that a lead-only edit happened (`[3, 1]`), never its title, note or body. D-19's "existence does not leak" is about pages, and a member-facing ordinal is not worth the complexity.

## Verification

All gates ran in the **main checkout** (`workflow.use_worktrees: false`), so the results can be reproduced from this tree:
- `api/.venv/bin/python -m pytest -q`: **2352 passed**, 3 deselected (load).
- `uvx ruff@0.17.2 check .` and `format --check .` (from `api/`): clean.
- Migrations on an empty file DB (all passed):
  - `alembic upgrade head` → `0014 (head)`;
  - `alembic check` → "No new upgrade operations detected";
  - `alembic heads` → one head;
  - `downgrade -1` → `0013`, then `upgrade head` → `0014`;
  - both FTS tables and the six docs triggers are present;
  - `doc_comments.lead_only` is present.
- `npm --prefix ui test -- --run src/shared/lib/docAnchor.test.ts`: 71 passed; ESLint and `tsc` are clean on the two docAnchor files.
- OpenAPI export: identical to the committed `api/openapi.json`, so no codegen was needed.

## Notes

- The parallel UI fixer's commit 0f59039 also contains the `0014` file rename (the staged `git mv`); the content change is in 31da5c0.
- `ui/src/shared/lib/docAnchor.test.ts` was edited alongside the two owned files (unit cases for the cap); no other `ui/` file was touched.

---

_Fixed: 2026-11-08T13:10:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
