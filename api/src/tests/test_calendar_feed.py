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
import secrets
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from src.api.v1.auth import limiter
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.main import app
from src.models import CalendarFeed, User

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


# The limit tests hold one travel for their whole body: slowapi's in-memory storage expires its
# counters from a timer thread, which would see the real clock (hours after NOV_9) between two
# per-request travels and drop the counts.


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


# ── The URL is a secret: no oracle, HEAD, limits, logs (Task 2; D-27, A12, A13) ─────────────


@pytest.fixture
async def feed(client, lead, alice, login) -> dict:
    """alice's feed over a weekly team sync: her sign-in, the feed path and its raw token."""
    with _travel():
        lead_auth = await login(client, lead.username)
        alice_auth = await login(client, alice.username)
    await _meeting(client, lead_auth)
    created = await _create_feed(client, alice_auth)
    path = _path(created["url"])
    return {
        "auth": alice_auth,
        "lead_auth": lead_auth,
        "path": path,
        "token": path.rsplit("/", 1)[1].removesuffix(".ics"),
    }


def _random_path() -> str:
    return f"{API}/calendar/ulcal_{secrets.token_urlsafe(32)}.ics"


def _assert_bare_404(r) -> None:
    assert r.status_code == 404
    assert r.content == b""
    assert "content-type" not in r.headers
    assert r.headers["cache-control"] == "private, no-store"  # R1 IN-03


async def test_every_failing_token_answers_the_same_empty_404(client, feed, alice, mk_user):
    answers = {}
    answers["unknown"] = await _fetch(client, _random_path())
    answers["no prefix"] = await _fetch(client, f"{API}/calendar/{'A' * 49}.ics")
    answers["bad chars"] = await _fetch(client, f"{API}/calendar/ulcal_{'%21' * 43}.ics")
    answers["short"] = await _fetch(client, f"{API}/calendar/ulcal_abc.ics")
    answers["the management path"] = await _fetch(client, f"{API}/calendar/feed.ics")

    # Regenerated: the old URL dies at once, the new one works.
    old = feed["path"]
    new = _path((await _create_feed(client, feed["auth"]))["url"])
    answers["regenerated"] = await _fetch(client, old)
    assert (await _fetch(client, new)).status_code == 200

    # The system user's token (it never signs in, but a row could exist).
    system = await mk_user("github-bot", "GitHub")
    raw = "ulcal_" + "s" * 43
    async with SessionLocal() as db:
        (await db.get(User, system.id)).is_system = True
        db.add(CalendarFeed(user_id=system.id, token_sha256=hash_secret(raw), created_at=NOV_9))
        await db.commit()
    answers["system user"] = await _fetch(client, f"{API}/calendar/{raw}.ics")

    # A deactivated owner.
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).is_active = False
        await db.commit()
    answers["deactivated owner"] = await _fetch(client, new)
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).is_active = True
        await db.commit()
    assert (await _fetch(client, new)).status_code == 200

    # Revoked.
    with _travel():
        assert (
            await client.delete(f"{API}/calendar/feed", headers=feed["auth"])
        ).status_code == 204
    answers["revoked"] = await _fetch(client, new)

    for case, r in answers.items():
        assert r.status_code == 404, case
        _assert_bare_404(r)
    shapes = {
        (r.status_code, r.content, tuple(sorted(r.headers.items()))) for r in answers.values()
    }
    assert len(shapes) == 1, "every failure must look the same"


async def test_head_answers_the_headers_without_a_body(client, feed):
    r = await _fetch(client, feed["path"], method="HEAD")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/calendar; charset=utf-8"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.content == b""
    _assert_bare_404(await _fetch(client, _random_path(), method="HEAD"))


