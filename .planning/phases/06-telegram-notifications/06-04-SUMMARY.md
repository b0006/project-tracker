---
phase: 06-telegram-notifications
plan: 04
subsystem: infra
tags: [telegram, config, deploy, bash, env, worker, prune, retention]

requires:
  - phase: 06-01
    provides: "settings TELEGRAM_BOT_TOKEN / TELEGRAM_API_BASE and the TelegramLinkToken / OutboundTelegram / TelegramState models"
provides:
  - "Settings._production_guard: with ENVIRONMENT=production, TELEGRAM_API_BASE.rstrip('/') must equal https://api.telegram.org (module constant _TELEGRAM_API_BASE); the message names the setting only; an empty token stays allowed"
  - "remote-install.sh '# --- telegram token check' block (tg_ variables) right after the resend check: one WARNING naming TELEGRAM_BOT_TOKEN and deploy/README.md \"Telegram\" when the token is missing or empty; never prints the value, never writes the env file, never fails"
  - ".env.example: TELEGRAM_BOT_TOKEN= uncommented and the seven other TELEGRAM_ keys commented and empty"
  - "jobs.prune: deletes TelegramLinkToken rows older than LINK_RETENTION (used or not) and OutboundTelegram rows in TELEGRAM_FINISHED_STATUSES (sent, failed, skipped) older than OUTBOX_RETENTION"
affects: [06-07, 06-09, 06-11, 06-15]

actuals:
  tokens: 5200
  tasks: 3
  commits: 5
plan_head_before: 4611f1b02a231a0e53023cd8366246e813929d79
plan_head_after: 6dba82e88008dfa5cb54e5cd8afeccdfefd83300

tech-stack:
  added: []
  patterns:
    - "A deploy-script env check copied block for block from the resend check (last line wins, CR, quotes and comment-only values handled, value unset), tested by running the block between its markers"
    - "The env example's TELEGRAM_ lines are matched by a key-line regex, so prose comments never count as keys"

key-files:
  created: []
  modified:
    - api/src/core/config.py
    - api/src/tests/test_settings_guard.py
    - deploy/scripts/remote-install.sh
    - api/src/tests/test_deploy_worker.py
    - .env.example
    - api/src/tests/test_compose_worker.py
    - api/src/worker/jobs.py
    - api/src/tests/test_worker_loop.py

key-decisions:
  - "The allowed Bot API root is one module constant (_TELEGRAM_API_BASE) used both as the field default and by the guard, so the two can never drift"
  - "The guard compares after rstrip('/') only, the same normalisation telegram_client applies; whitespace, http:// or any other host is refused (fail closed)"
  - "Telegram outbound rows that are still pending or sending are kept whatever their age, like pending mail; telegram_state is never pruned"

patterns-established:
  - "Telegram deploy-check tests use FAKE_TG_TOKEN = '123456:test-only-not-a-real-bot-token' and assert neither the token nor its secret part reaches the output"

requirements-completed: [TG-04]

coverage:
  - id: D1
    description: "Production refuses TELEGRAM_API_BASE https://evil.example and http://api.telegram.org with a message naming only the setting (no token, no refused host); accepts the default, a trailing slash and an empty token; development keeps the seam"
    requirement: TG-04
    verification:
      - kind: unit
        ref: "api/src/tests/test_settings_guard.py#test_production_refuses_a_foreign_telegram_api_base"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_settings_guard.py#test_production_accepts_the_telegram_api_base_with_or_without_a_trailing_slash"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_settings_guard.py#test_production_accepts_the_default_telegram_api_base_and_an_empty_token"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_settings_guard.py#test_development_keeps_the_telegram_api_base_seam"
        status: pass
    human_judgment: false
  - id: D2
    description: "remote-install.sh warns exactly once (key name and deploy/README.md \"Telegram\") for a missing, empty, quoted-empty, later-emptied or comment-only token, goes on, never prints the value and never writes the env file; a present plain, quoted or CR-terminated token logs nothing; the block sits after the resend check and before the build"
    requirement: TG-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_deploy_worker.py#test_a_missing_or_empty_telegram_token_warns_once_and_the_deploy_goes_on (7 cases)"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_deploy_worker.py#test_a_present_telegram_token_logs_nothing_and_is_never_printed (4 cases)"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_deploy_worker.py#test_the_telegram_check_runs_after_the_resend_check_and_before_the_build"
        status: pass
    human_judgment: false
  - id: D3
    description: ".env.example names TELEGRAM_BOT_TOKEN once uncommented and the seven other TELEGRAM_ keys once each commented, all empty"
    requirement: TG-04
    verification:
      - kind: unit
        ref: "api/src/tests/test_compose_worker.py#test_env_example_names_the_telegram_settings_without_values"
        status: pass
    human_judgment: false
  - id: D4
    description: "The daily prune drops Telegram link tokens and sent/failed/skipped outbound rows older than 7 days, keeps pending/sending rows and younger rows, and leaves telegram_state alone"
    requirement: TG-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_prune_drops_week_old_telegram_tokens_and_finished_rows"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 04: Telegram deploy safety and retention Summary

