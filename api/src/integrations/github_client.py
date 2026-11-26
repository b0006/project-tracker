"""A small GitHub REST v3 client for recovery (GH-06, D-22, D-24).

Read-only by design. The tracker never writes to GitHub on anyone's behalf: no comments, labels,
commit statuses, check runs, assignees, reviewer requests or PR edits. The only writes the phase
allows are redelivery requests for missed deliveries (04-12, `redeliver`) and the org invite a
lead explicitly asks for (04-16, `invite`, with its reads `get_user` and `is_member`); this
module has no method for anything else. Self-registration (05.1-16) only reads: `get_user` and
`is_member_strict`, the org gate that treats a 302 as an outage.

The token (`GITHUB_TOKEN`, optional, D-24) travels only in the `Authorization` header. It is
never put in a URL, logged, stored or echoed: errors carry a code and the HTTP status, never
GitHub's response body or a request header. `repo` is validated against `_REPO_RE` before any
path is built, and ref segments are URL-quoted, so stored data cannot steer a request elsewhere.

Use `GitHubClient.maybe(settings)`: it yields `None` without a token, so callers degrade to
"recompute from what we know" instead of trying.

One read works without a token (Phase 11, D-14): the database schema page reads one public file,
`latest_commit_for_path` then `get_file`, through `GitHubClient.public(settings)`, which always
yields a client: anonymous (no `Authorization` header at all) without `GITHUB_TOKEN`, with the
token when it is set. Still read-only; the repo, branch and path come only from validated
settings, every path segment is URL-quoted and the `ref` is the commit sha GitHub just named.
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import httpx

from ..core.errors import BadGatewayError
from ..core.github_keys import GITHUB_LOGIN_RE

if TYPE_CHECKING:
    from ..core.config import Settings

API_URL = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "ulbi-tracker"
TIMEOUT_SECONDS = 10.0
# Pages a list call follows at most (100 items each): far beyond a 9-person team's open PRs.
MAX_PAGES = 10

# GitHub's own limits: owner ≤ 39 of [A-Za-z0-9-], repository ≤ 100 of [A-Za-z0-9._-].
_REPO_RE = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_OWNER_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")
_DIGITS_RE = re.compile(r"^[0-9]{1,20}$")
# Deliveries are paged 100 at a time; 30 pages cover three busy days of a 9-person team.
MAX_DELIVERY_PAGES = 30


class InvalidRepoError(ValueError):
    """A repo, number, sha or ref that may not be put in a GitHub API path. Raised before any
    request is made. The message never repeats the value."""


class GitHubError(Exception):
    """A GitHub call that did not give an answer. `code` is the 502 code the adapters return;
    `status` is GitHub's HTTP status (None for a timeout or a transport error)."""

    code = "github_unavailable"
    detail = "GitHub is not reachable right now. Try again later."

    def __init__(self, *, status: int | None = None) -> None:
        self.status = status
        suffix = f", HTTP {status}" if status is not None else ""
        super().__init__(f"{self.detail} (code: {self.code}{suffix})")

    def as_app_error(self) -> BadGatewayError:
        return BadGatewayError(self.code, self.detail)


class GitHubUnavailable(GitHubError):  # noqa: N818 (names fixed by the phase plan)
    """5xx, a timeout, a transport error, a redirect, a body that is not JSON, or any status the
    client does not map more precisely."""


class GitHubTokenRejected(GitHubError):  # noqa: N818 (names fixed by the phase plan)
    """401: the token is missing, expired or revoked."""

    code = "github_token_rejected"
    detail = "GitHub rejected the server token. Ask the lead to replace GITHUB_TOKEN."


class GitHubForbidden(GitHubError):  # noqa: N818 (names fixed by the phase plan)
    """403 that is not a rate limit: the token lacks a permission (a fine-grained token without
    access to this repository or endpoint). For the adapters the remedy is the token's, so the
    code is `github_token_rejected`."""

    code = "github_token_rejected"
    detail = "The server token is not allowed to read that from GitHub."


