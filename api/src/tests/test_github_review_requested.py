"""The `review_requested` producer (Phase 6 D-07, A16, A17; threat T-06-05).

A teammate GitHub asks to review an open PR gets one GIT_LINK notice per ticket the PR links,
reason `review_requested`, and nobody else hears about it. The producer is a diff of the PR's
`requested_reviewers` against the stored list in `github_service.apply_pr_snapshot`, so replays
stay silent and a request recovered by reconcile still notifies. Reviewers are mapped read-only
(bound numeric id first, else a login that is unbound or bound to the same id): mapping never
binds an id and never queues an unmapped account, and the system user, deactivated users,
unmapped accounts, team requests and closed or merged PRs produce nothing.

Every delivery goes through the signed receiver and the worker inbox, as in
`test_github_scenarios.py`.
"""

from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import (
    ActivityEvent,
    GithubDelivery,
    GithubUnmappedAccount,
    Notification,
    User,
)
from src.services import github_parser, github_service, ticket_service, user_service
from src.worker import loop

from .conftest import _mk_user
from .github_helpers import (  # noqa: F401  (webhook_secret is a fixture)
    URL,
    load_fixture,
    signed,
    webhook_secret,
)

pytestmark = pytest.mark.usefixtures("webhook_secret", "heartbeat")

NOWHERE = 999_999  # a key that names no ticket

# GitHub accounts of the test (numeric ids are made up, as in the sandbox fixtures).
CAROL_GH = ("carol-gh", 9101)  # bound by id
DAVE_GH = ("dave-gh", 9102)  # mapped by login only (no id bound)
ERIN_GH = ("erin-gh", 9103)  # login and the same id bound
STRANGER_GH = ("stranger-gh", 9200)  # nobody's
AUTHOR_GH = ("soadap", 2744130)  # the fixture's PR author (unmapped)

T0 = "2026-11-08T00:19:43Z"
T1 = "2026-11-08T00:25:00Z"
T2 = "2026-11-08T00:30:00Z"


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


# Phase 8: assigning someone else needs a sub-lead or a lead (D-01). Alice reports the tickets
# and assigns teammates in this module's setup, so here she is a sub-lead (same name).
@pytest.fixture
async def alice(_truncate) -> User:
    return await _mk_user("alice", "Alice", can_assign=True)


# ── Helpers ─────────────────────────────────────────────────────────────────────────────────


async def _user(username: str, *, login: str | None, gid: int | None, active=True) -> int:
    async with SessionLocal() as db:
        u = User(
            username=username,
            name=username.title(),
            password_hash="x",
            is_active=active,
            github_login=login,
            github_user_id=gid,
        )
        db.add(u)
        await db.commit()
        return u.id


async def _bind(user: User, login: str, gid: int | None) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        row.github_login, row.github_user_id = login, gid
        await db.commit()


async def _ticket(reporter: User, *, assignees: list[int] = ()) -> int:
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


def _gh(account: tuple[str, int]) -> dict[str, Any]:
    return {"login": account[0], "id": account[1], "type": "User"}


def _pr(
    keys: dict[int, int],
    *,
    reviewers: list[tuple[str, int]],
    updated_at: str = T0,
    state: str = "open",
    author: tuple[str, int] | None = None,
    teams: list[dict] | None = None,
) -> dict:
    """The sandbox `pull_request.review_requested` delivery (PR #1, title `UL-1 …`, body
    `closes UL-6, see UL-7`) with the given requested reviewers, time, state and author."""
    fixture = copy.deepcopy(load_fixture("pull_request_review_requested", keys=keys))
    pr = fixture["payload"]["pull_request"]
    pr["requested_reviewers"] = [_gh(r) for r in reviewers]
    pr["updated_at"] = updated_at
    if reviewers:
        fixture["payload"]["requested_reviewer"] = _gh(reviewers[-1])
    if teams is not None:
        pr["requested_teams"] = teams
        fixture["payload"].pop("requested_reviewer", None)
        fixture["payload"]["requested_team"] = teams[-1]
    if state == "merged":
        pr["state"], pr["merged"], pr["merged_at"] = "closed", True, updated_at
    elif state == "closed":
        pr["state"], pr["merged"] = "closed", False
    if author is not None:
        pr["user"] = _gh(author)
        fixture["payload"]["sender"] = _gh(author)
    return fixture


async def _tick() -> None:
    await loop.tick(
        now=datetime.now(UTC), session_factory=SessionLocal, client=None, stop=asyncio.Event()
    )


async def _pending() -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(GithubDelivery)
                .where(GithubDelivery.status == "pending")
            )
        ).scalar_one()


