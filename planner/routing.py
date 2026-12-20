"""Lexicographic (minutes, cost) Dijkstra, ShortestPathTree, and TreeCache (03_dijkstra_routing.md)."""

from __future__ import annotations

from typing import Iterable

from planner.config import INF, MODES
from planner.errors import NoPathError, UnknownNodeError
from planner.structures.graph import Arc
from planner.structures.min_heap import MinHeap


class ShortestPathTree:
    """Single-source shortest-path tree ordered by lexicographic (minutes, cost)."""

    __slots__ = ("src", "minutes", "cost", "parent", "parent_mode")

    def __init__(
        self,
        src: int,
        minutes: list[int],
        cost: list[int],
        parent: list[int],
        parent_mode: list[int],
    ) -> None:
        self.src = src
        self.minutes = minutes
        self.cost = cost
        self.parent = parent
        self.parent_mode = parent_mode

    def _check_node(self, t: int) -> None:
        if isinstance(t, bool) or not isinstance(t, int) or not (0 <= t < len(self.minutes)):
            raise UnknownNodeError(f"unknown node {t}")

    def reachable(self, t: int) -> bool:
        """Return True iff node t is reachable from src. Time: O(1)."""
        self._check_node(t)
        return self.minutes[t] < INF

    def path_to(self, t: int) -> list[int]:
        """Reconstruct [src, ..., t] or [] if unreachable. Time: O(path length)."""
        self._check_node(t)
        if self.minutes[t] == INF:
            return []
        p: list[int] = []
        v = t
        while v != -1:
            p.append(v)
            v = self.parent[v]
        p.reverse()
        return p

    def modes_to(self, t: int) -> list[str]:
        """Reconstruct mode names for each hop in path_to(t). Time: O(path length)."""
        self._check_node(t)
        if self.minutes[t] == INF or t == self.src:
            return []
        ms: list[str] = []
        v = t
        while self.parent[v] != -1:
            ms.append(MODES[self.parent_mode[v]])
            v = self.parent[v]
        ms.reverse()
        return ms

    def summary(self, t: int) -> tuple[int, int, list[int]]:
        """Return (minutes, costRs, path) to target t. Time: O(path length)."""
        self._check_node(t)
        return (self.minutes[t], self.cost[t], self.path_to(t))


def dijkstra(adj: list[list[Arc]], src: int) -> ShortestPathTree:
    """Lazy-deletion lexicographic Dijkstra. Time: O((V + E) log E), Space: O(V + E)."""
    n = len(adj)
    if isinstance(src, bool) or not isinstance(src, int) or not (0 <= src < n):
        raise UnknownNodeError(f"unknown source node {src}")
    dm = [INF] * n
    dc = [INF] * n
    parent = [-1] * n
    pmode = [-1] * n
    dm[src] = 0
    dc[src] = 0

    h = MinHeap()
    h.push((0, 0), src)
    while not h.is_empty():
        (m, c), u = h.pop()
        if (m, c) > (dm[u], dc[u]):
            continue
        for arc in adj[u]:
            nm = m + arc.minutes
            nc = c + arc.cost
            v = arc.to
            if (nm, nc) < (dm[v], dc[v]):
                dm[v] = nm
                dc[v] = nc
                parent[v] = u
                pmode[v] = arc.mode
                h.push((nm, nc), v)
    return ShortestPathTree(src, dm, dc, parent, pmode)


class TreeCache:
    """Per-source memoisation of ShortestPathTree over an immutable adjacency array."""

    def __init__(self, adj: list[list[Arc]]) -> None:
        self._adj = adj
        self._cache: list[ShortestPathTree | None] = [None] * len(adj)

    def tree(self, src: int) -> ShortestPathTree:
        """Return cached tree or compute via Dijkstra. O(1) warm, O((V+E) log E) cold."""
        if isinstance(src, bool) or not isinstance(src, int) or not (0 <= src < len(self._adj)):
            raise UnknownNodeError(f"unknown source node {src}")
        t = self._cache[src]
        if t is None:
            t = dijkstra(self._adj, src)
            self._cache[src] = t
        return t

    def warm(self, sources: Iterable[int]) -> None:
        """Precompute trees for all given source nodes."""
        for s in sources:
            self.tree(s)


def shortest_path_with_cache(
    cache: TreeCache, from_node: int, to_node: int
) -> tuple[int, int, list[int]]:
    """Compute (minutes, costRs, path) between two nodes using a TreeCache."""
    t = cache.tree(from_node)
    if not t.reachable(to_node):
        raise NoPathError(f"no path from {from_node} to {to_node}")
    return t.summary(to_node)
