"""The missed-delivery sweep (D-23, RESEARCH Pattern 9) and the hook settings.

Every 30 minutes, with `GITHUB_TOKEN`, `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE`, the worker
lists the hook's deliveries newest first (cursor pagination) back to 3 days, groups the attempts
by guid and asks GitHub to redeliver only a guid that is not in `github_deliveries`, has no 2xx
attempt and no attempt younger than 30 minutes, at most 20 per run. Hook delivery ids are int64
above 2^53, so they stay strings.

GitHub is an `httpx.MockTransport` here; no test reaches the network.
"""

from __future__ import annotations

import asyncio
import signal
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.integrations.github_client import (
    GitHubClient,
    GitHubTokenRejected,
    InvalidRepoError,
)
from src.models import GithubDelivery, ScheduledRun
from src.worker import runners, scheduler

from .test_reports import _travel

TOKEN = "github_pat_sweep_test_not_real_0123456789"
REPO = "ulbi-project-group-12/project-tracker"
ORG = "ulbi-project-group-12"
HOOK = "123456789"
NOW = datetime(2026, 11, 11, 9, 10, tzinfo=UTC)
BIG = 3852794686070587400  # a real-looking hook delivery id, beyond 2^53


def _iso(at: datetime) -> str:
    return at.isoformat().replace("+00:00", "Z")


class FakeHook:
    """The hook delivery API: pages of `per_page` items, newest first, joined by cursor links;
    `POST …/deliveries/{id}/attempts` answers 202 and is recorded."""

    def __init__(self, base: str, per_page: int = 100) -> None:
        self.base = base
        self.per_page = per_page
        self.items: list[dict[str, Any]] = []
        self.pages: list[int] = []
        self.posts: list[str] = []
        self.post_status = 202
        self._next_id = BIG

    def add(self, guid: str, at: datetime, status_code: int, *, redelivery: bool = False) -> str:
        self._next_id += 1
        self.items.append(
            {
                "id": self._next_id,
                "guid": guid,
                "delivered_at": _iso(at),
                "redelivery": redelivery,
                "duration": 0.3,
                "status": "OK" if status_code < 300 else f"Invalid HTTP Response: {status_code}",
                "status_code": status_code,
                "event": "pull_request",
                "action": "opened",
                "installation_id": None,
                "repository_id": 1,
            }
        )
        return str(self._next_id)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        path = request.url.raw_path.decode().split("?", 1)[0]
        if request.method == "POST":
            assert path.startswith(f"{self.base}/deliveries/") and path.endswith("/attempts")
            self.posts.append(path.split("/")[-2])
            return httpx.Response(self.post_status, json={})
        assert path == f"{self.base}/deliveries", path
        ordered = sorted(self.items, key=lambda d: d["delivered_at"], reverse=True)
        page = int(request.url.params.get("cursor", "v1_0").removeprefix("v1_"))
        self.pages.append(page)
        chunk = ordered[page * self.per_page : (page + 1) * self.per_page]
        headers = {}
        if (page + 1) * self.per_page < len(ordered):
            nxt = f"https://api.github.com{self.base}/deliveries?per_page=100&cursor=v1_{page + 1}"
            headers["link"] = f'<{nxt}>; rel="next"'
        return httpx.Response(200, json=chunk, headers=headers)


def _client(fake: FakeHook) -> GitHubClient:
    return GitHubClient(TOKEN, transport=httpx.MockTransport(fake))


async def _inbox(*guids: str) -> None:
    async with SessionLocal() as db:
        for guid in guids:
            db.add(
                GithubDelivery(delivery_id=guid, event="pull_request", status="done", attempts=1)
            )
        await db.commit()


async def _sweep(fake: FakeHook, scope: str = f"repo:{REPO}") -> runners.SweepResult:
    gh = _client(fake)
    try:
        return await runners.sweep_deliveries(
            SessionLocal, client=gh, scope=scope, hook_id=HOOK, org=ORG, now=NOW
        )
    finally:
        await gh.aclose()


# ── What gets redelivered ──────────────────────────────────────────────────────────────────


