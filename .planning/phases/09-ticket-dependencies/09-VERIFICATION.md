---
phase: 09-ticket-dependencies
verified: 2026-11-13T05:20:40Z
status: passed
score: 76/76 must-haves verified (5 browser checks by 09-UAT.md, 14/14 at 320 px)
covered_files: [".planning/phases/09-ticket-dependencies/09-01-PLAN.md", ".planning/phases/09-ticket-dependencies/09-01-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-02-PLAN.md", ".planning/phases/09-ticket-dependencies/09-02-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-03-PLAN.md", ".planning/phases/09-ticket-dependencies/09-03-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-04-PLAN.md", ".planning/phases/09-ticket-dependencies/09-04-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-05-PLAN.md", ".planning/phases/09-ticket-dependencies/09-05-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-06-PLAN.md", ".planning/phases/09-ticket-dependencies/09-06-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-07-PLAN.md", ".planning/phases/09-ticket-dependencies/09-07-SUMMARY.md", ".planning/phases/09-ticket-dependencies/09-08-PLAN.md", ".planning/phases/09-ticket-dependencies/09-08-SUMMARY.md", "CHANGELOG.md", "CLAUDE.md", "_docs/MCP-SETUP.md", "_docs/MIGRATIONS.md", "api/alembic/versions/0022_ticket_links.py", "api/openapi.json", "api/src/api/v1/roadmap.py", "api/src/api/v1/ticket_responses.py", "api/src/api/v1/tickets.py", "api/src/cli.py", "api/src/core/dep_graph.py", "api/src/core/dependency_backfill.py", "api/src/core/dependency_lines.py", "api/src/core/enums.py", "api/src/core/errors.py", "api/src/main.py", "api/src/mcp_server/serializers.py", "api/src/mcp_server/server.py", "api/src/mcp_server/tools/roadmap.py", "api/src/mcp_server/tools/tickets.py", "api/src/models/__init__.py", "api/src/models/ticket_link.py", "api/src/schemas/__init__.py", "api/src/schemas/phase.py", "api/src/schemas/ticket.py", "api/src/services/authz.py", "api/src/services/dependency_service.py", "api/src/services/roadmap_service.py", "api/src/services/ticket_service.py", "deploy/README.md", "docs/ARCHITECTURE.md", "docs/adr/0027-ticket-dependency-links.md", "docs/adr/README.md", "ui/src/entities/Notification/lib/describeEvent.ts", "ui/src/entities/Notification/model/types.ts", "ui/src/entities/Phase/api/cacheTags.ts", "ui/src/entities/Phase/index.ts", "ui/src/entities/Phase/model/types.ts", "ui/src/entities/Ticket/api/ticketApi.ts", "ui/src/entities/Ticket/index.ts", "ui/src/entities/Ticket/lib/dependencies.ts", "ui/src/entities/Ticket/lib/readiness.ts", "ui/src/entities/Ticket/model/types.ts", "ui/src/entities/Ticket/ui/DependencyMarks/DependencyMarks.tsx", "ui/src/entities/Ticket/ui/DependencyMarks/index.ts", "ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.css", "ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx", "ui/src/entities/Ticket/ui/DependencyTree/index.ts", "ui/src/entities/Ticket/ui/DependencyTree/treeData.ts", "ui/src/entities/Ticket/ui/ReadinessTag/ReadinessTag.tsx", "ui/src/entities/Ticket/ui/ReadinessTag/index.ts", "ui/src/features/EditTicketDependencies/DependencyPicker.tsx", "ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx", "ui/src/features/EditTicketDependencies/index.ts", "ui/src/features/EditTicketDependencies/pickerOptions.ts", "ui/src/features/EditTicketDependencies/useDebouncedValue.ts", "ui/src/pages/PhasePage/PhasePage.tsx", "ui/src/pages/TicketPage/TicketPage.tsx", "ui/src/shared/api/generated/trackerApi.ts", "ui/src/shared/api/getErrorCode.ts", "ui/src/shared/api/rtkApi.ts", "ui/src/shared/lib/docAnchor.cases.json", "ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx", "ui/src/widgets/CycleTicketTable/sortTickets.ts", "ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.css", "ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.tsx", "ui/src/widgets/PhaseDependencyGraph/index.ts"]
covered_digest: "v4:sha256:8db1e5cf1eee309f70c8d2a0569ba7a232d8b2e76c5a0af408ee1e6776176e98"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "As a lead, open a ticket that needs and blocks several tickets (one with a long Russian title) at 320 x 800; open Show tree in both directions with a deep chain"
    expected: "The Dependencies card's rows wrap or clamp to 2 lines, keys never break, the + Needs / + Blocks / x controls fit; the tree scrolls sideways inside its own role=region box; the page itself never scrolls sideways (document width stays 320)"
    why_human: "Layout at 320 px depends on real CSS layout; jsdom has no layout engine, so the vitest suites can only assert the structure (region, overflowX, clamps), not the rendered width"
  - test: "Open a roadmap phase page with linked tickets at 320 x 800: the Table view's Readiness column, then the Graph view (?view=graph)"
    expected: "Readiness tags wrap inside the 200 px cell between keys, only the table scrolls inside its card; in Graph the levels stack as full-width sections below md and nothing scrolls the page sideways; from md up the levels are 240 px columns scrolling inside their region"
    why_human: "Same reason: responsive breakpoints and overflow are only observable in a real browser"
  - test: "Compare a ticket with status BLOCKED to a ticket showing a 'Blocked by UL-x' readiness tag and a 'Ready' tag in the same table, in light and dark theme"
    expected: "The readiness tags (outlined, hourglass / check / node icons, warning or success preset) read clearly differently from the filled red BLOCKED status tag (D-16)"
    why_human: "Visual distinctness is a perception judgement; the code check only proves the icons, presets and the absence of the error colour"
