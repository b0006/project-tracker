"""The PR store (Phase 12, PRD-01; D-02, D-04, D-08, D-17): one `github_pull_requests` row per
org PR, linked to a ticket or not, written only by `github_service`.

Reviews decide the stored `review_state` (`record_pr_review`: the newest review per reviewer, a
dismissal winning a tie). Replays in any order end in the same row (the `gh_updated_at` guard,
equal seconds applying); `ready_at` is since when the PR has been open and ready; the nightly
reconcile and discovery feed the same writer, `link_pr` does not; the daily prune drops closed and
merged PRs a month after GitHub last touched them and keeps every open one. Every delivery is a signed fixture posted to the real receiver and
drained by a worker tick (`pr_digest_helpers`); Telegram stays off and no test reaches GitHub.
Time is passed explicitly.
"""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core import pr_digest
from src.core.db import SessionLocal
from src.models import (
    GithubPullRequest,
    OutboundTelegram,
    TelegramDestination,
    TelegramSubscription,
    Ticket,
    TicketGitLink,
    User,
)
from src.services import github_service, publication_service, ticket_service
from src.services.github_parser import ActorRef, PrSnapshot, ReviewFact
from src.worker import jobs

from .github_helpers import load_fixture
from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    REPO,
    _iso,
    deliver,
    msk,
    org_pr_fixture,
    pr_digest_worker,
    store_pr,
    stored_prs,
)

pytestmark = pytest.mark.usefixtures("pr_digest_worker")

ALICE = {"login": "alice-gh", "id": 7001, "type": "User"}
BOB = {"login": "bob-gh", "id": 7002, "type": "User"}
CAROL = {"login": "carol-gh", "id": 7003, "type": "User"}

_review_ids = iter(range(9_100_000_001, 9_200_000_000))


def review_fixture(
    pr: dict,
    *,
    reviewer: dict[str, Any],
    state: str,
    submitted_at: datetime,
    action: str = "submitted",
) -> dict:
    """A `pull_request_review` delivery whose embedded PR and repository are those of the
    `pull_request` delivery `pr` (so the embedded snapshot equals the stored one)."""
    fixture = copy.deepcopy(load_fixture("pull_request_review_approved"))
    payload = fixture["payload"]
    fixture["action"] = action
    payload["action"] = action
    payload["pull_request"] = copy.deepcopy(pr["payload"]["pull_request"])
    payload["repository"] = copy.deepcopy(pr["payload"]["repository"])
    number = payload["pull_request"]["number"]
    review_id = next(_review_ids)
    payload["review"] = {
        "id": review_id,
        "state": state,
        "submitted_at": _iso(submitted_at),
        "commit_id": payload["pull_request"]["head"]["sha"],
        "html_url": f"https://github.com/{REPO}/pull/{number}#pullrequestreview-{review_id}",
        "user": dict(reviewer),
    }
    payload["sender"] = dict(reviewer)
    return fixture


async def _row(number: int) -> GithubPullRequest:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(GithubPullRequest).where(
                    GithubPullRequest.repo_full_name == REPO,
                    GithubPullRequest.pr_number == number,
                )
            )
        ).scalar_one()


async def _git_links() -> list[TicketGitLink]:
    async with SessionLocal() as db:
        return list((await db.execute(select(TicketGitLink).order_by(TicketGitLink.id))).scalars())


async def _ticket(reporter: User, title: str = "work") -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


def _fields(row: GithubPullRequest) -> dict[str, Any]:
    return {c.name: getattr(row, c.name) for c in GithubPullRequest.__table__.columns}


# ── Reviews (Task 1) ─────────────────────────────────────────────────────────────────────────


