"""The D-09 meeting sweep (07-08): a meeting leaves no trace for someone outside it.

One hidden fixture: a `selected` 1:1 of the lead and bob whose `doc_path` names a lead-only Docs
page, plus a `team` meeting with the same lead-only `doc_path`. For alice, a member outside the
1:1, every meeting read and RSVP path answers like a meeting that does not exist: no list row,
the same 404 `not_found` body as a never-created id on the series, the occurrence and the RSVP
PUT and DELETE. The lead-only page's path is null for her on the team meeting (A20). bob sees
the 1:1 everywhere; the lead sees both meetings and both `doc_path`s (D-09, D-32).

The notes (07-09): the 1:1's notes page is lead-only (A3), so its `notes_path` is null for every
non-lead on every read, bob (the attendee) included, and the page itself answers him and alice
like a page that does not exist; creating notes is lead-only, refused before any lookup.

A new meeting read path gets a case here (later plans add MCP, the ICS feed and the bell; the bell's notify-job case is 07-12's), like
`test_docs_visibility.py` for Docs.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Notification, User
from src.services import docs_service, meeting_notify_service, meeting_service, notification_service

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow
API = "/api/v1"
DOC = "lead/one-on-one-bob"
DAY = "2026-11-12"
MISSING_ID = 987_654
WINDOW = {"from": "2026-11-09", "to": "2026-11-20"}

SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "doc_path": DOC,
}


def _travel():
    return time_machine.travel(NOV_9, tick=False)


async def _call(client, method: str, auth, path: str, **kwargs):
    with _travel():
        return await client.request(method, f"{API}{path}", headers=auth, **kwargs)


@pytest.fixture
async def hidden(client, lead, alice, bob, login) -> dict:
    """The lead-only page, the 1:1 of the lead and bob and the team meeting, both naming it,
    and a sign-in for each of the three."""
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        await docs_service.create_page(
            db,
            actor=actor,
            path=DOC,
            title="1:1 with Bob",
            body_md="# 1:1 with Bob\n\nPrivate.\n",
            visibility="lead",
        )
        await db.commit()
    with _travel():
        auths = {u.username: await login(client, u.username) for u in (lead, alice, bob)}
        one_on_one = await client.post(
            f"{API}/meetings",
            headers=auths[lead.username],
            json=dict(
                SYNC,
                title="1:1 Bob",
                kind="one_on_one",
                audience="selected",
                attendee_ids=[lead.id, bob.id],
            ),
        )
        team = await client.post(f"{API}/meetings", headers=auths[lead.username], json=SYNC)
    assert one_on_one.status_code == 201, one_on_one.text
    assert team.status_code == 201, team.text
    return {
        "one_on_one": one_on_one.json()["id"],
        "team": team.json()["id"],
        "lead": auths[lead.username],
        "alice": auths[alice.username],
        "bob": auths[bob.username],
    }


async def _listed(client, auth) -> dict[int, dict]:
    r = await _call(client, "GET", auth, "/meetings", params=WINDOW)
    assert r.status_code == 200, r.text
    return {row["meeting_id"]: row for row in r.json() if row["occurrence_date"] == DAY}


async def test_the_list_leaves_the_hidden_meeting_out(client, hidden):
    rows = await _listed(client, hidden["alice"])
    assert set(rows) == {hidden["team"]}
    assert set(await _listed(client, hidden["bob"])) == {hidden["one_on_one"], hidden["team"]}
    assert set(await _listed(client, hidden["lead"])) == {hidden["one_on_one"], hidden["team"]}


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("GET", f"/occurrences/{DAY}", None),
        ("PUT", f"/occurrences/{DAY}/rsvp", {"response": "going"}),
        ("DELETE", f"/occurrences/{DAY}/rsvp", None),
    ],
)
async def test_every_path_answers_the_hidden_meeting_like_a_missing_one(
    client, hidden, method, suffix, body
):
    kwargs = {"json": body} if body is not None else {}
    hidden_r = await _call(
        client, method, hidden["alice"], f"/meetings/{hidden['one_on_one']}{suffix}", **kwargs
    )
    missing_r = await _call(
        client, method, hidden["alice"], f"/meetings/{MISSING_ID}{suffix}", **kwargs
    )
    assert hidden_r.status_code == 404, hidden_r.text
    assert hidden_r.json()["code"] == "not_found"
    assert hidden_r.json() == missing_r.json()


async def test_the_people_in_the_1_1_see_it_everywhere(client, hidden):
    meeting = hidden["one_on_one"]
    for who in ("bob", "lead"):
        auth = hidden[who]
        r = await _call(client, "GET", auth, f"/meetings/{meeting}")
        assert r.status_code == 200, r.text
        r = await _call(client, "GET", auth, f"/meetings/{meeting}/occurrences/{DAY}")
        assert r.status_code == 200, r.text
        r = await _call(
            client,
            "PUT",
            auth,
            f"/meetings/{meeting}/occurrences/{DAY}/rsvp",
            json={"response": "going"},
        )
        assert r.status_code == 200, r.text
        r = await _call(client, "DELETE", auth, f"/meetings/{meeting}/occurrences/{DAY}/rsvp")
        assert r.status_code == 200, r.text


async def test_a_lead_only_doc_path_is_null_for_members(client, hidden):
    team = hidden["team"]
    for who in ("alice", "bob"):
        auth = hidden[who]
        assert (await _listed(client, auth))[team]["doc_path"] is None
        r = await _call(client, "GET", auth, f"/meetings/{team}")
        assert r.status_code == 200, r.text
        assert r.json()["doc_path"] is None
        assert all(o["doc_path"] is None for o in r.json()["next_occurrences"])
        r = await _call(client, "GET", auth, f"/meetings/{team}/occurrences/{DAY}")
        assert r.status_code == 200, r.text
        assert r.json()["doc_path"] is None
    r = await _call(client, "GET", hidden["bob"], f"/meetings/{hidden['one_on_one']}")
    assert r.json()["doc_path"] is None


async def test_the_lead_sees_both_meetings_and_both_doc_paths(client, hidden):
    rows = await _listed(client, hidden["lead"])
    assert {rows[hidden["one_on_one"]]["doc_path"], rows[hidden["team"]]["doc_path"]} == {DOC}
    for meeting in (hidden["one_on_one"], hidden["team"]):
        r = await _call(client, "GET", hidden["lead"], f"/meetings/{meeting}")
        assert r.status_code == 200, r.text
        assert r.json()["doc_path"] == DOC
        r = await _call(client, "GET", hidden["lead"], f"/meetings/{meeting}/occurrences/{DAY}")
        assert r.json()["doc_path"] == DOC


async def test_the_member_answer_on_the_hidden_meeting_writes_nothing(client, hidden):
    r = await _call(
        client,
        "PUT",
        hidden["alice"],
        f"/meetings/{hidden['one_on_one']}/occurrences/{DAY}/rsvp",
        json={"response": "going"},
    )
    assert r.status_code == 404, r.text
    r = await _call(
        client, "GET", hidden["lead"], f"/meetings/{hidden['one_on_one']}/occurrences/{DAY}"
    )
    assert r.json()["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}


NOTES = "meetings/2026-11-12-one-on-one-bob"


async def _with_notes(client, lead, hidden) -> None:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        await docs_service.create_page(
            db, actor=actor, path="meetings/template", title="Template", body_md="# Notes\n"
        )
        await db.commit()
    r = await _call(
        client, "POST", hidden["lead"], f"/meetings/{hidden['one_on_one']}/occurrences/{DAY}/notes"
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": NOTES, "created": True}


async def test_a_lead_only_notes_path_is_null_for_every_non_lead(client, lead, hidden):
    await _with_notes(client, lead, hidden)
    meeting = hidden["one_on_one"]
    bob = hidden["bob"]
    assert (await _listed(client, bob))[meeting]["notes_path"] is None
    r = await _call(client, "GET", bob, f"/meetings/{meeting}/occurrences/{DAY}")
    assert r.status_code == 200, r.text
    assert r.json()["notes_path"] is None
    r = await _call(client, "GET", bob, f"/meetings/{meeting}")
    assert all(o["notes_path"] is None for o in r.json()["next_occurrences"])
    for who in ("alice", "bob"):
        page = await _call(client, "GET", hidden[who], f"/docs/pages/by-path/{NOTES}")
        missing = await _call(client, "GET", hidden[who], "/docs/pages/by-path/meetings/nope")
        assert page.status_code == 404, page.text
        assert page.json() == missing.json()

    assert (await _listed(client, hidden["lead"]))[meeting]["notes_path"] == NOTES
    r = await _call(client, "GET", hidden["lead"], f"/meetings/{meeting}/occurrences/{DAY}")
    assert r.json()["notes_path"] == NOTES


async def test_a_member_creating_notes_on_the_hidden_meeting_learns_nothing(client, hidden):
    hidden_r = await _call(
        client, "POST", hidden["alice"], f"/meetings/{hidden['one_on_one']}/occurrences/{DAY}/notes"
    )
    missing_r = await _call(
        client, "POST", hidden["alice"], f"/meetings/{MISSING_ID}/occurrences/{DAY}/notes"
    )
    assert hidden_r.status_code == 403, hidden_r.text
    assert hidden_r.json() == missing_r.json()


# ── The bell (07-10): a meeting notice's `meeting` summary goes through the same filter ──


async def test_the_bell_names_only_a_meeting_the_reader_may_see(client, alice, bob, hidden):
    """A notice naming the 1:1 in alice's bell (as if she had been on it and was taken off)
    carries `meeting: null`; the team meeting's notice names it. bob, on the 1:1, sees it."""
    one_on_one, team = hidden["one_on_one"], hidden["team"]
    async with SessionLocal() as db:
        for user_id, meeting_id in ((alice.id, one_on_one), (alice.id, team), (bob.id, one_on_one)):
            await notification_service.notify_user(
                db,
                user_id=user_id,
                reason=notification_service.MEETING_CHANGED,
                link=f"/meetings?occ={meeting_id}:{DAY}",
                meeting_id=meeting_id,
                payload={"occurrence_date": DAY},
            )
        await db.commit()

    async def bell(auth) -> dict[str, dict | None]:
        r = await _call(client, "GET", auth, "/notifications")
        assert r.status_code == 200, r.text
        return {row["link"]: row["meeting"] for row in r.json()}

    seen = await bell(hidden["alice"])
    assert seen[f"/meetings?occ={one_on_one}:{DAY}"] is None
    assert seen[f"/meetings?occ={team}:{DAY}"]["title"] == "Thursday sync"
    seen = await bell(hidden["bob"])
    assert seen[f"/meetings?occ={one_on_one}:{DAY}"]["title"] == "1:1 Bob"