---

# Phase 9: Ticket Dependencies Verification Report

**Phase Goal:** As a lead running small vertical tickets, I want real "needs" links between tickets, so that every ticket shows what it needs and whether those are closed, what it blocks, a dependency tree, and the phase page shows which tickets are ready to start, blocked, or blocking others — without anyone reading dependency lines in ticket bodies.
**Verified:** 2026-11-13T05:20:40Z
**Status:** human_needed
**Re-verification:** No. This is the first verification. It ran against HEAD 0d0684ca on `feat/ticket-deps` (merge base with main: 82df59da), after the code-review fixes (09-REVIEW-FIX.md, 9 of 9) and the security audit.
**Evidence base:** the code at HEAD (file:line below), test runs made for this report (listed under Behavioral Spot-Checks), a migration run on a scratch DB, a fresh OpenAPI export, a codegen run into a scratch directory, and a fresh run of the backfill dry run. SUMMARY, REVIEW and SECURITY claims were not used as evidence.

## User Flow Coverage (MVP mode)

ROADMAP marks the phase `mode: mvp`. The goal says "I want real 'needs' links", not the canonical "I want to …", so `user-story.validate` reports it invalid (the same wording issue Phase 8 had; see Info). The role, capability and outcome are still unambiguous, so the flow is verified against them.

| # | Step | Expected | Evidence in code at HEAD | Status |
|---|------|----------|--------------------------|--------|
| 1 | The lead (or a sub-lead) links "UL-12 needs UL-7" | Two clicks on the ticket page, or REST / MCP; a plain member is refused | `EditTicketDependencies.tsx:213` (`selectCanAssignOthers`), `:274-278` pick → `addDependency`; `ticketApi.ts:286-287` PUT `/tickets/{key}/dependencies/{dep}`; `tickets.py:386-399` → `ticket_service.add_dependency` (`:809`) → `update_ticket` → `authz.ensure_dependency_change_allowed` (`authz.py:76-87`) | ✓ |
| 2 | Every ticket shows what it needs and whether they are closed, and what it blocks | Needs with ✓/✗ and status; Blocks | `dependency_service.ticket_block` (`dependency_service.py:123-151`, closed = `CLOSED_STATUSES`); `ticket_responses.py:132` puts it on single answers; the card renders it (`EditTicketDependencies.tsx:223-226`, `:331`) | ✓ |
| 3 | A dependency tree | Expandable tree, both directions, capped | `GET /tickets/{ref}/dependencies/tree` (`tickets.py:443-462`), `dep_graph.capped_tree` (30 levels / 200 nodes, `dep_graph.py:19-20,57`); `DependencyTree.tsx`, Show tree at `EditTicketDependencies.tsx:403` | ✓ |
| 4 | The phase page shows which tickets are ready, blocked or blocking | Readiness column; Graph by depth | `CycleTicketTable.tsx:132-139` (Readiness column, used by `PhasePage` and `CyclesPage`); `PhasePage.tsx:57-86` Table/Graph switch; `PhaseDependencyGraph.tsx`; `GET /phases/{num}/graph` (`roadmap.py:101-115`) | ✓ |
| 5 | Nobody has to read dependency lines in bodies | The existing body lines become links | `backfill-dependencies` CLI; the dry run reproduces exactly (423 links on 163 tickets, 0 self, 0 missing, 0 loops); apply on production waits for the lead (by design, D-11) | ✓ (apply deferred by decision) |

## Goal Achievement

### Roadmap Success Criteria (the contract)

