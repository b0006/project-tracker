"""D-26: the team's MCP guide (`_docs/MCP-SETUP.md`, Russian) stays complete and safe.

- Every registered tool appears in it as a backticked name, so a new tool cannot ship undocumented.
- Its autoApprove / alwaysAllow arrays name read-only tools only: a write tool there would run
  without the user ever seeing a confirmation prompt (T-02-03).
- No tool multiplexes through an `action` argument (D-24: flat, verb-named tools).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from src import mcp_server as m

GUIDE = Path(__file__).resolve().parents[3] / "_docs" / "MCP-SETUP.md"

# Tools that only read. Anything else must be confirmed by a human every time.
AUTO_APPROVE_OK = {
    "whoami",
    "my_work",
    "board",
    "list_tickets",
    "get_ticket",
    "search",
    "ticket_history",
    "cycle_status",
    "list_cycles",
    "cycle_history",
    "team_report",  # read-only (lead-only in the service)
    "team_status",
    "spec_progress",
    "ticket_dev_status",  # read-only (D-29)
    "list_docs",  # read-only (D-11)
    "get_doc",
    "get_conventions",
    "roadmap",  # read-only (5.2 D-13)
    "list_phases",
    "get_phase",
    "team_daily",  # read-only (5.4 D-17)
    "tz_coverage",  # read-only (5.3 D-09)
    "upcoming_meetings",  # read-only (7 D-29)
    "available_tickets",  # read-only (ADR 0032)
    "suggest_next_tickets",
}

_ARRAY_RE = re.compile(r'"(?:autoApprove|alwaysAllow)"\s*:\s*(\[[^\]]*\])')


def _guide() -> str:
    return GUIDE.read_text(encoding="utf-8")


async def test_guide_lists_every_tool():
    text = _guide()
    names = [t.name for t in await m.mcp.list_tools()]
    assert names
    missing = [n for n in names if f"`{n}`" not in text]
    assert not missing, f"Document these MCP tools in _docs/MCP-SETUP.md: {missing}"


def test_auto_approve_arrays_are_read_only():
    arrays = [json.loads(a) for a in _ARRAY_RE.findall(_guide())]
    assert len(arrays) >= 2, "expected the Cline autoApprove and Roo alwaysAllow arrays"
    for arr in arrays:
        assert arr, "an empty auto-approve array is pointless; drop it instead"
        assert set(arr) <= AUTO_APPROVE_OK, f"write tools must never be auto-approved: {arr}"


async def test_read_only_set_matches_registered_tools():
    # A renamed or removed read tool would leave a stale name in the guide's arrays.
    assert {t.name for t in await m.mcp.list_tools()} >= AUTO_APPROVE_OK


def test_guide_explains_keys_and_untrusted_marker():
    text = _guide()
    assert "UL-42" in text
    assert "untrusted-data" in text


async def test_no_tool_multiplexes_through_action():
    for t in await m.mcp.list_tools():
        props = (t.input_schema or {}).get("properties", {})
        assert "action" not in props, f"{t.name} takes action=: split it into verb tools (D-24)"


async def test_the_tool_budget_adr_names_the_tools_that_carry_read_only_hint():
    """WR-03 (api-surface): ADR 0022 says which tools carry `read_only_hint`; the ticket read
    tools it names as unannotated really carry no hint, and the roadmap tools do."""
    adr = (Path(__file__).resolve().parents[3] / "docs/adr/0022-mcp-tool-budget-36.md").read_text(
        encoding="utf-8"
    )
    tools = {t.name: t for t in await m.mcp.list_tools()}

    def hinted(name: str) -> bool:
        ann = tools[name].annotations
        return bool(ann is not None and ann.read_only_hint)

    for name in ("roadmap", "list_phases", "get_phase"):
        assert hinted(name), name
    for name in ("whoami", "my_work", "list_tickets", "get_ticket", "search", "board"):
        assert f"`{name}`" in adr
        assert not hinted(name), name
    assert not hinted("ticket_history")
