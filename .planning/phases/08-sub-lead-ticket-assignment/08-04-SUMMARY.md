---
phase: 08-sub-lead-ticket-assignment
plan: 04
subsystem: ui
tags: [react, antd, fsd, vitest, authz-ui, tickets, bulk-actions]
status: complete

requires:
  - phase: 08-sub-lead-ticket-assignment
    provides: "08-03: selectCanAssignOthers / canAssignOthers / isSubLead in @/entities/User"
  - phase: 08-sub-lead-ticket-assignment
    provides: "08-01/08-02: the server rule (403 forbidden for someone else's assignment) on every surface"
provides:
  - "ASSIGNEES_FORBIDDEN, withAssignee, withoutAssignee in entities/Ticket (lib/assignees.ts)"
  - "Ticket sidebar: a plain member's read-only assignee list plus one Assign me / Unassign me button; forbidden handling for the picker too"
  - "New ticket: a plain member's Assign to me checkbox"
  - "Bulk bar: a plain member's Assign me / Unassign me with per-ticket bodies; try/catch around every bulk patch"
  - "BulkActions props { tickets: Pick<Ticket, 'id' | 'assignees'>[] } fed by TicketList's visible selected rows"
affects: [08-05 docs, phase 08 UAT (two 320px backstops)]

actuals:
  tokens: 13500
  tasks: 3
  commits: 5
plan_head_before: 65d1a5e07c28fe05fa8d14a947091eb5f3d4e32d
plan_head_after: 4de0e8be3be91f00a07728139c5e91dbc1b1562c

tech-stack:
  added: []
  patterns:
    - "Assignee surfaces ask selectCanAssignOthers once and render either today's picker or self-only controls"
    - "A member's assignee write is always the cached list plus or minus the viewer (withAssignee / withoutAssignee)"
    - "An assignee 'forbidden' toasts ASSIGNEES_FORBIDDEN and calls the useLazyMeQuery trigger once; the global 'forbidden' copy is untouched"

key-files:
  created:
    - ui/src/entities/Ticket/lib/assignees.ts
    - ui/src/widgets/BulkActions/BulkActions.test.tsx
  modified:
    - ui/src/entities/Ticket/index.ts
    - ui/src/features/EditTicket/TicketSidebar.tsx
    - ui/src/features/EditTicket/TicketSidebar.test.tsx
    - ui/src/features/CreateTicket/CreateTicketModal.tsx
    - ui/src/features/CreateTicket/CreateTicketModal.test.tsx
    - ui/src/widgets/BulkActions/BulkActions.tsx
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/widgets/TicketList/TicketList.test.tsx
    - ui/src/pages/TicketPage/TicketPage.test.tsx

key-decisions:
  - "Phase 8 08-04: ASSIGNEES_FORBIDDEN lives in entities/Ticket with withAssignee/withoutAssignee (order kept, no duplicate), shared by the sidebar, New ticket and the bulk bar without a feature-to-feature import"
  - "Phase 8 08-04: the sidebar member button is ref-guarded and released a macrotask after the answer, so the cached ticket already holds the answer before a second click can build on it"
  - "Phase 8 08-04: in the bulk bar any 'forbidden' (status, priority or assignees) gets ASSIGNEES_FORBIDDEN plus the /auth/me reread, as the UI-SPEC says; the member toasts count r.updated (tickets actually changed)"
  - "Phase 8 08-04: the bulk member buttons render only with a signed-in user; with n = 0 the button is disabled inside a span carrying the Tooltip (the guarded() precedent)"

patterns-established:
  - "Bulk patches never fail silently: one send() helper toasts the mapped code, keeps the selection and skips onDone"

requirements-completed: [ROLE-SUB-05]

duration: 15min
completed: 2026-11-12
---

# Phase 8 Plan 04: Assignee controls that match the server rule Summary

**Leads and sub-leads keep the full Assignees pickers on New ticket, the ticket sidebar and the bulk bar. A plain member gets controls that only add or remove themselves: a read-only list plus Assign me / Unassign me in the sidebar, an Assign to me checkbox on New ticket, and Assign me / Unassign me with per-ticket bodies in the bulk bar. Any assignment refusal shows "Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself." and rereads `/auth/me`.**

## Performance

- **Duration:** about 15 min
- **Started:** 2026-11-12T18:33:49Z
- **Completed:** 2026-11-12T18:48Z
- **Tasks:** 3 (a tracer, then two TDD tasks)
- **Files modified:** 11 (2 created)

## Accomplishments

- `ui/src/entities/Ticket/lib/assignees.ts` holds `ASSIGNEES_FORBIDDEN` and the two list helpers, exported from the slice `index.ts`. `getErrorCode.ts` still reads "Only a lead can do that." for every other `forbidden`.
- **Ticket sidebar.** `useSelector(selectCanAssignOthers)` chooses between the existing picker and the member controls. The member sees a `Flex wrap` list named **Assignees**. Each assignee is a default `Tag` with `role="listitem"`; long names ellipsize at `maxWidth: '100%'` and show the full name as a title. The member's own tag reads "{name} (you)". With nobody assigned the block says **Unassigned**. Below it is one block button:
  - **Unassign me** (`Unassign me from UL-42`) when the member is assigned;
  - **Assign me** (`Assign me to UL-42`) when they are not and Take is not offered;
  - nothing when Take is offered.
