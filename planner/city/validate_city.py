"""Structural and quality validators V1-V9 for city.json (02_graph_and_city.md §B5)."""

from __future__ import annotations

from typing import Any

from planner.config import (
    GRID_COLS,
    GRID_ROWS,
    MIN_OPEN_SPAN_SLOTS,
    MODES,
    N_HOMES,
    N_SPOTS,
    NODE_KINDS,
    SLOTS_PER_DAY,
    TAGS,
)
from planner.errors import PlannerError
from planner.routing import dijkstra
from planner.structures.graph import Graph


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate_city_data(raw: dict[str, Any], *, check_routing: bool = True) -> list[str]:
    """Validate raw city dict against V1-V6 (and V7-V8 if check_routing=True).

    Returns a list of error strings (empty iff valid). Time: O(N + E) for V1-V6,
    plus O(H * (N + E) log E) when check_routing=True.
    """
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ["city JSON root must be an object"]
    nodes = raw.get("nodes")
    edges = raw.get("edges")
    spots = raw.get("spots")
    if not isinstance(nodes, list) or not isinstance(edges, list) or not isinstance(spots, list):
        return ["missing or non-list nodes/edges/spots"]

    expected_n = GRID_COLS * GRID_ROWS
    # V1: counts
    if len(nodes) != expected_n:
        errors.append(f"V1: expected {expected_n} nodes, got {len(nodes)}")
    if not (290 <= len(edges) <= 310):
        errors.append(f"V1: expected 290..310 edges, got {len(edges)}")
    if len(spots) != N_SPOTS:
        errors.append(f"V1: expected {N_SPOTS} spots, got {len(spots)}")

    # V2: kinds + dense ids + build graph
    g = Graph()
    kind_counts = {k: 0 for k in NODE_KINDS}
    homes: list[int] = []
    spot_node_ids: set[int] = set()
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict):
            errors.append(f"V2: node at {idx} is not an object")
            continue
        nid = n.get("id")
        kind = n.get("kind")
        if nid != idx:
            errors.append(f"V2: non-dense node id at index {idx}: {nid}")
        if kind not in kind_counts:
            errors.append(f"V2: invalid kind {kind!r} on node {nid}")
            continue
        kind_counts[kind] += 1
        if kind == "home":
            homes.append(nid)
        elif kind == "spot":
            spot_node_ids.add(nid)
        try:
            g.add_node(nid, n["x"], n["y"], kind)
        except (KeyError, TypeError, ValueError, PlannerError) as exc:
            errors.append(f"V2: node {nid} invalid: {exc}")

    expected_junctions = expected_n - N_SPOTS - N_HOMES
    if (
        kind_counts["spot"] != N_SPOTS
        or kind_counts["home"] != N_HOMES
        or kind_counts["junction"] != expected_junctions
    ):
        errors.append(f"V2: kind counts mismatch: {kind_counts}")

    # V4: edge invariants G1-G4 & symmetry
    for i, e in enumerate(edges):
        if not isinstance(e, dict):
            errors.append(f"V4: edge {i} is not an object")
            continue
        try:
            u, v = e["from"], e["to"]
            mins, cost, mode = e["minutes"], e["costRs"], e["mode"]
            if not (_is_int(u) and _is_int(v)) or u >= v:
                errors.append(f"V4: edge {i} must have int from < to, got ({u}, {v})")
            if mode not in MODES:
                errors.append(f"V4: edge {i} invalid mode {mode!r}")
            g.add_edge(u, v, mins, cost, mode)
        except (KeyError, PlannerError) as exc:
            errors.append(f"V4: edge {i} invalid: {exc}")

    if errors:
        return errors

    adj = g.freeze()

    # Verify symmetry explicitly on frozen adjacency (V4 / G2)
    for u in range(len(adj)):
        for arc in adj[u]:
            rev = [a for a in adj[arc.to] if a.to == u and a.mode == arc.mode]
            if len(rev) != 1 or rev[0].minutes != arc.minutes or rev[0].cost != arc.cost:
                errors.append(f"V4: symmetry failed on ({u}, {arc.to}, mode={arc.mode})")

    # V3: connectivity via BFS using plain list + read index (no deque)
    visited = [False] * len(adj)
    q = [0]
    visited[0] = True
    head = 0
    while head < len(q):
        u = q[head]
        head += 1
        for arc in adj[u]:
            if not visited[arc.to]:
                visited[arc.to] = True
                q.append(arc.to)
    if len(q) != len(adj):
        errors.append(f"V3: graph disconnected (reached {len(q)}/{len(adj)} nodes)")

    # V5 (tags) & V6 (hours/prices)
    primary_counts = {t: 0 for t in TAGS}
    used_spot_nodes: set[int] = set()
    for idx, s in enumerate(spots):
        if not isinstance(s, dict):
            errors.append(f"V5: spot at {idx} is not an object")
            continue
        sid = s.get("id")
        nid = s.get("nodeId")
        tags = s.get("tags")
        price = s.get("priceLevel")
        op = s.get("opensAt")
        cl = s.get("closesAt")
        if sid != idx:
            errors.append(f"V2: non-dense spot id at index {idx}: {sid}")
        if nid not in spot_node_ids or nid in used_spot_nodes:
            errors.append(f"V2: invalid or duplicate spot nodeId {nid}")
        else:
            used_spot_nodes.add(nid)
        if not isinstance(tags, list) or not tags or any(t not in TAGS for t in tags):
            errors.append(f"V5: spot {sid} invalid tags {tags!r}")
        else:
            if len(set(tags)) != len(tags):
                errors.append(f"V5: spot {sid} duplicate tags {tags!r}")
            primary_counts[tags[0]] += 1
        if not _is_int(price) or price < 0:
            errors.append(f"V6: spot {sid} invalid priceLevel {price!r}")
        if not (_is_int(op) and _is_int(cl)) or not (0 <= op < cl <= SLOTS_PER_DAY):
            errors.append(f"V6: spot {sid} invalid hours [{op}, {cl})")
        elif cl - op < MIN_OPEN_SPAN_SLOTS:
            errors.append(f"V6: spot {sid} open span < {MIN_OPEN_SPAN_SLOTS}: [{op}, {cl})")

    for tag, count in primary_counts.items():
        if count != 10:
            errors.append(f"V5: primary tag {tag!r} has {count} spots, expected 10")

    if not check_routing or errors:
        return errors

    # V7 (reachability <= 60 min: >= 5 spots of each tag per home) & V8 (home diameter in [60, 180])
    max_home_dist = 0
    for h in homes:
        tree = dijkstra(adj, h)
        for tag in TAGS:
            reachable_spots = sum(
                1 for s in spots if tag in s["tags"] and tree.minutes[s["nodeId"]] <= 60
            )
            if reachable_spots < 5:
                errors.append(
                    f"V7: home {h} reaches only {reachable_spots} {tag!r} spots within 60 min"
                )
        for h2 in homes:
            d = tree.minutes[h2]
            if d > max_home_dist:
                max_home_dist = d

    if not (60 <= max_home_dist <= 180):
        errors.append(f"V8: home-to-home diameter {max_home_dist} not in [60, 180]")

    return errors
