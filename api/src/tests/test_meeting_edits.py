"""Lead edits of the meeting calendar over REST (CAL-01, CAL-02; D-08, D-10..D-12, D-14, D-32,
D-35, A17): move, skip and restore one occurrence, edit the series with the loaded revision and
the re-key `orphaned` counts, and cancel a series.

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import func, select, update

from src.core.db import SessionLocal
from src.models import DocPage, Meeting, MeetingChange, MeetingException, MeetingRsvp, User

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow

THURSDAY_SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _auths(client, login, *users, at: datetime = NOV_9) -> list[dict]:
    with _travel(at):
        return [await login(client, u.username) for u in users]


async def _make(client, auth, body=THURSDAY_SYNC, *, at: datetime = NOV_9) -> dict:
    with _travel(at):
        r = await client.post("/api/v1/meetings", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _call(client, method: str, auth, path: str, *, at: datetime = NOV_9, **kwargs):
    with _travel(at):
        return await client.request(method, f"/api/v1{path}", headers=auth, **kwargs)


async def _changes(meeting_id: int) -> list[MeetingChange]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(MeetingChange)
            .where(MeetingChange.meeting_id == meeting_id)
            .order_by(MeetingChange.id)
        )
        return list(rows.scalars())


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


def _exception_path(meeting: dict, day: str) -> str:
    return f"/meetings/{meeting['id']}/occurrences/{day}/exception"


WINDOW = {"from": "2026-11-09", "to": "2026-11-20"}


async def test_tracer_lead_moves_one_occurrence_attendees_see_it_moved(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _exception_path(meeting, "2026-11-12")

    r = await _call(
        client, "PUT", lead_auth, path, json={"action": "move", "start_local": "2026-11-13T20:00"}
    )
    assert r.status_code == 200, r.text
    moved = r.json()
    assert moved["occurrence_date"] == "2026-11-12"
    assert moved["status"] == "moved"
    assert moved["start"] == "2026-11-13T17:00:00Z"
    assert moved["start_local"] == "2026-11-13T20:00"

    r = await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)
    assert r.status_code == 200, r.text
    rows = {row["occurrence_date"]: row for row in r.json()}
    assert set(rows) == {"2026-11-12", "2026-11-19"}
    assert rows["2026-11-12"]["start"] == "2026-11-13T17:00:00Z"
    assert rows["2026-11-12"]["end"] == "2026-11-13T18:00:00Z"
    assert rows["2026-11-12"]["status"] == "moved"
    assert rows["2026-11-12"]["moved_from"] == "2026-11-12T17:00:00Z"
    assert rows["2026-11-19"]["start"] == "2026-11-19T17:00:00Z"
    assert rows["2026-11-19"]["status"] == "scheduled"
    assert rows["2026-11-19"]["moved_from"] is None

    changes = await _changes(meeting["id"])
    assert [(c.kind, c.actor_id, c.occurrence_date) for c in changes] == [
        ("create", lead.id, None),
        ("move", lead.id, date(2026, 11, 12)),
    ]
    assert changes[1].payload_json == {
        "from_start": "2026-11-12T17:00:00Z",
        "to_start": "2026-11-13T17:00:00Z",
        "duration_min": 60,
        "was": None,
    }

    r = await _call(client, "DELETE", lead_auth, path)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"
    assert r.json()["start"] == "2026-11-12T17:00:00Z"
    rows = {
        row["occurrence_date"]: row
        for row in (await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)).json()
    }
    assert rows["2026-11-12"]["status"] == "scheduled"
    assert rows["2026-11-12"]["start"] == "2026-11-12T17:00:00Z"
    assert rows["2026-11-12"]["moved_from"] is None

    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "move", "restore"]
    assert changes[2].occurrence_date == date(2026, 11, 12)
    assert changes[2].payload_json == {
        "from_start": "2026-11-13T17:00:00Z",
        "to_start": "2026-11-12T17:00:00Z",
        "was": "move",
    }
    assert await _count(MeetingException) == 0


# ── Edit the series: revision, diff, re-key `orphaned` (D-10, D-11, D-12, A17) ───────────────


async def _patch(client, auth, meeting: dict, body: dict, *, at: datetime = NOV_9):
    return await _call(client, "PATCH", auth, f"/meetings/{meeting['id']}", json=body, at=at)


async def _stored(meeting_id: int) -> Meeting:
    async with SessionLocal() as db:
        return (await db.execute(select(Meeting).where(Meeting.id == meeting_id))).scalar_one()


async def test_an_edit_needs_the_loaded_revision(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)

    r = await _patch(client, lead_auth, meeting, {"title": "Sync"})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "revision_required"

    r = await _patch(client, lead_auth, meeting, {"revision": 1, "title": "Sync"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["meeting"]["title"] == "Sync"
    assert body["meeting"]["revision"] == 2
    assert body["orphaned"] == {"rsvps": 0, "exceptions": 0}
    stored = await _stored(meeting["id"])
    assert stored.updated_by == lead.id
    assert stored.revision == 2

    r = await _patch(client, lead_auth, meeting, {"revision": 1, "title": "Other"})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "stale_meeting"
    assert r.json()["revision"] == 2

    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "edit"]
    assert changes[1].actor_id == lead.id
    assert changes[1].occurrence_date is None
    assert changes[1].payload_json == {"fields": {"title": ["Thursday sync", "Sync"]}}
    assert (await _stored(meeting["id"])).title == "Sync"


async def test_an_edit_with_a_bad_zone_names_the_tz_field(client, lead, login):
    """R1 IN-04: the meeting's zone is `tz` in the body, so the error says `field: "tz"`."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _call(
        client,
        "PATCH",
        lead_auth,
        f"/meetings/{meeting['id']}",
        json={"revision": meeting["revision"], "tz": "Mars/Olympus"},
    )
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["field"]) == ("invalid_timezone", "tz")