async def test_one_token_is_limited_to_30_fetches_an_hour(client, feed):
    with _travel():
        codes = [(await _fetch(client, feed["path"])).status_code for _ in range(30)]
        assert codes == [200] * 30
        r = await _fetch(client, feed["path"])  # the 31st
        assert r.status_code == 429
        assert r.json()["code"] == "rate_limited"
        assert r.headers["cache-control"] == "private, no-store"  # R1 IN-03
        # An hour later the token works again.
        assert (
            await _fetch(client, feed["path"], NOV_9 + timedelta(minutes=61))
        ).status_code == 200


async def test_one_address_is_limited_to_60_fetches_an_hour_over_any_tokens(client, feed):
    with _travel():
        codes = [(await _fetch(client, _random_path())).status_code for _ in range(60)]
        assert codes == [404] * 60
        r = await _fetch(client, _random_path())
        assert r.status_code == 429
        assert r.json()["code"] == "rate_limited"
        # Another address is not affected.
        transport = ASGITransport(app=app, client=("198.51.100.20", 1234))
        async with AsyncClient(transport=transport, base_url="http://test") as other:
            assert (await _fetch(other, feed["path"])).status_code == 200


async def test_the_limit_counters_never_hold_the_raw_token(client, feed):
    with _travel():
        for _ in range(31):
            await _fetch(client, feed["path"])
        keys = [str(k) for k in limiter._storage.storage]
        assert any(f"calfeed:{hash_secret(feed['token'])[:16]}" in k for k in keys)
        assert not any(feed["token"] in k for k in keys)
        assert not any("/calendar/" in k for k in keys)


async def test_no_log_record_holds_the_token(client, feed, caplog):
    with _travel():
        caplog.set_level(logging.DEBUG)
        logging.getLogger("httpx").setLevel(logging.WARNING)  # the test client's own request log
        assert (await _fetch(client, feed["path"])).status_code == 200
        for _ in range(30):
            await _fetch(client, feed["path"])
        assert (await _fetch(client, feed["path"])).status_code == 429
        unknown = _random_path()
        assert (await _fetch(client, unknown)).status_code == 404
        secrets_ = (feed["token"], unknown.rsplit("/", 1)[1].removesuffix(".ics"))
        assert any(rec.name == "slowapi" for rec in caplog.records), "the 429 was not logged"
        for rec in caplog.records:
            text_ = f"{rec.getMessage()} {rec.args!r} {rec.exc_text or ''}"
            assert not any(s in text_ for s in secrets_), rec.name
            assert "/api/v1/calendar/ulcal_" not in text_, rec.name


def _access_record(path: str) -> logging.LogRecord:
    # uvicorn's access format: '%s - "%s %s HTTP/%s" %d'.
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("203.0.113.5:4242", "GET", path, "1.1", 200),
        None,
    )


def test_uvicorn_access_lines_with_a_token_path_are_dropped():
    from src.main import _DropTokenPaths

    f = _DropTokenPaths()
    assert f.filter(_access_record("/api/v1/calendar/ulcal_x.ics")) is False
    assert f.filter(_access_record("/mcp/t/skut_x/")) is False
    assert f.filter(_access_record("/api/v1/tickets")) is True
    assert any(isinstance(x, _DropTokenPaths) for x in logging.getLogger("uvicorn.access").filters)


def _nginx_blocks() -> dict[str, list[list[str]]]:
    """Every statement of ui/nginx.conf, grouped by its innermost block's header."""
    from src.tests.test_nginx_csp import _TOKEN, NGINX_CONF, _strip_comments

    tokens = _TOKEN.findall(_strip_comments(NGINX_CONF.read_text()))
    stack: list[str] = []
    stmt: list[str] = []
    blocks: dict[str, list[list[str]]] = {}
    for tok in tokens:
        if tok == "{":
            stack.append(" ".join(stmt))
            blocks.setdefault(stack[-1], [])
            stmt = []
        elif tok == "}":
            stack.pop()
            stmt = []
        elif tok == ";":
            if stmt and stack:
                blocks[stack[-1]].append(stmt)
            stmt = []
        else:
            stmt.append(tok)
    return blocks


