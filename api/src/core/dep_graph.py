"""Dependency graph helpers shared by the roadmap's phase links (Phase 5.2 D-04) and the ticket
links (Phase 9 D-06, D-15). Pure: no I/O and no service import.

An edge `a → b` means "a depends on (needs) b". "Blocks" is the inverse and is never stored.
"""

from __future__ import annotations

# The most tickets one ticket may need (Phase 9 D-15): 422 `too_many_dependencies` above it.
MAX_DEPENDENCIES = 30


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
