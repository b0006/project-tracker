---
phase: 11-db-schema-view
plan: 07
subsystem: docs (ADR, architecture, maintainer notes, runbook, migration notes, MCP guide, changelog, env template), the phase gate
status: complete
tags: [docs, adr, architecture, runbook, migrations, mcp-setup, changelog, gate]
requires:
  - "11-01..11-06: the feature as built (mermaid renderer, parser and generator, migration 0023 and the writer, the refresh job, the Docs UI, the Resync route and status line)"
provides:
  - "ADR 0029 (accepted), indexed, with its docAnchor case"
  - "docs/ARCHITECTURE.md: the DB schema page component row, db_schema_state, doc_pages generated, the job, flow 32, rule 37, security, known gaps, deviations; the flow-32 anchor case"
  - "CLAUDE.md: the DB schema page bullet, the generated-page hard invariant, 0023 / next 0024, the doc_pages batch note, CLI, deploy keys, key file paths"
  - "deploy/README.md GitHub → DB schema page runbook (keys, token or anonymous, triggers, status, CLI on the box, failure codes, --file refused in production, the product/db-schema draft note)"
  - "_docs/MIGRATIONS.md 0023 row and the doc_pages batch note; _docs/MCP-SETUP.md get_doc generated/db-schema; CHANGELOG Phase 11; .env.example DB_SCHEMA_* (commented)"
affects: [11-08 (UAT reads the runbook and the docs), the Phase 11 PR]
tech-stack:
  added: []
  patterns: ["docs edited by exact-match replacement scripts that refuse an ambiguous or missing anchor"]
key-files:
  created:
    - docs/adr/0029-db-schema-view.md
    - .planning/phases/11-db-schema-view/deferred-items.md
  modified:
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - deploy/README.md
    - _docs/MIGRATIONS.md
    - _docs/MCP-SETUP.md
    - CHANGELOG.md
    - .env.example
    - api/src/models/db_schema.py
    - api/src/tests/test_meeting_notify.py
decisions:
  - "ADR 0029's title follows the plan verbatim and stays unquoted in the front matter, like ADR 0025's colon title"
  - "The getErrorCode doc_read_only copy ('maintained in the repo') was left as it is: the server already sends a generator-specific detail for generated pages, the UI never offers a write on one, and EditDoc tests pin the repo wording"
  - "The DB schema page gets its own Components row in ARCHITECTURE (like Meetings and Calendar feed) rather than being spread over the Services and Worker rows only"
metrics:
  duration: "~60 min (22:20-23:20 UTC), most of it two full api runs (22 and 21 min) and two UI runs"
  completed: 2026-11-14
estimate:
  tokens: 75000
  tasks: 3
actuals:
  tokens: 24500    # chars/4 over the added lines of the realized diff (98,084 characters)
  tasks: 3
  commits: 4
plan_head_before: 44ac42501b49bd4eae5aa975a26111c37f713984
plan_head_after: 0879a8cd34afb577503017931d6ea831cb77e913
---

# Phase 11 Plan 07: DB schema view documented, phase gate run Summary

ADR 0029 records the phase's choices. Mermaid 12.2.0 is exactly pinned, strict and lazy. Pages gained the `generated` source. Migration 0023 rebuilds `doc_pages`, a table others reference, with foreign keys off, as a recorded deviation. The schema is read as commits then contents from the worker, with anonymous reads, and parsed by a hand-written parser.

ARCHITECTURE gains the DB schema page row, `db_schema_state`, flow 32 and rule 37. CLAUDE.md, the runbook, the migration notes, the Russian MCP guide, the CHANGELOG and `.env.example` describe the feature as built.

The full gate ran. It found one real miss from 11-04, which is fixed. Its final api run has one remaining failure, a pre-existing wall-clock test, recorded below.

## What was written

