"""Daily Blockers as Friday report hints (FLOW-05, D-15).

The member's own non-blank Blocker texts from the dailies of the report cycle's seven team days
(Monday to Sunday, `TEAM_TZ`) come back as `daily_hints` next to «Сложности», oldest first, each on
one line. They are display only: nothing ever writes them into `problems_text`.

Time is pinned (ADR 0013). Week 2026-W46 runs Monday 2026-11-09 to Sunday 2026-11-15 Moscow time.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.core.db import SessionLocal
from src.models import WeeklyReport
from src.services import daily_service, ticket_service

from .test_reports import FRIDAY_W46, _travel

TUESDAY_W46 = datetime(2026, 11, 10, 9, tzinfo=UTC)


async def _ticket(actor, title: str) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[actor.id],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _daily(user, at: datetime, *, progress=None, blocker=None, help_=None) -> None:
    """`user` saves a new daily for `at`'s team day (their first save that day)."""
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db, actor=user, progress=progress, blocker=blocker, help_=help_, revision=None, now=at
        )
        await db.commit()


async def _open(client, auth: dict, cycle: str = "current") -> dict:
    r = await client.get("/api/v1/reports/me", params={"cycle": cycle}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def test_tracer_this_weeks_daily_blockers_come_back_as_hints(client, alice, login):
    with _travel(TUESDAY_W46):
        tid = await _ticket(alice, "Контракт событий доски")
    text = f"жду контракт событий доски (UL-{tid})"
    await _daily(alice, TUESDAY_W46, blocker=text)

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)

    assert report["cycle"]["key"] == "2026-W46"
    assert report["daily_hints"] == [{"day": "2026-11-10", "text": text, "tickets": [f"UL-{tid}"]}]
    assert report["problems"] == ""


# ── Task 2: window, order, cut, ownership, read-only weeks, never in «Сложности» ──

SUNDAY_W45 = datetime(2026, 11, 8, 9, tzinfo=UTC)  # 12:00 Moscow, Sunday of W45
MONDAY_W46 = datetime(2026, 11, 9, 9, tzinfo=UTC)
WEDNESDAY_W46 = datetime(2026, 11, 11, 9, tzinfo=UTC)
THURSDAY_W46 = datetime(2026, 11, 12, 9, tzinfo=UTC)
SUNDAY_W46_LATE = datetime(2026, 11, 15, 20, 30, tzinfo=UTC)  # 23:30 Moscow: still Sunday, W46
MONDAY_W47_EARLY = datetime(2026, 11, 15, 21, 30, tzinfo=UTC)  # 00:30 Moscow Monday: W47
MONDAY_W47 = datetime(2026, 11, 16, 7, tzinfo=UTC)
WEDNESDAY_W48 = datetime(2026, 11, 25, 9, tzinfo=UTC)


def _days(report: dict) -> list[str]:
    return [h["day"] for h in report["daily_hints"]]


async def test_the_window_is_the_seven_team_days_of_the_cycle(client, alice, login):
    await _daily(alice, SUNDAY_W45, blocker="W45 sunday")
    await _daily(alice, MONDAY_W46, blocker="W46 monday")
    await _daily(alice, SUNDAY_W46_LATE, blocker="W46 sunday, late evening in Moscow")
    await _daily(alice, MONDAY_W47_EARLY, blocker="W47 monday, just after midnight in Moscow")

    with _travel(SUNDAY_W46_LATE):
        auth = await login(client, alice.username)
        w46 = await _open(client, auth)
    assert w46["cycle"]["key"] == "2026-W46"
    assert _days(w46) == ["2026-11-09", "2026-11-15"]
    assert [h["text"] for h in w46["daily_hints"]] == [
        "W46 monday",
        "W46 sunday, late evening in Moscow",
    ]

    with _travel(MONDAY_W47):
        auth = await login(client, alice.username)
        previous = await _open(client, auth, "previous")
        current = await _open(client, auth)
    assert (previous["cycle"]["key"], previous["editable"]) == ("2026-W46", True)
    assert previous["daily_hints"] == w46["daily_hints"]
    assert current["cycle"]["key"] == "2026-W47"
    assert [h["text"] for h in current["daily_hints"]] == [
        "W47 monday, just after midnight in Moscow"
    ]


