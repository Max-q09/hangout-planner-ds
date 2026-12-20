"""Unit tests L1-L4 (DoublyLinkedList) and IT1-IT9 (Itinerary) per 05 & 07 §5."""

from __future__ import annotations

import math
import random

import pytest

from planner.city.loader import build_city_from_dict, load_city
from planner.config import MAX_STOPS, SLOT_MIN, TAGS
from planner.errors import ConflictError, InvalidInputError, ItineraryInfeasible
from planner.itinerary import (
    ItineraryStore,
    apply_ops,
    build_itinerary_for_city,
    optimal_stop_order_travel,
)
from planner.recommend import itinerary_candidates, recommend_for_city
from planner.routing import TreeCache
from planner.structures.linked_list import DoublyLinkedList


# --- Part A: DoublyLinkedList (L1-L4) ---


def test_L1_2000_random_ops_vs_python_list_model() -> None:
    rng = random.Random(2026)
    dll = DoublyLinkedList()
    model: list[int] = []
    nodes = []

    for step in range(2000):
        op = rng.choice(["append", "prepend", "insert_after", "insert_before", "remove"])
        if op == "append" or (op in ("insert_after", "insert_before", "remove") and not model):
            n = dll.append(step)
            model.append(step)
            nodes.append(n)
        elif op == "prepend":
            n = dll.prepend(step)
            model.insert(0, step)
            nodes.insert(0, n)
        elif op == "insert_after":
            idx = rng.randrange(len(model))
            n = dll.insert_after(nodes[idx], step)
            model.insert(idx + 1, step)
            nodes.insert(idx + 1, n)
        elif op == "insert_before":
            idx = rng.randrange(len(model))
            n = dll.insert_before(nodes[idx], step)
            model.insert(idx, step)
            nodes.insert(idx, n)
        else:
            idx = rng.randrange(len(model))
            removed = dll.remove(nodes.pop(idx))
            assert removed == model.pop(idx)

        assert len(dll) == len(model)
        assert dll.to_list() == model
        assert list(dll.iter_reverse()) == list(reversed(model))
        dll._check()


def test_L2_move_before_all_pairs_on_5_element_list() -> None:
    for i in range(5):
        for j in range(5):
            dll = DoublyLinkedList()
            nodes = [dll.append(x) for x in range(5)]
            model = list(range(5))
            dll.move_before(nodes[i], nodes[j])
            dll._check()
            if i != j:
                val = model.pop(i)
                ins = j if j < i else j - 1
                model.insert(ins, val)
            assert dll.to_list() == model


def test_L3_move_edge_cases() -> None:
    dll = DoublyLinkedList()
    n0, n1, n2 = dll.append(0), dll.append(1), dll.append(2)
    # move to end (target=None)
    dll.move_before(n0, None)
    assert dll.to_list() == [1, 2, 0]
    dll._check()
    # move to self -> no-op
    dll.move_before(n1, n1)
    assert dll.to_list() == [1, 2, 0]
    # move last to end -> no-op
    dll.move_before(n0, None)
    assert dll.to_list() == [1, 2, 0]
    dll._check()


def test_L4_removed_node_reuse_and_sentinel_guards() -> None:
    dll = DoublyLinkedList()
    n0 = dll.append(10)
    n1 = dll.append(20)
    assert dll.remove(n0) == 10
    assert n0.prev is None and n0.next is None
    with pytest.raises(InvalidInputError):
        dll.remove(n0)
    with pytest.raises(InvalidInputError):
        dll.insert_after(n0, 30)
    with pytest.raises(InvalidInputError):
        dll.move_before(n0, n1)
    with pytest.raises(InvalidInputError):
        dll.move_before(dll.head, n1)
    with pytest.raises(InvalidInputError):
        dll.remove(dll.tail)


# --- Part B: Itinerary (IT1-IT9) ---


