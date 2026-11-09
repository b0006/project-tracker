"""The async daily over REST (FLOW-03, FLOW-04; D-08..D-12).

Time is pinned with time-machine in every test (ADR 0013) and the login happens inside the travel
block, because a JWT minted at real time is wrong inside it. Moscow is UTC+3 all year: Tuesday
2026-11-10 10:42 Moscow is 07:42 UTC, and the day turns at 21:00 UTC.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import time_machine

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

        me = await client.get("/api/v1/daily/me", headers=auth)
        assert me.status_code == 200, me.text
        body = me.json()
        assert body["day"] == TUESDAY.isoformat()
        assert body["tz"] == "Europe/Moscow"
        assert body["revision"] == 1
        assert body["post"] == post


async def test_my_daily_is_empty_before_the_first_save(client, alice, login):
    with _travel(TUESDAY_1042):
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/daily/me", headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["post"] is None and body["revision"] is None
        assert body["day"] == TUESDAY.isoformat()
