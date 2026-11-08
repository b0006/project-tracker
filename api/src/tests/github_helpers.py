"""Signed GitHub webhook fixtures for tests (GH-01).

Fixtures in `tests/fixtures/github/` are real sandbox deliveries in the shape
`{event, action, guid, delivered_at, payload}`, without signature headers. `signed` turns one into
the exact bytes GitHub sends (compact JSON, non-ASCII kept: RESEARCH §HMAC scheme, 15/15 real
deliveries matched only this form) plus the four headers, signed with a throwaway secret. Tests
post them with `content=raw`, never `json=` (which would re-serialize and break the signature).
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
from pathlib import Path
from typing import Any

import pytest

from src.core.config import settings

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "github"
URL = "/api/v1/github/webhook"

# Throwaway, test-only (32+ characters like a production secret must be).
TEST_SECRET = "test-webhook-secret-not-real-0123456789abcdef"

_KEY_RE = re.compile(r"\b(UL)-(\d+)\b", re.IGNORECASE)


def _rewrite(value: Any, keys: dict[int, int]) -> Any:
    if isinstance(value, str):
        return _KEY_RE.sub(
            lambda m: f"{m[1]}-{keys[int(m[2])]}" if int(m[2]) in keys else m[0], value
        )
    if isinstance(value, list):
        return [_rewrite(v, keys) for v in value]
    if isinstance(value, dict):
        return {k: _rewrite(v, keys) for k, v in value.items()}
    return value


def load_fixture(name: str, keys: dict[int, int] | None = None) -> dict:
    """One fixture by name (without `.json`). `keys` maps a fixture's `UL-<n>` numbers to the
    test's real ticket ids; every string is rewritten word-bounded, the prefix's case kept
    (`ul-1` stays lower case)."""
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return _rewrite(data, keys) if keys else data


def with_owner(fixture: dict, owner: str) -> dict:
    """A copy whose repository belongs to `owner` (for the org filter)."""
    out = copy.deepcopy(fixture)
    repo = out["payload"]["repository"]
    name = repo["full_name"].split("/", 1)[1]
    repo["full_name"] = f"{owner}/{name}"
    repo["owner"]["login"] = owner
    return out


def sign(raw: bytes, secret: str = TEST_SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def signed(
    fixture: dict, secret: str = TEST_SECRET, *, guid: str | None = None
) -> tuple[bytes, dict[str, str]]:
    """(raw body, headers) exactly as GitHub would send this delivery."""
    raw = json.dumps(fixture["payload"], separators=(",", ":"), ensure_ascii=False).encode()
    headers = {
        "X-GitHub-Event": fixture["event"],
        "X-GitHub-Delivery": guid or fixture["guid"],
        "X-Hub-Signature-256": sign(raw, secret),
        "Content-Type": "application/json",
    }
    return raw, headers


@pytest.fixture
def webhook_secret(monkeypatch) -> str:
    """Configure the receiver with TEST_SECRET for one test (the suite default is empty)."""
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", TEST_SECRET)
    return TEST_SECRET
