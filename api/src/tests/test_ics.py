"""The ICS renderer (Phase 7, CAL-06; D-27, D-28, A11; RFC 5545 §3.1, §3.3.11, §3.6.1).

No ICS library (supply-chain rule): a strict hand parser below unfolds the output, splits each
content line into name, parameters and value, checks BEGIN/END nesting, CRLF endings, the
75-octet limit and the required properties, and unescapes TEXT values back to the originals.
`fixtures/calendar_golden.ics` is the renderer's output for `golden_events()`, compared byte for
byte (written in binary, so the CRLF endings are what git stores).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from src.core.ics import (
    CAL_NAME,
    DESCRIPTION_MAX,
    PRODID,
    UID_DOMAIN,
    IcsEvent,
    escape_text,
    event_uid,
    fold,
    format_utc,
    plain_text,
    render_calendar,
)

GOLDEN = Path(__file__).parent / "fixtures" / "calendar_golden.ics"
ELLIPSIS = "\u2026"


# --- The strict parser ---------------------------------------------------------------------------


@dataclass
class Component:
    name: str
    props: list[tuple[str, str, str]] = field(default_factory=list)
    children: list[Component] = field(default_factory=list)

    def values(self, name: str) -> list[str]:
        return [value for prop, _, value in self.props if prop == name]

    def one(self, name: str) -> str:
        found = self.values(name)
        assert len(found) == 1, f"{self.name} needs exactly one {name}, has {len(found)}"
        return found[0]


_NAME_RE = re.compile(r"[A-Z0-9-]+")
_UTC_RE = re.compile(r"[0-9]{8}T[0-9]{6}Z")
REQUIRED = {
    "VCALENDAR": ("VERSION", "PRODID"),
    "VEVENT": ("UID", "DTSTAMP", "DTSTART", "DTEND", "SEQUENCE", "SUMMARY", "STATUS"),
}


def parse_ics(data: bytes) -> Component:
    assert data.endswith(b"\r\n"), "the last line ends with CRLF"
    for physical in data[:-2].split(b"\r\n"):
        assert b"\r" not in physical and b"\n" not in physical, "bare CR or LF"
        assert len(physical) <= 75, f"{len(physical)} octets: {physical[:40]!r}"
        physical.decode("utf-8")  # a fold never splits a UTF-8 sequence
    text = data.decode("utf-8").replace("\r\n ", "").replace("\r\n\t", "")
    stack: list[Component] = []
    roots: list[Component] = []
    for line in text.split("\r\n")[:-1]:
        head, sep, value = line.partition(":")
        assert sep, f"no colon: {line!r}"
        name, *params = head.split(";")
        assert _NAME_RE.fullmatch(name), f"bad name: {name!r}"
        if name == "BEGIN":
            component = Component(value)
            (stack[-1].children if stack else roots).append(component)
            stack.append(component)
        elif name == "END":
            assert stack and stack[-1].name == value, f"END:{value} closes nothing"
            stack.pop()
        else:
            assert stack, f"{name} outside a component"
            stack[-1].props.append((name, ";".join(params), value))
    assert not stack, "unclosed component"
    assert [r.name for r in roots] == ["VCALENDAR"]

    def check(component: Component) -> None:
        for prop in REQUIRED.get(component.name, ()):
            component.one(prop)
        if component.name == "VEVENT":
            for prop in ("DTSTAMP", "DTSTART", "DTEND"):
                assert _UTC_RE.fullmatch(component.one(prop))
        for child in component.children:
            check(child)

    check(roots[0])
    return roots[0]


def unescape_text(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\":
            nxt = value[i + 1]
            assert nxt in "\\;,nN", f"bad escape \\{nxt}"
            out.append("\n" if nxt in "nN" else nxt)
            i += 2
            continue
        assert ch not in ";,", f"unescaped {ch!r} in TEXT"
        out.append(ch)
        i += 1
    return "".join(out)


def _unfold(folded: str) -> str:
    return folded.replace("\r\n ", "")


# --- The golden calendar -------------------------------------------------------------------------

SYNC_TITLE = (
    "Еженедельный созвон группы 12: планирование недели, разбор блокеров и демо готовых задач"
)
SYNC_AGENDA = (
    "## Повестка\n"
    "1. **Статус** по задачам; кто что делает, где застрял\n"
    "2. Демо: [доска](https://ulbi.soadap.com/tickets?cycle=current), UL-42\r\n"
    "3. Вопросы, *если* есть\n"
    "\n"
    "Путь: C:\\work\\notes"
)
TRACKER = "https://ulbi.soadap.com/meetings?occ=12:2026-11-12"


def golden_events() -> list[IcsEvent]:
    stamp = datetime(2026, 11, 9, 10, 15, tzinfo=UTC)
    agenda = plain_text(SYNC_AGENDA, DESCRIPTION_MAX)
    return [
        IcsEvent(
            uid=event_uid(12, date(2026, 11, 12)),
            dtstamp=stamp,
            start=datetime(2026, 11, 12, 17, 0, tzinfo=UTC),
            end=datetime(2026, 11, 12, 18, 0, tzinfo=UTC),
            sequence=0,
            summary=SYNC_TITLE,
            description=f"{agenda}\n\n{TRACKER}",
            url="https://meet.example.com/abc-defg-hij",
            status="CONFIRMED",
        ),
        IcsEvent(
            uid=event_uid(12, date(2026, 11, 19)),
            dtstamp=datetime(2026, 11, 10, 8, 30, tzinfo=UTC),
            start=datetime(2026, 11, 20, 17, 0, tzinfo=UTC),
            end=datetime(2026, 11, 20, 18, 0, tzinfo=UTC),
            sequence=2,
            summary=SYNC_TITLE,
            description=f"{agenda}\n\nhttps://ulbi.soadap.com/meetings?occ=12:2026-11-19",
            url="https://meet.example.com/abc-defg-hij",
            status="CONFIRMED",
        ),
        IcsEvent(
            uid=event_uid(7, date(2026, 11, 13)),
            dtstamp=stamp,
            start=datetime(2026, 11, 13, 16, 0, tzinfo=UTC),
            end=datetime(2026, 11, 13, 16, 45, tzinfo=UTC),
            sequence=1,
            summary="Retro",
            description="https://ulbi.soadap.com/meetings?occ=7:2026-11-13",
            url=None,
            status="CANCELLED",
        ),
    ]


def test_golden_file_byte_for_byte() -> None:
    assert render_calendar(golden_events()).encode("utf-8") == GOLDEN.read_bytes()


def test_golden_file_parses_back_to_the_values() -> None:
    calendar = parse_ics(GOLDEN.read_bytes())
    assert calendar.one("VERSION") == "2.0"
    assert calendar.one("PRODID") == "-//ulbi-project-group-12//tracker//EN"
    events = calendar.children
    assert [e.name for e in events] == ["VEVENT"] * 3
    for event, source in zip(events, golden_events(), strict=True):
        assert event.one("UID") == source.uid
        assert event.one("DTSTART") == format_utc(source.start)
        assert event.one("DTEND") == format_utc(source.end)
        assert event.one("SEQUENCE") == str(source.sequence)
        assert unescape_text(event.one("DESCRIPTION")) == source.description
        assert event.one("STATUS") == source.status
    sync, moved, cancelled = events
    assert unescape_text(sync.one("SUMMARY")) == SYNC_TITLE
    assert sync.one("URL") == "https://meet.example.com/abc-defg-hij"
    assert unescape_text(sync.one("LOCATION")) == "https://meet.example.com/abc-defg-hij"
    assert moved.one("SEQUENCE") == "2"
    assert moved.one("DTSTART") == "20261120T170000Z"
    # A11: a client that ignores STATUS still shows the call as cancelled.
    assert unescape_text(cancelled.one("SUMMARY")) == "Cancelled: Retro"
    assert cancelled.values("URL") == [] and cancelled.values("LOCATION") == []


def test_golden_file_keeps_crlf_and_the_octet_limit() -> None:
    data = GOLDEN.read_bytes()
    assert data.endswith(b"END:VCALENDAR\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert max(len(line) for line in data.split(b"\r\n")) <= 75


# --- Calendar shape ------------------------------------------------------------------------------


def _event(**overrides: object) -> IcsEvent:
    values: dict[str, object] = {
        "uid": event_uid(3, date(2026, 11, 12)),
        "dtstamp": datetime(2026, 11, 9, 10, 15, tzinfo=UTC),
        "start": datetime(2026, 11, 12, 17, 0, tzinfo=UTC),
        "end": datetime(2026, 11, 12, 18, 0, tzinfo=UTC),
        "sequence": 0,
        "summary": "Weekly sync",
        "description": "Agenda",
        "url": "https://meet.example.com/abc",
        "status": "CONFIRMED",
    }
    values.update(overrides)
    return IcsEvent(**values)  # type: ignore[arg-type]


def test_header_properties_in_order() -> None:
    lines = render_calendar([]).split("\r\n")
    assert lines == [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ulbi-project-group-12//tracker//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:ulbi group 12",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
        "END:VCALENDAR",
        "",
    ]
    assert PRODID == "-//ulbi-project-group-12//tracker//EN"
    assert CAL_NAME == "ulbi group 12"
    assert UID_DOMAIN == "ulbi.soadap.com"
    assert DESCRIPTION_MAX == 2000


def test_event_lines() -> None:
    text = render_calendar([_event()])
    assert (
        "\r\n".join(
            [
                "BEGIN:VEVENT",
                "UID:meeting-3-2026-11-12@ulbi.soadap.com",
                "DTSTAMP:20261109T101500Z",
                "DTSTART:20261112T170000Z",
                "DTEND:20261112T180000Z",
                "SEQUENCE:0",
                "SUMMARY:Weekly sync",
                "DESCRIPTION:Agenda",
                "URL:https://meet.example.com/abc",
                "LOCATION:https://meet.example.com/abc",
                "STATUS:CONFIRMED",
                "END:VEVENT",
            ]
        )
        in text
    )
    assert text.endswith("END:VEVENT\r\nEND:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")
    parse_ics(text.encode("utf-8"))


def test_no_call_link_means_no_url_and_no_location() -> None:
    text = render_calendar([_event(url=None)])
    assert "URL:" not in text and "LOCATION:" not in text
    parse_ics(text.encode("utf-8"))


@pytest.mark.parametrize(
    "url",
    [
        "https://meet.example.com/a b",
        "https://meet.example.com/a\r\nATTENDEE:mailto:x@example.com",
        "https://meet.example.com/a\nX",
        "https://meet.example.com/a\tb",
        "https://meet.example.com/a\x00",
        "https://meet.example.com/a\x7f",
        "https://meet.example.com/a\u2028b",
        "https://meet.example.com/a\u202eb",
        "",
    ],
)
def test_unsafe_url_is_left_out(url: str) -> None:
    text = render_calendar([_event(url=url)])
    assert "URL:" not in text and "LOCATION:" not in text
    assert "ATTENDEE" not in text.replace("\r\n ", "").split("DESCRIPTION:")[0]
    parse_ics(text.encode("utf-8"))


def test_url_with_text_specials_is_escaped_only_in_location() -> None:
    url = "https://meet.example.com/j?a=1,2;b=3"
    calendar = parse_ics(render_calendar([_event(url=url)]).encode("utf-8"))
    event = calendar.children[0]
    assert event.one("URL") == url
    assert event.one("LOCATION") == "https://meet.example.com/j?a=1\\,2\\;b=3"


def test_cancelled_prefixes_the_summary() -> None:
    event = parse_ics(render_calendar([_event(status="CANCELLED")]).encode("utf-8")).children[0]
    assert event.one("STATUS") == "CANCELLED"
    assert unescape_text(event.one("SUMMARY")) == "Cancelled: Weekly sync"


def test_property_injection_through_text_is_escaped() -> None:
    hostile = "Sync\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nUID:evil;X=1,2"
    calendar = parse_ics(
        render_calendar([_event(summary=hostile, description=hostile)]).encode("utf-8")
    )
    [event] = calendar.children
    assert unescape_text(event.one("SUMMARY")) == hostile.replace("\r\n", "\n")
    assert unescape_text(event.one("DESCRIPTION")) == hostile.replace("\r\n", "\n")


def test_bad_values_are_refused() -> None:
    with pytest.raises(ValueError):
        render_calendar([_event(status="TENTATIVE")])
    with pytest.raises(ValueError):
        render_calendar([_event(sequence=-1)])
    with pytest.raises(ValueError):
        format_utc(datetime(2026, 11, 12, 17, 0))


def test_format_utc_converts_to_z() -> None:
    from zoneinfo import ZoneInfo

    moscow = datetime(2026, 11, 12, 20, 0, tzinfo=ZoneInfo("Europe/Moscow"))
    assert format_utc(moscow) == "20261112T170000Z"
    assert format_utc(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)) == "20260102T030405Z"


def test_event_uid() -> None:
    assert event_uid(12, date(2026, 11, 12)) == "meeting-12-2026-11-12@ulbi.soadap.com"


# --- TEXT escaping and folding -------------------------------------------------------------------


def test_escape_text() -> None:
    assert escape_text("a\\b;c,d\ne\r\nf\rg") == "a\\\\b\\;c\\,d\\ne\\nf\\ng"
    assert escape_text("10:00 https://x.example/a") == "10:00 https://x.example/a"
    # Other control characters have no place in TEXT (RFC 5545 TSAFE-CHAR); a tab stays.
    assert escape_text("a\x00b\x0bc\x7fd\te") == "abcd\te"


@pytest.mark.parametrize(
    "line",
    [
        pytest.param("SUMMARY:" + "x" * 200, id="ascii"),
        pytest.param("SUMMARY:" + "Ж" * 200, id="cyrillic-200"),
        pytest.param("SUMMARY:" + "a" + "Ж" * 120, id="cyrillic-odd-offset"),
        pytest.param("DESCRIPTION:" + "\U0001f680" * 60, id="four-byte"),
        pytest.param("SUMMARY:" + "x" * 67, id="exactly-75"),
        pytest.param("SUMMARY:" + "x" * 68, id="76"),
        pytest.param("SUMMARY:", id="short"),
    ],
)
def test_fold(line: str) -> None:
    folded = fold(line)
    physical = folded.encode("utf-8").split(b"\r\n")
    assert all(len(p) <= 75 for p in physical)
    for p in physical:
        p.decode("utf-8")
    assert all(p.startswith(b" ") for p in physical[1:])
    assert _unfold(folded) == line
    if len(line.encode("utf-8")) <= 75:
        assert folded == line


def test_fold_fills_lines_to_the_limit() -> None:
    physical = fold("SUMMARY:" + "x" * 200).split("\r\n")
    assert [len(p) for p in physical] == [75, 75, 60]  # 75 + 74 + 59 = 208


# --- Plain text from Markdown --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("md", "expected"),
    [
        (
            "# Agenda\n\n**Bold** and *em* and _under_ and ~~gone~~",
            "Agenda\n\nBold and em and under and gone",
        ),
        ("### Heading ###", "Heading"),
        ("## Two words ##  \t", "Two words"),
        ("# C# and F#", "C# and F#"),
        ("# a ## ##", "a ##"),
        ("# #", "#"),
        ("   ###\tTabbed\t#", "Tabbed"),
        ("    # four spaces is code", "# four spaces is code"),
        ("See [the board](https://x.example/b) now", "See the board (https://x.example/b) now"),
        ("![diagram](https://x.example/d.png)", "diagram (https://x.example/d.png)"),
        ("[https://x.example](https://x.example)", "https://x.example"),
        ("<https://x.example/a>", "https://x.example/a"),
        ("Use `make test` first", "Use make test first"),
        ("snake_case_name and 2*3*4", "snake_case_name and 2*3*4"),
        ("> quoted\n> lines", "quoted\nlines"),
        ("```\ncode\n```", "code"),
        ("a\r\nb\rc\n\n\n\nd", "a\nb\nc\n\nd"),
    ],
)
def test_plain_text(md: str, expected: str) -> None:
    assert plain_text(md, DESCRIPTION_MAX) == expected


def test_plain_text_cuts_on_a_word() -> None:
    md = ("слово " * 400).strip()
    out = plain_text(md, DESCRIPTION_MAX)
    assert len(out) <= DESCRIPTION_MAX
    assert out.endswith("слово" + ELLIPSIS)
    assert plain_text("one two three", 9) == "one two" + ELLIPSIS
    assert plain_text("short", 9) == "short"
    assert plain_text("a" * 20, 9) == "a" * 8 + ELLIPSIS


# R1 WR-01: `plain_text` is linear. Each of these 10,000-character agendas made the old patterns
# rescan the rest of the line once per opener (about 0.1 to 0.3 s each, and the feed did it once
# per occurrence).
ADVERSARIAL_AGENDAS = {
    "unclosed links": "[a](" * 2500,
    "unclosed images": "![" * 5000,
    "brackets": "[" * 10000,
    "unclosed strong": "**a " * 2500,
    "unclosed strong underscores": "__a " * 2500,
    "unclosed emphasis": " *a" * 3333,
    "unclosed emphasis underscores": " _a" * 3333,
    "unclosed strike": "~~a " * 2500,
    "unclosed autolinks": "<http:" * 1666,
    "mixed": "**[a](<http:" * 833,
    # R2 WR-01: a heading with a long run of spaces or tabs (0.5 s with the lazy heading pattern).
    "heading spaces": "# a" + " " * 9990 + "b",
    "heading tabs": "# a" + " \t" * 4990 + "b",
    "heading closing hashes": "# a" + " #" * 4990 + "b",
    "many headings": "## a   \n" * 1250,
    "list items": "- " * 5000,
    "list items of unclosed links": "  - [a](" * 1250,
    "numbered items of unclosed emphasis": "1. *a " * 1666,
    "emphasis openers back to back": "*a" * 5000,
    "underscore openers back to back": "_a" * 5000,
    "strong and emphasis openers": "***a " * 2000,
    "a run of stars": "*" * 10000,
    "emphasis then spaces": "*a" + " " * 9990 + "b",
}


@pytest.mark.parametrize("name", sorted(ADVERSARIAL_AGENDAS))
def test_plain_text_is_linear_on_unclosed_markup(name):
    import time

    agenda = ADVERSARIAL_AGENDAS[name][:10_000]
    started = time.perf_counter()
    plain_text(agenda)
    assert time.perf_counter() - started < 0.05, name


def test_the_feed_turns_each_agenda_into_text_once_per_meeting(monkeypatch):
    from src.core import recurrence
    from src.services import calendar_feed_service as feed

    calls: list[str] = []
    real = feed.ics.plain_text

    def counting(md: str, limit: int = 2000) -> str:
        calls.append(md)
        return real(md, limit)

    monkeypatch.setattr(feed.ics, "plain_text", counting)
    created = datetime(2026, 10, 1, tzinfo=UTC)
    data = feed.FeedData(
        window_start=datetime(2026, 10, 10, tzinfo=UTC),
        window_end=datetime(2027, 4, 8, tzinfo=UTC),
        ui_url="https://tracker.example",
        meetings=(
            feed.FeedMeeting(
                id=1,
                title="Sync",
                agenda_md="**Demo** the board",
                call_url=None,
                rule=recurrence.SeriesRule(
                    start_local=datetime(2026, 10, 1, 20, 0),
                    tz="Europe/Moscow",
                    duration_min=60,
                    recurrence="weekly",
                ),
                exceptions=(),
                cancelled_at=None,
                created_at=created,
                changes=(),
            ),
        ),
    )
    text = feed.render_feed(data)
    assert text.count("BEGIN:VEVENT") > 20
    assert text.count("DESCRIPTION:Demo the board") == text.count("BEGIN:VEVENT")
    assert calls == ["**Demo** the board"]


@pytest.mark.parametrize("ch", ["\x85", "\x80", "\x9f", "\u2028", "\u2029", "\x0b", "\x7f"])
def test_escape_text_drops_every_line_breaking_control(ch):
    """R1 IN-01: NEL, the other C1 controls and the Unicode line and paragraph separators are
    dropped like the C0 ones, so no parser that splits on them sees a property of its own."""
    value = f"Sync{ch}END:VEVENT{ch}BEGIN:VEVENT"
    assert escape_text(value) == "SyncEND:VEVENTBEGIN:VEVENT"
    assert "".join(escape_text(value).splitlines()) == escape_text(value)
