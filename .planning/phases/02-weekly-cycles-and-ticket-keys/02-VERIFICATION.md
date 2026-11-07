---
phase: 02-weekly-cycles-and-ticket-keys
verified: 2026-11-07T12:47:00Z
status: passed
score: 99/99 must-haves verified
covered_files: [".planning/WINDOWS.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-01-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-01-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-02-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-02-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-03-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-03-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-04-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-04-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-05-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-05-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-06-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-06-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-07-PLAN.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-07-SUMMARY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-SECURITY.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-UAT.md",".planning/phases/02-weekly-cycles-and-ticket-keys/02-UI-SPEC.md","CHANGELOG.md","CLAUDE.md","_docs/MCP-SETUP.md","api/alembic/versions/0009_weekly_cycles.py","api/alembic/versions/0010_ticket_key_watermark.py","api/openapi.json","api/pyproject.toml","api/src/api/v1/__init__.py","api/src/api/v1/comments.py","api/src/api/v1/cycles.py","api/src/api/v1/dashboard.py","api/src/api/v1/labels.py","api/src/api/v1/ticket_responses.py","api/src/api/v1/tickets.py","api/src/core/config.py","api/src/core/cycle_calendar.py","api/src/core/enums.py","api/src/core/errors.py","api/src/core/ticket_keys.py","api/src/export_openapi.py","api/src/main.py","api/src/mcp_server/__init__.py","api/src/mcp_server/serializers.py","api/src/mcp_server/server.py","api/src/mcp_server/tools/__init__.py","api/src/mcp_server/tools/cycles.py","api/src/mcp_server/tools/tickets.py","api/src/models/__init__.py","api/src/models/cycle.py","api/src/models/ticket.py","api/src/models/ticket_key_watermark.py","api/src/schemas/__init__.py","api/src/schemas/cycle.py","api/src/schemas/event.py","api/src/schemas/search.py","api/src/schemas/ticket.py","api/src/services/cycle_service.py","api/src/services/event_logger.py","api/src/services/search_service.py","api/src/services/ticket_service.py","api/src/tests/conftest.py","api/src/tests/test_authz_matrix.py","api/src/tests/test_cycle_badges.py","api/src/tests/test_cycle_calendar.py","api/src/tests/test_cycle_invariants.py","api/src/tests/test_cycles.py","api/src/tests/test_cycles_filters.py","api/src/tests/test_cycles_plan.py","api/src/tests/test_cycles_take.py","api/src/tests/test_label_caps.py","api/src/tests/test_mcp.py","api/src/tests/test_mcp_cycles.py","api/src/tests/test_mcp_setup_doc.py","api/src/tests/test_mcp_untrusted.py","api/src/tests/test_migrations.py","api/src/tests/test_ticket_key_watermark.py","api/src/tests/test_ticket_keys.py","api/src/tests/test_ticket_patch_nulls.py","api/src/tests/test_ticket_ref_strict.py","api/src/tests/test_validation_errors.py","docs/ARCHITECTURE.md","docs/adr/0011-fsd-boundary-lint-deferred.md","docs/adr/0013-time-machine-instead-of-freezegun.md","docs/adr/0014-lazy-cycle-lifecycle-on-read-paths.md","docs/adr/README.md","ui/src/App.tsx","ui/src/app/providers/ErrorBoundary/AppErrorBoundary.test.tsx","ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx","ui/src/app/providers/ErrorBoundary/index.ts","ui/src/app/providers/router/AppRouter.tsx","ui/src/entities/Cycle/api/cacheTags.ts","ui/src/entities/Cycle/index.ts","ui/src/entities/Cycle/lib/formatCycleRange.test.ts","ui/src/entities/Cycle/lib/formatCycleRange.ts","ui/src/entities/Cycle/lib/parseCycleRef.ts","ui/src/entities/Cycle/lib/planSkipReasonCopy.ts","ui/src/entities/Cycle/lib/useCycleLabels.ts","ui/src/entities/Cycle/model/types.ts","ui/src/entities/Notification/index.ts","ui/src/entities/Notification/lib/describeEvent.test.ts","ui/src/entities/Notification/lib/describeEvent.ts","ui/src/entities/Notification/model/types.ts","ui/src/entities/Ticket/api/ticketApi.test.ts","ui/src/entities/Ticket/api/ticketApi.ts","ui/src/entities/Ticket/index.ts","ui/src/entities/Ticket/model/types.ts","ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.test.tsx","ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.tsx","ui/src/entities/Ticket/ui/TicketBadges/index.ts","ui/src/entities/Ticket/ui/TicketKey/TicketKey.test.tsx","ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx","ui/src/entities/Ticket/ui/TicketKey/index.ts","ui/src/features/CloseCycle/CloseCycleButton.test.tsx","ui/src/features/CloseCycle/CloseCycleButton.tsx","ui/src/features/CloseCycle/index.ts","ui/src/features/CopyBranch/CopyBranchButton.test.tsx","ui/src/features/CopyBranch/CopyBranchButton.tsx","ui/src/features/CopyBranch/index.ts","ui/src/features/CreateTicket/CreateTicketModal.test.tsx","ui/src/features/CreateTicket/CreateTicketModal.tsx","ui/src/features/EditTicket/TicketSidebar.tsx","ui/src/features/EditTicket/TitleAndBody.tsx","ui/src/features/PlanCycle/PlanBar.tsx","ui/src/features/PlanCycle/PlanCandidates.tsx","ui/src/features/PlanCycle/PlanCycle.test.tsx","ui/src/features/PlanCycle/PlanReviewModal.tsx","ui/src/features/PlanCycle/index.ts","ui/src/features/PlanCycle/usePlanMode.ts","ui/src/features/TakeTicket/TakeButton.test.tsx","ui/src/features/TakeTicket/TakeButton.tsx","ui/src/features/TakeTicket/index.ts","ui/src/pages/BoardPage/BoardPage.test.tsx","ui/src/pages/BoardPage/BoardPage.tsx","ui/src/pages/CyclesPage/CyclesPage.test.tsx","ui/src/pages/CyclesPage/CyclesPage.tsx","ui/src/pages/CyclesPage/index.ts","ui/src/pages/MyBacklogPage/MyBacklogPage.test.tsx","ui/src/pages/MyBacklogPage/MyBacklogPage.tsx","ui/src/pages/TicketPage/TicketPage.test.tsx","ui/src/pages/TicketPage/TicketPage.tsx","ui/src/pages/TicketPage/ui/TicketCycleRow.tsx","ui/src/shared/api/generated/trackerApi.ts","ui/src/shared/api/getErrorCode.test.ts","ui/src/shared/api/getErrorCode.ts","ui/src/shared/api/rtkApi.ts","ui/src/shared/const/router.ts","ui/src/shared/lib/plural.ts","ui/src/shared/lib/tickets/ticketKey.test.ts","ui/src/shared/lib/tickets/ticketKey.ts","ui/src/shared/ui/ErrorBoundary/ErrorBoundary.tsx","ui/src/shared/ui/ErrorBoundary/index.ts","ui/src/shared/ui/Markdown/Markdown.test.tsx","ui/src/shared/ui/Markdown/Markdown.tsx","ui/src/widgets/ActivityTimeline/ActivityTimeline.test.tsx","ui/src/widgets/ActivityTimeline/ActivityTimeline.tsx","ui/src/widgets/AppShell/AppShell.tsx","ui/src/widgets/CycleHistory/CycleHistory.test.tsx","ui/src/widgets/CycleHistory/CycleHistory.tsx","ui/src/widgets/CycleHistory/index.ts","ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx","ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx","ui/src/widgets/CycleTicketTable/index.ts","ui/src/widgets/CycleTicketTable/sortTickets.ts","ui/src/widgets/Header/Header.test.tsx","ui/src/widgets/Header/Header.tsx","ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx","ui/src/widgets/KanbanBoard/KanbanBoard.tsx","ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx","ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx","ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx","ui/src/widgets/QuickOpen/QuickOpen.test.tsx","ui/src/widgets/QuickOpen/QuickOpen.tsx","ui/src/widgets/QuickOpen/index.ts","ui/src/widgets/QuickOpen/useQuickOpenShortcut.test.tsx","ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts","ui/src/widgets/RecentActivityPanel/RecentActivityPanel.test.tsx","ui/src/widgets/RecentActivityPanel/RecentActivityPanel.tsx","ui/src/widgets/Sidebar/Sidebar.test.tsx","ui/src/widgets/Sidebar/Sidebar.tsx","ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx","ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx","ui/src/widgets/TicketFilterBar/TicketLoadAlert.test.tsx","ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx","ui/src/widgets/TicketFilterBar/cycleFilter.ts","ui/src/widgets/TicketFilterBar/index.ts","ui/src/widgets/TicketList/TicketList.test.tsx","ui/src/widgets/TicketList/TicketList.tsx","ui/src/widgets/TicketListView/TicketListView.test.tsx","ui/src/widgets/TicketListView/TicketListView.tsx","ui/src/widgets/UnassignedPanel/UnassignedPanel.tsx","ui/src/widgets/UnassignedPanel/index.ts"]
covered_digest: "v3:sha256:818feae5dff2b229f246b750aa8d4970e4c5952dbba8a0492c2c36e34f1752d0"
behavior_unverified: 0
overrides_applied: 0
insufficient_spec: 0
flagged_prohibitions: 0
re_verification:
  previous_status: human_needed
  previous_score: 91/94
  gaps_closed:
    - "02-05 backstop: Plan-mode Affix bar at 768px wraps and covers no row (WINDOWS #1), observed in a real browser on the production build (UAT 14, re-tested after 02-07)"
    - "02-06 backstop: Carried ×12 + Mid-cycle badges wrap inside board cards at 1280/1024px (WINDOWS #2), observed in a real browser (UAT 13, re-tested after 02-07)"
    - "02-06 backstop: ?cycle=current survives a fresh load with 'This week' selected (WINDOWS #3), observed in a real browser (UAT 12)"
    - "UAT gap G-02-13: the UL-n key stays on one line on 1024px board cards (02-07, unit + browser re-test)"
    - "UAT gap G-02-14: Cycles table keeps a 260px Title floor and scrolls at 768px (02-07, unit + browser re-test)"
    - "UAT gap G-02-18: row checkboxes are named 'Add UL-n to the plan' / 'Select UL-n' (02-07, unit + browser accessibility-tree re-test)"
    - "Human item: MCP over real HTTP with an MCP client (UAT 15/17, official SDK streamable-HTTP client, real skut_ tokens)"
    - "Human item: 4 judgment-tier prohibitions and 1 unenforced test-tier prohibition (UAT 19; FSD lint deferral is ADR 0011, status accepted, deciders include the lead)"
  gaps_remaining: []
  regressions: []
