"""WR-API-01: schema-level 422s keep the `{detail, code}` contract, and lead-only routes check the
role before they validate what only a lead may send.

- A FastAPI/Pydantic validation failure answers `{detail: str, code, errors}`; the code is
  `invalid_input` unless the failing field has a domain code (`ticket_ref` → `invalid_ticket_key`,
  `cycle` → `invalid_cycle_key`, `add`/`remove` → `invalid_plan`, `username` →
  `username_invalid`, `new_password` → `password_too_short`).
- Plan lists and cycle/ticket refs are not length-limited by the schema: `cycle_service` parses
  them after `require_lead`, so a member gets 403 first and REST answers the same codes as MCP.
- `POST /cycles/{cycle}/close` without a body is a preview (`confirm` defaults to false).
"""

from __future__ import annotations

from httpx import AsyncClient

from src.core import errors


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    body = r.json()
    assert body["code"] == code, r.text
    assert isinstance(body["detail"], str) and body["detail"], r.text


def test_invalid_input_is_a_documented_code():
    assert "invalid_input" in errors.__doc__
    assert errors.UnprocessableError.code == "invalid_input"


async def test_schema_422_has_detail_code_and_errors(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets", json={"title": "x", "area": "NOPE"}, headers=alice_auth
    )
    _assert_code(r, 422, "invalid_input")
    errs = r.json()["errors"]
    assert errs and errs[0]["loc"] == ["body", "area"]
    assert {"loc", "msg", "type"} <= set(errs[0])
    assert "area" in r.json()["detail"]


async def test_malformed_json_is_invalid_input(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        content=b"{not json",
        headers={**alice_auth, "Content-Type": "application/json"},
    )
    _assert_code(r, 422, "invalid_input")


async def test_null_patch_field_is_invalid_input(client: AsyncClient, alice_auth):
    t = (
        await client.post(
            "/api/v1/tickets", json={"title": "x", "area": "BACKEND"}, headers=alice_auth
        )
    ).json()
    for field in ("labels", "status"):
        r = await client.patch(
            f"/api/v1/tickets/{t['key']}", json={field: None}, headers=alice_auth
        )
        _assert_code(r, 422, "invalid_input")


async def test_field_codes_the_ui_relies_on(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users", json={"username": "u" * 65, "name": "Too Long"}, headers=lead_auth
    )
    _assert_code(r, 422, "username_invalid")
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "pw-12345678", "new_password": ""},
        headers=lead_auth,
    )
    _assert_code(r, 422, "password_too_short")


async def test_long_refs_reach_the_parsers(client: AsyncClient, alice_auth):
    long_ref = "9" * 40
    _assert_code(
        await client.get(f"/api/v1/tickets/{long_ref}", headers=alice_auth),
        422,
        "invalid_ticket_key",
    )
    _assert_code(
        await client.post(f"/api/v1/tickets/{long_ref}/take", headers=alice_auth),
        422,
        "invalid_ticket_key",
    )
    _assert_code(
        await client.get(f"/api/v1/tickets/{long_ref}/comments", headers=alice_auth),
        422,
        "invalid_ticket_key",
    )
    _assert_code(
        await client.get(f"/api/v1/cycles/{'2026-W46' * 3}", headers=alice_auth),
        422,
        "invalid_cycle_key",
    )
    _assert_code(
        await client.get("/api/v1/tickets", params={"cycle": "x" * 40}, headers=alice_auth),
        422,
        "invalid_cycle_key",
    )


async def test_member_gets_forbidden_before_plan_validation(client: AsyncClient, member_auth):
    plan = "/api/v1/cycles/current/plan"
    for body in (
        {"add": list(range(1, 202))},
        {"add": ["abc"]},
        {"remove": ["UL-" + "9" * 40]},
    ):
        _assert_code(await client.post(plan, json=body, headers=member_auth), 403, "forbidden")
    _assert_code(
        await client.post(f"/api/v1/cycles/{'x' * 40}/plan", json={}, headers=member_auth),
        403,
        "forbidden",
    )


async def test_lead_plan_codes_match_mcp(client: AsyncClient, lead_auth):
    plan = "/api/v1/cycles/current/plan"
    _assert_code(
        await client.post(plan, json={"add": list(range(1, 202))}, headers=lead_auth),
        422,
        "invalid_plan",
    )
    _assert_code(
        await client.post(plan, json={"remove": ["UL-" + "9" * 40]}, headers=lead_auth),
        422,
        "invalid_ticket_key",
    )
    _assert_code(
        await client.post(f"/api/v1/cycles/{'x' * 40}/plan", json={}, headers=lead_auth),
        422,
        "invalid_cycle_key",
    )
    _assert_code(
        await client.post(plan, json={"add": "UL-1"}, headers=lead_auth), 422, "invalid_plan"
    )


async def test_close_without_a_body_previews(client: AsyncClient, lead_auth):
    r = await client.post("/api/v1/cycles/current/close", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["applied"] is False
    assert r.json()["cycle"]["status"] == "active"


async def test_member_close_without_a_body_is_forbidden(client: AsyncClient, member_auth):
    r = await client.post("/api/v1/cycles/current/close", headers=member_auth)
    _assert_code(r, 403, "forbidden")


def test_openapi_documents_the_422_shape():
    from src.export_openapi import build_schema

    schema = build_schema()
    err = schema["components"]["schemas"]["HTTPValidationError"]
    assert set(err["required"]) == {"detail", "code"}
    assert err["properties"]["detail"]["type"] == "string"
    close = schema["paths"]["/cycles/{cycle}/close"]["post"]
    assert not close.get("requestBody", {}).get("required", False)
