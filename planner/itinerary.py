"""Itinerary builder, reflow, atomic PATCH ops, and ItineraryStore (05_itinerary_linked_list.md)."""

from __future__ import annotations

import itertools
import math
import threading
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from planner.city.model import City, SpotRec
from planner.config import DEFAULT_STOP_SLOTS, INF, MAX_STOPS, MIN_STOP_SLOTS, SLOT_MIN, TAGS
from planner.errors import ConflictError, InvalidInputError, ItineraryInfeasible, UnknownNodeError
from planner.recommend import choose_window
from planner.routing import TreeCache
from structures.linked_list import DoublyLinkedList


@dataclass
class StopRec:
    """Internal stop record stored inside each DoublyLinkedList node."""

    spotId: int
    nodeId: int
    startSlot: int
    endSlot: int

    @property
    def duration(self) -> int:
        return self.endSlot - self.startSlot

    def copy(self) -> StopRec:
        return StopRec(self.spotId, self.nodeId, self.startSlot, self.endSlot)

    def to_dict(self) -> dict[str, int]:
        return {"spotId": self.spotId, "startSlot": self.startSlot, "endSlot": self.endSlot}


def _arrival_buffer_slots(cache: TreeCache, home_nodes: Sequence[int], node_id: int) -> int:
    max_m = max(cache.tree(h).minutes[node_id] for h in home_nodes)
    if max_m >= INF:
        raise ItineraryInfeasible(f"spot node {node_id} unreachable from a member home")
    return math.ceil(max_m / SLOT_MIN)


def build_itinerary_for_city(
    city: City,
    cache: TreeCache,
    spotIds: Sequence[int],
    commonSlots: Sequence[tuple[int, int]],
    homeNodeIds: Sequence[int],
    activities: Iterable[str] | None = None,
) -> tuple[DoublyLinkedList, dict[str, Any]]:
    """Greedily build a 1..4 stop itinerary backed by a DoublyLinkedList.

    Time: O(H + MAX_STOPS * |pool|).
    """
    if not spotIds:
        raise InvalidInputError("spotIds must be non-empty")
    if len(set(spotIds)) != len(spotIds):
        raise InvalidInputError("spotIds must be unique")
    if not homeNodeIds:
        raise InvalidInputError("homeNodeIds must be non-empty")
    for h in homeNodeIds:
        if not city.graph.has_node(h):
            raise UnknownNodeError(f"unknown homeNodeId {h}")

    ws, we = choose_window(commonSlots)
    spots = [city.spot_by_id(sid) for sid in spotIds]

    if activities is None:
        act_set = {t for s in spots for t in s.tags}
    else:
        act_set = set(activities)
        invalid = [t for t in act_set if t not in TAGS]
        if invalid:
            raise InvalidInputError(f"unknown activities: {invalid}")

    # Step 1: First stop (top spot)
    first = spots[0]
    buf = _arrival_buffer_slots(cache, homeNodeIds, first.nodeId)
    start = max(ws + buf, first.opensAt)
    warnings: list[str] = []
    if start >= we:
        start = ws
        warnings.append("some members cannot arrive at the window start")
    end = start + min(DEFAULT_STOP_SLOTS[first.primary], we - start, first.closesAt - start)
    if end <= start:
        raise ItineraryInfeasible(f"top spot {first.id} cannot fit in window [{ws}, {we})")

    dll = DoublyLinkedList()
    dll.append(StopRec(first.id, first.nodeId, start, end))
    covered = set(first.tags) & act_set
    used_ids = {first.id}
    cursor = end
    cur = first

    # Step 2: Greedy extension
    pool = spots[1:]
    while len(dll) < MAX_STOPS and cursor < we:
        tree = cache.tree(cur.nodeId)
        best: tuple[tuple[int, int], SpotRec, int, int, set[str]] | None = None
        for s in pool:
            if s.id in used_ids:
                continue
            new_tags = set(s.tags) & act_set
            if new_tags <= covered:
                continue
            travel = tree.minutes[s.nodeId]
            if travel >= INF:
                continue
            st = max(cursor + math.ceil(travel / SLOT_MIN), s.opensAt)
            en = st + min(DEFAULT_STOP_SLOTS[s.primary], we - st, s.closesAt - st)
            if en - st < MIN_STOP_SLOTS:
                continue
            key = (travel, s.id)
            if best is None or key < best[0]:
                best = (key, s, st, en, new_tags)
        if best is None:
            break
        _, chosen, st, en, new_tags = best
        dll.append(StopRec(chosen.id, chosen.nodeId, st, en))
        used_ids.add(chosen.id)
        covered |= new_tags
        cursor = en
        cur = chosen

    if len(dll) == 1:
        warnings.append("only one feasible stop")

    payload = {
        "stops": [s.to_dict() for s in dll],
        "window": [ws, we],
        "warnings": warnings,
    }
    return dll, payload


