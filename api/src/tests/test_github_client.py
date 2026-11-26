"""The outbound GitHub REST client (GH-06, D-22, D-24).

Every client here runs on `httpx.MockTransport`: no test reaches the network. The token is a
throwaway string; the tests prove it travels only in the `Authorization` header and never shows
up in a URL or in anything the client raises.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable

import httpx
import pytest

from src.core.config import settings
from src.core.errors import BadGatewayError
from src.integrations.github_client import (
    FileRefused,
    GitHubClient,
    GitHubError,
    GitHubForbidden,
    GitHubNotFound,
    GitHubRateLimited,
    GitHubTokenRejected,
    GitHubUnavailable,
    InvalidRepoError,
    _quote_path,
)
from src.services.github_parser import (
    CiFact,
    ci_facts_from_rest,
    parse_pull_request,
    pr_snapshot_from_rest,
    review_facts_from_rest,
)

from .github_helpers import load_fixture

TOKEN = "github_pat_test_only_not_real_0123456789abcdef"
REPO = "ulbi-project-group-12/tracker-webhook-sandbox"
BODY_MARKER = "upstream-body-marker-do-not-leak"

Handler = Callable[[httpx.Request], httpx.Response]


class Recorder:
    """A MockTransport handler that remembers every request it saw."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)


def make(handler: Handler) -> tuple[GitHubClient, Recorder]:
    rec = Recorder(handler)
    return GitHubClient(TOKEN, transport=httpx.MockTransport(rec)), rec


def _json(data, status: int = 200, headers: dict[str, str] | None = None) -> Handler:
    return lambda request: httpx.Response(status, json=data, headers=headers)


# ── maybe(settings): no token, no client ────────────────────────────────────────────────────


async def test_maybe_yields_none_without_a_token(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    async with GitHubClient.maybe(settings) as gh:
        assert gh is None


async def test_maybe_yields_none_for_a_blank_token(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "   ")
    async with GitHubClient.maybe(settings) as gh:
        assert gh is None


async def test_the_token_setting_defaults_to_empty():
    from src.core.config import Settings

    assert Settings.model_fields["GITHUB_TOKEN"].default == ""


async def test_maybe_with_a_token_sends_the_four_headers_to_api_github_com(monkeypatch):
    fixture = load_fixture("pull_request_opened_draft")
    rec = Recorder(_json(fixture["payload"]["pull_request"]))
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    async with GitHubClient.maybe(settings, transport=httpx.MockTransport(rec)) as gh:
        assert gh is not None
        await gh.get_pull(REPO, 1)
    (request,) = rec.requests
    assert request.method == "GET"
    assert request.url.scheme == "https"
    assert request.url.host == "api.github.com"
    assert request.url.path == f"/repos/{REPO}/pulls/1"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert request.headers["accept"] == "application/vnd.github+json"
    assert request.headers["x-github-api-version"] == "2022-11-28"
    assert request.headers["user-agent"] == "ulbi-tracker"
    assert TOKEN not in str(request.url)


def test_the_client_repr_does_not_show_the_token():
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(_json({})))
    assert TOKEN not in repr(gh)
    assert TOKEN not in str(vars(gh))


def test_creating_a_client_quiets_the_httpx_logger():
    logging.getLogger("httpx").setLevel(logging.DEBUG)
    GitHubClient(TOKEN, transport=httpx.MockTransport(_json({})))
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


# ── get_pull → the same snapshot a webhook produces ─────────────────────────────────────────


@pytest.mark.parametrize(
    "name",
    [
        "pull_request_opened_draft",
        "pull_request_closed_merged",
        "pull_request_closed_unmerged",
        "pull_request_opened_fork",
        "pull_request_opened_bot",
        "pull_request_review_requested",
    ],
)
async def test_a_rest_pull_becomes_the_webhook_snapshot(name):
    payload = load_fixture(name)["payload"]
    pull = payload["pull_request"]
    gh, _ = make(_json(pull))
    rest = pr_snapshot_from_rest(await gh.get_pull(REPO, pull["number"]))
    # A REST read has no delivery sender; everything else matches field for field.
    assert rest == dataclasses.replace(parse_pull_request(payload), sender=None)
    assert rest.default_branch == pull["base"]["repo"]["default_branch"]
    await gh.aclose()


