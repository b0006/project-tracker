---
phase: 02-weekly-cycles-and-ticket-keys
plan: 02
subsystem: ui
status: complete
tags: [ticket-keys, quick-open, copy-branch, react, antd, rtk-query, xss]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    plan: 01
    provides: "TicketResponse.key / branch_name, EventResponse.ticket_key, SearchHit.ticket_key + exact, /tickets/{ticket_ref} accepting UL-42 / 42"
provides:
  - "shared/lib/tickets/ticketKey.ts: TICKET_KEY_PREFIX, formatTicketKey, parseTicketRef (UI mirror of the backend parser), re-exported by entities/Ticket"
  - "entities/Ticket: Ticket.key, Ticket.branch_name, TicketKey component, SearchHit / SearchResponse, useSearchTicketsQuery"
  - "RoutePaths.ticket = '/tickets/:ref'; getRouteTicket(number) -> /tickets/UL-n"
  - "TicketPage: invalid-ref and not-found states, /tickets/42 -> /tickets/UL-42 replace"
  - "features/CopyBranch: CopyBranchButton (git checkout -b <branch_name>)"
  - "TitleAndBody.actions slot; TicketSidebar Branch row"
  - "widgets/QuickOpen: QuickOpen palette + useQuickOpenShortcut (Cmd/Ctrl+K toggle, focus return)"
  - "Header.onOpenSearch trigger; CreateTicketModal.defaultTitle"
  - "ERROR_COPY: invalid_ticket_key, not_found; ActivityEvent.ticket_key"
affects: [02-03, 02-04, 02-05, 02-06, phase-4-github]

estimate:
  tokens: 85000
  tasks: 3
actuals:
  tokens: 20200
  tasks: 3
  commits: 5
plan_head_before: 199618e060f70fcaceaa69611433928806d19d77
plan_head_after: a5c332df14de243e19ca1d38563760c211c98053

tech-stack:
  added: []
  patterns:
    - "Slot props instead of feature-to-feature imports (TitleAndBody.actions filled by pages/TicketPage)"
    - "currentData (not data) whenever a URL or decision depends on the loaded entity matching the current arg"
    - "Search snippets split on the two FTS markers into text and <Text strong>; never HTML"
    - "AutoComplete row values carry a prefix so onChange can tell a pick from typing"

key-files:
  created:
    - ui/src/shared/lib/tickets/ticketKey.ts
    - ui/src/shared/lib/tickets/ticketKey.test.ts
    - ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx
    - ui/src/entities/Ticket/ui/TicketKey/index.ts
    - ui/src/features/CopyBranch/CopyBranchButton.tsx
    - ui/src/features/CopyBranch/CopyBranchButton.test.tsx
    - ui/src/features/CopyBranch/index.ts
    - ui/src/pages/TicketPage/TicketPage.test.tsx
    - ui/src/shared/ui/Markdown/Markdown.test.tsx
    - ui/src/widgets/QuickOpen/QuickOpen.tsx
    - ui/src/widgets/QuickOpen/QuickOpen.test.tsx
    - ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts
    - ui/src/widgets/QuickOpen/useQuickOpenShortcut.test.tsx
    - ui/src/widgets/QuickOpen/index.ts
  modified:
    - ui/src/entities/Ticket/model/types.ts
    - ui/src/entities/Ticket/api/ticketApi.ts
    - ui/src/entities/Ticket/index.ts
    - ui/src/entities/Notification/model/types.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/pages/TicketPage/TicketPage.tsx
    - ui/src/features/EditTicket/TitleAndBody.tsx
    - ui/src/features/EditTicket/TicketSidebar.tsx
    - ui/src/features/CreateTicket/CreateTicketModal.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - ui/src/widgets/RecentActivityPanel/RecentActivityPanel.tsx
    - ui/src/widgets/MyTicketsPanel/MyTicketsPanel.tsx
    - ui/src/widgets/AppShell/AppShell.tsx
    - ui/src/widgets/Header/Header.tsx
    - ui/src/widgets/Header/Header.test.tsx
    - ui/src/shared/ui/Markdown/Markdown.tsx
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - CHANGELOG.md

