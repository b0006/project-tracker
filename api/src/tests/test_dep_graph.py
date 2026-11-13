"""The pure dependency graph helpers (Phase 9, 09-01 Task 2: D-06, D-15), shared by the
roadmap's phase links and the ticket links."""

from __future__ import annotations

import pytest

from src.core.dep_graph import MAX_DEPENDENCIES, find_cycle


@pytest.mark.parametrize(
    ("edges", "start", "expected"),
    [
        ({1: [2], 2: [1]}, 1, [1, 2, 1]),
        ({1: [2], 2: [3]}, 1, None),
        ({1: [1]}, 1, [1, 1]),
        ({}, 1, None),
        ({1: [2, 3], 2: [4], 3: [1], 4: []}, 1, [1, 3, 1]),
        # A loop that does not pass through `start` is not reported.
        ({1: [2], 2: [3], 3: [2]}, 1, None),
        # The first loop in adjacency order wins, so the path is deterministic.
        ({1: [2, 3], 2: [1], 3: [1]}, 1, [1, 2, 1]),
        ({"5": ["6"], "6": ["7"], "7": ["5"]}, "5", ["5", "6", "7", "5"]),
    ],
)
def test_find_cycle(edges, start, expected):
    assert find_cycle(edges, start) == expected


def test_find_cycle_walks_a_long_chain_without_recursion():
    n = 10_000
    chain = {i: [i + 1] for i in range(n)}
    assert find_cycle(chain, 0) is None
    chain[n] = [0]
    path = find_cycle(chain, 0)
    assert path is not None and path[0] == path[-1] == 0 and len(path) == n + 2


def test_find_cycle_ends_on_a_dense_graph():
    nodes = range(200)
    edges = {i: [j for j in nodes if j > i] for i in nodes}
    assert find_cycle(edges, 0) is None


def test_the_cap_is_thirty():
    assert MAX_DEPENDENCIES == 30