async def test_an_outsider_never_gets_a_meeting_notice_for_the_1_1(lead, alice, bob, hidden):
    """The bell case of the sweep (07-12, D-09, D-32): after the 1:1's creation, a move and the
    whole reminder window, alice (a member, not invited) has no meeting notice for it at all,
    while bob has his `meeting_created`, `meeting_changed` and both `meeting_reminder`s. The
    team meeting reaches her."""
    one_on_one, team = hidden["one_on_one"], hidden["team"]

    async def notify(at: datetime) -> None:
        async with SessionLocal() as db:
            with time_machine.travel(at, tick=False):
                await meeting_notify_service.run(db, now=at)
            await db.commit()

    minute = timedelta(minutes=1)
    await notify(NOV_9 + minute + timedelta(seconds=1))  # the created notices
    moved = NOV_9 + timedelta(minutes=5)
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with time_machine.travel(moved, tick=False):
            await meeting_service.set_exception(
                db,
                actor=actor,
                meeting_id=one_on_one,
                date_raw=DAY,
                action="move",
                start_local=f"{DAY}T21:00",
                now=moved,
            )
        await db.commit()
    await notify(moved + minute + timedelta(seconds=1))  # the changed notices
    start = datetime(2026, 11, 12, 18, 0, tzinfo=UTC)  # the moved 1:1 (21:00 Moscow)
    for at in (start - timedelta(hours=24), start - timedelta(minutes=15)):
        await notify(at)

    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification.user_id, Notification.meeting_id, Notification.reason).where(
                Notification.reason.in_(notification_service.MEETING_REASONS)
            )
        )
        got = list(rows)
    outsider = {(m, reason) for u, m, reason in got if u == alice.id}
    assert {m for m, _ in outsider} == {team}
    assert (team, notification_service.MEETING_REMINDER) in outsider
    insider = sorted(reason for u, m, reason in got if u == bob.id and m == one_on_one)
    assert insider == sorted(
        [
            notification_service.MEETING_CREATED,
            notification_service.MEETING_CHANGED,
            notification_service.MEETING_REMINDER,
            notification_service.MEETING_REMINDER,
        ]
    )