---

# Phase 2: Weekly Cycles and Ticket Keys Verification Report

**Phase Goal:** As a team lead, I want to plan each Monday–Friday cycle while members take its unassigned tickets by UL-n key from the UI or their AI client, so that the week's plan stays accurate and unfinished work carries over without manual bookkeeping.
**Mode:** mvp (the user-story format passed `user-story.validate` in the initial run; the goal text is unchanged)
**Verified:** 2026-11-07T12:47:00Z
**Status:** passed
**Re-verification:** Yes. The previous report (2026-11-07T06:20:00Z, human_needed, 91/94) went stale when gap-closure plan 02-07 changed covered UI files (TicketKey, CycleTicketTable, PlanCandidates, TicketList, KanbanBoard). Its human items are now resolved with evidence in `02-UAT.md`.

## Re-verification summary (2026-11-07T12:47Z)

What changed since the initial run and what I checked:

1. **02-07 must-haves against the code.** I read all five changed source files.
   - `TicketKey.tsx` has `KEY_STYLE = { whiteSpace: 'nowrap', flexShrink: 0 }` (not exported).
   - The `KanbanBoard.tsx` card header has `flexWrap: 'wrap', gap: 4`, and `TicketKey` is its direct first child.
   - `CycleTicketTable.tsx`:
     - `TITLE_MIN_WIDTH = 260`;
     - `scrollX = 260 + Σ numeric column widths`, passed as `scroll={{ x: scrollX }}`;
     - the Title column has no `width` and no `minWidth`, and keeps `ellipsis: { showTitle: false }`;
     - the Title `Flex` has `wrap`, and the link keeps its one-line ellipsis and native `title`.
   - `PlanCandidates.tsx`: `candidateCheckbox` returns `aria-label` "Add {key} to the plan", typed with the widened `LabelledCheckbox` (no type assertion), and wired as `getCheckboxProps`.
   - `TicketList.tsx`: `selectCheckbox` returns "Select {key || formatTicketKey(id)}", wired as `getCheckboxProps`.
   - `verify.artifacts`: 5/5 passed (exit 0). `verify.key-links`: 3/3 verified (exit 0).
   - The tests assert the rendered geometry, not the props: table `808px` and `920px` with `table-layout: fixed`, a 260 remainder from the `colgroup > col` widths, and `ant-flex-wrap-wrap` on the title link's parent. They also query by role and name, and assert `toHaveAccessibleName()` on every checkbox.
   - The UI-SPEC has 3 `G-02-1[348]` references.
   - `git diff --stat 7895a8a -- api/ ui/src/shared/api/generated/ ui/package.json ui/package-lock.json` is empty, so 02-07 changed only the UI: no API, contract or dependency change.
   - Commits `bc4e8f4`, `5424c4b`, `938b043` and `4f0170e` exist (`verify.commits`: all valid).
