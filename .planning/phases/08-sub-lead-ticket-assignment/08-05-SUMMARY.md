---
phase: 08-sub-lead-ticket-assignment
plan: 05
subsystem: docs
tags: [adr, architecture, claude-md, mcp-guide, migrations, changelog]
status: complete
requires:
  - phase: 08-sub-lead-ticket-assignment
    provides: "08-01/08-02: users.can_assign, authz.can_assign_others / ensure_assignment_allowed, LEAD_ONLY_KEYS, whoami fields; 08-03/08-04: selectCanAssignOthers, isSubLead, the sub-lead tag and the member controls"
provides:
  - "ADR 0026 (accepted, amends ADR 0010) with its index row and docAnchor case"
  - "docs/ARCHITECTURE.md: users.can_assign, the check in flow 2, rule 2's row-dependent exception, rule 34, the Roles line, migrations 0021, Phase 8 under Deviations"
  - "CLAUDE.md, _docs/MCP-SETUP.md (ru), _docs/MIGRATIONS.md and CHANGELOG.md describe Phase 8 as built"
affects: [phase 08 verification, the next deploy (docs-sync picks up the bundle)]
actuals:
  tokens: 6300
  tasks: 2
  commits: 2
plan_head_before: c7ff6463ba4cc40c954c8d0532a3def95802bbe4
plan_head_after: 010a07c086ba0bb0016f426438d4ffe21288fefd
tech-stack:
  added: []
  patterns:
    - "An ADR that amends an accepted one without editing it (the 0019 -> 0022 precedent)"
key-files:
  created:
    - docs/adr/0026-sub-lead-can-assign-flag.md
  modified:
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - _docs/MCP-SETUP.md
    - _docs/MIGRATIONS.md
    - CHANGELOG.md
key-decisions:
  - "Phase 8 08-05: ADR 0026 amends ADR 0010 (two roles, no catalog, plus one lead-set capability flag); 0010 stays accepted and unedited"
  - "Phase 8 08-05: the assignment check is recorded as the one row-dependent exception to authorization-before-existence (404 before 403, as for comment ownership)"
