---
phase: 12-pr-digest
plan: 06
status: complete
requirements: [PRD-04, PRD-05]
completed: 2026-11-25
---

# 12-06 Summary — /github jobs row, docs and the full local gate

The executor finished Tasks 1-2 and the in-gate fixes, then stopped when the session restarted before writing this summary; the orchestrator ran the full gate itself at 779acce8 and wrote this file.

## Commits
- 67b4dd59 feat(12-06): the /github jobs card shows the PR digest job, on and turned off
- 395d980e docs(12-06): ADR 0030 and ARCHITECTURE flow 33 and rule 38, with matching anchor cases
- 42d0bfe2 fix(12-06): docs_sync stays the last docs-era DB job, with pr_digest registered after it
- 1eaae798 docs(12-06): CLAUDE.md, the runbook's PR digest part, the 0024 migration notes, CHANGELOG and .env.example
- 779acce8 fix(12-06): the digest's log-line test holds in the full suite's order

## Full local gate (HEAD 779acce8)
| Check | Result |
|---|---|
| api `pytest -q --ignore-glob='* 2.py'` | 7678 passed, 3 deselected (load test), 0 failed (14 min 11 s) |
| ruff check + format (`--extend-exclude '* 2.py'`) | clean, 362 files |
| alembic on a scratch DB | upgrade to 0024, `alembic check` no new operations, one head (0024) |
| ui `npm test -- --maxWorkers=4` | 161 files, 3335 tests passed |
| ui `tsc` | `tsc -b` fails only on untracked iCloud copies (`src/**/* 2.tsx`, 114 errors, 0 in tracked files); with those excluded (temporary tsconfig extending tsconfig.app.json) tsc is clean |
| ui `eslint . --ignore-pattern '**/* 2.*'` | clean |
| `vite build` | ok |
| OpenAPI export + codegen | no diff |

## Note
The untracked iCloud duplicates (`* 2.py`, `* 2.tsx`, `* 2.md`) are not part of the repo; deleting them is the lead's call. Until then `tsc -b`/`npm run build` fail locally on them.
