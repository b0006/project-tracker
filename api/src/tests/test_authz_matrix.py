"""D-09 authorization matrix: every lead-only operation refuses a member the same way on REST
(403 `forbidden`) and MCP (ToolError `(code: forbidden)`), plus the last-lead guard (D-03) on
REST, MCP and the CLI recovery command (D-04), and the no-session-bump rule for roles (D-16).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from httpx import AsyncClient

from src import mcp_server as m
from src.core.config import settings
from src.core.db import SessionLocal
from src.models import User

from .test_cli import _cli, _row, _run

MISSING_ID = 999_999

# (method, path template, JSON body). `{other}` is a member who is not the caller.
LEAD_ONLY_REST: list[tuple[str, str, dict | None]] = [
    ("POST", "/api/v1/users", {"username": "newcomer", "name": "Newcomer"}),
    ("POST", "/api/v1/users/{other}/reset-password", None),
    # The lead's one-time sign-in link (05.1 D-11): a credential for another account.
    ("POST", "/api/v1/users/{other}/login-link", None),
    ("DELETE", "/api/v1/users/{other}", None),
    ("POST", "/api/v1/users/{other}/reactivate", None),
    ("PATCH", "/api/v1/users/{other}/role", {"role": "lead"}),
    ("PATCH", "/api/v1/users/{other}", {"name": "x"}),
    # A preview: the lead case must be valid (< 400) and write nothing.
    ("POST", "/api/v1/cycles/current/close", {"confirm": False}),
    ("POST", "/api/v1/cycles/current/plan", {"add": [], "remove": [], "apply": False}),
    # The team report (D-11): reading it and creating the stragglers' drafts are lead-only.
    ("GET", "/api/v1/reports/team", None),
    ("POST", "/api/v1/reports/team/drafts", {"cycle": "current"}),
    # Resync (D-22): no token in tests, so the lead case recomputes stored data only; `{}` is
    # every open linked ticket (none here), since a named UL-1 would be 404 on an empty DB.
    ("POST", "/api/v1/github/resync", {}),
    # The GitHub page (D-07): automation status, read only.
    ("GET", "/api/v1/github/status", None),
    ("GET", "/api/v1/system/jobs", None),
    ("GET", "/api/v1/github/deliveries", None),
    # Unmapped GitHub accounts (D-21): the list here; map and dismiss in LEAD_ONLY_REST_BY_ID.
    ("GET", "/api/v1/github/unmapped", None),
    # Team docs (D-05, D-07): creating a page is lead-only.
    (
        "POST",
        "/api/v1/docs/pages",
        {"path": "product/authz-check", "title": "Authz check", "body_md": "x"},
    ),
    # The Telegram team chat (Phase 6 D-19, D-24): reading and clearing the binding.
    ("GET", "/api/v1/telegram/team-chat", None),
    ("DELETE", "/api/v1/telegram/team-chat", None),
    # The roadmap (D-08, D-21): adding a phase is lead-only.
    ("POST", "/api/v1/phases", {"num": "1", "title": "Тема — a, b", "area": "BACKEND"}),
    # The roadmap import (D-15): the lead case previews an empty roadmap and writes nothing.
    ("POST", "/api/v1/roadmap/import", {"document": {"phases": [], "backlog": []}, "apply": False}),
    # The lead's runtime WIP limits (5.4 D-18): the lead case is a no-op PATCH (nothing written).
    ("PATCH", "/api/v1/team/settings", {"revision": 1}),
    # The meeting calendar (Phase 7, D-08): creating a meeting is lead-only. The lead case
    # creates a weekly team meeting.
    (
        "POST",
        "/api/v1/meetings",
        {
            "title": "Weekly sync",
            "kind": "sync",
            "tz": "Europe/Berlin",
            "start_local": "2026-10-15T20:00",
            "duration_min": 60,
            "recurrence": "weekly",
            "audience": "team",
        },
    ),
    # The ТЗ import (D-11, D-16): the lead case is a valid one-item preview and writes nothing.
    (
        "POST",
        "/api/v1/tz/import",
        {
            "document": {"tz_requirements": [{"id": "TZ-ZZ-01", "section": "ZZ", "text": "x"}]},
            "apply": False,
        },
    ),
]

# Lead-only writes on a row id, called with MISSING_ID so nothing can be written: a member gets
# 403 `forbidden` before any lookup (authorization before existence), a lead the 404 `code`.
LEAD_ONLY_REST_BY_ID: list[tuple[str, str, dict | None, str]] = [
    ("POST", "/api/v1/github/unmapped/{id}/map", {"user_id": 1}, "unmapped_account_not_found"),
    ("POST", "/api/v1/github/unmapped/{id}/dismiss", None, "unmapped_account_not_found"),
    # Team docs (D-05, D-07, D-19): save, archive and unarchive a page by id.
    (
        "PUT",
        "/api/v1/docs/pages/{id}",
        {
            "title": "x",
            "body_md": "y",
            "status": None,
            "superseded_by": None,
            "spec_labels": [],
            "visibility": "team",
            "change_note": None,
            "revision": 1,
        },
        "not_found",
    ),
    ("POST", "/api/v1/docs/pages/{id}/archive", None, "not_found"),
    ("POST", "/api/v1/docs/pages/{id}/unarchive", None, "not_found"),
    # The roadmap (D-08, D-21): edit and delete a phase by number. The path carries a literal,
    # well-formed missing number, because MISSING_ID (999999) is not a valid phase number.
    ("PATCH", "/api/v1/phases/9.9", {"title": "X — y", "revision": 1}, "not_found"),
    ("DELETE", "/api/v1/phases/9.9", None, "not_found"),
    # ТЗ coverage (Phase 5.3, D-05): a lead sets an item's status. A literal, well-formed missing
    # code, like the phase rows above.
    ("PATCH", "/api/v1/tz/items/TZ-ZZ-99", {"status": "DONE"}, "not_found"),
    # The meeting calendar (Phase 7, D-08, D-32): edit, cancel, skip or move, and restore a
    # missing meeting. A member is refused before the meeting is looked up.
    ("PATCH", "/api/v1/meetings/999999", {"revision": 1, "title": "x"}, "not_found"),
    ("POST", "/api/v1/meetings/999999/cancel", {}, "not_found"),
    (
        "PUT",
        "/api/v1/meetings/999999/occurrences/2030-01-02/exception",
        {"action": "skip"},
        "not_found",
    ),
    ("DELETE", "/api/v1/meetings/999999/occurrences/2030-01-02/exception", None, "not_found"),
    # Create notes (07-09, D-19): the member is refused before the meeting is looked up.
    ("POST", "/api/v1/meetings/999999/occurrences/2030-01-02/notes", {}, "not_found"),
]

# Lead-only meeting writes with a body only the service refuses (R1 WR-04): an unknown key, a
# wrong type, an over-long string, a body that is not an object. The schema lets every one
# through, so a member gets 403 `forbidden` and only a lead hears what is wrong (422, or 404 for
# the missing meeting when the field rules run after the lookup). Only an absent body or
# malformed JSON is the framework's 422 first, as for `PATCH /team/settings`.
MEETING = "/api/v1/meetings"
EXCEPTION = "/api/v1/meetings/999999/occurrences/2030-01-02/exception"
LEAD_ONLY_JUNK_BODIES: list[tuple[str, str, object]] = [
    ("POST", MEETING, {"bogus": 1}),
    ("POST", MEETING, {"duration_min": "abc"}),
    ("POST", MEETING, {"duration_min": 60.0, "title": "x" * 5000}),
    ("POST", MEETING, {"attendee_ids": "123", "audience": "selected"}),
    ("POST", MEETING, [1, 2]),
    ("POST", MEETING, "x"),
    ("PATCH", f"{MEETING}/999999", {"revision": 1, "bogus": 1}),
    ("PATCH", f"{MEETING}/999999", {"revision": True}),
    ("PATCH", f"{MEETING}/999999", {"revision": 1, "agenda_md": 5}),
    ("PUT", EXCEPTION, {"action": "skip", "x": 1}),
    ("PUT", EXCEPTION, {"action": 5, "duration_min": 1.5}),
    ("PUT", EXCEPTION, [{"action": "skip"}]),
]


@pytest.mark.parametrize("case", LEAD_ONLY_JUNK_BODIES, ids=lambda c: f"{c[0]} {c[1]} {c[2]!r:.30}")
async def test_a_member_is_forbidden_whatever_the_meeting_body(
    client: AsyncClient, member_auth, lead_auth, case
):
    method, path, body = case
    r = await client.request(method, path, json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    r = await client.request(method, path, json=body, headers=lead_auth)
    assert r.status_code in (404, 422), r.text


# Lead-only routes that need server configuration the test env does not have: a member gets 403
# `forbidden`, a lead the listed configuration `code`, which proves authorization runs first.
LEAD_ONLY_REST_UNCONFIGURED: list[tuple[str, str, dict | None, str]] = [
    # Telegram is off in the tests (no bot token): the team-chat token is 503 for a lead.
    ("POST", "/api/v1/telegram/team-chat/token", None, "telegram_unavailable"),
    # Posting the team report (D-20, T-06-30): 403 for a member before the Telegram check.
    ("POST", "/api/v1/reports/team/telegram", {"cycle": "current"}, "telegram_unavailable"),
]

# (tool name, arguments). `{other}` is replaced by the other member's username.
LEAD_ONLY_MCP: list[tuple[str, dict]] = [
    ("set_user_role", {"username": "{other}", "role": "lead"}),
    ("set_user_active", {"username": "{other}", "active": False}),
    # A preview: the lead case must succeed and write nothing.
    ("close_cycle", {"cycle": "current", "confirm": False}),
    ("plan_cycle", {"cycle": "current", "add": [], "remove": [], "apply": False}),
    ("team_report", {"cycle": "current"}),
    # A preview of a new team page (D-11): the lead case succeeds and writes nothing.
    ("save_doc", {"path": "product/authz-mcp", "title": "X", "body_md": "y", "confirm": False}),
]

# Lead-only tools that need server configuration the test env does not have (no bot token): a
# member gets `forbidden`, a lead the listed configuration code, the same codes as REST (D-25).
LEAD_ONLY_MCP_UNCONFIGURED: list[tuple[str, dict, str]] = [
    # Posting the team report (D-22, T-06-35): forbidden for a member before the Telegram check.
    ("post_team_report", {"cycle": "current", "confirm": False}, "telegram_unavailable"),
]

# The cases that look a user up, for the missing-user precedence tests.
LEAD_ONLY_MCP_USERS = [c for c in LEAD_ONLY_MCP if "{other}" in c[1].values()]


def _rest_id(case: tuple[str, str, dict | None]) -> str:
    return f"{case[0]} {case[1]}"


def _fill(args: dict, other: str) -> dict:
    return {k: (v.replace("{other}", other) if isinstance(v, str) else v) for k, v in args.items()}


@pytest.fixture
async def other(mk_user) -> User:
    return await mk_user("other", "Other")


@pytest.fixture
def as_user(monkeypatch):
    """Act as the given user for MCP tool calls."""

    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _role_of(user_id: int) -> str:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        assert u is not None
        return u.role


# ── REST ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("case", LEAD_ONLY_REST, ids=_rest_id)
async def test_member_is_forbidden_on_rest(client: AsyncClient, member_auth, other, case):
    method, path, body = case
    r = await client.request(method, path.format(other=other.id), json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize("case", LEAD_ONLY_REST, ids=_rest_id)
async def test_lead_is_allowed_on_rest(client: AsyncClient, lead_auth, other, case):
    method, path, body = case
    r = await client.request(method, path.format(other=other.id), json=body, headers=lead_auth)
    assert r.status_code != 403, r.text
    assert r.status_code < 400, r.text


@pytest.mark.parametrize("case", [c for c in LEAD_ONLY_REST if "{other}" in c[1]], ids=_rest_id)
async def test_missing_user_is_404_for_a_lead_and_403_for_a_member(
    client: AsyncClient, lead_auth, member_auth, case
):
    method, path, body = case
    url = path.format(other=MISSING_ID)
    r = await client.request(method, url, json=body, headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await client.request(method, url, json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize("case", LEAD_ONLY_REST_BY_ID, ids=lambda c: f"{c[0]} {c[1]}")
async def test_missing_row_is_404_for_a_lead_and_403_for_a_member(
    client: AsyncClient, lead_auth, member_auth, case
):
    method, path, body, code = case
    url = path.format(id=MISSING_ID)
    r = await client.request(method, url, json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    r = await client.request(method, url, json=body, headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == code


@pytest.mark.parametrize("case", LEAD_ONLY_REST_UNCONFIGURED, ids=lambda c: f"{c[0]} {c[1]}")
async def test_member_is_forbidden_on_an_unconfigured_lead_route(
    client: AsyncClient, member_auth, monkeypatch, case
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    method, path, body, _code = case
    r = await client.request(method, path, json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize("case", LEAD_ONLY_REST_UNCONFIGURED, ids=lambda c: f"{c[0]} {c[1]}")
async def test_lead_gets_the_configuration_code_on_an_unconfigured_lead_route(
    client: AsyncClient, lead_auth, monkeypatch, case
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    method, path, body, code = case
    r = await client.request(method, path, json=body, headers=lead_auth)
    assert r.status_code != 403, r.text
    assert r.json()["code"] == code


async def test_member_may_edit_only_their_own_profile(client: AsyncClient, member, member_auth):
    r = await client.patch(f"/api/v1/users/{member.id}", json={"name": "Me"}, headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Me"


async def test_invalid_role_is_forbidden_for_a_member_and_400_for_a_lead(
    client: AsyncClient, lead_auth, member_auth, other
):
    url = f"/api/v1/users/{other.id}/role"
    r = await client.patch(url, json={"role": "admin"}, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    r = await client.patch(url, json={"role": "admin"}, headers=lead_auth)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "role_invalid"


async def test_lead_promotes_and_demotes(client: AsyncClient, lead_auth, other):
    url = f"/api/v1/users/{other.id}/role"
    r = await client.patch(url, json={"role": "lead"}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "lead"
    r = await client.patch(url, json={"role": "member"}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "member"
    assert await _role_of(other.id) == "member"


async def test_last_lead_cannot_demote_themselves_on_rest(client: AsyncClient, lead, lead_auth):
    r = await client.patch(
        f"/api/v1/users/{lead.id}/role", json={"role": "member"}, headers=lead_auth
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "last_lead"
    assert await _role_of(lead.id) == "lead"


async def test_lead_may_demote_themselves_while_another_lead_exists(
    client: AsyncClient, lead, lead_auth, mk_user
):
    await mk_user("lead2", "Lead Two", role="lead")
    r = await client.patch(
        f"/api/v1/users/{lead.id}/role", json={"role": "member"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "member"


async def test_role_change_keeps_the_session_and_applies_on_the_next_request(
    client: AsyncClient, lead_auth, member, member_auth, other
):
    # Before: the member is refused.
    r = await client.post(f"/api/v1/users/{other.id}/reactivate", headers=member_auth)
    assert r.status_code == 403
    r = await client.patch(
        f"/api/v1/users/{member.id}/role", json={"role": "lead"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    # The same JWT still works (no token_version bump) and now carries lead rights.
    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "lead"
    r = await client.post(f"/api/v1/users/{other.id}/reactivate", headers=member_auth)
    assert r.status_code == 200, r.text


# ── MCP ──────────────────────────────────────────────────────────────────────


def _mcp_id(case: tuple[str, dict]) -> str:
    return case[0]


@pytest.mark.parametrize("case", LEAD_ONLY_MCP, ids=_mcp_id)
async def test_member_is_forbidden_on_mcp(as_user, member, other, case):
    tool, args = case
    as_user(member)
    with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
        await m.mcp.call_tool(tool, _fill(args, other.username))


@pytest.mark.parametrize("case", LEAD_ONLY_MCP_USERS, ids=_mcp_id)
async def test_member_is_forbidden_on_mcp_for_a_missing_user(as_user, member, case):
    tool, args = case
    as_user(member)
    with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
        await m.mcp.call_tool(tool, _fill(args, "nobody-here"))


@pytest.mark.parametrize("case", LEAD_ONLY_MCP_USERS, ids=_mcp_id)
async def test_lead_gets_not_found_on_mcp_for_a_missing_user(as_user, lead, case):
    tool, args = case
    as_user(lead)
    with pytest.raises(Exception, match=re.escape("(code: not_found)")):
        await m.mcp.call_tool(tool, _fill(args, "nobody-here"))


@pytest.mark.parametrize("case", LEAD_ONLY_MCP, ids=_mcp_id)
async def test_lead_is_allowed_on_mcp(as_user, lead, other, case):
    tool, args = case
    as_user(lead)
    await m.mcp.call_tool(tool, _fill(args, other.username))


@pytest.mark.parametrize("case", LEAD_ONLY_MCP_UNCONFIGURED, ids=_mcp_id)
async def test_member_is_forbidden_on_an_unconfigured_lead_tool(as_user, member, monkeypatch, case):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    tool, args, _code = case
    as_user(member)
    with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
        await m.mcp.call_tool(tool, args)


@pytest.mark.parametrize("case", LEAD_ONLY_MCP_UNCONFIGURED, ids=_mcp_id)
async def test_lead_gets_the_configuration_code_on_an_unconfigured_lead_tool(
    as_user, lead, monkeypatch, case
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    tool, args, code = case
    as_user(lead)
    with pytest.raises(Exception, match=re.escape(f"(code: {code})")):
        await m.mcp.call_tool(tool, args)


async def test_mcp_set_user_role_returns_the_user_with_the_new_role(as_user, lead, other):
    as_user(lead)
    out = await m.set_user_role(username="OTHER", role="lead")
    assert out == {"id": other.id, "username": "other", "name": "Other", "role": "lead"}
    assert await _role_of(other.id) == "lead"


async def test_mcp_invalid_role_is_forbidden_for_a_member_and_role_invalid_for_a_lead(
    as_user, lead, member, other
):
    as_user(member)
    with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
        await m.set_user_role(username=other.username, role="admin")
    as_user(lead)
    with pytest.raises(m.ToolError, match=re.escape("(code: role_invalid)")):
        await m.set_user_role(username=other.username, role="admin")


async def test_last_lead_cannot_demote_themselves_on_mcp(as_user, lead):
    as_user(lead)
    with pytest.raises(m.ToolError, match=re.escape("(code: last_lead)")):
        await m.set_user_role(username=lead.username, role="member")
    assert await _role_of(lead.id) == "lead"


async def test_mcp_set_user_active_deactivates_and_reactivates(as_user, lead, other):
    as_user(lead)
    out = await m.set_user_active(username="other", active=False)
    assert out == {"id": other.id, "username": "other", "name": "Other", "active": False}
    out = await m.set_user_active(username="other", active=True)
    assert out["active"] is True


async def test_mcp_set_user_active_refuses_self(as_user, lead, mk_user):
    await mk_user("lead2", "Lead Two", role="lead")
    as_user(lead)
    with pytest.raises(m.ToolError, match=re.escape("(code: cannot_deactivate_self)")):
        await m.set_user_active(username=lead.username, active=False)


# ── CLI ──────────────────────────────────────────────────────────────────────


@pytest.fixture
def cli_db(tmp_path: Path) -> Path:
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def test_cli_refuses_to_demote_the_last_lead(cli_db: Path):
    assert _cli(cli_db, "create-user", "-u", "boss", "-n", "Boss", "-r", "lead").returncode == 0
    r = _cli(cli_db, "set-role", "--username", "boss", "--role", "member")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: last_lead)" in r.stderr
    assert _row(cli_db, "boss")[2] == "lead"


def test_cli_set_role_lead_promotes_a_member(cli_db: Path):
    assert _cli(cli_db, "create-user", "-u", "Dev", "-n", "Dev").returncode == 0
    before = _row(cli_db, "dev")
    r = _cli(cli_db, "set-role", "--username", "DEV", "--role", "lead")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == f"#{before[0]} Dev is now lead"
    after = _row(cli_db, "dev")
    assert after[2] == "lead"
    assert after[4] == before[4]  # token_version untouched (D-16)


def test_cli_set_role_unknown_user_fails(cli_db: Path):
    r = _cli(cli_db, "set-role", "--username", "ghost", "--role", "lead")
    assert r.returncode == 1
    assert "(code: not_found)" in r.stderr


async def test_member_gets_403_on_team_settings_even_with_a_bad_body(
    client: AsyncClient, member_auth
):
    """`require_lead` runs before any check of the body (5.4 D-18): no revision and a bool where
    an int goes is still `forbidden`, never a 422."""
    r = await client.patch(
        "/api/v1/team/settings", json={"wip": {"person_limit": True}}, headers=member_auth
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    # Not even a JSON object (5.4 review IN-01): still forbidden, never a 422.
    for raw in ("[1]", '"x"', "5", "null", "true"):
        r = await client.patch(
            "/api/v1/team/settings",
            content=raw,
            headers={**member_auth, "Content-Type": "application/json"},
        )
        assert r.status_code == 403, (raw, r.text)
        assert r.json()["code"] == "forbidden"
