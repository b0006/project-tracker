"""Dependency graph helpers shared by the roadmap's phase links (Phase 5.2 D-04) and the ticket
links (Phase 9 D-06, D-15). Pure: no I/O and no service import.

An edge `a → b` means "a depends on (needs) b". "Blocks" is the inverse and is never stored.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field

# The most tickets one ticket may need (Phase 9 D-15): 422 `too_many_dependencies` above it.
MAX_DEPENDENCIES = 30

# The dependency tree's caps (Phase 9 D-18): at most this many levels and nodes (repeats
# included). Today's longest chain is 23 and the biggest closure 161, so real trees fit; the
# caps bound a naive expansion that would reach tens of thousands of nodes.
TREE_MAX_DEPTH = 30
TREE_MAX_NODES = 200


def find_cycle[N](edges: dict[N, list[N]], start: N) -> list[N] | None:
    """A path start → … → start along `edges` (a node → the nodes it depends on: phase ids, the
    roadmap file's numbers, or ticket ids), or None. An iterative DFS with a visited set, so it
    ends on any graph without recursion limits (T-05.2-09); each adjacency list is walked in the
    order given, so the path found is deterministic for sorted adjacency."""
    visited = {start}
    path = [start]
    stack = [iter(edges.get(start, ()))]
    while stack:
        nxt = next(stack[-1], None)
        if nxt is None:
            stack.pop()
            path.pop()
            continue
        if nxt == start:
            return [*path, start]
        if nxt in visited:
            continue
        visited.add(nxt)
        path.append(nxt)
        stack.append(iter(edges.get(nxt, ())))
    return None


@dataclass(frozen=True)
class TreeNode[N]:
    """One node of a capped tree. `repeat` marks a node already shown elsewhere in the tree (or
    the root): it is a leaf, never expanded again."""

    node: N
    repeat: bool
    children: list[TreeNode[N]] = field(default_factory=list)


def capped_tree[N](
    root: N, edges: dict[N, list[N]], *, max_depth: int, max_nodes: int
) -> tuple[list[TreeNode[N]], bool]:
    """The tree under `root` along `edges` (Phase 9 D-03, D-18), breadth-first from the root's
    children (level 1), and whether anything was cut.

    Each node is expanded once: a node seen before (the root included) is emitted as a leaf with
    `repeat=True`, so a cycle in the data never loops and a wide DAG stays small. A node at
    `max_depth` is not expanded (truncated when it has children). Once `max_nodes` nodes, repeats
    included, were emitted nothing more is added (truncated when more was left). Children keep the
    adjacency order (callers sort by id). Iterative, no recursion (T-09-09)."""
    top: list[TreeNode[N]] = []
    seen = {root}
    emitted = 0
    truncated = False
    # (the node whose children come next, their level, the list they go into)
    queue: deque[tuple[N, int, list[TreeNode[N]]]] = deque([(root, 1, top)])
    while queue:
        parent, level, out = queue.popleft()
        for child in edges.get(parent, ()):
            if emitted >= max_nodes:
                return top, True
            emitted += 1
            if child in seen:
                out.append(TreeNode(child, True))
                continue
            seen.add(child)
            node = TreeNode(child, False)
            out.append(node)
            if edges.get(child):
                if level < max_depth:
                    queue.append((child, level + 1, node.children))
                else:
                    truncated = True
    return top, truncated


def layer_depths[N](nodes: Iterable[N], edges: dict[N, list[N]]) -> dict[N, int]:
    """Each node's depth inside the set (Phase 9 D-03, the phase graph): 0 for a node that needs
    nothing in the set, else 1 + the deepest in-set need (the longest path). Only edges whose
    both ends are in `nodes` count. Kahn-style and iterative. Nodes left in a cycle (impossible
    through the write rule, but data is data) get one level after the deepest assigned depth, so
    every node gets a depth and the function always ends."""
    members = list(dict.fromkeys(nodes))
    in_set = set(members)
    needs = {n: {d for d in edges.get(n, ()) if d in in_set} for n in members}
    dependants: dict[N, list[N]] = {n: [] for n in members}
    remaining = {n: len(needs[n]) for n in members}
    for n in members:
        for d in needs[n]:
            dependants[d].append(n)
    depths: dict[N, int] = {}
    queue = deque(n for n in members if remaining[n] == 0)
    while queue:
        n = queue.popleft()
        depths[n] = max((depths[d] + 1 for d in needs[n]), default=0)
        for m in dependants[n]:
            remaining[m] -= 1
            if remaining[m] == 0:
                queue.append(m)
    fallback = max(depths.values(), default=-1) + 1
    return {n: depths.get(n, fallback) for n in members}
