"""The pure `@username` parser (D-20, RESEARCH Pitfall 10, A10): where a mention starts, how long
it may be, and that code never mentions anyone."""

from __future__ import annotations

import pytest

from src.services.mentions import MENTION_RE, mention_tokens, strip_code


@pytest.mark.parametrize(
    ("body", "tokens"),
    [
        ("@ivan please look", ["ivan"]),
        ("thanks @ivan", ["ivan"]),
        ("(cc @ivan)", ["ivan"]),
        ("first line\n@ivan second", ["ivan"]),
        ("тест@ivan", []),  # glued to a Cyrillic letter
        ("write to ivan@example.com", []),
        ("@@ivan", []),
        ("@a", []),
        ("@" + "x" * 33, []),  # one past the 32-character limit
        ("@" + "x" * 32, ["x" * 32]),
        ("done, @ivan.", ["ivan."]),  # the resolver retries `ivan`
        ("@Ivan and @ivan", ["Ivan"]),
        ("@ivan @bob @ivan", ["ivan", "bob"]),
        ("@ivan.petrov ok", ["ivan.petrov"]),
    ],
)
def test_mention_tokens(body: str, tokens: list[str]) -> None:
    assert mention_tokens(body) == tokens


def test_regex_mirrors_the_username_rule() -> None:
    assert MENTION_RE.search("@ab")
    assert not MENTION_RE.search("@a")
    assert not MENTION_RE.search("a@ab")


@pytest.mark.parametrize(
    ("body", "tokens"),
    [
        ("see `@ivan` here", []),
        ("see ``a ` @ivan`` here", []),
        ("```\n@ivan\n```", []),
        ("```python\nprint('@ivan')\n```\nthen @bob", ["bob"]),
        ("~~~\n@ivan\n~~~\n@bob", ["bob"]),
        ("````\n```\n@ivan\n````\n@bob", ["bob"]),  # a shorter fence does not close
        ("@bob first\n```\n@ivan never closed", ["bob"]),  # unclosed: strip to the end
        ("    @ivan in indented code", ["ivan"]),  # A10: indented code is not stripped
        ("a lone ` backtick @ivan", ["ivan"]),
    ],
)
def test_code_never_mentions(body: str, tokens: list[str]) -> None:
    assert mention_tokens(body) == tokens


def test_strip_code_keeps_the_prose() -> None:
    out = strip_code("hi @bob\n```\n@ivan\n```\nbye `@carol` @dave")
    assert "@bob" in out and "@dave" in out
    assert "@ivan" not in out and "@carol" not in out
