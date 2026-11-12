"""Who a GitHub-driven move is credited to (GH-02 binding, GH-07 capture; D-17, D-19, D-21;
Edge rows 6 and 7; T-04-16).

`github_service.resolve_actor`: the numeric id wins once bound (renames are safe, the login is
refreshed only when free); a case-insensitive login match binds the id only for a user with
none; everyone else is the `github` system user, and the account is queued once in
`github_unmapped_accounts`. Bots are never queued; a deactivated teammate is never credited.
"""

from __future__ import annotations

import asyncio
import copy
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import ActivityEvent, GithubUnmappedAccount, Ticket, User
from src.services import github_service, ticket_service, user_service
from src.services.github_parser import ActorRef
from src.worker import loop

from .conftest import _make_sub_lead
from .github_helpers import URL, load_fixture, signed, webhook_secret  # noqa: F401

pytestmark = pytest.mark.usefixtures("webhook_secret", "heartbeat")

NOWHERE = {6: 999_998, 7: 999_999, 8: 999_997}


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


async def _ticket(reporter: User, assignees: list[int] = ()) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title="work",
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=list(assignees),
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _set(user_id: int, **fields) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        for k, v in fields.items():
            setattr(user, k, v)
        await db.commit()


async def _user(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


async def _system_id() -> int:
    async with SessionLocal() as db:
        user = await user_service.github_system_user(db)
        await db.commit()
        return user.id


async def _unmapped() -> list[GithubUnmappedAccount]:
    async with SessionLocal() as db:
        rows = await db.execute(select(GithubUnmappedAccount).order_by(GithubUnmappedAccount.id))
        return list(rows.scalars())


async def _events(ticket_id: int, kind: str) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == kind)
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _status(ticket_id: int) -> str:
    async with SessionLocal() as db:
        return (await db.get(Ticket, ticket_id)).status


_guid = iter(range(1, 10_000))


async def deliver(client: AsyncClient, fixture: dict) -> None:
    raw, headers = signed(fixture, guid=f"1d000000-0000-4000-8000-{next(_guid):012d}")
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202 and r.json()["status"] == "queued", r.text
    await loop.tick(
        now=datetime.now(UTC), session_factory=SessionLocal, client=None, stop=asyncio.Event()
    )


def pr_by(login: str, gh_id: int, keys: dict[int, int], *, name="pull_request_opened_draft"):
    """A PR delivery authored (and sent) by `login` / `gh_id`."""
    fixture = copy.deepcopy(load_fixture(name, keys={**NOWHERE, **keys}))
    who = {"login": login, "id": gh_id, "type": "User"}
    fixture["payload"]["pull_request"]["user"] = dict(who)
    fixture["payload"]["sender"] = dict(who)
    return fixture


def moved_by(events: list[ActivityEvent]) -> list[int | None]:
    return [e.actor_id for e in events]


# ── Binding by login, then by id ────────────────────────────────────────────────────────────


async def test_a_login_match_binds_the_id_and_the_id_survives_a_rename(
    client: AsyncClient, alice: User
):
    await _set(alice.id, github_login="Alice-Dev")
    a = await _ticket(alice)
    await deliver(client, pr_by("alice-dev", 101, {1: a}))
    assert await _status(a) == "IN_PROGRESS"
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [alice.id]
    me = await _user(alice.id)
    assert (me.github_user_id, me.github_login) == (101, "Alice-Dev")  # kept as the lead typed it
    assert await _unmapped() == []

    # Renamed on GitHub: the id still finds alice, and the login follows.
    b = await _ticket(alice)
    await deliver(client, pr_by("alice-new", 101, {1: b}))
    assert moved_by(await _events(b, "STATUS_CHANGE")) == [alice.id]
    me = await _user(alice.id)
    assert (me.github_user_id, me.github_login) == (101, "alice-new")


async def test_a_rename_to_a_login_someone_else_holds_keeps_the_old_login(
    client: AsyncClient, alice: User, bob: User
):
    await _set(alice.id, github_login="alice-dev", github_user_id=101)
    await _set(bob.id, github_login="Alice-New")
    a = await _ticket(alice)
    await deliver(client, pr_by("alice-new", 101, {1: a}))
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [alice.id]
    assert (await _user(alice.id)).github_login == "alice-dev"
    assert (await _user(bob.id)).github_user_id is None  # bob is never bound by alice's id


async def test_a_login_never_rebinds_a_user_who_already_has_another_id(
    client: AsyncClient, alice: User
):
    await _set(alice.id, github_login="alice-dev", github_user_id=101)
    a = await _ticket(alice)
    # A different account that took the name alice used to have.
    await deliver(client, pr_by("Alice-Dev", 555, {1: a}))
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [await _system_id()]
    assert (await _user(alice.id)).github_user_id == 101
    assert [(u.github_user_id, u.login) for u in await _unmapped()] == [(555, "Alice-Dev")]


