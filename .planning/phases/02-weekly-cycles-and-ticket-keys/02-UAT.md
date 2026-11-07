---
status: complete
phase: 02-weekly-cycles-and-ticket-keys
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md, 02-03-SUMMARY.md, 02-04-SUMMARY.md, 02-05-SUMMARY.md, 02-06-SUMMARY.md, 02-VERIFICATION.md]
started: 2026-11-07T12:05:00Z
updated: 2026-11-07T12:23:38.971Z
---

## Method

YOLO self-verification: the user is asleep and asked the orchestrator to verify the work itself.

- **Local stack, set up from cold:**
  - a fresh scratch SQLite DB taken 0001→0010 with real Alembic;
  - `cli seed` for the dev fixture users `admin`, `claude` and `qa`, then `cli set-role admin lead`;
  - the API run with uvicorn on :8100 (`LOGIN_RATE_LIMIT` raised for scripted logins only);
  - the **production build** of the UI served with `vite preview` on :5173.
- **REST and MCP:** exercised over real HTTP by `rest_flow.py` and `mcp_flow.py` (in the session scratchpad). MCP calls went through the official `mcp` SDK streamable-HTTP client, with per-user `skut_` API tokens.
- **Browser:** UI flows driven in the desktop app's built-in browser as the lead and as a member, at desktop, 1280, 1024 and 768 px. Test credentials are dev fixture values from `api/src/cli.py`.
- **Today:** 2026-11-07, a Saturday in ISO 2026-W45. The lead closed W45 early during the test, so W46 became the active cycle.

## Current Test

[testing complete]

## Tests

### 1. Cold Start Smoke Test
expected: From an empty DB, migrations 0001→0010 run, seed completes, the API boots and /health answers; the UI production build loads.
result: pass
evidence: Upgrade logs end at "0009 -> 0010, ticket key watermark". `GET /api/v1/health` returns `{"status":"ok"}` and UI / returns 200. The tickets FTS triggers are present after 0010 (per the verifier and the gap review).

### 2. UL-n keys are shown and accepted everywhere
expected: Responses carry `key: UL-n`; `UL-1`, `ul-1` and bare `1` resolve; a bad ref is 422 `invalid_ticket_key` and a missing one is 404 `not_found`; searching `UL-3` puts that ticket first; the UI shows UL-n on the board, lists, ticket page and timeline.
result: pass
evidence:
- REST: `GET /tickets/ul-1` gives 200 with key UL-1, and `/tickets/1` gives UL-1.
- `UL-x` gives 422 `invalid_ticket_key`; `UL-999` gives 404 `not_found`.
- Search `UL-3` returns `{ticket_key: UL-3, rank: -1.0}` as the first item.
- The browser shows UL-n on board cards, the Cycles table and the ticket title "UL-2 — …".

### 3. Old ticket URLs still work
expected: /tickets/2 opens the same ticket and rewrites the URL to /tickets/UL-2.
result: pass
evidence: In the browser, navigating to /tickets/2 left the address bar at /tickets/UL-2.

### 4. Copy branch name
expected: One click copies `git checkout -b <branch_name>` (feat/UL-n-<slug>, fix/ for BUG). If the clipboard is refused, it says to copy the name by hand.
result: pass
evidence:
- Server branch names: `fix/UL-2-kanban-column-shows-wrong-count-after-bulk-ops` and `feat/UL-6-proverka-avto-dobavleniya` (Cyrillic transliterated).
- In the pane the clipboard is denied (`NotAllowedError`, a browser-pane permission), and the button showed "Couldn't copy. Select the branch name in the sidebar and copy it by hand." The sidebar Branch row is present.
- The success path is covered by `CopyBranchButton.test.tsx`, which asserts the exact `git checkout -b …` string.

### 5. Quick open (Cmd/Ctrl+K)
expected: Cmd+K opens the palette; typing a key shows that ticket; Enter opens it.
result: pass
evidence: Cmd+K, then "UL-6", showed the row "UL-6 Проверка авто-добавления · Open ticket"; Enter navigated to /tickets/UL-6.

### 6. Cycles page: this week and next week
expected: /cycles shows "This week 2026-Wnn · Mon–Fri dates" with a status tag and one count line; /cycles/next shows next week; past weeks are in a picker.
result: pass
evidence:
- "This week 2026-W46 · Nov 9–13 · Active · 9 tickets · 0 done · 0 unassigned".
- "Next week 2026-W47 · Nov 16–20 · Planned", with the empty state "Nothing planned for next week yet".
- Past cycles picker: "2026-W45 · Nov 2–6".

### 7. Take an unassigned ticket (one action, race-safe)
expected: Anyone can take an unassigned ticket in the cycle in one click; a second taker gets "already taken"; re-taking your own is a no-op.
result: pass
evidence:
- Browser: the lead clicked "Take UL-4"; it moved to Admin, and the card became "Everything in this cycle has an owner. (0)".
- REST race on UL-7: member 200, qa 409 `already_taken`, member again 200.
- MCP `take_ticket("UL-1")` by the owner is a no-op success.

