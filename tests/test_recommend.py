"""Unit tests RC1-RC15 for recommendation engine (04_recommendation.md & 07 §4)."""

from __future__ import annotations

import random

import pytest

from planner.city.loader import build_city_from_dict, load_city
from planner.config import ScoreWeights, TAGS
from planner.errors import InvalidInputError, UnknownNodeError
from planner.recommend import choose_window, recommend_for_city
from planner.routing import TreeCache


def _line_city(spots_spec: list[dict] | None = None):
    """Line graph nodes 0..6, every adjacent edge 10 min, ₹0, walk (04_recommendation.md §4)."""
    nodes = [
        {"id": 0, "x": 0.0, "y": 0.0, "kind": "home"},
        {"id": 1, "x": 1.0, "y": 0.0, "kind": "home"},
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
    if spots_spec is None:
        spots_spec = [
            {"id": 0, "nodeId": 2, "name": "X", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
            {"id": 1, "nodeId": 3, "name": "Y", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
            {"id": 2, "nodeId": 4, "name": "Z", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
        ]
    return build_city_from_dict({"nodes": nodes, "edges": edges, "spots": spots_spec}, validate=False)


def test_RC1_worked_example_exact() -> None:
    city = _line_city()
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 1},
        "C": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 6},
    }
    recs, diag = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert diag["reason"] is None
    assert [r["spotId"] for r in recs] == [1, 2, 0]  # Y, Z, X
    assert [r["rank"] for r in recs] == [1, 2, 3]
    assert recs[0]["score"] == pytest.approx(2.5000, abs=1e-4)
    assert recs[1]["score"] == pytest.approx(2.0000, abs=1e-4)
    assert recs[2]["score"] == pytest.approx(1.8333, abs=1e-4)
    # Verify perUser minutes match 04 §4 table
    assert {u: d["minutes"] for u, d in recs[0]["perUser"].items()} == {"A": 30, "B": 20, "C": 30}
    assert {u: d["minutes"] for u, d in recs[1]["perUser"].items()} == {"A": 40, "B": 30, "C": 20}
    assert {u: d["minutes"] for u, d in recs[2]["perUser"].items()} == {"A": 20, "B": 10, "C": 40}


def test_RC2_everyone_free_same_picks_same_budget() -> None:
    city = load_city()
    cache = TreeCache(city.adj)
    homes = city.homes[:4]
    responses = {
        f"u{i}": {"activities": ["cafe"], "budgetMax": 500, "homeNodeId": h}
        for i, h in enumerate(homes)
    }
    recs, diag = recommend_for_city(city, cache, responses, [(22, 30)], k=3)
    assert len(recs) == 3
    assert diag["reason"] is None
    assert all(r["breakdown"]["interestShare"] == 1.0 for r in recs)


def test_RC3_nobody_in_budget() -> None:
    city = _line_city()
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["cafe"], "budgetMax": 50, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 400, "homeNodeId": 1},
    }
    recs, diag = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert recs == []
    assert diag["reason"] == "no_spot_in_budget"
    assert diag["candidatesPerStage"]["budget"] == 0


