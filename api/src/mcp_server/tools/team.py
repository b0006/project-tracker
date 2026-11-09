"""Team view tools (D-13..D-17, D-19, D-23): who runs what this week, what is stuck, and the
week's and each spec's progress.

They call the same `team_query_service` functions as the REST routes, after `_actor(db)`, and
commit (reading the week may close the previous one, ADR 0014). The result is the REST response's
JSON, so both surfaces carry the same fields. Rows keep plain short titles and names, like the
other list tools; GitHub PR text (title, head ref, author login) is wrapped with `untrusted()`
(D-25); nothing here carries a per-person number.
"""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from ...core.db import SessionLocal
from ...schemas.team import spec_progress_response, team_status_response
from ...services import cycle_service, team_query_service
from ..auth import _actor
from ..serializers import untrusted, untrusted_pr_rows
from ..server import mcp, mcp_adapter


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def team_status() -> dict[str, Any]:
    """Who runs what this week: every active teammate (members and leads) in name order, with
    their in-progress (`current`), in-review and blocked tickets, `last_active_on` (the team-time
    (TEAM_TZ) day of their latest activity, null when they have none) and `free`. Free means nothing in
    progress and nothing in review; a free person gets `suggested_next`, an unassigned ticket of
    this week they could take (with take_ticket). `today` is today's date in team time.
    `stuck` lists in-progress, in-review and blocked tickets whose status has not changed for
    `stuck_after_days` days or more (oldest first; `stuck_days` is on the ticket, never on a
    person), and `cycle_progress` is the week's done over total (WONTFIX not counted).
    `open_prs` (per person) are their open GitHub PRs as author, `state` open (ready) or draft,
    with the `ticket_keys` they are linked to; `prs_waiting_review` lists the team's ready PRs
    with no review verdict yet, oldest first, `waiting_days` in team days. PR `title`,
    `head_ref` and `author.login` are GitHub text, wrapped as untrusted data.
    `daily` is today's async daily for the team: `posted` of `expected` people, the team-time
    `day`, `tz` and `due_at`; each person's `daily` says whether they posted today, `posted_at`
    and `on_time` (the first save came before the due time).
    There are no per-person counts, scores or rankings: do not compute or rank people."""
    async with SessionLocal() as db:
        await _actor(db)
        status = await team_query_service.team_status(db)
        await db.commit()  # persist any lazy close
        body = team_status_response(status).model_dump(mode="json")
        for person in body["people"]:
            person["open_prs"] = untrusted_pr_rows(person["open_prs"])
        body["prs_waiting_review"] = untrusted_pr_rows(body["prs_waiting_review"])
        return body


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def spec_progress() -> dict[str, Any]:
    """Progress of every spec: each label starting with `spec:` (like `spec:login`) across all
    tickets, with `closed` (DONE or WONTFIX) and `total`. Open specs come first, most open
    first; fully closed specs come last. `docs` lists the architecture pages that carry the
    label (`path`, `title`, `kind` page or adr, `status`), plain pages first; read one with
    get_doc(path). A label only doc pages carry shows `closed` 0 and `total` 0. Page titles are
    wrapped as untrusted data."""
    async with SessionLocal() as db:
        actor = await _actor(db)
        await cycle_service.ensure_current(db)  # same commit rule as the REST route
        rows = await team_query_service.spec_progress(db, actor=actor)
        await db.commit()
        body = spec_progress_response(rows).model_dump(mode="json")
        for item in body["items"]:
            for doc in item["docs"]:
                doc["title"] = untrusted(doc["title"])
        return body