def test_nginx_does_not_log_the_feed_path_and_proxies_it_like_the_api():
    blocks = _nginx_blocks()
    feed_block = blocks.get("location ^~ /api/v1/calendar/")
    assert feed_block is not None, "nginx needs a location ^~ /api/v1/calendar/"
    assert ["access_log", "off"] in feed_block
    api = blocks["location /api/"]
    for name in ("proxy_pass", "proxy_http_version"):
        assert [s for s in feed_block if s[0] == name] == [s for s in api if s[0] == name], name
    for header in ("Host", "X-Forwarded-Proto", "X-Forwarded-For"):
        wanted = [s for s in api if s[:2] == ["proxy_set_header", header]]
        assert wanted and [s for s in feed_block if s[:2] == ["proxy_set_header", header]] == wanted
    # No add_header of its own, so the server-level security headers still apply.
    assert not [s for s in feed_block if s[0] == "add_header"]


def test_nginx_proxy_errors_never_print_a_token_path():
    """R1 WR-04: `access_log off` covers only the access log; a proxy error (a 502 while the api
    restarts during a deploy, an upstream timeout) is logged at `error` with the request line,
    so both token-carrying locations raise their error log to `crit`."""
    blocks = _nginx_blocks()
    for name in (
        "location ^~ /api/v1/calendar/",
        "location ~ ^/(mcp|\\.well-known/oauth-protected-resource)",
    ):
        assert name in blocks, name
        assert ["error_log", "/dev/stderr", "crit"] in blocks[name], name


async def test_a_token_over_its_limit_does_not_spend_its_address_budget(client, feed):
    with _travel():
        # slowapi checks the bottom decorator first and counts every limit checked before a failure
        # (WR-30): the per-token limit sits closest to the function, so refused fetches of one token
        # leave the address's 60/hour untouched.
        codes = [(await _fetch(client, feed["path"])).status_code for _ in range(70)]
        assert codes == [200] * 30 + [429] * 40
        others = [(await _fetch(client, _random_path())).status_code for _ in range(31)]
        assert others == [404] * 30 + [429]


# ── What the calendar carries (Task 3; D-26, D-27, A11, Pitfall 9) ─────────────────────────


def _events(body: str) -> list[dict[str, str]]:
    """The VEVENTs of a calendar as {property: raw value}, lines unfolded."""
    events: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in body.replace("\r\n ", "").split("\r\n"):
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT":
            assert current is not None
            events.append(current)
            current = None
        elif current is not None:
            name, _, value = line.partition(":")
            assert name not in current, f"repeated {name}"
            current[name] = value
    return events


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def _by_uid(body: str) -> dict[str, dict[str, str]]:
    return {e["UID"]: e for e in _events(body)}


def _uid(meeting_id: int, day: str) -> str:
    return f"meeting-{meeting_id}-{day}@ulbi.soadap.com"


async def _feed_body(client, auth: dict, at: datetime = NOV_9) -> str:
    path = _path((await _create_feed(client, auth, at))["url"])
    r = await _fetch(client, path, at)
    assert r.status_code == 200
    return r.text


async def _signin(client, login, *users, at: datetime = NOV_9) -> list[dict]:
    # Access tokens live 12 h: sign in at the instant the calls are made.
    with _travel(at):
        return [await login(client, u.username) for u in users]


async def _lead_call(client, auth, method: str, path: str, at: datetime, **kwargs):
    with _travel(at):
        r = await client.request(method, f"{API}{path}", headers=auth, **kwargs)
    assert r.status_code in (200, 201, 204), r.text
    return r


