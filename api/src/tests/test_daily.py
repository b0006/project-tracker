"""The async daily over REST (FLOW-03, FLOW-04; D-08..D-12).

Time is pinned with time-machine in every test (ADR 0013) and the login happens inside the travel
block, because a JWT minted at real time is wrong inside it. Moscow is UTC+3 all year: Tuesday
2026-11-10 10:42 Moscow is 07:42 UTC, and the day turns at 21:00 UTC.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest
import time_machine
from pydantic import ValidationError
from sqlalchemy import select

from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.core.errors import ForbiddenError, UnprocessableError
from src.models import DailyPost, DailyPostTicket
from src.services import daily_service, user_service

TUESDAY = date(2026, 11, 10)
TUESDAY_1042 = datetime(2026, 11, 10, 7, 42, tzinfo=UTC)  # 10:42 Moscow


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _ticket(client, auth: dict, title: str, *, status: str = "TODO") -> int:
    r = await client.post(
        "/api/v1/tickets",
        json={"title": title, "area": "BACKEND", "status": status},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_tracer_member_posts_today_and_reads_it_back(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        tid = await _ticket(client, auth, "Login page", status="IN_REVIEW")
        assert tid == 1

        r = await client.put(
            "/api/v1/daily/me", json={"progress": "UL-1 — PR на ревью"}, headers=auth
        )
        assert r.status_code == 200, r.text
        post = r.json()
        assert post["revision"] == 1
        assert post["day"] == TUESDAY.isoformat()
        assert post["progress"] == "UL-1 — PR на ревью"
        assert post["blocker"] == "" and post["help"] == ""
        assert post["user"] == {
            "id": alice.id,
            "username": "alice",
            "name": "Alice",
            "avatar_color": None,
        }
        assert post["tickets"] == [
            {
                "id": 1,
                "key": "UL-1",
                "title": "Login page",
                "status": "IN_REVIEW",
                "section": "progress",
            }
        ]
        assert post["posted_at"] == post["updated_at"]
        assert post["on_time"] is True  # 10:42 is before the 13:00 due time

        me = await client.get("/api/v1/daily/me", headers=auth)
        assert me.status_code == 200, me.text
        body = me.json()
        assert body["day"] == TUESDAY.isoformat()
        assert body["tz"] == "Europe/Moscow"
        assert body["revision"] == 1
        assert body["due_at"] == "2026-11-10T10:00:00Z"  # 13:00 Moscow
        assert body["post"] == post


async def test_my_daily_is_empty_before_the_first_save(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/daily/me", headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["post"] is None and body["revision"] is None
        assert body["day"] == TUESDAY.isoformat()


# ── Refusals, revisions, links, the day and the due time (Task 2) ────────────


def _at_utc(hour: int, minute: int = 0, *, day: date = TUESDAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def _put(client, auth: dict, **body):
    return await client.put("/api/v1/daily/me", json=body, headers=auth)


async def _links() -> list[tuple[int, int, str]]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(DailyPostTicket.post_id, DailyPostTicket.ticket_id, DailyPostTicket.section)
        )
        return sorted(rows.tuples().all())


async def _posts() -> list[tuple[int, date, str, str, str, int]]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(
                DailyPost.user_id,
                DailyPost.day,
                DailyPost.progress_md,
                DailyPost.blocker_md,
                DailyPost.help_md,
                DailyPost.revision,
            ).order_by(DailyPost.id)
        )
        return list(rows.tuples().all())


async def test_a_section_over_2000_characters_is_refused_first(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await _put(client, auth, progress="UL-999", blocker="x" * 2001)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "daily_too_long"
        assert r.json()["field"] == "blocker"
        assert await _posts() == []

        for field in ("progress", "help"):
            r = await _put(client, auth, **{field: "y" * 2001})
            assert r.status_code == 422 and r.json()["field"] == field

        r = await _put(client, auth, blocker="x" * 2000)
        assert r.status_code == 200, r.text


async def test_a_daily_needs_at_least_one_section(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        for body in ({}, {"progress": "   ", "blocker": "\n\t", "help": ""}):
            r = await _put(client, auth, **body)
            assert r.status_code == 422, r.text
            assert r.json()["code"] == "daily_empty"
        assert await _posts() == []


async def test_unknown_ticket_keys_are_listed_like_the_report(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        await _ticket(client, auth, "Exists")
        r = await _put(client, auth, progress="UL-1 done", help="UL-999 and ul-999 and UL-998")
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "unknown_ticket_keys"
        assert r.json()["keys"] == ["UL-999", "UL-998"]

        r = await _put(client, auth, blocker="UL-" + "9" * 40)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "unknown_ticket_keys"
        assert len(r.json()["keys"]) == 1
        assert await _posts() == []


async def test_an_edit_needs_the_loaded_revision(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        first = (await _put(client, auth, progress="Started")).json()

        r = await _put(client, auth, progress="Again")
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "revision_required"

    with _travel(_at_utc(9, 30)):
        r = await _put(client, auth, progress="Edited", revision=1)
        assert r.status_code == 200, r.text
        edited = r.json()
        assert edited["revision"] == 2 and edited["id"] == first["id"]
        assert edited["posted_at"] == first["posted_at"]
        assert _ts(edited["updated_at"]) > _ts(first["updated_at"])

        r = await _put(client, auth, progress="Stale", revision=1)
        assert r.status_code == 409, r.text
        assert r.json()["code"] == "stale_daily"
        assert r.json()["revision"] == 2
        assert [p[2] for p in await _posts()] == ["Edited"]


async def test_two_first_saves_the_second_needs_the_revision(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        assert (await _put(client, auth, progress="Tab one")).status_code == 200
        r = await _put(client, auth, progress="Tab two")
        assert r.status_code == 422 and r.json()["code"] == "revision_required"
        assert [p[2] for p in await _posts()] == ["Tab one"]


async def test_ticket_links_are_rewritten_on_every_save(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        one = await _ticket(client, auth, "One")
        two = await _ticket(client, auth, "Two")
        post = (
            await _put(
                client, auth, progress="UL-1 review", blocker="UL-1 waits on CI", help="UL-2?"
            )
        ).json()
        assert await _links() == [
            (post["id"], one, "blocker"),
            (post["id"], one, "progress"),
            (post["id"], two, "help"),
        ]
        assert [(t["key"], t["section"]) for t in post["tickets"]] == [
            ("UL-1", "progress"),
            ("UL-1", "blocker"),
            ("UL-2", "help"),
        ]

        r = await _put(client, auth, progress="UL-1 review", blocker="UL-1 waits", revision=1)
        assert r.status_code == 200, r.text
        assert await _links() == [(post["id"], one, "blocker"), (post["id"], one, "progress")]


async def test_the_day_turns_at_team_midnight(client, alice, login):
    with _travel(_at_utc(20, 59)):  # 23:59 Moscow, Tuesday
        auth = await login(client, alice.username)
        tuesday = (await _put(client, auth, progress="Late Tuesday")).json()
        assert tuesday["day"] == TUESDAY.isoformat()

    with _travel(_at_utc(21, 0)):  # 00:00 Moscow, Wednesday
        r = await _put(client, auth, progress="Early Wednesday", revision=tuesday["revision"])
        assert r.status_code == 200, r.text
        wednesday = r.json()
        assert wednesday["day"] == "2026-11-11"
        assert wednesday["revision"] == 1 and wednesday["id"] != tuesday["id"]
        me = (await client.get("/api/v1/daily/me", headers=auth)).json()
        assert me["day"] == "2026-11-11" and me["post"]["id"] == wednesday["id"]

    assert await _posts() == [
        (alice.id, TUESDAY, "Late Tuesday", "", "", 1),
        (alice.id, date(2026, 11, 11), "Early Wednesday", "", "", 1),
    ]


async def test_on_time_is_the_first_save_before_the_due_time(client, alice, bob, login):
    with _travel(_at_utc(9, 59)):  # 12:59 Moscow
        alice_auth = await login(client, alice.username)
        early = (await _put(client, alice_auth, progress="Early")).json()
        assert early["on_time"] is True

    with _travel(_at_utc(10, 0)):  # 13:00 Moscow
        bob_auth = await login(client, bob.username)
        late = await _put(client, bob_auth, progress="Right at the due time")
        assert late.status_code == 200, late.text
        assert late.json()["on_time"] is False

    with _travel(_at_utc(11, 0)):
        edited = (await _put(client, alice_auth, progress="Edited", revision=1)).json()
        assert edited["on_time"] is True
        me = (await client.get("/api/v1/daily/me", headers=alice_auth)).json()
        assert me["post"]["on_time"] is True


async def test_my_daily_says_when_it_is_due(client, alice, login, monkeypatch):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        body = (await client.get("/api/v1/daily/me", headers=auth)).json()
        assert _ts(body["due_at"]) == _at_utc(10, 0)

        monkeypatch.setattr(settings, "DAILY_DUE_TIME", "11:30")
        body = (await client.get("/api/v1/daily/me", headers=auth)).json()
        assert _ts(body["due_at"]) == _at_utc(8, 30)


@pytest.mark.parametrize("value", ["25:00", "9:00", "13:60", "13-00", "", "13:00:00"])
def test_daily_due_time_must_be_hh_mm(value):
    with pytest.raises(ValidationError, match="DAILY_DUE_TIME must be HH:MM"):
        Settings(_env_file=None, DAILY_DUE_TIME=value)


@pytest.mark.parametrize(("value", "expected"), [("00:00", time(0, 0)), ("23:59", time(23, 59))])
def test_daily_due_time_accepts_the_day_bounds(value, expected):
    s = Settings(_env_file=None, DAILY_DUE_TIME=value)
    assert s.daily_due_time == expected


def test_daily_due_time_defaults_to_13_00():
    assert Settings(_env_file=None).daily_due_time == time(13, 0)


async def test_a_lead_posts_and_edits_their_own_daily(client, lead, alice, login):
    with _travel(TUESDAY_1042):
        alice_auth = await login(client, alice.username)
        await _put(client, alice_auth, progress="Alice's own")
        auth = await login(client, lead.username)
        r = await _put(client, auth, help="Need a reviewer", user_id=alice.id)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["id"] == lead.id
        r = await _put(client, auth, help="Found one", revision=1)
        assert r.status_code == 200 and r.json()["revision"] == 2
    assert await _posts() == [
        (alice.id, TUESDAY, "Alice's own", "", "", 1),
        (lead.id, TUESDAY, "", "", "Found one", 2),
    ]


async def test_a_preview_validates_and_writes_nothing(alice):
    async with SessionLocal() as db:
        preview = await daily_service.save_my_post(
            db,
            actor=alice,
            progress="Planning",
            blocker=None,
            help_=None,
            revision=None,
            now=TUESDAY_1042,
            apply=False,
        )
        assert preview.revision is None and preview.id is None
        assert (preview.progress, preview.blocker, preview.help) == ("Planning", "", "")
        assert preview.on_time is True
        await db.commit()
    assert await _posts() == []

    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db,
            actor=alice,
            progress="Planning",
            blocker="Waiting on CI",
            help_=None,
            revision=None,
            now=TUESDAY_1042,
        )
        await db.commit()

    async with SessionLocal() as db:
        # No revision, an existing post: a preview still answers, with today's revision.
        preview = await daily_service.save_my_post(
            db,
            actor=alice,
            progress=None,
            blocker="",
            help_="Who knows CI?",
            revision=None,
            now=TUESDAY_1042,
            apply=False,
        )
        assert preview.revision == 1
        assert (preview.progress, preview.blocker, preview.help) == (
            "Planning",
            "",
            "Who knows CI?",
        )
        for kwargs, code in (
            ({"progress": "z" * 2001}, "daily_too_long"),
            ({"progress": " ", "blocker": "", "help_": ""}, "daily_empty"),
            ({"help_": "UL-77"}, "unknown_ticket_keys"),
        ):
            args = {"progress": None, "blocker": None, "help_": None} | kwargs
            with pytest.raises(UnprocessableError) as err:
                await daily_service.save_my_post(
                    db, actor=alice, revision=None, now=TUESDAY_1042, apply=False, **args
                )
            assert err.value.code == code
        await db.commit()
    assert await _posts() == [(alice.id, TUESDAY, "Planning", "Waiting on CI", "", 1)]
    assert await _links() == []


async def test_a_none_section_keeps_todays_text_when_applied(alice):
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db,
            actor=alice,
            progress="Kept",
            blocker=None,
            help_=None,
            revision=None,
            now=TUESDAY_1042,
        )
        post = await daily_service.save_my_post(
            db,
            actor=alice,
            progress=None,
            blocker="New blocker",
            help_=None,
            revision=1,
            now=TUESDAY_1042,
        )
        await db.commit()
    assert (post.progress, post.blocker, post.revision) == ("Kept", "New blocker", 2)


async def test_the_system_user_cannot_post(_truncate):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        with pytest.raises(ForbiddenError):
            await daily_service.save_my_post(
                db, actor=system, progress="x", blocker=None, help_=None, revision=None
            )