async def test_tracer_review_deliveries_decide_the_stored_review_state(client: AsyncClient):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(41, title="Tidy the cache layer", created_at=opened)
    await deliver(client, pr, None, at=opened)
    (row,) = await stored_prs()
    assert (row.pr_number, row.state, row.draft, row.review_state) == (
        41,
        "open",
        False,
        "review_required",
    )

    # Alice approves.
    t1 = msk(11, 12, 20)
    await deliver(
        client, review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=t1), None, at=t1
    )
    assert (await _row(41)).review_state == "approved"

    # Bob requests changes: any `changes_requested` wins over an approval.
    t2 = msk(11, 12, 30)
    await deliver(
        client,
        review_fixture(pr, reviewer=BOB, state="changes_requested", submitted_at=t2),
        None,
        at=t2,
    )
    assert (await _row(41)).review_state == "changes_requested"

    # Bob's review is dismissed (GitHub keeps its submitted_at): Alice's approval stands alone.
    t3 = msk(11, 12, 40)
    dismissed = review_fixture(
        pr, reviewer=BOB, state="dismissed", submitted_at=t2, action="dismissed"
    )
    await deliver(client, dismissed, None, at=t3)
    row = await _row(41)
    assert row.review_state == "approved"
    before = _fields(row)

    # Carol only comments: nothing changes, `updated_at` included.
    t4 = msk(11, 12, 50)
    await deliver(
        client, review_fixture(pr, reviewer=CAROL, state="commented", submitted_at=t4), None, at=t4
    )
    assert _fields(await _row(41)) == before

    # No ticket was named, so no link row exists.
    assert await _git_links() == []


async def test_reviews_json_keeps_the_newest_review_per_reviewer(client: AsyncClient):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(42, title="Speed up search", created_at=opened)
    await deliver(client, pr, None, at=opened)

    newer = msk(11, 12, 30)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="changes_requested", submitted_at=newer),
        None,
        at=newer,
    )
    row = await _row(42)
    assert row.reviews_json == {
        "7001": {
            "state": "changes_requested",
            "submitted_at": newer.isoformat(),
            "login": "alice-gh",
        }
    }
    assert row.review_state == "changes_requested"
    before = _fields(row)

    # An older approval by the same reviewer, delivered late, changes nothing.
    older = msk(11, 12, 20)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=older),
        None,
        at=msk(11, 12, 40),
    )
    assert _fields(await _row(42)) == before

    # A second reviewer gets an entry of their own.
    t = msk(11, 12, 50)
    await deliver(
        client, review_fixture(pr, reviewer=BOB, state="approved", submitted_at=t), None, at=t
    )
    row = await _row(42)
    assert set(row.reviews_json) == {"7001", "7002"}
    assert row.reviews_json["7002"] == {
        "state": "approved",
        "submitted_at": t.isoformat(),
        "login": "bob-gh",
    }
    assert row.review_state == "changes_requested"


@pytest.mark.parametrize("dismissal_first", [True, False])
async def test_a_dismissal_and_a_verdict_of_the_same_second_leave_the_dismissal(
    client: AsyncClient, dismissal_first: bool
):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(43, title="Rework the sidebar", created_at=opened)
    await deliver(client, pr, None, at=opened)
    same = msk(11, 12, 20)
    verdict = review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=same)
    dismissal = review_fixture(
        pr, reviewer=ALICE, state="dismissed", submitted_at=same, action="dismissed"
    )
    order = [dismissal, verdict] if dismissal_first else [verdict, dismissal]
    for i, fixture in enumerate(order):
        await deliver(client, fixture, None, at=msk(11, 12, 30 + i))

    row = await _row(43)
    assert row.reviews_json["7001"]["state"] == "dismissed"
    assert row.review_state == "review_required"


async def test_a_pr_naming_a_ticket_gets_its_link_and_its_store_row_with_one_review_state(
    client: AsyncClient, lead: User
):
    t = await _ticket(lead)
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(44, title=f"UL-{t} work", created_at=opened)
    await deliver(client, pr, None, at=opened)
    at = msk(11, 12, 20)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="changes_requested", submitted_at=at),
        None,
        at=at,
    )

    (link,) = await _git_links()
    assert (link.ticket_id, link.kind, link.pr_number) == (t, "pr", 44)
    row = await _row(44)
    assert link.review_state == row.review_state == "changes_requested"
    assert link.reviews_json == row.reviews_json
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(GithubPullRequest))).scalar_one()
    assert count == 1


# ── Replay, ready_at, snapshots as GitHub reports them (Task 2) ──────────────────────────────


def _pr_delivery(
    number: int,
    *,
    action: str,
    created_at: datetime,
    updated_at: datetime,
    title: str = "Move the jobs view",
    draft: bool = False,
    merged: bool = False,
    reviewers: list[dict[str, Any]] | None = None,
    author: dict[str, Any] | None = None,
) -> dict:
    fixture = org_pr_fixture(
        number,
        title=title,
        created_at=created_at,
        updated_at=updated_at,
        draft=draft,
        action=action,
        author=author,
    )
    pr = fixture["payload"]["pull_request"]
    if merged:
        pr.update(
            state="closed", merged=True, merged_at=_iso(updated_at), closed_at=_iso(updated_at)
        )
    if reviewers is not None:
        pr["requested_reviewers"] = [dict(r) for r in reviewers]
    return fixture


