---
phase: 06-telegram-notifications
plan: 12
subsystem: api
status: complete
tags: [telegram, mcp, team-report, cli, outbox, docs, tdd]

requires:
  - phase: 06-11
    provides: "telegram_outbox_service.post_team_report / TeamPostView, already_posted detail naming time and poster, test_telegram_post helpers (bind_team, team_rows, TEAM_CHAT)"
  - phase: 06-07
    provides: "dm rows of outbound_telegram, claim_next_dm / may_get_dms, telegram_format.esc"
  - phase: 06-08
    provides: "LEAD_ONLY_REST_UNCONFIGURED pattern in test_authz_matrix"
provides:
  - "MCP tool post_team_report(cycle='current', confirm=False), lead only (in the service); MCP tool count 30 (cap 30, unchanged)"
  - "Preview result: {applied: false, cycle, chat (untrusted), summary 'S/E submitted', parts [{text (untrusted), chars}], posted {posted_at, posted_by} | null, next_step}; confirm result: {applied: true, cycle, queued, chat (untrusted), posted}"
  - "test_authz_matrix.LEAD_ONLY_MCP_UNCONFIGURED and its two tests (member forbidden before the Telegram check; lead gets telegram_unavailable)"
  - "telegram_outbox_service.queue_test_dm(db, *, user, now) and TEST_DM_TEXT; dedupe scheme t:<uuid4 hex> for test DMs"
  - "CLI: python -m src.cli telegram-test --username U (CLI only, no REST/MCP)"
  - "New service codes on queue_test_dm: 409 telegram_not_linked, 409 telegram_dms_off (plus the existing system_user, account_deactivated, telegram_unavailable)"
  - "_docs/MCP-SETUP.md: 'Всего 30 инструментов', post_team_report row, the team-report-to-Telegram paragraph, the never-auto-approve list"
affects: [06-13, 06-14, 06-15]

actuals:
  tokens: 8300
  tasks: 2
  commits: 3
plan_head_before: e6ce16d2cc18b50111752d1146d336b344eb8158
plan_head_after: 4e8620205d6c8546a3e762618adeec0084be17a3

tech-stack:
  added: []
  patterns:
    - "A thin MCP adapter over a shared service: _actor(db) first, service call, commit, key-first dict with every people-authored string wrapped by untrusted() (names stay plain)"
    - "Lead-only tools that need server config get a LEAD_ONLY_MCP_UNCONFIGURED row, mirroring the REST list, instead of joining LEAD_ONLY_MCP (whose lead case must succeed)"
    - "Operator-only test DM goes through the real outbox as an ordinary dm row with notification_id NULL, so the sender path is exercised exactly"

key-files:
  created: []
  modified:
    - api/src/mcp_server/tools/reports.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/server.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_reports.py
    - api/src/tests/test_authz_matrix.py
    - _docs/MCP-SETUP.md
    - api/src/cli.py
    - api/src/services/telegram_outbox_service.py
    - api/src/tests/test_cli.py

key-decisions:
  - "post_team_report's confirm result adds cycle and posted to the plan's {applied, queued, chat} (additive, so the client can say 'posted at ... by ...')"
  - "queue_test_dm also refuses a linked user with Telegram DMs off (409 telegram_dms_off): claim_next_dm would skip that row as not_eligible, so queuing it would print a false confirmation"
  - "The MCP server instructions now say the lead posts through post_team_report (preview, then confirm) or by hand, and the tracker never posts on its own"

patterns-established:
  - "LEAD_ONLY_MCP_UNCONFIGURED: (tool, args, code) rows for lead-only MCP tools that need server configuration"

requirements-completed: [TG-03, TG-02]