@pytest.mark.parametrize("revision", [True, 1.0, "1"])
async def test_a_revision_that_is_not_a_whole_number_is_invalid_input(
    client, lead, login, revision
):
    """R1 WR-07: `true` is no longer revision 1, nor `1.0` or `"1"`."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _call(
        client,
        "PATCH",
        lead_auth,
        f"/meetings/{meeting['id']}",
        json={"revision": revision, "title": "Renamed"},
    )
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["field"]) == ("invalid_input", "revision")


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"action": "move", "start_local": "2026-11-13T20:00", "duration_min": True}, None),
        ({"action": "move", "start_local": "2026-11-13T20:00", "duration_min": 30.0}, None),
        ({"action": "skip", "bogus": 1}, "invalid_input"),
        ({"action": ["skip"]}, "invalid_occurrence_move"),
    ],
)
async def test_an_exception_body_is_checked_strictly(client, lead, login, body, code):
    """R1 WR-04, WR-07: a bool or float duration is `invalid_meeting_duration` (never 1 or 30
    minutes), an unknown key `invalid_input`, a non-text action `invalid_occurrence_move`."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-12", body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == (code or "invalid_meeting_duration")
    assert await _count(MeetingException) == 0


async def test_an_edit_that_changes_nothing_writes_nothing(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _patch(
        client,
        lead_auth,
        meeting,
        {
            "revision": 1,
            "title": "  Thursday sync ",
            "start_local": "2026-11-05T20:00",
            "tz": "Europe/Moscow",
            "audience": "team",
            "until_date": None,
            "call_url": "",
            "agenda_md": None,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["meeting"]["revision"] == 1
    assert r.json()["orphaned"] == {"rsvps": 0, "exceptions": 0}
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]


@pytest.mark.parametrize(
    ("changes", "code", "extra"),
    [
        ({"title": "   "}, "invalid_meeting_title", None),
        ({"title": None}, "invalid_meeting_title", None),
        ({"kind": "party"}, "invalid_meeting_kind", None),
        ({"kind": None}, "invalid_meeting_kind", None),
        ({"tz": "Mars/Base"}, "invalid_timezone", None),
        ({"tz": None}, "invalid_timezone", None),
        ({"start_local": "2026-11-05 20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": None}, "invalid_input", {"field": "start_local"}),
        ({"duration_min": 4}, "invalid_meeting_duration", None),
        ({"duration_min": None}, "invalid_meeting_duration", None),
        ({"recurrence": "monthly"}, "invalid_recurrence", None),
        ({"recurrence": None}, "invalid_recurrence", None),
        ({"until_date": "2026-11-01"}, "invalid_recurrence", None),
        ({"until_date": "2026-13-01"}, "invalid_recurrence", None),
        ({"recurrence": "once", "until_date": "2026-12-01"}, "invalid_recurrence", None),
        (
            {"start_local": "2026-12-10T20:00", "until_date": "2026-12-01"},
            "invalid_recurrence",
            None,
        ),
        ({"audience": "selected"}, "invalid_attendees", {"ids": []}),
        ({"audience": None}, "invalid_attendees", {"ids": []}),
        ({"attendee_ids": [1]}, "invalid_attendees", {"ids": []}),
        (
            {"audience": "selected", "attendee_ids": [999999]},
            "invalid_attendees",
            {"ids": [999999]},
        ),
        ({"call_url": "http://meet.example.com/x"}, "invalid_call_url", None),
        ({"agenda_md": "x" * 10_001}, "meeting_too_long", {"field": "agenda_md"}),
        ({"doc_path": "meetings/missing"}, "unknown_doc", None),
    ],
)
async def test_an_edit_checks_each_field_it_sends(client, lead, login, changes, code, extra):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _patch(client, lead_auth, meeting, {"revision": 1, **changes})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code
    for key, value in (extra or {}).items():
        assert r.json()[key] == value
    assert (await _stored(meeting["id"])).revision == 1
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]


async def test_an_unchanged_field_is_not_checked_again(client, lead, alice, bob, login):
    """A person who left the team since stays listed: a title edit is not refused for them."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(
        client,
        lead_auth,
        THURSDAY_SYNC | {"audience": "selected", "attendee_ids": [alice.id, bob.id]},
    )
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == bob.id).values(is_active=False))
        await db.commit()
    r = await _patch(client, lead_auth, meeting, {"revision": 1, "title": "Sync"})
    assert r.status_code == 200, r.text


async def test_null_and_empty_clear_the_optional_fields(client, lead, login):
    async with SessionLocal() as db:
        db.add(DocPage(path="meetings/sync", title="Sync", source="team", visibility="team"))
        await db.commit()
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(
        client,
        lead_auth,
        THURSDAY_SYNC
        | {
            "until_date": "2026-12-31",
            "call_url": "https://meet.example.com/x",
            "agenda_md": "1. Demo",
            "doc_path": "meetings/sync",
        },
    )
    r = await _patch(
        client,
        lead_auth,
        meeting,
        {"revision": 1, "until_date": None, "call_url": None, "doc_path": None, "agenda_md": ""},
    )
    assert r.status_code == 200, r.text
    series = r.json()["meeting"]
    assert series["until_date"] is None
    assert series["call_url"] is None
    assert series["doc_path"] is None
    assert series["agenda_md"] == ""
    assert series["revision"] == 2
    changes = await _changes(meeting["id"])
    assert changes[-1].payload_json == {
        "fields": {
            "until_date": ["2026-12-31", None],
            "call_url": ["https://meet.example.com/x", None],
            "agenda_md": ["1. Demo", ""],
            "doc_path": ["meetings/sync", None],
        }
    }


async def test_the_audience_change_records_both_lists(client, lead, alice, bob, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _patch(
        client,
        lead_auth,
        meeting,
        {"revision": 1, "audience": "selected", "attendee_ids": [bob.id, alice.id]},
    )
    assert r.status_code == 200, r.text
    assert [p["id"] for p in r.json()["meeting"]["attendees"]] == [alice.id, bob.id]
    r = await _patch(client, lead_auth, meeting, {"revision": 2, "attendee_ids": [alice.id]})
    assert r.status_code == 200, r.text
    assert [p["id"] for p in r.json()["meeting"]["attendees"]] == [alice.id]
    r = await _patch(client, lead_auth, meeting, {"revision": 3, "audience": "team"})
    assert r.status_code == 200, r.text
    assert r.json()["meeting"]["attendees"] == []
    assert r.json()["meeting"]["revision"] == 4

    edits = [c.payload_json for c in await _changes(meeting["id"]) if c.kind == "edit"]
    assert edits == [
        {
            "fields": {
                "audience": ["team", "selected"],
                "attendee_ids": [[], sorted([alice.id, bob.id])],
            }
        },
        {"fields": {"attendee_ids": [sorted([alice.id, bob.id]), [alice.id]]}},
        {"fields": {"audience": ["selected", "team"], "attendee_ids": [[alice.id], []]}},
    ]


async def _answers_and_a_skip(meeting: dict, lead, alice, bob) -> None:
    """RSVPs on 11-12 and 11-19 and a skip on 11-26 of the Thursday series."""
    async with SessionLocal() as db:
        db.add_all(
            [
                MeetingRsvp(
                    meeting_id=meeting["id"],
                    occurrence_date=date(2026, 11, 12),
                    user_id=alice.id,
                    response="going",
                    updated_at=NOV_9,
                ),
                MeetingRsvp(
                    meeting_id=meeting["id"],
                    occurrence_date=date(2026, 11, 19),
                    user_id=bob.id,
                    response="cant",
                    updated_at=NOV_9,
                ),
                MeetingException(
                    meeting_id=meeting["id"],
                    occurrence_date=date(2026, 11, 26),
                    action="skip",
                    created_by=lead.id,
                    created_at=NOV_9,
                ),
            ]
        )
        await db.commit()


@pytest.mark.parametrize(
    ("changes", "orphaned"),
    [
        # Fridays: every stored date is no longer a series date.
        ({"start_local": "2026-11-06T20:00"}, {"rsvps": 2, "exceptions": 1}),
        # The same instant seen from Vladivostok is a Friday there (A17).
        (
            {"tz": "Asia/Vladivostok", "start_local": "2026-11-06T03:00"},
            {"rsvps": 2, "exceptions": 1},
        ),
        # Every two weeks from 11-05: 11-19 is a series date, 11-12 and 11-26 are not.
        ({"recurrence": "biweekly"}, {"rsvps": 1, "exceptions": 1}),
        # The series ends on 11-12: 11-19 and 11-26 are after it.
        ({"until_date": "2026-11-12"}, {"rsvps": 1, "exceptions": 1}),
        # The time of day or the zone alone keeps every date key.
        ({"start_local": "2026-11-05T21:00"}, {"rsvps": 0, "exceptions": 0}),
        ({"tz": "Europe/Berlin"}, {"rsvps": 0, "exceptions": 0}),
    ],
)
async def test_a_re_key_counts_what_it_hides(client, lead, alice, bob, login, changes, orphaned):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    await _answers_and_a_skip(meeting, lead, alice, bob)
    r = await _patch(client, lead_auth, meeting, {"revision": 1, **changes})
    assert r.status_code == 200, r.text
    assert r.json()["orphaned"] == orphaned
    assert r.json()["meeting"]["revision"] == 2
    # Kept, never deleted (D-12): only inactive.
    assert await _count(MeetingRsvp) == 2
    assert await _count(MeetingException) == 1


async def test_orphaned_counts_only_occurrences_not_over_yet(client, lead, alice, bob, login):
    """R1 IN-02: on Fri 20 Nov the 12th and 19th calls are over, so re-keying the series to
    Fridays counts only the skip of the 26th: the old answers are history, not a loss."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    await _answers_and_a_skip(meeting, lead, alice, bob)
    friday = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    (late_auth,) = await _auths(client, login, lead, at=friday)
    r = await _call(
        client,
        "PATCH",
        late_auth,
        f"/meetings/{meeting['id']}",
        json={"revision": 1, "start_local": "2026-11-06T20:00"},
        at=friday,
    )
    assert r.status_code == 200, r.text
    assert r.json()["orphaned"] == {"rsvps": 0, "exceptions": 1}


async def test_a_re_keyed_series_hides_the_old_answers_and_skips(client, lead, alice, bob, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    await _answers_and_a_skip(meeting, lead, alice, bob)
    r = await _patch(client, lead_auth, meeting, {"revision": 1, "start_local": "2026-11-06T20:00"})
    assert r.status_code == 200, r.text
    rows = (
        await _call(
            client,
            "GET",
            alice_auth,
            "/meetings",
            params={"from": "2026-11-09", "to": "2026-11-30"},
        )
    ).json()
    assert [(row["occurrence_date"], row["status"]) for row in rows] == [
        ("2026-11-13", "scheduled"),
        ("2026-11-20", "scheduled"),
        ("2026-11-27", "scheduled"),
    ]
    assert {row["my_rsvp"] for row in rows} == {None}
    assert {row["rsvp_counts"]["none"] for row in rows} == {3}
    assert (
        await _call(client, "GET", alice_auth, f"/meetings/{meeting['id']}/occurrences/2026-11-12")
    ).status_code == 404


async def test_a_member_never_edits_a_meeting(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    for body in ({"revision": 1, "title": "Mine"}, {"title": ""}, {"revision": 9}):
        r = await _patch(client, alice_auth, meeting, body)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
    assert (await _stored(meeting["id"])).title == "Thursday sync"
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]


# ── Cancel the series; skip one call; the guards on exceptions (D-10, D-14, D-35) ───────────


async def _exception(client, auth, meeting: dict, day: str, body: dict, *, at: datetime = NOV_9):
    return await _call(client, "PUT", auth, _exception_path(meeting, day), json=body, at=at)


async def test_a_lead_cancels_a_meeting_and_it_can_no_longer_change(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-19", {"action": "skip"})
    assert r.status_code == 200, r.text

    r = await _call(client, "POST", lead_auth, f"/meetings/{meeting['id']}/cancel", json={})
    assert r.status_code == 200, r.text
    series = r.json()
    assert series["cancelled_at"] == "2026-11-09T09:00:00Z"
    assert series["cancelled_by"]["id"] == lead.id
    assert series["revision"] == 2
    assert series["next_occurrences"] == []
    stored = await _stored(meeting["id"])
    assert stored.updated_by == lead.id

    r = await _call(client, "POST", lead_auth, f"/meetings/{meeting['id']}/cancel", json={})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "meeting_cancelled"
    r = await _patch(client, lead_auth, meeting, {"revision": 2, "title": "Sync"})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "meeting_cancelled"
    r = await _exception(client, lead_auth, meeting, "2026-11-12", {"action": "skip"})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "meeting_cancelled"
    # Restoring is the one write a cancelled series still takes (D-35).
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-19"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"

    rows = (await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)).json()
    assert [(row["occurrence_date"], row["status"]) for row in rows] == [
        ("2026-11-12", "cancelled"),
        ("2026-11-19", "cancelled"),
    ]
    week_later = datetime(2026, 11, 16, 9, 1, tzinfo=UTC)
    (alice_later,) = await _auths(client, login, alice, at=week_later)
    rows = (
        await _call(
            client,
            "GET",
            alice_later,
            "/meetings",
            params={"from": "2026-11-16", "to": "2026-11-30"},
            at=week_later,
        )
    ).json()
    assert rows == []

    changes = await _changes(meeting["id"])
    assert [(c.kind, c.actor_id) for c in changes] == [
        ("create", lead.id),
        ("skip", lead.id),
        ("cancel", lead.id),
        ("restore", lead.id),
    ]
    assert changes[2].occurrence_date is None
    assert changes[2].payload_json == {"cancelled_at": "2026-11-09T09:00:00Z"}
    assert await _count(Meeting) == 1


async def test_a_skipped_call_disappears_for_members_and_stays_for_leads(
    client, lead, alice, login
):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-19", {"action": "skip"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "skipped"

    member_rows = (await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)).json()
    assert [row["occurrence_date"] for row in member_rows] == ["2026-11-12"]
    lead_rows = (await _call(client, "GET", lead_auth, "/meetings", params=WINDOW)).json()
    assert [(row["occurrence_date"], row["status"]) for row in lead_rows] == [
        ("2026-11-12", "scheduled"),
        ("2026-11-19", "skipped"),
    ]
    path = f"/meetings/{meeting['id']}/occurrences/2026-11-19"
    assert (await _call(client, "GET", alice_auth, path)).status_code == 404
    assert (await _call(client, "GET", lead_auth, path)).json()["status"] == "skipped"

    # The same skip again writes nothing.
    r = await _exception(client, lead_auth, meeting, "2026-11-19", {"action": "skip"})
    assert r.status_code == 200, r.text
    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "skip"]
    assert changes[1].occurrence_date == date(2026, 11, 19)
    assert changes[1].payload_json == {
        "from_start": "2026-11-19T17:00:00Z",
        "to_start": None,
        "duration_min": 60,
        "was": None,
    }


