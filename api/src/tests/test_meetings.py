"""The meeting calendar over REST (CAL-01..CAL-03; D-08..D-16, D-33..D-35, A20, A22).

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block,
because a JWT minted at real time is wrong inside it. Berlin is UTC+2 until 2026-10-25 and UTC+1
after it, so a weekly 20:00 Berlin meeting is 18:00Z, then 19:00Z.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import event, func, select, text, update
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal, engine
from src.models import (
    ActivityEvent,
    DocPage,
    Meeting,
    MeetingAttendee,
    MeetingChange,
    MeetingException,
    MeetingOccurrenceNote,
    MeetingRsvp,
    Notification,
    User,
)
from src.services import user_service

OCT_10 = datetime(2026, 10, 10, 9, 0, tzinfo=UTC)

WEEKLY_SYNC = {
    "title": "Weekly sync",
    "kind": "sync",
    "tz": "Europe/Berlin",
    "start_local": "2026-10-15T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _system_user() -> None:
    async with SessionLocal() as db:
        await user_service.github_system_user(db)
        await db.commit()


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_tracer_lead_creates_weekly_meeting_member_lists_occurrences(
    client, lead, alice, login
):
    await _system_user()
    with _travel(OCT_10):
        lead_auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=lead_auth)
        assert r.status_code == 201, r.text
        series = r.json()
        assert series["revision"] == 1
        assert series["title"] == "Weekly sync"
        assert series["tz"] == "Europe/Berlin"
        assert series["start_local"] == "2026-10-15T20:00"
        assert series["recurrence"] == "weekly"
        assert series["audience"] == "team"
        assert series["attendees"] == []
        assert series["organizer"]["id"] == lead.id
        assert [o["start"] for o in series["next_occurrences"][:3]] == [
            "2026-10-15T18:00:00Z",
            "2026-10-22T18:00:00Z",
            "2026-10-29T19:00:00Z",
        ]
        assert len(series["next_occurrences"]) == 10

        alice_auth = await login(client, alice.username)
        r = await client.get(
            "/api/v1/meetings",
            params={"from": "2026-10-14", "to": "2026-11-01"},
            headers=alice_auth,
        )
        assert r.status_code == 200, r.text
        rows = r.json()

    assert [row["start"] for row in rows] == [
        "2026-10-15T18:00:00Z",
        "2026-10-22T18:00:00Z",
        "2026-10-29T19:00:00Z",
    ]
    assert [row["occurrence_date"] for row in rows] == ["2026-10-15", "2026-10-22", "2026-10-29"]
    assert [row["end"] for row in rows] == [
        "2026-10-15T19:00:00Z",
        "2026-10-22T19:00:00Z",
        "2026-10-29T20:00:00Z",
    ]
    for row in rows:
        assert row["meeting_id"] == series["id"]
        assert row["start_local"].endswith("T20:00")
        assert row["tz"] == "Europe/Berlin"
        assert row["status"] == "scheduled"
        assert row["title"] == "Weekly sync"
        assert row["kind"] == "sync"
        assert row["duration_min"] == 60
        assert row["moved_from"] is None
        assert row["my_rsvp"] is None
        assert row["is_attendee"] is True
        # The lead and alice; never the built-in GitHub account.
        assert row["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}

    async with SessionLocal() as db:
        changes = (await db.execute(select(MeetingChange))).scalars().all()
    assert [(c.meeting_id, c.kind, c.actor_id, c.occurrence_date) for c in changes] == [
        (series["id"], "create", lead.id, None)
    ]
    assert changes[0].payload_json["start_local"] == "2026-10-15T20:00"
    assert changes[0].payload_json["tz"] == "Europe/Berlin"
    # A meeting write is not a ticket event and rings no bell (D-34).
    assert await _count(ActivityEvent) == 0
    assert await _count(Notification) == 0


async def test_meeting_changes_is_append_only(client, lead, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=auth)
        assert r.status_code == 201, r.text
    for statement in ("UPDATE meeting_changes SET kind = 'edit'", "DELETE FROM meeting_changes"):
        async with SessionLocal() as db:
            with pytest.raises(IntegrityError, match="append-only"):
                await db.execute(text(statement))
            await db.rollback()
    assert await _count(MeetingChange) == 1


async def test_series_is_stored_as_the_organizers_wall_time(client, lead, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=auth)
        assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        meeting = (await db.execute(select(Meeting))).scalar_one()
        attendees = (await db.execute(select(MeetingAttendee))).scalars().all()
    assert (meeting.tz, meeting.start_local, meeting.organizer_id) == (
        "Europe/Berlin",
        "2026-10-15T20:00",
        lead.id,
    )
    assert meeting.updated_by == lead.id
    assert attendees == []


# ── Create: only a lead, and every invalid field has its own code (D-08, D-10, D-35) ────────


def _body(**changes) -> dict:
    body = dict(WEEKLY_SYNC)
    for key, value in changes.items():
        if value is _DROP:
            body.pop(key, None)
        else:
            body[key] = value
    return body


_DROP = object()


async def _nothing_written() -> None:
    assert await _count(Meeting) == 0
    assert await _count(MeetingAttendee) == 0
    assert await _count(MeetingChange) == 0


@pytest.mark.parametrize(
    "body",
    [WEEKLY_SYNC, {"title": "", "duration_min": 1}],
    ids=["valid", "invalid"],
)
async def test_a_member_never_creates_a_meeting(client, alice, login, body):
    with _travel(OCT_10):
        auth = await login(client, alice.username)
        r = await client.post("/api/v1/meetings", json=body, headers=auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    await _nothing_written()


async def _create(client, auth, body):
    with _travel(OCT_10):
        return await client.post("/api/v1/meetings", json=body, headers=auth)


@pytest.mark.parametrize(
    ("changes", "code", "extra"),
    [
        ({"title": "   "}, "invalid_meeting_title", {"reason": "length"}),
        ({"title": _DROP}, "invalid_meeting_title", {"reason": "length"}),
        ({"title": "x" * 121}, "invalid_meeting_title", {"reason": "length"}),
        ({"kind": "party"}, "invalid_meeting_kind", {}),
        ({"kind": _DROP}, "invalid_meeting_kind", {}),
        ({"tz": "UTC+3"}, "invalid_timezone", {"field": "tz"}),  # R1 IN-04: the body field
        ({"tz": "europe/berlin"}, "invalid_timezone", {"field": "tz"}),
        ({"start_local": "2026-11-12 20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": "2026-02-30T20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": "1999-12-31T20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": _DROP}, "invalid_input", {"field": "start_local"}),
        ({"duration_min": 4}, "invalid_meeting_duration", {}),
        ({"duration_min": 481}, "invalid_meeting_duration", {}),
        ({"duration_min": True}, "invalid_meeting_duration", {}),
        ({"duration_min": _DROP}, "invalid_meeting_duration", {}),
        ({"recurrence": "monthly"}, "invalid_recurrence", {}),
        ({"until_date": "2026-10-14"}, "invalid_recurrence", {}),
        ({"until_date": "2026-1-1"}, "invalid_recurrence", {}),
        ({"until_date": "2026-11-31"}, "invalid_recurrence", {}),
        ({"recurrence": "once", "until_date": "2026-12-31"}, "invalid_recurrence", {}),
        ({"audience": "everyone"}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected"}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected", "attendee_ids": []}, "invalid_attendees", {"ids": []}),
        (
            {"audience": "selected", "attendee_ids": list(range(1000, 1051))},
            "invalid_attendees",
            {"ids": []},
        ),
        ({"audience": "team", "attendee_ids": [1]}, "invalid_attendees", {"ids": []}),
        ({"call_url": "http://meet.example.com/x"}, "invalid_call_url", {}),
        ({"call_url": "javascript:alert(1)"}, "invalid_call_url", {}),
        ({"call_url": "https://a b"}, "invalid_call_url", {}),
        ({"call_url": "https://meet.example.com/x\n"}, "invalid_call_url", {}),
        ({"call_url": "https://meet.example.com/‮x"}, "invalid_call_url", {}),
        ({"call_url": "https://"}, "invalid_call_url", {}),
        ({"call_url": "https://m.example.com/" + "x" * 479}, "invalid_call_url", {}),
        ({"agenda_md": "x" * 10_001}, "meeting_too_long", {"field": "agenda_md"}),
        ({"doc_path": "product/nowhere"}, "unknown_doc", {}),
    ],
)
async def test_each_invalid_field_has_its_own_code(client, lead, login, changes, code, extra):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(**changes))
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == code, body
    for key, value in extra.items():
        assert body[key] == value, body
    await _nothing_written()


@pytest.mark.parametrize(
    ("changes", "code", "extra"),
    [
        # R1 WR-07: a bool, a float or a string is never an integer.
        ({"duration_min": 60.0}, "invalid_meeting_duration", {}),
        ({"duration_min": "60"}, "invalid_meeting_duration", {}),
        ({"duration_min": False}, "invalid_meeting_duration", {}),
        # R1 IN-01: no schema cap pre-empts the field codes.
        ({"title": "x" * 600}, "invalid_meeting_title", {}),
        ({"agenda_md": "x" * 25_000}, "meeting_too_long", {"field": "agenda_md"}),
        ({"call_url": "https://m.example.com/" + "x" * 3000}, "invalid_call_url", {}),
        ({"kind": "k" * 80}, "invalid_meeting_kind", {}),
        ({"recurrence": "r" * 80}, "invalid_recurrence", {}),
        ({"until_date": "d" * 80}, "invalid_recurrence", {}),
        ({"audience": "a" * 80}, "invalid_attendees", {"ids": []}),
        ({"tz": "Z/" * 150}, "invalid_timezone", {}),
        ({"start_local": "s" * 80}, "invalid_input", {"field": "start_local"}),
        ({"doc_path": "product/" + "p" * 500}, "unknown_doc", {}),
        (
            {"audience": "selected", "attendee_ids": list(range(1, 300))},
            "invalid_attendees",
            {"ids": []},
        ),
        # R1 WR-04: the types the schema used to check are the service's now.
        ({"agenda_md": 5}, "invalid_input", {"field": "agenda_md"}),
        ({"audience": "selected", "attendee_ids": "12"}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected", "attendee_ids": [1, "2"]}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected", "attendee_ids": [True]}, "invalid_attendees", {"ids": []}),
        (
            {"audience": "selected", "attendee_ids": [2**70]},
            "invalid_attendees",
            {"ids": [2**70]},
        ),
        ({"title": ["x"]}, "invalid_meeting_title", {"reason": "length"}),
        # R1 IN-06: one line, no control characters.
        ({"title": "Sync\n# Injected"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\tweekly"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\x00"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\x85now"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\u2028now"}, "invalid_meeting_title", {"reason": "characters"}),
        # R2 IN-02, R3 WR-05: the deny-list of bidi controls and text-hiding format characters.
        ({"title": "Sync \u202egnp.exe"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync \u202a\u202c"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync \u202b\u202d"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync \u2066x\u2069"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync \u2067\u2068"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\u200e"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\u200f"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\u061c"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sy\u200bnc"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sy\u2060nc"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sy\u2064nc"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "Sync\ufeff"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"title": "\ufeffSync"}, "invalid_meeting_title", {"reason": "characters"}),
        ({"bogus": 1}, "invalid_input", {}),
    ],
)
async def test_a_lead_body_is_checked_strictly_with_each_fields_code(
    client, lead, login, changes, code, extra
):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(**changes))
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == code, body
    for key, value in extra.items():
        assert body[key] == value, body
    await _nothing_written()


async def test_a_title_keeps_emoji_and_inner_spaces(client, lead, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    # The zero-width joiner and non-joiner stay (R2 IN-02), and so do variation selectors. R3
    # WR-05: so do the tag characters of a subdivision flag and a pasted soft hyphen.
    england = "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"
    title = f"Демо 👨\u200d👩\u200d👧 sync ❤\ufe0f क\u200cष {england} co\u00adop"
    r = await _create(client, auth, _body(title=f"  {title}  "))
    assert r.status_code == 201, r.text
    assert r.json()["title"] == title


@pytest.mark.parametrize("raw", [[1], "x", 5, None])
async def test_a_create_body_that_is_not_an_object_is_invalid_input(client, lead, login, raw):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, raw)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_input"), r.text
    await _nothing_written()


async def test_the_selected_people_must_be_active_humans(client, lead, alice, mk_user, login):
    await _system_user()
    gone = await mk_user("gone", "Gone")
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == gone.id).values(is_active=False))
        system_id = (await db.execute(select(User.id).where(User.is_system.is_(True)))).scalar_one()
        await db.commit()
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    ids = [alice.id, gone.id, system_id, 999_999]
    r = await _create(client, auth, _body(audience="selected", attendee_ids=ids))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_attendees"
    assert r.json()["ids"] == sorted([gone.id, system_id, 999_999])
    await _nothing_written()


async def test_a_valid_create_stores_what_was_sent(client, lead, alice, bob, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    body = _body(
        title="  1:1 Alice  ",
        kind="one_on_one",
        recurrence="biweekly",
        until_date="2026-12-24",
        audience="selected",
        attendee_ids=[alice.id, lead.id, alice.id],
        call_url="https://meet.google.com/abc-defg-hij",
        agenda_md="x" * 10_000,
    )
    r = await _create(client, auth, body)
    assert r.status_code == 201, r.text
    series = r.json()
    assert series["title"] == "1:1 Alice"
    assert series["call_url"] == "https://meet.google.com/abc-defg-hij"
    assert series["until_date"] == "2026-12-24"
    assert {p["id"] for p in series["attendees"]} == {alice.id, lead.id}
    async with SessionLocal() as db:
        listed = (await db.execute(select(MeetingAttendee.user_id))).scalars().all()
    assert sorted(listed) == sorted([alice.id, lead.id])


async def test_the_zone_defaults_to_the_leads_own(client, lead, login):
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == lead.id).values(timezone="Asia/Kolkata"))
        await db.commit()
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(tz=_DROP))
    assert r.status_code == 201, r.text
    assert r.json()["tz"] == "Asia/Kolkata"


async def _doc(path: str, *, visibility: str = "team", archived: bool = False) -> None:
    async with SessionLocal() as db:
        db.add(
            DocPage(
                path=path,
                title=path,
                source="team",
                visibility=visibility,
                archived_at=OCT_10 if archived else None,
            )
        )
        await db.commit()


@pytest.mark.parametrize(
    ("visibility", "archived"), [("team", False), ("lead", False), ("team", True)]
)
async def test_a_docs_page_the_lead_can_see_is_linked(client, lead, login, visibility, archived):
    await _doc("meetings/sync", visibility=visibility, archived=archived)
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(doc_path="meetings/sync"))
    assert r.status_code == 201, r.text
    assert r.json()["doc_path"] == "meetings/sync"


# ── Reads: the list, the series and one occurrence; visibility (D-09, D-16, A20, A22) ────────

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # 12:00 Moscow, 19:00 Vladivostok


def _once(start_local: str, *, tz: str = "Asia/Vladivostok", minutes: int = 30, **extra) -> dict:
    return {
        "title": f"Once {start_local}",
        "kind": "other",
        "tz": tz,
        "start_local": start_local,
        "duration_min": minutes,
        "recurrence": "once",
        "audience": "team",
        **extra,
    }


THURSDAY_SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-12T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "agenda_md": "1. Demo\n2. Plans",
}


async def _make(client, auth, body, *, at: datetime = NOV_9) -> dict:
    with _travel(at):
        r = await client.post("/api/v1/meetings", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client, auth, path: str, *, at: datetime = NOV_9, **params):
    with _travel(at):
        return await client.get(f"/api/v1{path}", params=params or None, headers=auth)


async def _auths(client, login, *users) -> list[dict]:
    with _travel(NOV_9):
        return [await login(client, u.username) for u in users]


async def _set_zone(user, zone: str) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user.id).values(timezone=zone))
        await db.commit()


async def test_a_meeting_outside_your_audience_does_not_exist_for_you(
    client, lead, alice, bob, login
):
    lead_auth, alice_auth, bob_auth = await _auths(client, login, lead, alice, bob)
    one_on_one = await _make(
        client,
        lead_auth,
        dict(
            THURSDAY_SYNC,
            title="1:1 Bob",
            kind="one_on_one",
            audience="selected",
            attendee_ids=[lead.id, bob.id],
        ),
    )
    team = await _make(client, lead_auth, THURSDAY_SYNC)
    hidden = one_on_one["id"]

    rows = (await _get(client, alice_auth, "/meetings")).json()
    assert {r["meeting_id"] for r in rows} == {team["id"]}
    for path in (f"/meetings/{hidden}", f"/meetings/{hidden}/occurrences/2026-11-12"):
        r = await _get(client, alice_auth, path)
        assert r.status_code == 404, r.text
        assert r.json()["code"] == "not_found"

    for auth in (bob_auth, lead_auth):
        rows = (await _get(client, auth, "/meetings")).json()
        assert {r["meeting_id"] for r in rows} == {team["id"], hidden}
        assert (await _get(client, auth, f"/meetings/{hidden}")).status_code == 200
        occ = await _get(client, auth, f"/meetings/{hidden}/occurrences/2026-11-12")
        assert occ.status_code == 200, occ.text

    for auth in (alice_auth, bob_auth, lead_auth):
        assert (await _get(client, auth, f"/meetings/{team['id']}")).status_code == 200
        for path in (
            "/meetings/999999",
            "/meetings/999999/occurrences/2026-11-12",
            "/meetings/99999999999999999999",
        ):
            r = await _get(client, auth, path)
            assert r.status_code == 404, r.text
            assert r.json()["code"] == "not_found"


async def test_the_default_window_is_yesterday_to_two_weeks_in_your_zone(
    client, lead, alice, login
):
    await _set_zone(alice, "Asia/Vladivostok")
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    inside = [
        await _make(client, lead_auth, _once("2026-11-08T00:00")),  # yesterday's first minute
        await _make(client, lead_auth, _once("2026-11-23T23:30")),  # the last day's last slot
    ]
    for start in ("2026-11-07T23:30", "2026-11-24T00:00"):
        await _make(client, lead_auth, _once(start))

    rows = (await _get(client, alice_auth, "/meetings")).json()
    assert [r["meeting_id"] for r in rows] == [m["id"] for m in inside]


async def test_a_plain_date_window_covers_whole_days_in_your_zone(client, lead, alice, login):
    await _set_zone(alice, "Asia/Vladivostok")
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    day = [
        await _make(client, lead_auth, _once("2026-11-01T00:00")),
        await _make(client, lead_auth, _once("2026-11-01T23:30")),
    ]
    next_day = await _make(client, lead_auth, _once("2026-11-02T00:00"))

    r = await _get(client, alice_auth, "/meetings", **{"from": "2026-11-01", "to": "2026-11-01"})
    assert r.status_code == 200, r.text
    assert [row["meeting_id"] for row in r.json()] == [m["id"] for m in day]

    r = await _get(
        client,
        alice_auth,
        "/meetings",
        **{"from": "2026-11-01T00:00:00Z", "to": "2026-11-05T00:00:00+03:00"},
    )
    assert r.status_code == 200, r.text
    # 2026-11-01 00:00 Vladivostok is 2026-10-31 14:00Z: before this window, which runs from
    # 2026-11-01 00:00Z to 2026-11-04 21:00Z.
    assert [row["meeting_id"] for row in r.json()] == [day[1]["id"], next_day["id"]]


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-11-05", "to": "2026-11-01"},
        {"from": "2026-11-01T10:00:00Z", "to": "2026-11-01T10:00:00Z"},
        {"from": "2026-11-01", "to": "2027-02-01"},  # 93 days
        {"from": "2026-11-01T00:00:00"},  # naive
        {"from": "junk"},
        {"to": "2026-13-01"},
        {"from": "1999-12-31"},
    ],
)
async def test_a_bad_window_is_invalid_range(client, alice, login, params):
    (auth,) = await _auths(client, login, alice)
    r = await _get(client, auth, "/meetings", **params)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_range"


async def test_a_92_day_window_is_allowed(client, alice, login):
    (auth,) = await _auths(client, login, alice)
    r = await _get(client, auth, "/meetings", **{"from": "2026-11-01", "to": "2027-01-31"})
    assert r.status_code == 200, r.text


async def test_rows_sort_by_start_then_meeting_and_say_who_is_invited(
    client, lead, alice, bob, login
):
    lead_auth, bob_auth = await _auths(client, login, lead, bob)
    later = await _make(client, lead_auth, _once("2026-11-10T21:00", tz="Europe/Moscow"))
    first = await _make(client, lead_auth, _once("2026-11-10T20:00", tz="Europe/Moscow"))
    same = await _make(client, lead_auth, _once("2026-11-10T17:00", tz="Europe/London"))
    selected = await _make(
        client,
        lead_auth,
        _once("2026-11-11T20:00", tz="Europe/Moscow", audience="selected")
        | {"attendee_ids": [alice.id, bob.id]},
    )
    await _make(client, lead_auth, _once("2026-12-01T20:00", tz="Europe/Moscow"))  # outside
    async with SessionLocal() as db:
        db.add(
            MeetingRsvp(
                meeting_id=selected["id"],
                occurrence_date=date(2026, 11, 11),
                user_id=bob.id,
                response="going",
                updated_at=NOV_9,
            )
        )
        await db.commit()

    rows = (await _get(client, lead_auth, "/meetings")).json()
    # 20:00 Moscow and 17:00 London are the same instant: the lower meeting id first.
    assert [r["meeting_id"] for r in rows] == [first["id"], same["id"], later["id"], selected["id"]]
    lead_row = rows[-1]
    assert lead_row["is_attendee"] is False
    assert lead_row["my_rsvp"] is None
    assert lead_row["rsvp_counts"] == {"going": 1, "maybe": 0, "cant": 0, "none": 1}

    bob_row = [
        r
        for r in (await _get(client, bob_auth, "/meetings")).json()
        if r["meeting_id"] == selected["id"]
    ]
    assert bob_row[0]["is_attendee"] is True
    assert bob_row[0]["my_rsvp"] == "going"


async def test_a_lead_only_docs_page_is_hidden_from_members(client, lead, alice, login):
    await _doc("meetings/sync", visibility="lead")
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, dict(THURSDAY_SYNC, doc_path="meetings/sync"))
    async with SessionLocal() as db:
        db.add(
            MeetingOccurrenceNote(
                meeting_id=meeting["id"],
                occurrence_date=date(2026, 11, 12),
                doc_path="meetings/2026-11-12-sync",
                created_by=lead.id,
                created_at=NOV_9,
            )
        )
        await db.commit()
    await _doc("meetings/2026-11-12-sync", visibility="lead")

    for auth, shown in ((alice_auth, None), (lead_auth, "meetings/sync")):
        notes = None if shown is None else "meetings/2026-11-12-sync"
        rows = (await _get(client, auth, "/meetings")).json()
        assert {r["doc_path"] for r in rows} == {shown}
        assert {r["notes_path"] for r in rows if r["occurrence_date"] == "2026-11-12"} == {notes}
        series = (await _get(client, auth, f"/meetings/{meeting['id']}")).json()
        assert series["doc_path"] == shown
        assert series["next_occurrences"][0]["notes_path"] == notes
        occ = (await _get(client, auth, f"/meetings/{meeting['id']}/occurrences/2026-11-12")).json()
        assert (occ["doc_path"], occ["notes_path"]) == (shown, notes)


async def test_a_team_notes_page_is_shown_to_everyone(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, dict(THURSDAY_SYNC, doc_path=None))
    await _doc("meetings/2026-11-12-sync")
    async with SessionLocal() as db:
        db.add(
            MeetingOccurrenceNote(
                meeting_id=meeting["id"],
                occurrence_date=date(2026, 11, 12),
                doc_path="meetings/2026-11-12-sync",
                created_by=lead.id,
                created_at=NOV_9,
            )
        )
        await db.commit()
    occ = (
        await _get(client, alice_auth, f"/meetings/{meeting['id']}/occurrences/2026-11-12")
    ).json()
    assert occ["notes_path"] == "meetings/2026-11-12-sync"


async def test_the_series_read(client, lead, alice, bob, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    weekly = await _make(
        client,
        lead_auth,
        dict(THURSDAY_SYNC, audience="selected", attendee_ids=[bob.id, alice.id]),
    )
    r = await _get(client, alice_auth, f"/meetings/{weekly['id']}")
    assert r.status_code == 200, r.text
    series = r.json()
    assert series["revision"] == 1
    assert [p["username"] for p in series["attendees"]] == ["alice", "bob"]
    assert series["organizer"] == {
        "id": lead.id,
        "username": "lead",
        "name": "Lead",
        "avatar_color": None,
    }
    assert series["agenda_md"] == "1. Demo\n2. Plans"
    starts = [o["start"] for o in series["next_occurrences"]]
    assert len(starts) == 10
    assert starts[:2] == ["2026-11-12T17:00:00Z", "2026-11-19T17:00:00Z"]

    team = await _make(client, lead_auth, THURSDAY_SYNC)
    assert (await _get(client, alice_auth, f"/meetings/{team['id']}")).json()["attendees"] == []

    past = await _make(client, lead_auth, _once("2026-11-02T10:00"))
    series = (await _get(client, alice_auth, f"/meetings/{past['id']}")).json()
    assert series["next_occurrences"] == []


async def test_one_occurrence_with_every_attendee(client, lead, alice, bob, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, THURSDAY_SYNC)
    r = await _get(client, alice_auth, f"/meetings/{meeting['id']}/occurrences/2026-11-12")
    assert r.status_code == 200, r.text
    occ = r.json()
    assert occ["occurrence_date"] == "2026-11-12"
    assert occ["start"] == "2026-11-12T17:00:00Z"
    assert occ["start_local"] == "2026-11-12T20:00"
    assert occ["agenda_md"] == "1. Demo\n2. Plans"
    assert occ["organizer"]["id"] == lead.id
    assert occ["audience"] == "team"
    assert occ["revision"] == 1
    assert [a["user"]["username"] for a in occ["attendees"]] == ["alice", "bob", "lead"]
    assert {(a["response"], a["reason"]) for a in occ["attendees"]} == {(None, None)}
    for date_raw in ("2026-11-13", "2026-1-1", "2026-11-05", "junk"):
        r = await _get(client, alice_auth, f"/meetings/{meeting['id']}/occurrences/{date_raw}")
        assert r.status_code == 404, (date_raw, r.text)
        assert r.json()["code"] == "not_found"


async def test_a_skipped_occurrence_is_shown_only_to_leads(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, THURSDAY_SYNC)
    async with SessionLocal() as db:
        db.add(
            MeetingException(
                meeting_id=meeting["id"],
                occurrence_date=date(2026, 11, 12),
                action="skip",
                created_by=lead.id,
                created_at=NOV_9,
            )
        )
        await db.commit()
    path = f"/meetings/{meeting['id']}/occurrences/2026-11-12"
    assert (await _get(client, alice_auth, path)).status_code == 404
    lead_view = await _get(client, lead_auth, path)
    assert lead_view.status_code == 200, lead_view.text
    assert lead_view.json()["status"] == "skipped"
    alice_dates = {
        r["occurrence_date"] for r in (await _get(client, alice_auth, "/meetings")).json()
    }
    lead_rows = {
        r["occurrence_date"]: r["status"]
        for r in (await _get(client, lead_auth, "/meetings")).json()
    }
    assert "2026-11-12" not in alice_dates and "2026-11-19" in alice_dates
    assert lead_rows["2026-11-12"] == "skipped"


async def test_a_cancelled_series_stays_listed_for_a_week(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, THURSDAY_SYNC)
    async with SessionLocal() as db:
        await db.execute(
            update(Meeting)
            .where(Meeting.id == meeting["id"])
            .values(cancelled_at=NOV_9, cancelled_by=lead.id)
        )
        await db.commit()
    rows = (await _get(client, alice_auth, "/meetings")).json()
    assert rows and {r["status"] for r in rows} == {"cancelled"}
    later = datetime(2026, 11, 16, 9, 1, tzinfo=UTC)
    with _travel(later):
        auth = await login(client, alice.username)
    assert (await _get(client, auth, "/meetings", at=later)).json() == []
    series = (await _get(client, alice_auth, f"/meetings/{meeting['id']}")).json()
    assert series["cancelled_by"]["id"] == lead.id
    assert series["next_occurrences"] == []


async def test_a_cancel_keeps_the_occurrences_held_before_it(
    client, lead, alice, login, monkeypatch
):
    """R1 WR-02: the feed's rule everywhere. Cancelled on Thursday 19 Nov at 20:10 Moscow, during
    the call: the 12 Nov call (held) and the 19 Nov one (under way) keep `scheduled`; only the
    later ones are `cancelled`, on the list, the occurrence read and MCP."""
    from src import mcp_server

    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth, THURSDAY_SYNC)
    during = datetime(2026, 11, 19, 17, 10, tzinfo=UTC)
    with _travel(during):
        auth = await login(client, lead.username)
        r = await client.post(f"/api/v1/meetings/{meeting['id']}/cancel", headers=auth)
        assert r.status_code == 200, r.text
        alice_auth = await login(client, alice.username)
    window = {"from": "2026-11-10", "to": "2026-11-27"}
    rows = (await _get(client, alice_auth, "/meetings", at=during, **window)).json()
    assert [(r["occurrence_date"], r["status"]) for r in rows] == [
        ("2026-11-12", "scheduled"),
        ("2026-11-19", "scheduled"),
        ("2026-11-26", "cancelled"),
    ]
    # R2 (ui WR-05): every row of a cancelled series says so, the held ones included, so no
    # surface offers an answer the server refuses (409 `meeting_cancelled`).
    assert [r["series_cancelled"] for r in rows] == [True, True, True]
    path = f"/meetings/{meeting['id']}/occurrences"
    held = (await _get(client, alice_auth, f"{path}/2026-11-12", at=during)).json()
    later = (await _get(client, alice_auth, f"{path}/2026-11-26", at=during)).json()
    assert (held["status"], later["status"]) == ("scheduled", "cancelled")
    assert held["series_cancelled"] is later["series_cancelled"] is True
    assert meeting["next_occurrences"][0]["series_cancelled"] is False  # before the cancel

    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: alice.id)
    with _travel(during):
        out = await mcp_server.upcoming_meetings()
    assert [(m["occurrence_date"], m["status"]) for m in out["meetings"]] == [
        ("2026-11-19", "scheduled")
    ]


async def test_a_meeting_up_to_2100_reads_and_a_later_one_is_refused(client, lead, login):
    """R1 WR-02: `MAX_DATE` is 2100-01-01, so the expansion past any accepted start stays far
    from `datetime.max`: a weekly series and a move at the bound read back (200, never 500);
    a start, an end date or a move after it is 422 with its code."""
    (lead_auth,) = await _auths(client, login, lead)
    body = {**THURSDAY_SYNC, "start_local": "2099-12-30T20:00", "until_date": "2100-01-01"}
    meeting = await _make(client, lead_auth, body)
    assert meeting["next_occurrences"][0]["start"] == "2099-12-30T17:00:00Z"
    assert (await _get(client, lead_auth, f"/meetings/{meeting['id']}")).status_code == 200
    with _travel(NOV_9):
        r = await client.put(
            f"/api/v1/meetings/{meeting['id']}/occurrences/2099-12-30/exception",
            json={"action": "move", "start_local": "2100-01-01T20:00"},
            headers=lead_auth,
        )
    assert r.status_code == 200, r.text
    assert (await _get(client, lead_auth, f"/meetings/{meeting['id']}")).status_code == 200

    for field, value, code in (
        ("start_local", "2100-01-02T20:00", "invalid_input"),
        ("start_local", "9999-01-01T20:00", "invalid_input"),
        ("until_date", "2100-01-02", "invalid_recurrence"),
    ):
        with _travel(NOV_9):
            r = await client.post(
                "/api/v1/meetings", json={**THURSDAY_SYNC, field: value}, headers=lead_auth
            )
        assert (r.status_code, r.json()["code"]) == (422, code), (field, value)
    with _travel(NOV_9):
        r = await client.put(
            f"/api/v1/meetings/{meeting['id']}/occurrences/2099-12-30/exception",
            json={"action": "move", "start_local": "9998-12-31T20:00"},
            headers=lead_auth,
        )
    assert (r.status_code, r.json()["code"]) == (422, "invalid_occurrence_move")
    r = await _get(client, lead_auth, "/meetings", **{"from": "2100-01-02"})
    assert (r.status_code, r.json()["code"]) == (422, "invalid_range")


async def test_one_list_holds_at_most_the_occurrence_cap(
    client, lead, alice, login, monkeypatch, caplog
):
    """R1 IN-04: the cap counts every meeting together; past it the earliest are kept and one
    log line (counts only) says so. The feed is cut the same way."""
    import logging

    from src.services import calendar_feed_service, meeting_service

    monkeypatch.setattr(meeting_service, "OCCURRENCES_MAX", 3)
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    await _make(client, lead_auth, THURSDAY_SYNC)
    await _make(client, lead_auth, {**THURSDAY_SYNC, "start_local": "2026-11-10T20:00"})
    caplog.set_level(logging.WARNING, logger="tracker.meetings")
    window = {"from": "2026-11-09", "to": "2026-11-30"}
    rows = (await _get(client, alice_auth, "/meetings", **window)).json()
    assert [r["occurrence_date"] for r in rows] == ["2026-11-10", "2026-11-12", "2026-11-17"]
    assert [r.getMessage() for r in caplog.records if r.name == "tracker.meetings"] == [
        "meetings: list held 6 occurrences, cut to 3"
    ]

    async with SessionLocal() as db:
        from src.services.calendar_feed_service import FeedData, FeedMeeting

        meetings = (await db.execute(select(Meeting).order_by(Meeting.id))).scalars().all()
        data = FeedData(
            window_start=NOV_9,
            window_end=datetime(2026, 11, 30, tzinfo=UTC),
            ui_url="https://tracker.example",
            meetings=tuple(
                FeedMeeting(
                    id=m.id,
                    title=m.title,
                    agenda_md="",
                    call_url=None,
                    rule=meeting_service.rule_of(m),
                    exceptions=(),
                    cancelled_at=None,
                    created_at=m.created_at,
                    changes=(),
                )
                for m in meetings
            ),
        )
    text = calendar_feed_service.render_feed(data)
    assert text.count("BEGIN:VEVENT") == 3
    assert "DTSTART:20261110T170000Z" in text and "DTSTART:20261124T170000Z" not in text


async def test_past_the_cap_the_occurrences_nearest_to_now_are_kept(
    client, lead, alice, login, monkeypatch
):
    """R2 IN-06: a cut list or feed keeps every occurrence not over yet first (earliest first),
    then the most recent past ones, in start order: a calendar app treats an event that drops
    off the feed as deleted, so a cut never drops a coming call for an older one."""
    from src.services import calendar_feed_service, meeting_service

    monkeypatch.setattr(meeting_service, "OCCURRENCES_MAX", 3)
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    await _make(client, lead_auth, THURSDAY_SYNC)
    await _make(client, lead_auth, {**THURSDAY_SYNC, "start_local": "2026-11-10T20:00"})
    # Fri 20 Nov: Tue 10, Thu 12, Tue 17 and Thu 19 are over; Tue 24 and Thu 26 are ahead.
    nov_20 = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    with _travel(nov_20):
        alice_auth = await login(client, alice.username)
    window = {"from": "2026-11-09", "to": "2026-11-30"}
    rows = (await _get(client, alice_auth, "/meetings", at=nov_20, **window)).json()
    assert [r["occurrence_date"] for r in rows] == ["2026-11-19", "2026-11-24", "2026-11-26"]

    async with SessionLocal() as db:
        from src.services.calendar_feed_service import FeedData, FeedMeeting

        meetings = (await db.execute(select(Meeting).order_by(Meeting.id))).scalars().all()
        data = FeedData(
            window_start=NOV_9,
            window_end=datetime(2026, 11, 30, tzinfo=UTC),
            now=nov_20,
            ui_url="https://tracker.example",
            meetings=tuple(
                FeedMeeting(
                    id=m.id,
                    title=m.title,
                    agenda_md="",
                    call_url=None,
                    rule=meeting_service.rule_of(m),
                    exceptions=(),
                    cancelled_at=None,
                    created_at=m.created_at,
                    changes=(),
                )
                for m in meetings
            ),
        )
    text = calendar_feed_service.render_feed(data)
    starts = [line for line in text.split("\r\n") if line.startswith("DTSTART:")]
    assert starts == [
        "DTSTART:20261119T170000Z",
        "DTSTART:20261124T170000Z",
        "DTSTART:20261126T170000Z",
    ]


async def _list_queries(client, auth) -> int:
    count = 0

    def _count_one(*_args, **_kwargs):
        nonlocal count
        count += 1

    event.listen(engine.sync_engine, "before_cursor_execute", _count_one)
    try:
        r = await _get(client, auth, "/meetings")
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _count_one)
    assert r.status_code == 200, r.text
    return count


async def test_the_list_runs_a_bounded_number_of_queries(client, lead, alice, bob, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    selected = dict(THURSDAY_SYNC, audience="selected", attendee_ids=[alice.id, bob.id])
    await _make(client, lead_auth, THURSDAY_SYNC)
    await _make(client, lead_auth, selected)
    one = await _list_queries(client, alice_auth)
    for _ in range(8):
        await _make(client, lead_auth, selected)
    ten = await _list_queries(client, alice_auth)
    assert ten == one
    assert len((await _get(client, alice_auth, "/meetings")).json()) == 10 * 2