| # | Success criterion | Status | Evidence |
|---|-------------------|--------|----------|
| SC1 | Lead / sub-lead adds "UL-123 needs UL-7" in two clicks or via REST / MCP `update_ticket`; a plain member gets 403; self links and loops refused with clear codes; each change writes one `DEPENDENCY_CHANGE` and notifies nobody | ✓ VERIFIED | Rights: `authz.py:76-87` (set compare, then `can_assign_others`); called on create `ticket_service.py:223-224` (before `_next_ticket_id`), on update `:612-616` (before `ensure_current` at `:644`). Codes: `_check_dependencies` `:478-521` (`dependency_self`, `too_many_dependencies`, `unknown_ticket_keys`+`keys`, `dependency_cycle`+`path`). Event: `:763-774` and `:290-301`, both `notify=False` unconditionally. MCP: `tools/tickets.py:652,697-708`. UI two clicks: `EditTicketDependencies.tsx:274-278`. Tests pass: `test_ticket_dependencies.py` (tracer `:75`, loop `:203`, member refused `:147`, bulk `:324`), `test_mcp_dependencies.py`, `test_authz_matrix.py:924` (seven surfaces) |
| SC2 | The ticket page shows "needs UL-7 ✓ closed, UL-8 ✗ open", what it blocks, and an expandable tree, at 320 px too | ? UNCERTAIN (320 px part) | Content verified: `TicketPage.tsx:137` mounts `<EditTicketDependencies ticket={data} />` between `TicketSidebar` (`:122`) and `EditTicketTz` (`:140`); NeedStateIcon / WontFixTag (`DependencyMarks.tsx`); tree (`DependencyTree.tsx`). The 320 px layout needs a browser: human item 1 |
| SC3 | The phase page shows each ticket as Ready / Blocked by … / Blocks N and offers a Graph view by dependency depth | ✓ VERIFIED | `readiness.ts:30-37` (rule), `ReadinessTag.tsx`, column `CycleTicketTable.tsx:132` (after status `:122`, before priority `:143`, width 200); `PhasePage.tsx:72-85` (Segmented `aria-label="Show tickets as"`, `replace: true`); `PhaseDependencyGraph.tsx` uses `useGetPhaseGraphQuery`; server depths from `dep_graph.layer_depths` (`dep_graph.py:94`). Tests: `PhaseDependencyGraph.test.tsx`, `PhasePage.test.tsx`, `test_ticket_dependency_reads.py:422` |
| SC4 | `backfill-dependencies` produces a dry-run report over the live tickets that lists what it would link and every ambiguous line; `--apply` is idempotent and silent | ✓ VERIFIED | Re-ran `python -m src.cli backfill-dependencies --from-json src/tests/fixtures/dependency_lines.json --report <scratch>` with a non-existent `DATABASE_URL`: the summary matches the committed report (169 read, 423 links on 163 tickets, 0 self_link / 0 missing_target / 0 would_loop, 16 ambiguous findings on 14 tickets), the body from `## Summary` on is byte-identical to `09-BACKFILL-DRYRUN.md`, and no DB file was created. `--from-json --apply` is refused ("preview only"). Apply idempotent and silent: `test_dependency_backfill.py:342` (`test_apply_is_silent_lead_credited_never_edits_bodies_and_is_idempotent`) passes |
| SC5 | OpenAPI + codegen committed; full api and ui suites green locally; docs updated | ✓ VERIFIED | Fresh `export_openapi` to scratch is identical to `api/openapi.json`; codegen into a scratch copy is identical to `ui/src/shared/api/generated/trackerApi.ts`. UI: `tsc -b` OK, ESLint OK, vitest 158 files / 3249 tests passed, `vite build` OK. API: full suite 6088 passed, 3 deselected (the load test), exit 0, in 11 min 15 s; ruff check and format clean. Docs: ADR 0027, `docs/adr/README.md:35`, `ARCHITECTURE.md:22,78,341,421,503`, `CLAUDE.md:53,93,133`, `_docs/MIGRATIONS.md:17,42`, `CHANGELOG.md:3-9`, `_docs/MCP-SETUP.md:147,194,209,218-219`, `deploy/README.md:79` |

### Plan must-haves

