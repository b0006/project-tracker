"""Email-link sign-in (AUTH-PL-02, D-06..D-10, D-12, D-14, A2): one email with a link and a
6-digit code, spent by a POST, single use, 15 minutes, rate-limited, and the same answer whether
or not an account uses the address.

The mail backend in tests is `console` (the default outside production): requests only queue
outbox rows, and the tests read the link and the code from those rows. Nothing is sent.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import decode_token, hash_password
from src.main import app
from src.models import AuthLink, OutboundEmail, User
from src.services import auth_link_service

REQUEST = "/api/v1/auth/email-link"
CONSUME = "/api/v1/auth/email-link/consume"
CODE = "/api/v1/auth/email-link/code"
ACCEPTED = {
    "message": "If an account uses this address, we sent a sign-in link. It works for 15 minutes."
}
ADDRESS = "member@example.com"
_COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME
_TOKEN_RE = re.compile(r"/signin/link#([A-Za-z0-9_-]+)")
_CODE_RE = re.compile(r"code: ([0-9]{6})")


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi keeps its counters in process memory: start and end clean, and lift the limits so
    # only the tests that lower them on purpose ever see a 429.
    for name in (
        "EMAIL_LINK_RATE_LIMIT",
        "EMAIL_LINK_GLOBAL_RATE_LIMIT",
        "LINK_SPEND_RATE_LIMIT",
        "LINK_SPEND_GLOBAL_RATE_LIMIT",
    ):
        monkeypatch.setattr(settings, name, "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


async def _set_email(user_id: int, email: str | None) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(email=email))
        await db.commit()


async def _outbox() -> list[OutboundEmail]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(OutboundEmail).order_by(OutboundEmail.id))).scalars().all()
        )


def _secrets(row: OutboundEmail) -> tuple[str, str]:
    """The link token and the code from a queued sign-in mail (read before any worker tick)."""
    assert row.body_text is not None
    token = _TOKEN_RE.search(row.body_text)
    code = _CODE_RE.search(row.body_text)
    assert token and code, row.body_text
    return token.group(1), code.group(1)


@pytest.fixture
async def emailed(member: User) -> User:
    await _set_email(member.id, ADDRESS)
    return member


async def test_tracer_request_link_then_consume_signs_in_with_a_link_session(
    client: AsyncClient, emailed: User
):
    r = await client.post(REQUEST, json={"email": ADDRESS})
    assert r.status_code == 202, r.text
    assert r.json() == ACCEPTED

    rows = await _outbox()
    assert len(rows) == 1
    assert rows[0].kind == "login_link"
    assert rows[0].to_email == ADDRESS
    assert "/signin/link#" in (rows[0].body_text or "")
    assert rows[0].body_text.startswith("Sign in to Ulbi Tracker:\n" + settings.PUBLIC_UI_URL)
    token, code = _secrets(rows[0])
    assert len(code) == 6

    async with SessionLocal() as db:
        (link,) = (await db.execute(select(AuthLink))).scalars().all()
    assert link.purpose == "login" and link.user_id == emailed.id
    assert link.token_hash != token and link.code_hash not in (None, code)
    assert (link.expires_at - link.created_at).total_seconds() == 15 * 60

    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["id"] == emailed.id
    assert body["user"]["email"] == ADDRESS
    refresh_cookie = r.cookies[_COOKIE]
    access = decode_token(body["access_token"])
    assert access.amr == "link"
    assert access.auth_time is not None
    assert abs((datetime.now(UTC) - access.auth_time).total_seconds()) <= 1.5

    # Neither the refresh JWT nor an access JWT minted from it carries the link claims (D-10).
    refresh = decode_token(refresh_cookie)
    assert refresh.amr is None and refresh.auth_time is None
    client.cookies.clear()
    client.cookies.set(_COOKIE, refresh_cookie)
    r = await client.post("/api/v1/auth/refresh")
    client.cookies.clear()
    assert r.status_code == 200, r.text
    refreshed = decode_token(r.json()["access_token"])
    assert refreshed.amr is None and refreshed.auth_time is None


# ── helpers for the behaviour tests ────────────────────────────────────────────


async def _request(client: AsyncClient, email: str = ADDRESS):
    r = await client.post(REQUEST, json={"email": email})
    assert r.status_code == 202, r.text
    return r


async def _request_secrets(client: AsyncClient, email: str = ADDRESS) -> tuple[str, str]:
    """Ask for a link and return the token and code of the mail it queued."""
    await _request(client, email)
    rows = await _outbox()
    return _secrets(rows[-1])


def _assert_invalid_link(r) -> None:
    assert r.status_code == 400, r.text
    assert r.json() == {
        "detail": "This sign-in link or code is invalid or has expired. Ask for a new one.",
        "code": "invalid_link",
    }


async def _outbox_count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one()


async def _links() -> list[AuthLink]:
    async with SessionLocal() as db:
        return list((await db.execute(select(AuthLink).order_by(AuthLink.id))).scalars().all())


async def _user(user_id: int) -> User:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        assert u is not None
        return u


async def _set(user_id: int, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


# ── the 6-digit code ───────────────────────────────────────────────────────────


async def test_the_emailed_code_signs_in_once_with_a_link_session(
    client: AsyncClient, emailed: User
):
    token, code = await _request_secrets(client)
    client.cookies.clear()
    # The address is matched case-insensitively and trimmed, as the request was.
    r = await client.post(CODE, json={"email": "  MEMBER@Example.COM ", "code": code})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == emailed.id
    assert _COOKIE in r.cookies
    access = decode_token(r.json()["access_token"])
    assert access.amr == "link" and access.auth_time is not None

    # Single use: the same code, and the same link's token, are spent.
    _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": code}))
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))


async def test_a_wrong_code_is_counted_even_though_the_answer_is_an_error(
    client: AsyncClient, emailed: User
):
    _, code = await _request_secrets(client)
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": wrong}))
    (link,) = await _links()
    assert link.attempts == 1  # committed before the error went out
    assert link.used_at is None


async def test_five_wrong_codes_kill_the_code_but_never_the_token(
    client: AsyncClient, emailed: User
):
    # WR-04: anyone who knows the address can send wrong codes; only the guessable code dies.
    token, code = await _request_secrets(client)
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    for _ in range(5):
        _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": wrong}))
    (link,) = await _links()
    assert link.attempts == 5
    _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": code}))
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == emailed.id


async def test_the_daily_wrong_code_budget_spans_links_and_spares_the_token(
    client: AsyncClient, emailed: User, monkeypatch: pytest.MonkeyPatch, caplog
):
    # WR-05: 5 wrong codes per link times 10 links a day would let a guesser grind the code
    # space; the per-user budget, summed across links, stops the code path long before that.
    monkeypatch.setattr(settings, "LINK_CODE_MAX_WRONG_PER_DAY", 6)
    _, code = await _request_secrets(client)
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    for _ in range(5):
        _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": wrong}))
    _, code = await _request_secrets(client)
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": wrong}))

    token, code = await _request_secrets(client)
    with caplog.at_level(logging.WARNING, logger="tracker.signin"):
        _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": code}))
    assert [r.getMessage() for r in caplog.records if "budget" in r.getMessage()] == [
        f"sign-in code budget spent user={emailed.id}"
    ]
    links = await _links()
    assert [link.attempts for link in links] == [5, 1, 0]  # not even compared
    assert links[-1].used_at is None
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text


async def test_a_code_for_an_unknown_address_is_refused_without_a_write(
    client: AsyncClient, emailed: User
):
    await _request_secrets(client)
    _assert_invalid_link(
        await client.post(CODE, json={"email": "nobody@example.com", "code": "123456"})
    )
    (link,) = await _links()
    assert link.attempts == 0


async def test_the_code_must_be_six_digits(client: AsyncClient, emailed: User):
    for bad in ("12345", "1234567", "12a456", ""):
        r = await client.post(CODE, json={"email": ADDRESS, "code": bad})
        assert r.status_code == 422, r.text


# ── expiry and supersede ───────────────────────────────────────────────────────

T0 = datetime(2026, 11, 11, 9, 0, tzinfo=UTC)


async def test_a_link_works_until_fifteen_minutes(client: AsyncClient, emailed: User):
    with time_machine.travel(T0, tick=False) as traveller:
        token, _ = await _request_secrets(client)
        traveller.move_to(T0 + timedelta(minutes=14, seconds=59))
        r = await client.post(CONSUME, json={"token": token})
        assert r.status_code == 200, r.text


async def test_a_link_is_dead_after_fifteen_minutes(client: AsyncClient, emailed: User):
    with time_machine.travel(T0, tick=False) as traveller:
        token, code = await _request_secrets(client)
        traveller.move_to(T0 + timedelta(minutes=15, seconds=1))
        _assert_invalid_link(await client.post(CONSUME, json={"token": token}))
        _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": code}))


async def test_a_new_request_supersedes_the_older_link(client: AsyncClient, emailed: User):
    first_token, first_code = await _request_secrets(client)
    second_token, second_code = await _request_secrets(client)
    if first_code != second_code:  # one in a million they collide; then the check says nothing
        _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": first_code}))
    _assert_invalid_link(await client.post(CONSUME, json={"token": first_token}))
    r = await client.post(CODE, json={"email": ADDRESS, "code": second_code})
    assert r.status_code == 200, r.text
    _assert_invalid_link(await client.post(CONSUME, json={"token": second_token}))


async def test_a_second_request_still_leaves_the_newest_token_working(
    client: AsyncClient, emailed: User
):
    await _request_secrets(client)
    token, _ = await _request_secrets(client)
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text


# ── the request never tells whether the account exists ─────────────────────────


async def _assert_silent(client: AsyncClient, email: str, reference: bytes) -> None:
    before = await _outbox_count()
    r = await client.post(REQUEST, json={"email": email})
    assert r.status_code == 202, r.text
    assert r.content == reference
    assert await _outbox_count() == before


async def _reference(client: AsyncClient) -> bytes:
    """The body a real account's request gets (queues one mail)."""
    r = await _request(client)
    return r.content


