"""The lead's team report over REST (REP-03, REP-04; D-03, D-11, D-12).

Time is pinned with time-machine (ADR 0013) and logins happen inside the travel block. Friday
2026-11-13 12:00 UTC is in week 2026-W46.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from src.core import report_format
from src.core.db import SessionLocal
from src.models import Cycle, User, WeeklyReport

from .test_reports import FRIDAY_W46, MONDAY_W47, NO, WEDNESDAY_W45, _body, _open, _travel

HEADER_W46 = report_format.team_header("2026-W46", date(2026, 11, 9), date(2026, 11, 13))


async def _submit(client, auth: dict, *, problems: str = NO, cycle: str = "current") -> dict:
    report = await _open(client, auth, cycle)
    r = await client.post(
        f"/api/v1/reports/{report['id']}/submit",
        json=_body(report, problems=problems, confirm=True),
        headers=auth,
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _team(client, auth: dict, cycle: str = "current") -> dict:
    r = await client.get("/api/v1/reports/team", params={"cycle": cycle}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _set_user(user_id: int, **fields) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        assert user is not None
        for name, value in fields.items():
            setattr(user, name, value)
        await db.commit()


async def _count(model) -> int:
    async with SessionLocal() as db:
        return len((await db.execute(select(model.id))).all())


async def test_counts_missing_list_and_team_text(client, alice, bob, carol, lead, mk_user, login):
    dave = await mk_user("dave", "Dave")
    with _travel(FRIDAY_W46):
        a = await _submit(client, await login(client, alice.username), problems="Alice blocker")
        b = await _submit(client, await login(client, bob.username))
        await _open(client, await login(client, carol.username))  # a draft, never submitted
        lead_auth = await login(client, lead.username)
        lead_sub = await _submit(client, lead_auth)
        await _submit(client, await login(client, dave.username))
        await _set_user(dave.id, is_active=False)  # deactivated: in neither the count nor the text

        team = await _team(client, lead_auth)

    assert team["cycle"] == {"key": "2026-W46", "first_day": "2026-11-09", "last_day": "2026-11-13"}
    assert (team["week"], team["editable"]) == ("current", True)
    assert (team["submitted"], team["expected"]) == (2, 3)
    assert team["missing"] == [
        {
            "id": carol.id,
            "username": "carol",
            "name": "Carol",
            "avatar_color": None,
            "has_draft": True,
        }
    ]
    blocks = [a["rendered_text"], b["rendered_text"], lead_sub["rendered_text"]]
    assert team["team_text"] == HEADER_W46 + "\n\n" + "\n\n".join(blocks)
    assert team["team_text"].startswith("Еженедельный отчёт · 2026-W46 (")
    assert "Dave" not in team["team_text"]


async def test_roster_order_is_case_insensitive_and_leads_come_last(client, lead, mk_user, login):
    zoe = await mk_user("zoe", "Zoe")
    anna = await mk_user("anna", "anna")
    boris = await mk_user("boris", "Boris")
    with _travel(FRIDAY_W46):
        lead_auth = await login(client, lead.username)
        texts = {}
        for user in (lead, zoe, boris, anna):
            texts[user.id] = (await _submit(client, await login(client, user.username)))[
                "rendered_text"
            ]
        team = await _team(client, lead_auth)
    order = [anna.id, boris.id, zoe.id, lead.id]
    assert team["team_text"] == HEADER_W46 + "\n\n" + "\n\n".join(texts[i] for i in order)
    assert (team["submitted"], team["expected"], team["missing"]) == (3, 3, [])


async def test_team_text_is_the_stored_snapshot(client, alice, lead, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        t = await client.post(
            "/api/v1/tickets",
            json={"title": "Login page", "area": "BACKEND", "assignees": [alice.id]},
            headers=auth,
        )
        tid = t.json()["id"]
        report = await _open(client, auth)
        first = await client.post(
            f"/api/v1/reports/{report['id']}/submit",
            json=_body(report, done=f"- UL-{tid} Login page", problems=NO, confirm=True),
            headers=auth,
        )
        assert first.status_code == 200, first.text
        lead_auth = await login(client, lead.username)
        before = (await _team(client, lead_auth))["team_text"]

        # Rename alice, retitle the ticket and edit the draft: the team text does not move.
        await _set_user(alice.id, name="Alice Renamed")
        retitle = await client.patch(
            f"/api/v1/tickets/UL-{tid}", json={"title": "Totally new title"}, headers=auth
        )
        assert retitle.status_code == 200, retitle.text
        draft = await _open(client, auth)
        saved = await client.put(
            f"/api/v1/reports/{draft['id']}",
            json=_body(draft, problems="A draft-only sentence"),
            headers=auth,
        )
        assert saved.status_code == 200, saved.text
        after = (await _team(client, lead_auth))["team_text"]
        assert after == before
        assert "A draft-only sentence" not in after
        assert "Totally new title" not in after
        assert "Alice Renamed" not in after

        # A resubmission replaces her block with version 2's text.
        draft = await _open(client, auth)
        second = await client.post(
            f"/api/v1/reports/{draft['id']}/submit",
            json=_body(draft, problems="Version two", confirm=True),
            headers=auth,
        )
        assert second.status_code == 200, second.text
        assert second.json()["version"] == 2
        resubmitted = (await _team(client, lead_auth))["team_text"]
    assert resubmitted == HEADER_W46 + "\n\n" + second.json()["rendered_text"]
    assert "Version two" in resubmitted
    assert first.json()["rendered_text"] not in resubmitted


async def test_nobody_submitted_gives_empty_text(client, alice, lead, login):
    with _travel(FRIDAY_W46):
        team = await _team(client, await login(client, lead.username))
    assert team["team_text"] == ""
    assert (team["submitted"], team["expected"]) == (0, 1)
    assert team["missing"][0]["has_draft"] is False


async def test_member_is_forbidden_even_for_an_invalid_cycle(client, alice, lead, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        for cycle in ("current", "abc"):
            r = await client.get("/api/v1/reports/team", params={"cycle": cycle}, headers=auth)
            assert (r.status_code, r.json()["code"]) == (403, "forbidden"), cycle
        lead_auth = await login(client, lead.username)
        r = await client.get("/api/v1/reports/team", params={"cycle": "abc"}, headers=lead_auth)
        assert (r.status_code, r.json()["code"]) == (422, "invalid_cycle_key")


async def test_reading_a_past_week_writes_nothing(client, alice, lead, login):
    with _travel(WEDNESDAY_W45):
        await _submit(client, await login(client, alice.username))
    with _travel(FRIDAY_W46):
        await _team(client, await login(client, lead.username))
    with _travel(MONDAY_W47):
        lead_auth = await login(client, lead.username)
        await _team(client, lead_auth)  # the lazy close of W46 happens here
        reports, cycles = await _count(WeeklyReport), await _count(Cycle)
        past = await _team(client, lead_auth, "2026-W45")
        previous = await _team(client, lead_auth, "previous")
        assert (await _count(WeeklyReport), await _count(Cycle)) == (reports, cycles)
    assert (past["week"], past["editable"], past["submitted"]) == ("past", False, 1)
    assert past["team_text"].startswith("Еженедельный отчёт · 2026-W45 (")
    assert (previous["week"], previous["editable"], previous["cycle"]["key"]) == (
        "previous",
        True,
        "2026-W46",
    )


# ── Create missing drafts (D-05) ─────────────────────────────────────────────


async def _drafts(client, auth: dict, cycle: str = "current"):
    return await client.post("/api/v1/reports/team/drafts", json={"cycle": cycle}, headers=auth)


async def _rows() -> dict[tuple[int, int], tuple[str, str, str, int]]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(WeeklyReport))).scalars().all()
        return {
            (r.user_id, r.cycle_id): (r.done_text, r.planned_text, r.problems_text, r.revision)
            for r in rows
        }


async def test_create_missing_drafts_never_overwrites(
    client, alice, bob, carol, lead, mk_user, login
):
    dave = await mk_user("dave", "Dave")
    await _set_user(dave.id, is_active=False)
    with _travel(FRIDAY_W46):
        carol_auth = await login(client, carol.username)
        draft = await _open(client, carol_auth)
        saved = await client.put(
            f"/api/v1/reports/{draft['id']}",
            json=_body(draft, problems="Carol's own words"),
            headers=carol_auth,
        )
        assert saved.status_code == 200, saved.text
        before = await _rows()

        lead_auth = await login(client, lead.username)
        r = await _drafts(client, lead_auth)
        assert r.status_code == 200, r.text
        assert r.json() == {"created": 2}
        after = await _rows()
        # carol's edited draft is byte-identical; alice and bob got one; the lead and the
        # deactivated member did not.
        for key, value in before.items():
            assert after[key] == value
        owners = {user_id for user_id, _ in after}
        assert owners == {alice.id, bob.id, carol.id}

        again = await _drafts(client, lead_auth)
        assert again.json() == {"created": 0}
        assert await _rows() == after

        team = await _team(client, lead_auth)
        assert [row["has_draft"] for row in team["missing"]] == [True, True, True]


async def test_create_missing_drafts_weeks(client, alice, lead, login):
    with _travel(WEDNESDAY_W45):
        await _team(client, await login(client, lead.username))
    with _travel(FRIDAY_W46):
        await _team(client, await login(client, lead.username))
    with _travel(MONDAY_W47):
        lead_auth = await login(client, lead.username)
        previous = await _drafts(client, lead_auth, "previous")
        assert (previous.status_code, previous.json()) == (200, {"created": 1})
        old = await _drafts(client, lead_auth, "2026-W45")
        assert (old.status_code, old.json()["code"]) == (409, "cycle_read_only")
        bad = await _drafts(client, lead_auth, "abc")
        assert (bad.status_code, bad.json()["code"]) == (422, "invalid_cycle_key")


async def test_create_missing_drafts_is_lead_only(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        for cycle in ("current", "abc"):
            r = await _drafts(client, auth, cycle)
            assert (r.status_code, r.json()["code"]) == (403, "forbidden"), cycle
    assert await _rows() == {}


def test_report_service_has_no_http_client():
    """The tracker never posts the report (REP-03 prohibition): `report_service` imports no HTTP
    client, so the lead copies the text by hand."""
    import inspect

    from src.services import report_service

    source = inspect.getsource(report_service)
    for client_module in ("httpx", "urllib.request", "aiohttp", "requests"):
        assert f"import {client_module}" not in source
        assert f"from {client_module}" not in source