**09-01 (write rule, migration)** — 11/11 ✓

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Migration 0022 creates only `ticket_links` …; upgrade / check / one head pass | ✓ | `0022_ticket_links.py:40-58`. On a scratch DB: `alembic upgrade head` ran 0001→0022, `alembic check` "No new upgrade operations detected", `alembic heads` = `0022 (head)`; `tickets_ai/ad/au` triggers and `tickets_fts` present; `downgrade -1` dropped only `ticket_links` and kept the three triggers |
| 2 | Lead PATCH `{"depends_on": ["UL-7", 8]}` → two rows, one event, no notification, `updated_at` unchanged | ✓ | `ticket_service.py:763-774`; `test_ticket_dependencies.py:75-92` asserts the `updated_at` (`:92`) and passes |
| 3 | Same set in another order/form writes nothing, never refused | ✓ | `authz.py:85` (`set(before) == set(after)`); `test_ticket_dependencies.py:163,470` |
| 4 | Plain member's change → 403, nothing written, no cycle move even with IN_PROGRESS | ✓ | Check at `ticket_service.py:612-616` precedes `ensure_current` (`:644`); `test_a_member_is_refused_before_the_cycle_moves` (`:147`) passes |
| 5 | Self / cap / unknown / loop / malformed / null codes | ✓ | `_check_dependencies` `:478-521`; `test_self_unknown_malformed_and_null_are_refused` (`:127`), `:203,218,227,242` |
| 6 | POST with needs from a member is 403 before an id is taken | ✓ | `ticket_service.py:223-224` before `_next_ticket_id`; `test_create_with_dependencies` (`:280`) |
| 7 | Bulk A→B then B→A is 422 and writes neither | ✓ | `test_bulk_is_all_or_nothing` (`:324`) |
| 8 | `add_dependency` / `remove_dependency` go through `update_ticket` | ✓ | `ticket_service.py:809-832`; `test_the_single_link_helpers` (`:355`) |
| 9 | Deleting a ticket drops links both ways, no event | ✓ | FK CASCADE `0022_ticket_links.py:40-52`; `test_deleting_a_ticket_drops_its_links_both_ways` (`:170`) |
| 10 | Only `ticket_service` writes `ticket_links` (layering lock) | ✓ | `test_layering.py:451-461`; grep of non-test modules naming `TicketLink`: only `ticket_service.py` inserts/deletes (`:533-546`); `dependency_service.py` only selects |
| 11 | Roadmap phase loop check unchanged after `find_cycle` moved | ✓ | `roadmap_service.py:33,523,944` import `core.dep_graph.find_cycle`; roadmap suites pass (612 passed with authz matrix and doc outline) |

**09-02 (read model and routes)** — 8/8 ✓

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Every REST row carries `depends_on` and `readiness` | ✓ | `ticket_responses.py:58-60,86-87,104`. Note: `blocks_count` counts only open dependants (WR-04, `dependency_service.py:98-108`), a deliberate post-review refinement documented in CLAUDE.md and ARCHITECTURE |
| 2 | Two statements per list, none for empty | ✓ | `row_summaries` `dependency_service.py:80-120`; `test_a_list_reads_the_links_in_two_statements` (`test_ticket_dependency_reads.py:152`) counts statements |
| 3 | Single answers carry `dependencies` | ✓ | `ticket_responses.py:132`; `ticket_block` `:123-151` |
| 4 | PUT / DELETE single link, idempotent, codes | ✓ | `tickets.py:386-413`; `test_put_and_delete_one_link` (`test_ticket_dependencies.py:417`), `:452,470,493` |
| 5 | Tree endpoint BFS, repeat leaves, caps, `invalid_input` | ✓ | `tickets.py:443-462` (`Literal["needs","blocks"]`); `dep_graph.capped_tree`; `test_ticket_dependency_reads.py:277` asserts `invalid_input` |
| 6 | `GET /phases/{num}/graph` | ✓ | `roadmap.py:101-115` → `dependency_service.phase_graph` (`:283`) |
| 7 | New routes use `get_current_user` | ✓ | `tickets.py:390,406,447`; `roadmap.py:104`; `test_forced_change.py` builds its matrix from `app.routes` (`:45-50`), so the new routes are covered |
| 8 | openapi + generated client carry the new schemas, in sync | ✓ | Fresh export identical; codegen identical; `trackerApi.ts:574` `getPhaseGraph`, `:1566` `TicketReadiness`, `:2334` `PhaseGraph` |

**09-03 (backfill)** — 8/8 ✓

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Dry run by default | ✓ | CLI help and run: "Preview only: nothing was written" |
| 2 | Only plain `UL-n` items of the Нужны clause link; the rest reported | ✓ | `core/dependency_lines.py`; the regenerated report lists 16 ambiguous findings, Разблокирует never linked; `test_dependency_backfill.py` passes |
| 3 | Разблокирует is informational | ✓ | Report section "Разблокирует cross-check (informational)" |
| 4 | `--from-json` opens no DB, refuses `--apply` / `--as` | ✓ | Ran with a non-existent DB path: no file created; `--apply` refused; `test_from_json_refuses_apply_and_as` (`:455`) |
| 5 | `--apply` silent, idempotent, never removes, never edits bodies | ✓ | `test_dependency_backfill.py:342,362,410,433` pass |
| 6 | `--as` must be an active lead | ✓ | Covered in `test_dependency_backfill.py` (suite passes) |
| 7 | `--report` Markdown / JSON / stdout with the sections | ✓ | Regenerated `.md` has Summary, Will link, Skipped, Ambiguous, Info, Разблокирует cross-check, How to apply |
| 8 | Dry-run report over the live copy committed, 0 self / 0 missing / 0 loops | ✓ | `09-BACKFILL-DRYRUN.md` Summary; reproduced from the fixture |

