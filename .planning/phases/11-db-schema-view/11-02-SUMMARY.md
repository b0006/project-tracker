---
phase: 11-db-schema-view
plan: 02
subsystem: api/core (pure modules), CLI
status: complete
tags: [prisma, mermaid, erDiagram, markdown, parser, docs, cli]
requires: []
provides:
  - "core/prisma_schema: parse, relation_args, field_list, string_arg, unquote, the dataclasses, MAX_SCHEMA_BYTES"
  - "core/schema_doc: render, er_diagram, relationships, page_title, SourceInfo, md_cell, md_paragraph, code_span, GENERATOR_VERSION, DIAGRAM_SOFT_MAX, DIAGRAM_MAX"
  - "cli db-schema-preview --file"
  - "goldens planktonic_sample.expected.md and planktonic_sample.entities.mmd"
affects: [11-04 (feeds fetched text through parse/render), 11-05 (parses the golden diagram with the real mermaid), 11-07 (docs)]
tech-stack:
  added: []
  patterns: ["hand-written linear scanner (no nested-quantifier regex on schema text)", "golden files with an UPDATE_SCHEMA_GOLDEN=1 rewrite switch", "anchors from doc_outline.Slugger fed the page's headings in order"]
key-files:
  created:
    - api/src/core/prisma_schema.py
    - api/src/core/schema_doc.py
    - api/src/tests/fixtures/prisma/planktonic_sample.prisma
    - api/src/tests/fixtures/prisma/empty.prisma
    - api/src/tests/fixtures/prisma/planktonic_sample.expected.md
    - api/src/tests/fixtures/prisma/planktonic_sample.entities.mmd
    - api/src/tests/test_prisma_schema.py
    - api/src/tests/test_schema_doc.py
  modified:
    - api/src/cli.py
    - api/src/tests/test_cli.py
    - api/src/tests/test_layering.py
decisions:
  - "Views and composite types live in Schema.models with Model.kind (model | view | type); the header counts models only and adds views / composite types when present"
  - "Attribute.args is the tuple of top-level comma-separated arguments as raw text, the same for every attribute; relation_args / field_list / string_arg interpret it"
  - "An entity with no scalar or enum fields (and every entity in the entities-only diagram) is a bare quoted name line, never an empty {} block"
  - "The read-only line sits in the page header (after the Database line), not at the bottom of the page"
  - "A block header met inside an unclosed block starts the new block (resync); a nested brace block inside a model is skipped and counted"
  - "Doc comments and default values are escaped for Markdown: | \\ & < > escaped, newlines folded, a leading ASCII punctuation character backslash-escaped in paragraphs, code-span pipes escaped, text with a backslash before a pipe shown as escaped plain text"
metrics:
  duration: "~10 min of execution (20:42-20:52 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 85000
  tasks: 3
actuals:
  tokens: 22300
  tasks: 3
  commits: 3
plan_head_before: 80fe5b21c0a3afb1a09d06459a1978510b98e0ed
plan_head_after: 159499d8b8a2b11539009f1ffdeb5994518ed0a4
---

# Phase 11 Plan 02: Prisma parser, schema page generator and db-schema-preview Summary

A pure, linear-time Prisma subset parser and a deterministic Markdown page generator (a quoted,
mermaid-safe `erDiagram` plus a table per model and enum, with escaped doc comments and links on
`doc_outline.Slugger` anchors), locked by goldens, with `python -m src.cli db-schema-preview --file`
to preview a local `schema.prisma` without a database or the network.

## What was built

- **`api/src/core/prisma_schema.py`**: a lexer finds the next interesting character with a single-class
  regex, tracks string literals with backslash escapes (a string never spans lines), drops `//`
  comments outside strings and keeps start-of-line `///` lines as doc comments. A token parser
  reads `model | view | type | enum | generator | datasource <Name> {` blocks, joins statement
  lines while parentheses or brackets are open (`@@index([\n a,\n b\n])` → `@@index([a, b])`),
  and scans attributes by hand (`@`/`@@`, a dotted name, a balanced argument list). It never
  raises: unknown top-level text, stray `}`, nested blocks and unparseable lines are counted in
  `Schema.skipped`; an unclosed block ends at the end of the text or at the next block header.
- **`api/src/core/schema_doc.py`**: `render(schema, source=SourceInfo(...))` builds the D-05 page:
  the title `Database schema (<repo name>)` (or `(local file)`), the source line (links only for
  a valid `owner/name` and a 7-64 hex sha, path segments URL-quoted, else plain code spans), the
  Database line, the read-only line, `## Diagram`, `## Models`, `## Enums`, then `## Views` and
  `## Composite types` when present. Relationships follow RESEARCH Pattern 5 with constant-time
  back-relation lookups (a precomputed index, so a hostile schema cannot make the page
  quadratic). Diagrams over 45,000 characters drop the attribute blocks with a note; over 50,000
  the diagram is left out with a note pointing at the tables. Empty schema → `No models yet in
  `<path>` at `<sha7>`.`
- **`db-schema-preview --file`**: reads at most 512 KB + 1 bytes, refuses over 512 KB before
  decoding, strict UTF-8, missing or unreadable files: one stderr line and exit 1, nothing on
  stdout. No DB session is opened (the test checks no database file appears).
