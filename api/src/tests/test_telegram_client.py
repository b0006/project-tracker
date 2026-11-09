"""The Bot API client's classification (Phase 6, D-12, D-13, A7): every answer and every
transport failure maps to one outcome with a short, secret-free error code.

The client runs on `httpx.MockTransport` only (no test reaches the network). The error string is
always `http_<status>` or a short transport code, never Telegram's `description`, which can
quote the request.
"""

from __future__ import annotations

import httpx
import pytest

from src.integrations.telegram_client import DEFAULT_RETRY_AFTER, TelegramClient, classify

from .telegram_helpers import FAKE_TOKEN, err, ok

DESCRIPTION = "Forbidden: bot was blocked by the user (secret-ish words)"


def _response(code: int, **parameters) -> httpx.Response:
    return err(code, DESCRIPTION, **parameters)


def test_ok_carries_the_result():
    result = classify(ok({"message_id": 7}))
    assert (result.outcome, result.error, result.result) == ("ok", "", {"message_id": 7})


@pytest.mark.parametrize("code", [401, 404])
def test_a_rejected_token_is_a_hold(code: int):
    result = classify(_response(code))
    assert (result.outcome, result.error) == ("hold", f"http_{code}")


def test_403_is_forbidden():
    assert classify(_response(403)).outcome == "forbidden"
    assert classify(_response(403)).error == "http_403"


def test_409_is_a_conflict():
    assert classify(_response(409)).outcome == "conflict"


def test_429_is_throttled_with_retry_after():
    result = classify(_response(429, retry_after=7))
    assert (result.outcome, result.error, result.retry_after) == ("throttled", "http_429", 7)


@pytest.mark.parametrize("value", [None, "7", 7.5, 0, -3, True])
def test_429_without_a_usable_retry_after_waits_the_default(value):
    params = {} if value is None else {"retry_after": value}
    result = classify(_response(429, **params))
    assert result.outcome == "throttled"
    assert result.retry_after == DEFAULT_RETRY_AFTER == 5


def test_400_with_migrate_to_chat_id_is_migrated():
    result = classify(_response(400, migrate_to_chat_id=-1001234567890))
    assert (result.outcome, result.migrate_to) == ("migrated", -1001234567890)


@pytest.mark.parametrize("code", [400, 413])
def test_any_other_4xx_is_permanent(code: int):
    result = classify(_response(code))
    assert (result.outcome, result.error) == ("permanent", f"http_{code}")


@pytest.mark.parametrize("code", [500, 502, 503])
def test_5xx_is_retry(code: int):
    assert classify(_response(code)).outcome == "retry"


def test_a_non_json_502_is_retry():
    result = classify(httpx.Response(502, text="<html>Bad Gateway</html>"))
    assert (result.outcome, result.error) == ("retry", "http_502")


def test_error_codes_never_carry_the_description():
    for code in (400, 401, 403, 404, 409, 429, 500):
        result = classify(_response(code))
        assert result.error == f"http_{code}"
        assert "blocked" not in result.error and DESCRIPTION not in repr(result)


# ── over the client (MockTransport) ──────────────────────────────────────────


def _client(handler) -> TelegramClient:
    return TelegramClient(
        FAKE_TOKEN, transport=httpx.MockTransport(handler), api_base="https://api.telegram.org"
    )


async def test_the_request_path_carries_the_token_and_the_method():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok({"message_id": 1})

    client = _client(handler)
    try:
        result = await client.call("sendMessage", {"chat_id": 1, "text": "hi"})
    finally:
        await client.aclose()
    assert result.outcome == "ok"
    (request,) = seen
    assert request.method == "POST"
    assert request.url.path.endswith("/bot" + FAKE_TOKEN + "/sendMessage")
    assert FAKE_TOKEN not in repr(client)


async def test_a_302_is_never_followed():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(302, headers={"Location": "https://elsewhere.example/steal"})

    client = _client(handler)
    try:
        result = await client.call("sendMessage", {"chat_id": 1, "text": "hi"})
    finally:
        await client.aclose()
    assert (result.outcome, result.error) == ("retry", "http_302")
    assert len(seen) == 1


@pytest.mark.parametrize(
    ("exc", "outcome", "error"),
    [
        (httpx.ConnectError, "retry", "connect"),
        (httpx.ConnectTimeout, "retry", "connect"),
        (httpx.PoolTimeout, "retry", "connect"),
        (httpx.ReadTimeout, "ambiguous", "read"),
        (httpx.WriteTimeout, "ambiguous", "read"),
        (httpx.RemoteProtocolError, "ambiguous", "read"),
        (httpx.ReadError, "ambiguous", "read"),
        (httpx.ProxyError, "retry", "transport"),
    ],
)
async def test_transport_errors_split_into_safe_retry_and_ambiguous(exc, outcome, error):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc(f"boom {request.url}", request=request)

    client = _client(handler)
    try:
        result = await client.call("sendMessage", {"chat_id": 1, "text": "hi"})
    finally:
        await client.aclose()
    assert (result.outcome, result.error) == (outcome, error)
    assert FAKE_TOKEN not in repr(result)


async def test_an_answer_that_cannot_be_decoded_is_ambiguous_not_a_raise():
    """core WR-02: a 200 labelled gzip whose body is not gzip raises `httpx.DecodingError` inside
    httpx. The request went out, so the message may be in the chat: `ambiguous`, never a raise."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"content-encoding": "gzip"}, content=b"this is not gzip at all"
        )

    client = _client(handler)
    try:
        result = await client.call("sendMessage", {"chat_id": 1, "text": "hi"})
    finally:
        await client.aclose()
    assert (result.outcome, result.error) == ("ambiguous", "decode")
    assert FAKE_TOKEN not in repr(result)


async def test_an_unknown_exception_in_the_transport_is_ambiguous_not_a_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        raise RuntimeError(f"something odd at {request.url}")

    client = _client(handler)
    try:
        result = await client.call("sendMessage", {"chat_id": 1, "text": "hi"})
    finally:
        await client.aclose()
    assert (result.outcome, result.error) == ("ambiguous", "client")
    assert FAKE_TOKEN not in repr(result)


def test_a_400_chat_not_found_is_forbidden_and_the_description_never_travels():
    result = classify(err(400, "Bad Request: chat not found"))
    assert (result.outcome, result.error) == ("forbidden", "chat_not_found")
    other = classify(err(400, "Bad Request: can't parse entities"))
    assert (other.outcome, other.error) == ("permanent", "http_400")