**09-04 (MCP)** — 8/8 ✓

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `create_ticket` / `update_ticket` take `depends_on`, REST codes | ✓ | `tools/tickets.py:566,599,652,697-708`; `test_every_dependency_code_reaches_the_client` (`test_mcp_dependencies.py:269`) |
| 2 | Member's changed set → forbidden; unchanged → ok | ✓ | `test_mcp_dependencies.py:140,153,163` |
| 3 | Results carry needs/blocks with titles wrapped; list rows unchanged | ✓ | `serializers.py:287-303` (`_dep_row` wraps `title` in `untrusted()`); `:210,346` tests |
| 4 | `get_phase` rows carry readiness | ✓ | `tools/roadmap.py:32`; `test_get_phase_rows_carry_readiness` (`:299`) |
| 5 | 37 tools, cap unchanged | ✓ | `test_mcp.py:356-357` (`len(names) == 37`) passes |
| 6 | `ticket_history` shows plain keys | ✓ | `test_history_shows_the_change_with_plain_keys` (`:336`) |
| 7 | Server instructions and the Russian guide updated; no new heading | ✓ | `_docs/MCP-SETUP.md:147,194,209,218-219`; `test_mcp_setup_doc.py` and `test_the_instructions_explain_dependencies_and_wrap_their_titles` (`:362`) pass |
| 8 | Seven-surface authz matrix | ✓ | `test_authz_matrix.py:924-1158` passes |

**09-05 (readiness pieces)** — 7/9 ✓, 2 human

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Readiness column after Status, before Priority, 200 px | ✓ | `CycleTicketTable.tsx:122,132-134,143`; used by `CyclesPage` and `PhasePage` |
| 2 | Cell rule table | ✓ | `readiness.ts:30-37` matches the rule; `ReadinessTag.test.tsx` |
| 3 | Tags outlined with icons, never the filled red BLOCKED style, no raw hex | ? UNCERTAIN | Code: HourglassOutlined / CheckOutlined / NodeIndexOutlined, no hex and no error colour in `ReadinessTag.tsx`. Visual distinctness: human item 3 |
| 4 | +n Tooltip for more than 3 keys, keys never break | ✓ | `ReadinessTag.test.tsx` passes |
| 5 | A row without readiness renders no tag | ✓ | `readiness.ts:31` (`!readiness` → `NONE`) |
| 6 | NeedStateIcon / WontFixTag | ✓ | `DependencyMarks.tsx`; `DependencyMarks.test.tsx` |
| 7 | `DEPENDENCY_CHANGE` timeline line | ✓ | `describeEvent.ts:28,101,183`; `describeEvent.test.ts:251-288` |
| 8 | `TicketDeps` tag and invalidations | ✓ | `rtkApi.ts:212`; `ticketApi.ts:112,164,212,230,247,303` |
| 9 | At 320 px tags wrap in the cell, only the table scrolls | ? UNCERTAIN | Human item 2 |

**09-06 (Dependencies card and tree)** — 12/13 ✓, 1 human

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Card in the right column under the sidebar, before ТЗ, no second request | ✓ | `TicketPage.tsx:122,137,140`; renders from `ticket.dependencies` (`EditTicketDependencies.tsx:223`) |
| 2 | Readiness line, full Blocked by list | ✓ | `EditTicketDependencies.test.tsx` passes |
| 3 | Needs rows ✓/✗, status, won't fix, open first; empty line | ✓ | `:331` "Needs nothing. This ticket can start any time." |
| 4 | Blocks rows; empty line | ✓ | `:331` "No ticket needs this one." |
| 5 | + Needs / + Blocks in two clicks with the right direction | ✓ | `:274-278` (blocks side writes `{ticket: other, dependsOn: self}`); `ticketApi.ts:286-287` |
| 6 | × removes in one click, focus moves | ✓ | `:279-286` |
| 7 | Plain member sees a read-only card | ✓ | `:213` `canEdit = selectCanAssignOthers`, `:311,334` gate the controls |
| 8 | Picker options exclude self and existing keys | ✓ | `pickerOptions.ts`, `pickerOptions.test.ts` |
| 9 | One in-flight guard; double click sends one request | ✓ | `:243-263` (`inFlight` ref) |
| 10 | Error map, forbidden refetches `/auth/me` | ✓ | `:254-262` (`dependencyErrorParts`, `fetchMe` on `forbidden`) |
| 11 | 30-needs cap disables + Needs | ✓ | `:228,294` (`atCap`, `MAX_NEEDS`) |
| 12 | Show tree, Segmented, Expand / Collapse, repeats, truncation, path keys, scroll region | ✓ | `DependencyTree.tsx`, `treeData.ts`; `DependencyTree.test.tsx`, `EditTicketDependencies.test.tsx:547`. Copy deviation: repeats read "(shown elsewhere)" instead of UI-SPEC's "(see above)" (IN-01 review fix, commit 8456e64a: "the tree's repeat note never points the wrong way"), recorded as Info |
| 13 | Long / Russian titles clamp; nothing scrolls the page sideways at 320 px | ? UNCERTAIN | Clamp styles present; the 320 px outcome is human item 1 |