async def test_only_missing_failed_quiet_guids_are_redelivered(lead):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}", per_page=3)
    fake.add("g-ok", NOW - timedelta(hours=1), 202)
    fake.add("g-known", NOW - timedelta(hours=2), 500)
    fake.add("g-fail", NOW - timedelta(hours=3), 500)
    latest = fake.add("g-fail", NOW - timedelta(hours=2, minutes=30), 502, redelivery=True)
    fake.add("g-recent", NOW - timedelta(minutes=10), 500)
    fake.add("g-healed", NOW - timedelta(hours=6), 500)
    fake.add("g-healed", NOW - timedelta(hours=5), 202, redelivery=True)
    fake.add("g-old", NOW - timedelta(days=3, hours=1), 500)  # beyond the redelivery window
    fake.add("g-older", NOW - timedelta(days=4), 500)
    fake.add("g-oldest", NOW - timedelta(days=5), 500)
    await _inbox("g-known")

    result = await _sweep(fake)

    assert fake.posts == [latest]
    assert result.redelivered == 1
    assert result.failed == 0
    assert fake.pages == [0, 1, 2]  # page 2 holds the first delivery older than 3 days: stop
    assert 3 not in fake.pages


async def test_at_most_twenty_redeliveries_per_run_oldest_first(lead):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    ids = [fake.add(f"g-{i:02d}", NOW - timedelta(hours=1, minutes=i), 500) for i in range(25)]

    result = await _sweep(fake)

    assert len(fake.posts) == runners.SWEEP_MAX_REDELIVERIES == 20
    assert fake.posts == list(reversed(ids))[:20]  # the oldest are closest to the window's end
    assert (result.redelivered, result.eligible) == (20, 25)


async def test_deterministic_refusals_and_worn_out_guids_never_crowd_out_new_misses(lead):
    """WR-04: a delivery our receiver refuses for good (413 over 5 MB, 400 `invalid_delivery`,
    415) never gets a 2xx, so it was redelivered every hour for three days; 20 of them filled
    every run's cap and starved real misses. They are now given up, as is a guid already
    redelivered `SWEEP_MAX_REDELIVERIES_PER_GUID` times; 401/503 (a secret being fixed) stay."""
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    old = NOW - timedelta(days=2)
    for i in range(10):  # older than any real miss: they used to sort first
        fake.add(f"g-big-{i}", old + timedelta(minutes=i), 413)
        fake.add(f"g-bad-{i}", old + timedelta(minutes=i), 400)
        fake.add(f"g-type-{i}", old + timedelta(minutes=i), 415)
    worn = NOW - timedelta(days=1)
    fake.add("g-worn", worn, 500)
    for n in range(runners.SWEEP_MAX_REDELIVERIES_PER_GUID):
        fake.add("g-worn", worn + timedelta(hours=1 + n), 502, redelivery=True)
    # Redelivered once already, then refused for good: given up too.
    fake.add("g-now-too-big", NOW - timedelta(hours=5), 500)
    fake.add("g-now-too-big", NOW - timedelta(hours=4), 413, redelivery=True)
    unsigned = fake.add("g-unsigned", NOW - timedelta(hours=3), 401)
    disabled = fake.add("g-disabled", NOW - timedelta(hours=2, minutes=30), 503)
    missed = fake.add("g-missed", NOW - timedelta(hours=2), 500)
    retried = fake.add("g-retried", NOW - timedelta(hours=1, minutes=30), 502, redelivery=True)

    result = await _sweep(fake)

    assert fake.posts == [unsigned, disabled, missed, retried]
    assert (result.eligible, result.given_up, result.redelivered) == (4, 32, 4)


async def test_the_org_scope_uses_the_org_hook_path(lead):
    fake = FakeHook(f"/orgs/{ORG}/hooks/{HOOK}")
    only = fake.add("g-1", NOW - timedelta(hours=1), 404)

    await _sweep(fake, scope="org")

    assert fake.posts == [only]


async def test_delivery_ids_beyond_2_53_stay_exact_strings(lead):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    big = fake.add("g-1", NOW - timedelta(hours=1), 500)
    gh = _client(fake)
    try:
        (delivery,) = await gh.list_deliveries(f"repo:{REPO}", HOOK, since=NOW - timedelta(days=3))
        assert delivery.id == big == str(BIG + 1)
        assert isinstance(delivery.id, str)
        assert (delivery.guid, delivery.status_code) == ("g-1", 500)
        await gh.redeliver(f"repo:{REPO}", HOOK, delivery.id)
    finally:
        await gh.aclose()
    assert fake.posts == [str(BIG + 1)]