async def test_each_feed_holds_only_the_meetings_its_owner_attends(client, lead, alice, bob, login):
    lead_auth, alice_auth, bob_auth = await _signin(client, login, lead, alice, bob)
    team = await _meeting(client, lead_auth)
    # The lead organizes a 1:1 for bob without being in it.
    one_on_one = await _meeting(
        client,
        lead_auth,
        title="1:1 Bob",
        kind="one_on_one",
        audience="selected",
        attendee_ids=[bob.id],
    )

    def ids(body: str) -> set[int]:
        return {int(uid.split("-")[1]) for uid in _uids(body)}

    assert ids(await _feed_body(client, lead_auth)) == {team}
    assert ids(await _feed_body(client, alice_auth)) == {team}
    assert ids(await _feed_body(client, bob_auth)) == {team, one_on_one}


async def test_the_window_is_30_days_back_and_180_days_ahead(client, lead, alice, login):
    (lead_auth,) = await _signin(client, login, lead)
    fetch_at = NOV_9 + timedelta(days=40)  # 2026-12-19 09:00Z, 12:00 Moscow
    ids = {}
    for offset in (-31, -29, 179, 181):
        day = (fetch_at + timedelta(days=offset)).date()
        ids[offset] = await _meeting(
            client,
            lead_auth,
            title=f"Once {offset}",
            recurrence="once",
            start_local=f"{day.isoformat()}T12:00",
        )
    (alice_later,) = await _signin(client, login, alice, at=fetch_at)
    body = await _feed_body(client, alice_later, fetch_at)
    found = {int(uid.split("-")[1]) for uid in _uids(body)}
    assert found == {ids[-29], ids[179]}


async def test_a_skip_and_a_cancelled_series_are_cancelled_events(client, lead, alice, login):
    (lead_auth,) = await _signin(client, login, lead)
    sync = await _meeting(client, lead_auth)  # Thursdays 20:00 Moscow from 2026-11-05
    other = await _meeting(client, lead_auth, title="Retro", start_local="2026-11-06T18:00")
    await _lead_call(
        client,
        lead_auth,
        "PUT",
        f"/meetings/{sync}/occurrences/2026-11-12/exception",
        NOV_9,
        json={"action": "skip"},
    )
    cancel_at = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)  # after the 11-19 call
    lead_later, alice_later = await _signin(client, login, lead, alice, at=cancel_at)
    await _lead_call(client, lead_later, "POST", f"/meetings/{sync}/cancel", cancel_at)

    events = _by_uid(await _feed_body(client, alice_later, cancel_at + timedelta(hours=1)))
    sync_events = {uid: e for uid, e in events.items() if uid.startswith(f"meeting-{sync}-")}
    assert sync_events, "a series cancelled in the window stays in the feed"
    for uid, event in sync_events.items():
        day = uid.split("-", 2)[2].split("@")[0]
        held = day in ("2026-11-05", "2026-11-19")  # took place before the cancel
        assert event["STATUS"] == ("CONFIRMED" if held else "CANCELLED"), day
        assert event["SUMMARY"] == ("Thursday sync" if held else "Cancelled: Thursday sync"), day
    assert sync_events[_uid(sync, "2026-11-12")]["STATUS"] == "CANCELLED"  # the skip
    assert sync_events[_uid(sync, "2026-11-26")]["STATUS"] == "CANCELLED"
    for uid, event in events.items():
        if uid.startswith(f"meeting-{other}-"):
            assert (event["STATUS"], event["SUMMARY"]) == ("CONFIRMED", "Retro")