**In production the api and the worker now refuse to start when `TELEGRAM_API_BASE` points anywhere but `https://api.telegram.org`, and the error never names the token or the refused host. `remote-install.sh` logs one warning and carries on when `TELEGRAM_BOT_TOKEN` is missing. `.env.example` names every Telegram key with no value. The daily `prune` keeps a week of Telegram link tokens and finished outbound rows and never drops pending work.**

## Performance

- **Duration:** about 15 min
- **Started:** 2026-11-09T02:02Z
- **Completed:** 2026-11-09T02:17Z
- **Tasks:** 3 (5 commits: Task 1 feat; Task 2 RED test, then GREEN feat; Task 3 RED test, then GREEN feat)
- **Files:** 8 modified, none created

## Accomplishments
- **Config guard (A27, T-06-12):** `_production_guard` raises "TELEGRAM_API_BASE must be https://api.telegram.org when ENVIRONMENT=production" when `TELEGRAM_API_BASE.rstrip("/")` is anything else. `hide_input_in_errors=True` was already set, so the validation output carries no input values. A missing token is still accepted (TG-04). The field default and the guard share the constant `_TELEGRAM_API_BASE`.
- **Deploy check (D-13, D-26, T-06-13):** I copied the `# --- telegram token check (Phase 6, D-26): warn, never fail, never print` … `# --- end telegram token check` block from the resend check, using `tg_` variables. It reads the last line, strips CR and surrounding quotes, treats a comment-only value as empty and drops an unquoted ` #` comment. It then tests for emptiness, `unset`s every `tg_` variable, and has no `>>` and no `die`. `bash -n` passes.
- **Env example (D-26):** `TELEGRAM_BOT_TOKEN=` appears after the email keys. The seven other keys each sit on a commented, empty line with one line saying what they mean and their default: `TELEGRAM_API_BASE`, `TELEGRAM_QUIET_HOURS`, `TELEGRAM_DM_MIN_INTERVAL_SECONDS`, `TELEGRAM_DM_MAX_AGE`, `TELEGRAM_SENDS_PER_TICK`, `TELEGRAM_STEP_DEADLINE_SECONDS` and `TELEGRAM_TEXT_BUDGET`.
- **Prune (D-02, D-04, T-06-14):** two deletes sit next to the `AuthLink` and `OutboundEmail` ones, and the docstring has a Phase 6 paragraph. The new constant `TELEGRAM_FINISHED_STATUSES = ("sent", "failed", "skipped")` names the statuses that get pruned.

## Task Commits

1. **Task 1 (tracer): foreign API host refused, missing token warns:** `e81ab35` (feat)
2. **Task 2 RED: env example Telegram keys test:** `d198fb7` (test)
3. **Task 2 GREEN: env example Telegram keys:** `5699345` (feat)
4. **Task 3 RED: prune Telegram rows test:** `2bfa855` (test)
5. **Task 3 GREEN: prune Telegram rows:** `6dba82e` (feat)

## Test counts
- `test_settings_guard.py` + `test_deploy_worker.py`: 84 passed after Task 1. This includes 4 new guard tests and 12 new deploy cases (7 missing/empty, 4 present, 1 order/static).
- `test_compose_worker.py`: 11 passed. The new test failed in the RED run because `TELEGRAM_BOT_TOKEN=` was absent.
- `test_worker_loop.py -k prune`: 3 passed. `-k telegram`: 1 passed. In the RED run the 8-day-old tokens were still there.
- Full api suite: **2803 passed, 3 deselected**, up from 2785 (+18). It was 2801 after Task 1.
- ruff 0.17.2 check and format are clean (228 files). `bash -n deploy/scripts/remote-install.sh` exits 0.
- Contract: I exported `api/openapi.json` and it did not change (`git diff --exit-code`). No ui files were touched, so I did not run the ui suite.

