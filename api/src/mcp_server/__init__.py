"""The MCP server package. `main.py` imports `build_mcp_app` and `mcp` from here; tests call the
tool functions as `src.mcp_server.<tool>()`.

`_token_user_id` is deliberately not re-exported: `_actor` looks it up in `auth` at call time, so
patch `src.mcp_server.auth._token_user_id` (a patch on this package would do nothing).
"""

from __future__ import annotations

from . import tools
from .auth import ApiTokenVerifier, _actor
from .server import ToolError, build_mcp_app, mcp, mcp_adapter
from .tools.cycles import (
    close_cycle,
    cycle_history,
    cycle_status,
    list_cycles,
    plan_cycle,
    take_ticket,
)
from .tools.daily import post_daily, team_daily
from .tools.docs import get_conventions, get_doc, list_docs, save_doc
from .tools.github import link_pr, ticket_dev_status
from .tools.meetings import upcoming_meetings
from .tools.next import available_tickets, suggest_next_tickets
from .tools.reports import (
    draft_weekly_report,
    post_team_report,
    submit_weekly_report,
    team_report,
)
from .tools.roadmap import get_phase, list_phases, roadmap
from .tools.team import spec_progress, team_status
from .tools.tickets import (
    add_comment,
    board,
    create_ticket,
    get_ticket,
    list_tickets,
    my_work,
    search,
    ticket_history,
    update_ticket,
    whoami,
)
from .tools.tz import tz_coverage
from .tools.users import set_user_active, set_user_role

__all__ = [
    "ApiTokenVerifier",
    "ToolError",
    "_actor",
    "add_comment",
    "available_tickets",
    "board",
    "build_mcp_app",
    "close_cycle",
    "create_ticket",
    "cycle_history",
    "cycle_status",
    "draft_weekly_report",
    "get_conventions",
    "get_doc",
    "get_phase",
    "get_ticket",
    "link_pr",
    "list_cycles",
    "list_docs",
    "list_phases",
    "list_tickets",
    "mcp",
    "mcp_adapter",
    "my_work",
    "plan_cycle",
    "post_daily",
    "post_team_report",
    "roadmap",
    "save_doc",
    "search",
    "set_user_active",
    "set_user_role",
    "spec_progress",
    "submit_weekly_report",
    "suggest_next_tickets",
    "take_ticket",
    "team_daily",
    "team_report",
    "team_status",
    "ticket_dev_status",
    "ticket_history",
    "tools",
    "tz_coverage",
    "upcoming_meetings",
    "update_ticket",
    "whoami",
]
