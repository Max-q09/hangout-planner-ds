"""Spot filtering, fairness scoring, TopK ranking, and diagnostics (04_recommendation.md)."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from planner.city.model import City, SpotRec
from planner.config import FARE_PER_HOUR, INF, SLOTS_PER_DAY, ScoreWeights, TAG_TO_BIT
from planner.errors import InvalidInputError, UnknownNodeError
from planner.routing import ShortestPathTree, TreeCache
from structures.min_heap import TopK


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _field(resp: Any, name: str) -> Any:
    if isinstance(resp, Mapping):
        if name not in resp:
            raise InvalidInputError(f"response missing field {name!r}")
        return resp[name]
    if not hasattr(resp, name):
        raise InvalidInputError(f"response missing attribute {name!r}")
    return getattr(resp, name)


def choose_window(common_slots: Sequence[tuple[int, int]]) -> tuple[int, int]:
    """Select longest half-open run [start, end); break ties by earliest start. Time: O(W)."""
    if not common_slots:
        raise InvalidInputError("commonSlots must be non-empty")
    best: tuple[int, int] | None = None
    best_len = -1
    for run in common_slots:
        if not isinstance(run, (tuple, list)) or len(run) != 2:
            raise InvalidInputError(f"invalid slot run {run!r}")
        s, e = run[0], run[1]
        if not (_is_int(s) and _is_int(e)) or not (0 <= s < e <= SLOTS_PER_DAY):
            raise InvalidInputError(f"invalid half-open slot window [{s}, {e})")
        length = e - s
        if length > best_len or (length == best_len and (best is None or s < best[0])):
            best = (s, e)
            best_len = length
    assert best is not None
    return best


def _parse_responses(
    city: City, responses: Mapping[Any, Any]
) -> tuple[list[Any], dict[Any, int], dict[Any, int], dict[Any, int], int]:
    """Validate responses and compute per-member budgets, home nodes, and 6-bit tag masks."""
    if not isinstance(responses, Mapping) or not responses:
        raise InvalidInputError("responses must be a non-empty mapping")
    members = sorted(responses.keys())
    budgets: dict[Any, int] = {}
    homes: dict[Any, int] = {}
    masks: dict[Any, int] = {}
    picked_mask = 0
    for u in members:
        resp = responses[u]
        h = _field(resp, "homeNodeId")
        if not city.graph.has_node(h):
            raise UnknownNodeError(f"unknown homeNodeId {h}")
        b = _field(resp, "budgetMax")
        if not _is_int(b) or b < 0:
            raise InvalidInputError(f"invalid budgetMax {b!r}")
        acts = _field(resp, "activities")
        if not isinstance(acts, (list, tuple, set)):
            raise InvalidInputError(f"invalid activities {acts!r}")
        m = 0
        for tag in acts:
            if tag not in TAG_TO_BIT:
                raise InvalidInputError(f"unknown activity tag {tag!r}")
            m |= TAG_TO_BIT[tag]
        homes[u] = h
        budgets[u] = b
        masks[u] = m
        picked_mask |= m
    return members, homes, budgets, masks, picked_mask


def _budget_of(budgets: list[int], rule: str) -> int:
    if rule == "min":
        return min(budgets)
    if rule == "median":
        s = sorted(budgets)
        return s[(len(s) - 1) // 2]
    raise InvalidInputError(f"invalid budget_rule {rule!r}")


def _open_ok(
    spot: SpotRec,
    ws: int,
    we: int,
    require_full_window: bool,
    min_open_overlap_slots: int | None,
) -> bool:
    if require_full_window:
        return spot.opensAt <= ws and we <= spot.closesAt
    assert min_open_overlap_slots is not None
    overlap = min(we, spot.closesAt) - max(ws, spot.opensAt)
    return overlap >= min_open_overlap_slots


def itinerary_candidates(
    city: City, responses: Mapping[Any, Any], *, budget_rule: str = "min"
) -> list[int]:
    """Spot ids passing tag match and budget filter (not full-window hours). Time: O(S)."""
    members, _, budgets, _, picked_mask = _parse_responses(city, responses)
    min_budget = _budget_of([budgets[u] for u in members], budget_rule)
    return [
        s.id
        for s in sorted(city.spots, key=lambda x: x.id)
        if (s.mask & picked_mask) != 0 and s.priceLevel <= min_budget
    ]


def recommend_for_city(
    city: City,
    cache: TreeCache,
    responses: Mapping[Any, Any],
    commonSlots: Sequence[tuple[int, int]],
    k: int = 3,
    *,
    weights: ScoreWeights = ScoreWeights(),
    budget_rule: str = "min",
    require_full_window: bool = True,
    min_open_overlap_slots: int | None = None,
    allow_empty_window_diagnostics: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run full recommendation pipeline with diagnostics.

    Time: O(n_distinct_homes * (V+E) log E) cold or O(n) warm + O(S*n + S log k + k*n*L).
    """
    if not _is_int(k) or k < 1:
        raise InvalidInputError(f"k must be int >= 1, got {k!r}")
    if not require_full_window:
        if not _is_int(min_open_overlap_slots) or min_open_overlap_slots < 1:
            raise InvalidInputError("min_open_overlap_slots must be int >= 1 when require_full_window=False")

    members, homes, budgets, masks, picked_mask = _parse_responses(city, responses)
    n = len(members)
    min_budget = _budget_of([budgets[u] for u in members], budget_rule)

    if not commonSlots:
        if allow_empty_window_diagnostics:
            return [], {
                "window": [],
                "members": n,
                "minBudget": min_budget,
                "candidatesPerStage": {"all": len(city.spots), "tag": 0, "budget": 0, "hours": 0},
                "reason": "no_common_window",
            }
        raise InvalidInputError("commonSlots must be non-empty")

    ws, we = choose_window(commonSlots)
    all_spots = sorted(city.spots, key=lambda s: s.id)
    tag_cands = [s for s in all_spots if (s.mask & picked_mask) != 0]
    budget_cands = [s for s in tag_cands if s.priceLevel <= min_budget]
    hours_cands = [
        s for s in budget_cands if _open_ok(s, ws, we, require_full_window, min_open_overlap_slots)
    ]

    reason: str | None = None
    if not tag_cands:
        reason = "no_tag_match"
    elif not budget_cands:
        reason = "no_spot_in_budget"
    elif not hours_cands:
        reason = "no_spot_open"

    diagnostics: dict[str, Any] = {
        "window": [ws, we],
        "members": n,
        "minBudget": min_budget,
        "candidatesPerStage": {
            "all": len(all_spots),
            "tag": len(tag_cands),
            "budget": len(budget_cands),
            "hours": len(hours_cands),
        },
        "reason": reason,
    }
    if not hours_cands:
        return [], diagnostics

    # Step 4: deduplicated routing per distinct member home node
    trees: dict[int, ShortestPathTree] = {}
    for h in sorted({homes[u] for u in members}):
        trees[h] = cache.tree(h)

    # Step 5: score & bounded TopK
    top = TopK(k)
    for s in hours_cands:
        ms = [trees[homes[u]].minutes[s.nodeId] for u in members]
        if any(m >= INF for m in ms):
            continue
        interested = sum(1 for u in members if (masks[u] & s.mask) != 0)
        interest_share = interested / n
        budget_fit = 1.0 if min_budget == 0 else 1.0 - (s.priceLevel / min_budget)
        max_m = max(ms)
        spread_m = max_m - min(ms)
        fares = [trees[homes[u]].cost[s.nodeId] for u in members]
        max_f = max(fares)
        spread_f = max_f - min(fares)
        score = (
            weights.interest * interest_share
            + weights.budget * budget_fit
            - weights.max_trip * (max_m / 60.0)
            - weights.spread * (spread_m / 60.0)
            - weights.max_fare * (max_f / FARE_PER_HOUR)
            - weights.fare_spread * (spread_f / FARE_PER_HOUR)
        )
        breakdown = {
            "interestShare": interest_share,
            "budgetFit": budget_fit,
            "maxMinutes": max_m,
            "spreadMinutes": spread_m,
            "maxFareRs": max_f,
            "spreadFareRs": spread_f,
        }
        top.offer((round(score, 9), -s.id), (s, score, breakdown))

    # Step 6: build paths only for top-k winners
    out: list[dict[str, Any]] = []
    for rank, (_, payload) in enumerate(top.results_desc(), start=1):
        s, score, breakdown = payload
        per_user: dict[Any, dict[str, Any]] = {}
        for u in members:
            mins, cost_rs, path = trees[homes[u]].summary(s.nodeId)
            per_user[u] = {"minutes": mins, "costRs": cost_rs, "path": path}
        out.append(
            {
                "spotId": s.id,
                "score": score,
                "rank": rank,
                "perUser": per_user,
                "breakdown": breakdown,
                "window": [ws, we],
            }
        )
    return out, diagnostics