async def test_oldest_first_blank_blockers_skipped_and_only_the_blocker_text(client, alice, login):
    with _travel(MONDAY_W46):
        progress_ticket = await _ticket(alice, "Progress ticket")
    await _daily(alice, THURSDAY_W46, blocker="четверг: жду ревью")
    await _daily(alice, MONDAY_W46, progress=f"сделал UL-{progress_ticket}", help_="нужна помощь")
    await _daily(alice, TUESDAY_W46, progress="вторник", blocker="   \n\t ")
    await _daily(alice, WEDNESDAY_W46, blocker="среда: нет доступа к стенду", help_="помогите")

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
    assert report["daily_hints"] == [
        {"day": "2026-11-11", "text": "среда: нет доступа к стенду", "tickets": []},
        {"day": "2026-11-12", "text": "четверг: жду ревью", "tickets": []},
    ]


async def test_keys_are_the_blocker_tickets_in_id_order(client, alice, login):
    with _travel(MONDAY_W46):
        first = await _ticket(alice, "First")
        second = await _ticket(alice, "Second")
        in_progress = await _ticket(alice, "Only in progress")
    await _daily(
        alice,
        TUESDAY_W46,
        progress=f"UL-{in_progress} moving",
        blocker=f"UL-{second} waits on UL-{first}, again UL-{second}",
    )

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
    assert [h["tickets"] for h in report["daily_hints"]] == [[f"UL-{first}", f"UL-{second}"]]


async def test_a_long_multi_line_blocker_is_one_line_of_at_most_200_characters(
    client, alice, login
):
    text = ("первая строка блокера\n\n" + "ж" * 150 + "\n" + "конец " * 30).strip()
    assert len(text) > 300
    await _daily(alice, TUESDAY_W46, blocker=text)

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
    [hint] = report["daily_hints"]
    assert "\n" not in hint["text"]
    assert len(hint["text"]) == daily_service.HINT_LIMIT == 200
    assert hint["text"].endswith("…")
    assert hint["text"].startswith("первая строка блокера " + "ж" * 10)


async def test_another_members_dailies_never_appear(client, alice, bob, login):
    await _daily(bob, TUESDAY_W46, blocker="bob: жду дизайн")
    await _daily(alice, WEDNESDAY_W46, blocker="alice: жду API")

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        mine = await _open(client, auth)
        bob_auth = await login(client, bob.username)
        bobs = await _open(client, bob_auth)
    assert [h["text"] for h in mine["daily_hints"]] == ["alice: жду API"]
    assert [h["text"] for h in bobs["daily_hints"]] == ["bob: жду дизайн"]


async def test_a_read_only_week_has_no_daily_hints(client, alice, login):
    await _daily(alice, TUESDAY_W46, blocker="W46 blocker")
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        w46 = await _open(client, auth)
    assert _days(w46) == ["2026-11-10"]

    with _travel(WEDNESDAY_W48):
        auth = await login(client, alice.username)
        past = await _open(client, auth, "2026-W46")
    assert (past["week"], past["editable"]) == ("past", False)
    assert past["daily_hints"] == past["blocked_hints"] == past["github_hints"] == []


async def test_hints_never_reach_problems_on_draft_save_or_regenerate(client, alice, login):
    await _daily(alice, TUESDAY_W46, blocker="жду контракт событий доски")
    mine = "Своими словами: ничего не мешало"

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        draft = await _open(client, auth)
        assert draft["problems"] == ""  # a new draft: «Сложности» starts empty
        assert len(draft["daily_hints"]) == 1
        rid = draft["id"]

        saved = await client.put(
            f"/api/v1/reports/{rid}",
            json={
                "done": draft["done"],
                "planned": draft["planned"],
                "problems": mine,
                "revision": draft["revision"],
            },
            headers=auth,
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["problems"] == mine
        assert (await _open(client, auth))["problems"] == mine

        await _daily(alice, FRIDAY_W46, blocker="ещё один блокер в пятницу")
        reopened = await _open(client, auth)
        assert reopened["problems"] == mine
        assert len(reopened["daily_hints"]) == 2

        regenerated = await client.post(
            f"/api/v1/reports/{rid}/regenerate",
            json={"revision": reopened["revision"]},
            headers=auth,
        )
        assert regenerated.status_code == 200, regenerated.text
        assert regenerated.json()["problems"] == ""  # regenerate clears it, never fills it
        assert len(regenerated.json()["daily_hints"]) == 2

    async with SessionLocal() as db:
        row = await db.get(WeeklyReport, rid)
        assert row is not None
        assert row.problems_text == ""