def test_pr_snapshot_from_rest_needs_the_base_repository():
    pull = load_fixture("pull_request_opened_draft")["payload"]["pull_request"]
    pull = {**pull, "base": {**pull["base"], "repo": None}}
    with pytest.raises(ValueError):
        pr_snapshot_from_rest(pull)


# ── Repo and number validation happens before any request ───────────────────────────────────


@pytest.mark.parametrize(
    "repo",
    [
        "../etc",
        "a/b/c",
        "",
        "owner",
        "owner/",
        "/repo",
        "owner/..",
        "owner/.",
        "own er/repo",
        "owner/re po",
        "owner/repo?x=1",
        "owner/repo#x",
        "owner_x/repo",
        "o" * 40 + "/repo",
        "owner/" + "r" * 101,
        "owner/repo\n",
    ],
)
async def test_a_bad_repo_is_refused_before_any_request(repo):
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.get_pull(repo, 1)
    assert rec.requests == []


@pytest.mark.parametrize("number", [0, -1, True, "1", 1.0])
async def test_a_bad_pr_number_is_refused_before_any_request(number):
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.get_pull(REPO, number)  # type: ignore[arg-type]
    assert rec.requests == []


async def test_a_good_repo_with_dots_and_dashes_is_accepted():
    pull = load_fixture("pull_request_opened_draft")["payload"]["pull_request"]
    gh, rec = make(_json(pull))
    await gh.get_pull("Some-Org/my.repo_name-2", 7)
    assert rec.requests[0].url.path == "/repos/Some-Org/my.repo_name-2/pulls/7"


# ── The error map ────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("status", "headers", "error", "code"),
    [
        (401, {}, GitHubTokenRejected, "github_token_rejected"),
        (429, {}, GitHubRateLimited, "github_rate_limited"),
        (403, {"x-ratelimit-remaining": "0"}, GitHubRateLimited, "github_rate_limited"),
        (403, {"retry-after": "60"}, GitHubRateLimited, "github_rate_limited"),
        (403, {"x-ratelimit-remaining": "4999"}, GitHubForbidden, "github_token_rejected"),
        (403, {}, GitHubForbidden, "github_token_rejected"),
        (404, {}, GitHubNotFound, "github_unavailable"),
        (500, {}, GitHubUnavailable, "github_unavailable"),
        (502, {}, GitHubUnavailable, "github_unavailable"),
        (503, {}, GitHubUnavailable, "github_unavailable"),
        (422, {}, GitHubUnavailable, "github_unavailable"),
        (301, {"location": "https://evil.example/x"}, GitHubUnavailable, "github_unavailable"),
    ],
)
async def test_http_errors_are_typed_and_never_carry_the_token_or_the_body(
    status, headers, error, code
):
    body = {"message": f"{BODY_MARKER} Bearer {TOKEN}", "documentation_url": "x"}
    gh, rec = make(_json(body, status, headers))
    with pytest.raises(error) as info:
        await gh.get_pull(REPO, 1)
    exc = info.value
    assert isinstance(exc, GitHubError)
    assert exc.code == code
    assert exc.status == status
    for text in (str(exc), repr(exc), str(exc.args)):
        assert TOKEN not in text
        assert BODY_MARKER not in text
    assert exc.__cause__ is None
    assert len(rec.requests) == 1  # never follows a redirect


@pytest.mark.parametrize(
    "transport_error",
    [httpx.ReadTimeout, httpx.ConnectTimeout, httpx.ConnectError, httpx.RemoteProtocolError],
)
async def test_timeouts_and_transport_errors_are_unavailable(transport_error):
    def handler(request: httpx.Request) -> httpx.Response:
        raise transport_error(f"boom {request.headers['authorization']}", request=request)

    gh, _ = make(handler)
    with pytest.raises(GitHubUnavailable) as info:
        await gh.get_pull(REPO, 1)
    exc = info.value
    assert exc.status is None
    assert TOKEN not in str(exc) and TOKEN not in repr(exc)
    assert exc.__cause__ is None
    assert exc.__suppress_context__ is True


