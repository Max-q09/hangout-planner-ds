"""Unit tests R1-R8 for Dijkstra routing and TreeCache (03_dijkstra_routing.md & 07 §3)."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from planner.config import INF
from planner.errors import NoPathError, UnknownNodeError
from planner.routing import TreeCache, dijkstra, shortest_path_with_cache
from planner.structures.graph import Graph


def _fixture_03_s9() -> Graph:
    """7-node hand-made graph from 03_dijkstra_routing.md §9 (node 6 isolated)."""
    g = Graph()
    for i in range(7):
        g.add_node(i, float(i), 0.0, "junction")
    edges = [
        (0, 1, 7, 0, "walk"),
        (0, 2, 9, 0, "walk"),
        (0, 2, 9, 10, "bus"),
        (0, 5, 14, 0, "walk"),
        (0, 5, 11, 5, "metro"),
        (1, 2, 10, 0, "walk"),
        (1, 3, 15, 0, "walk"),
        (2, 3, 11, 0, "walk"),
        (2, 5, 2, 0, "walk"),
        (3, 4, 6, 20, "bus"),
        (4, 5, 9, 15, "metro"),
    ]
    for e in edges:
        g.add_edge(*e)
    return g


def test_R1_fixture_table_exact() -> None:
    adj = _fixture_03_s9().freeze()
    tree = dijkstra(adj, 0)
    expected = {
        0: (0, 0, [0]),
        1: (7, 0, [0, 1]),
        2: (9, 0, [0, 2]),
        3: (20, 0, [0, 2, 3]),
        4: (20, 15, [0, 2, 5, 4]),
        5: (11, 0, [0, 2, 5]),
    }
    for node, (mins, cost, path) in expected.items():
        assert tree.reachable(node) is True
        assert tree.summary(node) == (mins, cost, path)
    assert tree.modes_to(0) == []
    assert tree.modes_to(2) == ["walk"]
    assert tree.modes_to(4) == ["walk", "walk", "metro"]
    assert tree.modes_to(5) == ["walk", "walk"]


def test_R2_unreachable_node_6() -> None:
    adj = _fixture_03_s9().freeze()
    cache = TreeCache(adj)
    tree = cache.tree(0)
    assert tree.reachable(6) is False
    assert tree.minutes[6] == INF
    assert tree.cost[6] == INF
    assert tree.path_to(6) == []
    assert tree.modes_to(6) == []
    with pytest.raises(NoPathError):
        shortest_path_with_cache(cache, 0, 6)


def test_R3_shortest_path_self() -> None:
    adj = _fixture_03_s9().freeze()
    cache = TreeCache(adj)
    for a in range(7):
        assert shortest_path_with_cache(cache, a, a) == (0, 0, [a])


def _brute_force_best(adj, src: int, dst: int) -> tuple[int, int]:
    """Exact lexicographic (minutes, cost) simple-path oracle for small graphs (n <= 8)."""
    best = (INF, INF)

    def dfs(u: int, m: int, c: int, visited: int) -> None:
        nonlocal best
        if (m, c) >= best:
            return
        if u == dst:
            best = (m, c)
            return
        for arc in adj[u]:
            bit = 1 << arc.to
            if not (visited & bit):
                dfs(arc.to, m + arc.minutes, c + arc.cost, visited | bit)

    dfs(src, 0, 0, 1 << src)
    return best


def test_R5_oracle_floyd_warshall_and_lex_cost_30_random_graphs() -> None:
    rng = random.Random(2026)
    modes = ("walk", "bus", "metro")
    for _ in range(30):
        n = rng.randint(4, 8)
        g = Graph()
        for i in range(n):
            g.add_node(i, float(i), 0.0, "junction")
        seen: set[tuple[int, int, str]] = set()
        for _ in range(rng.randint(n, n * 3)):
            u, v = rng.randrange(n), rng.randrange(n)
            if u == v:
                continue
            mode = rng.choice(modes)
            key = (min(u, v), max(u, v), mode)
            if key in seen:
                continue
            seen.add(key)
            g.add_edge(u, v, rng.randint(1, 10), rng.randint(0, 20), mode)

        adj = g.freeze()
        # Floyd-Warshall oracle for minutes
        fw = [[INF] * n for _ in range(n)]
        for i in range(n):
            fw[i][i] = 0
            for arc in adj[i]:
                if arc.minutes < fw[i][arc.to]:
                    fw[i][arc.to] = arc.minutes
        for k in range(n):
            for i in range(n):
                for j in range(n):
                    if fw[i][k] + fw[k][j] < fw[i][j]:
                        fw[i][j] = fw[i][k] + fw[k][j]

        for s in range(n):
            t = dijkstra(adj, s)
            for d in range(n):
                assert t.minutes[d] == fw[s][d]
                bf_m, bf_c = _brute_force_best(adj, s, d)
                assert (t.minutes[d], t.cost[d]) == (bf_m, bf_c)


def test_R7_invalid_ids() -> None:
    adj = _fixture_03_s9().freeze()
    cache = TreeCache(adj)
    with pytest.raises(UnknownNodeError):
        dijkstra(adj, -1)
    with pytest.raises(UnknownNodeError):
        dijkstra(adj, 7)
    with pytest.raises(UnknownNodeError):
        shortest_path_with_cache(cache, 0, 99)
    with pytest.raises(UnknownNodeError):
        shortest_path_with_cache(cache, -1, 0)


def test_R8_cache_identity_and_warm_no_recompute(monkeypatch) -> None:
    import planner.routing as routing_mod

    adj = _fixture_03_s9().freeze()
    calls = 0
    orig = routing_mod.dijkstra

    def spy(a, s):
        nonlocal calls
        calls += 1
        return orig(a, s)

    monkeypatch.setattr(routing_mod, "dijkstra", spy)
    cache = TreeCache(adj)
    t1 = cache.tree(0)
    t2 = cache.tree(0)
    assert t1 is t2
    assert calls == 1

    cache.warm([0, 1, 2])
    assert calls == 3
    assert cache.tree(1) is cache.tree(1)
    assert cache.tree(2) is cache.tree(2)
    assert calls == 3


def test_R4_R6_symmetry_and_path_validity_real_city() -> None:
    """R4 & R6 on committed data/city.json (runs once city.json is generated in M4)."""
    city_path = Path("data/city.json")
    if not city_path.exists():
        pytest.skip("data/city.json not yet generated (Milestone 4)")
    from planner.city.loader import load_city

    city = load_city(city_path)
    cache = TreeCache(city.adj)
    rng = random.Random(314)
    n = city.graph.num_nodes()
    for _ in range(200):
        a, b = rng.randrange(n), rng.randrange(n)
        ma, ca, pa = shortest_path_with_cache(cache, a, b)
        mb, cb, pb = shortest_path_with_cache(cache, b, a)
        # R4: symmetry
        assert ma == mb
        assert ca == cb
        # R6: path validity
        assert pa[0] == a and pa[-1] == b
        modes = cache.tree(a).modes_to(b)
        assert len(modes) == len(pa) - 1
        total_m = 0
        total_c = 0
        for u, v, m_str in zip(pa, pa[1:], modes):
            matches = [arc for arc in city.adj[u] if arc.to == v]
            assert matches, f"disconnected hop {u}->{v}"
            # Verify there is an arc with the recorded mode
            mode_matches = [arc for arc in matches if arc.mode == ("walk", "bus", "metro").index(m_str)]
            assert len(mode_matches) == 1
            total_m += mode_matches[0].minutes
            total_c += mode_matches[0].cost
        assert total_m == ma
        assert total_c == ca