class GitHubRateLimited(GitHubError):  # noqa: N818 (names fixed by the phase plan)
    """429, or 403 with no primary rate limit left or a `retry-after` (secondary limit)."""

    code = "github_rate_limited"
    detail = "GitHub's rate limit is used up. Try again later."


class GitHubUnprocessable(GitHubUnavailable):
    """422: GitHub understood the request and refused it (an invite to someone it cannot be
    sent to). A `GitHubUnavailable`, so callers that do not care keep their behaviour."""


class GitHubNotFound(GitHubError):  # noqa: N818 (names fixed by the phase plan)
    """404 / 410: the repository, PR or branch does not exist (or the token cannot see it)."""

    detail = "GitHub does not have that (or the server token cannot see it)."


def _check_repo(repo: str) -> str:
    if not isinstance(repo, str) or not _REPO_RE.fullmatch(repo):
        raise InvalidRepoError("Not an owner/name repository.")
    if repo.split("/", 1)[1] in {".", ".."}:
        raise InvalidRepoError("Not an owner/name repository.")
    return repo


def _check_number(number: int) -> int:
    if type(number) is not int or number < 1:
        raise InvalidRepoError("Not a pull request number.")
    return number


def _check_sha(sha: str) -> str:
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        raise InvalidRepoError("Not a commit sha.")
    return sha


def _quote_ref(ref: str) -> str:
    if (
        not isinstance(ref, str)
        or ref in {"", ".", ".."}
        or len(ref) > 255
        or any(ord(c) < 32 or ord(c) == 127 for c in ref)
    ):
        raise InvalidRepoError("Not a branch name.")
    # `safe=""`: a slash in `feat/UL-1-x` goes out as %2F, so a ref is always one path segment.
    return quote(ref, safe="")


def _quote_path(path: str) -> str:
    """A file path in a repository as URL path segments: each segment quoted with `safe=""`, so
    `?`, `#`, `%` or a space can never end or steer the path. Empty, `.` and `..` segments and
    control characters are refused before any request (the message never repeats the value)."""
    if not isinstance(path, str) or not path or len(path) > 255:
        raise InvalidRepoError("Not a file path.")
    segments = path.split("/")
    for seg in segments:
        if seg in {"", ".", ".."} or any(ord(c) < 32 or ord(c) == 127 for c in seg):
            raise InvalidRepoError("Not a file path.")
    return "/".join(quote(seg, safe="") for seg in segments)


def _check_login(login: str, what: str = "GitHub username") -> str:
    """A user or org login: GitHub's username rule, so it is always one plain path segment."""
    if not isinstance(login, str) or not GITHUB_LOGIN_RE.fullmatch(login):
        raise InvalidRepoError(f"Not a {what}.")
    return login


def _check_digits(value: str, what: str) -> str:
    if not isinstance(value, str) or not _DIGITS_RE.fullmatch(value):
        raise InvalidRepoError(f"Not a {what}.")
    return value


def _hook_base(scope: str, hook_id: str, org: str | None) -> str:
    """`/repos/{owner}/{name}/hooks/{id}` for `repo:<owner>/<name>`, `/orgs/{org}/hooks/{id}`
    for `org` (D-23). Every segment is checked; the values are never repeated in the error."""
    hook = _check_digits(hook_id, "hook id")
    if scope == "org":
        if not isinstance(org, str) or not _OWNER_RE.fullmatch(org):
            raise InvalidRepoError("Not an organization.")
        return f"/orgs/{org}/hooks/{hook}"
    if isinstance(scope, str) and scope.startswith("repo:"):
        return f"/repos/{_check_repo(scope.removeprefix('repo:'))}/hooks/{hook}"
    raise InvalidRepoError("Not a hook scope.")