async def test_replays_in_any_order_and_any_number_of_times_end_in_the_same_row(
    client: AsyncClient,
):
    created = msk(11, 10, 0)
    steps = [
        _pr_delivery(51, action="opened", created_at=created, updated_at=created, draft=True),
        _pr_delivery(51, action="ready_for_review", created_at=created, updated_at=msk(11, 10, 10)),
        _pr_delivery(
            51, action="edited", created_at=created, updated_at=msk(11, 10, 20), title="Jobs v2"
        ),
        _pr_delivery(
            51,
            action="converted_to_draft",
            created_at=created,
            updated_at=msk(11, 10, 30),
            title="Jobs v2",
            draft=True,
        ),
        _pr_delivery(
            51,
            action="ready_for_review",
            created_at=created,
            updated_at=msk(11, 10, 40),
            title="Jobs v2",
        ),
        _pr_delivery(
            51,
            action="closed",
            created_at=created,
            updated_at=msk(11, 10, 50),
            title="Jobs v2",
            merged=True,
        ),
    ]
    at = iter(msk(11, 11, m) for m in range(60))
    for fixture in steps:
        await deliver(client, fixture, None, at=next(at))
    row = await _row(51)
    assert (row.state, row.title, row.draft) == ("merged", "Jobs v2", False)
    assert row.merged_at == msk(11, 10, 50)
    assert row.ready_at == msk(11, 10, 40)
    assert row.gh_updated_at == msk(11, 10, 50)
    in_order = _fields(row)

    for fixture in [*reversed(steps), *steps]:
        await deliver(client, fixture, None, at=next(at))
    assert _fields(await _row(51)) == in_order
    assert len(await stored_prs()) == 1


async def test_ready_at_follows_opened_ready_and_marked_ready(client: AsyncClient):
    created = msk(11, 9, 0)
    # Opened ready: since it was opened.
    await deliver(
        client,
        _pr_delivery(52, action="opened", created_at=created, updated_at=created),
        None,
        at=msk(11, 12, 0),
    )
    assert (await _row(52)).ready_at == created

    # Opened as a draft: not ready.
    await deliver(
        client,
        _pr_delivery(53, action="opened", created_at=created, updated_at=created, draft=True),
        None,
        at=msk(11, 12, 1),
    )
    assert (await _row(53)).ready_at is None

    ready = msk(11, 9, 30)
    ready_fixture = _pr_delivery(
        53, action="ready_for_review", created_at=created, updated_at=ready
    )
    await deliver(client, ready_fixture, None, at=msk(11, 12, 2))
    assert (await _row(53)).ready_at == ready

    # Back to a draft: `ready_at` is kept.
    to_draft = _pr_delivery(
        53, action="converted_to_draft", created_at=created, updated_at=msk(11, 9, 40), draft=True
    )
    await deliver(client, to_draft, None, at=msk(11, 12, 3))
    row = await _row(53)
    assert (row.draft, row.ready_at, row.review_state) == (True, ready, "none")
    before = _fields(row)

    # The older `ready_for_review` arriving again after it changes nothing.
    await deliver(client, ready_fixture, None, at=msk(11, 12, 4))
    assert _fields(await _row(53)) == before


async def test_an_equal_second_applies_and_a_strictly_older_snapshot_changes_nothing(
    client: AsyncClient,
):
    created = msk(11, 9, 0)
    t = msk(11, 9, 30)
    await deliver(
        client,
        _pr_delivery(54, action="opened", created_at=created, updated_at=t, title="First"),
        None,
        at=msk(11, 12, 0),
    )
    await deliver(
        client,
        _pr_delivery(54, action="edited", created_at=created, updated_at=t, title="Same second"),
        None,
        at=msk(11, 12, 1),
    )
    row = await _row(54)
    assert row.title == "Same second"
    before = _fields(row)

    await deliver(
        client,
        _pr_delivery(
            54, action="edited", created_at=created, updated_at=msk(11, 9, 29), title="Older"
        ),
        None,
        at=msk(11, 12, 2),
    )
    assert _fields(await _row(54)) == before


