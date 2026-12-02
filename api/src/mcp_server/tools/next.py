"""What can I take next (ADR 0032): `available_tickets` and `suggest_next_tickets`, read-only.

They call the same `next_ticket_service` functions as REST `GET /me/available-tickets` and
`GET /me/next-tickets`, after `_actor(db)` (so "me" is the token's owner), and commit (reading
the week may close the previous one, ADR 0014). The result is the REST response's JSON plus each
row's `url`; ticket titles stay plain like every list row, and phase titles (roadmap text) are
wrapped with `untrusted()`.
"""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from ...core.db import SessionLocal
from ...schemas.next_tickets import available_tickets_response, next_tickets_response
from ...schemas.phase import PhaseNumInput
from ...services import next_ticket_service
from ..auth import _actor
from ..serializers import _url, untrusted
from ..server import mcp, mcp_adapter


def _decorate(row: dict[str, Any]) -> dict[str, Any]:
    row["phase"]["title"] = untrusted(row["phase"]["title"])
    row["url"] = _url(row["id"])
    return row


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def available_tickets(
    area: str | None = None,
    phase: PhaseNumInput | None = None,
    limit: int = next_ticket_service.DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Tickets you can take right now. Available means all of: TODO or BACKLOG (not IDEA, not
    started, not closed); every ticket it depends on is DONE or WONTFIX; nobody holds it, or you
    do; and it is in an open roadmap phase (numbered, not 999.x backlog, not DONE).
    Ordered: this week's cycle first, then priority (URGENT → LOW), then phase order, then
    `blocks_count` (how many open tickets it unblocks, most first).

    - area: one ticket area, like FRONTEND (whoami lists them)
    - phase: a phase number as a string, like "5" or "5.2"
    - limit: 1-100 (default 20); `total` is the count before the limit
    Each row: key, title, status, area, priority, labels, assignees (usernames), `phase`
    (num, title, `started`: its planned window has begun, `track`), `in_current_cycle`,
    `assigned_to_me`, `blocks_count`, `depends_on` and url. Take one with take_ticket(key).
    For a ranked pick with reasons, use suggest_next_tickets."""
    async with SessionLocal() as db:
        actor = await _actor(db)
        view = await next_ticket_service.available(
            db, actor=actor, area=area, phase=phase, limit=limit
        )
        await db.commit()  # persist any lazy close (ADR 0014)
        body = available_tickets_response(view).model_dump(mode="json")
        body["tickets"] = [_decorate(r) for r in body["tickets"]]
        return body


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def suggest_next_tickets(limit: int = next_ticket_service.SUGGEST_DEFAULT) -> dict[str, Any]:
    """What should I take next: the tickets available to you (see available_tickets), ranked for
    you, each with a one-line `why` and its `reasons` (`code`, `points`, `text`).

    The ranking adds points for: already assigned to you; planned for this week; priority; a
    phase whose window has started (more if it is behind or overdue); how many open tickets it
    unblocks; your own history: the areas, spec and needs labels and phases of the tickets you
    took before (done, or started and still yours), with PRs you authored and comments as weaker
    signals; continuity (it is unblocked by a ticket you did, or shares a phase or spec label
    with your open work). Each suggestion's `matched` lists your past tickets it matched on, and
    each reason its own `matched`; quote them when you explain a pick ("you did UL-179 and
    UL-185 in spec:realtime; unblocked by UL-185 that you did"). `score` ranks tickets for
    you only; it says nothing about people.

    Also: `in_progress` (your IN_PROGRESS, BLOCKED and IN_REVIEW tickets), `wip` (your count
    against your soft limit), `advice` (one sentence: when you are at your WIP limit it says to
    finish those first; tell the user that before offering new work), `up_next` (blocked tickets
    that wait only on your own open work, with `after`), `available_total` and `history` (how
    many of your past tickets were used, your top areas and labels).

    - limit: how many suggestions, 1-20 (default 5)
    Present the suggestions with their `why`, ask which one the user wants, and take it with
    take_ticket(key) only after they chose."""
    async with SessionLocal() as db:
        actor = await _actor(db)
        view = await next_ticket_service.suggest(db, actor=actor, limit=limit)
        await db.commit()
        body = next_tickets_response(view).model_dump(mode="json")
        body["suggestions"] = [_decorate(r) for r in body["suggestions"]]
        for row in body["up_next"]:
            row["phase"]["title"] = untrusted(row["phase"]["title"])
            row["url"] = _url(row["id"])
        for row in body["in_progress"]:
            row["url"] = _url(row["id"])
        return body