key-decisions:
  - "TicketKey takes {id, ticketKey?} rather than a ticket object, so tickets, events and search hits all use it; `key` is reserved by React"
  - "TicketPage reads currentData: data keeps the previous ticket while the next loads and would rewrite the URL to the wrong key"
  - "Markdown autolinks use a lookbehind guard (?<![\\w#-]) instead of the plan's \\b, which before # would require a preceding word character; matches must also pass parseTicketRef, so #0 is not a link"
  - "Quick open: a loading ref query has no rows (notFoundContent Spin), because rc-select re-picks the active row only when the row count changes; a pending free-text search shows a disabled Spin row because the New ticket row is always present"
  - "Quick open closes itself on Escape (rc-select stops Escape from reaching the Modal while its list is open) and returns focus to where Cmd+K was pressed, except when it hands off to the create modal"
  - "Cmd/Ctrl+K handling moved into useQuickOpenShortcut (exported from widgets/QuickOpen) so the toggle is unit-tested; AppShell no longer mounts CreateTicketModal itself"
  - "Non-404 load failures on the ticket page show errorMessage(getErrorCode(e)) rather than the not-found copy"

patterns-established:
  - "Ticket link: getRouteTicket(t.key || t.id); ticket key draw: <TicketKey id={t.id} ticketKey={t.key} />; event key: e.ticket_key || formatTicketKey(e.ticket_id)"
  - "Feature inside a feature's UI: add a ReactNode slot prop to the host feature and fill it from the page"

requirements-completed: [KEY-01, KEY-02]

coverage:
  - id: D1
    description: "parseTicketRef / formatTicketKey mirror the backend accept/reject list"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/shared/lib/tickets/ticketKey.test.ts"
        status: pass
  - id: D2
    description: "/tickets/42 renders UL-42 — title and is replaced by /tickets/UL-42; /tickets/abc shows the invalid-ref copy with no request; a 404 shows the not-found copy"
    requirement: KEY-01
    verification:
      - kind: integration
        ref: "ui/src/pages/TicketPage/TicketPage.test.tsx"
        status: pass
  - id: D3
    description: "Copy branch copies exactly 'git checkout -b ' + branch_name; a rejected clipboard shows the manual-copy copy; no button without a branch name"
    requirement: KEY-02
    verification:
      - kind: unit
        ref: "ui/src/features/CopyBranch/CopyBranchButton.test.tsx"
        status: pass
  - id: D4
    description: "Markdown links UL-42 / ul-42 / #42 as UL-42 to /tickets/UL-42; abc#42x, UL-42x, XUL-42, #0 stay text"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/shared/ui/Markdown/Markdown.test.tsx"
        status: pass
  - id: D5
    description: "invalid_ticket_key and not_found have UI-SPEC copy"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts"
        status: pass
  - id: D6
    description: "Quick open: New ticket default row; ref jump; disabled missing-key row; debounced grouped search with dedupe; New ticket “query” prefill; no-hit and failure copy; single character does not search"
    requirement: KEY-01
    verification:
      - kind: integration
        ref: "ui/src/widgets/QuickOpen/QuickOpen.test.tsx"
        status: pass
  - id: D7
    description: "Held-out: a snippet with <img src=x onerror=alert(1)> renders as literal text and no img element exists"
    requirement: KEY-01
    verification:
      - kind: integration
        ref: "ui/src/widgets/QuickOpen/QuickOpen.test.tsx#renders snippet <b> markers as strong text and never as HTML"
        status: pass
  - id: D8
    description: "Cmd/Ctrl+K toggles Quick open and focus returns; header Search trigger icon-only below sm, label + Ctrl K hint above"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/widgets/QuickOpen/useQuickOpenShortcut.test.tsx; ui/src/widgets/Header/Header.test.tsx"
        status: pass

duration: ~15min
completed: 2026-11-07
---

# Phase 2 Plan 02: UL-n in the UI, Copy Branch and Cmd+K Quick Open Summary

**The web UI now shows `UL-42` wherever it used to show `#42`, and every ticket link is `/tickets/UL-42`. `/tickets/42` still works and rewrites the URL. The ticket page has a one-click Copy branch button for `git checkout -b <server branch_name>`. Cmd/Ctrl+K opens a Quick-open palette: Enter on an empty query still creates a ticket, a key jumps to that ticket, and other text searches tickets and comments. Snippets render as text, never as HTML.**

## Performance

- **Duration:** about 15 min (2026-11-07T07:59Z to 08:14Z)
- **Tasks:** 3 of 3
- **Files:** 36 changed (14 created), +1214 / -90
- **UI suite:** 126 → 196 passing; build green; lint has 0 errors and only the one pre-existing warning (TicketList `orderFor`)
- **Codegen:** `npm run codegen` leaves `ui/src/shared/api/generated/` unchanged (no API change)

