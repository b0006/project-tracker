"""The calendar subscription (07-14, CAL-06; D-26, D-27, A11, A12, A13, Pitfall 7, Pitfall 9).

A signed-in user creates a secret feed URL once; a calendar app fetches it with no session and
gets the user's meetings as an RFC 5545 calendar. Only the token's sha256 is stored.

The token is a credential: no assertion here prints a create answer or a feed URL (a failing
assert shows the status code only), and the test client's own httpx request log (which names
the URL; it is the test harness, not the api) is kept at WARNING in this file.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import text

from src.api.v1.auth import limiter
from src.core.db import SessionLocal

API = "/api/v1"
NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow
URL_RE = re.compile(r"^.+/api/v1/calendar/(ulcal_[A-Za-z0-9_-]{43})\.ics$")

SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


@pytest.fixture(autouse=True)
def _quiet_test_client():
    # httpx logs every request URL at INFO; here the URL holds a token (see the docstring).
    log = logging.getLogger("httpx")
    level = log.level
    log.setLevel(logging.WARNING)
    yield
    log.setLevel(level)


@pytest.fixture(autouse=True)
def _fresh_limits():
    # slowapi keeps its counters in process memory across tests (the csp-report precedent).
    limiter.reset()
    yield
    limiter.reset()


def _travel(at: datetime = NOV_9):
    return time_machine.travel(at, tick=False)


async def _meeting(client: AsyncClient, auth: dict, **fields) -> int:
    with _travel():
        r = await client.post(f"{API}/meetings", headers=auth, json=dict(SYNC, **fields))
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _create_feed(client: AsyncClient, auth: dict, at: datetime = NOV_9) -> dict:
    with _travel(at):
        r = await client.post(f"{API}/calendar/feed", headers=auth)
    assert r.status_code == 201, r.status_code  # never r.text: it holds the secret URL
    return r.json()


def _path(url: str) -> str:
    match = URL_RE.match(url)
    assert match is not None, "the feed URL has the wrong shape"
    return f"{API}/calendar/{match.group(1)}.ics"


async def _fetch(client: AsyncClient, path: str, at: datetime = NOV_9, method: str = "GET"):
    with _travel(at):
        return await client.request(method, path)


def _uids(body: str) -> list[str]:
    return re.findall(r"^UID:(.+)\r$", body, flags=re.MULTILINE)


async def test_tracer_user_creates_link_and_calendar_app_fetches_meetings(
    client, lead, alice, login
):
    with _travel():
        lead_auth = await login(client, lead.username)
        alice_auth = await login(client, alice.username)
    meeting_id = await _meeting(client, lead_auth)

    created = await _create_feed(client, alice_auth)
    assert set(created) == {"url", "webcal_url", "created_at"}
    path = _path(created["url"])
    token = path.rsplit("/", 1)[1].removesuffix(".ics")
    assert created["webcal_url"].startswith("webcal://")
    assert created["webcal_url"].removeprefix("webcal://") == created["url"].split("://", 1)[1]

    r = await _fetch(client, path)  # no Authorization header: the token is the credential
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/calendar; charset=utf-8"
    assert r.headers["cache-control"] == "private, no-store"
    body = r.text
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert body.endswith("END:VCALENDAR\r\n")

    # One event per weekly occurrence from 30 days back to 180 days ahead (20:00 MSK = 17:00Z).
    lo, hi = NOV_9 - timedelta(days=30), NOV_9 + timedelta(days=180)
    expected: list[date] = []
    day = date(2026, 11, 5)
    while datetime(day.year, day.month, day.day, 17, tzinfo=UTC) < hi:
        if datetime(day.year, day.month, day.day, 18, tzinfo=UTC) > lo:
            expected.append(day)
        day += timedelta(days=7)
    assert _uids(body) == [
        f"meeting-{meeting_id}-{d.isoformat()}@ulbi.soadap.com" for d in expected
    ]
    assert "DTSTART:20261105T170000Z\r\n" in body
    assert all(
        re.fullmatch(r"\d{8}T\d{6}Z", v) for v in re.findall(r"^DTSTART:(.+)\r$", body, re.M)
    )

    # Only the token's sha256 is stored: no text column of the row holds the raw token.
    async with SessionLocal() as db:
        rows = (await db.execute(text("SELECT * FROM calendar_feeds"))).mappings().all()
    assert len(rows) == 1
    (row,) = rows
    assert re.fullmatch(r"[0-9a-f]{64}", row["token_sha256"])
    assert all(token not in str(value) for value in row.values())
