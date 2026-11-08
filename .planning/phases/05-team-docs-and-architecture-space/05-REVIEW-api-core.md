---
phase: 05-team-docs-and-architecture-space
reviewed: 2026-11-08T12:00:00Z
depth: standard
files_reviewed: 18
files_reviewed_list:
  - api/src/services/docs_service.py
  - api/src/core/doc_outline.py
  - api/src/models/doc.py
  - api/alembic/versions/0013_docs.py
  - api/src/schemas/doc.py
  - api/src/api/v1/docs.py
  - api/src/api/v1/ticket_responses.py
  - api/src/api/v1/tickets.py
  - api/src/api/v1/team.py
  - api/src/services/team_query_service.py
  - api/src/schemas/team.py
  - api/src/schemas/ticket.py
  - api/src/core/config.py
  - api/src/core/errors.py
  - api/src/core/migration_guard.py
  - api/src/cli.py
  - api/src/worker/scheduler.py
  - api/src/tests/conftest.py
findings:
  critical: 1
  warning: 5
  info: 9
  total: 15
  necessity: 1
status: issues_found
---

# Phase 5: Code Review Report (API core)

**Reviewed:** 2026-11-08T12:00:00Z
**Depth:** standard
**Files Reviewed:** 18
**Status:** issues_found

## Summary

I reviewed the Phase 5 API diff (`d97b537..HEAD`) for the docs service, the pure outline module, the 0013 migration, the REST adapter, the ticket and team integrations, the worker job, the CLI and the conftest mirrors. Tests in `api/src/tests/test_docs_*.py` were read as context. The docs suites pass: 218 passed, including `test_doc_outline.py`.

What holds up:
- **Authorization order.** Every write calls `require_lead` before any lookup. Every read path I traced goes through `visible_clause` or `_visible_page(_by_id)`: tree, page, versions, comments, search, conventions, doc links, linked-from, spec progress and supersede links.
- **FTS5 query injection.** `fts_escape` quotes each term and strips `"`. The MATCH expression is a bound parameter, and terms with nothing alphanumeric are dropped. I found no injection path.
- **Bundle reader.** It only opens a fixed allow-list plus a strict ADR stem regex, and it refuses symlinks that resolve outside the root. I found no path traversal.
- **Transactions.** Adapters commit and services only flush. `ensure_current` callers (`GET /tickets/{ref}`, `GET /specs/progress`) commit. The worker's claim and the sync commit or roll back together.
- **Migration 0013.** It only creates new tables: no batch mode, and `tickets`/`comments` are untouched. The FTS triggers match the conftest mirror, and the downgrade drops triggers, then the FTS table, then the tables.
- **Stored text.** The service keeps `body_md` and titles as-is. Rendering safety depends on the UI's rehype-sanitize and on MCP's `untrusted()`, which neutralises the wrapper markers.

What fails:
- **One proven D-19 leak (CR-01).** When a lead switches a page from lead-only to team, members can read every version written while it was lead-only. I reproduced this against the real REST client.
- **Search drops English partial words (WR-01, probed).** The porter tokenizer plus prefix queries return nothing for partially typed words such as `conventi`, `migrati` and `authenticat`.
- **Section offsets drift (WR-02, probed).** `str.splitlines()` and markdown-it's line map disagree on U+2028 and similar line separators, so stored section text and `section_span` shift.
- **Stale team-page anchors (WR-03).** On an `OUTLINE_VERSION` bump the worker re-syncs repo pages but never rebuilds the team pages' sections.
- **Unbounded read paths (WR-04, WR-05).** Linked-from loads every candidate ticket, and version history loads every version's full body.

## Critical Issues

### CR-01: Lead-only content leaks through version history after a page becomes team-visible (D-19)

**File:** `api/src/services/docs_service.py:1011-1068` (`list_versions`, `get_version`); also `list_comments` at `:1482-1491`
**Issue:** `list_versions` and `get_version` only check the page's *current* visibility (`_visible_page_by_id`). Every `DocPageVersion` row carries its own `visibility`, but neither function filters on it. Suppose a lead writes sensitive text on a `visibility='lead'` page (the planned seed `lead/teamlead-memo` is this kind of page), then removes that text and switches the page to `team`. Every member can then read the lead-only versions in full:
- `GET /docs/pages/{id}/versions` lists them, including their change notes, and the row's `visibility: "lead"` marks them as the interesting ones.
- `GET /docs/pages/{id}/versions/1` returns the body.