async def deliver(client: AsyncClient, fixture: dict, *, guid: str | None = None) -> str:
    """Post one signed delivery and drain the worker inbox. Returns the receiver's status."""
    raw, headers = signed(fixture, guid=guid or str(uuid.uuid4()))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text
    for _ in range(5):
        await _tick()
        if await _pending() == 0:
            return r.json()["status"]
    raise AssertionError("the inbox did not drain")


async def _requested(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "GIT_LINK")
            .order_by(ActivityEvent.id)
        )
        return [e for e in rows.scalars() if e.payload_json.get("change") == "review_requested"]


async def _notified(event_id: int) -> dict[int, str]:
    async with SessionLocal() as db:
        rows = await db.execute(select(Notification).where(Notification.event_id == event_id))
        return {n.user_id: n.reason for n in rows.scalars()}


async def _review_notices() -> list[Notification]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification).where(Notification.reason == "review_requested")
        )
        return list(rows.scalars())


@pytest.fixture
async def two_tickets(alice: User, bob: User) -> dict[str, int]:
    """Two tickets the sandbox PR links (`UL-1` in the title, `closes UL-6` in the body), both
    reported by alice and assigned to bob, who must never hear about a review request."""
    a = await _ticket(alice, assignees=[bob.id])
    b = await _ticket(alice, assignees=[bob.id])
    return {"a": a, "b": b, "alice": alice.id, "bob": bob.id}


def _keys(t: dict[str, int]) -> dict[int, int]:
    return {1: t["a"], 6: t["b"], 7: NOWHERE}


# ── The producer ────────────────────────────────────────────────────────────────────────────


async def test_a_requested_teammate_gets_one_notice_per_linked_ticket(
    client: AsyncClient, two_tickets: dict[str, int], carol: User, login
):
    await _bind(carol, *CAROL_GH)
    await deliver(client, _pr(_keys(two_tickets), reviewers=[CAROL_GH]))

    for ticket in (two_tickets["a"], two_tickets["b"]):
        [event] = await _requested(ticket)
        payload = event.payload_json
        assert payload["change"] == "review_requested"
        assert (payload["kind"], payload["pr"], payload["source"]) == ("pr", 1, "github")
        assert payload["repo"] == "ulbi-project-group-12/tracker-webhook-sandbox"
        assert payload["ref"] == "feat/UL-1-first-branch".replace("UL-1", f"UL-{two_tickets['a']}")
        assert payload["title"].startswith(f"UL-{two_tickets['a']} ")
        assert isinstance(payload["delivery_id"], str) and payload["delivery_id"]
        # Carol only: not the assignee bob, not the reporter alice.
        assert await _notified(event.id) == {carol.id: "review_requested"}

    # Her bell shows both, reason review_requested, with the GIT_LINK event behind each.
    r = await client.get("/api/v1/notifications", headers=await login(client, carol.username))
    assert r.status_code == 200, r.text
    rows = [n for n in r.json() if n["reason"] == "review_requested"]
    assert sorted(n["event"]["ticket_id"] for n in rows) == sorted(
        [two_tickets["a"], two_tickets["b"]]
    )
    assert {n["event"]["kind"] for n in rows} == {"GIT_LINK"}


async def test_a_reviewer_mapped_by_login_is_notified_and_nothing_is_bound(
    client: AsyncClient, two_tickets: dict[str, int]
):
    dave = await _user("dave", login=DAVE_GH[0].upper(), gid=None)  # login matches ignoring case
    erin = await _user("erin", login=ERIN_GH[0], gid=ERIN_GH[1])  # login and the same id
    await deliver(client, _pr(_keys(two_tickets), reviewers=[DAVE_GH, ERIN_GH]))

    [event] = await _requested(two_tickets["a"])
    assert await _notified(event.id) == {dave: "review_requested", erin: "review_requested"}
    async with SessionLocal() as db:
        assert (await db.get(User, dave)).github_user_id is None  # mapping binds no id
        queued = set((await db.execute(select(GithubUnmappedAccount.github_user_id))).scalars())
    assert DAVE_GH[1] not in queued and ERIN_GH[1] not in queued


async def test_a_replayed_or_equal_snapshot_writes_no_second_notice(
    client: AsyncClient, two_tickets: dict[str, int], carol: User
):
    await _bind(carol, *CAROL_GH)
    fixture = _pr(_keys(two_tickets), reviewers=[CAROL_GH])
    guid = str(uuid.uuid4())
    await deliver(client, fixture, guid=guid)
    assert await deliver(client, fixture, guid=guid) == "duplicate"  # the same delivery id
    await deliver(client, fixture)  # a redelivery under a new id, equal updated_at
    await deliver(client, _pr(_keys(two_tickets), reviewers=[CAROL_GH], updated_at=T1))  # later

    for ticket in (two_tickets["a"], two_tickets["b"]):
        assert len(await _requested(ticket)) == 1
    assert len(await _review_notices()) == 2