## Accomplishments

- **Keys (D-01, D-02, D-27).** `shared/lib/tickets/ticketKey.ts` mirrors `api/src/core/ticket_keys.py`: ASCII 1 to 9 digits, at least 1, optional `UL-` or `#`, case-insensitive after trim. It runs the backend's accept/reject list. The new `TicketKey` component draws the key on board cards, in the list's Key column (width 96, still sorted by id) and in My tickets. The notification and activity tags use the event's `ticket_key`. The create toast reads `Created UL-42` and the board toasts read `UL-42 → IN_PROGRESS`.
- **Routes (D-05).** The route is `/tickets/:ref`, and `getRouteTicket(42)` returns `/tickets/UL-42`. TicketPage parses the ref before any query. An invalid ref shows the invalid-ref copy, a 404 shows the not-found copy, and a ref that differs from `data.key` is replaced with the canonical key.
- **Copy branch (D-06, D-07, U17).** `features/CopyBranch` copies `git checkout -b ` plus the server's `branch_name` without changing it. TitleAndBody gets an `actions` slot, filled by the page, so no feature imports another feature. The sidebar has a selectable Branch row as the manual fallback.
- **Quick open (D-04, U3, U4).** `widgets/QuickOpen` uses AntD AutoComplete inside a 560px modal. An empty query shows one row, New ticket. A ref query shows the ticket with "Open ticket", or a disabled "UL-n doesn't exist." row. Free text of 2 or more characters waits 250 ms, then calls `/search?limit=8`. Hits are grouped into Tickets and Comments with one row per ticket, and the list always ends with New ticket “query”, which prefills the title. The header has a Search trigger: below `sm` it shows only the icon and carries an aria-label; from `sm` up it shows "Search" and a `Text keyboard` hint (⌘K on macOS, Ctrl K elsewhere).
- **Error copy.** `invalid_ticket_key` and `not_found` are in `ERROR_COPY`. The board's legacy "Failed to update …" toasts and the create modal's fallback both go through `errorMessage(getErrorCode(e))`.
- **AntD 6 hygiene on touched lines.** Board `bodyStyle` → `styles.body`. Literal `fontSize: 12` → `token.fontSizeSM` (all of TicketSidebar and the board's empty-column dash). `Space direction` → `orientation` (TicketPage, TicketSidebar).

## Task Commits

1. **Task 1 (tracer): /tickets/UL-42, UL-n title, Copy branch.** `6d4c2bf` (feat)
2. **Task 2: UL-42 on board, lists, notifications, dashboard, Markdown.** `41641ff` (test, RED), `fcde946` (feat, GREEN)
3. **Task 3: Cmd/Ctrl+K quick open.** `90b292c` (test, RED), `a5c332d` (feat, GREEN)

Tracer feedback gate (Task 1): the gate is `end-of-phase` and Task 1's `<verify>` is automated only. I re-ran it (39 tests plus the build) and it passed, then went on to the expansion tasks.

## TDD Gate Compliance

- **Task 2:** the RED commit `41641ff` failed 11 assertions against the old implementation: Markdown autolinks and the two new copy entries. GREEN `fcde946` passes them.
- **Task 3:** in the RED commit `90b292c`, the two Header trigger tests failed on assertions. The QuickOpen and useQuickOpenShortcut suites failed at import, because the modules did not exist yet; this is RED by missing module, not by assertion. GREEN `a5c332d` passes all 18 tests, plus one focus-return test added during GREEN.
- **No REFACTOR commits.** None were needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] TicketPage would have rewritten the URL to the previous ticket's key**
- **Found during:** Task 1
- **Issue:** RTK Query's `data` keeps the last ticket while a new arg loads. Going from UL-41 to UL-42 would have run `navigate('/tickets/UL-41', {replace})`.
- **Fix:** The page reads `currentData`, and it navigates only when `data.id === parsed id`.
- **Files:** ui/src/pages/TicketPage/TicketPage.tsx. **Commit:** 6d4c2bf

**2. [Rule 1 - Bug] The plan's Markdown regex `\b(?:UL-|#)(\d+)\b` mis-anchors `#`**
- **Found during:** Task 2
- **Issue:** Before `#` (a non-word character), `\b` matches only after a word character. The pattern would link `abc#42` and miss ` #42`.
- **Fix:** `/(?<![\w#-])(?:UL-|#)([0-9]+)(?!\w)/gi`, and each match must pass `parseTicketRef`, so `#0` and over-long ids stay text.
- **Files:** ui/src/shared/ui/Markdown/Markdown.tsx. **Commit:** fcde946

