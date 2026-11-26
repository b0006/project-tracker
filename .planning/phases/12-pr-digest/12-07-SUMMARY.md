---
phase: 12-pr-digest
plan: 07
subsystem: uat, telegram, worker
tags: [uat, smoke, pr-digest, telegram, fake-bot-api, runbook]
status: complete

requires:
  - phase: 12-pr-digest
    provides: "12-01..12-06 and the review fixes: the PR store, the hourly pr_digest job, publications, the topic-alone DM send, the 55-minute expiry"
provides:
  - "12-uat-smoke.sh: one command, no network: a mktemp -d SQLite file, the real migrations and CLI, two fake-linked users, the driver, the rows checked in SQLite; last line uat smoke: ok"
  - "12-uat-smoke.py: the real worker tick and send step on the fake Bot API under a travelled clock; a real mode behind --real and PR_DIGEST_REAL_YES=yes that refuses the production bot"
  - "12-uat-runbook.md: the runbook, the local stack and the two end-of-phase human checks"
affects: [12-UAT, phase-12-verification]

actuals:
  tokens: 7070
  tasks: 1
  commits: 1
plan_head_before: ea385413f6d384f1bc91521e0eaa90c3a04f1ad6
plan_head_after: 652498df9a3c078a9beeb4f482025aa3a759d9cd

tech-stack:
  added: []
  patterns:
    - "a UAT driver outside the suite that reuses the tests' fake Bot API (telegram_helpers) and drives loop.tick under time_machine at instants one day or more ahead, so the send step's wall clock is the travelled one"
    - "the travelled base skips Friday and the weekend in TEAM_TZ so the Friday report job (a DM reason) never runs inside the smoke"
    - "a real mode guarded twice (the shell and the driver) and a getMe check against the production bot before the first poll"

key-files:
  created:
    - .planning/phases/12-pr-digest/12-uat-smoke.sh
    - .planning/phases/12-pr-digest/12-uat-smoke.py
    - .planning/phases/12-pr-digest/12-uat-runbook.md
  modified: []

key-decisions:
  - "12-07: the real dev-bot DM check (Tasks 2-3) is PENDING: the lead's yes was not asked in this run; it is batched with Phase 10's pending 10-07 dev-bot check. ADR 0030 Follow-ups already says the result is recorded in this summary, so the ADR was not edited"
  - "12-07: the smoke stores deliveries with github_service.inbox_row + enqueue (no HTTP, no HMAC) and lets the real tick drain them, in both modes"
  - "12-07: the real mode calls getMe before any poll and stops when the bot is @ulbi12_bot (a second poller would steal production updates)"

duration: 14min
completed: 2026-11-26
---

# Phase 12 Plan 07: The PR digest UAT smoke and runbook Summary