**09-07 (phase Graph view)** — 8/9 ✓, 1 human

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Table / Graph Segmented in the URL with replace; none for an empty phase | ✓ | `PhasePage.tsx:57-86` |
| 2 | Graph fetched only while selected, with its cache tags | ✓ | `PhasePage.tsx:81-82` mounts the widget only for graph; `entities/Phase/api/cacheTags.ts`; `PhasePage.test.tsx` |
| 3 | Levels by depth, intro line, cards | ✓ | `PhaseDependencyGraph.tsx:25,170` |
| 4 | In-phase chips jump; outside chips link out | ✓ | `:124,139-140` |
| 5 | Outside this phase section | ✓ | `:207-244` |
| 6 | No-links line | ✓ | `:26` |
| 7 | Skeleton and error Alert | ✓ | `:314`; widget tests pass |
| 8 | md columns 240 px in a region; stacked below md; no page scroll at 320 px | ? UNCERTAIN | Human item 2 |
| 9 | Closed tickets stay, roles and ids | ✓ | widget tests pass |

**09-08 (docs and gate)** — 5/5 ✓

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | ADR 0027 accepted with the listed content | ✓ | `docs/adr/0027-ticket-dependency-links.md`; ADR 0026 unchanged against main (`git diff main -- docs/adr/0026*` empty) |
| 2 | ADR 0027 is a bundled page with an anchor case | ✓ | `docs/adr/README.md:35`; `docAnchor.cases.json:461`; `test_doc_outline.py` passes |
| 3 | ARCHITECTURE: component, data-model row, flow 30, rule 35, migrations, deviations | ✓ | `ARCHITECTURE.md:18,22,42,78,341,421,503` |
| 4 | CLAUDE.md, MIGRATIONS, CHANGELOG, deploy runbook | ✓ | `CLAUDE.md:13-19,53,89,93,133,186,290-300`; `_docs/MIGRATIONS.md:17,42,134`; `CHANGELOG.md:3`; `deploy/README.md:50,79` |
| 5 | Whole phase green locally | ✓ | See Behavioral Spot-Checks |

**Score:** 71/76 truths verified (5 SC + 71 plan truths = 76; 5 UNCERTAIN, all browser-only layout or visual items; 0 failed; 0 present-but-behavior-unverified).

### Prohibitions (judgment tier)