2. **Gates re-run by me.**
   - Backend 808 passed. UI 51 files / 407 tests passed. Build and lint exit 0.
   - Empty DB `upgrade head` 0001→0010; `alembic check` clean; one head.
   - Export is byte-identical, and codegen shows no drift. See Behavioral Spot-Checks.
3. **Backstop and browser truths.** The 3 previously abstained truths (`insufficient_spec`) and the 2 new 02-07 backstop truths have direct real-browser observations on the production build in `02-UAT.md` (tests 12, 13 and 14, with the 13 and 14 re-tests after 02-07). That is the explicit evidence the backstop rule asks for. All 5 are VERIFIED.
4. **Human items.**
   - The MCP smoke is resolved by UAT 15/17: a real HTTP MCP client with real tokens.
   - The 5 flagged prohibitions are resolved by UAT 19. I re-checked each in the current code, and all hold. The test-tier one, "EditTicket must not import TakeTicket", has no enforcing check by design: ADR 0011 (`status: accepted`, deciders "Andrew (lead), Claude") defers FSD boundary lint.
   - Nothing is left for a human. The status is **passed**.

Provenance note: `02-UAT.md` was run by the orchestrator in YOLO mode under the user's delegation ("the user is asleep and asked the orchestrator to verify the work itself"), not by a human at the keyboard. The browser observations are first-hand, from a real browser in the desktop app. The judgment-tier prohibition verdicts and the MCP client choice are agent judgments made under that delegation. The test-tier deferral rests on ADR 0011, a decision the lead took part in.

## User Flow Coverage (MVP)

| # | Story step | Expected | Evidence in codebase | Status |
|---|---|---|---|---|
| 1 | Week exists with no one creating it | `ensure_current` creates and activates the ISO week; exactly one active | `cycle_service.ensure_current` (L290-311); partial unique index `uq_cycles_one_active` present on a fresh `upgrade head` DB (re-confirmed this run); `test_two_racing_first_requests_leave_one_active_cycle` (file DB) passes | VERIFIED |
| 2 | Lead plans Mon–Fri week (UI or AI client) | Preview, then apply; lead-only; current or next only | `cycle_service.plan_cycle` (`require_lead` first, one path for preview/apply); REST `POST /cycles/{cycle}/plan`, MCP `plan_cycle(apply=False)`; UI Plan mode, `PlanReviewModal` sends `apply:false` then `apply:true`; candidates now named "Add UL-n to the plan" (02-07); UAT 8 end to end in the browser | VERIFIED |
| 3 | Members take unassigned tickets by UL-n | Single action, race-safe, by key | `cycle_service.take_ticket`; REST `POST /tickets/{ticket_ref}/take`, MCP `take_ticket(ticket)`; `TakeButton` on Cycles page + ticket page; `test_two_members_racing_for_one_ticket_leave_one_winner`, `test_mcp_take_ticket_by_key_or_number`; UAT 7 (browser + REST race + MCP) | VERIFIED |
| 4 | Week's plan stays accurate | IN_PROGRESS auto-add; badges; filters | `ticket_service.update_ticket`/`create_ticket` → `cycle_service.auto_add`; `ticket_cycle_info` on every ticket response; `?cycle=` filter; membership invariant test; UAT 10, 12, 13 | VERIFIED |
| 5 | Unfinished work carries over without bookkeeping (outcome) | Lazy idempotent close, carry-over, Carried ×N, history, W53 | `_close` + `ensure_current`; `test_monday_midnight_msk_closes_the_week_and_carries_open_work`, `test_two_get_requests_after_the_boundary_write_one_set_of_events`, `test_a_gap_of_weeks_carries_once_and_creates_no_empty_weeks`, `test_carried_through_the_new_year_counts_two` (W52→W53→2027-W01, carry_count 2); UAT 11 | VERIFIED |

