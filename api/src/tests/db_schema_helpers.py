"""A fake GitHub for the database schema page (Phase 11, 11-04). No test reaches the network.

`FakeGitHub` is an `httpx.MockTransport` handler that serves the two reads the refresh makes for
one repository (`/repos/{repo}/commits` and `/repos/{repo}/contents/{path}`), records every
request with its headers, and can be told to answer a status, a JSON body or a transport error
per route. `enable(monkeypatch, fake)` turns the page on (`DB_SCHEMA_REPO`) and points the
worker's `jobs.public_client` seam at the fake.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from src.core.config import settings
from src.integrations.github_client import GitHubClient
from src.worker import jobs

REPO = "ulbi-project-group-12/planktonic"
PATH = "apps/api/prisma/schema.prisma"
SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
SHA2 = "fedcba9876543210fedcba9876543210fedcba98"
BLOB = "0f0e0d0c0b0a09080706050403020100ffeeddcc"
COMMITTED_AT = datetime(2026, 11, 10, 18, 30, tzinfo=UTC)
# Wednesday 2026-11-11 10:00 Moscow time.
NOW = datetime(2026, 11, 11, 7, 0, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "prisma"
SAMPLE = (FIXTURES / "planktonic_sample.prisma").read_text(encoding="utf-8")


def encode_file(text: str | bytes) -> str:
    """Base64 the way the contents API sends it: wrapped at 60 characters per line."""
    raw = text.encode("utf-8") if isinstance(text, str) else text
    flat = base64.b64encode(raw).decode("ascii")
    return "\n".join(flat[i : i + 60] for i in range(0, len(flat), 60)) + "\n"


def contents_body(text: str | bytes, *, blob: str = BLOB) -> dict[str, Any]:
    raw = text.encode("utf-8") if isinstance(text, str) else text
    return {
        "type": "file",
        "encoding": "base64",
        "size": len(raw),
        "name": "schema.prisma",
        "path": PATH,
        "sha": blob,
        "content": encode_file(raw),
    }


Answer = httpx.Response | Exception | Callable[[httpx.Request], httpx.Response]


class FakeGitHub:
    """Serves one repository's commits and contents. `requests` holds every request seen."""

    def __init__(self, *, repo: str = REPO, path: str = PATH, text: str | bytes = SAMPLE) -> None:
        self.repo = repo
        self.path = path
        self.text = text
        self.sha = SHA
        self.committed_at = COMMITTED_AT
        self.blob = BLOB
        self.requests: list[httpx.Request] = []
        self.overrides: dict[str, Answer] = {}
        self.on_request: Callable[[httpx.Request], None] | None = None

    # ── configuration ───────────────────────────────────────────────────────

    def commit(self, sha: str, committed_at: datetime = COMMITTED_AT) -> None:
        self.sha, self.committed_at = sha, committed_at

    def answer(
        self,
        route: str,
        *,
        status: int = 200,
        json: Any = None,
        headers: dict[str, str] | None = None,
        error: Exception | None = None,
    ) -> None:
        """Make `route` (`commits` or `contents`) answer `status` with `json`, or raise `error`."""
        self.overrides[route] = (
            error if error is not None else httpx.Response(status, json=json, headers=headers)
        )

    def reset(self) -> None:
        self.overrides.clear()
        self.requests.clear()

    # ── what the tests read ─────────────────────────────────────────────────

    def routes(self) -> list[str]:
        return [self._route(r) for r in self.requests]

    def _route(self, request: httpx.Request) -> str:
        base = f"/repos/{self.repo}"
        raw_path = request.url.raw_path.split(b"?", 1)[0].decode("ascii")
        if raw_path == f"{base}/commits":
            return "commits"
        quoted = "/".join(quote(seg, safe="") for seg in self.path.split("/"))
        if raw_path == f"{base}/contents/{quoted}":
            return "contents"
        return "other"

    # ── the transport handler ───────────────────────────────────────────────

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.on_request is not None:
            self.on_request(request)
        route = self._route(request)
        override = self.overrides.get(route)
        if isinstance(override, Exception):
            raise override
        if isinstance(override, httpx.Response):
            return httpx.Response(
                override.status_code, content=override.content, headers=override.headers
            )
        if override is not None:
            return override(request)
        if route == "commits":
            date = self.committed_at.strftime("%Y-%m-%dT%H:%M:%SZ")
            return httpx.Response(
                200,
                json=[
                    {
                        "sha": self.sha,
                        "commit": {
                            "message": "schema change",
                            "committer": {"name": "dev", "date": date},
                            "author": {"name": "dev", "date": date},
                        },
                    }
                ],
            )
        if route == "contents":
            return httpx.Response(200, json=contents_body(self.text, blob=self.blob))
        return httpx.Response(404, json={"message": "Not Found"})


def fake_client(fake: FakeGitHub, token: str | None = None) -> GitHubClient:
    return GitHubClient(token, transport=httpx.MockTransport(fake))


def enable(monkeypatch, fake: FakeGitHub) -> None:
    """Turn the schema page on for this test and serve GitHub from `fake` (anonymous unless the
    test sets `GITHUB_TOKEN`)."""
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", fake.repo)
    monkeypatch.setattr(settings, "DB_SCHEMA_PATH", fake.path)
    monkeypatch.setattr(settings, "DB_SCHEMA_BRANCH", "")
    monkeypatch.setattr(
        jobs,
        "public_client",
        lambda: GitHubClient.public(settings, transport=httpx.MockTransport(fake)),
    )