async def test_a_body_that_is_not_json_is_unavailable():
    gh, _ = make(lambda request: httpx.Response(200, text=f"<html>{BODY_MARKER}</html>"))
    with pytest.raises(GitHubUnavailable) as info:
        await gh.get_pull(REPO, 1)
    assert BODY_MARKER not in str(info.value)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (GitHubTokenRejected, "github_token_rejected"),
        (GitHubForbidden, "github_token_rejected"),
        (GitHubRateLimited, "github_rate_limited"),
        (GitHubUnavailable, "github_unavailable"),
        (GitHubNotFound, "github_unavailable"),
    ],
)
def test_each_error_becomes_a_502_for_the_adapters(error, code):
    app_error = error(status=None).as_app_error()
    assert isinstance(app_error, BadGatewayError)
    assert app_error.status_code == 502
    assert app_error.code == code
    assert app_error.detail


def test_bad_gateway_defaults():
    err = BadGatewayError()
    assert (err.status_code, err.code) == (502, "github_unavailable")


# ── Task 2: reviews, CI and branch existence ────────────────────────────────────────────────

SHA = "3674a5143d9b6e8f37800a251ae5502d94bde63a"


def _pr():
    return pr_snapshot_from_rest(
        load_fixture("pull_request_opened_draft")["payload"]["pull_request"]
    )


def _review(rid: int, state: str, login: str, uid: int, at: str | None) -> dict:
    return {
        "id": rid,
        "state": state,
        "user": {"login": login, "id": uid, "type": "User"},
        "submitted_at": at,
        "commit_id": SHA,
        "body": "",
    }


async def test_list_reviews_asks_for_100_per_page():
    reviews = [_review(1, "APPROVED", "bob-gh", 9001, "2026-11-08T00:19:54Z")]
    gh, rec = make(_json(reviews))
    assert await gh.list_reviews(REPO, 1) == reviews
    (request,) = rec.requests
    assert request.url.path == f"/repos/{REPO}/pulls/1/reviews"
    assert request.url.params["per_page"] == "100"


async def test_list_reviews_validates_before_any_request():
    gh, rec = make(_json([]))
    with pytest.raises(InvalidRepoError):
        await gh.list_reviews("../etc", 1)
    with pytest.raises(InvalidRepoError):
        await gh.list_reviews(REPO, 0)
    assert rec.requests == []


def test_review_facts_lowercase_the_rest_states():
    pr = _pr()
    reviews = [
        _review(1, "APPROVED", "bob-gh", 9001, "2026-11-08T00:19:54Z"),
        _review(2, "CHANGES_REQUESTED", "carol-gh", 9002, "2026-11-08T00:20:54Z"),
        _review(3, "COMMENTED", "soadap", 1, "2026-11-08T00:21:54Z"),
        _review(4, "DISMISSED", "dave-gh", 9004, "2026-11-08T00:22:54Z"),
    ]
    facts = review_facts_from_rest(REPO, pr.number, reviews, pr=pr)
    assert [f.state for f in facts] == ["approved", "changes_requested", "commented", "dismissed"]
    assert [f.reviewer.login for f in facts] == ["bob-gh", "carol-gh", "soadap", "dave-gh"]
    assert all(f.repo == REPO and f.pr_number == pr.number and f.pr is pr for f in facts)
    assert facts[0].submitted_at is not None and facts[0].submitted_at.tzinfo is not None


def test_review_facts_match_the_webhook_fact_for_the_same_review():
    from src.services.github_parser import parse_review

    payload = load_fixture("pull_request_review_approved")["payload"]
    hook = parse_review(payload)
    rest_review = {**payload["review"], "state": payload["review"]["state"].upper()}
    pr = pr_snapshot_from_rest(payload["pull_request"])
    (fact,) = review_facts_from_rest(
        payload["repository"]["full_name"], hook.pr_number, [rest_review], pr=pr
    )
    assert dataclasses.replace(fact, pr=hook.pr) == hook


def test_review_facts_skip_pending_reviews_and_deleted_accounts():
    pr = _pr()
    reviews = [
        _review(1, "PENDING", "bob-gh", 9001, None),
        {**_review(2, "APPROVED", "ghost", 0, "2026-11-08T00:19:54Z"), "user": None},
        _review(3, "APPROVED", "carol-gh", 9002, "2026-11-08T00:20:54Z"),
    ]
    facts = review_facts_from_rest(REPO, pr.number, reviews, pr=pr)
    assert [f.reviewer.login for f in facts] == ["carol-gh"]