async def test_a_second_request_notifies_only_the_new_reviewer(
    client: AsyncClient, two_tickets: dict[str, int], carol: User
):
    await _bind(carol, *CAROL_GH)
    dave = await _user("dave", login=DAVE_GH[0], gid=DAVE_GH[1])
    keys = _keys(two_tickets)
    await deliver(client, _pr(keys, reviewers=[CAROL_GH]))
    await deliver(client, _pr(keys, reviewers=[CAROL_GH, DAVE_GH], updated_at=T1))

    for ticket in (two_tickets["a"], two_tickets["b"]):
        first, second = await _requested(ticket)
        assert await _notified(first.id) == {carol.id: "review_requested"}
        assert await _notified(second.id) == {dave: "review_requested"}

    # Carol reviewed (GitHub drops her from the list), then is asked again: a new request.
    await deliver(client, _pr(keys, reviewers=[DAVE_GH], updated_at=T2))
    await deliver(
        client, _pr(keys, reviewers=[DAVE_GH, CAROL_GH], updated_at="2026-11-08T01:00:00Z")
    )
    third = (await _requested(two_tickets["a"]))[2]
    assert await _notified(third.id) == {carol.id: "review_requested"}


async def test_unmapped_inactive_system_and_foreign_bound_reviewers_get_nothing(
    client: AsyncClient, two_tickets: dict[str, int]
):
    await _user("grace", login="grace-gh", gid=9105, active=False)  # deactivated
    # A login that is bound to another id is never borrowed (T-06-05).
    frank = await _user("frank", login="frank-gh", gid=9999)
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        system.github_login, system.github_user_id = "tracker-bot", 9106
        await db.commit()
    reviewers = [STRANGER_GH, ("grace-gh", 9105), ("tracker-bot", 9106), ("frank-gh", 9104)]
    await deliver(client, _pr(_keys(two_tickets), reviewers=reviewers))

    assert await _requested(two_tickets["a"]) == []
    assert await _requested(two_tickets["b"]) == []
    assert await _review_notices() == []
    async with SessionLocal() as db:
        queued = set((await db.execute(select(GithubUnmappedAccount.github_user_id))).scalars())
        assert (await db.get(User, frank)).github_user_id == 9999
    # Only the PR author is captured (as before); no reviewer is ever queued.
    assert queued == {AUTHOR_GH[1]}


async def test_a_team_only_request_gets_nothing(
    client: AsyncClient, two_tickets: dict[str, int], carol: User
):
    await _bind(carol, *CAROL_GH)
    team = {"id": 77, "name": "Backend", "slug": "backend"}
    await deliver(client, _pr(_keys(two_tickets), reviewers=[], teams=[team]))
    assert await _requested(two_tickets["a"]) == []
    assert await _review_notices() == []


@pytest.mark.parametrize("state", ["closed", "merged"])
async def test_a_request_on_a_closed_or_merged_pr_gets_nothing(
    client: AsyncClient, two_tickets: dict[str, int], carol: User, state: str
):
    await _bind(carol, *CAROL_GH)
    await deliver(client, _pr(_keys(two_tickets), reviewers=[], updated_at=T0))
    await deliver(client, _pr(_keys(two_tickets), reviewers=[CAROL_GH], updated_at=T1, state=state))
    assert await _requested(two_tickets["a"]) == []
    assert await _review_notices() == []


async def test_the_pr_author_is_never_notified_of_a_request_to_themselves(
    client: AsyncClient, two_tickets: dict[str, int], carol: User
):
    await _bind(carol, *CAROL_GH)
    await deliver(client, _pr(_keys(two_tickets), reviewers=[CAROL_GH], author=CAROL_GH))
    assert await _review_notices() == []


async def test_a_request_recovered_by_reconcile_still_notifies(
    two_tickets: dict[str, int], carol: User
):
    """A missed webhook: the nightly reconcile refetches the PR and feeds the same snapshot path
    (A16). The new reviewer is notified once, and a second reconcile stays silent."""
    await _bind(carol, *CAROL_GH)
    snap = github_parser.parse_pull_request(
        _pr(_keys(two_tickets), reviewers=[CAROL_GH])["payload"]
    )
    for _ in range(2):
        async with SessionLocal() as db:
            actor = await user_service.github_system_user(db)
            await github_service.apply_pr_snapshot(
                db, snap, actor=actor, delivery_id=None, source="reconcile"
            )
            await db.commit()

    [event] = await _requested(two_tickets["a"])
    assert "delivery_id" not in event.payload_json  # a reconcile has none
    assert await _notified(event.id) == {carol.id: "review_requested"}
    assert len(await _review_notices()) == 2