async def test_a_rejected_token_fails_the_sweep_without_echoing_it(lead):
    gh = GitHubClient(
        TOKEN,
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"message": "nope"})),
    )
    try:
        with pytest.raises(GitHubTokenRejected) as raised:
            await runners.sweep_deliveries(
                SessionLocal, client=gh, scope="org", hook_id=HOOK, org=ORG, now=NOW
            )
    finally:
        await gh.aclose()
    assert TOKEN not in str(raised.value) and "nope" not in str(raised.value)


async def test_a_redelivery_that_github_refuses_is_counted_and_the_rest_go_on(lead):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    fake.add("g-1", NOW - timedelta(hours=1), 500)
    fake.add("g-2", NOW - timedelta(hours=2), 500)
    fake.post_status = 404  # the attempt aged out of GitHub's window meanwhile

    result = await _sweep(fake)

    assert len(fake.posts) == 2
    assert (result.redelivered, result.failed) == (0, 2)


@pytest.mark.parametrize(
    ("scope", "hook", "delivery"),
    [
        ("repo:../../x", HOOK, "1"),
        ("repo:", HOOK, "1"),
        ("org", "12a", "1"),
        ("org", HOOK, "1/../../x"),
        ("orgs", HOOK, "1"),
    ],
)
async def test_unsafe_hook_paths_are_refused_before_any_request(scope, hook, delivery):
    seen: list[httpx.Request] = []
    gh = GitHubClient(
        TOKEN, transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(202))
    )
    try:
        with pytest.raises(InvalidRepoError):
            await gh.redeliver(scope, hook, delivery, org=ORG)
    finally:
        await gh.aclose()
    assert seen == []


# ── The job: due only with token + hook id + scope, every UTC half-hour ─────────────────────


async def _due(now: datetime, gh: GitHubClient | None) -> list[scheduler.RunOutcome]:
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, client=gh, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "github_delivery_sweep"]


@pytest.fixture
def hook_settings(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", HOOK)
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", f"repo:{REPO}")


async def test_the_sweep_job_runs_once_per_utc_half_hour(lead, hook_settings):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    only = fake.add("g-1", NOW - timedelta(hours=1), 500)
    gh = _client(fake)
    try:
        (first,) = await _due(NOW, gh)
        assert await _due(NOW + timedelta(minutes=15), gh) == []  # 09:25, same bucket
        (second,) = await _due(NOW + timedelta(minutes=20), gh)  # 09:30
    finally:
        await gh.aclose()
    assert (first.period_key, first.status) == ("2026-11-11T09:00Z", "done")
    assert (second.period_key, second.status) == ("2026-11-11T09:30Z", "done")
    assert fake.posts == [only, only]  # still missing from our inbox and not younger than 30 min
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ScheduledRun.period_key, ScheduledRun.status).where(
                ScheduledRun.job == "github_delivery_sweep"
            )
        )
        assert sorted(tuple(r) for r in rows.all()) == [
            ("2026-11-11T09:00Z", "done"),
            ("2026-11-11T09:30Z", "done"),
        ]


@pytest.mark.parametrize("missing", ["GITHUB_HOOK_ID", "GITHUB_HOOK_SCOPE"])
async def test_the_sweep_job_needs_the_hook_settings(lead, hook_settings, monkeypatch, missing):
    monkeypatch.setattr(settings, missing, "")
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    gh = _client(fake)
    try:
        assert await _due(NOW, gh) == []
    finally:
        await gh.aclose()
    assert fake.pages == []


async def test_the_sweep_job_needs_a_token(lead, hook_settings):
    assert await _due(NOW, None) == []


# ── Settings ───────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("scope", ["", "org", f"repo:{REPO}", "repo:a/b.c_d-e"])
def test_the_hook_scope_accepts_org_and_a_repo(scope):
    assert scope == Settings(_env_file=None, GITHUB_HOOK_SCOPE=scope).GITHUB_HOOK_SCOPE


@pytest.mark.parametrize(
    "scope", ["orgs", "repo:", "repo:owner", "repo:a/b/c", "repo:../x", "user:x", "ORG x"]
)
def test_the_hook_scope_refuses_anything_else(scope):
    with pytest.raises(ValidationError) as raised:
        Settings(_env_file=None, GITHUB_HOOK_SCOPE=scope)
    text = str(raised.value)
    assert "GITHUB_HOOK_SCOPE must be empty, 'org' or 'repo:<owner>/<name>'" in text