def test_RC4_one_member_very_far_away() -> None:
    city = _line_city()
    cache = TreeCache(city.adj)
    # Cluster at 0, 1 alone prefers X@node 2 (max=20)
    cluster = {
        "A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 1},
    }
    recs_cluster, _ = recommend_for_city(city, cache, cluster, [(20, 28)], k=3)
    assert recs_cluster[0]["spotId"] == 0  # X@2

    # Add far member C@6 -> winner shifts to middle Y@3 with maxMinutes=30 < X's 40
    with_far = dict(cluster, C={"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 6})
    recs_far, _ = recommend_for_city(city, cache, with_far, [(20, 28)], k=3)
    assert recs_far[0]["spotId"] == 1  # Y@3
    x_rec = next(r for r in recs_far if r["spotId"] == 0)
    assert recs_far[0]["breakdown"]["maxMinutes"] < x_rec["breakdown"]["maxMinutes"]


def test_RC5_RC6_200_random_polls_budget_and_window_invariants() -> None:
    city = load_city()
    cache = TreeCache(city.adj)
    cache.warm(city.homes)
    rng = random.Random(77)
    for _ in range(200):
        n_members = rng.randint(2, 5)
        homes = rng.sample(city.homes, n_members)
        responses = {
            f"u{i}": {
                "activities": rng.sample(TAGS, rng.randint(1, 3)),
                "budgetMax": rng.randrange(0, 801, 50),
                "homeNodeId": h,
            }
            for i, h in enumerate(homes)
        }
        ws = rng.randint(16, 36)
        we = rng.randint(ws + 2, min(46, ws + 8))
        min_b = min(r["budgetMax"] for r in responses.values())
        recs, _ = recommend_for_city(city, cache, responses, [(ws, we)], k=3)
        for rec in recs:
            s = city.spot_by_id(rec["spotId"])
            # RC5: price <= min(budgetMax)
            assert s.priceLevel <= min_b
            # RC6: open for full [ws, we)
            assert s.opensAt <= ws and we <= s.closesAt


def test_RC7_fewer_candidates_than_k() -> None:
    spots = [
        {"id": 0, "nodeId": 2, "name": "X", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
        {"id": 1, "nodeId": 3, "name": "Y", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
    ]
    city = _line_city(spots)
    cache = TreeCache(city.adj)
    responses = {"A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0}}
    recs, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=5)
    assert len(recs) == 2


def test_RC8_min_budget_zero() -> None:
    spots = [
        {"id": 0, "nodeId": 2, "name": "FreePark", "tags": ["park"], "priceLevel": 0, "opensAt": 12, "closesAt": 40},
        {"id": 1, "nodeId": 3, "name": "PaidPark", "tags": ["park"], "priceLevel": 20, "opensAt": 12, "closesAt": 40},
    ]
    city = _line_city(spots)
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["park"], "budgetMax": 0, "homeNodeId": 0},
        "B": {"activities": ["park"], "budgetMax": 100, "homeNodeId": 1},
    }
    recs, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert [r["spotId"] for r in recs] == [0]
    assert recs[0]["breakdown"]["budgetFit"] == 1.0


def test_RC9_interest_share_worked_example() -> None:
    # 3 members, spot picked by 2 of them, price 200, minBudget 400, minutes 20/35/50 -> 0.3333
    nodes = [
        {"id": 0, "x": 0.0, "y": 0.0, "kind": "home"},
        {"id": 1, "x": 1.0, "y": 0.0, "kind": "home"},
        {"id": 2, "x": 2.0, "y": 0.0, "kind": "home"},
        {"id": 3, "x": 3.0, "y": 0.0, "kind": "spot"},
    ]
    edges = [
        {"from": 0, "to": 3, "minutes": 20, "costRs": 0, "mode": "walk"},
        {"from": 1, "to": 3, "minutes": 35, "costRs": 0, "mode": "walk"},
        {"from": 2, "to": 3, "minutes": 50, "costRs": 0, "mode": "walk"},
    ]
    spots = [
        {"id": 0, "nodeId": 3, "name": "Spot", "tags": ["food"], "priceLevel": 200, "opensAt": 16, "closesAt": 44}
    ]
    city = build_city_from_dict({"nodes": nodes, "edges": edges, "spots": spots}, validate=False)
    cache = TreeCache(city.adj)
    responses = {
        "u1": {"activities": ["food"], "budgetMax": 400, "homeNodeId": 0},
        "u2": {"activities": ["food"], "budgetMax": 500, "homeNodeId": 1},
        "u3": {"activities": ["movie"], "budgetMax": 600, "homeNodeId": 2},
    }
    recs, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert len(recs) == 1
    assert recs[0]["score"] == pytest.approx(0.3333, abs=1e-4)
    assert recs[0]["breakdown"]["interestShare"] == pytest.approx(2 / 3)
    assert recs[0]["breakdown"]["budgetFit"] == pytest.approx(0.5)
    assert recs[0]["breakdown"]["maxMinutes"] == 50
    assert recs[0]["breakdown"]["spreadMinutes"] == 30


def test_RC10_determinism_and_shuffled_member_order() -> None:
    city = load_city()
    cache = TreeCache(city.adj)
    items = [
        ("zoe", {"activities": ["cafe", "food"], "budgetMax": 400, "homeNodeId": city.homes[0]}),
        ("amy", {"activities": ["cafe", "park"], "budgetMax": 450, "homeNodeId": city.homes[5]}),
        ("max", {"activities": ["food"], "budgetMax": 500, "homeNodeId": city.homes[10]}),
    ]
    r1, _ = recommend_for_city(city, cache, dict(items), [(24, 30)], k=3)
    r2, _ = recommend_for_city(city, cache, dict(items), [(24, 30)], k=3)
    r3, _ = recommend_for_city(city, cache, dict(reversed(items)), [(24, 30)], k=3)
    assert r1 == r2 == r3


def test_RC11_two_members_same_home_single_dijkstra(monkeypatch) -> None:
    import planner.routing as routing_mod

    city = _line_city()
    calls = 0
    orig = routing_mod.dijkstra

    def spy(adj, src):
        nonlocal calls
        calls += 1
        return orig(adj, src)

    monkeypatch.setattr(routing_mod, "dijkstra", spy)
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
    }
    recs, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert calls == 1
    assert set(recs[0]["perUser"].keys()) == {"A", "B"}


def test_RC12_budget_rule_median_vs_min() -> None:
    spots = [
        {"id": 0, "nodeId": 2, "name": "Cheap", "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
        {"id": 1, "nodeId": 3, "name": "Mid", "tags": ["cafe"], "priceLevel": 250, "opensAt": 16, "closesAt": 44},
    ]
    city = _line_city(spots)
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["cafe"], "budgetMax": 150, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 1},
        "C": {"activities": ["cafe"], "budgetMax": 400, "homeNodeId": 6},
    }
    r_min, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3, budget_rule="min")
    r_med, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3, budget_rule="median")
    assert {r["spotId"] for r in r_min} == {0}
    assert {r["spotId"] for r in r_med} == {0, 1}