## Tracer feedback gate
Mode was interactive with `human_verify_mode: end-of-phase`, and `<verify>` was automated only. After Task 1 I re-ran it end to end: the listed tests, the full suite at 2801, and ruff. Everything passed, so I went on to Tasks 2 and 3 without a checkpoint.

## TDD Gate Compliance
- Task 2: RED `d198fb7` failed on the missing `TELEGRAM_BOT_TOKEN=` line. GREEN `5699345` made it pass.
- Task 3: RED `2bfa855` failed because the 8-day-old tokens and rows were still there. GREEN `6dba82e` made it pass.
- Neither task needed a refactor commit.

## Decisions Made
See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Hardening] Extra cases beyond the plan's list**
- **Found during:** Tasks 1 and 3
- **What I added:**
  - The deploy tests also cover a single-quoted empty value, a single-quoted present token and a CR-terminated present token.
  - A static test checks the block's position (after the resend check, before `$DC build`) and checks that no `log`/`echo`/`printf`/`die` line names `tg_value`. This mirrors the resend static test.
  - The guard tests also check that development keeps the `TELEGRAM_API_BASE` seam.
  - The prune test also covers a used and an unused old token, and confirms `telegram_state` columns are unchanged.
- **Commits:** e81ab35, 2bfa855

**2. [Small] The env-example test matches key lines with a regex** `(# )?TELEGRAM_[A-Z_]*=`, so a prose comment that mentions a key never counts as one. The same commit adds `import re` to `test_compose_worker.py`.
- **Commit:** d198fb7

**Total deviations:** 2 small additions to tests. **Impact:** no route, schema, migration or compose change.

## Hand-offs for later plans
- **06-15 (deploy/README):** the deploy warning text points at `deploy/README.md "Telegram"`, and that section does not exist yet. 06-15 must add a "Telegram" heading with:
  - the BotFather steps;
  - piping `~/.ulbi/telegram-bot-token` into the box env file without echoing it;
  - the fact that `TELEGRAM_API_BASE` must never be set on the box.
- **Compose:** no compose change is needed. `deploy/compose.yml` passes the whole box env file (`env_file: /etc/ulbi-tracker/ulbi-tracker.env`), so every `TELEGRAM_*` key reaches the api and the worker. This closes the 06-01 hand-off item "the compose env still needs the TELEGRAM_* keys".
- **06-07 / 06-09 (outbox):**
  - The prune deletes `sent`, `failed` and `skipped` rows after 7 days and never deletes `pending` or `sending` rows. A stuck `sending` row therefore stays until the A8 lease recovery moves it on, so the outbox step must do that recovery.
  - Bodies still have to be nulled at the final outcome there (T-06-14).
- **06-11 (link tokens):** tokens of every purpose are pruned 7 days after `created_at`, used or not. Nothing else needs to delete them.
- **Tests:** `FAKE_TG_TOKEN` in `test_deploy_worker.py` and `FAKE_BOT_TOKEN` in `test_settings_guard.py` are the same obviously fake value.

## Issues Encountered
None.

## User Setup Required
None. The orchestrator pipes the token into the box env file at deploy time, which is not part of this plan.

## Next Phase Readiness
The deploy side of TG-04 is in place. A box without a token deploys and runs with Telegram off.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: the 8 modified files are in the 5 commits, and this SUMMARY exists.
- Commits: e81ab35, d198fb7, 5699345, 2bfa855 and 6dba82e are all ancestors of HEAD. I measured 5 commits since 4611f1b.
- Acceptance greps: one `# --- end telegram token check` line; the guard string is in config.py; `^TELEGRAM_BOT_TOKEN=$` matches once; `^# TELEGRAM_[A-Z_]*=$` matches 7; `TELEGRAM_BOT_TOKEN` appears 13 times in test_deploy_worker.py; `TelegramLinkToken` and `OutboundTelegram` are both in jobs.py.
- STATE.md, ROADMAP.md and REQUIREMENTS.md are untouched (lane rule).
