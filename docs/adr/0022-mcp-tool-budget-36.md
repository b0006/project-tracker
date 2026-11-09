---
id: 0022
title: MCP tool budget raised to 36 and allocated per phase
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- D-24 capped the MCP surface at 25 flat, verb-named tools, so that an AI client running a small model can still pick the right one. Phase 5's [ADR 0019](0019-mcp-tool-budget-30.md) raised the cap to 30 for the docs tools: 29 are used, and the last slot is reserved for Phase 6's report posting. `test_mcp.py` locks the names.
- Phases 5.2 to 5.4 add new read domains for AI clients. Phase 5.2 brings the product roadmap: the overview, the phase list and one phase with its tickets (`roadmap`, `list_phases`, `get_phase`). Phase 5.3 brings the coverage of the spec's (ТЗ) requirements by tickets (`tz_coverage`), and Phase 5.4 (WIP limits and the async daily) needs up to two more. Lane A (Phase 5.1, sign-in) adds no tool.
- Most of the team works through AI clients configured from `_docs/MCP-SETUP.md`. A renamed, merged or removed tool breaks every one of those configs, including the auto-approve lists.

## Options considered
1. **Merge tools behind `action=` parameters** (one `roadmap(action=...)` tool): saves slots, but breaks the flat, verb-named convention (D-24) that `test_mcp_setup_doc.py` enforces, and makes each tool's arguments harder for a small model.
2. **Retire or merge existing tools** (for example fold `cycle_history` into `cycle_status`): stays under 30, but breaks the clients the team already configured.
3. **A second MCP server** for the planning domains: no budget change, but every teammate configures and authenticates a second server, and its tools would not share the tracker's token and services.
4. **Raise the cap to 36 and allocate it per phase:** every planned tool fits in the existing server, and each phase knows its share in advance.

## Decision
Option 4 (5.2 D-14). The cap is 36, allocated as:

| Who | Tools | Slots |
|---|---|---|
| Phases 2-5 (in use) | the 29 tools of ADR 0019 | 29 |
| Phase 5.2 | `roadmap`, `list_phases`, `get_phase` | up to 3 |
| Phase 5.3 | `tz_coverage` | up to 1 |
| Phase 5.4 | to be named in its plan | up to 2 |
| Lane A (Phase 5.1, sign-in) | none | 0 |
| Phase 6 | report posting (the slot ADR 0019 reserved) | 1 |

29 + 3 + 1 + 2 + 1 = 36. `test_mcp.py` locks the exact names and asserts `len(names) <= 36`, with no count literal, so parallel lanes never conflict on a number. A phase that does not use its slots does not hand them to another phase silently. Any tool beyond this allocation needs a new ADR. The roadmap tools are read-only: phases are created, edited and imported by the lead in the web app.

## Consequences
**Easier:**
- Clients configured from `_docs/MCP-SETUP.md` keep working: the guide only adds tools, and every existing name and argument stays.
- The three roadmap tools carry `read_only_hint`, as the cycle, docs, team, report and GitHub read tools do; the ticket read tools (`whoami`, `my_work`, `list_tickets`, `get_ticket`, `search`, `board`, `ticket_history`) carry no annotation. Auto-approval does not follow the annotation: the guide's client arrays list only read tools, never a write tool, and `test_mcp_setup_doc.py` enforces this.

**Harder:**
- A model sees up to 36 tool descriptions, and the server instructions grow with each domain. New tools keep their descriptions short.
- When the allocation is used up there is no slot left: the next tool needs another ADR, or retiring one.

**Revisit when:** a phase needs more than its share, or a client the team uses starts failing with this many tools.

## Follow-ups
- REQUIREMENTS.md MCP-01's note, which Phase 5 set to "29 tools; ADR 0019 raised the cap to 30", gains "32 of 36 after Phase 5.2" (05.2-11 writes it).
