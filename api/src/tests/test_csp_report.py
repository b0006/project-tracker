"""POST /api/v1/csp-report: public, capped, rate-limited, quiet (SEC-04, D-24, Pitfall 10)."""

from __future__ import annotations

import json
import logging

import pytest
from httpx import AsyncClient

from src.api.v1.auth import limiter
from src.main import app

URL = "/api/v1/csp-report"

LEGACY_REPORT = {
    "csp-report": {
        "document-uri": "https://ulbi.soadap.com/tickets/42?token=secret-query#frag",
        "referrer": "",
        "violated-directive": "script-src-elem",
        "effective-directive": "script-src-elem",
        "original-policy": "default-src 'self'; report-uri /api/v1/csp-report",
        "disposition": "report",
        "blocked-uri": "inline",
        "line-number": 1,
        "source-file": "https://ulbi.soadap.com/tickets/42",
        "status-code": 200,
        "script-sample": "alert('SAMPLE-SHOULD-NOT-BE-LOGGED')",
    }
}

REPORTING_API = [
    {
        "type": "csp-violation",
        "age": 10,
        "url": "https://ulbi.soadap.com/board",
        "user_agent": "Mozilla/5.0",
        "body": {
            "documentURL": "https://ulbi.soadap.com/board?x=1",
            "effectiveDirective": "img-src",
            "blockedURL": "https://evil.example/pixel.gif",
            "disposition": "report",
            "sample": "SAMPLE-SHOULD-NOT-BE-LOGGED",
            "statusCode": 200,
        },
    }
]


@pytest.fixture(autouse=True)
def _fresh_limits():
    # slowapi keeps its counters in process memory across tests; start and end clean so this
    # file neither inherits nor leaks spent quota (the login limit shares the storage).
    limiter.reset()
    yield
    limiter.reset()


async def _post(client: AsyncClient, body: bytes, ctype: str):
    return await client.post(URL, content=body, headers={"Content-Type": ctype})


async def test_legacy_report_uri_body_is_accepted(client: AsyncClient):
    r = await _post(client, json.dumps(LEGACY_REPORT).encode(), "application/csp-report")
    assert r.status_code == 204
    assert r.content == b""


async def test_reporting_api_body_is_accepted(client: AsyncClient):
    r = await _post(client, json.dumps(REPORTING_API).encode(), "application/reports+json")
    assert r.status_code == 204


async def test_plain_json_is_accepted(client: AsyncClient):
    r = await _post(client, json.dumps(LEGACY_REPORT).encode(), "application/json; charset=utf-8")
    assert r.status_code == 204


async def test_oversized_body_is_rejected(client: AsyncClient):
    r = await _post(client, b"x" * 9000, "application/csp-report")
    assert r.status_code == 413


async def test_oversized_stream_without_length_is_rejected(client: AsyncClient):
    async def chunks():
        for _ in range(10):
            yield b"y" * 1000

    r = await client.post(URL, content=chunks(), headers={"Content-Type": "application/csp-report"})
    assert "content-length" not in r.request.headers
    assert r.status_code == 413


async def test_other_content_types_are_rejected(client: AsyncClient):
    r = await _post(client, b"{}", "text/plain")
    assert r.status_code == 415


async def test_malformed_json_is_logged_and_accepted(client: AsyncClient, caplog):
    caplog.set_level(logging.WARNING, logger="tracker.csp")
    r = await _post(client, b"{not json", "application/csp-report")
    assert r.status_code == 204
    assert [rec.getMessage() for rec in caplog.records if rec.name == "tracker.csp"] == [
        "csp report: malformed"
    ]


async def test_rate_limited_after_60_per_minute(client: AsyncClient):
    body = json.dumps(LEGACY_REPORT).encode()
    for i in range(60):
        r = await _post(client, body, "application/csp-report")
        assert r.status_code == 204, f"request {i + 1}: {r.status_code}"
    r = await _post(client, body, "application/csp-report")
    assert r.status_code == 429


async def test_logs_only_truncated_fields(client: AsyncClient, caplog):
    caplog.set_level(logging.WARNING, logger="tracker.csp")
    long_blocked = "https://evil.example/" + "a" * 500
    report = {"csp-report": {**LEGACY_REPORT["csp-report"], "blocked-uri": long_blocked}}
    await _post(client, json.dumps(report).encode(), "application/csp-report")
    await _post(client, json.dumps(REPORTING_API).encode(), "application/reports+json")

    messages = [rec.getMessage() for rec in caplog.records if rec.name == "tracker.csp"]
    assert messages == [
        f"csp violation directive=script-src-elem blocked={long_blocked[:200]} "
        "document=/tickets/42",
        "csp violation directive=img-src blocked=https://evil.example/pixel.gif document=/board",
    ]
    joined = "\n".join(messages)
    assert "SAMPLE-SHOULD-NOT-BE-LOGGED" not in joined
    assert "secret-query" not in joined
    assert "original-policy" not in joined and "default-src" not in joined


async def test_control_characters_cannot_forge_log_lines(client: AsyncClient, caplog):
    caplog.set_level(logging.WARNING, logger="tracker.csp")
    report = {"csp-report": {"effective-directive": "img-src\nFAKE line", "blocked-uri": "x"}}
    await _post(client, json.dumps(report).encode(), "application/csp-report")
    (msg,) = [rec.getMessage() for rec in caplog.records if rec.name == "tracker.csp"]
    assert "\n" not in msg
    assert msg == "csp violation directive=img-src?FAKE line blocked=x document=-"


def test_absent_from_openapi():
    assert URL not in app.openapi()["paths"]
    assert not any("csp" in p for p in app.openapi()["paths"])