- The sidebar button is ref-guarded, shows `loading`, and the block is `aria-busy` while it runs. A save goes through `updatePatch`, so WIP warnings toast as they do for the picker. In `updatePatch`, a `forbidden` on a body with `assignees` toasts the assignment line, invalidates the ticket tag and calls the lazy `/auth/me` trigger. This covers a sub-lead whose flag was removed: the picker turns into the member controls once `/auth/me` answers (tested).
- **New ticket.** A plain member gets an unchecked **Assign to me** `Checkbox` after Priority, with the 12px (`token.fontSizeSM`) line "Only a lead or a sub-lead can assign other people." It sends `[me.id]` when checked and `[]` otherwise. A `forbidden` toasts the line, rereads `/auth/me` and leaves the modal open with its values.
- **Bulk bar.** It now takes `tickets` (id plus assignees); `TicketList` passes `tickets.filter((t) => visibleSelected.includes(t.id))`, so the WR-GAP-01 rule holds. A plain member's **Assign me** and **Unassign me** each send one request that holds only the tickets the click changes, every ticket with its own list plus or minus the member. Accessible names are `Assign me to {plural(n, 'selected ticket')}` and `Unassign me from …`. With n = 0 the button is disabled, and a Tooltip on its span gives the reason. Success toasts read "Assigned you to n tickets." and "Unassigned you from n tickets." Every bulk patch (status, priority, assignees) now catches a failure: the selection stays and `onDone` is not called.
- Test counts: the full UI suite is **3,117 / 3,117** (149 files), up from 3,053 before the phase. The build (`tsc -b` + `vite build`) and ESLint are clean.

## Task Commits

1. **Task 1 (tracer): the sidebar's member controls and the shared line.** `6b0bbbcb` (feat). Tracer gate: the automated verify was re-run end to end (TicketSidebar 34/34, build, lint) before expanding.
2. **Task 2: Assign to me on New ticket.** `4e47ec33` (test, RED: 3 of 10 failed), `1b4f9f5b` (feat, GREEN 10/10)
3. **Task 3: the bulk bar.** `10b018bb` (test, RED: 13 failed), `4de0e8be` (feat, GREEN; full suite green)

## TDD Gate Compliance

- Task 2: the RED commit `4e47ec33` failed on the three new behaviours (the checkbox, the checked submit, the forbidden handling). The other cases describe behaviour that already existed (an unchecked submit sends `[]`; leads keep the picker) and passed, as expected. GREEN is `1b4f9f5b`.
- Task 3: the RED commit `10b018bb` failed in all 12 BulkActions cases (the `tickets` prop did not exist) and in the new TicketList case. GREEN is `4de0e8be`. No refactor commit was needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test follows the new markup] The TicketPage Take test read the assignee through the old Select**
- **Found during:** Task 3 (full-suite run)
- **Issue:** `ui/src/pages/TicketPage/TicketPage.test.tsx` "Take shows for an open unassigned ticket…" signs in as a plain member and found the new assignee with `findByTitle('Max')`, the title of the Select's selected item. Members no longer get that Select.
- **Fix:** the test now finds the `Assignees` list and checks that its item reads "Max (you)". It still asserts that the assignee shows after a take.
- **Files modified:** `ui/src/pages/TicketPage/TicketPage.test.tsx` (not listed in the plan's `files_modified`)
- **Commit:** `4de0e8be`

**2. [Rule 1 - Test hygiene] Lazy test answers in BulkActions.test.tsx**
- **Found during:** Task 3 GREEN
- **Issue:** a rejected promise created at `mockReturnValue` time showed up as an unhandled rejection before the bar unwrapped it.
- **Fix:** test answers are now built when the bar calls `unwrap()`. This is test-only and folded into the feat commit `4de0e8be`.

### Notes

- The plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md. The orchestrator asked for the state and roadmap updates through gsd-tools, which follows the 08-03 precedent. ROLE-SUB-05 was already complete from 08-03 and stays complete, because this plan finishes it.
- One run of the full suite failed once in `ui/src/features/EditPhase/PhaseEditor.test.tsx` ("renumbers 5 to 5.5…", 1.3 s under load). That file is not touched by this plan. It passed alone twice and in the next full run (3,117/3,117). I logged it as a load flake and did not change it.
- The raw hex in the bulk bar's box and in the New ticket "(markdown)" label was already there. The UI-SPEC leaves both out of scope, and the new code adds no hex and no literal 12.

## Known Stubs

None.

## Threat Flags

None. No new endpoint or trust boundary. The member paths send only the viewer's change on top of the cached list (T-08-21, T-08-22), and every bulk failure is reported (T-08-23). A `forbidden` rereads `/auth/me` (T-08-24). No package was installed (T-08-SC).

## Verification

- `export const ASSIGNEES_FORBIDDEN` is in `ui/src/entities/Ticket/lib/assignees.ts` (grep), and the `index.ts` exports it: found.
- `useSelector(selectCanAssignOthers)` is in `ui/src/features/EditTicket/TicketSidebar.tsx` (grep): found. The same file imports nothing from `@/features/`.
- "Only a lead can do that." in `ui/src/shared/api/getErrorCode.ts`: unchanged.
- `ticketIds={` no longer appears in `ui/src/widgets/TicketList/TicketList.tsx`; `tickets={tickets.filter` does; `ui/src/widgets/BulkActions/BulkActions.tsx` has one `catch` (grep -c).
- The `can_assign` grep gate (outside generated code, tests, selectors and UserAdminActions) finds nothing.
- End-of-phase UAT backstops, not checked here: at 320px, the bulk bar with a member's two buttons plus the Status and Priority Selects should wrap without a page side-scroll, and the header account label should show `sub-lead` with a long name.

## Self-Check: PASSED

- FOUND: ui/src/entities/Ticket/lib/assignees.ts, ui/src/widgets/BulkActions/BulkActions.test.tsx
- FOUND commits: 6b0bbbcb, 4e47ec33, 1b4f9f5b, 10b018bb, 4de0e8be (all ancestors of HEAD)