@pytest.mark.parametrize(
    ("day", "body", "code"),
    [
        ("2026-11-20", {"action": "skip"}, "unknown_occurrence"),  # a Friday
        ("2026-10-29", {"action": "skip"}, "unknown_occurrence"),  # before the first
        ("junk", {"action": "skip"}, "unknown_occurrence"),
        ("2026-02-30", {"action": "skip"}, "unknown_occurrence"),
        ("2026-11-12", {"action": "cancel"}, "invalid_occurrence_move"),
        ("2026-11-12", {}, "invalid_occurrence_move"),
        (
            "2026-11-12",
            {"action": "skip", "start_local": "2026-11-13T20:00"},
            "invalid_occurrence_move",
        ),
        ("2026-11-12", {"action": "move"}, "invalid_occurrence_move"),
        ("2026-11-12", {"action": "move", "start_local": "junk"}, "invalid_occurrence_move"),
        (
            "2026-11-12",
            {"action": "move", "start_local": "2026-11-13 20:00"},
            "invalid_occurrence_move",
        ),
        # In the past (the clock is at 2026-11-09 12:00 Moscow).
        (
            "2026-11-12",
            {"action": "move", "start_local": "2026-11-08T20:00"},
            "invalid_occurrence_move",
        ),
        # Another occurrence's start.
        (
            "2026-11-12",
            {"action": "move", "start_local": "2026-11-26T20:00"},
            "invalid_occurrence_move",
        ),
        (
            "2026-11-12",
            {"action": "move", "start_local": "2026-11-13T20:00", "duration_min": 4},
            "invalid_meeting_duration",
        ),
    ],
)
async def test_an_exception_is_refused_with_its_code(client, lead, login, day, body, code):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, day, body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code
    assert await _count(MeetingException) == 0
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({"action": "hide"}, "malformed"),
        ({"action": "skip", "start_local": "2026-11-13T20:00"}, "malformed"),
        ({"action": "move"}, "malformed"),
        ({"action": "move", "start_local": "2026-11-13 20:00"}, "malformed"),
        ({"action": "move", "start_local": "2101-01-01T20:00"}, "malformed"),
        ({"action": "move", "start_local": "2026-11-08T20:00"}, "past"),
        ({"action": "move", "start_local": "2026-11-26T20:00"}, "collision"),
    ],
)
async def test_a_refused_move_says_why(client, lead, login, body, reason):
    """`invalid_occurrence_move` carries `reason` (malformed | past | collision) so the UI can
    word it (ui-features WR-04)."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-12", body)
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["reason"]) == ("invalid_occurrence_move", reason)


async def test_a_started_occurrence_can_no_longer_change(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-19", {"action": "skip"})
    assert r.status_code == 200, r.text
    five_past = datetime(2026, 11, 12, 17, 5, tzinfo=UTC)  # 20:05 Moscow
    (late_auth,) = await _auths(client, login, lead, at=five_past)
    for body in ({"action": "skip"}, {"action": "move", "start_local": "2026-11-13T20:00"}):
        r = await _exception(client, late_auth, meeting, "2026-11-12", body, at=five_past)
        assert r.status_code == 409, r.text
        assert r.json()["code"] == "occurrence_past"
    # Nothing to restore on 11-12; the skip of 11-19 is still in the future and restores.
    r = await _call(
        client, "DELETE", late_auth, _exception_path(meeting, "2026-11-12"), at=five_past
    )
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    after_19 = datetime(2026, 11, 19, 18, 0, tzinfo=UTC)
    (later_auth,) = await _auths(client, login, lead, at=after_19)
    r = await _call(
        client, "DELETE", later_auth, _exception_path(meeting, "2026-11-19"), at=after_19
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "occurrence_past"
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-19"))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"


async def test_a_move_whose_original_start_has_passed_cannot_be_restored(client, lead, login):
    """R1 WR-03: moved from Thu 12 Nov to Sat 14 Nov; on Fri 13 Nov a restore would put a call
    back at a start that has passed (a "held" call that never took place), so it is 409
    `occurrence_past`, like the equivalent move back. Before the 12th it still restores."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    move = {"action": "move", "start_local": "2026-11-14T20:00"}
    assert (await _exception(client, lead_auth, meeting, "2026-11-12", move)).status_code == 200
    friday = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)
    (friday_auth,) = await _auths(client, login, lead, at=friday)
    path = _exception_path(meeting, "2026-11-12")
    r = await _call(client, "DELETE", friday_auth, path, at=friday)
    assert (r.status_code, r.json()["code"]) == (409, "occurrence_past")
    back = {"action": "move", "start_local": "2026-11-12T20:00"}
    r = await _exception(client, friday_auth, meeting, "2026-11-12", back, at=friday)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_occurrence_move")
    assert await _count(MeetingException) == 1
    assert [c.kind for c in await _changes(meeting["id"])] == ["create", "move"]

    r = await _call(client, "DELETE", lead_auth, path)  # Monday the 9th: still ahead
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"


