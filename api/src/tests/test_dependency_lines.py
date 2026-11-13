"""The `**Зависимости.**` line parser (Phase 9 D-11, D-13): pure, no database."""

from __future__ import annotations

import pytest

from src.core.dependency_lines import parse_body


@pytest.mark.parametrize(
    ("body", "needs", "unblocks"),
    [
        (
            "**Зависимости.** Нужны: UL-141, UL-142, UL-207 (лента). Разблокирует: UL-160.",
            [141, 142, 207],
            [160],
        ),
        ("- **Зависимости.** Нужен: UL-7 (готов).", [7], []),
        ("**Зависимости.** Нужны UL-4 и UL-5 (готовы).", [4, 5], []),
        ("**Зависимости.** Нужна UL-9 / UL-10.", [9, 10], []),
        (
            "**Зависимости.** Нужны UL-4, UL-5 (готовы) и UL-8 (Postgres для `prisma`).",
            [4, 5, 8],
            [],
        ),
        ("Intro.\n\n**Зависимости.** Нужно: UL-3, UL-3.\n\nTail.", [3], []),
    ],
)
def test_plain_items_become_needs(body: str, needs: list[int], unblocks: list[int]):
    parsed = parse_body(body)
    assert parsed.needs == needs
    assert parsed.ambiguous == []
    if unblocks:
        assert parsed.unblocks == unblocks


@pytest.mark.parametrize(
    "body",
    [
        "",
        None,
        "No dependency here.",
        "- apps/api/README.md «Dependency rules»: зависимости только через catalog:",
        "**Зависимости** Нужны: UL-4.",
    ],
)
def test_no_anchor_is_no_dependency_line(body):
    parsed = parse_body(body)
    assert parsed.needs == []
    assert [f.reason for f in parsed.info] == ["no_dependency_line"]


def test_a_prose_item_is_never_a_need():
    parsed = parse_body("**Зависимости.** Нужны: UL-4, контракт из UL-101.")
    assert parsed.needs == [4]
    assert [(f.reason, f.keys) for f in parsed.ambiguous] == [("prose_item", [101])]
