"""The lead's unmapped GitHub accounts prompt (GH-07; D-21; EDGE-7; T-04-40, T-04-43).

`GET /github/unmapped` lists undismissed accounts, newest `last_seen` first, each with up to 3
suggested teammates (`github_service.suggest_users`, pure). `POST /github/unmapped/{id}/map` sets
the teammate's handle and numeric id with `user_service.set_github_login`'s rules and deletes the
row; `POST /github/unmapped/{id}/dismiss` hides it. Mapping never rewrites past events: earlier
moves stay credited to the built-in GitHub account, the next delivery is credited to the mapped
teammate. Lead only, `require_lead` before any lookup.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.errors import ForbiddenError
from src.models import GithubUnmappedAccount, User
from src.services import github_service

from .github_helpers import webhook_secret  # noqa: F401  (a fixture)
from .test_github_identity import _events, _status, _system_id, _ticket, deliver, pr_by

URL = "/api/v1/github/unmapped"
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


# ── Suggestions (pure) ───────────────────────────────────────────────────────────────────────


def _u(uid: int, name: str, username: str, **kw) -> User:
    return User(
        id=uid,
        name=name,
        username=username,
        is_active=kw.get("is_active", True),
        is_system=kw.get("is_system", False),
        github_login=kw.get("github_login"),
    )


IVAN = _u(1, "Ivan Petrov", "ivan")
PETRA = _u(2, "Petra", "petra")
ANNA = _u(3, "Anna", "anna")
TEAM = [ANNA, PETRA, IVAN]


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [("", "", 0), ("anna", "annna", 1), ("kitten", "sitting", 3), ("abc", "", 3), ("ab", "ba", 2)],
)
def test_levenshtein(a: str, b: str, distance: int):
    assert github_service.levenshtein(a, b) == distance
    assert github_service.levenshtein(b, a) == distance


@pytest.mark.parametrize(
    ("login", "expected"),
    [
        ("ivan-petrov", ["Ivan Petrov", "Petra"]),  # exact name token, then the prefix `petr`
        ("IVAN", ["Ivan Petrov"]),  # case-insensitive exact username
        ("annna", ["Anna"]),  # Levenshtein 1
        ("zzz", []),
        ("petra.dev", ["Petra", "Ivan Petrov"]),  # split on `.`; `petrov` shares `petr`
    ],
)
def test_suggest_users(login: str, expected: list[str]):
    assert [u.name for u in github_service.suggest_users(login, TEAM)] == expected


def test_suggestions_skip_inactive_and_system_users():
    users = [
        _u(10, "Ivan Old", "ivan-old", is_active=False),
        _u(11, "GitHub", "github", is_system=True),
        _u(12, "Ivan New", "ivan-new"),
    ]
    assert [u.id for u in github_service.suggest_users("ivan", users)] == [12]
    assert github_service.suggest_users("github", users) == []


def test_at_most_three_ties_by_name_then_id():
    users = [
        _u(5, "Max", "max-b"),
        _u(4, "Max", "max-a"),
        _u(3, "Alex Max", "alex"),
        _u(2, "Zed Max", "zed"),
        _u(1, "Bob", "maxx"),
    ]
    got = github_service.suggest_users("max", users)
    # Four exact token matches (`maxx` is only a prefix match, a lower tier); three kept.
    assert [(u.name, u.id) for u in got] == [("Alex Max", 3), ("Max", 4), ("Max", 5)]
    assert len(github_service.suggest_users("max", users, limit=10)) == 5


# ── Helpers ──────────────────────────────────────────────────────────────────────────────────


async def _account(
    login: str, gh_id: int, *, last_seen: datetime = NOW, dismissed: bool = False
) -> int:
    async with SessionLocal() as db:
        row = GithubUnmappedAccount(
            github_user_id=gh_id,
            login=login,
            first_seen=last_seen,
            last_seen=last_seen,
            sample_ref="feat/UL-1-login",
            dismissed_at=NOW if dismissed else None,
        )
        db.add(row)
        await db.commit()
        return row.id


async def _rows() -> list[GithubUnmappedAccount]:
    async with SessionLocal() as db:
        rows = await db.execute(select(GithubUnmappedAccount).order_by(GithubUnmappedAccount.id))
        return list(rows.scalars())


async def _user(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


async def _set(user_id: int, **fields) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        for k, v in fields.items():
            setattr(user, k, v)
        await db.commit()


# ── Authorization before existence ───────────────────────────────────────────────────────────


async def test_members_get_403_on_all_three(client: AsyncClient, member_auth, bob: User):
    acc = await _account("stranger", 201)
    for method, path, body in (
        ("GET", URL, None),
        ("POST", f"{URL}/{acc}/map", {"user_id": bob.id}),
        ("POST", f"{URL}/{acc}/dismiss", None),
    ):
        r = await client.request(method, path, json=body, headers=member_auth)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
    [row] = await _rows()
    assert row.dismissed_at is None
    assert (await _user(bob.id)).github_login is None


async def test_the_services_refuse_a_member_first(member: User):
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await github_service.list_unmapped(db, actor=member)
        with pytest.raises(ForbiddenError):
            await github_service.map_unmapped(db, actor=member, account_id=999_999, user_id=1)
        with pytest.raises(ForbiddenError):
            await github_service.dismiss_unmapped(db, actor=member, account_id=999_999)


# ── List ─────────────────────────────────────────────────────────────────────────────────────


async def test_list_is_undismissed_newest_first_with_suggestions(
    client: AsyncClient, lead_auth, mk_user
):
    ivan = await mk_user("ivan", "Ivan Petrov")
    await _set(ivan.id, github_login="ivan-old")
    await mk_user("petra", "Petra")
    await mk_user("anna", "Anna")
    older = await _account("ivan-petrov", 301, last_seen=NOW - timedelta(days=1))
    newer = await _account("zzz", 302, last_seen=NOW)
    await _account("gone", 303, dismissed=True)

    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [row["id"] for row in rows] == [newer, older]
    assert rows[0]["login"] == "zzz" and rows[0]["suggestions"] == []
    assert rows[1]["sample_ref"] == "feat/UL-1-login"
    assert datetime.fromisoformat(rows[1]["last_seen"]) == NOW - timedelta(days=1)
    assert rows[1]["suggestions"] == [
        {"user_id": ivan.id, "name": "Ivan Petrov", "username": "ivan", "github_login": "ivan-old"},
        {
            "user_id": rows[1]["suggestions"][1]["user_id"],
            "name": "Petra",
            "username": "petra",
            "github_login": None,
        },
    ]


async def test_list_is_empty_without_accounts(client: AsyncClient, lead_auth):
    r = await client.get(URL, headers=lead_auth)
    assert (r.status_code, r.json()) == (200, [])


# ── Map ──────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_mapping_credits_the_next_delivery_and_keeps_history(
    client: AsyncClient, lead_auth, alice: User, bob: User
):
    a = await _ticket(alice)
    await deliver(client, pr_by("ivan-gh", 404, {1: a}))
    system = await _system_id()
    assert [e.actor_id for e in await _events(a, "STATUS_CHANGE")] == [system]
    [row] = await _rows()

    r = await client.post(f"{URL}/{row.id}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert (r.json()["id"], r.json()["github_login"]) == (bob.id, "ivan-gh")
    me = await _user(bob.id)
    assert (me.github_login, me.github_user_id) == ("ivan-gh", 404)
    assert await _rows() == []
    # The past move stays credited to GitHub.
    assert [e.actor_id for e in await _events(a, "STATUS_CHANGE")] == [system]

    b = await _ticket(alice)
    await deliver(client, pr_by("ivan-gh", 404, {1: b}))
    assert await _status(b) == "IN_PROGRESS"
    assert [e.actor_id for e in await _events(b, "STATUS_CHANGE")] == [bob.id]
    assert await _rows() == []  # not queued again


async def test_mapping_replaces_another_handle(client: AsyncClient, lead_auth, bob: User):
    await _set(bob.id, github_login="bob-old", github_user_id=77)
    acc = await _account("Bob-New", 501)
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 200, r.text
    me = await _user(bob.id)
    assert (me.github_login, me.github_user_id) == ("Bob-New", 501)


async def test_mapping_rebinds_the_id_on_a_case_only_match(
    client: AsyncClient, lead_auth, bob: User
):
    # A different account took the name bob's account used to have (test_github_identity).
    await _set(bob.id, github_login="bob-dev", github_user_id=77)
    acc = await _account("Bob-Dev", 555)
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert (await _user(bob.id)).github_user_id == 555
    assert await _rows() == []


async def test_a_login_another_user_holds_is_409(
    client: AsyncClient, lead_auth, alice: User, bob: User
):
    await _set(alice.id, github_login="STRANGER")
    acc = await _account("stranger", 601)
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "github_login_taken"
    assert len(await _rows()) == 1
    assert (await _user(bob.id)).github_login is None


async def test_an_id_another_user_holds_is_409(
    client: AsyncClient, lead_auth, alice: User, bob: User
):
    await _set(alice.id, github_login="alice-gh", github_user_id=602, is_active=False)
    acc = await _account("someone-else", 602)
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "github_login_taken"
    assert (await _user(bob.id)).github_login is None
    assert len(await _rows()) == 1


async def test_mapping_to_the_system_user_is_409(client: AsyncClient, lead_auth):
    acc = await _account("stranger", 701)
    system = await _system_id()
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": system}, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "system_user"
    assert len(await _rows()) == 1


async def test_mapping_to_a_missing_user_is_404(client: AsyncClient, lead_auth):
    acc = await _account("stranger", 702)
    r = await client.post(f"{URL}/{acc}/map", json={"user_id": 999_999}, headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


async def test_unknown_mapped_or_dismissed_accounts_are_404(
    client: AsyncClient, lead_auth, bob: User, carol: User
):
    dismissed = await _account("gone", 801, dismissed=True)
    mapped = await _account("mapped", 802)
    r = await client.post(f"{URL}/{mapped}/map", json={"user_id": bob.id}, headers=lead_auth)
    assert r.status_code == 200, r.text
    for acc in (999_999, dismissed, mapped):
        for path, body in (
            (f"{URL}/{acc}/map", {"user_id": carol.id}),
            (f"{URL}/{acc}/dismiss", None),
        ):
            r = await client.post(path, json=body, headers=lead_auth)
            assert r.status_code == 404, r.text
            assert r.json()["code"] == "unmapped_account_not_found"
    assert (await _user(carol.id)).github_login is None


# ── Dismiss ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_dismiss_hides_the_row_even_after_later_deliveries(
    client: AsyncClient, lead_auth, alice: User
):
    a = await _ticket(alice)
    await deliver(client, pr_by("stranger", 901, {1: a}))
    [row] = await _rows()
    first_seen = row.last_seen

    r = await client.post(f"{URL}/{row.id}/dismiss", headers=lead_auth)
    assert r.status_code == 204, r.text
    assert r.content == b""
    assert (await client.get(URL, headers=lead_auth)).json() == []

    b = await _ticket(alice)
    await deliver(client, pr_by("stranger", 901, {1: b}))
    [row] = await _rows()
    assert row.dismissed_at is not None and row.last_seen > first_seen
    assert (await client.get(URL, headers=lead_auth)).json() == []
    # The account keeps moving tickets, credited to GitHub.
    assert [e.actor_id for e in await _events(b, "STATUS_CHANGE")] == [await _system_id()]