def _suite(sid: int, slug: str, conclusion: str | None, at: str, status: str = "completed") -> dict:
    return {
        "id": sid,
        "status": status,
        "conclusion": conclusion,
        "head_sha": SHA,
        "head_branch": "chore/failci-thing",
        "updated_at": at,
        "app": {"slug": slug, "name": slug},
        "pull_requests": [{"number": 3}],
    }


async def test_check_suites_returns_the_suites():
    suites = [_suite(1, "github-actions", "success", "2026-11-08T00:21:03Z")]
    gh, rec = make(_json({"total_count": 1, "check_suites": suites}))
    assert await gh.check_suites(REPO, SHA) == suites
    (request,) = rec.requests
    assert request.url.path == f"/repos/{REPO}/commits/{SHA}/check-suites"
    assert request.url.params["per_page"] == "100"


async def test_check_suites_is_none_when_the_token_may_not_see_checks():
    gh, _ = make(_json({"message": BODY_MARKER}, 403))
    assert await gh.check_suites(REPO, SHA) is None


async def test_check_suites_still_raises_a_rate_limit():
    gh, _ = make(_json({"message": BODY_MARKER}, 403, {"x-ratelimit-remaining": "0"}))
    with pytest.raises(GitHubRateLimited):
        await gh.check_suites(REPO, SHA)


@pytest.mark.parametrize("sha", ["", "xyz", "../../etc", SHA + "/x", "g" * 40])
async def test_a_bad_sha_is_refused_before_any_request(sha):
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.check_suites(REPO, sha)
    with pytest.raises(InvalidRepoError):
        await gh.combined_status(REPO, sha)
    assert rec.requests == []


async def test_combined_status_returns_state_and_total_count():
    body = {"state": "pending", "total_count": 0, "statuses": [], "sha": SHA}
    gh, rec = make(_json(body))
    status = await gh.combined_status(REPO, SHA)
    assert status["state"] == "pending" and status["total_count"] == 0
    assert rec.requests[0].url.path == f"/repos/{REPO}/commits/{SHA}/status"


def test_ci_facts_keep_the_latest_suite_per_app():
    suites = [
        _suite(10, "github-actions", "failure", "2026-11-08T00:21:03Z"),
        _suite(11, "github-actions", "success", "2026-11-08T00:25:00Z"),
        _suite(20, "vercel", "neutral", "2026-11-08T00:22:00Z"),
    ]
    facts = ci_facts_from_rest(REPO, SHA, suites, None)
    assert facts == [
        CiFact(
            repo=REPO,
            head_sha=SHA,
            pr_numbers=(3,),
            source="suite",
            name="github-actions",
            conclusion="success",
            updated_at=facts[0].updated_at,
            suite_id=11,
        ),
        CiFact(
            repo=REPO,
            head_sha=SHA,
            pr_numbers=(3,),
            source="suite",
            name="vercel",
            conclusion="success",
            updated_at=facts[1].updated_at,
            suite_id=20,
        ),
    ]


def test_ci_facts_break_an_updated_at_tie_by_suite_id():
    at = "2026-11-08T00:21:03Z"
    suites = [
        _suite(12, "github-actions", "success", at),
        _suite(10, "github-actions", "failure", at),
    ]
    (fact,) = ci_facts_from_rest(REPO, SHA, suites, None)
    assert (fact.suite_id, fact.conclusion) == (12, "success")


def test_ci_facts_skip_suites_that_have_not_completed():
    suites = [
        _suite(10, "github-actions", "failure", "2026-11-08T00:21:03Z"),
        _suite(11, "github-actions", None, "2026-11-08T00:25:00Z", status="queued"),
        _suite(20, "dependabot", None, "2026-11-08T00:25:00Z", status="queued"),
    ]
    (fact,) = ci_facts_from_rest(REPO, SHA, suites, None)
    assert (fact.name, fact.conclusion, fact.suite_id) == ("github-actions", "failure", 10)


def test_ci_facts_match_the_webhook_fact_for_the_same_suite():
    from src.services.github_parser import parse_check_suite

    payload = load_fixture("check_suite_failure")["payload"]
    suite = payload["check_suite"]
    (fact,) = ci_facts_from_rest(
        payload["repository"]["full_name"], suite["head_sha"], [suite], None
    )
    assert fact == parse_check_suite(payload)


