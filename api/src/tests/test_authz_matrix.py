"""D-09 authorization matrix: every lead-only operation refuses a member the same way on REST
(403 `forbidden`) and MCP (ToolError `(code: forbidden)`), plus the last-lead guard (D-03) on
REST, MCP and the CLI recovery command (D-04), and the no-session-bump rule for roles (D-16).
Phase 8: a sub-lead is refused every lead-only operation too, the sub-lead flag itself included
(D-06a), and the assignment rule holds the same on REST create, patch, bulk and MCP create_ticket /
update_ticket for a member, a sub-lead, a lead and SYSTEM (D-01, D-05, D-08).
Phase 9: the dependency rule (D-01) holds the same way on REST create, patch, bulk, the single-link
PUT / DELETE and MCP create_ticket / update_ticket: only a lead, a sub-lead or SYSTEM changes what a
ticket needs, and a request that leaves the set as it is is never refused.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.models import ActivityEvent, Ticket, TicketLink, User
from src.services import ticket_service
from src.services.authz import SYSTEM

from .test_cli import _cli, _row, _run
from .test_cycles import THURSDAY_W46, _seed, _travel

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
    # The sub-lead flag (Phase 8, D-06): only a lead makes or unmakes a sub-lead.
    ("PATCH", "/api/v1/users/{other}", {"can_assign": True}),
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
    # The DB schema page's Resync (Phase 11, D-16): the lead case only asks the worker (202; the
    # module fixture `_db_schema_page_on` turns the page on, and no worker runs here).
    ("POST", "/api/v1/github/schema/resync", None),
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


@pytest.fixture(autouse=True)
def _db_schema_page_on(monkeypatch):
    """The DB schema page on, at its default repository, so the lead's Resync is a 202 rather
    than 409 `db_schema_off`. No GitHub call follows: the worker never runs in this module."""
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", Settings.model_fields["DB_SCHEMA_REPO"].default)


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


# ── Sub-leads (Phase 8, D-06a): nothing lead-only beyond assignment ──────────


@pytest.mark.parametrize("case", LEAD_ONLY_REST, ids=_rest_id)
async def test_sub_lead_is_forbidden_on_rest(client: AsyncClient, sub_lead_auth, other, case):
    method, path, body = case
    r = await client.request(method, path.format(other=other.id), json=body, headers=sub_lead_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize("case", LEAD_ONLY_REST_BY_ID, ids=lambda c: f"{c[0]} {c[1]}")
async def test_sub_lead_is_forbidden_on_rest_by_id(client: AsyncClient, sub_lead_auth, case):
    method, path, body, _code = case
    r = await client.request(method, path.format(id=MISSING_ID), json=body, headers=sub_lead_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize("case", LEAD_ONLY_MCP, ids=_mcp_id)
async def test_sub_lead_is_forbidden_on_mcp(as_user, sub_lead, other, case):
    tool, args = case
    as_user(sub_lead)
    with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
        await m.mcp.call_tool(tool, _fill(args, other.username))


@pytest.mark.parametrize(("actor_name", "flag"), [("member", True), ("sub_lead", False)])
async def test_nobody_but_a_lead_sets_their_own_sub_lead_flag(
    client: AsyncClient, actors, actor_name, flag
):
    """D-06/D-06a on the caller's own row, the real escalation path (IN-08): `PATCH
    /users/{other}` above is refused for anyone not editing themselves, so only this case fails
    if `can_assign` ever leaves `LEAD_ONLY_KEYS`. A member cannot grant it, a sub-lead cannot drop
    it."""
    actor, auth = actors[actor_name]
    r = await client.patch(f"/api/v1/users/{actor.id}", json={"can_assign": flag}, headers=auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    async with SessionLocal() as db:
        u = await db.get(User, actor.id)
        assert u is not None
        assert u.can_assign is (not flag)


async def test_sub_lead_cannot_change_their_own_role(
    client: AsyncClient, as_user, sub_lead, sub_lead_auth
):
    r = await client.patch(
        f"/api/v1/users/{sub_lead.id}/role", json={"role": "lead"}, headers=sub_lead_auth
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    as_user(sub_lead)
    with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
        await m.set_user_role(username=sub_lead.username, role="lead")
    assert await _role_of(sub_lead.id) == "member"


# ── Assignment rule (Phase 8, D-01, D-08) ────────────────────────────────────
#
# Each case: a surface, an acting user and a shape. The lead files the starting ticket with the
# assignees the shape needs ("A" = the actor, "O" = another member), then the actor sends the
# shape. A plain member is refused exactly when someone else's assignment changes; a sub-lead
# and a lead are allowed every shape. REST bodies carry ids, MCP arguments usernames ("me").

ACTORS = ("member", "sub_lead", "lead")
UPDATE_SURFACES = ("rest_patch", "rest_bulk", "mcp_update")
CREATE_SURFACES = ("rest_create", "mcp_create")

# shape: (starting assignees, sent assignees or None for a non-assignee edit, member refused?)
UPDATE_SHAPES: dict[str, tuple[list[str], list[str] | None, bool]] = {
    "assign_other": ([], ["O"], True),
    "unassign_other": (["O"], [], True),
    "self_assign_with_other_present": (["O"], ["O", "A"], False),
    "self_unassign_with_other_present": (["A", "O"], ["O"], False),
    "equal_set_reordered": (["A", "O"], ["O", "A"], False),
    "non_assignee_edit": (["O"], None, False),
}
# create shapes: (sent assignees, member refused?)
CREATE_SHAPES: dict[str, tuple[list[str], bool]] = {
    "assign_other": (["O"], True),
    "self_assign": (["A"], False),
    "none": ([], False),
}

ASSIGNMENT_CASES = [
    (surface, actor, shape)
    for surface in UPDATE_SURFACES
    for actor in ACTORS
    for shape in UPDATE_SHAPES
] + [
    (surface, actor, shape)
    for surface in CREATE_SURFACES
    for actor in ACTORS
    for shape in CREATE_SHAPES
]


@pytest.fixture
async def actors(member, member_auth, sub_lead, sub_lead_auth, lead, lead_auth) -> dict:
    return {
        "member": (member, member_auth),
        "sub_lead": (sub_lead, sub_lead_auth),
        "lead": (lead, lead_auth),
    }


def _ids(marks: list[str], actor: User, other: User) -> list[int]:
    return [actor.id if x == "A" else other.id for x in marks]


def _names(marks: list[str], other: User) -> list[str]:
    return ["me" if x == "A" else other.username for x in marks]


async def _start_ticket(client: AsyncClient, lead_auth: dict, assignees: list[int]) -> int:
    body = {"title": "Assignment rule", "area": "BACKEND", "assignees": assignees}
    r = await client.post("/api/v1/tickets", json=body, headers=lead_auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _assignees_of(ticket_id: int) -> set[int]:
    async with SessionLocal() as db:
        t = await db.get(Ticket, ticket_id)
        assert t is not None
        return {a.id for a in t.assignees}


async def _ticket_total() -> int:
    async with SessionLocal() as db:
        return int(await db.scalar(select(func.count()).select_from(Ticket)) or 0)


async def _apply_shape(
    client: AsyncClient,
    as_user,
    surface: str,
    actor: User,
    auth: dict,
    tid: int,
    sent: list[str] | None,
    other: User,
) -> bool:
    """Send the shape through the surface; True when it was allowed, False when refused with
    `forbidden` (any other failure fails the test)."""
    if surface == "mcp_update":
        as_user(actor)
        args: dict = {"ticket": tid}
        if sent is None:
            args["title"] = "Edited"
        else:
            args["assignees"] = _names(sent, other)
        try:
            await m.update_ticket(**args)
        except m.ToolError as e:
            assert "(code: forbidden)" in str(e), str(e)
            return False
        return True
    patch: dict = {"title": "Edited"} if sent is None else {"assignees": _ids(sent, actor, other)}
    if surface == "rest_patch":
        r = await client.patch(f"/api/v1/tickets/{tid}", json=patch, headers=auth)
    else:
        body = {"items": [{"id": tid, **patch}]}
        r = await client.patch("/api/v1/tickets/bulk", json=body, headers=auth)
    if r.status_code == 403:
        assert r.json()["code"] == "forbidden", r.text
        return False
    assert r.status_code < 400, r.text
    if surface == "rest_bulk":
        assert r.json() == {"updated": 1, "not_found": []}
    return True


@pytest.mark.parametrize(("surface", "actor_name", "shape"), ASSIGNMENT_CASES, ids=lambda v: str(v))
async def test_assignment_rule(
    client: AsyncClient, as_user, actors, lead_auth, other, surface, actor_name, shape
):
    actor, auth = actors[actor_name]
    if surface in CREATE_SURFACES:
        sent, member_refused = CREATE_SHAPES[shape]
        refused_expected = member_refused and actor_name == "member"
        count = await _ticket_total()
        if surface == "rest_create":
            body = {"title": "Rule", "area": "BACKEND", "assignees": _ids(sent, actor, other)}
            r = await client.post("/api/v1/tickets", json=body, headers=auth)
            if refused_expected:
                assert r.status_code == 403, r.text
                assert r.json()["code"] == "forbidden"
            else:
                assert r.status_code == 201, r.text
                tid = r.json()["id"]
        else:
            as_user(actor)
            args = {"title": "Rule", "area": "BACKEND", "assignees": _names(sent, other)}
            if refused_expected:
                with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
                    await m.create_ticket(**args)
            else:
                tid = int((await m.create_ticket(**args))["key"].removeprefix("UL-"))
        if refused_expected:
            assert await _ticket_total() == count  # nothing created
        else:
            assert await _assignees_of(tid) == set(_ids(sent, actor, other))
        return

    start, sent, member_refused = UPDATE_SHAPES[shape]
    refused_expected = member_refused and actor_name == "member"
    tid = await _start_ticket(client, lead_auth, _ids(start, actor, other))
    allowed = await _apply_shape(client, as_user, surface, actor, auth, tid, sent, other)
    assert allowed is not refused_expected
    expected = start if refused_expected or sent is None else sent
    assert await _assignees_of(tid) == set(_ids(expected, actor, other))


# ── A deactivated co-assignee (WR-01) ─────────────────────────────────────────
#
# Deactivating someone leaves their assignments in place, and `assignees` replaces the whole
# list, so a member who changes only themselves sends the deactivated person back. Only the ids
# being added must name an active person; an id already on the ticket stays allowed. "O" is
# the deactivated person here.

INACTIVE_KEEP_SHAPES: dict[str, tuple[list[str], list[str]]] = {
    "self_unassign_with_inactive_other": (["A", "O"], ["O"]),
    "self_assign_onto_inactive_other": (["O"], ["O", "A"]),
}


async def _deactivate(user: User) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        assert u is not None
        u.is_active = False
        await db.commit()


@pytest.mark.parametrize("shape", list(INACTIVE_KEEP_SHAPES))
@pytest.mark.parametrize("actor_name", ("member", "lead"))
@pytest.mark.parametrize("surface", UPDATE_SURFACES)
async def test_a_deactivated_co_assignee_never_blocks_a_self_change(
    client: AsyncClient, as_user, actors, lead_auth, other, surface, actor_name, shape
):
    actor, auth = actors[actor_name]
    start, sent = INACTIVE_KEEP_SHAPES[shape]
    tid = await _start_ticket(client, lead_auth, _ids(start, actor, other))
    await _deactivate(other)
    assert await _apply_shape(client, as_user, surface, actor, auth, tid, sent, other)
    assert await _assignees_of(tid) == set(_ids(sent, actor, other))


@pytest.mark.parametrize("surface", UPDATE_SURFACES + CREATE_SURFACES)
async def test_a_deactivated_person_still_cannot_be_added(
    client: AsyncClient, as_user, lead, lead_auth, other, surface
):
    """Only an id already on the ticket is let through: adding a deactivated person is refused
    as before (REST 400 "Invalid or inactive assignees", MCP "Unknown user")."""
    tid = await _start_ticket(client, lead_auth, [])
    await _deactivate(other)
    count = await _ticket_total()
    if surface in ("mcp_update", "mcp_create"):
        as_user(lead)
        with pytest.raises(m.ToolError, match=re.escape(f"Unknown user '{other.username}'")):
            if surface == "mcp_update":
                await m.update_ticket(ticket=tid, assignees=["me", other.username])
            else:
                await m.create_ticket(title="t", area="BACKEND", assignees=[other.username])
    else:
        ids = [lead.id, other.id]
        if surface == "rest_patch":
            r = await client.patch(
                f"/api/v1/tickets/{tid}", json={"assignees": ids}, headers=lead_auth
            )
        elif surface == "rest_bulk":
            body = {"items": [{"id": tid, "assignees": ids}]}
            r = await client.patch("/api/v1/tickets/bulk", json=body, headers=lead_auth)
        else:
            body = {"title": "t", "area": "BACKEND", "assignees": ids}
            r = await client.post("/api/v1/tickets", json=body, headers=lead_auth)
        assert r.status_code == 400, r.text
        assert r.json()["detail"] == f"Invalid or inactive assignees: [{other.id}]"
    assert await _assignees_of(tid) == set()
    assert await _ticket_total() == count


async def test_create_checks_the_rule_before_the_assignees_exist(
    client: AsyncClient, member_auth, lead_auth, other
):
    """IN-01: create runs the assignment rule first, so a plain member naming anyone else is 403
    whether or not that id names an active person; only a caller who passes the rule hears 400."""
    await _deactivate(other)
    count = await _ticket_total()
    for ids in ([MISSING_ID], [other.id]):
        body = {"title": "t", "area": "BACKEND", "assignees": ids}
        r = await client.post("/api/v1/tickets", json=body, headers=member_auth)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
        r = await client.post("/api/v1/tickets", json=body, headers=lead_auth)
        assert r.status_code == 400, r.text
        assert r.json()["detail"] == f"Invalid or inactive assignees: {ids}"
    assert await _ticket_total() == count


@pytest.mark.parametrize("tool", ("create", "update"))
@pytest.mark.parametrize("who", ("unknown", "deactivated"))
async def test_mcp_checks_the_rule_before_the_usernames_exist(
    client: AsyncClient, as_user, member, lead, lead_auth, other, tool, who
):
    """IN-01 on MCP: a plain member naming someone else gets `forbidden` whether or not the name
    is a known, active person; only a caller who passes the rule (a lead) hears "Unknown user",
    with the valid usernames and a code. The rule itself runs only in `ticket_service`."""
    tid = await _start_ticket(client, lead_auth, [])
    await _deactivate(other)
    name = "nobody-by-that-name" if who == "unknown" else other.username
    count = await _ticket_total()

    async def call() -> None:
        if tool == "create":
            await m.create_ticket(title="t", area="BACKEND", assignees=["me", name])
        else:
            await m.update_ticket(ticket=tid, assignees=["me", name])

    as_user(member)
    with pytest.raises(m.ToolError, match=r"\(code: forbidden\)$"):
        await call()
    as_user(lead)
    with pytest.raises(m.ToolError) as exc:
        await call()
    text = str(exc.value)
    assert text.startswith(f"Unknown user '{name}'. Valid usernames: "), text
    assert text.endswith("(code: invalid_assignees)"), text
    valid = text.split("Valid usernames: ")[1].removesuffix(" (code: invalid_assignees)")
    assert set(valid.split(", ")) == {member.username, lead.username}
    assert await _assignees_of(tid) == set()
    assert await _ticket_total() == count


async def test_system_may_set_anyone_on_a_ticket(client: AsyncClient, lead_auth, other):
    tid = await _start_ticket(client, lead_auth, [])
    async with SessionLocal() as db:
        t = await db.get(Ticket, tid)
        assert t is not None
        await ticket_service.update_ticket(
            db, actor=SYSTEM, ticket=t, patch={"assignees": [other.id]}
        )
        await db.commit()
    assert await _assignees_of(tid) == {other.id}


async def _bulk_self_then_other(client: AsyncClient, actor: User, auth: dict, other: User, a, b):
    body = {"items": [{"id": a, "assignees": [actor.id]}, {"id": b, "assignees": [other.id]}]}
    return await client.patch("/api/v1/tickets/bulk", json=body, headers=auth)


async def test_bulk_is_all_or_nothing_for_a_member(
    client: AsyncClient, lead_auth, member, member_auth, other
):
    """D-05: the first item alone is allowed, the second is not, so nothing is written."""
    a = await _start_ticket(client, lead_auth, [])
    b = await _start_ticket(client, lead_auth, [])
    r = await _bulk_self_then_other(client, member, member_auth, other, a, b)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _assignees_of(a) == set()
    assert await _assignees_of(b) == set()


async def test_bulk_by_a_sub_lead_applies_every_item(
    client: AsyncClient, lead_auth, sub_lead, sub_lead_auth, other
):
    a = await _start_ticket(client, lead_auth, [])
    b = await _start_ticket(client, lead_auth, [])
    r = await _bulk_self_then_other(client, sub_lead, sub_lead_auth, other, a, b)
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 2, "not_found": []}
    assert await _assignees_of(a) == {sub_lead.id}
    assert await _assignees_of(b) == {other.id}


async def test_a_member_may_still_take_an_unassigned_ticket(
    client: AsyncClient, login, lead, member
):
    (free,) = await _seed(lead, [("Free", "TODO", [])], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, member.username)
        r = await client.post(f"/api/v1/tickets/UL-{free}/take", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["assignees"] == [member.id]
    assert await _assignees_of(free) == {member.id}


# ── Dependency rule (Phase 9, D-01) ──────────────────────────────────────────
#
# The same rule as assignment, for the tickets a ticket needs: only a lead, a sub-lead or SYSTEM
# changes the set; a request that leaves it as it is (an equal set in another order, a PUT of a
# link that exists, a DELETE of one that does not, an edit of another field) is never refused.
# The lead files two needs ("N1", "N2") and the ticket with the starting needs, then the actor
# sends the shape. REST bodies and paths use keys like `UL-7`, MCP arguments the same.

DEP_UPDATE_SURFACES = ("rest_patch", "rest_bulk", "rest_put", "rest_delete", "mcp_update")
DEP_CREATE_SURFACES = ("rest_create", "mcp_create")

# shape: (starting needs, needs after the shape or None for a non-dependency edit, member
# refused?). For rest_put / rest_delete the shape is one PUT / DELETE of N1.
DEP_UPDATE_SHAPES: dict[str, tuple[list[str], list[str] | None, bool]] = {
    "add_need": ([], ["N1"], True),
    "remove_need": (["N1"], [], True),
    "equal_set_reordered": (["N1", "N2"], ["N2", "N1"], False),
    "noop_add_existing": (["N1"], ["N1"], False),
    "noop_remove_missing": ([], [], False),
    "non_dependency_edit": (["N1"], None, False),
}
# Which shapes each update surface can express.
DEP_APPLIES: dict[str, tuple[str, ...]] = {
    "rest_patch": ("add_need", "remove_need", "equal_set_reordered", "non_dependency_edit"),
    "rest_bulk": ("add_need", "remove_need", "equal_set_reordered"),
    "mcp_update": ("add_need", "remove_need", "equal_set_reordered", "non_dependency_edit"),
    "rest_put": ("add_need", "noop_add_existing"),
    "rest_delete": ("remove_need", "noop_remove_missing"),
}
# create shapes: (sent needs, member refused?)
DEP_CREATE_SHAPES: dict[str, tuple[list[str], bool]] = {
    "with_needs": (["N1"], True),
    "none": ([], False),
}

DEPENDENCY_CASES = [
    (surface, actor, shape)
    for surface in DEP_UPDATE_SURFACES
    for actor in ACTORS
    for shape in DEP_APPLIES[surface]
] + [
    (surface, actor, shape)
    for surface in DEP_CREATE_SURFACES
    for actor in ACTORS
    for shape in DEP_CREATE_SHAPES
]


def _key(ticket_id: int) -> str:
    return f"UL-{ticket_id}"


def _dep_keys(marks: list[str], needs: dict[str, int]) -> list[str]:
    return [_key(needs[x]) for x in marks]


async def _start_with_needs(client: AsyncClient, lead_auth: dict, needs: list[str]) -> int:
    body = {"title": "Dependency rule", "area": "BACKEND", "depends_on": needs}
    r = await client.post("/api/v1/tickets", json=body, headers=lead_auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _needs_of(ticket_id: int) -> set[int]:
    async with SessionLocal() as db:
        return set(
            (
                await db.execute(
                    select(TicketLink.depends_on_id).where(TicketLink.ticket_id == ticket_id)
                )
            )
            .scalars()
            .all()
        )


async def _dep_event_count(ticket_id: int) -> int:
    async with SessionLocal() as db:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(ActivityEvent)
                .where(
                    ActivityEvent.ticket_id == ticket_id,
                    ActivityEvent.kind == "DEPENDENCY_CHANGE",
                )
            )
            or 0
        )


async def _send_dep_shape(
    client: AsyncClient,
    as_user,
    surface: str,
    actor: User,
    auth: dict,
    tid: int,
    sent: list[str] | None,
) -> bool:
    """Send the shape through the surface; True when it was allowed, False when refused with
    `forbidden` (any other failure fails the test). `sent` is the whole list of keys, or None
    for a title edit. The single-link surfaces go through `_send_single_link`."""
    if surface == "mcp_update":
        as_user(actor)
        args: dict = {"ticket": _key(tid)}
        if sent is None:
            args["title"] = "Edited"
        else:
            args["depends_on"] = sent
        try:
            await m.update_ticket(**args)
        except m.ToolError as e:
            assert "(code: forbidden)" in str(e), str(e)
            return False
        return True
    patch: dict = {"title": "Edited"} if sent is None else {"depends_on": sent}
    if surface == "rest_patch":
        r = await client.patch(f"/api/v1/tickets/{_key(tid)}", json=patch, headers=auth)
    else:
        body = {"items": [{"id": tid, **patch}]}
        r = await client.patch("/api/v1/tickets/bulk", json=body, headers=auth)
    if r.status_code == 403:
        assert r.json()["code"] == "forbidden", r.text
        return False
    assert r.status_code < 400, r.text
    if surface == "rest_bulk":
        assert r.json() == {"updated": 1, "not_found": []}
    return True


async def _send_single_link(client: AsyncClient, surface: str, auth: dict, tid: int, dep: int):
    path = f"/api/v1/tickets/{_key(tid)}/dependencies/{_key(dep)}"
    if surface == "rest_put":
        r = await client.put(path, headers=auth)
        expected = 200
    else:
        r = await client.delete(path, headers=auth)
        expected = 204
    if r.status_code == 403:
        assert r.json()["code"] == "forbidden", r.text
        return False
    assert r.status_code == expected, r.text
    return True


@pytest.mark.parametrize(("surface", "actor_name", "shape"), DEPENDENCY_CASES, ids=lambda v: str(v))
async def test_dependency_rule(
    client: AsyncClient, as_user, actors, lead_auth, surface, actor_name, shape
):
    actor, auth = actors[actor_name]
    needs = {
        "N1": await _start_with_needs(client, lead_auth, []),
        "N2": await _start_with_needs(client, lead_auth, []),
    }
    if surface in DEP_CREATE_SURFACES:
        sent, member_refused = DEP_CREATE_SHAPES[shape]
        refused_expected = member_refused and actor_name == "member"
        count = await _ticket_total()
        keys = _dep_keys(sent, needs)
        if surface == "rest_create":
            body = {"title": "Rule", "area": "BACKEND", "depends_on": keys}
            r = await client.post("/api/v1/tickets", json=body, headers=auth)
            if refused_expected:
                assert r.status_code == 403, r.text
                assert r.json()["code"] == "forbidden"
            else:
                assert r.status_code == 201, r.text
                tid = r.json()["id"]
        else:
            as_user(actor)
            args = {"title": "Rule", "area": "BACKEND", "depends_on": keys}
            if refused_expected:
                with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
                    await m.create_ticket(**args)
            else:
                tid = int((await m.create_ticket(**args))["key"].removeprefix("UL-"))
        if refused_expected:
            assert await _ticket_total() == count  # nothing created
        else:
            assert await _needs_of(tid) == {needs[x] for x in sent}
            assert await _dep_event_count(tid) == (1 if sent else 0)
        return

    start, after, member_refused = DEP_UPDATE_SHAPES[shape]
    refused_expected = member_refused and actor_name == "member"
    tid = await _start_with_needs(client, lead_auth, _dep_keys(start, needs))
    events = await _dep_event_count(tid)
    if surface in ("rest_put", "rest_delete"):
        allowed = await _send_single_link(client, surface, auth, tid, needs["N1"])
    else:
        sent = None if after is None else _dep_keys(after, needs)
        allowed = await _send_dep_shape(client, as_user, surface, actor, auth, tid, sent)
    assert allowed is not refused_expected
    expected = start if refused_expected or after is None else after
    assert await _needs_of(tid) == {needs[x] for x in expected}
    changed = not refused_expected and after is not None and set(after) != set(start)
    assert await _dep_event_count(tid) == events + (1 if changed else 0)


async def test_system_may_change_dependencies(client: AsyncClient, lead_auth):
    need = await _start_with_needs(client, lead_auth, [])
    tid = await _start_with_needs(client, lead_auth, [])
    async with SessionLocal() as db:
        t = await db.get(Ticket, tid)
        assert t is not None
        await ticket_service.update_ticket(
            db, actor=SYSTEM, ticket=t, patch={"depends_on": [_key(need)]}
        )
        await db.commit()
    assert await _needs_of(tid) == {need}
    assert await _dep_event_count(tid) == 1


async def test_dependency_bulk_is_all_or_nothing_for_a_member(
    client: AsyncClient, lead_auth, member_auth
):
    """D-01, D-07: the first item alone (a title edit) is allowed, the second (a new need) is
    not, so nothing is written."""
    need = await _start_with_needs(client, lead_auth, [])
    a = await _start_with_needs(client, lead_auth, [])
    b = await _start_with_needs(client, lead_auth, [])
    body = {
        "items": [
            {"id": a, "title": "Edited by the member"},
            {"id": b, "depends_on": [_key(need)]},
        ]
    }
    r = await client.patch("/api/v1/tickets/bulk", json=body, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    async with SessionLocal() as db:
        first = await db.get(Ticket, a)
        assert first is not None
        assert first.title == "Dependency rule"
    assert await _needs_of(b) == set()
    assert await _dep_event_count(b) == 0