async def test_a_moved_occurrence_keeps_its_uid_and_bumps_its_sequence(client, lead, alice, login):
    lead_auth, alice_auth = await _signin(client, login, lead, alice)
    sync = await _meeting(client, lead_auth)  # created at NOV_9
    moved_at = NOV_9 + timedelta(hours=2, minutes=7)
    await _lead_call(
        client,
        lead_auth,
        "PUT",
        f"/meetings/{sync}/occurrences/2026-11-19/exception",
        moved_at,
        json={"action": "move", "start_local": "2026-11-20T21:00"},
    )
    fetch_at = NOV_9 + timedelta(hours=3)
    body = await _feed_body(client, alice_auth, fetch_at)
    events = _by_uid(body)
    moved = events[_uid(sync, "2026-11-19")]
    untouched = events[_uid(sync, "2026-11-26")]
    assert moved["DTSTART"] == "20261120T180000Z"  # 21:00 Moscow
    assert moved["DTEND"] == "20261120T190000Z"
    assert int(moved["SEQUENCE"]) > int(untouched["SEQUENCE"]) == 0
    assert moved["DTSTAMP"] == "20261109T110700Z"  # the move's instant
    assert untouched["DTSTAMP"] == "20261109T090000Z"  # the create's instant
    assert sum(uid == _uid(sync, "2026-11-19") for uid in _uids(body)) == 1

    # No change in between: the same bytes, now and ten minutes later.
    path = _path((await _create_feed(client, alice_auth, fetch_at))["url"])
    first = (await _fetch(client, path, fetch_at)).content
    assert (await _fetch(client, path, fetch_at)).content == first
    assert (await _fetch(client, path, fetch_at + timedelta(minutes=10))).content == first

    # A series edit touches every occurrence.
    with _travel(fetch_at):
        series = await client.get(f"{API}/meetings/{sync}", headers=lead_auth)
    edited_at = fetch_at + timedelta(minutes=20)
    await _lead_call(
        client,
        lead_auth,
        "PATCH",
        f"/meetings/{sync}",
        edited_at,
        json={"title": "Weekly sync", "revision": series.json()["revision"]},
    )
    after = _by_uid((await _fetch(client, path, edited_at)).text)
    assert after[_uid(sync, "2026-11-19")]["SEQUENCE"] == "2"
    assert after[_uid(sync, "2026-11-19")]["DTSTAMP"] == "20261109T122000Z"  # the latest change
    assert after[_uid(sync, "2026-11-26")]["SEQUENCE"] == "1"
    assert after[_uid(sync, "2026-11-26")]["DTSTAMP"] == "20261109T122000Z"
    assert after[_uid(sync, "2026-11-26")]["SUMMARY"] == "Weekly sync"


async def test_description_is_the_plain_agenda_and_the_tracker_link(client, lead, alice, login):
    from src.core.config import settings

    lead_auth, alice_auth = await _signin(client, login, lead, alice)
    agenda = "## Plan\n\n**Bold** point, see [notes](https://docs.example/n); done.\n\n" + (
        "word " * 800
    )
    with_link = await _meeting(
        client, lead_auth, agenda_md=agenda, call_url="https://meet.example.com/abc-def"
    )
    bare = await _meeting(client, lead_auth, title="No link", start_local="2026-11-06T18:00")
    events = _by_uid(await _feed_body(client, alice_auth))

    event = events[_uid(with_link, "2026-11-12")]
    description = _unescape(event["DESCRIPTION"])
    link = f"{settings.PUBLIC_UI_URL}/meetings?occ={with_link}:2026-11-12"
    assert description.endswith("\n\n" + link)
    text_part = description.removesuffix("\n\n" + link)
    assert text_part.startswith("Plan\n\nBold point, see notes (https://docs.example/n); done.")
    assert "**" not in text_part and "##" not in text_part
    assert len(text_part) <= 2000 and text_part.endswith("…")
    assert event["URL"] == "https://meet.example.com/abc-def"
    assert _unescape(event["LOCATION"]) == "https://meet.example.com/abc-def"

    plain = events[_uid(bare, "2026-11-13")]
    assert _unescape(plain["DESCRIPTION"]) == (
        f"{settings.PUBLIC_UI_URL}/meetings?occ={bare}:2026-11-13"
    )
    assert "URL" not in plain and "LOCATION" not in plain