async def test_unknown_address_gets_the_same_answer_and_no_mail(client: AsyncClient, emailed: User):
    ref = await _reference(client)
    await _assert_silent(client, "nobody@example.com", ref)


async def test_both_paths_take_at_least_the_minimum_answer_time(
    client: AsyncClient, emailed: User, monkeypatch: pytest.MonkeyPatch
):
    # WR-03: a live account does more DB work than an unknown address; both are padded.
    monkeypatch.setattr(settings, "EMAIL_LINK_MIN_RESPONSE_SECONDS", 0.2)
    for address in (ADDRESS, "nobody@example.com"):
        started = time.monotonic()
        r = await client.post(REQUEST, json={"email": address})
        elapsed = time.monotonic() - started
        assert r.status_code == 202, r.text
        assert 0.2 <= elapsed < 1.5, (address, elapsed)
    assert len(await _outbox()) == 1


async def test_deactivated_account_gets_the_same_answer_and_no_mail(
    client: AsyncClient, emailed: User, mk_user
):
    ref = await _reference(client)
    gone = await mk_user("gone", "Gone")
    await _set(gone.id, email="gone@example.com", is_active=False)
    await _assert_silent(client, "gone@example.com", ref)


async def test_system_user_gets_the_same_answer_and_no_mail(client: AsyncClient, emailed: User):
    ref = await _reference(client)
    async with SessionLocal() as db:
        db.add(
            User(
                username="github",
                name="GitHub",
                password_hash=hash_password("unused-password-1"),
                is_active=True,
                role="member",
                is_system=True,
                email="system@example.com",
            )
        )
        await db.commit()
    await _assert_silent(client, "system@example.com", ref)


