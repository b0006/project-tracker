---
phase: 09-ticket-dependencies
plan: 03
subsystem: api
tags: [cli, typer, parser, backfill, dependencies]

requires:
  - phase: 09-ticket-dependencies
    provides: "09-01: update_ticket depends_on (notify=False), dependency_edges, core/dep_graph.find_cycle, MAX_DEPENDENCIES"
provides:
  - core/dependency_lines (pure parser of one body's **Зависимости.** line, a stable reason vocabulary)
  - core/dependency_backfill (pure planner: links to add, skips, loop pre-check, Разблокирует cross-check, Markdown/JSON report)
  - python -m src.cli backfill-dependencies [--apply] [--as <lead>] [--report <path|->] [--from-json <file>]
  - api/src/tests/fixtures/dependency_lines.json (169 tickets, dependency lines only)
  - 09-BACKFILL-DRYRUN.md (the dry run over the 2026-11-12 live copy)
affects: [09-08 docs and runbook, the production apply after the lead's yes]

actuals:
  tokens: 35888
  tasks: 3
  commits: 3
plan_head_before: 8b56acab4545db49524fba888907446ba57bbaed
plan_head_after: 866be9754ade9b8f37ede40a0f8be5a6e3edebd8

tech-stack:
  added: []
  patterns:
    - "Pure parse/plan/report core modules plus a thin CLI adapter that owns the savepoints and the one commit"
    - "Preview-only file input (--from-json) that never opens a database session"

key-files:
  created:
    - api/src/core/dependency_lines.py
    - api/src/core/dependency_backfill.py
    - api/src/tests/test_dependency_lines.py
    - api/src/tests/test_dependency_backfill.py
    - api/src/tests/fixtures/dependency_lines.json
    - .planning/phases/09-ticket-dependencies/09-BACKFILL-DRYRUN.md
  modified:
    - api/src/cli.py

key-decisions:
  - "Items are split at depth-0 commas, so 'UL-5, если успеем' links UL-5 and reports 'если успеем' as no_key_item; a hedge inside an item ('UL-5 если успеем') makes the whole item hedged_item"
  - "mentioned_elsewhere covers keys in every other sentence of the line, after the Разблокирует sentence too (39 tickets, research counted 38)"
  - "Range endpoints are not claims; a need is counted as claimed when the needed ticket's range covers the needing ticket's id (no expansion)"
  - "A Разблокирует that starts inside the needs sentence ('Нужны: UL-1; Разблокирует: UL-2.') ends the needs clause there, so the claim is never a keys_after_semicolon finding"
  - "The planner pre-checks loops with find_cycle over stored + accepted links in ticket-id order; the CLI still catches an AppError per ticket in a savepoint as a backstop and reports it under the error code"
  - "Keys are UL- plus 1-9 ASCII digits with the report_format boundaries; a longer number is no key at all"

patterns-established:
  - "A one-shot data backfill: pure plan, dry run by default, file-input preview mode, report with reason buckets, apply via the service with notify=False"

requirements-completed: [DEP-06]

coverage:
  - id: D1
    description: "Parser: only plain UL-n items of the Нужн[ыао]|Нужен clause become needs; every other shape is an ambiguous or info finding with suggested keys"
    requirement: DEP-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_dependency_lines.py (29 tests)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Planner: self/missing/already-linked/cap/loop skips, Разблокирует cross-check, Markdown and JSON reports; fixture totals 423 links on 163 tickets"
    requirement: DEP-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_dependency_backfill.py#test_fixture_totals_match_the_measured_taxonomy"
        status: pass
    human_judgment: false
  - id: D3
    description: "CLI: --from-json previews without a database and refuses --apply/--as; --apply is silent, lead- or SYSTEM-credited, idempotent, never removes a link, never edits a body; --as must be an active lead"
    requirement: DEP-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_dependency_backfill.py (apply, as, refusal and report tests)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Dry-run report over the 2026-11-12 live copy for the lead's review"
    requirement: DEP-06
    verification:
      - kind: other
        ref: ".planning/phases/09-ticket-dependencies/09-BACKFILL-DRYRUN.md"
        status: pass
    human_judgment: true

duration: 17min
completed: 2026-11-13
status: complete
---

# Phase 9 Plan 03: Dependency backfill (parser, planner, CLI, dry run) Summary

**`backfill-dependencies` turns the plain `UL-n` items of each body's `**Зависимости.** Нужны …` clause into links: dry run by default, a database-free `--from-json` preview, and a silent, idempotent `--apply` through `update_ticket(..., notify=False)`. The dry run over the live copy proposes 423 links on 163 tickets, with 0 self links, 0 missing targets and 0 loops.**

## Performance

- **Duration:** about 17 min of work, plus a 9.5-minute full-suite run
- **Started:** 2026-11-13T02:49:51Z
- **Completed:** 2026-11-13T03:07:19Z
- **Tasks:** 3
- **Files:** 7 (6 created, 1 modified)

## Accomplishments

- `core/dependency_lines.parse_body` (pure) reads the one anchor line. It is a bold `**Зависимости.**`, optionally after a bullet. The needs clause starts at `Нужн[ыао]|Нужен` and runs to the sentence end at depth 0. The head stops at the first depth-0 `;`, and the items split at depth-0 commas.
  - A plain item (keys joined by ` и ` or `/` once its parentheses are removed) becomes a need.
  - Everything else is a finding.
    - Ambiguous: `several_dependency_lines`, `no_needs_clause`, `keys_after_semicolon`, `hedged_item`, `no_key_item`, `prose_item`.
    - Info: `no_dependency_line`, `explicit_none`, `key_in_parentheses`, `mentioned_elsewhere`.
  - `Разблокирует` claims and ranges are collected and never expanded.
- `core/dependency_backfill.plan_backfill` (pure) checks each need in ticket-id order and skips it as `self_link`, `missing_target`, `already_linked`, `too_many` or `would_loop` (with the path from `find_cycle`).
  - It also runs the Разблокирует cross-check: `unblocks_not_mirrored`, `need_not_claimed`, `unblocks_missing_target`, `unblocks_range`.
  - `summary_lines`, `render_markdown` and `to_json` render the plan. They name the source by file name only.
- `backfill-dependencies` has two input paths:
  - `--from-json` reads a list or `{items}` export with no database session. It refuses `--apply` and `--as` with a plain sentence.
  - The database path reads tickets and `ticket_service.dependency_edges` (the link model is never named in `cli.py`). `--as` goes through the import-command checks (`not_found`, `system_user`, `forbidden`). `--apply` runs one savepoint per ticket and commits once.
  - `--report` writes `.md`, `.json`, or prints with `-`.
- A test fixture holds the 169 tickets with only their dependency lines. It pins the full taxonomy.
- `09-BACKFILL-DRYRUN.md` is committed for the lead's review.

## Task Commits

1. **Task 1 (tracer): parse lines and preview a JSON export without a database** - `963edc93` (feat)
2. **Task 2: every bucket reported, loops and bad targets skipped, silent idempotent apply** - `370d3ed8` (feat)
3. **Task 3: dry-run report over the live copy** - `866be975` (docs)

## Dry-run headline (live copy, 2026-11-12, 169 tickets)

| Bucket | This run | RESEARCH | Note |
|---|---|---|---|
| Links to add | 423 on 163 tickets | 423 on 163 | match |
| self_link / missing_target / would_loop | 0 / 0 / 0 | 0 / 0 / 0 | match |
| no_dependency_line / explicit_none | 2 / 2 | 2 / 2 | match |
| no_needs_clause / prose_item / hedged_item / no_key_item | 1 / 3 / 1 / 2 | 1 / 3 / 1 / 2 | match |
| keys_after_semicolon | 9 tickets, 12 keys | 9 tickets, 13 keys | the probe's own list has 12 keys; the 13 in RESEARCH is a miscount |
| key_in_parentheses | 1 (UL-186 → UL-183) | 1 | match |
| mentioned_elsewhere | 39 tickets | 38 | +UL-125: its UL-183 comes after the Разблокирует sentence, which the probe did not scan; it is another sentence, so it is reported (info only) |
| Разблокирует claims with no matching need | 84 + 1 missing target (UL-9 → UL-31) = 85 | 85 | match |
| Needs not mirrored | 176 | 179 | RESEARCH measured over the probe's 425-edge superset with no range coverage; here it is the 423 stated needs, and a need covered by the needed ticket's range (UL-98's `UL-103–UL-107`) counts as claimed |
| Ranges in Разблокирует | 2 | 2 | match |

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

**1. [Structure] Task 1 already parsed the Разблокирует keys.**
- Task 1's behaviour line expects `unblocks [160]`, so Task 1 parsed the claim keys. Task 2 added ranges and the other buckets. The end state is the same.

**2. [Rule 1 - Bug] RUF001/RUF002 ambiguous characters.**
- The range regex uses `…`, `–` and `—` escapes instead of the literal characters. Docstring examples were reworded.
- Test strings that contain real Cyrillic or dash text carry `# noqa: RUF001`, as `ticket_keys.py` does.

**3. [Note] Measured differences from RESEARCH.**
- These are listed in the table above. Each one is intended and changes no link.

**Total deviations:** 1 lint fix, 2 notes. No behaviour change against the plan.

## Verification

- `pytest src/tests/test_dependency_lines.py src/tests/test_dependency_backfill.py src/tests/test_cli.py src/tests/test_layering.py`: 899 passed.
- Full api suite: **5988 passed, 3 deselected** (the load tests) in 9 min 29 s.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Task 3 verify passed:
  - the report has every section and contains no `/private/tmp`, `/Users/` or token;
  - `--report -` prints `links: 423 to add on 163 tickets`;
  - `git status --short api/` is clean after the dry run.
- `--apply` was never run outside the test suite. No live API was called, and `tickets.json` is not in the repo.

## Known Stubs

None.

## User Setup Required

None. Applying on production waits for the lead's yes; the "How to apply" note in the report covers it, and 09-08 adds the runbook.

## Next Phase Readiness

- 09-08 can document the command and the production apply runbook (preview `--as <lead>` in the api container, then `--apply`).
- The lead reviews the 16 ambiguous findings in `09-BACKFILL-DRYRUN.md`. Each one can be added by hand later with the 2-click picker.

---
*Phase: 09-ticket-dependencies*
*Completed: 2026-11-13*

## Self-Check: PASSED
