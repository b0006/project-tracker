"""RSVP and the per-user meeting switches over REST (CAL-04, CAL-05; D-18, D-23, D-35, A6).

An attendee answers Going, Maybe or Can't (with an optional reason) for one occurrence keyed by
its original date, and everyone who sees the meeting sees who is coming. Every change of an
answer writes one `rsvp` row to `meeting_changes` (the organizer's alert source).

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import MeetingChange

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


async def _rsvp_changes(meeting_id: int) -> list[MeetingChange]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(MeetingChange)
            .where(MeetingChange.meeting_id == meeting_id, MeetingChange.kind == "rsvp")
            .order_by(MeetingChange.id)
        )
        return list(rows.scalars())


def _rsvp_path(meeting: dict | int, day: str) -> str:
    meeting_id = meeting if isinstance(meeting, int) else meeting["id"]
    return f"/meetings/{meeting_id}/occurrences/{day}/rsvp"


async def test_tracer_attendee_answers_going_lead_sees_who_is_coming(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")

    r = await _call(client, "PUT", alice_auth, path, json={"response": "going"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["occurrence_date"] == "2026-11-12"
    assert body["my_rsvp"] == "going"
    assert body["rsvp_counts"] == {"going": 1, "maybe": 0, "cant": 0, "none": 1}

    r = await _call(
        client, "GET", lead_auth, "/meetings/{}/occurrences/2026-11-12".format(meeting["id"])
    )
    assert r.status_code == 200, r.text
    answers = {a["user"]["id"]: (a["response"], a["reason"]) for a in r.json()["attendees"]}
    assert answers == {alice.id: ("going", None), lead.id: (None, None)}
    assert r.json()["my_rsvp"] is None

    changes = await _rsvp_changes(meeting["id"])
    assert [(c.actor_id, c.occurrence_date, c.payload_json) for c in changes] == [
        (alice.id, date(2026, 11, 12), {"user_id": alice.id, "from": None, "to": "going"})
    ]

    r = await _call(client, "DELETE", alice_auth, path)
    assert r.status_code == 200, r.text
    assert r.json()["my_rsvp"] is None
    assert r.json()["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}
    changes = await _rsvp_changes(meeting["id"])
    assert [c.payload_json for c in changes][1:] == [
        {"user_id": alice.id, "from": "going", "to": None}
    ]


# ── The rules: who answers, which occurrence, which answer (D-18, D-35, A6) ──────────────────


def _one_on_one(*ids: int) -> dict:
    return dict(
        THURSDAY_SYNC,
        title="1:1",
        kind="one_on_one",
        audience="selected",
        attendee_ids=list(ids),
    )


def _expect(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def test_a_stranger_gets_not_found_and_an_uninvited_lead_not_an_attendee(
    client, lead, alice, bob, login
):
    lead_auth, alice_auth, bob_auth = await _auths(client, login, lead, alice, bob)
    one_on_one = await _make(client, lead_auth, _one_on_one(lead.id, bob.id))
    without_lead = await _make(client, lead_auth, _one_on_one(bob.id))

    for method in ("PUT", "DELETE"):
        r = await _call(
            client,
            method,
            alice_auth,
            _rsvp_path(one_on_one, "2026-11-12"),
            json={"response": "going"},
        )
        _expect(r, 404, "not_found")
        # A meeting that does not exist answers the same.
        r = await _call(
            client,
            method,
            alice_auth,
            _rsvp_path(999_999, "2026-11-12"),
            json={"response": "going"},
        )
        _expect(r, 404, "not_found")
        r = await _call(
            client,
            method,
            lead_auth,
            _rsvp_path(without_lead, "2026-11-12"),
            json={"response": "going"},
        )
        _expect(r, 409, "not_an_attendee")

    # The invited people answer.
    r = await _call(
        client, "PUT", bob_auth, _rsvp_path(one_on_one, "2026-11-12"), json={"response": "maybe"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["my_rsvp"] == "maybe"
    r = await _call(
        client, "PUT", lead_auth, _rsvp_path(one_on_one, "2026-11-12"), json={"response": "going"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["rsvp_counts"] == {"going": 1, "maybe": 1, "cant": 0, "none": 0}
    assert len(await _rsvp_changes(one_on_one["id"])) == 2
    assert await _rsvp_changes(without_lead["id"]) == []


async def test_a_cancelled_series_refuses_answers(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _call(
        client, "PUT", alice_auth, _rsvp_path(meeting, "2026-11-12"), json={"response": "going"}
    )
    assert r.status_code == 200, r.text
    r = await _call(client, "POST", lead_auth, f"/meetings/{meeting['id']}/cancel")
    assert r.status_code == 200, r.text

    for method in ("PUT", "DELETE"):
        r = await _call(
            client, method, alice_auth, _rsvp_path(meeting, "2026-11-12"), json={"response": "cant"}
        )
        _expect(r, 409, "meeting_cancelled")
    # The cancel comes before the body and the date checks.
    r = await _call(
        client, "PUT", alice_auth, _rsvp_path(meeting, "2026-11-13"), json={"response": "yes"}
    )
    _expect(r, 409, "meeting_cancelled")
    assert len(await _rsvp_changes(meeting["id"])) == 1


@pytest.mark.parametrize("day", ["2026-11-19", "2026-11-13", "2026-11-1", "2026-13-01", "nope"])
async def test_only_a_date_of_the_series_can_be_answered(client, lead, alice, login, day):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _call(
        client,
        "PUT",
        lead_auth,
        f"/meetings/{meeting['id']}/occurrences/2026-11-19/exception",
        json={"action": "skip"},
    )
    assert r.status_code == 200, r.text

    for auth in (alice_auth, lead_auth):
        for method in ("PUT", "DELETE"):
            r = await _call(
                client, method, auth, _rsvp_path(meeting, day), json={"response": "going"}
            )
            _expect(r, 422, "unknown_occurrence")
    assert await _rsvp_changes(meeting["id"]) == []


@pytest.mark.parametrize(
    ("at", "status"),
    [
        (datetime(2026, 11, 12, 18, 1, tzinfo=UTC), 409),  # ended a minute ago
        (datetime(2026, 11, 12, 18, 0, tzinfo=UTC), 409),  # ends right now
        (datetime(2026, 11, 12, 17, 59, tzinfo=UTC), 200),  # the last minute
        (datetime(2026, 11, 12, 17, 10, tzinfo=UTC), 200),  # started 10 minutes ago
    ],
)
async def test_an_ended_occurrence_refuses_and_an_in_progress_one_answers(
    client, lead, alice, login, at, status
):
    (lead_auth,) = await _auths(client, login, lead)
    (alice_auth,) = await _auths(client, login, alice, at=at)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")
    r = await _call(client, "PUT", alice_auth, path, at=at, json={"response": "cant"})
    if status == 409:
        _expect(r, 409, "occurrence_past")
        _expect(await _call(client, "DELETE", alice_auth, path, at=at), 409, "occurrence_past")
        # The past check comes before the body.
        r = await _call(client, "PUT", alice_auth, path, at=at, json={"response": "yes"})
        _expect(r, 409, "occurrence_past")
        assert await _rsvp_changes(meeting["id"]) == []
    else:
        assert r.status_code == 200, r.text
        assert r.json()["my_rsvp"] == "cant"
        r = await _call(client, "DELETE", alice_auth, path, at=at)
        assert r.status_code == 200, r.text
        assert r.json()["my_rsvp"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"response": "yes"},
        {"response": None},
        {},
        {"response": "Going"},
        {"response": "going", "reason": "x" * 301},
        {"response": "cant", "reason": "  " + "x" * 301 + "  "},
    ],
)
async def test_an_answer_outside_the_rules_is_invalid_rsvp(client, lead, alice, login, body):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _call(client, "PUT", alice_auth, _rsvp_path(meeting, "2026-11-12"), json=body)
    _expect(r, 422, "invalid_rsvp")
    assert await _rsvp_changes(meeting["id"]) == []


async def test_an_over_long_reason_is_invalid_rsvp_not_invalid_input(client, lead, alice, login):
    """R1 IN-01: no schema cap pre-empts the service's `invalid_rsvp`."""
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")
    for body in ({"response": "cant", "reason": "x" * 1500}, {"response": "r" * 80}):
        r = await _call(client, "PUT", alice_auth, path, json=body)
        assert (r.status_code, r.json()["code"]) == (422, "invalid_rsvp"), body