async def test_the_fourth_request_in_fifteen_minutes_sends_nothing(
    client: AsyncClient, emailed: User
):
    ref = await _reference(client)
    await _request(client)
    await _request(client)
    assert await _outbox_count() == 3
    await _assert_silent(client, ADDRESS, ref)


async def test_the_eleventh_request_in_a_day_sends_nothing(
    client: AsyncClient, emailed: User, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "EMAIL_LINK_PER_ADDRESS_15M", 100)
    ref = await _reference(client)
    for _ in range(9):
        await _request(client)
    assert await _outbox_count() == 10
    await _assert_silent(client, ADDRESS, ref)


async def test_the_global_hourly_cap_sends_nothing_and_warns(
    client: AsyncClient, emailed: User, monkeypatch: pytest.MonkeyPatch, caplog
):
    monkeypatch.setattr(settings, "EMAIL_GLOBAL_HOURLY_CAP", 2)
    ref = await _reference(client)
    await _request(client)
    with caplog.at_level(logging.WARNING, logger="tracker.signin"):
        await _assert_silent(client, ADDRESS, ref)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.getMessage() for r in warnings] == ["email-link global cap reached; nothing queued"]


async def test_a_disabled_backend_gets_the_same_answer_and_no_mail(
    client: AsyncClient, emailed: User, monkeypatch: pytest.MonkeyPatch
):
    ref = await _reference(client)
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "disabled")
    await _assert_silent(client, ADDRESS, ref)