async def test_a_late_review_still_lands_on_a_newer_snapshot(client: AsyncClient):
    created = msk(11, 9, 0)
    first = _pr_delivery(55, action="opened", created_at=created, updated_at=created)
    await deliver(client, first, None, at=msk(11, 12, 0))
    newer = _pr_delivery(
        55, action="edited", created_at=created, updated_at=msk(11, 9, 50), title="Newer title"
    )
    await deliver(client, newer, None, at=msk(11, 12, 1))

    # The review embeds the PR as it was at 09:00: the snapshot is ignored, the review lands.
    review = review_fixture(first, reviewer=ALICE, state="approved", submitted_at=msk(11, 9, 10))
    await deliver(client, review, None, at=msk(11, 12, 2))
    row = await _row(55)
    assert (row.title, row.gh_updated_at) == ("Newer title", msk(11, 9, 50))
    assert row.review_state == "approved"
    assert set(row.reviews_json) == {"7001"}


async def test_bot_authors_and_requested_reviewers_are_stored_as_github_reports_them(
    client: AsyncClient,
):
    bot = load_fixture("pull_request_opened_bot")
    await deliver(client, bot, None, at=msk(11, 12, 0))
    number = bot["payload"]["pull_request"]["number"]
    row = await _row(number)
    assert (row.author_login, row.author_is_bot) == ("dependabot[bot]", True)

    created = msk(11, 9, 0)
    asked = _pr_delivery(
        56,
        action="review_requested",
        created_at=created,
        updated_at=msk(11, 9, 10),
        reviewers=[ALICE, BOB],
    )
    await deliver(client, asked, None, at=msk(11, 12, 1))
    row = await _row(56)
    assert row.author_is_bot is False
    assert row.requested_reviewers_json == [
        {"login": "alice-gh", "id": 7001},
        {"login": "bob-gh", "id": 7002},
    ]
    removed = _pr_delivery(
        56,
        action="review_request_removed",
        created_at=created,
        updated_at=msk(11, 9, 20),
        reviewers=[ALICE],
    )
    await deliver(client, removed, None, at=msk(11, 12, 2))
    assert (await _row(56)).requested_reviewers_json == [{"login": "alice-gh", "id": 7001}]


async def test_no_pr_body_is_stored(client: AsyncClient):
    assert "body" not in GithubPullRequest.__table__.columns
    secret = "Private notes about the rollout " + uuid.uuid4().hex
    fixture = _pr_delivery(57, action="opened", created_at=msk(11, 9), updated_at=msk(11, 9))
    fixture["payload"]["pull_request"]["body"] = secret
    await deliver(client, fixture, None, at=msk(11, 12, 0))
    row = await _row(57)
    assert all(secret not in repr(v) for v in _fields(row).values())


# ── Reconcile, discovery and link_pr (Task 2) ────────────────────────────────────────────────


def _snap(
    number: int,
    *,
    title: str,
    updated_at: datetime,
    created_at: datetime | None = None,
    state: str = "open",
    draft: bool = False,
) -> PrSnapshot:
    return PrSnapshot(
        repo=REPO,
        number=number,
        title=title,
        body=None,
        url=f"https://github.com/{REPO}/pull/{number}",
        state=state,  # type: ignore[arg-type]
        draft=draft,
        head_ref=f"feature/change-{number}",
        head_sha=uuid.uuid4().hex,
        base_ref="main",
        default_branch="main",
        is_fork=False,
        author=ActorRef(login="octo-dev", github_id=90_001, is_bot=False),
        requested_reviewers=(),
        updated_at=updated_at,
        created_at=created_at or updated_at,
        merged_at=None,
    )


def _review(snap: PrSnapshot, who: dict[str, Any], state: str, at: datetime) -> ReviewFact:
    return ReviewFact(
        repo=snap.repo,
        pr_number=snap.number,
        reviewer=ActorRef(login=who["login"], github_id=who["id"], is_bot=False),
        state=state,
        submitted_at=at,
        pr=snap,
    )


async def _reconcile(ticket_id: int, snap: PrSnapshot, reviews: list[ReviewFact]) -> None:
    fetched = github_service.FetchedTicket(
        ticket_id=ticket_id,
        prs=(github_service.FetchedPr(snapshot=snap, reviews=tuple(reviews), ci=()),),
        branches=(),
    )
    async with SessionLocal() as db:
        await github_service.apply_reconciled(
            db, ticket_id=ticket_id, fetched=fetched, now=msk(11, 12, 0)
        )
        await db.commit()