| Prohibition | Result |
|-------------|--------|
| No change to `tickets`, no batch mode, no app import in the migration | Held: `0022_ticket_links.py` imports only `sqlalchemy` and `alembic`, uses `op.create_table` |
| No notification for a link change | Held: both `DEPENDENCY_CHANGE` calls pass `notify=False` literally (`ticket_service.py:300,774`) |
| No `relationship()` to `TicketLink`; no writer outside `ticket_service` | Held: `models/ticket_link.py` has no relationships; layering test passes |
| No hand edit of generated client | Held: codegen reproduces the committed file byte for byte |
| No graph library, no SVG edges | Held: `git diff main -- ui/package.json ui/package-lock.json` is empty; no `<svg` in the graph widget |
| No backfill `--apply` against production, no deploy | Held as far as the repo shows: no deploy artefacts; the runbook gates apply on the lead's yes |

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `api/alembic/versions/0022_ticket_links.py` | ✓ VERIFIED | create-only, ran up and down |
| `api/src/models/ticket_link.py` | ✓ VERIFIED | mirrors the migration; `alembic check` clean |
| `api/src/core/dep_graph.py` | ✓ VERIFIED | `find_cycle`, `capped_tree`, `layer_depths`, caps |
| `api/src/services/ticket_service.py` | ✓ VERIFIED | the one writer |
| `api/src/services/authz.py` | ✓ VERIFIED | `ensure_dependency_change_allowed` |
| `api/src/services/dependency_service.py` | ✓ VERIFIED | read-only model, wired from `ticket_responses.py`, `tickets.py`, `roadmap.py`, MCP tools |
| `api/src/core/dependency_lines.py`, `dependency_backfill.py`, `cli.py` | ✓ VERIFIED | dry run reproduced |
| `api/src/mcp_server/tools/tickets.py`, `serializers.py` | ✓ VERIFIED | wrapped titles |
| `ui/src/entities/Ticket/lib/readiness.ts`, `ui/ReadinessTag`, `ui/DependencyMarks`, `ui/DependencyTree` | ✓ VERIFIED | wired into the table, card and graph |
| `ui/src/features/EditTicketDependencies/` | ✓ VERIFIED | mounted on `TicketPage.tsx:137` |
| `ui/src/widgets/PhaseDependencyGraph/` | ✓ VERIFIED | mounted on `PhasePage.tsx:82` |
| `docs/adr/0027-ticket-dependency-links.md` | ✓ VERIFIED | indexed and anchored |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `ticket_service.update_ticket` / `create_ticket` | `authz.ensure_dependency_change_allowed` | before any write or `ensure_current` | WIRED (`ticket_service.py:224,435`) |
| `ticket_service` | `dep_graph.find_cycle` | loop check | WIRED (`:56,514`) |
| `ticket_service` | `log_event` | `DEPENDENCY_CHANGE`, `notify=False` | WIRED (`:296-301,768-774`) |
| `ticket_responses.py` | `dependency_service.row_summaries` / `ticket_block` | one call per response | WIRED (`:104,132`) |
| `tickets.py` PUT/DELETE | `add_dependency` / `remove_dependency` | after loading the ticket | WIRED (`:397,412`) |
| `cli.py` | `ticket_service.update_ticket` / `dependency_edges` | `--apply` | WIRED (tests pass) |
| MCP `tickets.py` | `dependency_service.ticket_block` | `_ticket_full(dependencies=…)` | WIRED (`:411,634`) |
| `CycleTicketTable` | `ReadinessTag` from `@/entities/Ticket` | column render | WIRED (`:7,139`) |
| `EditTicketDependencies` | `useAddDependencyMutation` etc. from `@/entities/Ticket` | card actions | WIRED (`:16-18,215-216`) |
| `TicketPage` | `EditTicketDependencies` | mount | WIRED (`:13,137`) |
| `PhasePage` | `PhaseDependencyGraph` | `?view=graph` | WIRED (`:13,82`) |
| `docs/adr/README.md`, `ARCHITECTURE.md` | ADR 0027 | links | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| Dependencies card | `ticket.dependencies` | `GET /tickets/{ref}` → `ticket_block` → two SELECTs on `tickets` ⨝ `ticket_links` | yes | ✓ FLOWING |
| Readiness column | `row.readiness` | `row_summaries` → two SELECTs | yes | ✓ FLOWING |
| Tree | `DependencyTree` answer | `GET …/dependencies/tree` → `dependency_service.tree` (SELECT all links, then the nodes) → `capped_tree` | yes | ✓ FLOWING |
| Phase graph | `PhaseGraph` | `GET /phases/{num}/graph` → `phase_graph` → `layer_depths` | yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Migration up / check / heads / down | `alembic upgrade head; alembic check; alembic heads; alembic downgrade -1` on a scratch DB | 0022 head, no drift, FTS triggers kept, downgrade drops only `ticket_links` | ✓ PASS |
| OpenAPI in sync | `python -m src.export_openapi <scratch>` + `diff` | identical | ✓ PASS |
| Codegen in sync | `rtk-query-codegen-openapi` into a scratch copy + `diff` | identical | ✓ PASS |
| Backfill dry run reproducible | `backfill-dependencies --from-json <fixture> --report <scratch>` | identical report body; no DB opened | ✓ PASS |
| Dependency api suites | `pytest test_ticket_dependencies.py test_ticket_dependency_reads.py test_mcp_dependencies.py test_dependency_backfill.py test_layering.py test_mcp.py test_mcp_setup_doc.py` | 924 passed | ✓ PASS |
| Matrix, docs, roadmap suites | `pytest test_authz_matrix.py test_doc_outline.py test_roadmap*.py` | 612 passed | ✓ PASS |
| Full api suite | `pytest -q` (once) | 6088 passed, 3 deselected, exit 0 (11:15) | ✓ PASS |
| ruff | `uvx ruff@0.17.2 check . && format --check .` | clean, 330 files formatted | ✓ PASS |
| UI | `tsc -b`, `eslint .`, `vitest run`, `vite build --outDir <scratch>` | OK, OK, 158 files / 3249 tests passed, built | ✓ PASS |

### Probe Execution