# ── who may spend a link ───────────────────────────────────────────────────────


async def test_a_deactivated_users_live_link_and_code_are_invalid_link(
    client: AsyncClient, emailed: User
):
    token, code = await _request_secrets(client)
    await _set(emailed.id, is_active=False)
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))
    _assert_invalid_link(await client.post(CODE, json={"email": ADDRESS, "code": code}))


async def test_a_verify_email_token_never_signs_in(client: AsyncClient, emailed: User):
    async with SessionLocal() as db:
        user = await db.get(User, emailed.id)
        issued = await auth_link_service.create_link(
            db,
            user=user,
            purpose="verify_email",
            ttl=timedelta(hours=48),
            email=ADDRESS,
            created_by_id=None,
            with_code=False,
            now=datetime.now(UTC),
        )
        await db.commit()
    _assert_invalid_link(await client.post(CONSUME, json={"token": issued.token}))
    (link,) = await _links()
    assert link.used_at is None


async def test_an_unknown_token_is_invalid_link(client: AsyncClient, emailed: User):
    _assert_invalid_link(await client.post(CONSUME, json={"token": "not-a-real-token"}))


async def test_a_link_sent_before_an_email_change_no_longer_works(
    client: AsyncClient, emailed: User, lead_auth: dict
):
    token, code = await _request_secrets(client)
    r = await client.patch(
        f"/api/v1/users/{emailed.id}", json={"email": "new@example.com"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))
    _assert_invalid_link(await client.post(CODE, json={"email": "new@example.com", "code": code}))


async def test_spending_a_login_link_verifies_the_address(client: AsyncClient, emailed: User):
    assert (await _user(emailed.id)).email_verified_at is None
    token, _ = await _request_secrets(client)
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text
    assert (await _user(emailed.id)).email_verified_at is not None
    assert r.json()["user"]["email_verified"] is True


async def test_a_lead_login_link_signs_in_but_never_verifies(
    client: AsyncClient, emailed: User, lead: User
):
    async with SessionLocal() as db:
        user = await db.get(User, emailed.id)
        issued = await auth_link_service.create_link(
            db,
            user=user,
            purpose="lead_login",
            ttl=timedelta(hours=24),
            email=None,
            created_by_id=lead.id,
            with_code=False,
            now=datetime.now(UTC),
        )
        await db.commit()
    r = await client.post(CONSUME, json={"token": issued.token})
    assert r.status_code == 200, r.text
    assert decode_token(r.json()["access_token"]).amr == "link"
    assert (await _user(emailed.id)).email_verified_at is None


async def test_two_concurrent_spends_of_one_link_succeed_exactly_once(file_db):
    first, second = file_db
    now = datetime.now(UTC)
    async with first() as db:
        user = User(username="racer", name="Racer", password_hash="x", role="member", email=ADDRESS)
        db.add(user)
        await db.flush()
        issued = await auth_link_service.create_link(
            db,
            user=user,
            purpose="login",
            ttl=timedelta(minutes=15),
            email=ADDRESS,
            created_by_id=None,
            with_code=True,
            now=now,
        )
        await db.commit()
        link_id = issued.row.id

    async def spend(factory) -> bool:
        async with factory() as db:
            ok = await auth_link_service.claim(db, link_id=link_id, now=now)
            await db.commit()
            return ok

    results = await asyncio.gather(spend(first), spend(second))
    assert sorted(results) == [False, True]


# ── options ────────────────────────────────────────────────────────────────────