I reproduced this with a throwaway test using the project fixtures. A lead creates `lead/memo` with `zebracorn` in the body and `visibility="lead"`, then saves a clean body with `visibility="team"`. A member's `GET /api/v1/docs/pages/1/versions/1` answers **200** with `body_md` containing `zebracorn` and `visibility: "lead"`.

The same applies to comments. Comments written while the page was lead-only, so seen only by leads, become visible to every member after the switch.

D-19 says a lead page is invisible to members on every path, "version reads" included. Gate decision A6 opened history to members on the assumption that history holds nothing a member could not already see. Neither `test_docs_visibility.py` nor any other test covers the lead → team transition.
**Fix:** Filter versions by their own visibility for non-leads, in the service, so REST and any future MCP history tool share it:
```python
def _version_visible(actor: Actor):
    if isinstance(actor, SystemActor) or is_lead(actor):
        return true()
    return DocPageVersion.visibility == "team"

# list_versions
select(DocPageVersion).where(DocPageVersion.page_id == page.id, _version_visible(actor))
# get_version: add the same clause; a hidden version is 404 "Version not found."
```
For comments, decide explicitly. One option is to hide comments created before the most recent lead → team switch from members. A simpler option is a confirmation in the editor ("Earlier versions and comments become visible to everyone"). Add a lead → team case to `test_docs_visibility.py` either way.

## Warnings

### WR-01: Porter stemming breaks prefix search for partially typed English words

**File:** `api/alembic/versions/0013_docs.py:121-124` (`tokenize='porter unicode61'`), `api/src/services/docs_service.py:1094-1104` (`_match_expression`)
**Issue:** The index stores porter stems, so "conventions" is stored as `convent`, "migration" as `migrat` and "authentication" as `authent`. A prefix query such as `"conventi"*` is compared against those stems and matches nothing. Probed in SQLite: `"migrat"*` → 1 and `"migration"*` → 1, but `"migrati"*` → 0 and `"migratio"*` → 0. `"conventi"*`, `"authenticat"*` and `"authentica"*` → 0. Search therefore fails in the middle of typing a word, which is exactly what gate decision A4's prefix matching was meant to fix. It works for Russian only because porter leaves Cyrillic alone.
**Fix:** Drop `porter` from `doc_sections_fts`, using `tokenize='unicode61 remove_diacritics 2'` and relying on the prefix `*` for inflections. Alternatively, keep porter and also run an unstemmed query: add a second FTS table, or an FTS5 `prefix='2 3 4'` index without porter. Because 0013 has shipped, the change goes in `0014_<slug>.py`: drop and recreate the virtual table and triggers, then run `INSERT INTO doc_sections_fts(doc_sections_fts) VALUES('rebuild')`. Mirror it in `conftest.py`.

### WR-02: Section text and `section_span` drift when a body contains U+2028/U+2029, `\f`, `\v`, `\x1c-\x1e` or `\x85`

**File:** `api/src/core/doc_outline.py:162` and `:181` (`body_md.splitlines()`)
**Issue:** markdown-it's `token.map` counts lines split only on `\n`, `\r\n` and `\r`. Python's `str.splitlines()` also splits on `\v`, `\f`, `\x1c`, `\x1d`, `\x1e`, `\x85`, U+2028 and U+2029. Every such character before a heading shifts that heading's line index. As a result:
- stored `doc_sections.text` includes the wrong lines;
- `section_span` (used by `get_conventions` and `get_doc(section=…)`) returns a span shifted by N lines.

Probed with `"# Title\n\nintro\u2028more\n\n## Second\n\nsecond body\n…"`: the `second` section's stored text is `'## Second\n\nsecond body'`, so the heading line leaked into the body. With more separators, text from one section is attributed to its neighbour in search results. Team pages are typed or pasted by a lead, and U+2028 is common in text pasted from chat apps and PDFs. `rewrite_links` already uses `split("\n")`, so the module is inconsistent.
**Fix:** Split the way markdown-it does, in both `sections` and `section_span`:
```python
_LINES = re.compile(r"\r\n?|\n")
lines = _LINES.split(body_md)
```
Then bump `OUTLINE_VERSION` (section text changes) and add a fixture case with U+2028.

### WR-03: The worker's `docs_sync` never rebuilds team-page sections, so an `OUTLINE_VERSION` bump leaves stale anchors