async def test_reconcile_stores_the_fetched_pr_and_its_reviews(lead: User):
    t = await _ticket(lead)
    snap = _snap(61, title=f"UL-{t} work", updated_at=msk(11, 9, 0))
    await _reconcile(
        t,
        snap,
        [
            _review(snap, ALICE, "changes_requested", msk(11, 9, 10)),
            _review(snap, BOB, "approved", msk(11, 9, 20)),
        ],
    )
    row = await _row(61)
    assert (row.source, row.state, row.review_state) == ("reconcile", "open", "changes_requested")
    assert set(row.reviews_json) == {"7001", "7002"}


async def test_reconcile_keeps_the_first_source_of_an_existing_row(client: AsyncClient, lead: User):
    t = await _ticket(lead)
    created = msk(11, 9, 0)
    await deliver(
        client,
        _pr_delivery(
            62, action="opened", created_at=created, updated_at=created, title=f"UL-{t} x"
        ),
        None,
        at=msk(11, 12, 0),
    )
    snap = _snap(62, title=f"UL-{t} x", created_at=created, updated_at=msk(11, 9, 30))
    await _reconcile(t, snap, [_review(snap, ALICE, "approved", msk(11, 9, 20))])
    row = await _row(62)
    assert (row.source, row.review_state, row.gh_updated_at) == (
        "webhook",
        "approved",
        msk(11, 9, 30),
    )


async def test_discovery_stores_a_pr_that_names_no_ticket():
    snap = _snap(63, title="Refresh the onboarding copy", updated_at=msk(11, 9, 0))
    async with SessionLocal() as db:
        outcomes = await github_service.apply_discovered(db, snap=snap, now=msk(11, 12, 0))
        await db.commit()
    assert outcomes == []
    row = await _row(63)
    assert (row.source, row.state, row.review_state) == ("reconcile", "open", "review_required")
    assert row.ready_at == msk(11, 9, 0)
    assert await _git_links() == []


async def _digest_row(number: int, *, now: datetime | None = None):
    now = now or msk(11, 12, 0)
    async with SessionLocal() as db:
        rows = await github_service.digest_prs(db, since_id=0, now=now)
    (row,) = [r for r in rows if r.number == number]
    return row


async def test_a_pr_first_seen_long_after_it_opened_has_unknown_reviews():
    # Review WR-02: discovery fetches no reviews, so a PR it first finds hours after GitHub
    # opened it may have been approved where the store never heard of it.
    snap = _snap(
        65,
        title="Approved before the deploy",
        created_at=msk(10, 9, 0),
        updated_at=msk(10, 15, 0),
    )
    async with SessionLocal() as db:
        await github_service.apply_discovered(db, snap=snap, now=msk(11, 3, 0))
        await db.commit()
    row = await _digest_row(65)
    assert row.review_state == "review_required"
    assert row.review_known is False
    assert pr_digest.is_waiting(row) is False


async def test_a_pr_first_seen_within_the_window_has_known_reviews(client: AsyncClient):
    window = github_service.REVIEW_KNOWN_WINDOW
    assert window == timedelta(hours=6)
    created = msk(11, 9, 0)
    await deliver(
        client,
        org_pr_fixture(66, title="Opened while the worker was down", created_at=created),
        None,
        at=created + window,
    )
    row = await _digest_row(66)
    assert row.review_known is True
    assert pr_digest.is_waiting(row) is True

    snap = _snap(67, title="One second too late", created_at=created, updated_at=created)
    async with SessionLocal() as db:
        await github_service.record_pr_snapshot(
            db, snap, now=created + window + timedelta(seconds=1)
        )
        await db.commit()
    assert (await _digest_row(67)).review_known is False


async def test_link_pr_leaves_the_store_alone(lead: User):
    t = await _ticket(lead)
    snap = _snap(64, title="A PR linked by hand", updated_at=msk(11, 9, 0))
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        ticket = await db.get(Ticket, t)
        await github_service.link_pr(
            db,
            actor=actor,
            ticket=ticket,
            repo=REPO,
            number=64,
            snapshot=snap,
            confirm=True,
            now=msk(11, 12, 0),
        )
        await db.commit()
    (link,) = await _git_links()
    assert (link.ticket_id, link.pr_number, link.source) == (t, 64, "manual")
    assert await stored_prs() == []


