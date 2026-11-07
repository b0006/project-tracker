"""`?cycle=current|next|none|<key>` on lists, the board and the MCP list tools (CYC-07; D-23).

The filter never changes an unfiltered list (bookmarks keep working) and never reorders one.
Time is pinned in every test (ADR 0013); REST tests log in inside the travel block.
"""

from __future__ import annotations

import re

import pytest

from src import mcp_server as m
from src.core.db import SessionLocal
from src.services import cycle_service

from .test_cycles import THURSDAY_W45, THURSDAY_W46, _seed, _travel
from .test_cycles_plan import _make


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _world(lead, alice) -> dict[str, int]:
    """W45 (closed by the time we look): a DONE ticket stays, a TODO one is carried to W46.
    W46 (current): one more ticket. W47 (next): one planned ticket. One ticket in no cycle."""
    past_done, carried = await _seed(
        lead, [("Past done", "DONE", []), ("Carried", "TODO", [alice.id])], THURSDAY_W45
    )
    (this_week,) = await _seed(lead, [("This week", "TODO", [])], THURSDAY_W46)
    loose, nxt = await _make(lead, [("Loose", "BACKLOG"), ("Next", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        async with SessionLocal() as db:
            await cycle_service.plan_cycle(
                db, actor=lead, cycle_ref="next", add=[nxt], remove=[], apply=True
            )
            await db.commit()
    return {
        "past_done": past_done,
        "carried": carried,
        "this_week": this_week,
        "loose": loose,
        "next": nxt,
    }


def _ids(body: dict) -> list[int]:
    return [t["id"] for t in body["items"]]


async def test_rest_cycle_filter(client, login, lead, alice):
    w = await _world(lead, alice)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)

        async def get(query: str = "") -> dict:
            r = await client.get(f"/api/v1/tickets{query}", headers=auth)
            assert r.status_code == 200, r.text
            return r.json()

        everything = await get()
        blank = await get("?cycle=")
        current = await get("?cycle=current")
        upper = await get("?cycle=CURRENT")
        nxt = await get("?cycle=next")
        past = await get("?cycle=2026-W45")
        none = await get("?cycle=none")
        never = await get("?cycle=2026-W40")
        combined = await get("?cycle=current&assignee=me&status=TODO&view=active")
        by_id = await get("?cycle=current&order=id")

    assert everything["total"] == 5
    assert blank == everything  # no (or a blank) cycle param changes nothing
    order = _ids(everything)
    current_ids = {w["carried"], w["this_week"]}
    assert _ids(current) == [i for i in order if i in current_ids]  # same order as unfiltered
    assert current["total"] == 2
    assert upper == current
    assert _ids(nxt) == [w["next"]]
    assert _ids(past) == [w["past_done"]]
    assert set(_ids(none)) == {w["loose"], w["past_done"]}  # a closed cycle counts as none
    assert never == {"items": [], "total": 0, "limit": 50, "offset": 0}
    assert _ids(combined) == [w["carried"]]
    assert _ids(by_id) == sorted(current_ids)


@pytest.mark.parametrize("value", ["sprint", "2026-W54", "abc", "2026-46"])
async def test_rest_bad_cycle_value_is_422(client, login, alice, value):
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.get(f"/api/v1/tickets?cycle={value}", headers=auth)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_cycle_key")


async def test_mcp_list_and_board_take_the_cycle_argument(as_user, lead, alice):
    w = await _world(lead, alice)
    as_user(alice)
    with _travel(THURSDAY_W46):
        everything = await m.list_tickets()
        current = await m.list_tickets(cycle="current")
        none = await m.list_tickets(cycle="none")
        past = await m.list_tickets(cycle="2026-W45", view="archive")
        board_next = await m.board(cycle="next")
        board_all = await m.board()
        board_now = await m.board(cycle="current", assignee="me")
        with pytest.raises(m.ToolError, match=re.escape("(code: invalid_cycle_key)")):
            await m.list_tickets(cycle="sprint")
        with pytest.raises(m.ToolError, match=re.escape("(code: invalid_cycle_key)")):
            await m.board(cycle="2026-W54")
    assert everything["total"] == 5
    order = [t["id"] for t in everything["items"]]
    current_ids = {w["carried"], w["this_week"]}
    assert [t["id"] for t in current["items"]] == [i for i in order if i in current_ids]
    assert current["total"] == 2
    assert {t["id"] for t in none["items"]} == {w["loose"], w["past_done"]}
    assert [t["id"] for t in past["items"]] == [w["past_done"]]
    assert board_next["counts"] == {"TODO": 1, "IN_PROGRESS": 0, "IN_REVIEW": 0, "BLOCKED": 0}
    assert board_next["columns"]["TODO"][0]["key"] == f"UL-{w['next']}"
    assert board_all["counts"]["TODO"] == 3
    assert [t["id"] for t in board_now["columns"]["TODO"]] == [w["carried"]]
