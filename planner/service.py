"""JSON-ready service layer, Planner context, W2 stub interface, and HTTP error mapping (06)."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol, Sequence

from planner.city.loader import load_city
from planner.city.model import City
from planner.config import DEFAULT_CITY_PATH, ScoreWeights
from planner.errors import (
    ConflictError,
    InvalidInputError,
    ItineraryInfeasible,
    NoPathError,
    NotFoundError,
    PlannerError,
    UnknownNodeError,
    UnknownSpotError,
)
from planner.itinerary import ItineraryStore, apply_ops, build_itinerary_for_city
from planner.recommend import itinerary_candidates, recommend_for_city
from planner.routing import TreeCache, shortest_path_with_cache


class W2Backend(Protocol):
    """Minimal W2 interface required by W3 (06_service_api_integration.md §4)."""

    def get_poll(self, poll_id: str | int) -> Any | None: ...
    def common_slots(self, poll: Any) -> list[tuple[int, int]]: ...
    def save_state(self) -> None: ...


@dataclass
class _StubPoll:
    status: str
    responses: dict[str, dict[str, Any]]
    common: list[tuple[int, int]]


class StubW2Backend:
    """In-memory minimal W2 stub for standalone W3 execution and testing."""

    def __init__(self) -> None:
        self._polls: dict[str, _StubPoll] = {}
        self.save_calls: int = 0

    def add_poll(
        self,
        poll_id: str | int,
        status: str,
        responses: dict[str, dict[str, Any]],
        common_slots: Sequence[tuple[int, int]],
    ) -> None:
        self._polls[str(poll_id)] = _StubPoll(
            status=status,
            responses=responses,
            common=[(s, e) for s, e in common_slots],
        )

    def get_poll(self, poll_id: str | int) -> _StubPoll | None:
        return self._polls.get(str(poll_id))

    def common_slots(self, poll: _StubPoll) -> list[tuple[int, int]]:
        return list(poll.common)

    def save_state(self) -> None:
        self.save_calls += 1


def serialise_map(city: City) -> dict[str, Any]:
    """Build static GET /map JSON payload (edges listed once with from < to)."""
    return {
        "nodes": [{"id": n.id, "x": n.x, "y": n.y, "kind": n.kind} for n in city.nodes],
        "edges": list(city.edges),
        "spots": [
            {
                "id": s.id,
                "nodeId": s.nodeId,
                "name": s.name,
                "tags": list(s.tags),
                "priceLevel": s.priceLevel,
                "opensAt": s.opensAt,
                "closesAt": s.closesAt,
            }
            for s in city.spots
        ],
    }


def _parse_int_param(raw: Any, name: str) -> int:
    if raw is None or isinstance(raw, bool):
        raise InvalidInputError(f"missing or invalid integer query param {name!r}")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if text and (text.isdigit() or (text[0] == "-" and text[1:].isdigit())):
            return int(text)
    raise InvalidInputError(f"query param {name!r} must be an integer, got {raw!r}")


def _poll_field(poll: Any, name: str) -> Any:
    return poll[name] if isinstance(poll, Mapping) else getattr(poll, name)


def error_response(exc: Exception) -> tuple[int, dict[str, Any]]:
    """Map domain exceptions to HTTP status and JSON error envelope (06 §5)."""
    if isinstance(exc, InvalidInputError):
        return 422, {"error": {"code": "invalid_input", "message": str(exc)}}
    if isinstance(exc, UnknownNodeError):
        return 404, {"error": {"code": "unknown_node", "message": str(exc)}}
    if isinstance(exc, UnknownSpotError):
        return 404, {"error": {"code": "unknown_spot", "message": str(exc)}}
    if isinstance(exc, NoPathError):
        return 404, {"error": {"code": "no_path", "message": str(exc)}}
    if isinstance(exc, ItineraryInfeasible):
        return 422, {"error": {"code": "itinerary_infeasible", "message": str(exc)}}
    if isinstance(exc, ConflictError):
        return 409, {"error": {"code": exc.code, "message": str(exc)}}
    if isinstance(exc, NotFoundError):
        return 404, {"error": {"code": exc.code, "message": str(exc)}}
    if isinstance(exc, PlannerError):
        return exc.http_status, {"error": {"code": exc.code, "message": str(exc)}}
    return 500, {"error": {"code": "internal", "message": "internal server error"}}


class Planner:
    """Stateful W3 engine holding immutable City, TreeCache, static map bytes, and ItineraryStore."""

    def __init__(
        self,
        city: City,
        *,
        itinerary_state: Mapping[str, Any] | None = None,
        w2: W2Backend | None = None,
        backing_map: Any | None = None,
        warm_cache: bool = True,
    ) -> None:
        self.city = city
        self.cache = TreeCache(city.adj)
        if warm_cache:
            self.cache.warm(city.homes + [s.nodeId for s in city.spots])
        self._map_payload = serialise_map(city)
        self._map_bytes = json.dumps(
            self._map_payload, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        self._map_etag = f'"{hashlib.sha256(self._map_bytes).hexdigest()[:16]}"'
        self.store = ItineraryStore(backing_map=backing_map)
        if itinerary_state:
            self.store.load_state(itinerary_state, city)
        self.w2: W2Backend = w2 if w2 is not None else StubW2Backend()
        self._patch_lock = threading.Lock()

    # --- Public contract functions (00_README.md §5) ---

    def shortest_path(self, fromNode: int, toNode: int) -> tuple[int, int, list[int]]:
        return shortest_path_with_cache(self.cache, fromNode, toNode)

    def recommend(
        self,
        responses: Mapping[Any, Any],
        commonSlots: Sequence[tuple[int, int]],
        k: int = 3,
        *,
        weights: ScoreWeights = ScoreWeights(),
        budget_rule: str = "min",
        require_full_window: bool = True,
        min_open_overlap_slots: int | None = None,
    ) -> list[dict[str, Any]]:
        recs, _ = recommend_for_city(
            self.city,
            self.cache,
            responses,
            commonSlots,
            k=k,
            weights=weights,
            budget_rule=budget_rule,
            require_full_window=require_full_window,
            min_open_overlap_slots=min_open_overlap_slots,
            allow_empty_window_diagnostics=False,
        )
        return recs

    def recommend_with_diagnostics(
        self,
        responses: Mapping[Any, Any],
        commonSlots: Sequence[tuple[int, int]],
        k: int = 3,
        *,
        weights: ScoreWeights = ScoreWeights(),
        budget_rule: str = "min",
        require_full_window: bool = True,
        min_open_overlap_slots: int | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        return recommend_for_city(
            self.city,
            self.cache,
            responses,
            commonSlots,
            k=k,
            weights=weights,
            budget_rule=budget_rule,
            require_full_window=require_full_window,
            min_open_overlap_slots=min_open_overlap_slots,
            allow_empty_window_diagnostics=True,
        )

    def build_itinerary(
        self,
        spotIds: Sequence[int],
        commonSlots: Sequence[tuple[int, int]],
        homeNodeIds: Sequence[int],
        activities: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        _, itin = build_itinerary_for_city(
            self.city, self.cache, spotIds, commonSlots, homeNodeIds, activities=activities
        )
        return itin

    def dump_state(self) -> dict[str, Any]:
        return self.store.dump_state()

    def load_state(self, state: Mapping[str, Any]) -> None:
        self.store.load_state(state, self.city)

    # --- Route service handlers (06 §3) ---

    def get_map(self) -> tuple[bytes, str]:
        """Return cached JSON bytes and ETag for GET /map."""
        return self._map_bytes, self._map_etag

    def get_route(self, from_raw: Any, to_raw: Any) -> dict[str, Any]:
        """Service handler for GET /routes?from=&to=."""
        u = _parse_int_param(from_raw, "from")
        v = _parse_int_param(to_raw, "to")
        mins, cost_rs, path = self.shortest_path(u, v)
        modes = self.cache.tree(u).modes_to(v)
        return {"minutes": mins, "costRs": cost_rs, "path": path, "modes": modes}

    def get_itinerary(self, poll_id: str) -> dict[str, Any]:
        """Service handler for GET /polls/{id}/itinerary (lazy creation on closed poll)."""
        poll = self.w2.get_poll(poll_id)
        if poll is None:
            raise NotFoundError(f"poll {poll_id!r} not found", code="poll_not_found")
        if _poll_field(poll, "status") != "closed":
            raise ConflictError(f"poll {poll_id!r} is not closed", code="poll_not_closed")

        with self._patch_lock:
            existing = self.store.get(poll_id)
            if existing is not None:
                return existing.to_payload(poll_id)

            responses = _poll_field(poll, "responses")
            common = self.w2.common_slots(poll)
            recs = self.recommend(responses, common, k=3)
            if not recs:
                raise ConflictError("no feasible spot recommendation", code="no_recommendation")

            return self._create_itinerary(poll_id, responses, common, recs[0]["spotId"])

    def plan_around(
        self,
        poll_id: str,
        responses: Mapping[Any, Any],
        commonSlots: Sequence[tuple[int, int]],
        spot_id: int,
    ) -> dict[str, Any]:
        """Create and store an itinerary that begins with the given spot."""
        with self._patch_lock:
            return self._create_itinerary(poll_id, responses, commonSlots, spot_id)

    def _create_itinerary(
        self,
        poll_id: str,
        responses: Mapping[Any, Any],
        common: Sequence[tuple[int, int]],
        top_id: int,
    ) -> dict[str, Any]:
        pool = [top_id] + [i for i in itinerary_candidates(self.city, responses) if i != top_id]
        members = sorted(responses.keys())
        homes = [
            responses[u]["homeNodeId"] if isinstance(responses[u], Mapping) else responses[u].homeNodeId
            for u in members
        ]
        acts = {
            t
            for u in members
            for t in (
                responses[u]["activities"] if isinstance(responses[u], Mapping) else responses[u].activities
            )
        }
        dll, itin = build_itinerary_for_city(
            self.city, self.cache, pool, common, homes, activities=acts
        )
        rec = self.store.put(
            poll_id, dll, (itin["window"][0], itin["window"][1]), homes, itin["warnings"]
        )
        return rec.to_payload(poll_id)

    def patch_itinerary(self, poll_id: str, body: Any) -> dict[str, Any]:
        """Service handler for PATCH /polls/{id}/itinerary (atomic ops + save hook)."""
        if not isinstance(body, Mapping) or "ops" not in body:
            raise InvalidInputError("request body must be an object containing 'ops'")
        with self._patch_lock:
            existing = self.store.get(poll_id)
            if existing is None:
                raise NotFoundError(f"itinerary for poll {poll_id!r} not found", code="itinerary_not_found")
            work, updated = apply_ops(
                self.city,
                self.cache,
                existing.dll,
                body["ops"],
                existing.window,
                existing.homes,
            )
            new_rec = self.store.put(
                poll_id, work, existing.window, existing.homes, updated["warnings"]
            )
            self.w2.save_state()
            return new_rec.to_payload(poll_id)


# --- Module-level default context (06 §2) ---

_DEFAULT_PLANNER: Planner | None = None


def init(
    city_path: str | Path = DEFAULT_CITY_PATH,
    itinerary_state: Mapping[str, Any] | None = None,
    w2: W2Backend | None = None,
    backing_map: Any | None = None,
) -> Planner:
    """Initialise the default module-level Planner from city.json."""
    global _DEFAULT_PLANNER
    city = load_city(city_path)
    _DEFAULT_PLANNER = Planner(
        city, itinerary_state=itinerary_state, w2=w2, backing_map=backing_map
    )
    return _DEFAULT_PLANNER


def get_default_planner() -> Planner:
    """Return the active default Planner, lazily initialising from data/city.json."""
    global _DEFAULT_PLANNER
    if _DEFAULT_PLANNER is None:
        return init()
    return _DEFAULT_PLANNER
