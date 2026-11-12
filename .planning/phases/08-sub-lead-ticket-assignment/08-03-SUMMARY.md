---
phase: 08-sub-lead-ticket-assignment
plan: 03
subsystem: ui
tags: [react, antd, fsd, vitest, authz-ui, users-page]
status: complete

requires:
  - phase: 08-sub-lead-ticket-assignment
    provides: "08-02: UserResponse.can_assign / UserPatchRequest.can_assign in the generated client; the lead-only PATCH gate"
provides:
  - "canAssignOthers, isSubLead, selectCanAssignOthers in entities/User/model/selectors.ts, exported from @/entities/User"
  - "RoleTag { isLead, subLead? }: lead (purple filled) / sub-lead (purple outlined) / member, always one tag"
  - "Users row menu item Make sub-lead / Remove sub-lead (TeamOutlined) with confirms, PATCH {can_assign} only, toasts, mapped failures"
  - "The D-11 sentence on the Make member confirm of a flagged lead"
  - "The sub-lead tag on the Users role column (with tooltip), the Header account menu and Settings Profile Role line"
affects: [08-04 (gates New ticket, sidebar and bulk bar on selectCanAssignOthers), 08-05 docs]

actuals:
  tokens: 7000
  tasks: 2
  commits: 3
plan_head_before: 1a9c13688fd4074262f1750e2d9d1b2f5442ece9
plan_head_after: 2e3c64a96ed59c62a2580a2c038d35baa08ede25

tech-stack:
  added: []
  patterns:
    - "Capability selectors next to the role selector: the only place the UI reads role or can_assign to decide what someone may do"
    - "A plain function component inside a Tooltip is wrapped in a span, which takes the hover handlers"

key-files:
  created:
    - ui/src/entities/User/model/selectors.test.ts
    - ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx
  modified:
    - ui/src/entities/User/model/selectors.ts
    - ui/src/entities/User/index.ts
    - ui/src/entities/User/ui/RoleTag/RoleTag.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/pages/UsersPage/UsersPage.test.tsx
    - ui/src/widgets/Header/Header.tsx
    - ui/src/widgets/Header/Header.test.tsx
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/pages/SettingsPage/SettingsPage.test.tsx

key-decisions:
  - "Phase 8 08-03: canAssignOthers = is_active && (lead || can_assign === true); isSubLead = !lead && can_assign === true (display only, a deactivated sub-lead still reads sub-lead); a missing can_assign counts as false"
  - "Phase 8 08-03: the Users page sub-lead tag sits in a span inside the Tooltip, because RoleTag does not forward the Tooltip's hover props; Header and Settings show the tag with no tooltip"
  - "Phase 8 08-03: the sub-lead toggle sends PATCH /users/{id} with exactly { can_assign: !user.can_assign } through the existing run() helper; no optimistic update, the Users tag invalidation refetches the list"

patterns-established:
  - "Role-adjacent capabilities go in entities/User/model/selectors.ts; components ask selectCanAssignOthers / isSubLead, never can_assign directly (grep gate in the plan)"

requirements-completed: [ROLE-SUB-05]

duration: 14min
completed: 2026-11-12
---

# Phase 8 Plan 03: The lead's sub-lead toggle and the sub-lead role tag Summary

**The lead turns a member into a sub-lead (and back) from the Users row menu with a confirm, a PATCH carrying only `can_assign` and a toast; `sub-lead` shows as one outlined purple tag on the Users page, in the header and in Settings; the UI gets `selectCanAssignOthers` for 08-04.**

## Performance

- **Duration:** about 14 min
- **Started:** 2026-11-12T18:18:37Z
- **Completed:** 2026-11-12T18:32Z
- **Tasks:** 2 (tracer + TDD)
- **Files modified:** 13 (2 created)

## Accomplishments

- `canAssignOthers`, `isSubLead`, `selectCanAssignOthers` sit next to `isLeadUser` and are exported from `@/entities/User`. The selectors file is still the only place the UI compares role names or reads `can_assign` for a decision. The plan's grep gate prints nothing.
- `RoleTag` has three states and always renders one tag. A lead with the flag reads only `lead`.
- The Users row menu now reads … Reset password · **Make sub-lead** / **Remove sub-lead** · Make lead · divider · Deactivate. The item shows only on active rows that are not a lead and not your own. The UI-SPEC copy is used word for word, the OK button is not `danger`, and failures go through `errorMessage(code)`.
- The **Make member** confirm for a lead with `can_assign` ends with "They stay a sub-lead, so they can still assign tickets to other people." The confirm for a lead without the flag is unchanged.
- The Users role column shows the `sub-lead` tag with its tooltip "A member who can assign tickets to anyone. Only a lead can change this." The Header account menu and the Settings Role line show the tag too, without the tooltip.