async def _row(meeting: dict, day: date) -> tuple[str, str | None, int | None]:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(MeetingException).where(
                    MeetingException.meeting_id == meeting["id"],
                    MeetingException.occurrence_date == day,
                )
            )
        ).scalar_one()
        return row.action, row.start_local, row.duration_min


MOVED_TO_SATURDAY = {"action": "move", "start_local": "2026-11-14T20:00", "duration_min": 45}


async def test_a_skipped_move_restores_to_the_moved_time(client, lead, login):
    """R3 WR-01: a skip of a moved occurrence keeps the move's time and duration, the skipped
    occurrence sits there, and a restore brings the move back (not the original time)."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    assert (
        await _exception(client, lead_auth, meeting, "2026-11-12", MOVED_TO_SATURDAY)
    ).status_code == 200
    r = await _exception(client, lead_auth, meeting, "2026-11-12", {"action": "skip"})
    assert r.status_code == 200, r.text
    skipped = r.json()
    assert (skipped["status"], skipped["start"], skipped["end"]) == (
        "skipped",
        "2026-11-14T17:00:00Z",
        "2026-11-14T17:45:00Z",
    )
    assert await _row(meeting, date(2026, 11, 12)) == ("skip", "2026-11-14T20:00", 45)
    rows = (await _call(client, "GET", lead_auth, "/meetings", params=WINDOW)).json()
    assert [(row["occurrence_date"], row["status"], row["start"]) for row in rows] == [
        ("2026-11-12", "skipped", "2026-11-14T17:00:00Z"),
        ("2026-11-19", "scheduled", "2026-11-19T17:00:00Z"),
    ]

    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-12"))
    assert r.status_code == 200, r.text
    back = r.json()
    assert (back["status"], back["start"], back["end"], back["moved_from"]) == (
        "moved",
        "2026-11-14T17:00:00Z",
        "2026-11-14T17:45:00Z",
        "2026-11-12T17:00:00Z",
    )
    assert await _row(meeting, date(2026, 11, 12)) == ("move", "2026-11-14T20:00", 45)
    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "move", "skip", "restore"]
    assert changes[2].payload_json == {
        "from_start": "2026-11-14T17:00:00Z",
        "to_start": None,
        "duration_min": 45,
        "was": "move",
    }
    assert changes[3].payload_json == {
        "from_start": "2026-11-14T17:00:00Z",
        "to_start": "2026-11-14T17:00:00Z",
        "was": "skip",
    }
    # A second restore removes the move: the occurrence is back at the series' time.
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-12"))
    assert (r.status_code, r.json()["status"], r.json()["start"]) == (
        200,
        "scheduled",
        "2026-11-12T17:00:00Z",
    )


async def test_a_moved_occurrence_is_judged_by_its_moved_start(client, lead, login):
    """R3 WR-01: on Fri 13 Nov the original start (Thu 12 Nov) has passed but the moved one (Sat
    14 Nov) is ahead: the skip, its restore (back to the move) and a move all work. Once the
    moved start has passed, each is 409 `occurrence_past`."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    assert (
        await _exception(client, lead_auth, meeting, "2026-11-12", MOVED_TO_SATURDAY)
    ).status_code == 200
    friday = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)
    (friday_auth,) = await _auths(client, login, lead, at=friday)
    path = _exception_path(meeting, "2026-11-12")

    r = await _exception(client, friday_auth, meeting, "2026-11-12", {"action": "skip"}, at=friday)
    assert (r.status_code, r.json()["status"], r.json()["start"]) == (
        200,
        "skipped",
        "2026-11-14T17:00:00Z",
    )
    r = await _call(client, "DELETE", friday_auth, path, at=friday)
    assert (r.status_code, r.json()["status"], r.json()["start"]) == (
        200,
        "moved",
        "2026-11-14T17:00:00Z",
    )
    later = {"action": "move", "start_local": "2026-11-14T21:00"}
    r = await _exception(client, friday_auth, meeting, "2026-11-12", later, at=friday)
    assert (r.status_code, r.json()["start"]) == (200, "2026-11-14T18:00:00Z")
    r = await _exception(client, friday_auth, meeting, "2026-11-12", {"action": "skip"}, at=friday)
    assert r.status_code == 200, r.text

    # Sat 14 Nov 21:05 Moscow: the (skipped) moved start has passed.
    started = datetime(2026, 11, 14, 18, 5, tzinfo=UTC)
    (late_auth,) = await _auths(client, login, lead, at=started)
    r = await _call(client, "DELETE", late_auth, path, at=started)
    assert (r.status_code, r.json()["code"]) == (409, "occurrence_past")
    for body in ({"action": "skip"}, {"action": "move", "start_local": "2026-11-15T20:00"}):
        r = await _exception(client, late_auth, meeting, "2026-11-12", body, at=started)
        assert (r.status_code, r.json()["code"]) == (409, "occurrence_past")
    assert await _row(meeting, date(2026, 11, 12)) == ("skip", "2026-11-14T21:00", None)