**One no-network command (`bash .planning/phases/12-pr-digest/12-uat-smoke.sh`) runs the whole PR digest path on a throwaway database: the real migrations and CLI, stored org `pull_request` deliveries drained by the real worker tick, and the real send step on the fake Bot API. It checks one digest to the lead only, nothing the next hour, one more after a second PR, and the rows in SQLite. The real dev-bot DM check is PENDING (the lead's yes has not been given).**

## Performance

- **Duration:** about 14 min
- **Completed:** 2026-11-26
- **Tasks:** 1 of 3 done (Task 1). Task 2 (`checkpoint:decision`, `blocking-human`) is unanswered, and Task 3 (the real DM) is pending.
- **Files created:** 3

## Accomplishments

- `12-uat-smoke.sh`: the 11-uat-smoke shape. Everything lives in a `mktemp -d` dir removed by a trap. It overrides `DATABASE_URL`, `ATTACHMENTS_DIR` and `WORKER_HEARTBEAT_PATH`, sets a fake dev-only `JWT_SECRET` and `ENVIRONMENT=development`, and empties `GITHUB_TOKEN`, `RESEND_API_KEY` and `DB_SCHEMA_REPO`, so no job reaches GitHub or Resend. It also sets `EMAIL_BACKEND=disabled`, `TELEGRAM_QUIET_HOURS=` (off), the fake token (fake mode) and a fixed `GITHUB_ORG`. It runs `alembic upgrade head` and creates `uat-lead` and `uat-member` with the CLI, discarding the passwords. With `sqlite3` it gives the lead a bound GitHub id that no author has and links both users to fake chats. It then runs the driver and checks SQLite: 2 `github_pull_requests` rows, 1 `telegram_subscriptions` row (the lead's), 2 `outbound_telegram` rows (`pr_digest`, `sent`) and 0 `ticket_git_links`. The last line is `uat smoke: ok`. `--real` without `PR_DIGEST_REAL_YES=yes` exits 2 before anything runs.
- `12-uat-smoke.py`, fake mode: `loop.tick` on `FakeBotApi` under `time_machine.travel`, starting at the next whole hour plus one day (moved on to Monday when that falls on a Friday or a weekend in team time) at second 30. Steps:
  - baseline: the lead is subscribed, the member is not, nothing is queued;
  - PR 1 goes to the store only;
  - one HTML digest goes to the lead with the org PR link, and nothing to the member;
  - the next hour sends nothing;
  - PR 2 arrives and one more digest follows, with PR 2 under **New**, PR 1 under **Waiting for review**, and 2 `sendMessage` calls in all.
  
  Any mismatch prints `uat smoke: FAIL: <step>`. In the green run each tick was `ok`, and the job logged `pr digest: queued 1, …, errors 0` twice.
- Real mode is written but not run. It needs `--real` and `PR_DIGEST_REAL_YES=yes`. Steps:
  - the client is built from the settings (the dev token in the local `api/.env`; refused when empty);
  - `getMe` runs before the first poll, and the run refuses `@ulbi12_bot`;
  - it waits for the cached bot name, then prints the `create_user_link` deep link once;
  - it waits up to 3 minutes for the bind;
  - it runs `pr_digest_service.run` once as the baseline, stores two PRs (the hostile title and a plain one), drains them and runs it again;
  - it waits up to 90 s for `sent` and prints the row's status only.
  
  The hourly job is off (`PR_DIGEST_ENABLED=false`), and so are the quiet hours.
- `12-uat-runbook.md` covers:
  - `## Runbook`: what the smoke proves, a local stack on its own DB, and the real mode's preconditions and command;
  - `## Human checks`, check 1: the `/github` PR digest row on desktop and at 320 px, then off with `PR_DIGEST_ENABLED=false`;
  - check 2: the real dev-bot DM and what to look for, only with the lead's yes.

## Task Commits

1. **Task 1: the tracer smoke, driver and runbook**: `652498df` (test)
2. **Task 2: the lead's yes before a real Telegram message**: PENDING, not asked in this run (`blocking-human`, never auto-approved)
3. **Task 3: one real digest from the dev bot**: PENDING (its precondition, Task 2 answered `dev-bot-now`, is unmet). Nothing was sent to Telegram and no `--real` run was made.

Tracer feedback gate: the Task 1 `<verify>` was re-run end to end after the commit inputs were final, and both automated checks passed (`uat smoke: ok`; the `--real` refusal exit is non-zero).

## Verification

- `bash .planning/phases/12-pr-digest/12-uat-smoke.sh 2>&1 | tail -n 1 | grep -qx "uat smoke: ok"`: pass (about 4 s).
- `PR_DIGEST_REAL_YES= bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real; test $? -ne 0`: pass (exit 2 from the shell guard). The driver refuses on its own too: exit 2 with `--real` and no yes.
- `uvx --offline ruff@0.17.2 check` and `format --check` with `api/pyproject.toml` on the driver: clean.
- Acceptance greps: `PR_DIGEST_REAL_YES` in the driver (3 lines) and `## Human checks` in the runbook (1 line).
- The smoke used its own temp DB only, and no source file was edited (the background full-suite run in this checkout was not touched).

## Pending (the lead's yes)

- **The real dev-bot DM check (Tasks 2-3) is PENDING.** It is batched with Phase 10's pending 10-07 dev-bot check (the same dev bot, the same session). When the lead answers `dev-bot-now`:
  1. The lead puts the dev token in `api/.env` and stops any local worker.
  2. Run `PR_DIGEST_REAL_YES=yes bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real`.
  3. The lead checks the DM against the runbook's "Human checks" 2.
  4. Add one dated line to ADR 0030's Follow-ups (passed, failed or pending), then run `test_doc_outline.py` and `test_docs_bundle.py`.
  
  On `skip-for-now`, add only the pending line to the ADR.
- **Human check 1** (the `/github` jobs row at 320 px and turned off) needs a browser. It is for the end-of-phase UAT (`12-UAT.md`).

## Deviations from Plan

**1. [Rule 2 - Safety] getMe against the production bot before the first poll (real mode)**
- **Found during:** Task 1
- **Issue:** if the production token were in `api/.env` by mistake, the first worker tick's `getUpdates` would steal production updates (T-12-27).
- **Fix:** before any tick, the driver calls `getMe` and refuses when the bot's username is `ulbi12_bot`. It prints only that the bot is not the production one.
- **Files:** `.planning/phases/12-pr-digest/12-uat-smoke.py`. **Commit:** `652498df`

**2. [Rule 3 - Blocking] The Friday report job and the network-reading settings kept out of the smoke**
- **Found during:** Task 1
- **Issue:** a base hour from Friday 15:00 through Sunday in team time would let `friday_drafts` create a `report_reminder` (a DM reason) for the linked member and break the "nothing to the member" check. The default `DB_SCHEMA_REPO` makes the nightly job read GitHub anonymously, and the default `WORKER_HEARTBEAT_PATH` (`/data/…`) does not exist on a laptop.
- **Fix:** the base skips Friday and the weekend. The shell also sets `DB_SCHEMA_REPO=` and `EMAIL_BACKEND=disabled`, points the heartbeat into the temp dir and fixes `GITHUB_ORG`.
- **Files:** `12-uat-smoke.sh`, `12-uat-smoke.py`. **Commit:** `652498df`

**3. [Note] The guard is also in the shell.** `--real` without the yes is refused by the shell before migrating, and again by the driver.

**4. [Orchestrator rule] STATE.md and ROADMAP.md.** The plan's executor rules say not to edit them. This run's orchestrator asked for them to be updated, so they were updated through gsd-tools (or by hand where it refused).

## Known Stubs

None.

## Threat Flags

None. No product code changed. The driver prints statuses and counts only, and the one deep link is printed in real mode only.

## Self-Check: PASSED

- FOUND: .planning/phases/12-pr-digest/12-uat-smoke.sh
- FOUND: .planning/phases/12-pr-digest/12-uat-smoke.py
- FOUND: .planning/phases/12-pr-digest/12-uat-runbook.md
- FOUND: 652498df (an ancestor of HEAD)
