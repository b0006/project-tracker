"""The async daily over REST (FLOW-03, FLOW-04; D-08..D-12).

Time is pinned with time-machine in every test (ADR 0013) and the login happens inside the travel
block, because a JWT minted at real time is wrong inside it. Moscow is UTC+3 all year: Tuesday
2026-11-10 10:42 Moscow is 07:42 UTC, and the day turns at 21:00 UTC.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest
import time_machine
from pydantic import ValidationError
from sqlalchemy import select, update

from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.core.errors import ConflictError, ForbiddenError, UnprocessableError
from src.models import DailyPost, DailyPostTicket, User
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


async def test_a_left_out_or_null_section_keeps_todays_text_and_empty_clears_it(
    client, alice, login
):
    """REST matches MCP `post_daily` (review WR-03): a partial PUT changes only what it sends."""
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await _put(client, auth, progress="UL-less progress", help="Need a reviewer")
        assert r.status_code == 200, r.text
        r = await _put(client, auth, blocker="жду API", revision=1)
        assert r.status_code == 200, r.text
        body = r.json()
        assert (body["progress"], body["blocker"], body["help"]) == (
            "UL-less progress",
            "жду API",
            "Need a reviewer",
        )
        r = await _put(client, auth, progress=None, help="", revision=2)
        assert r.status_code == 200, r.text
        assert await _posts() == [(alice.id, TUESDAY, "UL-less progress", "жду API", "", 3)]


@pytest.mark.parametrize("typo", ["Progress", "progres", "blockers", "day", "user_id"])
async def test_an_unknown_key_is_invalid_input_and_writes_nothing(client, alice, login, typo):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await _put(client, auth, progress="Started")
        assert r.status_code == 200, r.text
        r = await _put(client, auth, blocker="x", revision=1, **{typo: "lost text"})
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "invalid_input"
        assert await _posts() == [(alice.id, TUESDAY, "Started", "", "", 1)]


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

        r = await _put(
            client, auth, progress="UL-1 review", blocker="UL-1 waits", help="", revision=1
        )
        assert r.status_code == 200, r.text
        assert await _links() == [(post["id"], one, "blocker"), (post["id"], one, "progress")]


async def test_the_day_turns_at_team_midnight(client, alice, login):
    with _travel(_at_utc(20, 59)):  # 23:59 Moscow, Tuesday
        auth = await login(client, alice.username)
        tuesday = (await _put(client, auth, progress="Late Tuesday")).json()
        assert tuesday["day"] == TUESDAY.isoformat()

    with _travel(_at_utc(21, 0)):  # 00:00 Moscow, Wednesday
        # Tuesday's revision is stale on Wednesday: no copy of Tuesday's text into a new post.
        r = await _put(client, auth, progress="Early Wednesday", revision=tuesday["revision"])
        assert r.status_code == 409, r.text
        assert r.json()["code"] == "stale_daily"
        assert r.json()["revision"] is None
        assert r.json()["detail"].startswith("That revision is not today's daily")
        # Reloaded: no revision for a new day, so it creates Wednesday's post, one revision
        # above Tuesday's (R3 IN-03: monotonic across days).
        r = await _put(client, auth, progress="Early Wednesday")
        assert r.status_code == 200, r.text
        wednesday = r.json()
        assert wednesday["day"] == "2026-11-11"
        assert wednesday["revision"] == 2 and wednesday["id"] != tuesday["id"]
        me = (await client.get("/api/v1/daily/me", headers=auth)).json()
        assert me["day"] == "2026-11-11" and me["post"]["id"] == wednesday["id"]

    assert await _posts() == [
        (alice.id, TUESDAY, "Late Tuesday", "", "", 1),
        (alice.id, date(2026, 11, 11), "Early Wednesday", "", "", 2),
    ]


async def test_a_stale_revision_from_an_earlier_day_never_overwrites_todays_post(
    client, alice, login
):
    """R3 IN-03: Tuesday's post is revision 1, so Wednesday's starts at 2. A PUT (or an MCP
    confirm) still holding Tuesday's 1 on Wednesday is 409 `stale_daily` and leaves
    Wednesday's text alone, instead of matching Wednesday's post by number."""
    with _travel(_at_utc(20, 59)):  # 23:59 Moscow, Tuesday
        auth = await login(client, alice.username)
        assert (await _put(client, auth, progress="Late Tuesday")).json()["revision"] == 1

    with _travel(_at_utc(21, 0)):  # 00:00 Moscow, Wednesday
        wednesday = (await _put(client, auth, progress="Wednesday", help="Kept")).json()
        assert wednesday["revision"] == 2
        r = await _put(client, auth, progress="Stale Tuesday edit", revision=1)
        assert r.status_code == 409, r.text
        assert (r.json()["code"], r.json()["revision"]) == ("stale_daily", 2)

    async with SessionLocal() as db:
        with pytest.raises(ConflictError) as raised:
            await daily_service.save_my_post(
                db,
                actor=alice,
                progress="Stale MCP confirm",
                blocker=None,
                help_=None,
                revision=1,
                now=_at_utc(21, 1),
            )
    assert raised.value.code == "stale_daily"
    assert await _posts() == [
        (alice.id, TUESDAY, "Late Tuesday", "", "", 1),
        (alice.id, date(2026, 11, 11), "Wednesday", "", "Kept", 2),
    ]


async def test_a_revision_with_no_post_today_is_stale_and_saves_nothing(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await _put(client, auth, progress="First of the day", revision=1)
        assert r.status_code == 409, r.text
        body = r.json()
        assert body["code"] == "stale_daily"
        assert body["revision"] is None
        # One neutral message whatever the revision (R3 IN-02).
        assert body["detail"].startswith("That revision is not today's daily")
        assert await _posts() == []
        r = await _put(client, auth, progress="First of the day")
        assert r.status_code == 200, r.text
        assert r.json()["revision"] == 1


@pytest.mark.parametrize("revision", [0, 1, 2, 7])
async def test_any_revision_with_no_post_today_gets_the_one_neutral_copy(
    client, alice, login, revision
):
    """R3 IN-02: with no post today, any sent revision (Tuesday's 1 or another number) gets the
    same neutral 409, with `revision: null`."""
    with _travel(_at_utc(20, 59)):  # 23:59 Moscow, Tuesday
        auth = await login(client, alice.username)
        assert (await _put(client, auth, progress="Late Tuesday")).json()["revision"] == 1

    with _travel(_at_utc(21, 0)):  # 00:00 Moscow, Wednesday
        r = await _put(client, auth, progress="Early Wednesday", revision=revision)
        assert r.status_code == 409, r.text
        body = r.json()
        assert (body["code"], body["revision"]) == ("stale_daily", None)
        assert body["detail"] == (
            "That revision is not today's daily (it may be from an earlier day). "
            "Load today's daily, or post without a revision to start it."
        )
    assert await _posts() == [(alice.id, TUESDAY, "Late Tuesday", "", "", 1)]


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
        # There is no user in the body: a `user_id` is an unknown key, refused, nothing written.
        r = await _put(client, auth, help="Need a reviewer", user_id=alice.id)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "invalid_input"
        r = await _put(client, auth, help="Need a reviewer")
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


# ── The team's day and a person's history (Task 3) ───────────────────────────


async def _post_on(user: User, day: date, text: str) -> None:
    """A post saved at 09:00 Moscow (06:00 UTC) on `day`, through the service."""
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db,
            actor=user,
            progress=text,
            blocker=None,
            help_=None,
            revision=None,
            now=datetime(day.year, day.month, day.day, 6, tzinfo=UTC),
        )
        await db.commit()


async def _deactivate(user: User) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user.id).values(is_active=False))
        await db.commit()


async def _system_user() -> User:
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
        return system


async def test_the_day_view_lists_every_active_person_with_their_post(
    client, lead, alice, bob, carol, login
):
    await _post_on(carol, TUESDAY, "Carol before she left")
    await _deactivate(carol)
    await _system_user()
    await _post_on(lead, TUESDAY, "Lead's day")
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        await _put(client, auth, progress="Alice's day")

        r = await client.get("/api/v1/daily", headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["day"] == body["today"] == TUESDAY.isoformat()
        assert body["tz"] == "Europe/Moscow"
        assert body["due_at"] == "2026-11-10T10:00:00Z"
        assert (body["posted"], body["expected"]) == (2, 3)
        people = body["people"]
        assert [p["user"]["username"] for p in people] == ["alice", "bob", "lead"]
        assert people[0]["post"]["progress"] == "Alice's day"
        assert people[1]["post"] is None
        assert people[2]["post"]["progress"] == "Lead's day"
        assert people[2]["post"]["on_time"] is True

        today = await client.get("/api/v1/daily", params={"day": "today"}, headers=auth)
        assert today.status_code == 200 and today.json() == body


async def test_a_past_day_shows_that_days_posts(client, alice, bob, login):
    monday = date(2026, 11, 9)
    await _post_on(alice, monday, "Monday work")
    await _post_on(alice, TUESDAY, "Tuesday work")
    with _travel(TUESDAY_1042):
        auth = await login(client, bob.username)
        r = await client.get("/api/v1/daily", params={"day": "2026-11-09"}, headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["day"] == "2026-11-09" and body["today"] == TUESDAY.isoformat()
        assert body["due_at"] == "2026-11-09T10:00:00Z"
        assert (body["posted"], body["expected"]) == (1, 2)
        assert [
            (p["user"]["username"], p["post"] and p["post"]["progress"]) for p in body["people"]
        ] == [
            ("alice", "Monday work"),
            ("bob", None),
        ]


@pytest.mark.parametrize(
    "day",
    [
        "2026-11-11",
        "2027-01-01",
        "2026-13-01",
        "20261110",
        "x",
        "2026-11-1",
        " 2026-11-10",
        # Real dates outside 2000-01-01..9999-12-01: 422, never an OverflowError (a 500).
        "0001-01-01",
        "1999-12-31",
        "9999-12-31",
    ],
)
async def test_a_future_or_malformed_day_is_invalid(client, alice, login, day):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/daily", params={"day": day}, headers=auth)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "invalid_day"


def _days_back(n: int) -> date:
    return TUESDAY - timedelta(days=n)


async def test_history_pages_a_persons_dailies_by_day(client, alice, bob, login):
    for back in range(0, 20, 2):  # 10 posts over the last 20 days
        await _post_on(alice, _days_back(back), f"Day -{back}")
    await _post_on(bob, TUESDAY, "Bob's")
    with _travel(TUESDAY_1042):
        auth = await login(client, bob.username)
        r = await client.get(
            "/api/v1/daily/history", params={"user": str(alice.id), "limit": 14}, headers=auth
        )
        assert r.status_code == 200, r.text
        page = r.json()
        assert page["user"]["id"] == alice.id
        assert page["from_day"] == _days_back(13).isoformat()
        assert page["to_day"] == TUESDAY.isoformat()
        assert page["older"] is True
        assert [p["progress"] for p in page["posts"]] == [f"Day -{b}" for b in range(0, 13, 2)]
        assert {p["user"]["id"] for p in page["posts"]} == {alice.id}

        r = await client.get(
            "/api/v1/daily/history",
            params={"user": str(alice.id), "limit": 14, "before": page["from_day"]},
            headers=auth,
        )
        assert r.status_code == 200, r.text
        older = r.json()
        assert older["from_day"] == _days_back(27).isoformat()
        assert older["to_day"] == _days_back(14).isoformat()
        assert older["older"] is False
        assert [p["progress"] for p in older["posts"]] == ["Day -14", "Day -16", "Day -18"]

        default = (
            await client.get("/api/v1/daily/history", params={"user": str(alice.id)}, headers=auth)
        ).json()
        assert default == page  # limit 14, before tomorrow by default


async def test_history_of_me_and_of_the_team(client, alice, bob, lead, login):
    for user in (bob, alice):
        await _post_on(user, TUESDAY, f"{user.username} today")
        await _post_on(user, _days_back(2), f"{user.username} on Sunday")
    await _post_on(lead, _days_back(5), "Lead, last week")
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        mine = (
            await client.get("/api/v1/daily/history", params={"user": "me"}, headers=auth)
        ).json()
        assert mine["user"]["username"] == "alice"
        assert [p["progress"] for p in mine["posts"]] == ["alice today", "alice on Sunday"]
        assert mine["older"] is False

        team = await client.get("/api/v1/daily/history", params={"limit": 3}, headers=auth)
        assert team.status_code == 200, team.text
        body = team.json()
        assert body["user"] is None
        assert (body["from_day"], body["to_day"]) == (
            _days_back(2).isoformat(),
            TUESDAY.isoformat(),
        )
        assert [p["progress"] for p in body["posts"]] == [
            "alice today",
            "bob today",
            "alice on Sunday",
            "bob on Sunday",
        ]
        assert body["older"] is True  # the lead's post from last week


async def test_history_refuses_bad_paging_and_unknown_people(client, alice, carol, login):
    await _post_on(carol, _days_back(1), "Carol's last day")
    await _deactivate(carol)
    system = await _system_user()
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        for limit in (0, 32):
            r = await client.get("/api/v1/daily/history", params={"limit": limit}, headers=auth)
            assert r.status_code == 422, r.text
        for user in (str(system.id), "99999", "alice", "-1"):
            r = await client.get("/api/v1/daily/history", params={"user": user}, headers=auth)
            assert r.status_code == 404, r.text
            assert r.json()["code"] == "not_found"
        for before in ("2026-13-01", "yesterday", "2026-11-12", "0001-01-05", "1999-12-31"):
            r = await client.get("/api/v1/daily/history", params={"before": before}, headers=auth)
            assert r.status_code == 422, r.text
            assert r.json()["code"] == "invalid_day"

        r = await client.get("/api/v1/daily/history", params={"user": str(carol.id)}, headers=auth)
        assert r.status_code == 200, r.text
        assert [p["progress"] for p in r.json()["posts"]] == ["Carol's last day"]


async def test_a_deleted_ticket_leaves_the_post_and_drops_its_link(client, alice, lead, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        tid = await _ticket(client, auth, "Doomed")
        await _put(client, auth, blocker=f"UL-{tid} is stuck")
        lead_auth = await login(client, lead.username)
        r = await client.delete(f"/api/v1/tickets/UL-{tid}", headers=lead_auth)
        assert r.status_code in (200, 204), r.text
        me = (await client.get("/api/v1/daily/me", headers=auth)).json()
        assert me["post"]["blocker"] == f"UL-{tid} is stuck"
        assert me["post"]["tickets"] == []
    assert await _links() == []