async def test_a_skipped_move_restored_onto_another_call_is_refused(client, lead, login):
    """R3 WR-01: while 12 Nov's move to 14 Nov 20:00 is skipped, 19 Nov is moved to that time;
    a restore of 12 Nov would put two calls there, so it is 422 `collision`."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    move = {"action": "move", "start_local": "2026-11-14T20:00"}
    assert (await _exception(client, lead_auth, meeting, "2026-11-12", move)).status_code == 200
    skip = {"action": "skip"}
    assert (await _exception(client, lead_auth, meeting, "2026-11-12", skip)).status_code == 200
    assert (await _exception(client, lead_auth, meeting, "2026-11-19", move)).status_code == 200
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-12"))
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["reason"]) == ("invalid_occurrence_move", "collision")
    assert await _row(meeting, date(2026, 11, 12)) == ("skip", "2026-11-14T20:00", None)


@pytest.mark.parametrize("first", ["move", "skip"])
async def test_a_restore_onto_a_slot_another_call_took_is_refused(client, lead, login, first):
    """R4 WR-01: 12 Nov is moved away (or skipped), then 19 Nov is moved onto 12 Nov 20:00;
    restoring 12 Nov would put two calls at one start, so it is 422 `collision`, like the
    PUT move-back, and the exception row stays."""
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    away = (
        {"action": "move", "start_local": "2026-11-14T20:00"}
        if first == "move"
        else {"action": "skip"}
    )
    assert (await _exception(client, lead_auth, meeting, "2026-11-12", away)).status_code == 200
    onto = {"action": "move", "start_local": "2026-11-12T20:00"}
    assert (await _exception(client, lead_auth, meeting, "2026-11-19", onto)).status_code == 200
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-12"))
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["reason"]) == ("invalid_occurrence_move", "collision")
    rows = (await _call(client, "GET", lead_auth, "/meetings", params=WINDOW)).json()
    starts = [x["start"] for x in rows if x["status"] != "skipped"]
    assert len(starts) == len(set(starts))


async def test_restore_needs_an_exception_on_a_series_date(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-12"))
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await _call(client, "DELETE", lead_auth, _exception_path(meeting, "2026-11-13"))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "unknown_occurrence"
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]


async def test_a_move_back_to_the_original_time_is_a_restore(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    back = {"action": "move", "start_local": "2026-11-12T20:00"}
    # No exception yet: moving it to where it is writes nothing.
    r = await _exception(client, lead_auth, meeting, "2026-11-12", back)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"
    assert [c.kind for c in await _changes(meeting["id"])] == ["create"]

    moved = {"action": "move", "start_local": "2026-11-13T21:00", "duration_min": 30}
    r = await _exception(client, lead_auth, meeting, "2026-11-12", moved)
    assert r.json()["end"] == "2026-11-13T18:30:00Z"
    r = await _exception(client, lead_auth, meeting, "2026-11-12", moved)  # the same again
    assert r.status_code == 200, r.text
    # The original time with a different length is still a move.
    r = await _exception(client, lead_auth, meeting, "2026-11-12", back | {"duration_min": 90})
    assert r.json()["status"] == "moved"
    assert r.json()["end"] == "2026-11-12T18:30:00Z"
    r = await _exception(client, lead_auth, meeting, "2026-11-12", back)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"
    assert await _count(MeetingException) == 0
    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "move", "move", "restore"]
    assert changes[1].payload_json == {
        "from_start": "2026-11-12T17:00:00Z",
        "to_start": "2026-11-13T18:00:00Z",
        "duration_min": 30,
        "was": None,
    }
    assert changes[3].payload_json == {
        "from_start": "2026-11-12T17:00:00Z",
        "to_start": "2026-11-12T17:00:00Z",
        "was": "move",
    }
    row = (await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)).json()[0]
    assert (row["status"], row["moved_from"]) == ("scheduled", None)


async def test_a_skipped_occurrence_frees_its_start_for_a_move(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-26", {"action": "skip"})
    assert r.status_code == 200, r.text
    r = await _exception(
        client,
        lead_auth,
        meeting,
        "2026-11-19",
        {"action": "move", "start_local": "2026-11-26T20:00"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["start"] == "2026-11-26T17:00:00Z"
    # A moved occurrence's new start is taken too.
    r = await _exception(
        client,
        lead_auth,
        meeting,
        "2026-11-12",
        {"action": "move", "start_local": "2026-11-26T20:00"},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_occurrence_move"


async def test_a_move_across_the_dst_change_keeps_the_wall_time(client, lead, alice, login):
    oct_10 = datetime(2026, 10, 10, 9, 0, tzinfo=UTC)
    lead_auth, alice_auth = await _auths(client, login, lead, alice, at=oct_10)
    berlin = THURSDAY_SYNC | {"tz": "Europe/Berlin", "start_local": "2026-10-15T20:00"}
    meeting = await _make(client, lead_auth, berlin, at=oct_10)
    r = await _exception(
        client,
        lead_auth,
        meeting,
        "2026-10-22",
        {"action": "move", "start_local": "2026-10-26T20:00"},
        at=oct_10,
    )
    assert r.status_code == 200, r.text
    assert r.json()["start"] == "2026-10-26T19:00:00Z"
    rows = (
        await _call(
            client,
            "GET",
            alice_auth,
            "/meetings",
            params={"from": "2026-10-20", "to": "2026-10-27"},
            at=oct_10,
        )
    ).json()
    assert [(row["occurrence_date"], row["start"], row["moved_from"]) for row in rows] == [
        ("2026-10-22", "2026-10-26T19:00:00Z", "2026-10-22T18:00:00Z")
    ]


async def test_a_member_never_cancels_skips_or_restores(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _exception(client, lead_auth, meeting, "2026-11-19", {"action": "skip"})
    assert r.status_code == 200, r.text
    attempts = [
        ("POST", f"/meetings/{meeting['id']}/cancel", {}),
        ("PUT", _exception_path(meeting, "2026-11-12"), {"action": "skip"}),
        ("PUT", _exception_path(meeting, "junk"), {"action": "nope"}),
        ("DELETE", _exception_path(meeting, "2026-11-19"), None),
    ]
    for method, path, body in attempts:
        r = await _call(client, method, alice_auth, path, json=body)
        assert r.status_code == 403, (method, path, r.text)
        assert r.json()["code"] == "forbidden"
    assert [c.kind for c in await _changes(meeting["id"])] == ["create", "skip"]
    assert (await _stored(meeting["id"])).cancelled_at is None
