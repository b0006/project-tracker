---
id: 0019
title: MCP tool budget raised to 30
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- D-24 capped the MCP surface at 25 flat, verb-named tools, so that an AI client running a small model can still pick the right one. `test_mcp.py` locks the names. Phase 4 reached the cap with `ticket_dev_status` and `link_pr`.
- Phase 5 adds a new domain, the team docs (DOCS-02, DOCS-03). AI clients must list, read and search the docs, ask for the team's coding rules on a topic, and the lead's client must write pages with a preview. That is four tools: `list_docs`, `get_doc`, `get_conventions` and `save_doc`. Docs search goes into the existing `search` tool as a `scope` argument, so it costs no tool.
- Most of the team works through AI clients configured from `_docs/MCP-SETUP.md`. A renamed or removed tool breaks every one of those configs, including the auto-approve lists.

## Options considered
1. **Merge or retire Phase 2-4 tools** (for example fold `cycle_history` into `cycle_status`) to free four slots: stays under 25, but breaks the clients the team already configured and makes the merged tools' arguments harder for a model.
2. **`action=` parameters** (one `docs(action=...)` tool): one slot, but it breaks the flat, verb-named convention (D-24) that `test_mcp_setup_doc.py` enforces, and a read-only and a write action would share one auto-approve entry.
3. **A separate docs MCP server:** no budget change, but every teammate configures and authenticates a second server, and the tools would not share the tracker's token and services.
4. **Raise the cap to 30:** four tools in the existing server, one slot left.

## Decision
Option 4 (D-12). The cap is 30; Phase 5 uses 29 (25 + `list_docs`, `get_doc`, `get_conventions`, `save_doc`). The one free slot is kept for Phase 6's report posting. `test_mcp.py` locks the 29 names and asserts `len <= 30`, so the next tool is added on purpose, with this budget in view. `save_doc` follows the preview/confirm rule and is never auto-approved in the setup guide.

## Consequences
**Easier:**
- No existing client config changes; the guide only adds the four tools.
- Docs tools keep the conventions of the other tools (flat names, `_actor` first, untrusted text in markers, preview by default for the write).

**Harder:**
- A model sees 29 tool descriptions instead of 25, which costs context on every request. The docs tools keep their descriptions short.
- After Phase 6 there is no slot left: a further tool needs another ADR, or retiring one.

**Revisit when:** Phase 6 takes the last slot, or a client the team uses starts failing with this many tools.

## Follow-ups
- REQUIREMENTS.md MCP-01 says "about 20-25" tools: add a note that it became 29 under the cap of 30 set here.