Step 7c: no probes declared or conventional for this phase (no `scripts/*/tests/probe-*.sh`). SKIPPED.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| DEP-01 | 09-01 | `ticket_links` table, create-only 0022 | ✓ SATISFIED | migration run, model, cascade test |
| DEP-02 | 09-01, 09-04 | one write rule, rights, codes, one silent event, sole writer | ✓ SATISFIED | `ticket_service.py`, `authz.py`, layering test |
| DEP-03 | 09-02 | rows, single block, tree, phase graph, no N+1 | ✓ SATISFIED | `dependency_service.py`, statement-count tests |
| DEP-04 | 09-04 | MCP `depends_on`, wrapped titles, cap 37, Russian guide | ✓ SATISFIED | `test_mcp.py:356`, `test_mcp_dependencies.py`, `MCP-SETUP.md` |
| DEP-05 | 09-05, 09-06, 09-07 | card, Readiness column, Graph, timeline; usable at 320 px | ✓ SATISFIED (320 px: NEEDS HUMAN) | components wired and tested; 320 px in human items 1-2 |
| DEP-06 | 09-03 | backfill CLI, dry run, idempotent silent apply | ✓ SATISFIED | dry run reproduced; apply tests pass; production apply waits for the lead |
| DEP-07 | 09-02, 09-08 | OpenAPI + codegen; CLAUDE.md, ARCHITECTURE, MIGRATIONS, CHANGELOG | ✓ SATISFIED | both diffs empty; docs listed above |

No orphaned requirements: REQUIREMENTS.md maps exactly DEP-01..DEP-07 to Phase 9, and every one is claimed by a plan. (The REQUIREMENTS.md checkboxes and traceability rows still read "Pending"; updating them is the phase-completion step's job, recorded as Info.)

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (all 67 changed non-test files) | — | TBD / FIXME / XXX / TODO / HACK in added comments | none found | — |
| `ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx` | 64, 91 | Copy "(shown elsewhere)" differs from UI-SPEC "(see above)" | ℹ️ Info | Deliberate review fix (IN-01); CHANGELOG uses the new copy. UI-SPEC is now stale on this string |
| `.planning/ROADMAP.md` | Phase 9 goal | Goal is not in canonical "I want to …" form (`user-story.validate` invalid) | ℹ️ Info | Slots are unambiguous; same as Phase 8 |
| `.planning/REQUIREMENTS.md` | 184-190, 356-362 | DEP-01..07 still unchecked / Pending | ℹ️ Info | Bookkeeping for phase completion |
| `api/src/services/dependency_service.py` | 98-108 | `blocks_count` counts only open dependants, while 09-02's truth said "counts the tickets that need it" | ℹ️ Info | Post-review refinement (WR-04), documented in CLAUDE.md, ARCHITECTURE and the MCP guide; the Blocks list still names every one |

### Human Verification Required

These are layout and perception checks a jsdom suite cannot make. A browser UAT (`09-UAT.md`, 320 × 800, status passed, 14/14) appeared in the phase directory while this verification ran; its tests 6, 7, 11, 12 and 14 describe exactly these checks as passing. The orchestrator can resolve the items below from it.

### 1. Ticket page at 320 px

**Test:** As a lead, open a ticket that needs and blocks several tickets (one with a long Russian title) at 320 × 800; open Show tree in both directions with a deep chain.
**Expected:** Rows wrap or clamp to 2 lines, keys never break, the controls fit; the tree scrolls sideways inside its own region; the page never scrolls sideways.
**Why human:** Real CSS layout; jsdom has none.

### 2. Phase page Table and Graph at 320 px

**Test:** Open a phase with linked tickets at 320 × 800, Table then Graph.
**Expected:** Readiness tags wrap inside the 200 px cell and only the table scrolls; Graph levels stack full-width below md, columns of 240 px from md up inside their region; no page sideways scroll.
**Why human:** Responsive breakpoints and overflow need a browser.

### 3. Readiness tags versus the BLOCKED status tag

**Test:** Compare a BLOCKED ticket's status tag with "Blocked by UL-x" and "Ready" tags in one table, light and dark theme.
**Expected:** The outlined readiness tags with icons read clearly differently from the filled red BLOCKED tag.
**Why human:** Perception.

### Gaps Summary

No gaps. Every roadmap success criterion and every plan truth that code and tests can prove is proven at HEAD, with no stub, orphan or unwired artifact, no debt marker, the contract in sync and the migration create-only and reversible. The five open items are browser-only (320 px layout, visual distinctness), so the status is `human_needed`, not `passed`. The production backfill apply is deliberately left to the lead's yes (D-11) and is not a gap.

---

_Verified: 2026-11-13T05:20:40Z_
_Verifier: Claude (gsd-verifier)_


## Human verification — resolved (2026-11-13)

All three browser checks were run in the in-app browser at 320 × 800 on a local copy of the branch; see `09-UAT.md` tests 6, 7, 11, 12 and 14 (all pass). Status resolved from human_needed to passed by the orchestrator.