def test_ci_facts_ignore_an_empty_combined_status():
    status = {"state": "pending", "total_count": 0, "statuses": []}
    assert ci_facts_from_rest(REPO, SHA, [], status) == []
    assert ci_facts_from_rest(REPO, SHA, None, status) == []


def test_ci_facts_read_each_status_context():
    status = {
        "state": "failure",
        "total_count": 2,
        "statuses": [
            {"context": "ci/lint", "state": "success", "updated_at": "2026-11-08T00:21:03Z"},
            {"context": "deploy/preview", "state": "error", "updated_at": "2026-11-08T00:22:03Z"},
        ],
    }
    facts = ci_facts_from_rest(REPO, SHA, None, status)
    assert [(f.source, f.name, f.conclusion, f.pr_numbers) for f in facts] == [
        ("status", "ci/lint", "success", ()),
        ("status", "deploy/preview", "failure", ()),
    ]
    assert all(f.head_sha == SHA and f.repo == REPO for f in facts)


def test_ci_facts_with_no_suite_access_return_only_status_facts():
    status = {
        "state": "success",
        "total_count": 1,
        "statuses": [{"context": "ci", "state": "success", "updated_at": "2026-11-08T00:21:03Z"}],
    }
    facts = ci_facts_from_rest(REPO, SHA, None, status)
    assert [f.source for f in facts] == ["status"]


async def test_branch_exists_on_200_and_quotes_the_ref():
    gh, rec = make(_json({"name": "feat/UL-1-x"}))
    assert await gh.branch_exists(REPO, "feat/UL-1-x") is True
    (request,) = rec.requests
    assert request.url.raw_path == f"/repos/{REPO}/branches/feat%2FUL-1-x".encode()


async def test_branch_exists_is_false_on_404():
    gh, _ = make(_json({"message": "Branch not found"}, 404))
    assert await gh.branch_exists(REPO, "feat/UL-1-x") is False


async def test_branch_exists_raises_other_errors():
    gh, _ = make(_json({"message": BODY_MARKER}, 401))
    with pytest.raises(GitHubTokenRejected):
        await gh.branch_exists(REPO, "feat/UL-1-x")


@pytest.mark.parametrize("ref", ["", ".", "..", "x" * 256, "a\nb", "a\x00b"])
async def test_a_bad_ref_is_refused_before_any_request(ref):
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.branch_exists(REPO, ref)
    assert rec.requests == []


async def test_ref_characters_never_escape_the_path():
    gh, rec = make(_json({}))
    await gh.branch_exists(REPO, "../../orgs/x?y=1#z")
    raw = rec.requests[0].url.raw_path
    assert raw == f"/repos/{REPO}/branches/..%2F..%2Forgs%2Fx%3Fy%3D1%23z".encode()
    assert rec.requests[0].url.query == b""


def test_the_client_has_no_write_back_methods():
    """The two GitHub writes here: `redeliver` (04-12: re-request a missed delivery) and
    `invite` (04-16: the org invite a lead explicitly asks for; `get_user` and `is_member` are
    its reads). Nothing writes to PRs, issues, statuses or checks."""
    public = {name for name in dir(GitHubClient) if not name.startswith("_")}
    assert public == {
        "aclose",
        "branch_exists",
        "check_suites",
        "combined_status",
        "get_file",  # a read: the DB schema page (Phase 11)
        "get_pull",
        "get_user",
        "invite",
        "is_member",
        "is_member_strict",  # a read: the registration gate (05.1-16)
        "latest_commit_for_path",  # a read: the DB schema page (Phase 11)
        "list_deliveries",
        "list_open_pulls",
        "list_reviews",
        "maybe",
        "public",  # the anonymous-or-token client for public reads (Phase 11)
        "redeliver",
        "repo_visible",  # a read (WR-05)
    }


# ── is_member_strict: the registration gate (05.1-16, D-28) ──────────────────────────────

MEMBERS_PATH = "/orgs/ulbi-project-group-12/members/Ivan-Dev"


async def test_is_member_strict_is_true_only_on_204():
    gh, rec = make(lambda request: httpx.Response(204))
    assert await gh.is_member_strict("ulbi-project-group-12", "Ivan-Dev") is True
    assert [r.url.path for r in rec.requests] == [MEMBERS_PATH]
    assert rec.requests[0].headers["authorization"] == f"Bearer {TOKEN}"