**3. [Rule 1 - Bug] Enter did nothing on a ref row that had just loaded**
- **Found during:** Task 3
- **Issue:** rc-select re-picks the active row only when the row count or the search value changes. A disabled one-row "loading" placeholder followed by the one-row ticket left nothing active.
- **Fix:** A loading ref query returns no rows, so `notFoundContent` shows the Spin. A pending free-text search keeps a disabled Spin row next to the always-present New-ticket row.
- **Files:** ui/src/widgets/QuickOpen/QuickOpen.tsx. **Commit:** a5c332d

**4. [Rule 1 - Bug] Escape could not close the palette**
- **Found during:** Task 3
- **Issue:** rc-select's option list calls `stopPropagation` on Escape while open, and the palette keeps it open.
- **Fix:** The AutoComplete gets `onKeyDown` that calls `onClose` on Escape.
- **Commit:** a5c332d

**5. [Rule 2 - Accessibility] Focus return after closing Quick open**
- **Found during:** Task 3
- **Issue:** The input autofocuses before rc-dialog records the outside element, so AntD's default focus restore had nothing to return to. UI-SPEC section 0 requires focus to go back to the trigger.
- **Fix:** `useQuickOpenShortcut` records the focused element when the palette opens, and `QuickOpen.afterClose` restores it. A New-ticket pick skips the restore so focus stays in the create modal. The keydown handling moved from AppShell into this hook, which is exported from `widgets/QuickOpen` and unit-tested.
- **Files:** ui/src/widgets/QuickOpen/useQuickOpenShortcut.ts, QuickOpen.tsx, ui/src/widgets/AppShell/AppShell.tsx. **Commit:** a5c332d

**6. [Test harness] Finding the create dialog by title**
- In test mode AntD gives every component the id `test-id`, so the create modal's `aria-labelledby` points at the wrong element. The QuickOpen tests find the dialog by its `.ant-modal-title` text instead of its accessible name. This changes only the test, not the behaviour. **Commit:** a5c332d

### Other choices within plan latitude

- `TicketKey` props are `{ id, ticketKey? }`, as documented in the component.
- A non-404 load error on the ticket page shows `errorMessage(getErrorCode(e))`.
- A ref query does not add a New-ticket row. The UI-SPEC lists that row only for empty and free-text queries.

**Total deviations:** 5 auto-fixed (4 bugs, 1 accessibility) and 1 test-harness adjustment. Scope is unchanged, and no package was added (`ui/package-lock.json` is untouched).

## Known Behaviour (not a stub)

- If the user presses Enter while a free-text search is still pending, the active row is New ticket “query”, so Enter creates a ticket with that title. It is the first enabled row, as `defaultActiveFirstOption` defines. Once results arrive, the first hit becomes active.

## Known Stubs

None.

## Threat Model Check

- **T-02-07 (XSS):** mitigated. Snippets are split into text and `<Text strong>` nodes, and the widget contains no `innerHTML` or `dangerouslySetInnerHTML` (`grep -c innerHTML` = 0). The held-out `<img onerror>` test passes.
- **T-02-08:** mitigated. CopyBranchButton copies `branch_name` unchanged and never concatenates a title.
- **T-02-09:** mitigated. `parseTicketRef` rejects any other ref before a request is sent, and the replace target is the loaded ticket's `key`.
- **T-02-SC:** mitigated. No npm installs.
- **New surface:** none. Search was an existing endpoint, now read by a hand-written query.

## Next Plan Readiness

- `Ticket` now has `key` and `branch_name`. Plans 02-03 to 02-06 can add `cycle_key`, `added_mid_cycle` and `carry_count` to the same type, and `TicketBadges` can sit beside `TicketKey` in `entities/Ticket/ui`.
- `TicketSidebar` has no `takeSlot` or `cycleSlot` yet. The plan that adds Take creates them, following the `TitleAndBody.actions` pattern.

## Self-Check: PASSED

- All 14 created files exist on disk.
- Commits 6d4c2bf, 41641ff, fcde946, 90b292c and a5c332d are ancestors of HEAD (`git rev-list --count 199618e..HEAD` = 5).
