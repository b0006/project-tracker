"""`GET /wip` (FLOW-01, FLOW-02; D-02, D-03, D-05): the review queue against its limit and who
holds more work than their limit allows.

Soft limits: the route only reads, and no WIP rule ever refuses a write. Tickets are created
through `ticket_service`, so events and watchers are real.
"""

from __future__ import annotations

from src.core.config import settings
from src.core.db import SessionLocal
from src.services import ticket_service


async def _ticket(actor, title: str, *, status: str, assignees: tuple = ()) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority="MEDIUM",
            type="TASK",
            assignees=[u.id for u in assignees],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _wip(client, auth) -> dict:
    r = await client.get("/api/v1/wip", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _row(body: dict, user) -> dict:
    return next(p for p in body["people"] if p["user_id"] == user.id)


async def test_tracer_board_reads_the_review_queue_and_who_is_over(
    client, alice, member, member_auth, monkeypatch
):
    for i in range(2):
        await _ticket(alice, f"doing {i}", status="IN_PROGRESS", assignees=(alice,))
    for i in range(6):
        await _ticket(alice, f"review {i}", status="IN_REVIEW", assignees=(alice,))

    body = await _wip(client, member_auth)
    assert body["limits"] == {
        "person": 1,
        "blocked_extra": 1,
        "person_with_blocked": 2,
        "review": 5,
    }
    assert body["review"] == {"count": 6, "limit": 5, "full": True, "over": True}
    assert _row(body, alice) == {"user_id": alice.id, "count": 2, "limit": 1, "over": True}
    assert _row(body, member) == {"user_id": member.id, "count": 0, "limit": 1, "over": False}

    monkeypatch.setattr(settings, "WIP_REVIEW_LIMIT", 7)
    body = await _wip(client, member_auth)
    assert body["limits"]["review"] == 7
    assert body["review"] == {"count": 6, "limit": 7, "full": False, "over": False}
