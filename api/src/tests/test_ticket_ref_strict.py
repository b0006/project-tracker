"""WR-API-05: a ticket ref is a string or an integer, never a JSON boolean or float.

`parse_ticket_ref` rejects `True` (an int subclass: it would be ticket 1) and floats, but Pydantic's
lax `str | int` coerced `true` to 1 and `3.0` to 3 before the parser saw them: in the REST plan
body and in every MCP tool argument named `ticket`. The raw value now reaches the parser, so both
surfaces answer `invalid_ticket_key`, and the JSON schema still says string or integer.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from mcp.server.mcpserver.exceptions import ToolError

from src import mcp_server as m

from .conftest import _mk_user

BAD_REFS = [True, False, 3.0, 1.5, None, [1], {"id": 1}]


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id if user else None)

    return _set


async def _tickets(client: AsyncClient, auth: dict, n: int = 3) -> None:
    for i in range(n):
        r = await client.post(
            "/api/v1/tickets", json={"title": f"T{i}", "area": "BACKEND"}, headers=auth
        )
        assert r.status_code == 201, r.text


# ── REST ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("bad", BAD_REFS)
@pytest.mark.parametrize("field", ["add", "remove"])
async def test_rest_plan_rejects_non_string_non_int_refs(
    client: AsyncClient, lead_auth, bad, field
):
    await _tickets(client, lead_auth)
    r = await client.post(
        "/api/v1/cycles/current/plan", json={field: ["UL-2", bad]}, headers=lead_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_ticket_key", r.text


async def test_rest_plan_still_takes_keys_and_ints(client: AsyncClient, lead_auth):
    await _tickets(client, lead_auth)
    r = await client.post(
        "/api/v1/cycles/current/plan", json={"add": ["UL-1", 2, "#3"]}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert [i["key"] for i in r.json()["items"]] == ["UL-1", "UL-2", "UL-3"]


async def test_rest_member_still_gets_forbidden_first(client: AsyncClient, member_auth):
    r = await client.post(
        "/api/v1/cycles/current/plan", json={"add": [True, 3.0]}, headers=member_auth
    )
    assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text


def test_rest_plan_schema_still_says_string_or_integer():
    from src.export_openapi import build_schema

    plan = build_schema()["components"]["schemas"]["PlanRequest"]["properties"]
    for field in ("add", "remove"):
        items = plan[field]["items"]
        assert {s["type"] for s in items["anyOf"]} == {"string", "integer"}, items


# ── MCP: through the SDK (where the coercion happened) and the tool functions ─


TICKET_TOOLS = {
    "get_ticket": {},
    "update_ticket": {"title": "x"},
    "add_comment": {"body_md": "x"},
    "ticket_history": {},
    "take_ticket": {},
}


@pytest.mark.parametrize("bad", [True, 3.0])
@pytest.mark.parametrize("tool", sorted(TICKET_TOOLS))
async def test_mcp_ticket_argument_rejects_bool_and_float(as_user, tool, bad):
    alice = await _mk_user("alice", "Alice")
    as_user(alice)
    for title in ("one", "two", "three"):
        await m.create_ticket(title=title, area="QA")

    with pytest.raises(Exception, match=r"code: invalid_ticket_key"):
        await m.mcp.call_tool(tool, {"ticket": bad, **TICKET_TOOLS[tool]})
    with pytest.raises(ToolError, match=r"code: invalid_ticket_key"):
        await getattr(m, tool)(bad, **TICKET_TOOLS[tool])


@pytest.mark.parametrize("bad", [True, 3.0])
async def test_mcp_plan_cycle_rejects_bool_and_float(as_user, bad):
    lead = await _mk_user("lead", "Lead", role="lead")
    as_user(lead)
    for title in ("one", "two", "three"):
        await m.create_ticket(title=title, area="QA")

    with pytest.raises(Exception, match=r"code: invalid_ticket_key"):
        await m.mcp.call_tool("plan_cycle", {"cycle": "current", "add": ["UL-2", bad]})
    with pytest.raises(ToolError, match=r"code: invalid_ticket_key"):
        await m.plan_cycle("current", remove=[bad])


async def test_mcp_still_takes_keys_and_ints(as_user):
    alice = await _mk_user("alice", "Alice")
    as_user(alice)
    await m.create_ticket(title="one", area="QA")
    for ref in ("UL-1", 1, "#1", "1"):
        await m.mcp.call_tool("get_ticket", {"ticket": ref})
        assert (await m.get_ticket(ref))["key"] == "UL-1"