async def test_the_feed_carries_no_account_data(client, mk_user, login):
    organizer = await mk_user("kestrel.o", "Kestrel Organizer", role="lead")
    owner = await mk_user("zorya.k", "Zorya Kim")
    mate = await mk_user("quill.v", "Quill Vance")
    async with SessionLocal() as db:
        for user, email in ((organizer, "kestrel@example.org"), (owner, "zorya@example.org")):
            (await db.get(User, user.id)).email = email
        (await db.get(User, mate.id)).email = "quill@example.org"
        await db.commit()
    org_auth, owner_auth, mate_auth = await _signin(client, login, organizer, owner, mate)
    team = await _meeting(client, org_auth)
    pair = await _meeting(
        client,
        org_auth,
        title="Pairing",
        audience="selected",
        attendee_ids=[owner.id, mate.id, organizer.id],
    )
    reason = "dentist-appointment-xyzzy"
    for auth, meeting, response in (
        (mate_auth, team, {"response": "cant", "reason": reason}),
        (owner_auth, pair, {"response": "maybe", "reason": "maybe-reason-plugh"}),
    ):
        await _lead_call(
            client,
            auth,
            "PUT",
            f"/meetings/{meeting}/occurrences/2026-11-12/rsvp",
            NOV_9,
            json=response,
        )
    body = await _feed_body(client, owner_auth)
    assert _uid(pair, "2026-11-12") in _uids(body)
    names = {
        line.split(":", 1)[0].split(";", 1)[0]
        for line in body.replace("\r\n ", "").split("\r\n")
        if line
    }
    assert not names & {"ATTENDEE", "ORGANIZER", "CONTACT"}
    for user, email in (
        (organizer, "kestrel@example.org"),
        (owner, "zorya@example.org"),
        (mate, "quill@example.org"),
    ):
        for value in (user.username, user.name, email):
            assert value not in body, value
    for value in (reason, "maybe-reason-plugh", "cant", "maybe", "going"):
        assert value not in body, value


async def test_last_fetched_at_is_touched_at_most_once_an_hour(client, alice, login):
    (auth,) = await _signin(client, login, alice)

    async def status(at: datetime) -> dict:
        with _travel(at):
            r = await client.get(f"{API}/calendar/feed", headers=auth)
        assert r.status_code == 200
        return r.json()

    assert await status(NOV_9) == {"active": False, "created_at": None, "last_fetched_at": None}
    path = _path((await _create_feed(client, auth))["url"])
    first = await status(NOV_9)
    assert first["active"] is True and first["last_fetched_at"] is None
    assert first["created_at"].startswith("2026-11-09T09:00:00")

    def stamp(value: str) -> datetime:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    assert (await _fetch(client, path, NOV_9)).status_code == 200
    assert stamp((await status(NOV_9))["last_fetched_at"]) == NOV_9
    later = NOV_9 + timedelta(minutes=10)
    assert (await _fetch(client, path, later)).status_code == 200
    assert stamp((await status(later))["last_fetched_at"]) == NOV_9
    hour = NOV_9 + timedelta(minutes=61)
    assert (await _fetch(client, path, hour)).status_code == 200
    assert stamp((await status(hour))["last_fetched_at"]) == hour

    with _travel(hour):
        assert (await client.delete(f"{API}/calendar/feed", headers=auth)).status_code == 204
    assert await status(hour) == {"active": False, "created_at": None, "last_fetched_at": None}
    assert (await _fetch(client, path, hour)).status_code == 404


async def test_regenerating_keeps_one_row_and_kills_the_old_url(client, alice, login):
    (auth,) = await _signin(client, login, alice)
    first = _path((await _create_feed(client, auth))["url"])
    second = _path((await _create_feed(client, auth))["url"])
    assert first != second
    async with SessionLocal() as db:
        count = (await db.execute(text("SELECT count(*) FROM calendar_feeds"))).scalar_one()
    assert count == 1
    _assert_bare_404(await _fetch(client, first))
    assert (await _fetch(client, second)).status_code == 200