# ── The daily prune (Task 3) ─────────────────────────────────────────────────────────────────

PRUNE_NOW = datetime(2026, 11, 13, 9, tzinfo=UTC)


async def _aged(number: int, *, state: str, days: int) -> int:
    at = PRUNE_NOW - timedelta(days=days)
    return await store_pr(
        number,
        title=f"PR {number}",
        author_login="octo-dev",
        author_github_id=90_001,
        state=state,
        created_at=at - timedelta(days=1),
        updated_at=at,
    )


async def _prune() -> None:
    async with SessionLocal() as db:
        await jobs.prune(db, now=PRUNE_NOW)
        await db.commit()


async def test_the_prune_drops_month_old_closed_prs_and_keeps_every_open_one():
    open_old = await _aged(71, state="open", days=90)
    await _aged(72, state="closed", days=31)
    await _aged(73, state="merged", days=31)
    closed_young = await _aged(74, state="closed", days=29)
    retention = github_service.PR_RETENTION
    assert retention == timedelta(days=30)

    await _prune()

    assert [(r.id, r.pr_number, r.state) for r in await stored_prs()] == [
        (open_old, 71, "open"),
        (closed_young, 74, "closed"),
    ]


async def test_a_pruned_top_id_is_never_reused():
    await _aged(75, state="open", days=1)
    top = await _aged(76, state="merged", days=40)
    await _prune()
    assert [r.pr_number for r in await stored_prs()] == [75]

    fresh = await _aged(77, state="open", days=0)
    assert fresh > top


async def test_the_prune_leaves_subscriptions_destinations_and_pending_rows_alone(lead: User):
    old = PRUNE_NOW - timedelta(days=60)
    await _aged(78, state="closed", days=31)
    async with SessionLocal() as db:
        dest = await publication_service.ensure_user_dm(db, user_id=lead.id, now=old)
        db.add(
            TelegramSubscription(
                destination_id=dest.id,
                topic="pr_digest",
                enabled=True,
                state_json={},
                created_at=old,
                updated_at=old,
            )
        )
        db.add(
            OutboundTelegram(
                kind="dm",
                user_id=lead.id,
                destination_id=dest.id,
                topic="pr_digest",
                dedupe_key="p:prune:h:old",
                status="pending",
                created_at=old,
                not_before=old,
            )
        )
        await db.commit()

    await _prune()

    assert await stored_prs() == []
    async with SessionLocal() as db:
        assert len((await db.execute(select(TelegramDestination))).scalars().all()) == 1
        assert len((await db.execute(select(TelegramSubscription))).scalars().all()) == 1
        (row,) = (await db.execute(select(OutboundTelegram))).scalars().all()
        assert (row.dedupe_key, row.status) == ("p:prune:h:old", "pending")


# ── Open PRs whose close was missed (review WR-03) ───────────────────────────────────────────


async def test_an_open_pr_untouched_for_a_month_is_stale_never_waits_and_is_kept():
    stale_after = github_service.PR_STALE_AFTER
    assert stale_after == timedelta(days=30)
    touched = PRUNE_NOW - stale_after - timedelta(seconds=1)
    old = await store_pr(
        79,
        title="Closed on GitHub, the delivery lost",
        author_login="octo-dev",
        author_github_id=90_001,
        created_at=touched,
    )
    edge = await store_pr(
        80,
        title="Touched exactly a month ago",
        author_login="octo-dev",
        author_github_id=90_001,
        created_at=PRUNE_NOW - stale_after,
    )
    stale = await _digest_row(79, now=PRUNE_NOW)
    fresh = await _digest_row(80, now=PRUNE_NOW)
    assert (stale.stale, pr_digest.is_waiting(stale)) == (True, False)
    assert (fresh.stale, pr_digest.is_waiting(fresh)) == (False, True)

    await _prune()  # open rows are kept, so a PR that is alive keeps its id and reviews
    assert [r.id for r in await stored_prs()] == [old, edge]

    # A delivery for the living PR brings it back on the same row.
    snap = _snap(
        79,
        title="Closed on GitHub, the delivery lost",
        created_at=touched,
        updated_at=PRUNE_NOW,
    )
    async with SessionLocal() as db:
        await github_service.record_pr_snapshot(db, snap, now=PRUNE_NOW)
        await db.commit()
    back = await _digest_row(79, now=PRUNE_NOW)
    assert (back.id, back.stale, back.review_known) == (old, False, True)