The outcome clause holds in code, under test, and in the browser and over HTTP.

## Goal Achievement

### Roadmap Success Criteria (the contract)

| # | Success criterion | Status | Evidence |
|---|---|---|---|
| SC1 | `UL-n` shown on the board, in lists, on the ticket page, in search, REST and MCP; `UL-42`/`42` both accepted; one-click `git checkout -b feat/UL-42-<slug>` | VERIFIED | `core/ticket_keys.py`. I ran `parse_ticket_ref` directly: it accepts `UL-42`, `ul-42`, ` UL-42 `, `42`, `#42`, `42`, and rejects `''`, `UL-`, `UL-0`, `UL-−1`, `UL-4.2`, `UL-42x`, `XX-42`, a 20-digit ref, `٤٢`, `0`, `True` and `3.0` with `invalid_ticket_key`. `branch_name(42, "Починить логин; rm -rf / \`whoami\` $(x) 🚀 Émigré", "BUG")` gives `fix/UL-42-pochinit-login-rm-rf-whoami-x-emigre`; all-emoji gives `feat/UL-42`. `test_ticket_keys.py` (REST by key, 422/404, search exact hit first). UI: `TicketKey` (now `nowrap` + `flex-shrink: 0`, 02-07), `/tickets/42` rewrites to `/tickets/UL-42` (TicketPage test, UAT 3), `CopyBranchButton` copies `git checkout -b ${branchName}` (server value). The only `#${id}` left in `ui/src` is the user-id fallback in `useUsersById`, which is allowed. |
| SC2 | Current cycle auto-exists, ISO week shown Mon–Fri MSK, one active; board/lists filter This/Next week; lead adds/removes for current/next in UI or via previewed AI plan | VERIFIED | I computed W53 directly: `bounds(2026,53,MSK)` = [2026-12-27T21:00Z, 2027-01-03T21:00Z), `next_week` = 2027-W01, `first_last_day` = Dec 28 to Jan 1. Sunday 2026-11-08 20:59:59Z falls in W45 and 21:00:00Z in W46. `TicketFilterBar` Segmented (aria-label "Cycle") is wired on the board and the lists; `test_rest_cycle_filter` keeps the unfiltered order. Plan mode and MCP `plan_cycle` preview, then apply. The browser backstops (WINDOWS #1 and #3) were observed in UAT 14 and 12. |
| SC3 | Member sees unassigned in current cycle, takes in one action (UI or MCP); IN_PROGRESS adds to current cycle marked mid-cycle | VERIFIED | `cycle_unassigned` (open, no `TicketAssignee` row) and `GET /cycles/{cycle}/unassigned` feed the `UnassignedPanel` and the MCP `cycle_status.unassigned` list. `auto_add` is reached from `update_ticket` (L233-236, L321-323) and from `create_ticket` (L178-182). The negative transitions (IN_REVIEW, TODO, BLOCKED) are tested (`test_cycles_plan.py` L374). The board toast reads "Added to this week as mid-cycle work." only when `added_mid_cycle` is true (KanbanBoard tests). |
| SC4 | Week closes on its own; repeat changes nothing; unfinished carry with Carried ×N; history planned/mid-cycle/slipped; holds across 2026-W53 | VERIFIED | `_close`: outcomes, carry through `add_ticket` → `update_ticket(cycle_reason="carry_over")` → `log_event(notify=False)`, `summary_json`. Repeating the boundary GET writes no second set of events. Closing an already-closed cycle returns `already_closed: true`. `cycle_history` returns 5 groups. `TicketBadges` on board, list, Cycles table and ticket page; badge wrap observed at 1280/1024px (UAT 13). W53 carry test passes. |
| SC5 | AI client does all of the above with flat verb tools taking human keys; close needs confirm; bodies/comments delimited untrusted; guide lists every tool | VERIFIED | I listed the live tools in-process: exactly 18. `test_tool_names_are_exactly_the_eighteen_and_never_handle_passwords` and `test_no_tool_multiplexes_through_action` cover the surface. `close_cycle(confirm=False)` and `plan_cycle(apply=False)` preview by default. `untrusted()` comes with 23 tests, including timing tests on 100k adversarial bodies. `_docs/MCP-SETUP.md` names all 18 tools (each found in backticks), and its autoApprove/alwaysAllow arrays hold only the 10 read tools. Over real HTTP, UAT 15/17 used the official MCP SDK streamable-HTTP client with per-user `skut_` tokens: 18 tools, key or number refs, `true` rejected, `<untrusted-data>` wrapping, plan/close preview by default, member `forbidden`. |

### Plan must-have truths (94, across 02-01..02-07)

| Plan | Truths | Verified | Notes |
|---|---|---|---|
| 02-01 keys + MCP conventions | 16 | 16 | All 4 key links WIRED; 5/5 artifacts pass. |
| 02-02 UI keys, Copy branch, Quick open | 10 | 10 | Backstop "snippet `<img onerror>` renders as literal text": I ran the named test singly (`renders snippet <b> markers as strong text and never as HTML`) and it passes. Structural check: `renderSnippet` emits only strings and `<Text strong>`, and `ui/src` has no `dangerouslySetInnerHTML` anywhere. Counted as VERIFIED on direct evidence. |
| 02-03 cycle core | 16 | 16 | The key-link tool flagged the `cycle_reason="carry_over"` literal as missing. The wiring exists one hop removed: `_close` calls `add_ticket(reason="carry_over")`, which calls `update_ticket(..., cycle_reason=reason)` (L151-153, L260-262). I count it WIRED by manual trace. |
| 02-04 take, plan, auto-add, filters | 16 | 16 | Backstop "two concurrent plan applies serialize under BEGIN IMMEDIATE without a lost update": the executor's `test_two_concurrent_applies_both_land` passes. I also ran my own held-out probe (`probe_plan_race.py`): 3 engines on one file DB, overlapping applies to current and next with a shared ticket, 15 iterations. Results: 15/15 clean, exactly one active cycle, membership invariant intact, no lost ticket, the shared ticket added once, and CYCLE_CHANGE events equal to the applied adds. |
| 02-05 Cycles page | 18 | 18 | Backstop W53 labels: held-out vitest probe, 2/2 passed (initial run). Backstop "Affix bar at 768px" (previously ABSTAINED): now VERIFIED. UAT 14 saw it in a real browser on the production build: the Plan bar wraps to two lines and covers nothing, and the re-test after 02-07 still shows this. |
| 02-06 filter, badges, Cycle row, describeEvent | 13 | 13 | Previously ABSTAINED, now VERIFIED. "URL round-trip survives a real reload": UAT 12, `/board?cycle=current` loaded fresh with "This week" selected and only cycle tickets. "Badge wrap at 1280/1024": UAT 13, badges wrap inside the card at both widths, re-tested after 02-07. |
| 02-07 gap closure (G-02-13/14/18) | 5 | 5 | G-02-13: `TicketKey.test.tsx` (2 tests, `toHaveStyle` nowrap/flex-shrink 0) + KanbanBoard header-wrap test. G-02-14: CycleTicketTable 808/920px, 260 remainder, wrap class. G-02-18: role+name queries and `toHaveAccessibleName()` on every checkbox (PlanCycle, TicketList). Backstop 1024px key on one line: UAT 13 re-test. Backstop 768px Plan mode readable titles, horizontal scroll, Carried shown in full: UAT 14 re-test. |

**Score:** 99/99 truths verified (5 roadmap SCs + 94 plan truths). behavior_unverified 0, insufficient_spec 0 (it was 3).

Method note: every plan truth was checked against code and mapped to tests in the suites I ran (backend 808 passed, UI 407 passed). In the initial run I read `cycle_service.py`, `ticket_keys.py`, `cycle_calendar.py`, the REST and MCP cycle adapters and the key UI files in full. In this run I read the five 02-07 source files and their new tests in full. Other UI truths (copy strings, loading and error states) rest on their named component tests passing, plus spot greps of the source.

### Required Artifacts

| Plan | Artifacts (verify.artifacts) | Status |
|---|---|---|
| 02-01 | 5/5 | VERIFIED |
| 02-02 | 4/4 | VERIFIED |
| 02-03 | 8/8 | VERIFIED |
| 02-04 | 5/5 | VERIFIED |
| 02-05 | 5/5 | VERIFIED |
| 02-06 | 4/4 | VERIFIED |
| 02-07 | 5/5 | VERIFIED (re-verification run, exit 0) |

No artifact is a stub. `cycle_service.py` is 836 lines of real queries. The scan found no debt markers (TBD/FIXME/XXX) and no placeholder implementations in any phase-touched file. The 02-07 files were scanned again: the only hits are the `TODO` ticket-status value, not markers.

### Key Link Verification

| Plan | Result | Note |
|---|---|---|
| 02-01 | 4/4 WIRED | |
| 02-02 | 4/4 WIRED | |
| 02-03 | 5/5 WIRED (1 by manual trace) | carry-over reaches `update_ticket` through `add_ticket(reason=...)` |
| 02-04 | 4/4 WIRED | `cycle_service.auto_add`, `require_lead(actor)`, `cycle_filter`, `ticket_cycle_info` |
| 02-05 | 3/3 WIRED | |
| 02-06 | 3/3 WIRED | |
| 02-07 | 3/3 WIRED | header `flexWrap: 'wrap'` with TicketKey as direct child; `scroll={{ x: scrollX }}`; `getCheckboxProps: candidateCheckbox` / `selectCheckbox` |

Every REST cycle handler commits, GETs included (`cycles.py` L78, 91, 109, 123, 139, 165, 195). Every MCP cycle tool calls `_actor(db)` first and then commits.

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|---|---|---|---|---|
| `CyclesPage` | cycle, tickets, counts | `useGetCycleQuery` → `GET /cycles/{cycle}` → `cycle_service.cycle_detail` (SQL on `cycles`/`tickets`) | yes | FLOWING |
| `UnassignedPanel` | unassigned tickets | `GET /cycles/{cycle}/unassigned` → `cycle_unassigned` (NOT EXISTS on `ticket_assignees`) | yes | FLOWING |
| `TicketBadges` | `carry_count`, `added_mid_cycle` | `tickets_to_responses` → `ticket_cycle_info` (2 batched queries on `cycle_tickets`) | yes | FLOWING |
| `CycleHistory` | 5 groups | `cycle_history` → join `cycle_tickets`/`tickets` | yes | FLOWING |
| Board/lists cycle filter | `?cycle=` | URL → `useListTicketsQuery` → `cycle_service.cycle_filter` | yes | FLOWING |
| Row checkbox `aria-label` (02-07) | `t.key` | server-derived ticket key in the row record (fallback `formatTicketKey(id)`); no user text | yes | FLOWING |

### Behavioral Spot-Checks and Suites

Re-run by the verifier at 2026-11-07T12:4xZ (after 02-07):

| Check | Command | Result | Status |
|---|---|---|---|
| Backend suite | `cd api && .venv/bin/python -m pytest -q` | 808 passed, 2 warnings, 70.8 s | PASS |
| UI tests | `cd ui && npm test` | 51 files, 407 tests passed (was 50/399) | PASS |
| UI build | `npm run build` (`tsc -b && vite build`) | exit 0; only the chunk-size warning | PASS |
| UI lint | `npm run lint` | exit 0, no problems | PASS |
| Migrations, empty DB | `DATABASE_URL=<scratch>.db alembic upgrade head` | 0001→0010 applied; `tickets_ai/au/ad`, `uq_cycles_one_active`, `ix_tickets_cycle_id` present | PASS |
| `alembic check` | | "No new upgrade operations detected." | PASS |
| One head | `alembic heads` | `0010 (head)`, count 1 | PASS |
| Contract: export | `python -m src.export_openapi <scratch>` vs `api/openapi.json` | byte-identical (`cmp`) | PASS |
| Contract: codegen | `@rtk-query/codegen-openapi` with the repo config re-pointed to scratch output | identical to `generated/trackerApi.ts` except line 1, the `rtkApi` import path, which differs only because the output location changed | PASS |
| 02-07 artifacts / links | `verify.artifacts` / `verify.key-links` on 02-07-PLAN.md | 5/5, 3/3 (exit 0 both) | PASS |
| 02-07 commits | `verify.commits bc4e8f4 5424c4b 938b043 4f0170e` | all valid | PASS |

From the initial run (not affected by 02-07, which is UI-only):

| Check | Result | Status |
|---|---|---|
| Ruff `uvx ruff@0.17.2 check . && format --check .` | all checks passed | PASS |
| MCP surface `mcp.list_tools()` | 18 tools: add_comment, board, close_cycle, create_ticket, cycle_history, cycle_status, get_ticket, list_cycles, list_tickets, my_work, plan_cycle, search, set_user_active, set_user_role, take_ticket, ticket_history, update_ticket, whoami | PASS |
| Held-out: concurrent plan applies | 15/15 clean | PASS |
| Held-out: W53 rendering | 2/2 passed | PASS |
| Single named test: snippet XSS | 1 passed | PASS |
| Summary commit hashes (initial) | 61/61 exist | PASS |

### Real-browser and HTTP evidence (02-UAT.md)

| Truth / item | UAT test | Observation | Status |
|---|---|---|---|
| WINDOWS #1 Plan bar at 768px | 14 (+ re-test after 02-07) | bar wraps, covers nothing; titles read in full, table scrolls, badges wrap under the title | VERIFIED |
| WINDOWS #2 badge wrap 1280/1024 | 13 (+ re-test after 02-07) | badges wrap inside cards at both widths; key on one line, tags below it | VERIFIED |
| WINDOWS #3 filter survives reload | 12 | `/board?cycle=current` fresh load keeps "This week" and filters | VERIFIED |
| Checkbox names in the a11y tree | 18 re-test | "Add UL-11 to the plan", "Select UL-9"/"Select UL-8", "Select all" | VERIFIED |
| MCP over real HTTP | 15, 17 | official SDK streamable-HTTP client, real tokens | VERIFIED |
| Prohibitions | 19 | count line only, no configuration; FSD holds; lint deferral accepted (ADR 0011) | RESOLVED |

### Probe Execution

There are no `scripts/*/tests/probe-*.sh` probes, and none is declared in the plans (02-07 included). Step 7c does not apply. The held-out probes above were written by the verifier in the initial run.

### Requirements Coverage

| Requirement | Source plan(s) | Status | Evidence |
|---|---|---|---|
| KEY-01 | 02-01, 02-02, 02-07 | SATISFIED | derived keys, `parse_ticket_ref`, REST `{ticket_ref}`, MCP `TicketRefInput`, exact search hit, UI `TicketKey` (readable at narrow widths after 02-07) and the `/tickets/UL-42` route; the 0010 watermark keeps keys from ever being reused |
| KEY-02 | 02-01, 02-02 | SATISFIED | server-side `branch_name`, `CopyBranchButton` |
| CYC-01 | 02-03, 02-05 | SATISFIED | `cycle_calendar.py`, migration 0009, `ensure_current`, one active (partial index + race test) |
| CYC-02 | 02-04, 02-05, 02-07 | SATISFIED | `plan_cycle` preview/apply, lead-only, current/next only; Plan-mode table readable at 768px and candidates named (02-07) |
| CYC-03 | 02-04, 02-05, 02-06 | SATISFIED | unassigned list, `take_ticket` REST/MCP/UI |
| CYC-04 | 02-04, 02-06 | SATISFIED | `auto_add`, mid-cycle badge, toast |
| CYC-05 | 02-03, 02-05 | SATISFIED | lazy idempotent close, carry-over, early close with confirm |
| CYC-06 | 02-03, 02-04, 02-05, 02-06 | SATISFIED | `carry_count`, Carried ×N badge, 5-group history |
| CYC-07 | 02-04, 02-06 | SATISFIED | `?cycle=` filter (REST + MCP), All · This week · Next week Segmented |
| MCP-01 | 02-01, 02-03, 02-04 | SATISFIED | 18 flat verb tools with human keys |
| MCP-02 | 02-03, 02-04 | SATISFIED | `plan_cycle(apply=False)`, `close_cycle(confirm=False)` |
| MCP-03 | 02-01, 02-03, 02-04 | SATISFIED | `untrusted()` wrapping; guide lists all 18 tools under `test_mcp_setup_doc.py` |

No requirement is orphaned. REQUIREMENTS.md maps exactly these 12 IDs to Phase 2, and the plans claim every one.

### Prohibitions (ADR-550)

| Plan | Prohibition | Tier | Disposition |
|---|---|---|---|
| 02-01 | malformed/oversized ref never 500 or another ticket | test | enforced: `test_parse_rejects`, `test_too_long_ref_is_422_not_500`, `test_ticket_ref_strict.py`; observed directly |
| 02-01 | branch_name only `[a-z0-9/-]` | test | enforced: `test_branch_is_shell_safe`; observed directly |
| 02-01 | MCP user text always wrapped, wrapper unforgeable | test | enforced: `test_mcp_untrusted.py` (23 tests) |
| 02-01 / 02-04 | guide never auto-approves write tools | test | enforced: `test_auto_approve_arrays_are_read_only` |
| 02-01 | no delete/user-creation/password tools, no `action=` | test | enforced: `test_tool_names_are_exactly_the_eighteen...`, `test_no_tool_multiplexes_through_action` |
| 02-01 / 02-03 / 02-04 | services never commit; no hand-written events | test | enforced: `test_layering.py` |
| 02-01 / 02-04 / 02-07 | no hand-edit of generated client | test | enforced: CI contract job, re-run by the verifier, no drift |
| 02-02 | Quick open never renders HTML | test | enforced: QuickOpen injection test |
| 02-02 | UI never builds the branch | test | enforced: CopyBranchButton tests |
| 02-02 | Cmd+K keeps New ticket as the default first row | test | enforced: QuickOpen tests |
| 02-02 | FSD direction (TicketPage slot, Markdown imports shared only) | judgment | RESOLVED (UAT 19). Re-checked: `shared/ui/Markdown/Markdown.tsx` imports only third-party packages and `@/shared/*` |
| 02-03 | lazy close and carry notify nobody, status/assignees untouched | test | enforced: `test_monday_midnight...` (notification counts), `test_cycles_plan.py` L335 |
| 02-03 | no re-activation; repeat writes nothing | test | enforced: `test_two_get_requests_after_the_boundary_write_one_set_of_events` |
| 02-03 | no inflated carry across a gap | test | enforced: `test_a_gap_of_weeks_carries_once...` |
| 02-03 | close writes only with confirm; member forbidden before parse | test | enforced: `test_member_cannot_close_a_cycle`, MCP equivalents |
| 02-03 | no sprint points, velocity or cycle configuration | judgment | RESOLVED (UAT 19: count line only, no configuration, seen in the browser). Re-checked: no points/velocity/capacity in CyclesPage or CycleHistory |
| 02-03 | 0009 no batch mode, FTS triggers survive | test | enforced: `test_migrations.py`, `test_migration_guard.py`; triggers seen on a fresh DB (re-confirmed) |
| 02-04 | take assigns only the caller, never changes status | test | enforced: `test_cycles_take.py` |
| 02-04 | member can't plan; preview writes nothing | test | enforced |
| 02-04 | no planning of past or beyond-next cycles | test | enforced: `cycle_read_only` assertions |
| 02-04 | auto-add only into IN_PROGRESS, no own notification | test | enforced |
| 02-04 | unfiltered lists unchanged | test | enforced: `test_rest_cycle_filter` |
| 02-05 | Plan/Close/Plan mode hidden for members; server still the boundary | test | enforced: CyclesPage member tests, authz matrix; UAT 9 |
| 02-05 | Close needs preview then danger confirm; never on past/planned | test | enforced: CloseCycleButton and CyclesPage tests |
| 02-05 | no progress bars, points or per-person counts | judgment | RESOLVED (UAT 19). `CyclesPage.tsx` L148 documents the rule; only the count line renders |
| 02-05 | FSD (features never import features; hooks via entities/Cycle) | judgment | RESOLVED (UAT 19). Re-checked: TakeTicket, PlanCycle, CloseCycle and CopyBranch import no `@/features`, `@/widgets` or `@/pages`; no file outside `shared/` and `entities/Cycle` imports `shared/api/generated` |
| 02-06 | All is the default and writes no URL parameter | test | enforced: TicketFilterBar and BoardPage tests |
| 02-06 | badges never color-only | test | enforced: TicketBadges tests (aria-label + icon + text) |
| 02-06 | toast never claims mid-cycle when false or when the cycle is unchanged | test | enforced: KanbanBoard tests |
| 02-06 | EditTicket must not import TakeTicket | test | RESOLVED by accepted deferral. It holds today (re-checked: the only feature import in `features/EditTicket/` is the pre-existing `MarkdownEditor` in TitleAndBody). No lint guard exists, by decision: ADR 0011 "Defer FSD boundary lint", `status: accepted`, deciders "Andrew (lead), Claude"; UAT 19 records the acceptance |
| 02-07 | aria-label holds only the server-derived key, no user text (T-02-28) | test | enforced: role+name tests assert the exact "Add UL-n to the plan" / "Select UL-n" names; source builds the label from `t.key` / `formatTicketKey(id)` only |
| 02-07 | no package added | test | enforced: `git diff --stat 7895a8a -- ui/package.json ui/package-lock.json` empty |

0 prohibitions remain flagged (5 before this run).

### Security

`02-SECURITY.md`: `status: verified`, `threats_open: 0`. 02-07 adds T-02-28 (aria-label) and T-02-SC (npm). Both are mitigated as described above.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| (none in phase-2 files, 02-07 included) | | TBD/FIXME/XXX | | none found |
| `ui/src/features/EditTicket/TitleAndBody.tsx` | 5 | feature → feature import (`MarkdownEditor`) | Info | Inherited from the SkuTickr seed (commit 230ae8a); deferred in IN-UI-10 |
| `ui/src/entities/User/model/selectors.ts`, `ui/src/shared/lib/theme/index.ts`, `ui/src/shared/lib/hooks/useAppDispatch.ts` | | upward imports into `app/` | Info | Pre-existing and not touched by this phase; FSD lint is deferred (ADR 0011) |
| `docs/ARCHITECTURE.md` | 39-40 | `cycles`/`cycle_tickets` rows don't name migration 0009 (only `tickets.cycle_id` says "added in 0009") | Info | Documentation precision only |
| `.planning/.../02-REVIEW-DISPOSITION.md` | frontmatter | IN-API-04 and IN-R2-01 marked `deferred` in frontmatter but "partly" in the table | Info | Bookkeeping only |
| `ui/src/features/PlanCycle/PlanCandidates.tsx` | `scroll={{ x: 720 }}` | ellipsis Title leaves about 160px next to the selection column at narrow widths | Info | Flagged out of scope by 02-07. The UAT 14 re-test at 768px in Plan mode raised no issue, and titles keep a native `title`. The same `TITLE_MIN_WIDTH` derivation applies if it is ever reported |
| `_docs/MCP-SETUP.md` (third-party clients) | | no Cline/OpenCode/Zed client was run; the protocol path was exercised with the official SDK client (UAT 17) | Info | Residual risk is limited to client-specific config syntax in the guide. Worth trying a real client after deploy; not blocking |

The review history shows 22 critical and warning findings, all fixed with regression tests (their commits were verified in the initial run). 32 info items are deferred and none of them blocks the goal.

### Documentation checks (from the initial run, unaffected by 02-07)

- `docs/ARCHITECTURE.md`:
  - **Cycles seam:** described in Components L12-16, Data model L37-40, Request flows §7 Lazy cycle lifecycle and §8 Planning/take/auto-add, Rule 14, and Security L153-154.
  - **Keys:** Rule 12 and the `ticket_key_watermark` row.
  - **MCP conventions:** Rule 13 (flat verbs, `TicketRefInput`, `_actor` first, `untrusted()`, preview/confirm, the doc test).
  - **Migrations:** 0010 is described (L30, L38); 0009 only through `tickets.cycle_id` (info above). ADRs 0013/0014 exist and are indexed.
- `_docs/MCP-SETUP.md`: "Всего 18 инструментов" ("18 tools in total"), a row for every tool, the preview → apply flow, `plan_cycle`/`close_cycle`/`take_ticket`/`update_ticket` never auto-approved, read-only config arrays.
- `02-UI-SPEC.md`: records the three 02-07 contract changes (3 `G-02-1[348]` references).

### Phase 1 regression

`test_forced_change.py`, `test_authz_matrix.py` (extended with the cycle routes and tools) and every other Phase 1 suite are inside the 808 passing backend tests. CI-equivalent gates are green: migrations, contract, UI lint, tests and build (ruff from the initial run; 02-07 touched no Python).

### Human Verification Required

None. The five items from the initial report are resolved:

1. **Plan-mode bar at 768px:** UAT 14 and its re-test.
2. **Badge wrap at 1280/1024px:** UAT 13 and its re-test.
3. **Filter survives reload:** UAT 12.
4. **MCP client smoke:** UAT 15/17, using the official SDK client over HTTP. A third-party client is an optional post-deploy check, listed under Info.
5. **Flagged prohibitions:** UAT 19, ADR 0011, and the verifier's re-check above.

### Gaps Summary

No gaps.
- Every roadmap success criterion and requirement is backed by real code that is wired end to end, and data flows from SQL to the UI.
- Gap-closure plan 02-07 closed the three UAT gaps:
  - G-02-13: the key wrapped one character per line;
  - G-02-14: the Cycles titles were crushed at 768px;
  - G-02-18: the checkboxes had no names.
  Each fix is asserted on the rendered DOM and was re-observed in a real browser.
- I re-ran every gate after 02-07:
  - 808 backend tests and 407 UI tests;
  - build and lint;
  - migrations on an empty DB, `alembic check` and one head;
  - contract export and codegen.
- The three browser-only backstops and the two new 02-07 backstops have first-hand real-browser evidence.
- No prohibition remains flagged.

Status: **passed**.

---

_Verified: 2026-11-07T12:47:00Z (re-verification; initial 2026-11-07T06:20:00Z)_
_Verifier: Claude (gsd-verifier)_