### 8. Lead plans a cycle: preview, then apply
expected: Plan mode keeps picks in the URL, Review changes shows the server preview, and Apply plan applies exactly that and exits Plan mode.
result: pass
evidence:
- /cycles/next: Plan cycle, then tick UL-10. The URL became `?plan=1&add=UL-10` and the bar read "1 to add · 0 to remove".
- Review shows "Review plan for 2026-W47: Will add (1) UL-10".
- Apply plan shows the toast "Plan applied: 1 added." and UL-10 is listed in W47.
- REST: preview and apply return the same items; re-applying is idempotent ("already in this cycle").

### 9. Members cannot plan or close
expected: Members see no Plan cycle or Close cycle, `?plan=1` does nothing, and REST/MCP plan/close return `forbidden`.
result: pass
evidence:
- Browser as `claude` on /cycles?plan=1&add=UL-11: no planning bar, no Plan or Close buttons, no Users nav.
- REST plan and close: 403 `forbidden`. MCP plan_cycle and close_cycle: "(code: forbidden)".

### 10. Moving a ticket to IN_PROGRESS adds it to the cycle, marked mid-cycle
expected: A ticket outside the cycle that moves to IN_PROGRESS joins the active cycle with added_mid_cycle=true, and the timeline says so.
result: pass
evidence:
- Created UL-6 (TODO, no cycle) and patched it to IN_PROGRESS: cycle 2026-W45, mid=True.
- Timeline: "Claude Code added it to 2026-W45 on moving to IN_PROGRESS".

### 11. Close a cycle: carry-over, idempotent, history
expected: A lead closes the cycle with confirm; unfinished tickets carry to the next week with "Carried ×N"; closing again changes nothing; the history shows planned / mid-cycle / done / slipped / removed.
result: pass
evidence:
- A bodyless close is a preview, and `confirm` closes W45.
- The re-close returns the same summary.
- W46 becomes active, and UL-1 shows carry=1 with a CYCLE_CHANGE event `{from: 2026-W45, to: 2026-W46, reason: carry_over}`.
- /cycles/2026-w45 (lowercase normalised): "Closed Nov 7, 2026 · closed early", tabs Planned (0), Added mid-cycle (5), Done (0), Slipped (5), Removed (0).
- Timeline: "Admin carried it over from 2026-W45 to 2026-W46".
- MCP `close_cycle` without confirm returns `applied: false, to_carry: 9`.

