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
    GitHubClient,
    GitHubError,
    GitHubForbidden,
    GitHubNotFound,
    GitHubRateLimited,
    GitHubTokenRejected,
    GitHubUnavailable,
    InvalidRepoError,
)
from src.services.github_parser import parse_pull_request, pr_snapshot_from_rest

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