def reflow(
    city: City,
    cache: TreeCache,
    itin_list: DoublyLinkedList,
    ws: int,
    we: int,
    homeNodeIds: Sequence[int],
) -> list[str]:
    """Recompute start/end slots for current list order, keeping durations. Time: O(k)."""
    cursor = ws
    prev: StopRec | None = None
    warnings: list[str] = []
    for stop in itin_list:
        spot = city.spot_by_id(stop.spotId)
        dur = stop.duration
        if prev is None:
            gap = _arrival_buffer_slots(cache, homeNodeIds, spot.nodeId)
        else:
            travel = cache.tree(prev.nodeId).minutes[spot.nodeId]
            gap = math.ceil(travel / SLOT_MIN)
        start = max(cursor + gap, spot.opensAt)
        end = start + dur
        stop.startSlot = start
        stop.endSlot = end
        if end > we:
            warnings.append(f"spot {stop.spotId} runs past the free window")
        if end > spot.closesAt:
            warnings.append(f"spot {stop.spotId} closed at that time")
        cursor = end
        prev = stop
    return warnings


def apply_ops(
    city: City,
    cache: TreeCache,
    itin_list: DoublyLinkedList,
    ops: Sequence[Mapping[str, Any]],
    window: tuple[int, int],
    homeNodeIds: Sequence[int],
) -> tuple[DoublyLinkedList, dict[str, Any]]:
    """Atomically apply move/remove ops on a fresh copy and reflow times. Time: O(|ops| * k)."""
    if not isinstance(ops, Sequence) or isinstance(ops, (str, bytes)):
        raise InvalidInputError("ops must be a list of operations")

    work = DoublyLinkedList()
    for s in itin_list:
        work.append(s.copy())

    for op_rec in ops:
        if not isinstance(op_rec, Mapping):
            raise InvalidInputError("each op must be an object")
        op_type = op_rec.get("op")
        spot_id = op_rec.get("spotId")
        if isinstance(spot_id, bool) or not isinstance(spot_id, int):
            raise InvalidInputError(f"invalid spotId in op: {spot_id!r}")
        node = work.find(lambda s, sid=spot_id: s.spotId == sid)
        if node is None:
            raise InvalidInputError(f"spotId {spot_id} not found in itinerary")

        if op_type == "move":
            before_id = op_rec.get("beforeSpotId")
            if before_id is None:
                target = None
            else:
                if isinstance(before_id, bool) or not isinstance(before_id, int):
                    raise InvalidInputError(f"invalid beforeSpotId: {before_id!r}")
                target = work.find(lambda s, bid=before_id: s.spotId == bid)
                if target is None:
                    raise InvalidInputError(f"beforeSpotId {before_id} not found in itinerary")
            work.move_before(node, target)
        elif op_type == "remove":
            if len(work) == 1:
                raise ConflictError("cannot remove last stop")
            work.remove(node)
        else:
            raise InvalidInputError(f"unknown op type: {op_type!r}")

    ws, we = window
    warnings = reflow(city, cache, work, ws, we, homeNodeIds)
    return work, {
        "stops": [s.to_dict() for s in work],
        "window": [ws, we],
        "warnings": warnings,
    }