async def test_the_reason_is_trimmed_and_capped(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")
    detail = f"/meetings/{meeting['id']}/occurrences/2026-11-12"

    async def alice_reason() -> str | None:
        rows = (await _call(client, "GET", lead_auth, detail)).json()["attendees"]
        return next(a["reason"] for a in rows if a["user"]["id"] == alice.id)

    r = await _call(client, "PUT", alice_auth, path, json={"response": "cant", "reason": "   "})
    assert r.status_code == 200, r.text
    assert await alice_reason() is None

    kept = "y" * 300
    r = await _call(client, "PUT", alice_auth, path, json={"response": "cant", "reason": kept})
    assert r.status_code == 200, r.text
    assert await alice_reason() == kept

    r = await _call(
        client, "PUT", alice_auth, path, json={"response": "cant", "reason": "  Dentist  "}
    )
    assert r.status_code == 200, r.text
    assert await alice_reason() == "Dentist"


async def test_a_reason_left_out_is_kept_and_null_or_blank_clears_it(client, lead, alice, login):
    """R1 WR-01: re-sending an answer without `reason` (a list row's Maybe) keeps the stored one;
    an explicit null (Going) or "" clears it. List rows carry `my_reason`, the caller's own."""
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")
    detail = f"/meetings/{meeting['id']}/occurrences/2026-11-12"

    async def answer(body: dict) -> tuple[str | None, str | None]:
        r = await _call(client, "PUT", alice_auth, path, json=body)
        assert r.status_code == 200, r.text
        assert r.json()["my_reason"] == next(
            a["reason"] for a in r.json()["attendees"] if a["user"]["id"] == alice.id
        )
        rows = (await _call(client, "GET", alice_auth, "/meetings")).json()
        row = next(x for x in rows if x["occurrence_date"] == "2026-11-12")
        return row["my_rsvp"], row["my_reason"]

    assert await answer({"response": "cant", "reason": "may be late"}) == ("cant", "may be late")
    assert await answer({"response": "maybe"}) == ("maybe", "may be late")
    assert await answer({"response": "cant"}) == ("cant", "may be late")
    assert await answer({"response": "going", "reason": None}) == ("going", None)
    assert await answer({"response": "maybe", "reason": "train"}) == ("maybe", "train")
    assert await answer({"response": "maybe", "reason": ""}) == ("maybe", None)
    # Another person's reason never shows as `my_reason` on the lead's rows.
    lead_rows = (await _call(client, "GET", lead_auth, "/meetings")).json()
    assert {r["my_reason"] for r in lead_rows} == {None}
    assert (await _call(client, "GET", lead_auth, detail)).json()["my_reason"] is None


async def test_only_a_changed_answer_writes_a_change_row(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    first = _rsvp_path(meeting, "2026-11-12")
    second = _rsvp_path(meeting, "2026-11-19")

    for reason in ("Dentist", "Dentist, sorry", "Dentist, sorry"):
        r = await _call(
            client, "PUT", alice_auth, first, json={"response": "cant", "reason": reason}
        )
        assert r.status_code == 200, r.text
    changes = await _rsvp_changes(meeting["id"])
    assert [c.payload_json for c in changes] == [{"user_id": alice.id, "from": None, "to": "cant"}]
    detail = (
        await _call(client, "GET", lead_auth, f"/meetings/{meeting['id']}/occurrences/2026-11-12")
    ).json()
    assert {a["user"]["id"]: a["reason"] for a in detail["attendees"]}[alice.id] == "Dentist, sorry"

    for response in ("going", "cant", "going"):
        r = await _call(client, "PUT", alice_auth, second, json={"response": response})
        assert r.status_code == 200, r.text
    changes = [
        c for c in await _rsvp_changes(meeting["id"]) if c.occurrence_date == date(2026, 11, 19)
    ]
    assert [(c.actor_id, c.payload_json["from"], c.payload_json["to"]) for c in changes] == [
        (alice.id, None, "going"),
        (alice.id, "going", "cant"),
        (alice.id, "cant", "going"),
    ]

    # Clearing nothing writes nothing; clearing an answer writes one row.
    r = await _call(client, "DELETE", lead_auth, first)
    assert r.status_code == 200, r.text
    assert len(await _rsvp_changes(meeting["id"])) == 4
    r = await _call(client, "DELETE", alice_auth, first)
    assert r.status_code == 200, r.text
    assert (await _rsvp_changes(meeting["id"]))[-1].payload_json == {
        "user_id": alice.id,
        "from": "cant",
        "to": None,
    }


async def test_a_moved_occurrence_keeps_its_answers(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")
    r = await _call(client, "PUT", alice_auth, path, json={"response": "going"})
    assert r.status_code == 200, r.text

    r = await _call(
        client,
        "PUT",
        lead_auth,
        f"/meetings/{meeting['id']}/occurrences/2026-11-12/exception",
        json={"action": "move", "start_local": "2026-11-10T20:00"},
    )
    assert r.status_code == 200, r.text
    rows = {
        row["occurrence_date"]: row
        for row in (
            await _call(
                client,
                "GET",
                alice_auth,
                "/meetings",
                params={"from": "2026-11-09", "to": "2026-11-20"},
            )
        ).json()
    }
    assert rows["2026-11-12"]["status"] == "moved"
    assert rows["2026-11-12"]["my_rsvp"] == "going"
    assert rows["2026-11-12"]["rsvp_counts"]["going"] == 1

    # The moved call is answered under its original date, never its new one.
    r = await _call(client, "PUT", alice_auth, path, json={"response": "maybe"})
    assert r.status_code == 200, r.text
    assert r.json()["my_rsvp"] == "maybe"
    r = await _call(
        client, "PUT", alice_auth, _rsvp_path(meeting, "2026-11-10"), json={"response": "going"}
    )
    _expect(r, 422, "unknown_occurrence")

    # It is over when the moved call ends (Nov 10, 18:00Z), not the original (Nov 12).
    late = datetime(2026, 11, 10, 18, 30, tzinfo=UTC)
    (alice_late,) = await _auths(client, login, alice, at=late)
    r = await _call(client, "PUT", alice_late, path, at=late, json={"response": "going"})
    _expect(r, 409, "occurrence_past")


async def test_nobody_answers_for_someone_else(client, lead, alice, bob, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    r = await _call(
        client,
        "PUT",
        alice_auth,
        _rsvp_path(meeting, "2026-11-12"),
        json={"response": "going", "user_id": bob.id},
    )
    _expect(r, 422, "invalid_input")
    assert await _rsvp_changes(meeting["id"]) == []


# ── The per-user reminder switches (D-23, U41) ───────────────────────────────────────────────

DEFAULT_PREFS = {
    "remind_24h": True,
    "remind_15m": True,
    "quiet_bypass": True,
    "quiet_hours": "22-09",
}


async def test_a_fresh_user_has_every_reminder_on(client, alice, login, monkeypatch):
    monkeypatch.setattr("src.core.config.settings.TELEGRAM_QUIET_HOURS", "22-09")
    (auth,) = await _auths(client, login, alice)
    r = await _call(client, "GET", auth, "/meetings/prefs")
    assert r.status_code == 200, r.text
    assert r.json() == DEFAULT_PREFS

    monkeypatch.setattr("src.core.config.settings.TELEGRAM_QUIET_HOURS", "")
    r = await _call(client, "GET", auth, "/meetings/prefs")
    assert r.json()["quiet_hours"] is None


async def test_a_user_turns_one_reminder_off(client, alice, bob, login, monkeypatch):
    monkeypatch.setattr("src.core.config.settings.TELEGRAM_QUIET_HOURS", "22-09")
    alice_auth, bob_auth = await _auths(client, login, alice, bob)
    r = await _call(client, "PUT", alice_auth, "/meetings/prefs", json={"remind_15m": False})
    assert r.status_code == 200, r.text
    assert r.json() == dict(DEFAULT_PREFS, remind_15m=False)
    r = await _call(
        client,
        "PUT",
        alice_auth,
        "/meetings/prefs",
        json={"remind_24h": False, "quiet_bypass": False},
    )
    assert r.json() == dict(DEFAULT_PREFS, remind_24h=False, remind_15m=False, quiet_bypass=False)
    r = await _call(client, "GET", alice_auth, "/meetings/prefs")
    assert r.json() == dict(DEFAULT_PREFS, remind_24h=False, remind_15m=False, quiet_bypass=False)
    # Only the caller's own switches change.
    assert (await _call(client, "GET", bob_auth, "/meetings/prefs")).json() == DEFAULT_PREFS


@pytest.mark.parametrize(
    "body",
    [{}, {"remind_24h": "no"}, {"remind_24h": 1}, {"remind_15m": None}, {"other": True}, []],
)
async def test_a_prefs_change_outside_the_rules_is_invalid_input(client, alice, login, body):
    (auth,) = await _auths(client, login, alice)
    r = await _call(client, "PUT", auth, "/meetings/prefs", json=body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"
    r = await _call(client, "GET", auth, "/meetings/prefs")
    assert [r.json()[k] for k in ("remind_24h", "remind_15m", "quiet_bypass")] == [True] * 3


async def test_auth_me_carries_the_prefs_and_other_rows_do_not(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    r = await _call(client, "PUT", alice_auth, "/meetings/prefs", json={"remind_24h": False})
    assert r.status_code == 200, r.text
    prefs = r.json()
    me = (await _call(client, "GET", alice_auth, "/auth/me")).json()
    assert me["meeting_prefs"] == prefs
    rows = (await _call(client, "GET", lead_auth, "/users")).json()
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert rows and all(row["meeting_prefs"] is None for row in rows)


async def test_prefs_is_never_read_as_a_meeting_id(client, lead, login):
    (auth,) = await _auths(client, login, lead)
    await _make(client, auth)
    for method, body in (("GET", None), ("PUT", {"remind_24h": True})):
        r = await _call(client, method, auth, "/meetings/prefs", **({"json": body} if body else {}))
        assert r.status_code == 200, r.text
        assert set(r.json()) == set(DEFAULT_PREFS)