- **ADR 0029** (`docs/adr/0029-db-schema-view.md`, accepted, 2026-11-14):
  - Context, six options considered (mermaid 11/12; strict, sandbox or img; `generated` vs `repo`; contents-only vs commits then contents; request time vs worker; Prisma CLI vs parser).
  - Decision: every D-01..D-18 point with the caps 50,000 / 45,000 / 512 KB, the env keys by name, the route and its codes, the job's periods and the seven failure codes. It includes the referenced-table rebuild and why it is safe: foreign keys off, child FKs name the table, and there is no trigger or FTS on `doc_pages`.
  - Consequences: Safari before 17.4, multi-file schemas, the 60 an hour anonymous quota, and the UI contract test that reads an api fixture, so a generator-only change does not run the `ui` CI job.
  - Follow-ups: mermaid 12.3.0 is eligible on 2026-11-17, and the deferred ideas.
  - Indexed in `docs/adr/README.md`, with a `docAnchor.cases.json` case.
- **docs/ARCHITECTURE.md:**
  - The intro sentence.
  - Core kernel: `prisma_schema`, `schema_doc`. Services: `db_schema_service`. CLI: `db-schema-preview`, `db-schema-refresh`.
  - Models and migrations: `0023`, next `0024`.
  - The Docs row: three sources, `GeneratedTag`, `RESERVED_ROOTS`, `MermaidBlock`.
  - A new **DB schema page** component row.
  - The Worker row (the job and `runners.refresh_db_schema`), Integrations (`GitHubClient.public`, `latest_commit_for_path`, `get_file`) and "Extended by".
  - Data model: `doc_pages` (generated, VARCHAR(16), 0023, the rebuild), `doc_page_versions` (`source_ref` = commit sha) and a new `db_schema_state` row.
  - Flow 11 (the network job without a token, its periods, the jobs page names) and flow 15 (generated pages are `doc_read_only`).
  - New **flow 32** with 10 steps and **rule 37**.
  - The Deploy topology keys bullet.
  - Security: the CSP unchanged and the build grep, a Diagrams bullet, a DB schema page bullet.
  - Four Known gaps and the Deviations entry.
  - The flow-32 heading and anchor (`32-db-schema-page-push-nightly-resync--fetch--generate--page`) were added to the ARCHITECTURE anchor case.
- **CLAUDE.md:**
  - The architecture summary block (core, services, the GitHub client, `0001..0023`).
  - MCP: no new tool, and what `get_doc generated/db-schema` / `save_doc` do.
  - Worker (`db_schema_refresh`), GitHub (the Resync route, the `db_schema` status block) and Docs (three sources, generated pages, mermaid).
  - A new **DB schema page** bullet: keys, anonymous reads and quota, the change test with `GENERATOR_VERSION`, triggers, Resync 202/409/429, coalescing, caps, the seven codes, multi-file, CLI.
  - The Migrations invariant (0023, the `doc_pages` rebuild with its three checks, next `0024_<slug>.py`) and a new hard invariant: the generated page has one writer, plus the mermaid security rule.
  - Two CLI quick commands, the deploy key names, `latest 0023_db_schema.py` and seven new Key file paths rows.
