"""The pure dependency graph helpers (Phase 9, 09-01 Task 2: D-06, D-15), shared by the
roadmap's phase links and the ticket links."""

from __future__ import annotations

import pytest

from src.core.dep_graph import (
    MAX_DEPENDENCIES,
    TREE_MAX_DEPTH,
    TREE_MAX_NODES,
    TreeNode,
    capped_tree,
    find_cycle,
    layer_depths,
)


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


# ── capped_tree (09-02 Task 2: D-03, D-18) ───────────────────────────────────


def _shape(nodes: list[TreeNode]) -> list:
    return [(n.node, n.repeat, _shape(n.children)) for n in nodes]


def _count(nodes: list[TreeNode]) -> int:
    return sum(1 + _count(n.children) for n in nodes)


def _depth(nodes: list[TreeNode]) -> int:
    return max((1 + _depth(n.children) for n in nodes), default=0)


def test_the_tree_caps():
    assert TREE_MAX_DEPTH == 30
    assert TREE_MAX_NODES == 200


def test_capped_tree_expands_each_node_once():
    nodes, truncated = capped_tree(
        1, {1: [2, 3], 2: [4], 3: [4], 4: []}, max_depth=30, max_nodes=200
    )
    assert _shape(nodes) == [(2, False, [(4, False, [])]), (3, False, [(4, True, [])])]
    assert truncated is False


def test_capped_tree_of_a_leaf_is_empty():
    assert capped_tree(1, {}, max_depth=30, max_nodes=200) == ([], False)


def test_capped_tree_stops_at_the_depth_cap():
    chain = {i: [i + 1] for i in range(40)}
    nodes, truncated = capped_tree(0, chain, max_depth=30, max_nodes=200)
    assert _depth(nodes) == 30
    assert truncated is True
    # Exactly at the cap with nothing beyond is not truncated.
    short = {i: [i + 1] for i in range(30)}
    nodes, truncated = capped_tree(0, short, max_depth=30, max_nodes=200)
    assert _depth(nodes) == 30
    assert truncated is False


def test_capped_tree_stops_at_the_node_cap():
    star = {0: list(range(1, 251))}
    nodes, truncated = capped_tree(0, star, max_depth=30, max_nodes=200)
    assert _count(nodes) == 200
    assert [n.node for n in nodes] == list(range(1, 201))
    assert truncated is True
    exact = {0: list(range(1, 201))}
    nodes, truncated = capped_tree(0, exact, max_depth=30, max_nodes=200)
    assert _count(nodes) == 200
    assert truncated is False


def test_capped_tree_never_loops_on_a_cycle():
    nodes, truncated = capped_tree(1, {1: [2], 2: [3], 3: [1, 2]}, max_depth=30, max_nodes=200)
    assert _shape(nodes) == [(2, False, [(3, False, [(1, True, []), (2, True, [])])])]
    assert truncated is False


def test_capped_tree_counts_repeats_against_the_node_cap():
    # Ten nodes that all need the same one: 10 + 1 expanded + 9 repeats = 20 nodes.
    edges = {0: list(range(1, 11)), **{i: [99] for i in range(1, 11)}}
    nodes, truncated = capped_tree(0, edges, max_depth=30, max_nodes=200)
    assert _count(nodes) == 20
    assert [c.repeat for n in nodes for c in n.children] == [False] + [True] * 9
    nodes, truncated = capped_tree(0, edges, max_depth=30, max_nodes=15)
    assert _count(nodes) == 15
    assert truncated is True


def test_capped_tree_on_a_wide_dag_stays_small():
    # A layered DAG where every node needs every node of the next layer: naive expansion
    # explodes, expand-once stays at layers x width (+ repeats).
    width, layers = 6, 12
    edges = {0: list(range(1, width + 1))}
    for layer in range(layers - 1):
        for i in range(width):
            node = 1 + layer * width + i
            edges[node] = list(range(1 + (layer + 1) * width, 1 + (layer + 2) * width))
    nodes, truncated = capped_tree(0, edges, max_depth=30, max_nodes=10_000)
    assert _count(nodes) == width + (layers - 1) * width * width
    assert truncated is False


# ── layer_depths (09-02 Task 3: D-03) ────────────────────────────────────────


def test_layer_depths_is_the_longest_in_set_path():
    depths = layer_depths(["A", "B", "C", "D"], {"A": [], "B": ["A"], "C": ["A", "B"], "D": []})
    assert depths == {"A": 0, "B": 1, "C": 2, "D": 0}


def test_layer_depths_ignores_edges_leaving_the_set():
    depths = layer_depths([1, 2], {1: [99], 2: [1, 50], 99: [2]})
    assert depths == {1: 0, 2: 1}


def test_layer_depths_of_nothing():
    assert layer_depths([], {1: [2]}) == {}


def test_layer_depths_never_hangs_on_a_cycle():
    # 1 is fine; 2 and 3 need each other (impossible through the write rule, but data is data):
    # they get one level after the deepest assigned depth.
    depths = layer_depths([1, 2, 3, 4], {2: [1, 3], 3: [2], 4: [1]})
    assert depths == {1: 0, 4: 1, 2: 2, 3: 2}
    assert layer_depths([1, 2], {1: [2], 2: [1]}) == {1: 0, 2: 0}


def test_layer_depths_on_a_long_chain_without_recursion():
    n = 5000
    depths = layer_depths(range(n), {i: [i + 1] for i in range(n - 1)})
    assert depths[n - 1] == 0
    assert depths[0] == n - 1
