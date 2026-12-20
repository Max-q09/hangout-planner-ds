"""Workstream 3 public API (pure Python, zero web framework imports)."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

from planner.config import INF, MODES, SLOT_MIN, ScoreWeights, TAGS
from planner.service import Planner, StubW2Backend, get_default_planner, init


def shortest_path(fromNode: int, toNode: int) -> tuple[int, int, list[int]]:
    """Compute (minutes, costRs, path) on the default city graph."""
    return get_default_planner().shortest_path(fromNode, toNode)


def recommend(
    responses: Mapping[Any, Any],
    commonSlots: Sequence[tuple[int, int]],
    k: int = 3,
    *,
    weights: ScoreWeights = ScoreWeights(),
    budget_rule: str = "min",
    require_full_window: bool = True,
    min_open_overlap_slots: int | None = None,
) -> list[dict[str, Any]]:
    """Rank top-k hangout spots for a group on the default city."""
    return get_default_planner().recommend(
        responses,
        commonSlots,
        k=k,
        weights=weights,
        budget_rule=budget_rule,
        require_full_window=require_full_window,
        min_open_overlap_slots=min_open_overlap_slots,
    )


def recommend_with_diagnostics(
    responses: Mapping[Any, Any],
    commonSlots: Sequence[tuple[int, int]],
    k: int = 3,
    *,
    weights: ScoreWeights = ScoreWeights(),
    budget_rule: str = "min",
    require_full_window: bool = True,
    min_open_overlap_slots: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Rank top-k hangout spots along with stage-by-stage Diagnostics."""
    return get_default_planner().recommend_with_diagnostics(
        responses,
        commonSlots,
        k=k,
        weights=weights,
        budget_rule=budget_rule,
        require_full_window=require_full_window,
        min_open_overlap_slots=min_open_overlap_slots,
    )


def build_itinerary(
    spotIds: Sequence[int],
    commonSlots: Sequence[tuple[int, int]],
    homeNodeIds: Sequence[int],
    activities: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Build a 1..4 stop itinerary on the default city."""
    return get_default_planner().build_itinerary(
        spotIds, commonSlots, homeNodeIds, activities=activities
    )


def dump_state() -> dict[str, Any]:
    """Export ItineraryStore state for W2 persistence."""
    return get_default_planner().dump_state()


def load_state(state: Mapping[str, Any]) -> None:
    """Restore ItineraryStore state from W2 persistence."""
    get_default_planner().load_state(state)


__all__ = [
    "INF",
    "MODES",
    "SLOT_MIN",
    "TAGS",
    "ScoreWeights",
    "Planner",
    "StubW2Backend",
    "init",
    "shortest_path",
    "recommend",
    "recommend_with_diagnostics",
    "build_itinerary",
    "dump_state",
    "load_state",
]
