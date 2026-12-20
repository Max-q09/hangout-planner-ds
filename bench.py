"""Performance benchmarks for W3 (07_test_plan_and_milestones.md §7)."""

from __future__ import annotations

import random
import statistics
import time

from fastapi.testclient import TestClient

from api_planner import create_app
from planner.city.loader import load_city
from planner.config import TAGS
from planner.recommend import recommend_for_city
from planner.routing import TreeCache, dijkstra
from planner.service import Planner, StubW2Backend
from planner.structures.min_heap import TopK


def _pct(samples_ms: list[float], p: float) -> float:
    s = sorted(samples_ms)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def _make_polls(city, count: int = 100, seed: int = 2026) -> list[tuple[dict, list[tuple[int, int]]]]:
    rng = random.Random(seed)
    polls = []
    for _ in range(count):
        homes = rng.sample(city.homes, 4)
        responses = {
            f"u{i}": {
                "activities": rng.sample(TAGS, rng.randint(1, 3)),
                "budgetMax": rng.randrange(250, 801, 50),
                "homeNodeId": h,
            }
            for i, h in enumerate(homes)
        }
        ws = rng.randint(20, 32)
        we = ws + rng.randint(4, 8)
        polls.append((responses, [(ws, we)]))
    return polls


def run_benchmarks() -> None:
    t_total_start = time.perf_counter()
    city = load_city()
    sources = city.homes + [s.nodeId for s in city.spots]  # 105 sources

    # 1. Dijkstra across all 105 sources
    d_times: list[float] = []
    for src in sources:
        t0 = time.perf_counter()
        dijkstra(city.adj, src)
        d_times.append((time.perf_counter() - t0) * 1000.0)

    # 2. TreeCache.warm() for 105 sources
    warm_cache = TreeCache(city.adj)
    t0 = time.perf_counter()
    warm_cache.warm(sources)
    warm_ms = (time.perf_counter() - t0) * 1000.0

    # 3. recommend() cold (4 members, 100 random polls)
    polls = _make_polls(city, count=100, seed=2026)
    cold_times: list[float] = []
    for responses, common in polls:
        fresh_cache = TreeCache(city.adj)
        t0 = time.perf_counter()
        recommend_for_city(city, fresh_cache, responses, common, k=3)
        cold_times.append((time.perf_counter() - t0) * 1000.0)

    # 4. recommend() warm (4 members, 100 random polls)
    warm_times: list[float] = []
    for responses, common in polls:
        t0 = time.perf_counter()
        recommend_for_city(city, warm_cache, responses, common, k=3)
        warm_times.append((time.perf_counter() - t0) * 1000.0)

    # 5. End-to-end routes via TestClient
    w2 = StubW2Backend()
    for i, (responses, common) in enumerate(polls[:20]):
        w2.add_poll(f"p{i}", status="closed", responses=responses, common_slots=common)
    planner = Planner(city, w2=w2)
    app = create_app(planner)

    # Benchmark-local wrapper for GET /polls/{id}/recommendations per 07 §7 (see QUESTIONS.md #1)
    @app.get("/polls/{poll_id}/recommendations")
    def _bench_recs(poll_id: str):
        poll = w2.get_poll(poll_id)
        return planner.recommend(poll.responses, w2.common_slots(poll), k=3)

    client = TestClient(app)
    rec_route_times: list[float] = []
    itin_route_times: list[float] = []
    for i in range(20):
        t0 = time.perf_counter()
        resp = client.get(f"/polls/p{i}/recommendations")
        rec_route_times.append((time.perf_counter() - t0) * 1000.0)
        assert resp.status_code == 200

        t0 = time.perf_counter()
        resp2 = client.get(f"/polls/p{i}/itinerary")
        itin_route_times.append((time.perf_counter() - t0) * 1000.0)
        assert resp2.status_code in (200, 409)

    # 6. TopK(3) vs sorted() microbenchmark on 60 items (2000 iterations)
    rng = random.Random(99)
    datasets = [[(rng.random(), -i) for i in range(60)] for _ in range(2000)]

    t0 = time.perf_counter()
    for ds in datasets:
        tk = TopK(3)
        for key in ds:
            tk.offer(key, key)
        tk.results_desc()
    topk_ms = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    for ds in datasets:
        sorted(ds, reverse=True)[:3]
    sort_ms = (time.perf_counter() - t0) * 1000.0

    total_ms = (time.perf_counter() - t_total_start) * 1000.0

    print("=== Hangout Planner W3 Benchmarks (seeded city: 150 nodes, 301 edges, 60 spots) ===")
    print(
        f"Dijkstra (105 sources)       : mean = {statistics.mean(d_times):.3f} ms, "
        f"max = {max(d_times):.3f} ms"
    )
    print(f"TreeCache.warm (105 sources) : total = {warm_ms:.2f} ms  (target < 1000 ms)")
    print(
        f"recommend() cold (4 members) : p50 = {_pct(cold_times, 50):.3f} ms, "
        f"p95 = {_pct(cold_times, 95):.3f} ms  (target p95 < 50 ms)"
    )
    print(
        f"recommend() warm (4 members) : p50 = {_pct(warm_times, 50):.3f} ms, "
        f"p95 = {_pct(warm_times, 95):.3f} ms"
    )
    print(
        f"GET /polls/{{id}}/recommendations (20 req): "
        f"p50 = {_pct(rec_route_times, 50):.3f} ms, p95 = {_pct(rec_route_times, 95):.3f} ms"
    )
    print(
        f"GET /polls/{{id}}/itinerary       (20 req): "
        f"p50 = {_pct(itin_route_times, 50):.3f} ms, p95 = {_pct(itin_route_times, 95):.3f} ms"
    )
    print(
        f"TopK(3) vs sorted() (2000x60): TopK = {topk_ms:.2f} ms, sorted = {sort_ms:.2f} ms"
    )
    print(f"Benchmark total wall time    : {total_ms:.1f} ms")


if __name__ == "__main__":
    run_benchmarks()