async def test_is_member_strict_is_false_on_404():
    gh, _ = make(lambda request: httpx.Response(404, json={"message": "Not Found"}))
    assert await gh.is_member_strict("ulbi-project-group-12", "Ivan-Dev") is False


async def test_is_member_strict_treats_a_302_as_an_outage():
    """302 is GitHub's answer when the token's owner cannot see the members: unknown, so the
    gate must not read it as either answer."""
    location = "https://api.github.com/orgs/ulbi-project-group-12/public_members/Ivan-Dev"
    gh, rec = make(lambda request: httpx.Response(302, headers={"location": location}))
    with pytest.raises(GitHubUnavailable) as info:
        await gh.is_member_strict("ulbi-project-group-12", "Ivan-Dev")
    assert info.value.status == 302
    assert len(rec.requests) == 1  # the redirect is never followed


@pytest.mark.parametrize(
    ("status", "headers", "error"),
    [
        (401, {}, GitHubTokenRejected),
        (403, {"x-ratelimit-remaining": "0"}, GitHubRateLimited),
        (403, {"retry-after": "30"}, GitHubRateLimited),
        (403, {}, GitHubForbidden),
        (429, {}, GitHubRateLimited),
        (500, {}, GitHubUnavailable),
        (503, {}, GitHubUnavailable),
        (200, {}, GitHubUnavailable),  # a 2xx other than 204 is not a yes
        (202, {}, GitHubUnavailable),
    ],
)
async def test_is_member_strict_raises_on_every_other_answer(status, headers, error):
    gh, _ = make(lambda request: httpx.Response(status, headers=headers))
    with pytest.raises(error) as info:
        await gh.is_member_strict("ulbi-project-group-12", "Ivan-Dev")
    assert info.value.status == status
    assert TOKEN not in str(info.value)


@pytest.mark.parametrize("transport_error", [httpx.ConnectTimeout, httpx.ReadTimeout])
async def test_is_member_strict_is_unavailable_on_a_transport_error(transport_error):
    def handler(request: httpx.Request) -> httpx.Response:
        raise transport_error("boom", request=request)

    gh, _ = make(handler)
    with pytest.raises(GitHubUnavailable) as info:
        await gh.is_member_strict("ulbi-project-group-12", "Ivan-Dev")
    assert info.value.status is None


@pytest.mark.parametrize(("org", "login"), [("not/an-org", "Ivan-Dev"), ("ulbi", "-bad-")])
async def test_is_member_strict_checks_both_handles_before_any_request(org, login):
    gh, rec = make(lambda request: httpx.Response(204))
    with pytest.raises(InvalidRepoError):
        await gh.is_member_strict(org, login)
    assert rec.requests == []


async def test_is_member_still_reads_a_302_as_not_a_member():
    """The org invite (04-16) keeps the lenient reading, so it still tries the invite."""
    gh, _ = make(lambda request: httpx.Response(302, headers={"location": "https://x"}))
    assert await gh.is_member("ulbi-project-group-12", "Ivan-Dev") is False


# ── list_open_pulls: discovery for resync all (04-12) ──────────────────────────────────────


async def test_list_open_pulls_follows_the_next_link():
    nxt = "https://api.github.com/repositories/42/pulls?state=open&per_page=100&page=2"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("page") == "2":
            return httpx.Response(200, json=[{"number": 3}])
        return httpx.Response(
            200, json=[{"number": 1}, {"number": 2}], headers={"link": f'<{nxt}>; rel="next"'}
        )

    gh, rec = make(handler)
    pulls = await gh.list_open_pulls(REPO)
    assert [p["number"] for p in pulls] == [1, 2, 3]
    first, second = rec.requests
    assert first.url.path == f"/repos/{REPO}/pulls"
    assert dict(first.url.params) == {"state": "open", "per_page": "100"}
    assert str(second.url) == nxt
    assert second.headers["authorization"] == f"Bearer {TOKEN}"


async def test_list_open_pulls_never_follows_a_link_off_the_api_host():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=[{"number": 1}], headers={"link": '<https://evil.example/x>; rel="next"'}
        )

    gh, rec = make(handler)
    with pytest.raises(GitHubUnavailable):
        await gh.list_open_pulls(REPO)
    assert len(rec.requests) == 1


