"""Seeded deterministic synthetic city generator (02_graph_and_city.md §B2-B4)."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

from planner.city.validate_city import validate_city_data
from planner.config import (
    BUS_COL,
    BUS_ROW,
    CELL,
    DEFAULT_CITY_PATH,
    EXTRA_TAG_PROB,
    GRID_COLS,
    GRID_ROWS,
    MAX_ATTEMPTS,
    METRO_COLS,
    METRO_ROW,
    MIN_OPEN_SPAN_SLOTS,
    N_HOMES,
    N_SPOTS,
    SEED,
    SLOTS_PER_DAY,
    TAG_PROFILES,
    TAGS,
    UNIT_KM,
)
from planner.errors import GenerationError
from planner.routing import dijkstra
from planner.structures.graph import Graph

_NAME_WORDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "cafe": (
        ("Quiet", "Copper", "Velvet", "Roasted", "Sunny", "Amber", "Cedar", "Misty", "Maple", "Golden"),
        ("Brew", "Roastery", "Cup", "Bean", "Kettle", "Press", "Latte", "Grind", "Terrace", "Corner"),
    ),
    "movie": (
        ("Grand", "Silver", "Starlight", "Royal", "Velvet", "Metro", "Neon", "Classic", "Plaza", "Regal"),
        ("Cinema", "Plex", "Screen", "Reel", "Hall", "Theatre", "Stage", "Palace", "House", "Dome"),
    ),
    "park": (
        ("Green", "Banyan", "Lotus", "Breezy", "Shady", "Meadow", "Cedar", "Emerald", "River", "Orchard"),
        ("Park", "Gardens", "Grove", "Commons", "Woods", "Lawns", "Trail", "Glade", "Reserve", "Square"),
    ),
    "gaming": (
        ("Pixel", "Turbo", "Hyper", "Neon", "Cyber", "Laser", "Quest", "Orbit", "Retro", "Apex"),
        ("Arcade", "Arena", "Zone", "Vault", "Hub", "Lounge", "Den", "Nexus", "Deck", "Club"),
    ),
    "food": (
        ("Spice", "Saffron", "Urban", "Bistro", "Pepper", "Curry", "Tandoor", "Rustic", "Coastal", "Mint"),
        ("Kitchen", "Table", "Grill", "Diner", "Bites", "House", "Pantry", "Courtyard", "Fork", "Oven"),
    ),
    "shopping": (
        ("Central", "Craft", "Silk", "Bazaar", "Market", "Heritage", "Bright", "Crown", "Pearl", "Pavilion"),
        ("Mall", "Arcade", "Plaza", "Galleria", "Emporium", "Square", "Mart", "Row", "Centre", "Walk"),
    ),
}

# Gentle district anchors around the transit hub (row 4-5, col 7) for spatial realism
_TAG_ANCHORS: dict[str, tuple[float, float]] = {
    "cafe": (4.0, 6.2),
    "food": (4.8, 7.8),
    "movie": (4.2, 7.2),
    "shopping": (5.2, 6.8),
    "gaming": (4.0, 8.0),
    "park": (5.5, 5.5),
}


def _edge_stats(n1: dict[str, Any], n2: dict[str, Any], mode: str) -> tuple[int, int]:
    """Compute (minutes, costRs) from straight-line km per 02_graph_and_city.md §B2."""
    d_km = math.hypot(n2["x"] - n1["x"], n2["y"] - n1["y"]) * UNIT_KM
    if mode == "walk":
        return max(1, math.ceil(d_km / 5.0 * 60.0)), 0
    if mode == "bus":
        return math.ceil(d_km / 18.0 * 60.0) + 3, int(3 + round(2.0 * d_km))
    return math.ceil(d_km / 40.0 * 60.0) + 2, int(2 + round(1.5 * d_km))


def build_city_dict(rng: random.Random, seed_val: int) -> dict[str, Any]:
    """Build one candidate city dictionary with straight transit corridors and urban zoning."""
    nodes: list[dict[str, Any]] = []
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            nid = r * GRID_COLS + c
            # Keep transit boulevards clean and straight; gentle organic jitter on side streets
            jx = 0.2 if c == BUS_COL else 1.4
            jy = 0.0 if r == METRO_ROW else (0.2 if r == BUS_ROW else 1.4)
            x = round(c * CELL + rng.uniform(-jx, jx), 1)
            y = round(r * CELL + rng.uniform(-jy, jy), 1)
            nodes.append({"id": nid, "x": x, "y": y, "kind": "junction"})

    edges: list[dict[str, Any]] = []

    def add_e(u: int, v: int, mode: str) -> None:
        a, b = (u, v) if u < v else (v, u)
        mins, cost = _edge_stats(nodes[a], nodes[b], mode)
        edges.append({"from": a, "to": b, "minutes": mins, "costRs": cost, "mode": mode})

    # Walk grid edges: 14*10 + 15*9 = 275
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            u = r * GRID_COLS + c
            if c + 1 < GRID_COLS:
                add_e(u, r * GRID_COLS + (c + 1), "walk")
            if r + 1 < GRID_ROWS:
                add_e(u, (r + 1) * GRID_COLS + c, "walk")

    # Bus corridors: 13 horizontal + 8 vertical = 21
    for c in range(GRID_COLS - 2):
        add_e(BUS_ROW * GRID_COLS + c, BUS_ROW * GRID_COLS + (c + 2), "bus")
    for r in range(GRID_ROWS - 2):
        add_e(r * GRID_COLS + BUS_COL, (r + 2) * GRID_COLS + BUS_COL, "bus")

    # Metro line: 5 edges
    for i in range(len(METRO_COLS) - 1):
        add_e(METRO_ROW * GRID_COLS + METRO_COLS[i], METRO_ROW * GRID_COLS + METRO_COLS[i + 1], "metro")

    # Rank nodes by 60-min reachability: top 105 = commercial core (60 spots) + suburbs (45 homes)
    g = Graph()
    for n in nodes:
        g.add_node(n["id"], n["x"], n["y"], "junction")
    for e in edges:
        g.add_edge(e["from"], e["to"], e["minutes"], e["costRs"], e["mode"])
    adj = g.freeze()
    ranked = sorted(
        range(len(nodes)),
        key=lambda u: (-sum(1 for m in dijkstra(adj, u).minutes if m <= 60), u),
    )
    active = ranked[: N_SPOTS + N_HOMES]

    # Downtown commercial core near transit hub; residential homes ringing the core
    def _core_dist(u: int) -> float:
        r, c = divmod(u, GRID_COLS)
        return math.hypot((c - BUS_COL) / 1.55, r - 4.5)

    zoned = sorted(active, key=lambda u: (_core_dist(u) + rng.uniform(-1.0, 1.0), u))
    spot_nodes = sorted(zoned[:N_SPOTS])
    home_nodes = zoned[N_SPOTS:]
    for nid in spot_nodes:
        nodes[nid]["kind"] = "spot"
    for nid in home_nodes:
        nodes[nid]["kind"] = "home"

    # Assign 10 primary spots per tag with mild district clustering
    remaining = list(spot_nodes)
    rng.shuffle(remaining)
    tag_of_node: dict[int, str] = {}
    tags_order = list(TAGS)
    for _ in range(10):
        rng.shuffle(tags_order)
        for tag in tags_order:
            ar, ac = _TAG_ANCHORS[tag]
            best_u = min(
                remaining,
                key=lambda u: math.hypot(u // GRID_COLS - ar, (u % GRID_COLS - ac) * 0.6)
                + rng.uniform(0.0, 4.5),
            )
            tag_of_node[best_u] = tag
            remaining.remove(best_u)

    used_names: dict[str, int] = {}
    spots: list[dict[str, Any]] = []

    for sid, nid in enumerate(spot_nodes):
        primary = tag_of_node[nid]
        lo, hi, base_op, base_cl, _ = TAG_PROFILES[primary]
        price = rng.randrange(lo, hi + 1, 10)
        op = max(0, min(SLOTS_PER_DAY, base_op + rng.choice([-2, 0, 2])))
        cl = max(0, min(SLOTS_PER_DAY, base_cl + rng.choice([-2, 0, 2])))
        if cl - op < MIN_OPEN_SPAN_SLOTS:
            cl = min(SLOTS_PER_DAY, op + MIN_OPEN_SPAN_SLOTS)
            if cl - op < MIN_OPEN_SPAN_SLOTS:
                op = max(0, cl - MIN_OPEN_SPAN_SLOTS)

        tags = [primary]
        if rng.random() < EXTRA_TAG_PROB:
            extra = rng.choice([t for t in TAGS if t != primary])
            tags.append(extra)

        adjs, nouns = _NAME_WORDS[primary]
        base_name = f"{rng.choice(adjs)} {rng.choice(nouns)}"
        count = used_names.get(base_name, 0) + 1
        used_names[base_name] = count
        name = base_name if count == 1 else f"{base_name} {count}"

        spots.append(
            {
                "id": sid,
                "nodeId": nid,
                "name": name,
                "tags": tags,
                "priceLevel": price,
                "opensAt": op,
                "closesAt": cl,
            }
        )

    return {
        "meta": {
            "version": 1,
            "seed": seed_val,
            "grid": [GRID_COLS, GRID_ROWS],
            "unitKm": UNIT_KM,
        },
        "nodes": nodes,
        "edges": edges,
        "spots": spots,
    }


def generate_city_dict(seed: int = SEED, attempts: int = MAX_ATTEMPTS) -> dict[str, Any]:
    """Generate and validate a deterministic synthetic city (V1-V8). Retries seed+attempt."""
    last_errors: list[str] = []
    for a in range(attempts):
        cur_seed = seed + a
        rng = random.Random(cur_seed)
        city = build_city_dict(rng, cur_seed)
        errs = validate_city_data(city, check_routing=True)
        if not errs:
            return city
        last_errors = errs
    raise GenerationError(f"failed after {attempts} attempts: {last_errors[:5]}")


def city_to_json(city_dict: dict[str, Any]) -> str:
    """Serialize city dictionary to canonical deterministic JSON text."""
    return json.dumps(city_dict, indent=2, ensure_ascii=False) + "\n"


def write_city_json(
    out_path: str | Path = DEFAULT_CITY_PATH,
    seed: int = SEED,
    attempts: int = MAX_ATTEMPTS,
) -> dict[str, Any]:
    """Generate validated city and write it to out_path."""
    city = generate_city_dict(seed=seed, attempts=attempts)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(city_to_json(city), encoding="utf-8", newline="\n")
    return city


if __name__ == "__main__":
    from planner.city.preview_svg import write_city_svg

    city_data = write_city_json()
    svg_path = Path("data/city_preview.svg")
    write_city_svg(city_data, svg_path)
    print(
        f"Generated {DEFAULT_CITY_PATH} (seed={city_data['meta']['seed']}, "
        f"{len(city_data['nodes'])} nodes, {len(city_data['edges'])} edges, "
        f"{len(city_data['spots'])} spots) and {svg_path}."
    )