async def test_options_follow_the_mail_backend_and_the_github_settings(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    r = await client.get("/api/v1/auth/options")
    assert r.status_code == 200, r.text
    assert r.json() == {"email_login": True, "password_login": True, "registration": False}

    monkeypatch.setattr(settings, "EMAIL_BACKEND", "disabled")
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "ghp_test_only_not_real")
    monkeypatch.setattr(settings, "GITHUB_ORG", "ulbi-project-group-12")
    r = await client.get("/api/v1/auth/options")
    assert r.json() == {"email_login": False, "password_login": True, "registration": True}

    monkeypatch.setattr(settings, "GITHUB_ORG", " ")
    assert (await client.get("/api/v1/auth/options")).json()["registration"] is False


# ── rate limits ────────────────────────────────────────────────────────────────


async def test_the_per_client_request_limit_answers_429_rate_limited(
    emailed: User, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "EMAIL_LINK_RATE_LIMIT", "2/15minutes")
    transport = ASGITransport(app=app, client=("198.51.100.21", 1234))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        codes = [(await c.post(REQUEST, json={"email": ADDRESS})).status_code for _ in range(2)]
        r = await c.post(REQUEST, json={"email": ADDRESS})
    assert codes == [202, 202]
    assert r.status_code == 429, r.text
    assert r.json().get("code") == "rate_limited", r.text
    # Another client still gets through: the per-client limit is not the global one.
    transport = ASGITransport(app=app, client=("198.51.100.22", 1234))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        assert (await c.post(REQUEST, json={"email": ADDRESS})).status_code == 202


async def test_the_per_client_spend_limit_answers_429_rate_limited(
    emailed: User, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "LINK_SPEND_RATE_LIMIT", "4/15minutes")
    transport = ASGITransport(app=app, client=("198.51.100.23", 1234))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        for _ in range(2):
            _assert_invalid_link(await c.post(CONSUME, json={"token": "nope"}))
            _assert_invalid_link(await c.post(CODE, json={"email": ADDRESS, "code": "000000"}))
        r_consume = await c.post(CONSUME, json={"token": "nope"})
        r_code = await c.post(CODE, json={"email": ADDRESS, "code": "000000"})
    # IN-01: both routes draw on one per-client bucket of 4.
    assert r_consume.status_code == 429 and r_code.status_code == 429
    assert r_code.json().get("code") == "rate_limited", r_code.text


async def test_the_global_spend_limit_is_one_bucket_for_both_routes(
    emailed: User, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "LINK_SPEND_GLOBAL_RATE_LIMIT", "3/hour")
    statuses = []
    for i in range(4):
        transport = ASGITransport(app=app, client=(f"198.51.100.{30 + i}", 1234))
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            path, body = (
                (CONSUME, {"token": "nope"})
                if i % 2 == 0
                else (CODE, {"email": ADDRESS, "code": "000000"})
            )
            statuses.append((await c.post(path, json=body)).status_code)
    assert statuses == [400, 400, 400, 429]


@pytest.mark.parametrize(
    ("handler", "global_key"),
    [
        ("request_email_link", "_email_link_global_key"),
        ("consume_email_link", "_link_spend_global_key"),
        ("sign_in_with_code", "_link_spend_global_key"),
    ],
)
def test_the_per_client_limit_is_evaluated_before_the_global_one(handler, global_key):
    # Callable limits are dynamic: slowapi checks them in decorator order, bottom first, and
    # counts every limit it checks before the first failure (Pattern 6). The per-client one must
    # be first so one client cannot drain the global bucket.
    groups = limiter._dynamic_route_limits[f"src.api.v1.auth.{handler}"]
    keys = [g.key_function.__name__ for g in groups]
    assert keys == ["get_remote_address", global_key], keys


# ── logs ───────────────────────────────────────────────────────────────────────


async def test_a_full_cycle_logs_no_token_code_or_address(
    client: AsyncClient, emailed: User, caplog
):
    # INFO is the level the api runs at; DEBUG would add the DB driver's own parameter dumps.
    with caplog.at_level(logging.INFO):
        token, code = await _request_secrets(client)
        wrong = f"{(int(code) + 1) % 10**6:06d}"
        await client.post(CODE, json={"email": ADDRESS, "code": wrong})
        r = await client.post(CODE, json={"email": ADDRESS, "code": code})
        assert r.status_code == 200, r.text
        await client.post(CONSUME, json={"token": token})
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "login link issued" in text
    for secret in (token, code, ADDRESS, ADDRESS.split("@")[0] + "@"):
        assert secret not in text
