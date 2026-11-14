"""The bot's query command parser (Phase 10, BOTQ-01; D-01, D-10, D-11): all 15 commands with and
without `@bot`, another bot's commands and every malformed form ignored, ticket refs only through
`parse_ticket_ref`, and the command list the help text and the menu read.

`bot_commands` is pure, so these tests need no database and no Bot API.
"""

from __future__ import annotations

import re

import pytest

from src.core.bot_commands import (
    COMMANDS,
    MAX_ARGS,
    MAX_REFS,
    QUERY_COMMANDS,
    RAW_MAX,
    Command,
    Refs,
    parse,
    parse_refs,
)
from src.integrations.telegram_cards import help_text

BOT = "ulbi_test_bot"
ORDER = (
    "t",
    "who",
    "me",
    "week",
    "free",
    "stuck",
    "blocked",
    "review",
    "daily",
    "meetings",
    "phase",
    "roadmap",
    "tz",
    "find",
    "help",
)


def test_a_plain_command():
    assert parse("/t UL-1", bot_username=BOT) == Command("t", ("UL-1",), "UL-1")


def test_the_target_and_the_name_ignore_case_and_commas_split():
    cmd = parse("/T@ULBI_TEST_BOT ul-1,ul-2", bot_username=BOT)
    assert cmd is not None
    assert cmd.name == "t"
    assert cmd.args == ("ul-1", "ul-2")


def test_spaces_and_commas_mix():
    cmd = parse("  /t  UL-1 , UL-2\nUL-3  ", bot_username=BOT)
    assert cmd == Command("t", ("UL-1", "UL-2", "UL-3"), "UL-1 , UL-2\nUL-3")


def test_another_bots_command_is_none():
    assert parse("/t@other_bot UL-1", bot_username=BOT) is None


def test_any_target_while_the_bot_name_is_unknown_is_none():
    assert parse("/t@x UL-1", bot_username=None) is None
    assert parse("/t UL-1", bot_username=None) == Command("t", ("UL-1",), "UL-1")


def test_a_command_without_arguments():
    assert parse("/who", bot_username=BOT) == Command("who", (), "")


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "",
        "   ",
        "see /t UL-1",  # not at the start
        "/start TOKEN",
        "/bindchat TOKEN",
        "/stop",
        "/unknown",
        "/tUL-1",
        "\N{FULLWIDTH SOLIDUS}t UL-1",
        "/t\N{NO-BREAK SPACE}UL-1",  # only ASCII whitespace ends a command name
        "/\N{CYRILLIC SMALL LETTER TE} UL-1",
        "/t@ulbi_test_bot@x UL-1",
        "//t UL-1",
    ],
)
def test_not_a_query(text: str):
    assert parse(text, bot_username=BOT) is None


def test_a_unicode_digit_parses_as_a_command_with_a_malformed_ref():
    cmd = parse("/t \N{ARABIC-INDIC DIGIT ONE}", bot_username=BOT)
    assert cmd is not None and cmd.name == "t"
    assert parse_refs(cmd.args).malformed is True


@pytest.mark.parametrize("name", sorted(QUERY_COMMANDS))
@pytest.mark.parametrize("suffix", ["", "@ulbi_test_bot", "@Ulbi_Test_Bot"])
def test_every_query_command_parses(name: str, suffix: str):
    cmd = parse(f"/{name}{suffix}", bot_username=BOT)
    assert cmd == Command(name, (), "")


def test_the_command_list():
    assert tuple(spec.name for spec in COMMANDS) == ORDER
    assert frozenset(ORDER) == QUERY_COMMANDS
    assert len(QUERY_COMMANDS) == 15
    for spec in COMMANDS:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", spec.name), spec.name
        assert 3 <= len(spec.description) <= 256, spec.name
        assert spec.description.isascii(), spec.name


def test_raw_is_cut_and_args_are_capped():
    cmd = parse("/find " + "x" * 500, bot_username=BOT)
    assert cmd is not None and len(cmd.raw) == RAW_MAX == 200
    many = parse("/t " + " ".join(str(n) for n in range(1, 30)), bot_username=BOT)
    assert many is not None and len(many.args) == MAX_ARGS == 10
    assert many.args[0] == "1" and many.args[-1] == "10"


def test_args_come_from_the_cut_remainder():
    """Review IN-07: no argument is longer than `raw`; a 4000-character one never reaches
    `parse_ticket_ref` or the queue."""
    cmd = parse("/t " + "9" * 4000, bot_username=BOT)
    assert cmd is not None and cmd.args == ("9" * RAW_MAX,)
    late = parse("/t " + "x" * (RAW_MAX + 5) + " UL-1", bot_username=BOT)
    assert late is not None and late.args == ("x" * RAW_MAX,)


def test_one_whitespace_rule_for_the_command_and_its_arguments():
    """Review IN-07: both regexes use ASCII whitespace, so a Unicode space neither starts the
    arguments nor splits them."""
    em = "\N{EM SPACE}"
    assert parse(f"/t{em}UL-1", bot_username=BOT) is None
    cmd = parse(f"/t UL-1{em}UL-2", bot_username=BOT)
    assert cmd is not None and cmd.args == (f"UL-1{em}UL-2",)
    assert parse_refs(cmd.args).malformed is True
    nbsp = parse("/t UL-1\N{NO-BREAK SPACE}UL-2, UL-3", bot_username=BOT)
    assert nbsp is not None and nbsp.args == ("UL-1\N{NO-BREAK SPACE}UL-2", "UL-3")


def test_parse_refs_dedupes_and_caps():
    assert parse_refs(("UL-1", "#1", "2", "3", "4")) == Refs(
        ids=(1, 2, 3), malformed=False, more=True
    )
    assert MAX_REFS == 3


def test_parse_refs_takes_every_spelling():
    assert parse_refs(("UL-12", "ul-13", "#14")) == Refs(
        ids=(12, 13, 14), malformed=False, more=False
    )


@pytest.mark.parametrize("ref", ["UL-0", "1234567890", "abc", "UL-", "-1", "UL-1.5", "XX-1"])
def test_parse_refs_marks_malformed(ref: str):
    refs = parse_refs((ref,))
    assert refs.malformed is True
    assert refs.ids == ()


def test_parse_refs_of_nothing():
    assert parse_refs(()) == Refs(ids=(), malformed=False, more=False)


# ── the help text (D-11) ─────────────────────────────────────────────────────


def test_the_team_help_teaches_the_bot_suffix():
    text = help_text("team", BOT)
    lines = text.split("\n")
    shown = [m.group(1) for line in lines if (m := re.match(r"/([a-z]+)@", line))]
    assert tuple(shown) == ORDER
    assert "/t@ulbi_test_bot UL-123" in text
    assert lines[-1] == "If the bot doesn't answer a bare command, add @ulbi_test_bot to it."


def test_the_private_help_ends_with_stop():
    text = help_text("private", BOT)
    assert text.endswith("Send /stop to disconnect.")
    assert "@ulbi_test_bot" not in text
    assert "/t UL-123" in text


def test_the_team_help_without_a_bot_name_shows_bare_commands():
    text = help_text("team", None)
    assert "@" not in text
    assert "/t UL-123" in text
    shown = [m.group(1) for line in text.split("\n") if (m := re.match(r"/([a-z]+)\b", line))]
    assert tuple(shown) == ORDER