**File:** `api/src/worker/scheduler.py:202-204`, `api/src/services/docs_service.py:318-326`
**Issue:** `OUTLINE_VERSION` exists so that a code-only anchor change re-derives sections (Pitfall 6). Its period key does re-run the sync, but `_run_docs_sync` only calls `sync_repo_docs`, which never touches team pages. Only the CLI `docs-sync` calls `rebuild_team_sections`, and `deploy/README.md` mentions running it only for rollbacks. After a release that changes the slugger:
- the team pages' `doc_sections` keep old anchors;
- search hits deep-link to anchors the UI no longer renders;
- ticket `doc_links` report `exists: false` for correct new-style anchors and `true` for stale ones;
- the snippet text was derived by the old rules.

Nothing tells the operator to run the CLI.
**Fix:** Rebuild team sections in the worker job too, since it runs once per bundle key:
```python
async def _run_docs_sync(db, *, period_key, now):
    await docs_service.sync_repo_docs(db, root=docs_source_dir(), source_ref=period_key)
    await docs_service.rebuild_team_sections(db)
```
If you want to keep the transaction short when only repo docs changed, store the last outline version, for example in a `scheduled_runs` key `outline:<N>`, and rebuild team pages only when it differs.

### WR-04: "Linked from" scans every ticket and comment and loads every candidate ticket without a LIMIT

**File:** `api/src/services/docs_service.py:1429-1455` (`list_backlinks`)
**Issue:** Each page view runs two `LIKE '%/docs/<path>%'` full scans: all comment bodies, then all ticket bodies. The second query has no LIMIT and loads every candidate `Ticket` ORM object, and `Ticket.assignees` is `lazy="selectin"` (`models/ticket.py:50`), so each batch also loads assignees. The cap of 20 is applied only in Python afterwards. A common prefix makes this worst-case: `/docs/product` matches every `/docs/product/...` link, so the product root page loads every ticket that links anywhere under `product/`. Holding a BEGIN IMMEDIATE read transaction (D-27) for that time also blocks writers.
**Fix:** Select only `Ticket.id, Ticket.title, Ticket.body_md, Ticket.updated_at` (no ORM entity, no selectin). Tighten the LIKE so the path must end there, for example `body_md LIKE :p || '#%' OR LIKE :p || ')%' OR LIKE :p || ' %' OR …`, or simply over-fetch with `.limit(limit * 5)` and stop after the confirmed limit. Then fetch the confirmed tickets by id.

### WR-05: Version history loads every version's full body to show metadata

**File:** `api/src/services/docs_service.py:1016-1024` (`list_versions`)
**Issue:** `select(DocPageVersion)` pulls `body_md` (up to 200,000 characters each) for every version, newest first, with no limit, although `DocVersionListResponse` shows only metadata. Each lead save appends a full copy, so a long-lived 150 KB page with 200 saves loads about 30 MB per History open. The reads run inside a BEGIN IMMEDIATE transaction.
**Fix:** `select(DocPageVersion).options(defer(DocPageVersion.body_md))`, or select only the metadata columns. Consider pagination (`limit`/`before`) as well.

## Info

### IN-01: A failing bundle-key computation is never recorded and retries forever

**File:** `api/src/worker/scheduler.py:197-199`, `api/src/services/docs_service.py:114-130`
**Issue:** `bundle_key` reads and decodes every file in `periods()`. A non-UTF-8 or unreadable bundle file raises in the due check, before any `scheduled_runs` claim. `run_due` logs it and re-raises on every 5-second tick, which:
- applies no `MAX_ATTEMPTS` cap;
- leaves no `failed` row for `GET /system/jobs`;
- re-hashes the bundle each tick, because the memo is not stored on failure.

CI's `test_doc_outline.py` makes this unlikely.
**Fix:** In `_docs_bundle_key`, catch `(OSError, UnicodeDecodeError)` and return a sentinel period such as `"unreadable"`, so the run fails through `_run_docs_sync` and is recorded with its cap.

### IN-02: `superseded_by` accepts archived ADRs, lead-only ADRs for team pages, and cycles

**File:** `api/src/services/docs_service.py:512-526`
**Issue:** The target check is only `kind == 'adr'`, which allows three questionable links:
- an archived ADR;
- a lead-only ADR as the target of a team-visible ADR, so members see `status: superseded` with `superseded_by: null`;
- A → B → A cycles.
**Fix:** Require `archived_at IS NULL`. Reject a lead-only target when the page itself is `team`, or accept that and document it. Reject a target whose `superseded_by_path == page_path`.