@dataclass(frozen=True)
class HookDelivery:
    """One delivery attempt of a hook. `id` is GitHub's int64 attempt id kept as a string (it
    exceeds 2^53, so a JSON number would lose digits in JavaScript); `guid` is the
    `X-GitHub-Delivery` value the receiver stores as `github_deliveries.delivery_id`."""

    id: str
    guid: str
    delivered_at: datetime
    status_code: int
    redelivery: bool


@dataclass(frozen=True)
class CommitRef:
    """The newest commit that touched a path: its full sha and its committer time (UTC)."""

    sha: str
    committed_at: datetime


@dataclass(frozen=True)
class FileContent:
    """One file read through the contents API: the blob sha, GitHub's `size` in bytes and the
    decoded UTF-8 text. For a folder of `.prisma` files (Prisma's multi-file schema) `folder` is
    True, `sha` is None, `size` is the sum and `text` the files joined in name order."""

    sha: str | None
    size: int
    text: str
    folder: bool = False


# Prisma's multi-file schema: at most this many `.prisma` files are read from one folder.
SCHEMA_FOLDER_MAX_FILES = 50


class FileRefused(ValueError):  # noqa: N818 (names fixed by the phase plan)
    """The file exists but the tracker will not read it: `schema_too_large` (over the byte cap,
    checked before decoding) or `schema_not_text` (not a base64 file, or not UTF-8). The message
    is the code only, never the content."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when.astimezone(UTC)


def _hook_delivery(item: Any) -> HookDelivery | None:
    """A list item as a `HookDelivery`, or None when it lacks what the sweep needs."""
    if not isinstance(item, dict):
        return None
    raw_id, guid, at = item.get("id"), item.get("guid"), item.get("delivered_at")
    if type(raw_id) is int and raw_id > 0:
        delivery_id = str(raw_id)
    elif isinstance(raw_id, str) and _DIGITS_RE.fullmatch(raw_id):
        delivery_id = raw_id
    else:
        return None
    if not isinstance(guid, str) or not guid or len(guid) > 64 or not isinstance(at, str):
        return None
    try:
        when = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    code = item.get("status_code")
    return HookDelivery(
        id=delivery_id,
        guid=guid,
        delivered_at=when.astimezone(UTC),
        status_code=code if type(code) is int else 0,
        redelivery=bool(item.get("redelivery")),
    )


def _raise_for(response: httpx.Response) -> None:
    status = response.status_code
    if 200 <= status < 300:
        return
    if status == 401:
        raise GitHubTokenRejected(status=status)
    if status == 429:
        raise GitHubRateLimited(status=status)
    if status == 403:
        if response.headers.get("x-ratelimit-remaining") == "0" or response.headers.get(
            "retry-after"
        ):
            raise GitHubRateLimited(status=status)
        raise GitHubForbidden(status=status)
    if status in (404, 410):
        raise GitHubNotFound(status=status)
    if status == 422:
        raise GitHubUnprocessable(status=status)
    raise GitHubUnavailable(status=status)


class GitHubClient:
    """One `httpx.AsyncClient` with the server token. Create it with `maybe(settings)` in app
    code; tests pass an `httpx.MockTransport`."""

    def __init__(
        self,
        token: str | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        base_url: str = API_URL,
    ) -> None:
        # httpx logs every request URL at INFO; keep it (and anything it may grow) out of the logs.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": USER_AGENT,
        }
        if token:
            # Never sent at all when anonymous (D-14): no empty `Bearer ` either.
            headers["Authorization"] = f"Bearer {token}"
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            follow_redirects=False,
            headers=headers,
        )

    def __repr__(self) -> str:
        return "GitHubClient()"

    @classmethod
    @asynccontextmanager
    async def maybe(
        cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> AsyncIterator[GitHubClient | None]:
        """A client when `GITHUB_TOKEN` is set, else `None` (D-24). Closed on exit."""
        token = (settings.GITHUB_TOKEN or "").strip()
        if not token:
            yield None
            return
        client = cls(token, transport=transport)
        try:
            yield client
        finally:
            await client.aclose()

    @classmethod
    @asynccontextmanager
    async def public(
        cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> AsyncIterator[GitHubClient]:
        """Always a client on the fixed `API_URL` (Phase 11, D-14): with `GITHUB_TOKEN` when it is
        set, anonymous otherwise (60 requests an hour per IP). For public reads only; `maybe`
        stays the gate of everything that needs the token. Closed on exit."""
        token = (settings.GITHUB_TOKEN or "").strip() or None
        client = cls(token, transport=transport)
        try:
            yield client
        finally:
            await client.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _send(self, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        try:
            return await self._http.get(path, params=params)
        except httpx.TransportError:  # TimeoutException is a TransportError
            # `from None`: the httpx exception names the request; nothing of it travels on.
            raise GitHubUnavailable() from None

    async def _get_json(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self._send(path, params=params)
        _raise_for(response)
        try:
            return response.json()
        except ValueError:
            raise GitHubUnavailable(status=response.status_code) from None

    def _next_url(self, response: httpx.Response) -> str | None:
        """The `Link: <…>; rel="next"` URL, only when it points back at the API host (a page
        link elsewhere would carry the token there); `None` on the last page."""
        url = response.links.get("next", {}).get("url")
        if not url:
            return None
        target, base = httpx.URL(url), self._http.base_url
        if (target.scheme, target.host, target.port) != (base.scheme, base.host, base.port):
            raise GitHubUnavailable(status=response.status_code)
        return url

    async def _pages(
        self, path: str, *, params: dict[str, Any], max_pages: int
    ) -> AsyncGenerator[list[Any], None]:
        """Each page of a list endpoint, following `rel="next"` up to `max_pages` pages. The
        first request uses `path` + `params`; later ones the link as GitHub wrote it (its
        query already carries `per_page` and the `page` / `cursor`)."""
        response = await self._send(path, params=params)
        for page in range(max_pages):
            _raise_for(response)
            try:
                data = response.json()
            except ValueError:
                raise GitHubUnavailable(status=response.status_code) from None
            if not isinstance(data, list):
                raise GitHubUnavailable(status=response.status_code)
            yield data
            url = self._next_url(response)
            if url is None or page == max_pages - 1:
                return
            response = await self._send(url)

    async def list_open_pulls(self, repo: str) -> list[dict[str, Any]]:
        """`GET /repos/{repo}/pulls?state=open&per_page=100`, every page (at most 10). Resync
        all uses it to find PRs whose `opened` delivery was lost (RESEARCH Pattern 8)."""
        path = f"/repos/{_check_repo(repo)}/pulls"
        pulls: list[dict[str, Any]] = []
        async for page in self._pages(
            path, params={"state": "open", "per_page": 100}, max_pages=MAX_PAGES
        ):
            pulls.extend(p for p in page if isinstance(p, dict))
        return pulls

    async def get_pull(self, repo: str, number: int) -> dict[str, Any]:
        """`GET /repos/{repo}/pulls/{number}`: the webhook `pull_request` object."""
        path = f"/repos/{_check_repo(repo)}/pulls/{_check_number(number)}"
        data = await self._get_json(path)
        if not isinstance(data, dict):
            raise GitHubUnavailable(status=200)
        return data

    async def list_reviews(self, repo: str, number: int) -> list[dict[str, Any]]:
        """`GET /repos/{repo}/pulls/{number}/reviews?per_page=100`, oldest first. States are
        UPPERCASE here (the webhook sends lower case); `review_facts_from_rest` normalises."""
        path = f"/repos/{_check_repo(repo)}/pulls/{_check_number(number)}/reviews"
        data = await self._get_json(path, params={"per_page": 100})
        if not isinstance(data, list):
            raise GitHubUnavailable(status=200)
        return data

    async def check_suites(self, repo: str, sha: str) -> list[dict[str, Any]] | None:
        """`GET /repos/{repo}/commits/{sha}/check-suites?per_page=100` → the `check_suites` list.
        `None` when GitHub answers 403 without a rate limit: a fine-grained token may not be
        granted check-suite access (RESEARCH A3), so reconcile keeps the stored CI state and the
        webhooks keep delivering CI live. A rate limit still raises."""
        path = f"/repos/{_check_repo(repo)}/commits/{_check_sha(sha)}/check-suites"
        try:
            data = await self._get_json(path, params={"per_page": 100})
        except GitHubForbidden:
            return None
        suites = data.get("check_suites") if isinstance(data, dict) else None
        if not isinstance(suites, list):
            raise GitHubUnavailable(status=200)
        return suites

    async def combined_status(self, repo: str, sha: str) -> dict[str, Any]:
        """`GET /repos/{repo}/commits/{sha}/status` → `{state, total_count, statuses}`.
        `total_count == 0` means no statuses at all (GitHub still says `pending`, Pitfall 4)."""
        path = f"/repos/{_check_repo(repo)}/commits/{_check_sha(sha)}/status"
        data = await self._get_json(path)
        if not isinstance(data, dict):
            raise GitHubUnavailable(status=200)
        return {
            "state": data.get("state"),
            "total_count": data.get("total_count", 0),
            "statuses": data.get("statuses") or [],
        }

    async def repo_visible(self, repo: str) -> bool:
        """`GET /repos/{repo}`: True on 200, False on 404 / 410. GitHub answers 404 both for a
        repository that does not exist and for one the token cannot see (a fine-grained token
        scoped to other repositories), so a branch 404 means "deleted" only when this is True
        (WR-05)."""
        response = await self._send(f"/repos/{_check_repo(repo)}")
        if response.status_code in (404, 410):
            return False
        _raise_for(response)
        return True

    async def branch_exists(self, repo: str, ref: str) -> bool:
        """`GET /repos/{repo}/branches/{ref}`: True on 200, False on 404 (deleted, or the
        repository is not visible to the token: check `repo_visible` before trusting False)."""
        path = f"/repos/{_check_repo(repo)}/branches/{_quote_ref(ref)}"
        response = await self._send(path)
        if response.status_code == 404:
            return False
        _raise_for(response)
        return True

    async def list_deliveries(
        self, scope: str, hook_id: str, *, since: datetime, org: str | None = None
    ) -> list[HookDelivery]:
        """`GET …/hooks/{id}/deliveries?per_page=100`, newest first, following the `cursor`
        links until a delivery older than `since` (GitHub redelivers only the last 3 days) or
        the last page. Items the sweep cannot read are skipped."""
        path = f"{_hook_base(scope, hook_id, org)}/deliveries"
        found: list[HookDelivery] = []
        pages = self._pages(path, params={"per_page": 100}, max_pages=MAX_DELIVERY_PAGES)
        async with aclosing(pages):
            async for page in pages:
                older = False
                for item in page:
                    delivery = _hook_delivery(item)
                    if delivery is None:
                        continue
                    if delivery.delivered_at < since:
                        older = True
                        continue
                    found.append(delivery)
                if older:
                    break
        return found

    async def redeliver(
        self, scope: str, hook_id: str, delivery_id: str, *, org: str | None = None
    ) -> None:
        """`POST …/hooks/{id}/deliveries/{delivery_id}/attempts` (202): ask GitHub to send a
        failed delivery again. One of the two GitHub writes the phase allows (04-08)."""
        base = _hook_base(scope, hook_id, org)
        path = f"{base}/deliveries/{_check_digits(delivery_id, 'delivery id')}/attempts"
        try:
            response = await self._http.post(path)
        except httpx.TransportError:
            raise GitHubUnavailable() from None
        _raise_for(response)

    async def get_user(self, login: str) -> dict[str, Any] | None:
        """`GET /users/{login}`: the account (its numeric `id` is what an invite needs), or None
        when GitHub has no such user (404)."""
        response = await self._send(f"/users/{_check_login(login)}")
        if response.status_code == 404:
            return None
        _raise_for(response)
        try:
            data = response.json()
        except ValueError:
            raise GitHubUnavailable(status=response.status_code) from None
        if not isinstance(data, dict):
            raise GitHubUnavailable(status=response.status_code)
        return data

    async def is_member(self, org: str, login: str) -> bool:
        """`GET /orgs/{org}/members/{login}`: True on 204; False on 404, and on 302 (GitHub's
        answer when the token's owner cannot see the org's members), so the invite is tried."""
        path = f"/orgs/{_check_login(org, 'organization')}/members/{_check_login(login)}"
        response = await self._send(path)
        if response.status_code == 204:
            return True
        if response.status_code in (302, 404):
            return False
        _raise_for(response)
        return False

    async def is_member_strict(self, org: str, login: str) -> bool:
        """`GET /orgs/{org}/members/{login}` for the registration gate (D-28): True only on 204,
        False only on 404. A 302 (the token's owner cannot see the org's members) raises
        `GitHubUnavailable(status=302)`, because for a gate "cannot tell" must never read as
        "not a member" or as "a member". Every other status raises through `_raise_for`, and an
        unexpected 2xx raises `GitHubUnavailable` too. `is_member` keeps its lenient 302 for the
        org invite."""
        path = f"/orgs/{_check_login(org, 'organization')}/members/{_check_login(login)}"
        response = await self._send(path)
        status = response.status_code
        if status == 204:
            return True
        if status == 404:
            return False
        if status == 302:
            raise GitHubUnavailable(status=302)
        _raise_for(response)
        raise GitHubUnavailable(status=status)

    async def invite(self, org: str, invitee_id: int) -> None:
        """`POST /orgs/{org}/invitations {"invitee_id", "role": "direct_member"}` (201). The
        second GitHub write the phase allows (04-16): only when a lead ticked "Send org invite",
        once, never retried. Errors through `_raise_for` (422 → `GitHubUnprocessable`)."""
        path = f"/orgs/{_check_login(org, 'organization')}/invitations"
        if type(invitee_id) is not int or invitee_id < 1:
            raise InvalidRepoError("Not a GitHub user id.")
        try:
            response = await self._http.post(
                path, json={"invitee_id": invitee_id, "role": "direct_member"}
            )
        except httpx.TransportError:
            raise GitHubUnavailable() from None
        _raise_for(response)

    async def latest_commit_for_path(
        self, repo: str, path: str, *, ref: str | None = None
    ) -> CommitRef | None:
        """`GET /repos/{repo}/commits?path=<path>&per_page=1[&sha=<ref>]`: the newest commit
        that touched `path` on `ref` (the default branch when None), or None when no commit
        did. A 404 (no such repository or branch) raises `GitHubNotFound`; an answer without a
        valid sha and date is `GitHubUnavailable`."""
        target = f"/repos/{_check_repo(repo)}/commits"
        _quote_path(path)  # the same rule as the contents call; the query carries it as is
        params: dict[str, Any] = {"path": path, "per_page": 1}
        if ref:
            _quote_ref(ref)
            params["sha"] = ref
        data = await self._get_json(target, params=params)
        if not isinstance(data, list):
            raise GitHubUnavailable(status=200)
        if not data:
            return None
        first = data[0]
        sha = first.get("sha") if isinstance(first, dict) else None
        if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
            raise GitHubUnavailable(status=200)
        commit = first.get("commit")
        commit = commit if isinstance(commit, dict) else {}
        when = None
        for who in ("committer", "author"):
            person = commit.get(who)
            when = _parse_time(person.get("date")) if isinstance(person, dict) else None
            if when is not None:
                break
        if when is None:
            raise GitHubUnavailable(status=200)
        return CommitRef(sha=sha.lower(), committed_at=when)

    async def get_file(self, repo: str, path: str, ref: str, *, max_bytes: int) -> FileContent:
        """`GET /repos/{repo}/contents/{path}?ref=<sha>`: one file as UTF-8 text, or (Prisma's
        multi-file schema) a folder's `.prisma` files joined in name order. A file must be a
        `file` with `base64` encoding and an int `size`; `size` over `max_bytes` (or a `content`
        string longer than twice that) is refused before decoding (`schema_too_large`); bad
        base64 or bytes that are not UTF-8 are `schema_not_text`. A folder is read file by file
        (each `GET` at the same commit, at most `SCHEMA_FOLDER_MAX_FILES`), with `max_bytes` as
        the budget of all the files together; a folder with no `.prisma` file, or any other type,
        is `schema_not_text`. A 404 raises `GitHubNotFound`."""
        target = f"/repos/{_check_repo(repo)}/contents/{_quote_path(path)}"
        data = await self._get_json(target, params={"ref": _check_sha(ref)})
        if isinstance(data, list):  # a directory listing: Prisma's multi-file schema
            return await self._get_schema_folder(repo, path, ref, data, max_bytes=max_bytes)
        return _decode_file(data, max_bytes=max_bytes)

    async def _get_schema_folder(
        self, repo: str, path: str, ref: str, listing: list[Any], *, max_bytes: int
    ) -> FileContent:
        prefix = path.rstrip("/") + "/"
        names: list[str] = []
        for entry in listing:
            if not isinstance(entry, dict) or entry.get("type") != "file":
                continue
            name, entry_path = entry.get("name"), entry.get("path")
            if not isinstance(name, str) or not name.endswith(".prisma"):
                continue
            # Only the folder's own files, named as listed; never a path the answer could steer.
            if entry_path != prefix + name or "/" in name:
                continue
            names.append(name)
        names.sort()
        if not names:
            raise FileRefused("schema_not_text")
        if len(names) > SCHEMA_FOLDER_MAX_FILES:
            raise FileRefused("schema_too_large")
        parts: list[str] = []
        total = 0
        for name in names:
            target = f"/repos/{_check_repo(repo)}/contents/{_quote_path(prefix + name)}"
            data = await self._get_json(target, params={"ref": _check_sha(ref)})
            if isinstance(data, list):
                raise FileRefused("schema_not_text")
            file = _decode_file(data, max_bytes=max_bytes - total)
            total += file.size
            parts.append(file.text)
        return FileContent(sha=None, size=total, text="\n\n".join(parts), folder=True)


def _decode_file(data: Any, *, max_bytes: int) -> FileContent:
    """One contents-API file answer decoded to UTF-8 text under `max_bytes` (see `get_file`)."""
    if not isinstance(data, dict):
        raise GitHubUnavailable(status=200)
    if data.get("type") != "file":
        raise FileRefused("schema_not_text")
    size = data.get("size")
    if type(size) is not int or size < 0:
        raise GitHubUnavailable(status=200)
    if size > max_bytes:
        raise FileRefused("schema_too_large")
    if data.get("encoding") != "base64":
        raise FileRefused("schema_not_text")
    content = data.get("content")
    if not isinstance(content, str):
        raise GitHubUnavailable(status=200)
    if len(content) > 2 * max_bytes:
        raise FileRefused("schema_too_large")
    try:
        raw = base64.b64decode("".join(content.split()), validate=True)
    except (binascii.Error, ValueError):
        raise FileRefused("schema_not_text") from None
    if len(raw) > max_bytes:
        raise FileRefused("schema_too_large")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise FileRefused("schema_not_text") from None
    blob = data.get("sha")
    return FileContent(
        sha=blob if isinstance(blob, str) and _SHA_RE.fullmatch(blob) else None,
        size=size,
        text=text,
    )
