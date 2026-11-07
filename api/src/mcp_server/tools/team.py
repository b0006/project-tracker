"""Team view tools (D-13, D-14, D-19, D-23): who runs what this week.

They call the same `team_query_service` functions as the REST routes, after `_actor(db)`, and
commit (reading the week may close the previous one, ADR 0014). The result is the REST response's
JSON, so both surfaces carry the same fields. Rows keep plain short titles and names, like the
other list tools; nothing here carries a per-person number.
"""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from ...core.db import SessionLocal
from ...schemas.team import team_status_response
from ...services import team_query_service
from ..auth import _actor
from ..server import mcp, mcp_adapter


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def team_status() -> dict[str, Any]:
    """Who runs what this week: every active teammate (members and leads) in name order, with
    their in-progress (`current`), in-review and blocked tickets, `last_active_on` (the Moscow-time
    day of their latest activity, null when they have none) and `free`. Free means nothing in
    progress and nothing in review; a free person gets `suggested_next`, an unassigned ticket of
    this week they could take (with take_ticket). `today` is today's date in team time.
    There are no per-person counts, scores or rankings: do not compute or rank people."""
    async with SessionLocal() as db:
        await _actor(db)
        status = await team_query_service.team_status(db)
        await db.commit()  # persist any lazy close
        return team_status_response(status).model_dump(mode="json")