requirements-completed: [ROLE-SUB-06]
coverage:
  - id: D1
    description: "ADR 0026 is a valid bundled page: indexed, links resolve, anchors match on the server and in the UI"
    requirement: ROLE-SUB-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_doc_outline.py + test_docs_bundle.py + test_docs_read.py + test_docs_sync.py + test_mcp_docs.py (201 passed)"
        status: pass
      - kind: unit
        ref: "npm --prefix ui test -- docAnchor (77 passed)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The Russian MCP guide states the rule and keeps the auto-approve arrays read-only"
    requirement: ROLE-SUB-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_setup_doc.py (passed with test_doc_outline.py, 123 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "ARCHITECTURE, CLAUDE.md, MIGRATIONS and CHANGELOG read as the code does (wording and accuracy)"
    requirement: ROLE-SUB-06
    human_judgment: true
    rationale: "Prose accuracy is checked by greps for the code names, not by a test; a reader should confirm the wording"
duration: 12min
completed: 2026-11-12
---

# Phase 8 Plan 05: The sub-lead rule in the ADR, the architecture page and the team docs Summary

**ADR 0026 records sub-leads as one lead-set `users.can_assign` flag that amends ADR 0010, with the D-13 order (create checks first; an update checks after the ticket is loaded, so 404 comes before 403). ARCHITECTURE gains rule 34. CLAUDE.md, the Russian MCP guide, MIGRATIONS and CHANGELOG now say who may assign whom. The full api suite passes: 5,632 tests.**

## Performance

- **Duration:** about 12 min (the full suite took 9.5 min of it)
- **Started:** 2026-11-12T18:51Z
- **Completed:** 2026-11-12T19:03Z
- **Tasks:** 2 (a tracer, then the docs task)
- **Files modified:** 8 (1 created)

## Accomplishments

- **ADR 0026** "Sub-leads by a lead-set can_assign flag, not a role" (accepted). It has exactly the five `##` sections. It covers:
  - the four options (a third role, a catalog, one flag, UI-only gating);
  - the rule, with sets compared and 403 `forbidden` with nothing written;
  - the one helper, called only in `ticket_service`;
  - the D-13 order;
  - bulk all-or-nothing;
  - who sets the flag (D-06, D-12, D-11);
  - exposure (D-10);
  - the follow-up: the lead turns the flag on after the deploy.

  ADR 0010 is untouched. The index row and the `docAnchor.cases.json` case are in place.
- **docs/ARCHITECTURE.md:**
  - the `users` row gains `can_assign`;
  - the migration header and the Components row now read 0021, next 0022;
  - flow 2 step 1 names `authz.ensure_assignment_allowed`;
  - rule 2 names the row-dependent exception;
  - new rule 34;
  - the Security model's Roles line names the flag and `selectCanAssignOthers`;
  - Deviations gains a Phase 8 line.

  Flow 8 (Take) is unchanged.
- **CLAUDE.md:**
  - the architecture summary range is 0001..0021;
  - Roles now covers sub-leads;
  - the MCP paragraph names `me.can_assign` / `me.can_assign_others` and the `(code: forbidden)` rule;
  - the Tickets line points to rule 34;
  - the authorization invariant names `ensure_assignment_allowed` and its order;
  - the migrations invariant now covers 0021, and the next revision is `0022_<slug>.py`;
  - in the key paths, the latest migration is `0021_sub_lead.py`, and the selector row names `selectCanAssignOthers` and `isSubLead`.
- **_docs/MCP-SETUP.md (Russian):** the rule now appears in four places, with no new heading:
  - the `whoami` row;
  - the `create_ticket` row;
  - the `update_ticket` row, which also says to send the current list with only your own change;
  - one sentence next to Take.

  The autoApprove / alwaysAllow arrays and the never-auto-approve list are unchanged.
- **_docs/MIGRATIONS.md:** "Twenty-one migrations … next `0022_<slug>.py`", plus the `0021_sub_lead` row.
- **CHANGELOG.md:** a new top section, "Phase 8: Sub-lead Ticket Assignment (migration 0021; MCP 37 of 37)". It has no names, tokens or env values.

## Task Commits

1. **Task 1 (tracer): ADR 0026, the index row, the anchor case, ARCHITECTURE.** `aa74029f` (docs). Tracer gate: the Task 1 verify ran end to end: the api doc tests (201 passed) and the UI `docAnchor` test (77 passed). After that, Task 2 started.
2. **Task 2: CLAUDE.md, the MCP guide, MIGRATIONS, CHANGELOG; full suite.** `010a07c0` (docs)

## Verification

- `test_doc_outline.py`, `test_docs_bundle.py`, `test_docs_read.py`, `test_docs_sync.py`, `test_mcp_docs.py`: 201 passed.
- `npm --prefix ui test -- docAnchor`: 1 file, 77 tests passed.
- `test_mcp_setup_doc.py` + `test_doc_outline.py`: 123 passed.
- Full api suite: **5,632 passed**, 3 deselected (the load test), in 9 min 33 s.
- `uvx ruff@0.17.2 check .`: all checks passed. `format --check`: 319 files already formatted.
- Acceptance greps:
  - `^id: 0026`: found. The ADR has 5 `##` headings.
  - The ADR file name is found in both the README and the cases JSON.
  - `^34\. ` is found in ARCHITECTURE. `ensure_assignment_allowed` appears 2 times there and `can_assign` 5 times (baseline 0).
  - `git diff --exit-code` on ADR 0010 passes.
  - CLAUDE.md: `Next revision is \`0022_<slug>.py\`` is found, and the old `0021` line is gone (count 0). `ensure_assignment_allowed`, `can_assign_others` and `selectCanAssignOthers` are all found.
  - `саб-лид` appears on 4 lines of the MCP guide (baseline 0).
  - `0021_sub_lead` is in MIGRATIONS, and the Phase 8 heading is in CHANGELOG.
- Plan-level name check: every name the docs use exists in the code. There are 14 hits for `ensure_assignment_allowed|can_assign_others|LEAD_ONLY_KEYS` in non-test api code, and `selectCanAssignOthers|isSubLead|ASSIGNEES_FORBIDDEN` is found in `ui/src`.
- The diff has no `skut_`, token or password values and no teammate names.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Accuracy] Three more ARCHITECTURE spots still said 0020 / next 0021**
- **Found during:** Task 1
- **Issue:** The Data model header line ("last `0020_calendar.py` (next `0021_<slug>.py`)") and the Components table's migrations cell ("`0001`..`0020` … Next revision `0021_<slug>.py`") would have been wrong after Phase 8. The plan did not list them.
- **Fix:** Both now name `0021_sub_lead` and the next revision `0022_<slug>.py`. The Components cell gained "Phase 8: `0021_sub_lead`, `users.can_assign`".
- **Files modified:** docs/ARCHITECTURE.md
- **Commit:** `aa74029f`

**2. [Wording] CLAUDE.md key path row renamed**
- The row "Role selector" became "Role and capability selectors" so that it can name `selectIsLead`, `selectCanAssignOthers` and `isSubLead`. The path is unchanged.

**Total deviations:** 1 auto-fixed (accuracy), 1 wording note. **Impact:** none on scope. The docs match the code.

## Known Stubs

None.

## Threat Flags

None. The changes are docs only. No write tool was added to autoApprove (T-08-25). No secret or name is in the docs (T-08-26). The bundle tests are green (T-08-27). The deviation is recorded in ADR 0026 and the Deviations line (T-08-28). No package was installed (T-08-SC).

## Next

Phase 8's five plans are complete. The phase is ready for verification and UAT, including the 320px backstops from 08-03 and 08-04.

## Self-Check: PASSED

- FOUND: docs/adr/0026-sub-lead-can-assign-flag.md
- FOUND commits: aa74029f, 010a07c0 (both ancestors of HEAD)