- **deploy/README.md:**
  - The worker duties line.
  - `### DB schema page` under GitHub:
    - the `product/db-schema` draft note (DBV-05's lead step)
    - a keys table with defaults and what an empty `DB_SCHEMA_REPO` does
    - token or anonymous, with the per-check cost
    - the three triggers, including that only the org hook delivers planktonic's pushes
    - reading the status line, and `$DC exec worker python -m src.cli db-schema-refresh`
    - `--file` refused in production
    - a failure-code table with what to do for each code
- **_docs/MIGRATIONS.md:** the count (twenty-three, next `0024`), the `0023_db_schema` row (rebuild, the state table, deploy safety, the parking downgrade), and the batch note naming `doc_pages` with its three checks; `tickets` and `comments` stay forbidden.
- **_docs/MCP-SETUP.md:** one Russian sentence in «Документация»: `get_doc(path="generated/db-schema")` reads the self-refreshing schema page, and it cannot be changed (`doc_read_only`).
- **CHANGELOG.md:** `## Unreleased — Phase 11: DB Schema View (migration 0023; MCP 37 of 37)` above Phase 10.
- **.env.example:**
  - the three `DB_SCHEMA_*` keys, commented, with one-line meanings;
  - the `GITHUB_TOKEN` comment no longer claims the tracker never calls GitHub without a token.
- **`DbSchemaState.source_key` comment** now says `"<repo>|<branch>|<path>"`, or `"file"` after `--file`, as 11-04 asked. This is a comment only, so `alembic check` stays clean.

No doc holds a token, an env value or personal detail. Keys are named only, and the runbook's commands print outcomes and codes.

## Tasks

| Task | Name | Commit | Files |
|---|---|---|---|
| 1 | Tracer: ADR 0029 written, indexed, served with matching anchors | affd24e4 | docs/adr/0029-db-schema-view.md, docs/adr/README.md, docAnchor.cases.json |
| 2 | ARCHITECTURE flow 32 / rule 37, CLAUDE.md, runbook, MIGRATIONS, MCP guide, CHANGELOG, .env.example | 13d38023 | the eight docs, docAnchor.cases.json, api/src/models/db_schema.py (comment) |
| 2 (add-on) | The runbook's `product/db-schema` draft note | 0879a8cd | deploy/README.md |
| 3 | The phase gate; fix found by it | 3e1ac0bf | api/src/tests/test_meeting_notify.py |

## The gate (Task 3), exact results

The final head is 0879a8cd.

| Check | Result |
|---|---|
| Full api suite, run 1 (head 13d38023, 22 min 26 s) | **1 failed, 6871 passed, 3 deselected**. The failure, `test_meeting_notify.py::test_the_jobs_view_lists_the_job_and_its_switch_turns_it_off`, came from 11-04 (see Deviations) and was fixed in 3e1ac0bf. |
| Full api suite, run 2 (final head 0879a8cd, 21 min 20 s) | **1 failed, 6871 passed, 3 deselected**. The meeting-notify test passed. The one failure is `test_cli.py::test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes`: a pre-existing Phase 6 wall-clock test that fails when it runs at minute 59 Moscow time. It passed in run 1 and passed alone right after (`1 passed`). Not fixed here, recorded in `deferred-items.md`. |
| `uvx ruff@0.17.2 check .` / `format --check .` | All checks passed; 350 files already formatted (final head) |
| Alembic on a scratch DB (`DATABASE_URL` in the scratchpad) | `upgrade head` ran 0001 → 0023; `alembic check`: "No new upgrade operations detected."; `alembic heads`: `0023 (head)`, exactly one |
| Full UI suite `--maxWorkers=4`, run 1 (alongside the api run, tsc, eslint and the build) | 1 failed, 3321 passed (161 files). The failure was `PhaseEditor.test.tsx` "renumbers 5 to 5.5", the known timing flake in Phase 10's deferred-items. It passed alone (50/50). |
| Full UI suite `--maxWorkers=4`, run 2 (alone, after every UI-affecting commit) | **161 files, 3322 tests passed** |
| `cd ui && npx tsc -b && npx eslint .` | both exit 0 |
| `npm run build` | ok in 18.7 s. Mermaid chunks: `mermaid.core` 668.26 kB (162.62 kB gzip), `erDiagram` 30.71 kB (10.47 kB gzip), `dagre` 46.12 kB (16.44 kB gzip), `elk` 1,477.08 kB (452.73 kB gzip; emitted, never requested under `layout: 'dagre'`). |
| No-eval grep (`new Function(` or a bare `eval(` over `dist/assets/*.js`) | nothing found |
| `git diff --exit-code 2db39f3c -- ui/nginx.conf` | empty: the CSP is unchanged |
| Contract: `export_openapi` + `codegen` | no diff against the committed files. Against the phase base 2db39f3c, only 11-06's planned route and `db_schema` block differ (`api/openapi.json` +199/-3, `trackerApi.ts` +37). |
| MCP tool count | 37 (`mcp.list_tools()`) |
| Task 1/2 verify (`test_doc_outline`, `test_docs_bundle`, `test_docs_sync`, `test_mcp_setup_doc`; `npm test -- docAnchor`) | 154, then 160 passed; docAnchor 81 passed |

The api run 2 is not fully green: one test failed, and it is the pre-existing minute-59 wall-clock bug outside this phase's files. Every Phase 11 test and every test this plan touched passed on the final head.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The meeting_notify jobs-view test missed `db_schema_refresh`**
- **Found during:** Task 3 (full api run 1)
- **Issue:** 11-04 registered `db_schema_refresh` last in `JOBS` and updated `test_github_status.py`'s exact job list. `test_meeting_notify.py` (Phase 7) asserts the same exact list and was not updated, so the full suite failed. 11-04 ran only targeted families, so it never saw this.
- **Fix:** added `"db_schema_refresh"` at the end of that list. `test_meeting_notify.py` + `test_github_status.py`: 71 passed. Ruff clean.
- **Files modified:** api/src/tests/test_meeting_notify.py (owned by 11-04's area)
- **Commit:** 3e1ac0bf

**2. [Rule 2 - Missing] The runbook names the lead's `product/db-schema` step**
- The plan's objective mentions DBV-05's note for the lead, but its task list had no place for it. One paragraph was added to the runbook's DB schema page subsection: New page, path `product/db-schema`, paste the draft.
- **Commit:** 0879a8cd

**3. [Docs accuracy] `.env.example`'s `GITHUB_TOKEN` comment** said "Empty: the tracker never calls GitHub", which has been false since 11-04 (anonymous schema reads). It was reworded in 13d38023.

**Orchestrator override:** the plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md, but the orchestrator's success criteria ask for STATE and ROADMAP updates. The orchestrator's instruction was followed, as in 11-01..11-06.

### Deferred (out of scope)

- `test_cli.py::test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes` fails whenever it runs at xx:59 Moscow time. Its minute-59 guard moves the window's start past the current hour. This is Phase 6 test code that Phase 11 did not touch. Details and the suggested fix are in `.planning/phases/11-db-schema-view/deferred-items.md`.
- The `PhaseEditor` UI timing flake under load is already in Phase 10's deferred-items.

## Requirements

- **DBV-06 is not marked complete.** The ADR, ARCHITECTURE, CLAUDE.md, deploy/README and CHANGELOG describe the feature, the OpenAPI and codegen files are committed, and the full UI suite is green. But the requirement also needs UAT at 320 px (11-08), and the final api run has the one pre-existing time-of-day failure above.
- **DBV-05 is not marked complete.** The runbook now tells the lead how to paste `product/db-schema`, but the paste itself and the comment check belong to 11-08's UAT.

## Known Stubs

None.

## Threat Flags

None. These are docs, a test fixture, a comment and one test list. T-11-35 is mitigated: env key names only, with no token, value or personal detail; the diff was reviewed for anything secret-shaped. T-11-36 is mitigated: ADR 0029, the MIGRATIONS batch note and the Deviations entry. T-11-37 is mitigated: the runbook says `--file` is refused in production. T-11-SC holds: no package was installed.

## Self-Check: PASSED

- FOUND: docs/adr/0029-db-schema-view.md, .planning/phases/11-db-schema-view/deferred-items.md; acceptance greps hit (`id: 0029`, the index row, the docAnchor case, `### 32. DB schema page`, `37. `, `32-db-schema-page`, `db_schema_service` and `0024_` in CLAUDE.md, `DB_SCHEMA_REPO` in deploy/README.md and .env.example, `0023_db_schema` in MIGRATIONS, `generated/db-schema` in MCP-SETUP, `Phase 11: DB Schema View` in CHANGELOG)
- FOUND commits: affd24e4, 13d38023, 3e1ac0bf, 0879a8cd (all ancestors of HEAD)
