"""The pure WIP rule (`core/wip.py`, D-02..D-04) and the startup ranges of its env defaults (D-01).

Soft limits: these functions only compute; nothing anywhere refuses a write because of them.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.core.config import Settings
from src.core.wip import (
    BLOCKED_EXTRA_RANGE,
    PERSON_LIMIT_RANGE,
    REVIEW_LIMIT_RANGE,
    Limits,
    PersonWip,
    ReviewWip,
    person_state,
    review_state,
)


@pytest.mark.parametrize(
    ("in_progress", "blocked", "person_limit", "blocked_extra", "expected"),
    [
        # D-02's examples, defaults 1 / +1
        (1, 0, 1, 1, PersonWip(count=1, limit=1, over=False)),
        (2, 0, 1, 1, PersonWip(count=2, limit=1, over=True)),
        (1, 1, 1, 1, PersonWip(count=2, limit=2, over=False)),
        (2, 1, 1, 1, PersonWip(count=3, limit=2, over=True)),
        (0, 2, 1, 1, PersonWip(count=2, limit=2, over=False)),
        (0, 0, 1, 1, PersonWip(count=0, limit=1, over=False)),
        # a person limit of 2 (an override, D-01c)
        (2, 0, 2, 1, PersonWip(count=2, limit=2, over=False)),
        # no extra slot while blocked
        (1, 1, 1, 0, PersonWip(count=2, limit=1, over=True)),
    ],
)
def test_person_state(in_progress, blocked, person_limit, blocked_extra, expected):
    assert (
        person_state(in_progress, blocked, person_limit=person_limit, blocked_extra=blocked_extra)
        == expected
    )


@pytest.mark.parametrize(
    ("count", "limit", "expected"),
    [
        (4, 5, ReviewWip(count=4, limit=5, full=False, over=False)),
        (5, 5, ReviewWip(count=5, limit=5, full=True, over=False)),
        (6, 5, ReviewWip(count=6, limit=5, full=True, over=True)),
        (0, 1, ReviewWip(count=0, limit=1, full=False, over=False)),
    ],
)
def test_review_state(count, limit, expected):
    assert review_state(count, limit) == expected


def test_limits_person_with_blocked():
    assert Limits(person=1, blocked_extra=1, review=5).person_with_blocked == 2
    assert Limits(person=3, blocked_extra=0, review=5).person_with_blocked == 3


def test_ranges_are_the_documented_ones():
    assert PERSON_LIMIT_RANGE == (1, 5)
    assert BLOCKED_EXTRA_RANGE == (0, 3)
    assert REVIEW_LIMIT_RANGE == (1, 20)


def test_env_defaults():
    s = Settings(_env_file=None)
    assert (s.WIP_PERSON_LIMIT, s.WIP_BLOCKED_EXTRA, s.WIP_REVIEW_LIMIT) == (1, 1, 5)


@pytest.mark.parametrize(
    "values",
    [
        {"WIP_PERSON_LIMIT": 0},
        {"WIP_PERSON_LIMIT": 6},
        {"WIP_BLOCKED_EXTRA": -1},
        {"WIP_BLOCKED_EXTRA": 4},
        {"WIP_REVIEW_LIMIT": 0},
        {"WIP_REVIEW_LIMIT": 21},
    ],
)
def test_settings_refuse_out_of_range_limits(values):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "values",
    [
        {"WIP_PERSON_LIMIT": 1, "WIP_BLOCKED_EXTRA": 0, "WIP_REVIEW_LIMIT": 1},
        {"WIP_PERSON_LIMIT": 5, "WIP_BLOCKED_EXTRA": 3, "WIP_REVIEW_LIMIT": 20},
    ],
)
def test_settings_accept_the_range_bounds(values):
    s = Settings(_env_file=None, **values)
    assert {name: getattr(s, name) for name in values} == values


def test_settings_read_the_limits_from_the_env(monkeypatch):
    monkeypatch.setenv("WIP_PERSON_LIMIT", "2")
    monkeypatch.setenv("WIP_REVIEW_LIMIT", "21")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    monkeypatch.setenv("WIP_REVIEW_LIMIT", "7")
    s = Settings(_env_file=None)
    assert (s.WIP_PERSON_LIMIT, s.WIP_REVIEW_LIMIT) == (2, 7)