### IN-03: `doc_links.exists` is false for links to h5/h6 headings that work in the UI

**File:** `api/src/services/docs_service.py:1390-1411`, `api/src/core/doc_outline.py:170`
**Issue:** `outline()` gives every heading from h1 to h6 an anchor, and the UI renders ids for all of them. `doc_sections` stores only h1–h4, so a ticket link to an h5/h6 anchor reports `exists: false` (shown as broken) even though it lands correctly.
**Fix:** Resolve anchors with `doc_outline.outline()` of the current version, or store h5/h6 rows with a `searchable=false` flag.

### IN-04: The doc-link regex counts links inside fenced code blocks

**File:** `api/src/services/docs_service.py:1311-1321`
**Issue:** The regex excludes inline code (a backtick boundary), but a `/docs/x` on its own line inside a fenced block matches. Example paths in code samples then show up as ticket doc links and in "Linked from".
**Fix:** Strip fenced blocks before matching, with a cheap regex over the opening fence markers, or accept this and note it in the docstring.

### IN-05: Only single-ticket GET/PATCH fill `doc_links`; create and take return `[]`

**File:** `api/src/api/v1/tickets.py:174`, `api/src/api/v1/cycles.py:122`
**Issue:** `POST /tickets` and `POST /tickets/{ref}/take` return a `TicketResponse` whose `doc_links` is `[]` even when the body links docs. A client cannot tell this from "no links". The UI refetches today, so nothing breaks yet, but the contract is ambiguous.
**Fix:** Pass `actor=current_user` in both handlers, or document `doc_links` as present only on GET/PATCH, for example by making it `list[DocLink] | None` with `None` meaning "not resolved".

### IN-06: CLI `docs-sync` prints a traceback, not the reason, for a bad ADR status

**File:** `api/src/cli.py:254-264`
**Issue:** `adr_meta` raises `ValueError` for an unknown status or a missing title, and `read_bundle` can raise `UnicodeDecodeError`. Only `DocsBundleError` is caught, so the operator gets a stack trace instead of the documented "exits 1 with the reason".
**Fix:** `except (docs_service.DocsBundleError, ValueError) as e:`. Better, wrap the `adr_meta` errors in `DocsBundleError` inside `sync_repo_docs`, so the worker's recorded error is uniform too.

### IN-07: Two ADR files with the same number, or a dangling "superseded by NNNN", degrade silently

**File:** `api/src/services/docs_service.py:216-221`, `:167`
**Issue:** `adr_paths` is keyed by the 4-digit prefix. Two `0019-*.md` files, which parallel PRs can produce, are both synced, but `superseded by 0019` points at whichever was last. A `superseded by 0099` naming a non-existent ADR stores `status='superseded'` with no link. Both get past the "fails closed" claim.
**Fix:** Raise `DocsBundleError` on a duplicate number or an unresolved `superseded_by_number`, before any write, as for an unknown status.

### IN-08: `docs_service.py` is a 1,552-line module spanning eight concerns

**File:** `api/src/services/docs_service.py`
**Issue:** The module holds sync, reads, writes, MCP preview/confirm, versions, search, conventions, doc links and comments. `visible_clause` is the one shared rule, and the size makes it easy for a new read path to miss it.
**Fix:** Split into a `docs/` package (`sync.py`, `pages.py`, `search.py`, `links.py`, `comments.py`), with `visible_clause` in `docs/visibility.py` re-exported from `docs_service`.

### IN-09: Generality without instantiation: `SystemActor` comment-moderation branches have no caller

**File:** `api/src/services/docs_service.py:1536`, `:1548`
**Category:** necessity
**Issue:** `edit_comment` and `delete_comment` give `SystemActor` special handling: edit is refused, and delete is granted as a moderator. The only callers are the three REST handlers in `api/src/api/v1/docs.py:335-366`, which always pass a `User` from `get_current_user`. There is no MCP comment tool and no CLI comment command, so the moderator branch grants a power nobody exercises. Its `False` result is the only one that ever occurs. The `add_comment` system check is a trust-boundary or defence-in-depth guard and is kept out of this finding.
**Fix:** Drop `isinstance(actor, SystemActor)` from `delete_comment`'s `moderator`, so the CLI would need an explicit decision if it ever gains comment commands, or leave a comment that it is reserved. This is a scope decision, not a defect.

---

_Reviewed: 2026-11-08T12:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