def _line_city_05_b4():
    """Line city from 05_itinerary_linked_list.md §B4 (edges 10 min, spots 10/11/12)."""
    nodes = [
        {"id": 0, "x": 0.0, "y": 0.0, "kind": "home"},
        {"id": 1, "x": 1.0, "y": 0.0, "kind": "junction"},
        {"id": 2, "x": 2.0, "y": 0.0, "kind": "spot"},
        {"id": 3, "x": 3.0, "y": 0.0, "kind": "spot"},
        {"id": 4, "x": 4.0, "y": 0.0, "kind": "spot"},
        {"id": 5, "x": 5.0, "y": 0.0, "kind": "junction"},
        {"id": 6, "x": 6.0, "y": 0.0, "kind": "home"},
    ]
    edges = [
        {"from": i, "to": i + 1, "minutes": 10, "costRs": 0, "mode": "walk"}
        for i in range(6)
    ]
    spots = [
        {"id": 10, "nodeId": 3, "name": "Cafe10", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
        {"id": 11, "nodeId": 4, "name": "Movie11", "tags": ["movie"], "priceLevel": 250, "opensAt": 24, "closesAt": 48},
        {"id": 12, "nodeId": 2, "name": "Park12", "tags": ["park"], "priceLevel": 0, "opensAt": 12, "closesAt": 40},
    ]
    return build_city_from_dict({"nodes": nodes, "edges": edges, "spots": spots}, validate=False)


def test_IT1_worked_example_exact() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    dll, itin = build_itinerary_for_city(
        city,
        cache,
        spotIds=[10, 11, 12],
        commonSlots=[(20, 40)],
        homeNodeIds=[0, 6],
        activities=["cafe", "movie", "park"],
    )
    dll._check()
    got = [(s["spotId"], s["startSlot"], s["endSlot"]) for s in itin["stops"]]
    assert got == [(10, 21, 23), (11, 24, 28), (12, 29, 32)]
    assert itin["warnings"] == []
    assert itin["window"] == [20, 40]


def test_IT2_200_random_itineraries_invariants() -> None:
    city = load_city()
    cache = TreeCache(city.adj)
    cache.warm(city.homes + [s.nodeId for s in city.spots])
    rng = random.Random(101)
    built = 0
    attempts = 0
    while built < 200 and attempts < 600:
        attempts += 1
        homes = rng.sample(city.homes, rng.randint(2, 4))
        responses = {
            f"u{i}": {
                "activities": rng.sample(TAGS, rng.randint(2, 4)),
                "budgetMax": rng.randrange(300, 801, 50),
                "homeNodeId": h,
            }
            for i, h in enumerate(homes)
        }
        ws = rng.randint(18, 30)
        we = rng.randint(ws + 6, min(46, ws + 16))
        recs, _ = recommend_for_city(city, cache, responses, [(ws, we)], k=3)
        if not recs:
            continue
        top_id = recs[0]["spotId"]
        pool = [top_id] + [i for i in itinerary_candidates(city, responses) if i != top_id]
        acts = {t for r in responses.values() for t in r["activities"]}
        dll, itin = build_itinerary_for_city(city, cache, pool, [(ws, we)], homes, activities=acts)
        dll._check()
        stops = itin["stops"]
        assert 1 <= len(stops) <= MAX_STOPS
        assert stops[0]["spotId"] == top_id
        for idx, st in enumerate(stops):
            sp = city.spot_by_id(st["spotId"])
            assert ws <= st["startSlot"] < st["endSlot"] <= we
            assert sp.opensAt <= st["startSlot"] and st["endSlot"] <= sp.closesAt
            if idx > 0:
                prev_sp = city.spot_by_id(stops[idx - 1]["spotId"])
                travel = cache.tree(prev_sp.nodeId).minutes[sp.nodeId]
                assert st["startSlot"] >= stops[idx - 1]["endSlot"] + math.ceil(travel / SLOT_MIN)
        built += 1
    assert built == 200


def test_IT3_window_shorter_than_buffer_warns() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    # Home 0 -> spot 10@node 3 is 30 min = 1 slot; window [20, 21) has buffer 1 so ws+buffer == we
    _, itin = build_itinerary_for_city(
        city, cache, spotIds=[10], commonSlots=[(20, 21)], homeNodeIds=[0]
    )
    assert itin["stops"][0]["startSlot"] == 20
    assert any("cannot arrive" in w for w in itin["warnings"])


def test_IT4_empty_pool_single_stop_with_warning() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    _, itin = build_itinerary_for_city(
        city, cache, spotIds=[10], commonSlots=[(20, 30)], homeNodeIds=[0]
    )
    assert len(itin["stops"]) == 1
    assert "only one feasible stop" in itin["warnings"]


def test_IT5_patch_move_then_remove_and_closes_warning() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    dll, _ = build_itinerary_for_city(
        city,
        cache,
        spotIds=[10, 11, 12],
        commonSlots=[(20, 40)],
        homeNodeIds=[0, 6],
        activities=["cafe", "movie", "park"],
    )
    # Move park (12) before cafe (10), then remove movie (11)
    work, updated = apply_ops(
        city,
        cache,
        dll,
        ops=[
            {"op": "move", "spotId": 12, "beforeSpotId": 10},
            {"op": "remove", "spotId": 11},
        ],
        window=(20, 40),
        homeNodeIds=[0, 6],
    )
    work._check()
    assert [s["spotId"] for s in updated["stops"]] == [12, 10]
    # Park12 @node 2: homes 0(20m), 6(40m) -> max=40m -> buffer=2 -> start=22, dur=3 -> [22, 25)
    # Cafe10 @node 3: from node 2 is 10m -> gap=1 -> start=26, dur=2 -> [26, 28)
    assert [(s["spotId"], s["startSlot"], s["endSlot"]) for s in updated["stops"]] == [
        (12, 22, 25),
        (10, 26, 28),
    ]

    # Force a closesAt violation via tight late window -> warning, NOT error
    _, late_itin = apply_ops(
        city,
        cache,
        work,
        ops=[{"op": "move", "spotId": 12, "beforeSpotId": None}],
        window=(37, 45),
        homeNodeIds=[0, 6],
    )
    assert any("closed at that time" in w for w in late_itin["warnings"])


def test_IT6_patch_bad_op_in_middle_atomic_no_change() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    dll, orig = build_itinerary_for_city(
        city, cache, [10, 11, 12], [(20, 40)], [0, 6], activities=["cafe", "movie", "park"]
    )
    store = ItineraryStore()
    store.put("p1", dll, (20, 40), [0, 6], orig["warnings"])
    before = [s.to_dict() for s in store.get("p1").dll]

    with pytest.raises(InvalidInputError):
        apply_ops(
            city,
            cache,
            store.get("p1").dll,
            ops=[
                {"op": "move", "spotId": 12, "beforeSpotId": 10},
                {"op": "remove", "spotId": 999},  # bad op in the middle
            ],
            window=(20, 40),
            homeNodeIds=[0, 6],
        )
    after = [s.to_dict() for s in store.get("p1").dll]
    assert after == before


def test_IT7_remove_last_stop_conflict() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    dll, _ = build_itinerary_for_city(city, cache, [10], [(20, 30)], [0])
    with pytest.raises(ConflictError):
        apply_ops(city, cache, dll, [{"op": "remove", "spotId": 10}], (20, 30), [0])


def test_IT8_dump_and_load_state_round_trip() -> None:
    city = _line_city_05_b4()
    cache = TreeCache(city.adj)
    dll, orig = build_itinerary_for_city(
        city, cache, [10, 11, 12], [(20, 40)], [0, 6], activities=["cafe", "movie", "park"]
    )
    # Reorder so non-default order is persisted
    work, updated = apply_ops(
        city, cache, dll, [{"op": "move", "spotId": 12, "beforeSpotId": 10}], (20, 40), [0, 6]
    )
    store1 = ItineraryStore()
    store1.put("poll-1", work, (20, 40), [0, 6], updated["warnings"])
    dumped = store1.dump_state()

    store2 = ItineraryStore()
    store2.load_state(dumped, city)
    rec = store2.get("poll-1")
    rec.dll._check()
    assert [s.to_dict() for s in rec.dll] == updated["stops"]
    assert rec.window == (20, 40)
    assert rec.homes == [0, 6]


def test_IT9_optimal_order_le_greedy_travel() -> None:
    city = load_city()
    cache = TreeCache(city.adj)
    cache.warm(city.homes + [s.nodeId for s in city.spots])
    rng = random.Random(55)
    for _ in range(30):
        homes = rng.sample(city.homes, 3)
        pool = rng.sample([s.id for s in city.spots], 15)
        try:
            dll, _ = build_itinerary_for_city(city, cache, pool, [(22, 38)], homes)
        except ItineraryInfeasible:
            continue
        stops = dll.to_list()
        if len(stops) < 2:
            continue
        greedy_travel = max(cache.tree(h).minutes[stops[0].nodeId] for h in homes) + sum(
            cache.tree(stops[i].nodeId).minutes[stops[i + 1].nodeId] for i in range(len(stops) - 1)
        )
        opt_travel, _ = optimal_stop_order_travel(cache, stops, homes)
        assert opt_travel <= greedy_travel
