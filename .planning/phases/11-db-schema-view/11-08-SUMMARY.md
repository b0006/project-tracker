---
phase: 11-db-schema-view
plan: 08
subsystem: UAT (a planning script and a runbook; no app code)
status: complete
tags: [uat, smoke, runbook, mermaid, db-schema, human-checks]
requires:
  - "11-02: db-schema-preview --file and the fixture planktonic_sample.prisma"
  - "11-03: migration 0023 and the generated doc page"
  - "11-04: db-schema-refresh [--file] and the db_schema_refresh job"
  - "11-05 / 11-06: the Docs UI of the generated page and the /github DB schema line (checked by hand)"
provides:
  - ".planning/phases/11-db-schema-view/11-uat-smoke.sh: a no-network smoke that builds generated/db-schema on a temp DB through the real migrations and CLI"
  - ".planning/phases/11-db-schema-view/11-uat-runbook.md: the local UAT stack (Steps A-F) and the six end-of-phase human checks, all pending"
affects: [the verifier's 11-UAT.md, the Phase 11 PR, DBV-01 / DBV-05 / DBV-06 human halves]
tech-stack:
  added: []
  patterns: ["UAT smoke on a mktemp -d SQLite file with env overrides (DATABASE_URL, ATTACHMENTS_DIR, fake JWT_SECRET, empty tokens), removed by a trap"]
key-files:
  created:
    - .planning/phases/11-db-schema-view/11-uat-smoke.sh
    - .planning/phases/11-db-schema-view/11-uat-runbook.md
  modified: []
decisions:
  - "The UAT stack runs with DB_SCHEMA_REPO empty for checks 1-3 and 6; checks 4 and 5 run last and only with the lead's yes, because a worker with the default repo reads api.github.com on its first tick after 03:00 Moscow time and would replace the fixture page"
  - "The plan's test and expected texts are kept verbatim; where the built behaviour words it differently (a --file load names no commit; the CLI prints only the outcome, not the sha) the runbook adds a note under the check instead of changing the expectation"
metrics:
  duration: "~10 min (23:16-23:26 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 35000
  tasks: 2
actuals:
  tokens: 3800     # chars/4 over the added lines of the realized diff (15,093 characters)
  tasks: 2
  commits: 2
plan_head_before: 47004fe7bdd5d7c09fe07e5caf56836ee5cec60d
plan_head_after: 5dfe3e27997517f297b6075545f790ffa22636b9
---

# Phase 11 Plan 08: UAT smoke and runbook for the DB schema view Summary

A no-network smoke script builds `generated/db-schema` from the fixture on a throwaway SQLite file, through the real Alembic migrations and the real `db-schema-preview --file` / `db-schema-refresh --file` CLI, and checks the stored page; it ends `uat smoke: ok`. The runbook gives the lead a local UAT stack on its own database and the six end-of-phase browser checks, each pending, with exact probe fences and network rules.

## What was built

- **`11-uat-smoke.sh`** (bash, `set -euo pipefail`, runs from anywhere in the repo):
  - `T=$(mktemp -d)` with an EXIT trap that removes it. It exports `DATABASE_URL=sqlite+aiosqlite:///$T/uat.db`, `ATTACHMENTS_DIR=$T/att`, a fake dev-only `JWT_SECRET`, `ENVIRONMENT=development`, and empty `GITHUB_TOKEN`, `TELEGRAM_BOT_TOKEN` and `RESEND_API_KEY`. `DB_SCHEMA_REPO` stays at its default, since `--file` makes no network call.
  - The steps are: `alembic upgrade head` (0001 to 0023); `db-schema-preview --file` with output to a file and a grep for `erDiagram` (no pipe into `grep -q`, so `pipefail` cannot fire on SIGPIPE); then `db-schema-refresh --file`, which prints `updated`.
  - Then `sqlite3` checks the page:
    - exactly one `doc_pages` row with path `generated/db-schema`, source `generated` and visibility `team`;
    - its current version's `body_md` has `erDiagram` and `### User`;
    - a second `--file` run prints `unchanged` and leaves one version only.
  - The last line is `uat smoke: ok`. Nothing secret is printed.
- **`11-uat-runbook.md`**:
  - `## Runbook` Steps A-F:
    - A: one environment for all three terminals, a UAT database outside the repo and empty network keys;
    - B: alembic, uvicorn on 8100, the worker and the Vite UI;
    - C: `create-user` for a local lead and a local member, each setting a password on the forced screen;
    - D: the fixture load with `db-schema-refresh --file`;
    - E: a self-written erDiagram for `product/db-schema`, with Cyrillic labels, a `Message` self relation and a `}o--o{` many-to-many;
    - F: the order of the checks and the network rules.
  - `## Checks` 1-6 use the plan's test and `expected:` text verbatim. Each check also has `why human:`, a `note:` and `result: [pending]`.
  - Check 3 lists the exact probe fences: the broken one, a 60,000-character generator to the clipboard (comments take 100,000), and the init directive with an HTML label and a `click` line.
  - Check 6 gives the local MCP setup: a token from the local Settings, `http://localhost:8100/mcp/`, and revoking the token afterwards.
  - A `## Summary` block shows 6 pending, in the 10-UAT format.

## Tasks

| Task | Name | Commit | Files |
| ---- | ---- | ------ | ----- |
| 1 | Tracer: scripted smoke on a fresh DB, runbook with checks 1-6 | 70f73445 | 11-uat-smoke.sh, 11-uat-runbook.md |
| 2 | The end-of-phase human checks (pending, with probes and notes) | 5dfe3e27 | 11-uat-runbook.md |

## Verification

- `bash .planning/phases/11-db-schema-view/11-uat-smoke.sh`: exit 0 and last line `uat smoke: ok`, three times: before the Task 1 commit, after it for the tracer gate, and after Task 2.
- The acceptance greps match:
  - the smoke has `db-schema-refresh --file`, `mktemp -d` and `uat smoke: ok`;
  - `grep -c "^### [1-6]\. "` on the runbook is 6, because the runbook's own steps use `### Step A:` and so on, to keep that count exact;
  - `result: [pending]` appears 6 times.
- Tracer gate: the verify step ran again end to end after the Task 1 commit and passed before Task 2 started.

## Human checks (pending, for the end-of-phase UAT)

None of these was run. The lead batches them at the end ("test will do later"). The verifier copies them into `11-UAT.md`.

1. The generated page at 320 px and desktop, in light and dark mode, as a member and as the lead. **Pending.**
2. The draft-style `product/db-schema` page, plus mermaid in a doc comment, a ticket description and a ticket comment (DBV-05). **Pending.**
3. The parse and size fallbacks and the XSS probes, with no CSP error and no `elk` request. **Pending.**
4. The `/github` DB schema line and `Resync schema` with a local worker. **Pending.** It needs the lead's yes, because the default repo reads api.github.com.
5. One real anonymous `db-schema-refresh` against planktonic, showing the empty state. **Pending, only with the lead's yes.**
6. `get_doc`, `list_docs` and `save_doc` on `generated/db-schema` from a local MCP client. **Pending.**

## Deviations from Plan

### Notes added to the checks (the expectations are unchanged)

**1. [Rule 2 - Correctness of the runbook] The worker reaches GitHub when `DB_SCHEMA_REPO` is at its default**
- **Found during:** Task 2, reading `worker/scheduler.py` (`_db_schema_keys`: `n:<date>` is due on the first tick after 03:00 Moscow time).
- **Issue:** As written, check 4 starts the local worker with the default repo. That is an anonymous read of api.github.com. When GitHub answers, the read replaces the fixture page that check 1 needs with planktonic's empty state.
- **Fix:** Step A starts the stack with `DB_SCHEMA_REPO` empty. Step F orders the checks as 1, 2, 3, 6, then 4 and 5, and marks check 4 "only with the lead's yes", like check 5. It also gives a variant of check 4 that makes no network call: the off state and `db_schema_off`.
- **Commit:** 5dfe3e27

**2. [Rule 1 - Wording] The plan's expected text differs from the built output in two places**
- **Check 1:** the expected text says "the header names the source and commit". A `--file` load records no commit, so the header reads `Generated from the local file planktonic_sample.prisma.`
- **Check 5:** the expected text says the CLI "prints `updated` with planktonic's current commit". The CLI prints only `db-schema-refresh: updated`, and the commit shows on the page and on the `/github` line.
- **Fix:** each check keeps its expected text verbatim and has a note saying what to look for, so the verifier does not record a false failure. No code was changed, as the plan forbids it.
- **Commit:** 5dfe3e27

**3. [Process] STATE.md and ROADMAP.md updated by hand**
- The plan's executor rules say not to edit them, but the dispatching orchestrator asked for both updates. 11-01 to 11-07 were done the same way. DBV-05 and DBV-06 stay **Pending** in REQUIREMENTS.md because their human UAT has not run, so REQUIREMENTS.md is not changed.

## Known Stubs

None. The runbook's `result: [pending]` lines are intentional: they are the human checks.

## Threat Flags

None. The smoke writes only inside its `mktemp -d` folder and the runbook names keys, never values. T-11-38 and T-11-39 are mitigated as planned, and no package was installed (T-11-SC).

## Self-Check: PASSED

- FOUND: .planning/phases/11-db-schema-view/11-uat-smoke.sh
- FOUND: .planning/phases/11-db-schema-view/11-uat-runbook.md
- FOUND: 70f73445 (ancestor of HEAD)
- FOUND: 5dfe3e27 (ancestor of HEAD)