coverage:
  - id: D1
    description: "A lead's AI client previews the team report's Telegram messages (wrapped, nothing written) and posts them only with confirm=true; a second confirm is already_posted"
    requirement: TG-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py#test_post_team_report_previews_then_posts_only_with_confirm"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py#test_post_team_report_needs_a_bound_chat_and_a_submission"
        status: pass
    human_judgment: false
  - id: D2
    description: "A member gets forbidden before any configuration check; a lead with Telegram off gets telegram_unavailable (same codes as REST)"
    requirement: TG-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_member_is_forbidden_on_an_unconfigured_lead_tool"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_lead_gets_the_configuration_code_on_an_unconfigured_lead_tool"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py#test_post_team_report_is_forbidden_for_a_member"
        status: pass
    human_judgment: false
  - id: D3
    description: "30 MCP tools locked with the cap at 30; the Russian guide documents post_team_report and never auto-approves it"
    requirement: TG-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_doc_outline.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "python -m src.cli telegram-test --username U queues one plain test DM for a linked, active, non-system user and the next worker tick sends it; everyone else, and Telegram off, exit 1 with nothing queued"
    requirement: TG-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_cli.py -k telegram (4 tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "A live DM on the box through the real bot (UAT for A31)"
    requirement: TG-02
    verification: []
    human_judgment: true
    rationale: "Needs the production bot token and a real linked account; tests only use the fake Bot API"

duration: 25min
completed: 2026-11-09
---

# Phase 6 Plan 12: MCP post_team_report and the CLI telegram-test Summary

**The lead's AI client can now preview the Friday team report as the exact Telegram messages and post it only with `confirm=true`, through one new MCP tool (29 → 30, cap unchanged). An operator can send one fixed test DM to a linked account with `python -m src.cli telegram-test`.**

## Performance

- **Duration:** about 25 min (two full-suite runs of 6 to 9 min each)
- **Started:** 2026-11-09T05:14:30Z
- **Completed:** 2026-11-09T05:40Z
- **Tasks:** 2 (a tracer and a TDD task)
- **Files modified:** 10

## Accomplishments
- `post_team_report(cycle, confirm)` in `api/src/mcp_server/tools/reports.py` calls `_actor(db)`, then `telegram_outbox_service.post_team_report`, then commits. Every part and the chat title are wrapped in `untrusted()`. The preview carries `next_step`. The `already_posted` detail names the time and the poster.
- The `team_report` docstring and the MCP server instructions no longer say the tracker never posts the report. They point to `post_team_report` (preview, then confirm) or to pasting by hand.
- The locks: `test_mcp.py` counts 30 tools with the cap still at 30. `LEAD_ONLY_MCP_UNCONFIGURED` was added with its two tests. The forced-change MCP matrix picked the new tool up on its own (one more case).
- `_docs/MCP-SETUP.md` (Russian) says 30 tools and 4 report tools. It adds the `post_team_report` row, a short "Командный отчёт в Telegram" paragraph (bold text, not a new heading, so no `docAnchor` case is needed) and an example. The tool is added to the "never auto-approve" list, to the preview/confirm list and to the untrusted-text list. The `team_report` row and example are reworded. The auto-approve arrays are unchanged.
- `telegram_outbox_service.queue_test_dm` and the `telegram-test` command: one `dm` row with `notification_id` NULL, `dedupe_key` `t:<32 hex>`, the escaped fixed body, `not_before = now`, and no notification or bell notice. The command never prints a chat id or the token.

## Task Commits

1. **Task 1: MCP post_team_report (tracer)**: `bb2d4cb` (feat)
2. **Task 2: CLI telegram-test (TDD)**: RED `8bc8e20` (test), GREEN `4e86202` (feat)

## Test counts
- Baseline 3149 passed, 3 deselected.
- After Task 1: 3156 passed. That is 4 new tests in `test_mcp_reports`, 2 in `test_authz_matrix` and 1 forced-change case.
- After Task 2: **3160 passed, 3 deselected**, from 4 new `test_cli -k telegram` tests.
- `ruff check` and `ruff format --check` are clean, and `openapi.json` is unchanged.

## TDD Gate Compliance
- RED `8bc8e20`: all 4 telegram tests failed for the right reason ("No such command 'telegram-test'" / missing `queue_test_dm`).
- GREEN `4e86202`: the 4 tests pass and the full suite is green. No refactor commit was needed.

## Decisions Made
See `key-decisions` in the frontmatter. In short:
- The confirm result also carries `cycle` and `posted`.
- `telegram_dms_off` is refused.
- The server instructions were reworded.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Exported the new tool from the package**
- **Found during:** Task 1.
- **Issue:** The tests call the tools as `src.mcp_server.<tool>`, and `post_team_report` was not re-exported.
- **Fix:** Added it to the import and to `__all__` in `api/src/mcp_server/__init__.py`.
- **Commit:** `bb2d4cb`

**2. [Rule 1 - Bug] The MCP server instructions still said "the tracker never posts it"**
- **Found during:** Task 1.
- **Issue:** The text sent to every AI client contradicted the new tool.
- **Fix:** Reworded `api/src/mcp_server/server.py`. It names `post_team_report` as lead-only and lists its messages and chat title among the wrapped texts.
- **Commit:** `bb2d4cb`

**3. [Rule 2 - Correctness] `queue_test_dm` refuses a user with DMs off**
- **Found during:** Task 2.
- **Issue:** The plan listed unlinked, inactive and system users. A linked user with `telegram_notify` off would get a row that `claim_next_dm` skips as `not_eligible`, while the CLI prints "Queued".
- **Fix:** 409 `telegram_dms_off`, tested.
- **Commit:** `4e86202`

**4. [Test hygiene] `test_cli._env` now sets `TELEGRAM_BOT_TOKEN=""`**
- **Issue:** A developer's `api/.env` token could otherwise leak into CLI subprocess tests. This mirrors the existing `GITHUB_TOKEN` line.
- `_run` takes an `env` override.

**Total deviations:** 1 blocking fix, 1 bug fix, 1 correctness guard and 1 test-hygiene change. Scope is unchanged.

## Threat Flags
None beyond the plan's threat model.
- **T-06-34:** preview by default, everything wrapped, `next_step`, never auto-approved (`test_mcp_setup_doc`).
- **T-06-35:** `_actor` comes first and `require_lead` comes first in the service (`LEAD_ONLY_MCP_UNCONFIGURED`).
- **T-06-36:** CLI only, fixed text, an account that linked itself and is active and non-system with DMs on, and no chat id or token in the output (asserted).

## Known Stubs
None.

## Hand-offs for later plans
- **06-13 (UI button):** nothing needed from this plan. MCP and REST share `post_team_report`.
- **06-14 / 06-15 (docs, runbook, ADR):**
  - CLAUDE.md still says "29 tools" and "The tracker never posts the report". Update it to 30 tools, list `post_team_report` among the lead-only and preview/confirm tools, and reword the report sentence. This plan did not touch CLAUDE.md.
  - Document `python -m src.cli telegram-test --username <u>` in the runbook (`deploy/README.md` "Telegram") and in CLAUDE.md's CLI list, with its codes: `not_found`, `system_user`, `account_deactivated`, `telegram_not_linked`, `telegram_dms_off` and the "Telegram is off" message.
  - Document the dedupe scheme `t:<hex>` next to `n:<id>` and `r:<cycle>:<sha>:K`.
  - The test DM follows the normal DM rules at claim time (the per-chat interval and the quiet hours). At night it waits for the morning, even though the CLI says "within a few seconds". Run the UAT probe outside the quiet hours, or note this in the runbook.
- **UAT (A31):** on the box, `telegram-test --username <your own account>` after linking, then check that the DM arrives.

## Issues Encountered
None blocking. During Task 1 the full-suite run reported "would reformat" for `test_cli.py`. That came from Task 2 tests written while the run was going, and the file was formatted before the RED commit.

## User Setup Required
None. Every test uses the fake Bot API or only queues rows.

## Next Phase Readiness
SC3 "with an explicit confirm over MCP" is met. The A31 verification path exists for UAT.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- FOUND: api/src/mcp_server/tools/reports.py, api/src/cli.py, _docs/MCP-SETUP.md
- FOUND commits: bb2d4cb, 8bc8e20, 4e86202
