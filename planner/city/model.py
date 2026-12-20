"""City data model dataclasses: NodeRec, SpotRec, City (02_graph_and_city.md)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from planner.config import TAG_TO_BIT
from planner.errors import UnknownSpotError
from planner.structures.graph import Arc, Graph


@dataclass(frozen=True)
class NodeRec:
    """One node on the synthetic city map."""

    id: int
    x: float
    y: float
    kind: str


@dataclass(frozen=True)
class SpotRec:
    """One hangout spot located on a spot node."""

    id: int
    nodeId: int
    name: str
    tags: tuple[str, ...]
    priceLevel: int
    opensAt: int
    closesAt: int

    @property
    def primary(self) -> str:
        """Primary tag driving price, hours, and default duration."""
        return self.tags[0]

    @property
    def mask(self) -> int:
        """6-bit bitmask of tags on this spot."""
        m = 0
        for t in self.tags:
            m |= TAG_TO_BIT[t]
        return m


@dataclass
class City:
    """Loaded immutable city: graph, spots, lookup arrays, homes, and frozen adjacency."""

    graph: Graph
    spots: list[SpotRec]
    nodeToSpot: list[int]
    homes: list[int]
    adj: list[list[Arc]]
    meta: dict[str, Any] = field(default_factory=dict)
    nodes: list[NodeRec] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)
    _spot_map: dict[int, SpotRec] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._spot_map = {s.id: s for s in self.spots}

    def spot_by_id(self, spot_id: int) -> SpotRec:
        """Look up a SpotRec by id in O(1), raising UnknownSpotError if absent."""
        if isinstance(spot_id, bool) or not isinstance(spot_id, int) or spot_id not in self._spot_map:
            raise UnknownSpotError(f"unknown spotId {spot_id}")
        return self._spot_map[spot_id]