async def test_list_open_pulls_stops_after_ten_pages():
    nxt = "https://api.github.com/repositories/42/pulls?page=n"
    gh, rec = make(_json([{"number": 1}], headers={"link": f'<{nxt}>; rel="next"'}))
    pulls = await gh.list_open_pulls(REPO)
    assert len(rec.requests) == 10 and len(pulls) == 10


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, GitHubTokenRejected), (429, GitHubRateLimited), (500, GitHubUnavailable)],
)
async def test_list_open_pulls_maps_errors_without_the_body(status, error):
    gh, _ = make(_json({"message": BODY_MARKER}, status=status))
    with pytest.raises(error) as raised:
        await gh.list_open_pulls(REPO)
    assert BODY_MARKER not in str(raised.value) and TOKEN not in str(raised.value)


async def test_list_open_pulls_checks_the_repo_first():
    gh, rec = make(_json([]))
    with pytest.raises(InvalidRepoError):
        await gh.list_open_pulls("../../orgs/x")
    assert rec.requests == []


# ── Public reads for the DB schema page (Phase 11, D-14) ─────────────────────────────────────

SCHEMA_REPO = "ulbi-project-group-12/planktonic"
SCHEMA_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def test_quote_path_quotes_every_segment():
    assert _quote_path("a b/c#d") == "a%20b/c%23d"
    assert _quote_path("apps/api/prisma/schema.prisma") == "apps/api/prisma/schema.prisma"


@pytest.mark.parametrize("path", ["", "a/../b", "..", "a//b", "/a", "a/", "a/\nb", "a\x00b"])
async def test_a_bad_file_path_is_refused_before_any_request(path):
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.get_file(SCHEMA_REPO, path, SCHEMA_SHA, max_bytes=1000)
    with pytest.raises(InvalidRepoError):
        await gh.latest_commit_for_path(SCHEMA_REPO, path)
    assert rec.requests == []