- **Fixtures and goldens**: `planktonic_sample.prisma` (RESEARCH's fixture plus `homepage
  @default("http://x.io/a")`, `topic @default("a // b")`, a `///` doc on the `ADMIN` enum value
  and a multi-line `@@index`), `empty.prisma`, the golden page and the entities-only diagram.

## Tasks

| Task | Name | Commit | Files |
|---|---|---|---|
| 1 | Tracer: db-schema-preview turns the fixture into a page | 4e4c1ca9 | prisma_schema.py, schema_doc.py, cli.py, fixtures, test_cli.py |
| 2 | Parser grammar cases, never-crash and linear time | e79f526f | test_prisma_schema.py |
| 3 | Generator: relationships, escaping, goldens, empty state, size fallback, purity | 159499d8 | test_schema_doc.py, the two goldens, test_layering.py |

## Verification

- `pytest -q src/tests/test_schema_doc.py src/tests/test_prisma_schema.py src/tests/test_cli.py src/tests/test_layering.py`: 1007 passed (with `UPDATE_SCHEMA_GOLDEN` unset).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `git diff --exit-code 2db39f3c -- api/alembic api/openapi.json api/src/mcp_server`: empty (no contract, migration or MCP change).
- Tracer feedback gate (interactive, `end-of-phase`, automated-only verify): re-ran green before Tasks 2-3.
- Timing: the three 512 KB pathological inputs parse in 0.12-0.20 s (limit 2 s).

## TDD notes

Tasks 2 and 3 are `tdd="true"`, but the tracer (Task 1) had already built the parser and the
generator end to end, so Task 2's 75 tests passed on their first run (no RED phase was
observable). Task 3's first run was red for the expected reasons (the two golden files did not
exist yet) plus one wrong test expectation (a code span around ``@default("`")`` needs no
padding, since the text neither starts nor ends with a backtick); the expectation was corrected
and a dedicated `code_span` padding test added. No generator code changed in Task 3.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Linear-time relationship and key lookups in the generator**
- **Found during:** Task 1
- **Issue:** the first draft found back relations and PK/FK markers by rescanning the target model's fields for every field, which is quadratic: a 512 KB hostile schema (e.g. one model with 20,000 self-relation fields) would make `render` run for minutes in the worker (T-11-07 extends to the renderer).
- **Fix:** `_Index` precomputes `(entity, field type, relation name) -> fields` once and `_key_sets` computes the PK/FK sets once per model.
- **Files modified:** api/src/core/schema_doc.py
- **Commit:** 4e4c1ca9

**2. [Rule 2 - Security] Doc comments can never become headings or HTML**
- **Found during:** Task 1
- **Issue:** a model doc comment is rendered as a paragraph; a leading `#` would create a fake heading and shift every Slugger anchor (breaking the type links), and `&` sequences could form entities.
- **Fix:** `md_paragraph` backslash-escapes a leading ASCII punctuation character; `md_cell` also escapes `&`; C0 controls are dropped. Tested (`test_doc_comments_are_escaped_in_cells_and_paragraphs` asserts the page's headings are only the generator's).
- **Commit:** 4e4c1ca9

**3. [Fixture additions]** The plan's behavior lines need cases RESEARCH's fixture lacks: a `///` doc before an enum value (`ADMIN`), `@default("http://x.io/a")` (`User.homepage`), `@default("a // b")` (`Channel.topic`) and a truly multi-line `@@index`. Added to `planktonic_sample.prisma`.

Otherwise the plan was executed as written. The executor rule "do not edit STATE.md / ROADMAP.md / REQUIREMENTS.md" in the plan conflicts with the orchestrator's success criteria (update STATE and ROADMAP); the orchestrator's instruction was followed for STATE.md and ROADMAP.md. DBV-02 is not marked complete here: the requirement also needs the fetch, refresh and stored page (11-03/11-04).

## Known Stubs

None.

## Threat Flags

None: no new endpoint, auth path, file access beyond the CLI's explicit `--file`, or schema change.
Threats T-11-07..T-11-10 are mitigated as planned (512 KB cap before decoding, linear scanner and
renderer, Markdown and mermaid escaping, links only for a valid repo and hex sha).

## Notes for later plans

- 11-05 must parse `planktonic_sample.expected.md`'s diagram and `planktonic_sample.entities.mmd`
  with the real mermaid 12.2.0. Two shapes the research probe did not cover: a bare quoted entity
  line (`    "User"`, used for entities without scalar fields and in the entities-only diagram)
  and `}o--o{`. If mermaid refuses either, change `er_diagram`, bump nothing else, and rewrite the
  goldens with `UPDATE_SCHEMA_GOLDEN=1`.
- `GENERATOR_VERSION = 1`: 11-04 should include it in the stored page's change detection so a
  generator change regenerates the page.

## Self-Check: PASSED

- FOUND: api/src/core/prisma_schema.py, api/src/core/schema_doc.py, the four fixture files, test_prisma_schema.py, test_schema_doc.py
- FOUND commits: 4e4c1ca9, e79f526f, 159499d8 (all ancestors of HEAD)