@pytest.mark.parametrize("hook_id", ["", "1", "123456789012"])
def test_the_hook_id_accepts_digits(hook_id):
    assert hook_id == Settings(_env_file=None, GITHUB_HOOK_ID=hook_id).GITHUB_HOOK_ID


@pytest.mark.parametrize("hook_id", ["12a", "-1", "1 2", "0x10", "١٢"])
def test_the_hook_id_refuses_anything_but_digits(hook_id):
    with pytest.raises(ValidationError) as raised:
        Settings(_env_file=None, GITHUB_HOOK_ID=hook_id)
    assert "GITHUB_HOOK_ID must be empty or the hook's numeric id" in str(raised.value)


# ── The worker side: one client for the process, a heartbeat during long jobs ──────────────


async def test_a_long_network_job_keeps_the_heartbeat_fresh(lead, hook_settings, monkeypatch):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    fake.add("g-1", NOW - timedelta(hours=1), 500)
    real = fake.__call__

    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.2)
        return real(request)

    beats: list[bool] = []
    monkeypatch.setattr(scheduler, "KEEPALIVE_SECONDS", 0.02)
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(slow))
    try:
        with _travel(NOW):
            outcomes = await scheduler.run_due(
                SessionLocal,
                now=NOW,
                client=gh,
                stop=asyncio.Event(),
                keepalive=lambda: beats.append(True),
            )
    finally:
        await gh.aclose()
    assert ("github_delivery_sweep", "done") in [(o.job, o.status) for o in outcomes]
    assert len(beats) >= 3


async def test_the_worker_opens_one_github_client_and_hands_it_to_the_loop(monkeypatch):
    from src.worker import loop

    seen: list[object] = []

    async def run_forever(stop, *, client=None, **_kw):
        seen.append(client)

    class _Engine:
        async def dispose(self) -> None:
            return None

    monkeypatch.setattr(loop, "run_forever", run_forever)
    monkeypatch.setattr(loop, "engine", _Engine())
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    try:
        await loop.main()
        monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
        await loop.main()
    finally:
        running = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            running.remove_signal_handler(sig)

    first, second = seen
    assert isinstance(first, GitHubClient)
    assert second is None


async def test_sigterm_mid_sweep_stops_redelivering_and_records_an_interrupted_run(
    lead, hook_settings
):
    """WR-06: the sweep stops at the first redelivery after `stop` is set (no SIGKILL after the
    30 s grace period, no `running` row left for 30 minutes); the run is `failed` so the next
    worker retries it after RETRY_AFTER."""
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    for n in range(5):
        fake.add(f"g-{n}", NOW - timedelta(hours=1, minutes=n), 500)
    stop = asyncio.Event()
    real = fake.__call__

    async def sigterm_on_first_post(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            stop.set()  # SIGTERM arrives while GitHub answers the first redelivery
            await asyncio.sleep(3600)
        return real(request)

    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(sigterm_on_first_post))
    try:
        with _travel(NOW):
            outcomes = await asyncio.wait_for(
                scheduler.run_due(SessionLocal, now=NOW, client=gh, stop=stop), timeout=5
            )
    finally:
        await gh.aclose()
    (outcome,) = [o for o in outcomes if o.job == "github_delivery_sweep"]
    assert outcome.status == "failed"
    assert outcome.error is not None and outcome.error.startswith("Interrupted")
    assert fake.posts == []  # the in-flight request was cancelled, no other one was sent
    async with SessionLocal() as db:
        run = (
            await db.execute(
                select(ScheduledRun).where(ScheduledRun.job == "github_delivery_sweep")
            )
        ).scalar_one()
    assert (run.status, run.attempts, run.finished_at) == ("failed", 1, NOW)


async def test_a_sweep_with_stop_already_set_sends_nothing(lead):
    fake = FakeHook(f"/repos/{REPO}/hooks/{HOOK}")
    fake.add("g-1", NOW - timedelta(hours=1), 500)
    stop = asyncio.Event()
    stop.set()
    gh = _client(fake)
    try:
        with pytest.raises(runners.Interrupted):
            await runners.sweep_deliveries(
                SessionLocal,
                client=gh,
                scope=f"repo:{REPO}",
                hook_id=HOOK,
                org=ORG,
                now=NOW,
                stop=stop,
            )
    finally:
        await gh.aclose()
    assert (fake.pages, fake.posts) == ([], [])