async def test_the_calendar_is_rendered_after_the_commit(client, lead, alice, login, monkeypatch):
    from src.services import calendar_feed_service

    lead_auth, alice_auth = await _signin(client, login, lead, alice)
    await _meeting(client, lead_auth)
    path = _path((await _create_feed(client, alice_auth))["url"])

    sessions: list = []
    seen: list[bool] = []
    real_load, real_render = calendar_feed_service.load_feed, calendar_feed_service.render_feed

    async def load_spy(db, **kwargs):
        sessions.append(db)
        return await real_load(db, **kwargs)

    def render_spy(data):
        seen.append(sessions[-1].in_transaction())
        return real_render(data)

    monkeypatch.setattr(calendar_feed_service, "load_feed", load_spy)
    monkeypatch.setattr(calendar_feed_service, "render_feed", render_spy)
    assert (await _fetch(client, path)).status_code == 200
    assert seen == [False]


# ── The account lifecycle (07-15, D-26): a lead reset and a deactivation delete the feed ──


async def _feed_rows(user_id: int) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                text("SELECT count(*) FROM calendar_feeds WHERE user_id = :u"), {"u": user_id}
            )
        ).scalar_one()


async def _status(client, auth: dict) -> dict:
    with _travel():
        r = await client.get(f"{API}/calendar/feed", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _own_password(client, username: str, current: str, new: str) -> dict:
    """Sign in with `current` and set `new` (a forced change after a reset, or a self change);
    answers the new session's headers."""
    with _travel():
        r = await client.post(f"{API}/auth/login", json={"username": username, "password": current})
        assert r.status_code == 200, r.status_code
        auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = await client.post(
            f"{API}/auth/change-password",
            headers=auth,
            json={"current_password": current, "new_password": new},
        )
    assert r.status_code == 200, r.status_code
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_a_lead_reset_over_rest_deletes_the_feed_for_good(client, feed, alice):
    with _travel():
        r = await client.post(f"{API}/users/{alice.id}/reset-password", headers=feed["lead_auth"])
    assert r.status_code == 200, r.status_code
    temp = r.json()["temporary_password"]
    assert await _feed_rows(alice.id) == 0
    _assert_bare_404(await _fetch(client, feed["path"]))
    # alice sets her own password: the old URL stays dead, and she has no feed until she
    # creates a new one.
    auth = await _own_password(client, alice.username, temp, "new-pw-87654321")
    _assert_bare_404(await _fetch(client, feed["path"]))
    assert (await _status(client, auth))["active"] is False


async def test_a_cli_reset_deletes_the_feed(client, feed, alice):
    """The CLI's `reset-password` is `user_service.reset_password` with the SYSTEM actor."""
    from src.services import user_service
    from src.services.authz import SYSTEM

    async with SessionLocal() as db:
        await user_service.reset_password(db, actor=SYSTEM, user_id=alice.id)
        await db.commit()
    assert await _feed_rows(alice.id) == 0
    _assert_bare_404(await _fetch(client, feed["path"]))


async def test_a_deactivation_deletes_the_feed_and_a_reactivation_does_not_revive_it(
    client, feed, alice
):
    with _travel():
        r = await client.delete(f"{API}/users/{alice.id}", headers=feed["lead_auth"])
    assert r.status_code == 204, r.status_code
    assert await _feed_rows(alice.id) == 0
    _assert_bare_404(await _fetch(client, feed["path"]))
    with _travel():
        r = await client.post(f"{API}/users/{alice.id}/reactivate", headers=feed["lead_auth"])
    assert r.status_code == 200, r.status_code
    _assert_bare_404(await _fetch(client, feed["path"]))
    with _travel():
        r = await client.post(
            f"{API}/auth/login", json={"username": alice.username, "password": "pw-12345678"}
        )
    assert r.status_code == 200, r.status_code
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await _status(client, auth))["active"] is False


async def test_a_self_password_change_keeps_the_feed(client, feed, alice):
    auth = await _own_password(client, alice.username, "pw-12345678", "new-pw-87654321")
    assert await _feed_rows(alice.id) == 1
    assert (await _fetch(client, feed["path"])).status_code == 200
    assert (await _status(client, auth))["active"] is True
