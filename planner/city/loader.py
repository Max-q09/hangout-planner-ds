"""City JSON loader with fail-fast V1-V6 validation (02_graph_and_city.md §B7)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from planner.city.model import City, NodeRec, SpotRec
from planner.city.validate_city import validate_city_data
from planner.config import DEFAULT_CITY_PATH
from planner.errors import InvalidInputError
from planner.structures.graph import AdjStore, Graph


def build_city_from_dict(
    raw: dict[str, Any],
    *,
    validate: bool = True,
    store: AdjStore | None = None,
) -> City:
    """Construct a City object from a parsed city dict. Time: O(N + E + S)."""
    if validate:
        errs = validate_city_data(raw, check_routing=False)
        if errs:
            raise InvalidInputError(f"corrupt city data: {'; '.join(errs[:5])}")

    g = Graph(store=store)
    nodes: list[NodeRec] = []
    homes: list[int] = []
    for n in raw["nodes"]:
        rec = NodeRec(id=n["id"], x=float(n["x"]), y=float(n["y"]), kind=n["kind"])
        nodes.append(rec)
        g.add_node(rec.id, rec.x, rec.y, rec.kind)
        if rec.kind == "home":
            homes.append(rec.id)

    edges_raw: list[dict[str, Any]] = []
    for e in raw["edges"]:
        g.add_edge(e["from"], e["to"], e["minutes"], e["costRs"], e["mode"])
        edges_raw.append(
            {
                "from": e["from"],
                "to": e["to"],
                "minutes": e["minutes"],
                "costRs": e["costRs"],
                "mode": e["mode"],
            }
        )

    node_to_spot = [-1] * len(nodes)
    spots: list[SpotRec] = []
    for s in raw["spots"]:
        rec = SpotRec(
            id=s["id"],
            nodeId=s["nodeId"],
            name=s["name"],
            tags=tuple(s["tags"]),
            priceLevel=s["priceLevel"],
            opensAt=s["opensAt"],
            closesAt=s["closesAt"],
        )
        spots.append(rec)
        node_to_spot[rec.nodeId] = rec.id

    return City(
        graph=g,
        spots=spots,
        nodeToSpot=node_to_spot,
        homes=homes,
        adj=g.freeze(),
        meta=dict(raw.get("meta", {})),
        nodes=nodes,
        edges=edges_raw,
    )


def load_city(path: str | Path = DEFAULT_CITY_PATH, *, store: AdjStore | None = None) -> City:
    """Load city.json from disk, run V1-V6 validation, and return City. Time: O(N + E + S)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidInputError(f"failed to load city from {path}: {exc}") from exc
    return build_city_from_dict(raw, validate=True, store=store)