def test_RC13_custom_weights_change_ranking() -> None:
    # Make X@2 cheaper (₹0) and Y@3 pricier (₹250); with max_trip=0, spread=0, X wins on budgetFit
    spots = [
        {"id": 0, "nodeId": 2, "name": "X", "tags": ["cafe"], "priceLevel": 0, "opensAt": 16, "closesAt": 44},
        {"id": 1, "nodeId": 3, "name": "Y", "tags": ["cafe"], "priceLevel": 250, "opensAt": 16, "closesAt": 44},
    ]
    city = _line_city(spots)
    cache = TreeCache(city.adj)
    responses = {
        "A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
        "B": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 1},
        "C": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 6},
    }
    r_def, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=2)
    r_custom, _ = recommend_for_city(
        city, cache, responses, [(20, 28)], k=2, weights=ScoreWeights(max_trip=0.0, spread=0.0)
    )
    assert r_custom[0]["spotId"] == 0
    assert r_def[0]["score"] != r_custom[0]["score"]


def test_RC14_multi_tag_spot_interest_share() -> None:
    spots = [
        {"id": 0, "nodeId": 3, "name": "CafeFood", "tags": ["cafe", "food"], "priceLevel": 100, "opensAt": 16, "closesAt": 44},
    ]
    city = _line_city(spots)
    cache = TreeCache(city.adj)
    responses = {
        "u1": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0},
        "u2": {"activities": ["food"], "budgetMax": 300, "homeNodeId": 1},
        "u3": {"activities": ["park"], "budgetMax": 300, "homeNodeId": 6},
    }
    recs, _ = recommend_for_city(city, cache, responses, [(20, 28)], k=3)
    assert recs[0]["breakdown"]["interestShare"] == pytest.approx(2 / 3)


def test_RC15_invalid_inputs() -> None:
    city = _line_city()
    cache = TreeCache(city.adj)
    good = {"A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 0}}
    with pytest.raises(InvalidInputError):
        recommend_for_city(city, cache, {}, [(20, 28)], k=3)
    with pytest.raises(InvalidInputError):
        recommend_for_city(city, cache, good, [(20, 28)], k=0)
    with pytest.raises(InvalidInputError):
        recommend_for_city(
            city,
            cache,
            {"A": {"activities": ["bowling"], "budgetMax": 300, "homeNodeId": 0}},
            [(20, 28)],
            k=3,
        )
    with pytest.raises(UnknownNodeError):
        recommend_for_city(
            city,
            cache,
            {"A": {"activities": ["cafe"], "budgetMax": 300, "homeNodeId": 999}},
            [(20, 28)],
            k=3,
        )
    with pytest.raises(InvalidInputError):
        choose_window([])


def _fare_city(fares_to_x: tuple[int, int], fares_to_y: tuple[int, int]):
    """Two homes, two spots, every trip 20 minutes. Only the fares differ."""
    nodes = [
        {"id": 0, "x": 0.0, "y": 0.0, "kind": "home"},
        {"id": 1, "x": 1.0, "y": 0.0, "kind": "home"},
        {"id": 2, "x": 2.0, "y": 0.0, "kind": "spot"},
        {"id": 3, "x": 3.0, "y": 0.0, "kind": "spot"},
    ]
    edges = [
        {"from": home, "to": node, "minutes": 20, "costRs": fares[home], "mode": "bus"}
        for node, fares in ((2, fares_to_x), (3, fares_to_y))
        for home in (0, 1)
    ]
    spots = [
        {"id": i, "nodeId": i + 2, "name": n, "tags": ["cafe"], "priceLevel": 100, "opensAt": 16, "closesAt": 44}
        for i, n in enumerate("XY")
    ]
    return build_city_from_dict({"nodes": nodes, "edges": edges, "spots": spots}, validate=False)


@pytest.mark.parametrize(
    "x, y, winner",
    [
        ((0, 12), (8, 8), 1),  # Same fare for all beats one free ride and one dear one
        ((0, 12), (12, 12), 1),  # even when that means paying more in total
        ((10, 10), (4, 4), 1),  # Equally balanced: cheaper wins
        ((6, 6), (6, 6), 0),
    ],
)
def test_fares_are_balanced(x, y, winner) -> None:
    city = _fare_city(x, y)
    answer = {"activities": ["cafe"], "budgetMax": 200}
    responses = {"A": {**answer, "homeNodeId": 0}, "B": {**answer, "homeNodeId": 1}}
    recs, _ = recommend_for_city(city, TreeCache(city.adj), responses, [(20, 28)], k=2)
    assert recs[0]["spotId"] == winner
    fares = (x, y)[winner]
    assert recs[0]["breakdown"]["maxFareRs"] == max(fares)
    assert recs[0]["breakdown"]["spreadFareRs"] == max(fares) - min(fares)