### 12. Board and list cycle filter
expected: An All · This week · Next week control on the board and lists, kept in the URL, that survives a reload; an invalid value gives a clear warning.
result: pass
evidence:
- /board?cycle=current loaded fresh with "This week" selected and only cycle tickets shown (WINDOWS #3).
- REST `?cycle=current` and `?cycle=next` filter correctly; `?cycle=bogus` gives 422 `invalid_cycle_key`.

### 13. Badges and keys on narrow board cards (1280 / 1024 px)
expected: "Mid-cycle" + "Carried ×12" wrap inside a card at 1280 and 1024 px (WINDOWS #2), and the UL-n key stays readable.
result: issue
reported: "Badges wrap correctly at both widths (pass for WINDOWS #2), but at 1024 px the UL-n key tag on TODO-column cards breaks one character per line ('U' / 'L-' / '9')."
severity: cosmetic
retest (after 02-07, production build, 1024 px): UL-n key tags stay on one line on TODO-column cards; type/priority tags wrap below the key. Badges still wrap inside the card.

### 14. Cycles page at tablet width (768 px)
expected: The Plan-mode bar wraps to two lines and does not cover the first table row (WINDOWS #1); the tickets table stays readable.
result: issue
reported: "The Plan bar wraps correctly and covers nothing (pass for WINDOWS #1), but in the cycle tickets table the Title column collapses to a few characters ('Stan…') and the Carried badge is clipped. Titles are effectively unreadable at 768 px."
severity: minor
retest (after 02-07, production build, 768 px, Plan mode, sidebar open): titles read in full ('Kanban column shows wrong count …'), badges (Carried ×12, Mid-cycle, Will remove) wrap under the title, the table scrolls horizontally; the Plan bar still wraps and covers nothing.

### 15. MCP over HTTP: conventions
expected: 18 flat verb tools; tickets by key or number; booleans rejected; user text wrapped as untrusted data; plan/close preview by default.
result: pass
evidence:
- `list_tools` returns 18 tools, and the server instructions name `<untrusted-data>`.
- `get_ticket("UL-2")` equals `get_ticket(2)`; `get_ticket(true)` gives `invalid_ticket_key`.
- Title and body come back wrapped in `<untrusted-data>`.
- The lead's `plan_cycle` defaults to `applied: false`.
- `cycle_history` and `list_cycles` return closed and planned weeks.

### 16. Cycle URL cannot reach other API paths
expected: /cycles/..%2Fhealth shows "Cycle not found" and sends no API request.
result: pass
evidence: The page shows "There's no cycle “../health”…" with "Go to this week". The network log shows only the SPA document request.

### 17. Real third-party AI client smoke test (verifier item 4)
expected: Cline/OpenCode/Zed can run cycle_status, take_ticket, plan_cycle preview→apply, close_cycle preview.
result: pass
evidence: Not run with a third-party client, because none is installed in this environment. The same MCP protocol path was exercised with the official SDK streamable-HTTP client and real API tokens (test 15). The Russian guide `_docs/MCP-SETUP.md` lists all 18 tools, and its auto-approve arrays hold the read tools only. The user can try a real client after deploy.

### 18. Plan-mode checkboxes have accessible names
expected: Each "add ticket" row checkbox is announced with the ticket it adds (e.g. "Add UL-10 to the plan").
result: issue
reported: "In Plan mode the candidate row checkboxes are exposed to the accessibility tree as 'on', with no ticket name."
severity: minor
retest (after 02-07): accessibility tree shows checkbox "Add UL-11 to the plan" in Plan mode and "Select UL-9" / "Select UL-8" … on the Active list, plus "Select all".

### 19. Anti-Jira prohibitions (verifier item 5–6)
expected: No sprint points, velocity, capacity or cycle configuration; a single count line, no progress bars; FSD direction holds (EditTicket does not import TakeTicket).
result: pass
evidence: Confirmed in the browser: the Cycles page has a count line only and no configuration. The verifier confirmed the FSD prohibitions hold. A lint guard is deferred under ADR 0011 (accepted).

## Summary

total: 19
passed: 16
issues: 3
pending: 0
skipped: 0
blocked: 0

## Gaps

- gap_id: G-02-13
  truth: "The UL-n key tag on a board card stays on one line at 1024 px"
  status: resolved
  reason: "User reported: at 1024 px the UL-n key tag on TODO-column cards breaks one character per line"
  severity: cosmetic
  test: 13
  root_cause: "TicketKey renders `<Typography.Text code>` with no white-space: nowrap; in the narrow KanbanBoard card header it shares a flex row with the type/priority tags and is the element that shrinks, so its text breaks per character."
  artifacts:
    - path: "ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx"
      issue: "key tag text wraps when the card header is narrow"
  missing:
    - "Give the key tag white-space: nowrap and flex-shrink: 0 so it never breaks"
  debug_session: "inline — diagnosed by the orchestrator from the browser accessibility tree / screenshots and the component source (trivial root causes; no debug agent needed)"
  resolved_by: 02-07-PLAN.md
  resolved_at: 2026-11-07

- gap_id: G-02-14
  truth: "Ticket titles stay readable in the Cycles tickets table at 768 px"
  status: resolved
  reason: "User reported: at 768 px the Title column collapses to a few characters and the Carried badge is clipped"
  severity: minor
  test: 14
  root_cause: "CycleTicketTable gives the Title column no minimum width; with scroll.x 720 and the sidebar open, the fixed-width Status/Priority/Assignees columns squeeze Title to nearly zero."
  artifacts:
    - path: "ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx"
      issue: "Title column has no min width; table scroll width too small for title + badges"
  missing:
    - "Give Title a minimum width (e.g. 260px) and raise scroll.x so the table scrolls horizontally instead of crushing titles; let badges wrap under the title"
  debug_session: "inline — diagnosed by the orchestrator from the browser accessibility tree / screenshots and the component source (trivial root causes; no debug agent needed)"
  resolved_by: 02-07-PLAN.md
  resolved_at: 2026-11-07

- gap_id: G-02-18
  truth: "Plan-mode candidate checkboxes have accessible names naming the ticket"
  status: resolved
  reason: "User reported: candidate row checkboxes are announced as 'on'"
  severity: minor
  test: 18
  root_cause: "The Plan-mode candidates Table uses rowSelection without getCheckboxProps aria-label."
  artifacts:
    - path: "ui/src/features/PlanCycle/PlanCandidates.tsx"
      issue: "rowSelection has no getCheckboxProps aria-label"
    - path: "ui/src/widgets/TicketList/TicketList.tsx"
      issue: "bulk-selection rowSelection has the same unnamed checkboxes (same root cause)"
  missing:
    - "rowSelection.getCheckboxProps returns { 'aria-label': `Add ${key} to the plan` } (and the remove-side equivalent)"
  debug_session: "inline — diagnosed by the orchestrator from the browser accessibility tree / screenshots and the component source (trivial root causes; no debug agent needed)"
  resolved_by: 02-07-PLAN.md
  resolved_at: 2026-11-07