async def test_public_without_a_token_sends_no_authorization(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    rec = Recorder(_json([]))
    async with GitHubClient.public(settings, transport=httpx.MockTransport(rec)) as gh:
        assert gh is not None
        assert await gh.latest_commit_for_path(SCHEMA_REPO, "schema.prisma") is None
    assert "authorization" not in rec.requests[0].headers
    assert rec.requests[0].url.host == "api.github.com"


async def test_public_with_a_token_sends_it_as_a_bearer(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    rec = Recorder(_json([]))
    async with GitHubClient.public(settings, transport=httpx.MockTransport(rec)) as gh:
        await gh.latest_commit_for_path(SCHEMA_REPO, "schema.prisma", ref="develop")
    request = rec.requests[0]
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert dict(request.url.params) == {"path": "schema.prisma", "per_page": "1", "sha": "develop"}
    assert TOKEN not in str(request.url)


async def test_a_redirect_is_unavailable_and_not_followed():
    gh, rec = make(
        lambda request: httpx.Response(301, headers={"location": "https://evil.example/x"})
    )
    with pytest.raises(GitHubUnavailable):
        await gh.latest_commit_for_path(SCHEMA_REPO, "schema.prisma")
    assert len(rec.requests) == 1


async def test_get_file_refuses_encoding_none():
    gh, _ = make(_json({"type": "file", "encoding": "none", "size": 10, "content": ""}))
    with pytest.raises(FileRefused) as info:
        await gh.get_file(SCHEMA_REPO, "schema.prisma", SCHEMA_SHA, max_bytes=1000)
    assert info.value.code == "schema_not_text"
    assert str(info.value) == "schema_not_text"


async def test_get_file_decodes_wrapped_base64_and_checks_the_size_first():
    gh, rec = make(
        _json({"type": "file", "encoding": "base64", "size": 5, "content": "aGVs\nbG8=\n"})
    )
    file = await gh.get_file(SCHEMA_REPO, "a b/schema.prisma", SCHEMA_SHA, max_bytes=1000)
    assert (file.text, file.size) == ("hello", 5)
    assert rec.requests[0].url.raw_path == (
        f"/repos/{SCHEMA_REPO}/contents/a%20b/schema.prisma?ref={SCHEMA_SHA}".encode()
    )
    gh, _ = make(_json({"type": "file", "encoding": "base64", "size": 6, "content": "aGVsbG8="}))
    with pytest.raises(FileRefused) as info:
        await gh.get_file(SCHEMA_REPO, "schema.prisma", SCHEMA_SHA, max_bytes=5)
    assert info.value.code == "schema_too_large"


def _b64_file(path: str, text: str) -> dict:
    import base64 as _b64

    raw = text.encode("utf-8")
    return {
        "type": "file",
        "encoding": "base64",
        "size": len(raw),
        "path": path,
        "content": _b64.b64encode(raw).decode("ascii"),
    }


def _folder_transport(files: dict[str, str], extra: list | None = None):
    """A contents API for the folder `apps/api/prisma/schema` and its files."""
    folder = "apps/api/prisma/schema"
    listing = [{"type": "file", "name": name, "path": f"{folder}/{name}"} for name in files] + (
        extra or []
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.split(b"?", 1)[0].decode()
        base = f"/repos/{SCHEMA_REPO}/contents/{folder}"
        if path == base:
            return httpx.Response(200, json=listing)
        for name, text in files.items():
            if path == f"{base}/{name}":
                return httpx.Response(200, json=_b64_file(f"{folder}/{name}", text))
        return httpx.Response(404, json={"message": "Not Found"})

    return handler


async def test_get_file_reads_a_prisma_folder_in_name_order():
    """Prisma's multi-file schema (planktonic since UL-125): the folder's `.prisma` files are
    read at the same commit, joined in name order; other entries and steered paths are skipped."""
    files = {"schema.prisma": "datasource db {}", "channel.prisma": "model Channel {}"}
    extra = [
        {"type": "file", "name": "README.md", "path": "apps/api/prisma/schema/README.md"},
        {"type": "dir", "name": "sub", "path": "apps/api/prisma/schema/sub"},
        {"type": "file", "name": "evil.prisma", "path": "other/evil.prisma"},
    ]
    gh, rec = make(_folder_transport(files, extra))
    file = await gh.get_file(SCHEMA_REPO, "apps/api/prisma/schema", SCHEMA_SHA, max_bytes=1000)
    assert file.folder is True and file.sha is None
    assert file.text == "model Channel {}\n\ndatasource db {}"
    assert file.size == len("model Channel {}") + len("datasource db {}")
    paths = [r.url.raw_path.decode() for r in rec.requests]
    assert paths == [
        f"/repos/{SCHEMA_REPO}/contents/apps/api/prisma/schema?ref={SCHEMA_SHA}",
        f"/repos/{SCHEMA_REPO}/contents/apps/api/prisma/schema/channel.prisma?ref={SCHEMA_SHA}",
        f"/repos/{SCHEMA_REPO}/contents/apps/api/prisma/schema/schema.prisma?ref={SCHEMA_SHA}",
    ]


async def test_a_prisma_folder_shares_one_byte_budget_and_needs_a_prisma_file():
    gh, _ = make(_folder_transport({"a.prisma": "x" * 6, "b.prisma": "y" * 6}))
    with pytest.raises(FileRefused) as info:
        await gh.get_file(SCHEMA_REPO, "apps/api/prisma/schema", SCHEMA_SHA, max_bytes=10)
    assert info.value.code == "schema_too_large"
    gh, _ = make(
        _folder_transport(
            {}, [{"type": "file", "name": "x.md", "path": "apps/api/prisma/schema/x.md"}]
        )
    )
    with pytest.raises(FileRefused) as info:
        await gh.get_file(SCHEMA_REPO, "apps/api/prisma/schema", SCHEMA_SHA, max_bytes=10)
    assert info.value.code == "schema_not_text"


async def test_get_file_ref_must_be_a_sha():
    gh, rec = make(_json({}))
    with pytest.raises(InvalidRepoError):
        await gh.get_file(SCHEMA_REPO, "schema.prisma", "main", max_bytes=1000)
    assert rec.requests == []


async def test_latest_commit_needs_a_sha_and_a_date():
    gh, _ = make(_json([{"sha": "not-a-sha", "commit": {}}]))
    with pytest.raises(GitHubUnavailable):
        await gh.latest_commit_for_path(SCHEMA_REPO, "schema.prisma")
    gh, _ = make(_json([{"sha": SCHEMA_SHA, "commit": {"committer": {"date": "never"}}}]))
    with pytest.raises(GitHubUnavailable):
        await gh.latest_commit_for_path(SCHEMA_REPO, "schema.prisma")