def optimal_stop_order_travel(
    cache: TreeCache, stops: Sequence[StopRec], homeNodeIds: Sequence[int]
) -> tuple[int, list[int]]:
    """Exact minimum-travel ordering over <= 4 stops via permutation search. Time: O(k! * k)."""
    if not stops:
        return 0, []
    best_total = INF
    best_order: list[int] = []
    for perm in itertools.permutations(stops):
        total = max(cache.tree(h).minutes[perm[0].nodeId] for h in homeNodeIds)
        for i in range(len(perm) - 1):
            total += cache.tree(perm[i].nodeId).minutes[perm[i + 1].nodeId]
        order = [s.spotId for s in perm]
        if total < best_total or (total == best_total and order < best_order):
            best_total = total
            best_order = order
    return best_total, best_order


@dataclass
class StoredItinerary:
    """Mutable store entry pairing a DoublyLinkedList with its window, homes, and warnings."""

    dll: DoublyLinkedList
    window: tuple[int, int]
    homes: list[int]
    warnings: list[str]

    def to_payload(self, poll_id: str | int) -> dict[str, Any]:
        return {
            "pollId": poll_id,
            "stops": [s.to_dict() for s in self.dll],
            "window": [self.window[0], self.window[1]],
            "warnings": list(self.warnings),
        }


class _DictMap:
    """Temporary 3-method map wrapper matching W2's HashMap interface (05 §B6)."""

    def __init__(self) -> None:
        self._d: dict[str, StoredItinerary] = {}

    def get(self, key: str) -> StoredItinerary | None:
        return self._d.get(key)

    def put(self, key: str, value: StoredItinerary) -> None:
        self._d[key] = value

    def contains(self, key: str) -> bool:
        return key in self._d

    def remove(self, key: str) -> bool:
        return self._d.pop(key, None) is not None

    def keys(self) -> Iterable[str]:
        return list(self._d.keys())


class ItineraryStore:
    """Thread-safe pollId -> StoredItinerary map with JSON persistence hooks (05 §B6, 06 §6)."""

    def __init__(self, backing_map: Any | None = None) -> None:
        self._map = backing_map if backing_map is not None else _DictMap()
        self._keys: list[str] = []
        self._lock = threading.Lock()

    def has(self, poll_id: str | int) -> bool:
        key = str(poll_id)
        with self._lock:
            return self._map.contains(key)

    def get(self, poll_id: str | int) -> StoredItinerary | None:
        key = str(poll_id)
        with self._lock:
            return self._map.get(key) if self._map.contains(key) else None

    def put(
        self,
        poll_id: str | int,
        dll: DoublyLinkedList,
        window: tuple[int, int],
        homes: Sequence[int],
        warnings: Sequence[str],
    ) -> StoredItinerary:
        key = str(poll_id)
        rec = StoredItinerary(dll=dll, window=(window[0], window[1]), homes=list(homes), warnings=list(warnings))
        with self._lock:
            if not self._map.contains(key):
                self._keys.append(key)
            self._map.put(key, rec)
        return rec

    def remove(self, poll_id: str | int) -> None:
        """Forget one itinerary, if there is one."""
        key = str(poll_id)
        with self._lock:
            if self._map.contains(key):
                self._map.remove(key)
                self._keys.remove(key)

    def dump_state(self) -> dict[str, Any]:
        """Serialize all itineraries as ordered stop lists for W2 persistence."""
        with self._lock:
            out: dict[str, Any] = {}
            for key in self._keys:
                rec = self._map.get(key)
                if rec is None:
                    continue
                out[key] = {
                    "stops": [s.to_dict() for s in rec.dll],
                    "window": [rec.window[0], rec.window[1]],
                    "homes": list(rec.homes),
                    "warnings": list(rec.warnings),
                }
            return out

    def load_state(self, state: Mapping[str, Any], city: City) -> None:
        """Rebuild DoublyLinkedLists from persisted state in exact saved order."""
        with self._lock:
            for key, entry in state.items():
                dll = DoublyLinkedList()
                for st in entry["stops"]:
                    spot = city.spot_by_id(st["spotId"])
                    dll.append(StopRec(spot.id, spot.nodeId, st["startSlot"], st["endSlot"]))
                w = entry["window"]
                rec = StoredItinerary(
                    dll=dll,
                    window=(int(w[0]), int(w[1])),
                    homes=[int(h) for h in entry["homes"]],
                    warnings=list(entry.get("warnings", [])),
                )
                if not self._map.contains(str(key)):
                    self._keys.append(str(key))
                self._map.put(str(key), rec)