async def test_a_deactivated_teammate_is_credited_as_github(client: AsyncClient, alice: User):
    await _set(alice.id, github_login="alice-dev", github_user_id=101, is_active=False)
    a = await _ticket(alice)
    await deliver(client, pr_by("alice-dev", 101, {1: a}))
    assert await _status(a) == "IN_PROGRESS"
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [await _system_id()]
    assert await _unmapped() == []  # mapped, so not queued


# ── Unmapped accounts (D-21) ────────────────────────────────────────────────────────────────


async def test_an_unknown_account_still_moves_the_ticket_and_is_queued_once(
    client: AsyncClient, alice: User
):
    a, b = await _ticket(alice), await _ticket(alice)
    await deliver(client, pr_by("stranger", 202, {1: a}))
    assert await _status(a) == "IN_PROGRESS"
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [await _system_id()]
    [row] = await _unmapped()
    assert (row.github_user_id, row.login, row.dismissed_at) == (202, "stranger", None)
    assert row.sample_ref == f"feat/UL-{a}-first-branch"
    first_seen, last_seen = row.first_seen, row.last_seen
    assert first_seen == last_seen

    # The lead dismissed it; a later delivery refreshes it, never re-queues or un-dismisses it.
    async with SessionLocal() as db:
        (await db.get(GithubUnmappedAccount, row.id)).dismissed_at = datetime.now(UTC)
        await db.commit()
    later = pr_by("stranger-renamed", 202, {1: b}, name="pull_request_opened_lowercase_title")
    later["payload"]["pull_request"]["title"] = f"UL-{b} more"
    await deliver(client, later)
    [row] = await _unmapped()
    assert row.first_seen == first_seen and row.last_seen > last_seen
    assert (row.login, row.sample_ref) == ("stranger-renamed", "chore/failci-thing")
    assert row.dismissed_at is not None


async def test_a_bot_moves_nothing_and_is_never_queued(client: AsyncClient, alice: User):
    a = await _ticket(alice)
    fixture = load_fixture("pull_request_opened_bot", keys={9: a, 10: 999_999})
    await deliver(client, fixture)
    assert await _status(a) == "TODO"
    assert await _unmapped() == []
    # A bot's push only links and is not queued either.
    push = load_fixture("push_branch_created", keys={1: a})
    push["payload"]["sender"] = {"login": "dependabot[bot]", "id": 49699333, "type": "Bot"}
    await deliver(client, push)
    assert await _status(a) == "TODO"
    assert await _unmapped() == []


# ── Who each kind of delivery credits ───────────────────────────────────────────────────────


async def test_a_push_credits_the_sender(client: AsyncClient, alice: User, bob: User):
    await _set(bob.id, github_login="bob-gh", github_user_id=9001)
    a = await _ticket(alice)
    push = load_fixture("push_branch_created", keys={1: a})
    push["payload"]["sender"] = {"login": "bob-gh", "id": 9001, "type": "User"}
    await deliver(client, push)
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [bob.id]
    [linked] = await _events(a, "GIT_LINK")
    assert linked.actor_id == bob.id and linked.payload_json["author_login"] == "bob-gh"


async def test_a_review_credits_the_reviewer_and_ci_the_pr_author(
    client: AsyncClient, alice: User, bob: User, carol: User
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _set(alice.id, github_login="soadap")  # the sandbox PR author, bound on first sight
    await _set(bob.id, github_login="bob-gh")
    a = await _ticket(alice, assignees=[carol.id])
    keys = {1: a, **NOWHERE}
    await deliver(client, load_fixture("pull_request_ready_for_review", keys=keys))
    await deliver(client, load_fixture("check_suite_success", keys=keys))
    await deliver(client, load_fixture("pull_request_review_approved", keys=keys))

    by_change = {e.payload_json["change"]: e.actor_id for e in await _events(a, "GIT_LINK")}
    assert by_change == {"linked": alice.id, "ci_changed": alice.id, "review_changed": bob.id}
    assert moved_by(await _events(a, "STATUS_CHANGE")) == [alice.id]
    assert (await _user(alice.id)).github_user_id == 2744130
    assert (await _user(bob.id)).github_user_id == 9001
    assert await _unmapped() == []


# ── resolve_actor directly ──────────────────────────────────────────────────────────────────


async def test_resolve_actor_without_capture_writes_no_row(alice: User):
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        user = await github_service.resolve_actor(
            db, ActorRef("ghost", 303, False), sample_ref="x", now=now, capture=False
        )
        assert user.is_system is True
        await db.commit()
    assert await _unmapped() == []


async def test_the_system_user_is_never_matched_by_login(alice: User):
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        system.github_login = "github"
        await db.flush()
        user = await github_service.resolve_actor(
            db, ActorRef("github", 404, False), sample_ref=None, now=now
        )
        assert user.id == system.id and system.github_user_id is None
        await db.commit()
    [row] = await _unmapped()
    assert (row.github_user_id, row.sample_ref) == (404, None)
