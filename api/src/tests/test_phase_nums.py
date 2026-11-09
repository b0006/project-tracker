"""The pure phase rules (`core/phase_nums.py`, Phase 5.2: D-01, D-02, D-03, CONTEXT gate log d):
the number parser, the sort key, the backlog test and the title parser."""

from __future__ import annotations

import pytest

from src.core import phase_nums
from src.core.errors import UnprocessableError
from src.core.phase_nums import is_backlog, normalise_num, num_key, parse_title
from src.services import docs_service


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", "0"),
        ("5", "5"),
        ("5.2", "5.2"),
        ("9999", "9999"),
        ("999.0", "999.0"),
        ("999.13", "999.13"),
        ("1.2.3.4", "1.2.3.4"),
        (" 5.2 ", "5.2"),
    ],
)
def test_normalise_num_accepts(raw: str, expected: str):
    assert normalise_num(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        " ",
        "05",
        "5.02",
        "10000",
        "1.2.3.4.5",
        "5.",
        ".5",
        "5..2",
        "a",
        "5,2",
        "999",
        5.2,
        5.1,
        16,
        True,
        None,
        ["5"],
    ],
    ids=repr,
)
def test_normalise_num_refuses(raw: object):
    with pytest.raises(UnprocessableError) as exc:
        normalise_num(raw)
    assert exc.value.code == "invalid_phase_num"


def test_num_key_orders_by_segments_and_puts_the_backlog_last():
    nums = ["5.10", "5.9", "999.10", "999.2", "5", "5.0", "10", "998.9"]
    assert sorted(nums, key=num_key) == [
        "5",
        "5.0",
        "5.9",
        "5.10",
        "10",
        "998.9",
        "999.2",
        "999.10",
    ]


def test_num_key_never_ties_for_distinct_numbers():
    nums = ["0", "5", "5.0", "5.0.0", "5.1", "5.10", "50", "999.1", "999.10", "1.2.3.4"]
    assert len({num_key(n) for n in nums}) == len(nums)


@pytest.mark.parametrize(
    ("num", "expected"),
    [
        ("999.1", True),
        ("999.0", True),
        ("999.13", True),
        ("998.9", False),
        ("9", False),
        ("9999", False),
    ],
)
def test_is_backlog_reads_only_the_first_segment(num: str, expected: bool):
    assert is_backlog(num) is expected


def test_parse_title_splits_theme_and_scope():
    assert parse_title("Файлы — загрузка, превью, лимиты", backlog=False) == (
        "Файлы",
        ["загрузка", "превью", "лимиты"],
    )
    # Only the first separator splits; the rest stays in the scope.
    assert parse_title("A — b — c", backlog=False) == ("A", ["b — c"])


@pytest.mark.parametrize("title", ["Файлы", "Файлы — ", " — a, b", "Файлы - a", "", "— a"])
def test_parse_title_refuses_a_numbered_title_without_theme_and_scope(title: str):
    with pytest.raises(UnprocessableError) as exc:
        parse_title(title, backlog=False)
    assert exc.value.code == "invalid_phase_title"


def test_a_backlog_title_is_free_text():
    assert parse_title("PWA — оффлайн", backlog=True) == (None, [])
    assert parse_title("anything at all", backlog=True) == (None, [])


def test_spec_label_rule_matches_docs_service():
    """Phase 5 keeps the spec-label rule in `docs_service`; the pure module holds a copy, pinned
    equal here so the two cannot drift."""
    assert phase_nums.SPEC_LABEL_RE.pattern == docs_service.SPEC_LABEL_RE.pattern
    assert phase_nums.MAX_SPEC_LABELS == docs_service.MAX_SPEC_LABELS
