"""Unit tests GR1-GR5 for Graph (and CT1-CT5 added in Milestone 4)."""

from __future__ import annotations

import random

import pytest

from planner.errors import InvalidInputError, UnknownNodeError
from planner.structures.graph import ArrayStore, Graph, HashMapStore


class _StubHashMap:
    """Minimal W2 HashMap interface stub (06_service_api_integration.md §4)."""

    def __init__(self) -> None:
        self._d: dict = {}

    def get(self, key):
        return self._d.get(key)

    def put(self, key, val) -> None:
        self._d[key] = val

    def remove(self, key) -> None:
        self._d.pop(key, None)

    def contains(self, key) -> bool:
        return key in self._d


def _small_graph(n: int = 5, store=None) -> Graph:
    g = Graph(store=store)
    for i in range(n):
        g.add_node(i, float(i), 0.0, "junction")
    return g


def test_GR1_duplicate_edge_same_mode_rejected() -> None:
    g = _small_graph(3)
    g.add_edge(0, 1, 5, 0, "walk")
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 1, 6, 0, "walk")
    with pytest.raises(InvalidInputError):
        g.add_edge(1, 0, 5, 0, "walk")
    # Different mode between same pair is allowed (invariant G4)
    g.add_edge(0, 1, 3, 10, "bus")
    assert g.num_edges() == 2


def test_GR2_unknown_node_rejected() -> None:
    g = _small_graph(2)
    with pytest.raises(UnknownNodeError):
        g.add_edge(0, 99, 5, 0, "walk")
    with pytest.raises(UnknownNodeError):
        g.add_edge(99, 0, 5, 0, "walk")
    with pytest.raises(UnknownNodeError):
        g.node(99)
    with pytest.raises(UnknownNodeError):
        g.neighbours(99)


def test_GR3_invalid_edge_attributes_rejected() -> None:
    g = _small_graph(3)
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 1, 0, 0, "walk")  # minutes=0
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 1, -2, 0, "walk")  # negative minutes
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 1, 5, -1, "bus")  # negative cost
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 0, 5, 0, "walk")  # self-loop
    with pytest.raises(InvalidInputError):
        g.add_edge(0, 1, 5, 0, "taxi")  # unknown mode


def test_GR4_undirected_symmetry_100_random_edges() -> None:
    rng = random.Random(7)
    g = _small_graph(30)
    added: set[tuple[int, int, str]] = set()
    modes = ("walk", "bus", "metro")
    while len(added) < 100:
        u = rng.randrange(30)
        v = rng.randrange(30)
        if u == v:
            continue
        m = rng.choice(modes)
        key = (min(u, v), max(u, v), m)
        if key in added:
            continue
        added.add(key)
        g.add_edge(u, v, rng.randint(1, 30), rng.randint(0, 50), m)

    assert g.num_edges() == 100
    for u in range(30):
        for arc in g.neighbours(u):
            rev = [
                a for a in g.neighbours(arc.to)
                if a.to == u and a.mode == arc.mode
            ]
            assert len(rev) == 1
            assert rev[0].minutes == arc.minutes and rev[0].cost == arc.cost


def test_GR5_array_store_vs_hashmap_store_identical_freeze() -> None:
    g_arr = _small_graph(6, store=ArrayStore())
    g_hm = _small_graph(6, store=HashMapStore(_StubHashMap()))
    edges = [
        (0, 1, 7, 0, "walk"),
        (0, 2, 9, 0, "walk"),
        (0, 2, 9, 10, "bus"),
        (2, 5, 2, 0, "walk"),
        (3, 4, 6, 20, "bus"),
        (4, 5, 9, 15, "metro"),
    ]
    for e in edges:
        g_arr.add_edge(*e)
        g_hm.add_edge(*e)
    assert g_arr.freeze() == g_hm.freeze()


def test_CT1_generator_determinism_byte_identical() -> None:
    from planner.city.generate_city import city_to_json, generate_city_dict

    j1 = city_to_json(generate_city_dict())
    j2 = city_to_json(generate_city_dict())
    assert j1 == j2
    # Also matches committed data/city.json byte-for-byte
    from pathlib import Path

    committed = Path("data/city.json").read_text(encoding="utf-8")
    assert j1 == committed


def test_CT2_validators_V1_to_V8_on_committed_city() -> None:
    import json
    from pathlib import Path

    from planner.city.validate_city import validate_city_data

    raw = json.loads(Path("data/city.json").read_text(encoding="utf-8"))
    errors = validate_city_data(raw, check_routing=True)
    assert errors == [], f"City validation failed: {errors}"


def test_CT3_counts_exact() -> None:
    import json
    from pathlib import Path

    from planner.config import TAGS

    raw = json.loads(Path("data/city.json").read_text(encoding="utf-8"))
    assert len(raw["nodes"]) == 150
    assert len(raw["edges"]) == 301
    mode_counts = {"walk": 0, "bus": 0, "metro": 0}
    for e in raw["edges"]:
        mode_counts[e["mode"]] += 1
    assert mode_counts == {"walk": 275, "bus": 21, "metro": 5}
    assert len(raw["spots"]) == 60
    prim_counts = {t: 0 for t in TAGS}
    for s in raw["spots"]:
        prim_counts[s["tags"][0]] += 1
    assert all(c == 10 for c in prim_counts.values())


def test_CT4_loader_round_trip() -> None:
    import json
    from pathlib import Path

    from planner.city.loader import load_city

    raw = json.loads(Path("data/city.json").read_text(encoding="utf-8"))
    city = load_city(Path("data/city.json"))
    assert city.graph.num_nodes() == len(raw["nodes"]) == 150
    assert city.graph.num_edges() == len(raw["edges"]) == 301
    assert len(city.spots) == len(raw["spots"]) == 60
    assert len(city.homes) == 45
    assert len(city.nodeToSpot) == 150


def test_CT5_corrupt_file_loader_raises(tmp_path) -> None:
    import json
    from pathlib import Path

    from planner.city.loader import load_city

    raw = json.loads(Path("data/city.json").read_text(encoding="utf-8"))
    raw["nodes"].pop()  # remove a node
    bad_file = tmp_path / "corrupt_city.json"
    bad_file.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(InvalidInputError):
        load_city(bad_file)