## Task Commits

1. **Task 1 (tracer): Make sub-lead from the Users row menu; the row reads sub-lead.** Commit `826e9486` (feat)
2. **Task 2 (TDD): Remove, the rows that never offer it, failures, the demotion sentence, the tag everywhere.**
   - RED: `2b9351ed` (test). `check tdd-red-evidence` returned `RED_EVIDENCE_OK` / `target_test_failed` on the target "the Make member confirm of a lead with the flag says they stay a sub-lead (D-11)". The Header and Settings sub-lead tests also failed as planned.
   - GREEN: `2e3c64a9` (feat)

## Verification

- Target suites (`selectors RoleTag UserAdminActions UsersPage Header SettingsPage`): 7 files, 218 tests pass.
- Full `npm --prefix ui test`: 148 files, 3086 tests pass.
- `npm --prefix ui run build` and `npm --prefix ui run lint` are clean.
- Acceptance greps: all three `subLead={isSubLead(` callers are found. `RoleTag.tsx` has 0 hex colors. Outside the generated client, tests, selectors and UserAdminActions, nothing in `ui/src` reads `can_assign`.
- At 320px the Users table still scrolls inside its own wrapper (`scroll={{ x: 1340 }}`, untouched). The role column stays 96px wide.

## TDD Gate Compliance

- RED `test(08-03)` (`2b9351ed`) comes before GREEN `feat(08-03)` (`2e3c64a9`).
- Task 1 already built the selectors, `RoleTag` and Remove sub-lead (the plan places them in the tracer). So their Task 2 tests (the selectors truth table, `RoleTag`, Remove, the absent rows, failure toasts) pass in RED. This is not an unexpected GREEN: the plan assigns that behavior to Task 1. The RED evidence covers the behavior that Task 2 adds: the demotion sentence and the Header and Settings tag.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing coverage] Header and Settings sub-lead assertions**
- **Found during:** Task 2
- **Issue:** Task 2 changes `Header.tsx` and `SettingsPage.tsx`, but the files to test did not include their tests. Without them the two callers had no RED evidence.
- **Fix:** One test each. `renderHeader` gained an optional `me` argument; the existing calls are unchanged.
- **Files modified:** ui/src/widgets/Header/Header.test.tsx, ui/src/pages/SettingsPage/SettingsPage.test.tsx
- **Commit:** `2b9351ed`

**2. [Rule 3 - Blocking] Single-line assertion for the RED target**
- **Found during:** Task 2 RED
- **Issue:** On a failed `getByText`, Testing Library prints a multi-line DOM dump. Vitest's TAP reporter writes it unindented, so the RED classifier rejected the report as `invalid_record` ("Non-TAP data").
- **Fix:** The demotion-sentence tests now assert on `dialog.textContent` (`toContain` / `not.toContain`), which gives a one-line failure. The RED run was narrowed to the target with `-t`.
- **Commit:** `2b9351ed`

**3. [Plan note] The Users role column keeps the plan's `RoleTag isLead={isLeadUser(u)} subLead={isSubLead(u)}` call. It wraps the tag in a `span` inside the Tooltip only for a sub-lead, because `RoleTag` does not forward hover props.**

## Deferred Issues

- `src/pages/TzPage/TzPage.test.tsx > TzPage: Items filters in the URL > ignores /tz?status=VERIFYING` failed once in the first full-suite run and passed in both isolated reruns and in the second full run. It looks like a flake under load. It is not related to this plan, so it was not touched.

## Threat Flags

None. No new endpoint or trust boundary. The toggle uses the existing `PATCH /users/{id}`, which the 08-02 `LEAD_ONLY_KEYS` gate protects. The page stays behind `RequireLead`. Names are rendered as React text (T-08-16..18 mitigated as planned).

## Known Stubs

None.

## UAT backstop (end of phase, not a checkpoint)

- At 320px, the header account menu label with `sub-lead` and a long name should wrap (UI-SPEC UI Considerations 🧪).

## Self-Check: PASSED

- FOUND: ui/src/entities/User/model/selectors.test.ts, ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx
- FOUND commits: 826e9486, 2b9351ed, 2e3c64a9
