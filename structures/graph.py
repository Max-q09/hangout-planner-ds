"""Data structure 3: weighted graph stored as adjacency lists.

Each node keeps a list of arcs (neighbour, minutes, rupees, travel mode). The nodes
sit in our HashMap. The lists sit in either a plain array or our HashMap.

    operation     time
    add_node      O(1)
    add_edge      O(deg(u)), because it rejects duplicates
    neighbours    O(deg(u))
    space         O(N + E)

Used for: the city (150 nodes, 301 edges). planner/routing.py runs Dijkstra on it.
"""

from __future__ import annotations

from typing import Any, Protocol

from .errors import InvalidInputError, UnknownNodeError
from .hash_map import HashMap

# How an edge is travelled. Arcs store the position in this list.
MODES: tuple[str, ...] = ("walk", "bus", "metro")
MODE_TO_INT = HashMap()
for _i, _mode in enumerate(MODES):
    MODE_TO_INT.put(_mode, _i)
NODE_KINDS: tuple[str, ...] = ("junction", "home", "spot")


class Arc:
    """One directed half of a graph edge."""

    __slots__ = ("to", "minutes", "cost", "mode")

    def __init__(self, to: int, minutes: int, cost: int, mode: int) -> None:
        self.to = to
        self.minutes = minutes
        self.cost = cost
        self.mode = mode

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Arc):
            return NotImplemented
        return (self.to, self.minutes, self.cost, self.mode) == (
            other.to, other.minutes, other.cost, other.mode
        )

    def __repr__(self) -> str:
        return f"Arc(to={self.to}, minutes={self.minutes}, cost={self.cost}, mode={self.mode})"


class AdjStore(Protocol):
    """Pluggable backing store for per-node adjacency lists."""

    def get(self, node_id: int) -> list[Arc] | None: ...
    def put(self, node_id: int, arcs: list[Arc]) -> None: ...


class ArrayStore:
    """Dense list indexed by node id. O(1) get/put."""

    def __init__(self) -> None:
        self._a: list[list[Arc] | None] = []

    def get(self, node_id: int) -> list[Arc] | None:
        return self._a[node_id] if 0 <= node_id < len(self._a) else None

    def put(self, node_id: int, arcs: list[Arc]) -> None:
        if node_id >= len(self._a):
            self._a.extend([None] * (node_id + 1 - len(self._a)))
        self._a[node_id] = arcs


class HashMapStore:
    """Adapter over our HashMap (get/put/remove/contains) for adjacency lists."""

    def __init__(self, hashmap: Any) -> None:
        self._hm = hashmap

    def get(self, node_id: int) -> list[Arc] | None:
        if hasattr(self._hm, "contains") and not self._hm.contains(node_id):
            return None
        return self._hm.get(node_id)

    def put(self, node_id: int, arcs: list[Arc]) -> None:
        self._hm.put(node_id, arcs)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class Graph:
    """Adjacency-list graph enforcing invariants G1-G4. Space: O(N + E)."""

    def __init__(self, store: AdjStore | None = None) -> None:
        self._store: AdjStore = store if store is not None else ArrayStore()
        self._nodes = HashMap()
        self._edge_count: int = 0

    def add_node(self, node_id: int, x: float, y: float, kind: str) -> None:
        """Add a node with coordinates and kind. Time: O(1)."""
        if not _is_int(node_id) or node_id < 0:
            raise InvalidInputError(f"invalid node_id: {node_id!r}")
        if kind not in NODE_KINDS:
            raise InvalidInputError(f"invalid kind: {kind!r}")
        if node_id in self._nodes:
            raise InvalidInputError(f"duplicate node_id: {node_id}")
        self._nodes.put(node_id, (float(x), float(y), kind))
        self._store.put(node_id, [])

    def add_edge(
        self,
        u: int,
        v: int,
        minutes: int,
        cost: int,
        mode: str | int,
        directed: bool = False,
    ) -> None:
        """Add an edge enforcing G1-G4. Time: O(deg(u))."""
        if not self.has_node(u) or not self.has_node(v):
            raise UnknownNodeError(f"unknown endpoint in edge ({u}, {v})")
        if u == v:
            raise InvalidInputError(f"self-loop forbidden at node {u}")
        if not _is_int(minutes) or minutes < 1:
            raise InvalidInputError(f"minutes must be int >= 1, got {minutes!r}")
        if not _is_int(cost) or cost < 0:
            raise InvalidInputError(f"cost must be int >= 0, got {cost!r}")
        if isinstance(mode, str):
            if mode not in MODE_TO_INT:
                raise InvalidInputError(f"unknown mode: {mode!r}")
            mode_id = MODE_TO_INT[mode]
        elif _is_int(mode) and 0 <= mode < len(MODES):
            mode_id = mode
        else:
            raise InvalidInputError(f"invalid mode: {mode!r}")

        arcs_u = self._store.get(u)
        assert arcs_u is not None
        if any(a.to == v and a.mode == mode_id for a in arcs_u):
            raise InvalidInputError(f"duplicate edge ({u}, {v}, {MODES[mode_id]})")
        arcs_u.append(Arc(v, minutes, cost, mode_id))
        if not directed:
            arcs_v = self._store.get(v)
            assert arcs_v is not None
            arcs_v.append(Arc(u, minutes, cost, mode_id))
        self._edge_count += 1

    def has_node(self, u: int) -> bool:
        """O(1)."""
        return _is_int(u) and u in self._nodes

    def node(self, u: int) -> tuple[float, float, str]:
        """Return (x, y, kind) for node u. Time: O(1)."""
        if not self.has_node(u):
            raise UnknownNodeError(f"unknown node {u}")
        return self._nodes[u]

    def neighbours(self, u: int) -> list[Arc]:
        """Return read-only list copy of outgoing arcs from u. Time: O(deg(u))."""
        if not self.has_node(u):
            raise UnknownNodeError(f"unknown node {u}")
        arcs = self._store.get(u)
        return list(arcs) if arcs is not None else []

    def num_nodes(self) -> int:
        """O(1)."""
        return len(self._nodes)

    def num_edges(self) -> int:
        """Return count of added edges. Time: O(1)."""
        return self._edge_count

    def freeze(self) -> list[list[Arc]]:
        """Build flat adjacency array adj[0..N-1] for hot loops. Time: O(N + E)."""
        n = len(self._nodes)
        adj: list[list[Arc]] = []
        for u in range(n):
            if u not in self._nodes:
                raise InvalidInputError(f"non-dense node ids: missing {u}")
            arcs = self._store.get(u)
            adj.append(list(arcs) if arcs is not None else [])
        return adj
