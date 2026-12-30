"""Adapt the two submitted W3 engines without mixing city IDs or editing either package."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from structures import HashMap, HashSet

from .availability import windows_of
from .errors import ConflictError, InvalidInputError, W3Required

ROOT = Path(__file__).resolve().parents[1]
HAS_PLANNER = (ROOT / "planner/service.py").is_file()
HAS_ALTERNATE = (ROOT / "backend/w3/recommendation.py").is_file()


def selected_mode():
    return os.getenv("W3_ENGINE", "planner" if HAS_PLANNER else "stub")


AREAS = (
    ("Yeshwanthpur", "Malleshwaram", "Hebbal", "Kalyan Nagar", "KR Puram"),
    ("Vijayanagar", "Rajajinagar", "Shivajinagar", "Indiranagar", "Whitefield"),
    ("Kengeri", "Basavanagudi", "Richmond Town", "Domlur", "Marathahalli"),
    ("RR Nagar", "Banashankari", "Jayanagar", "Koramangala", "Bellandur"),
    ("Uttarahalli", "JP Nagar", "BTM Layout", "HSR Layout", "Electronic City"),
)


class PlannerPolls:
    """A poll as the planner should see it: only the people and hours the plan is for."""

    def __init__(self, repo):
        self.repo = repo
        self.save_state = repo.save_state

    def get_poll(self, poll_id):
        poll = self.repo.get_poll(poll_id)
        return poll and SimpleNamespace(
            status=poll.status, responses=poll.coming, windows=windows_of(poll)
        )

    def common_slots(self, poll):
        return poll.windows


class Engine:
    def __init__(self, mode, repo):
        self.mode = mode
        if mode == "stub":
            from . import stub

            self.ranking = stub
            raw = stub.city()
        elif mode == "planner":
            from planner.city.loader import load_city
            from planner.service import Planner, serialise_map
            from structures.graph import HashMapStore

            city = load_city(ROOT / "data/city.json", store=HashMapStore(HashMap()))
            self.planner = Planner(city, w2=PlannerPolls(repo), backing_map=HashMap())
            raw = serialise_map(city)
        elif mode == "alternate":
            from backend.w3 import graph, recommendation

            self.graph, self.ranking = graph, recommendation
            raw = deepcopy(graph.CITY)
        else:
            raise ValueError("W3_ENGINE must be planner, alternate or stub")
        # A teammate can regenerate a different city under the same engine name.
        # IDs are meaningful only for that particular node, spot and edge layout.
        layout = json.dumps(raw, sort_keys=True, separators=(",", ":"))
        self.city_id = sha256(layout.encode("utf8")).hexdigest()
        self.load({})
        # Both city generators use a 15 x 10 row-major synthetic grid.
        raw["city"] = "Bengaluru"
        raw["synthetic"] = True
        raw["timeZone"] = "Asia/Kolkata"
        self.homes, self.spots, self.tags = HashSet(), HashMap(), HashMap()
        for node in raw["nodes"]:
            row, col = divmod(node["id"], 15)
            if mode != "stub":
                node["area"] = AREAS[row // 2][col // 3]
            elif node["kind"] == "spot":
                node["area"] = ("Cubbon Park", "Jayanagar", "Koramangala")[node["x"]]
            else:
                node["area"] = AREAS[node["y"] + 1][node["x"] + 1]
            if node["kind"] == "home":
                self.homes.add(node["id"])
        for spot in raw["spots"]:
            area = raw["nodes"][spot["nodeId"]]["area"]
            spot["area"] = area
            spot["displayName"] = f"{spot['name']} · {area}"
            self.spots.put(spot["id"], spot)
            for tag in spot["tags"]:
                if tag not in self.tags:
                    self.tags.put(tag, HashSet())
                self.tags[tag].add(spot["id"])
        self.map = raw

    def load(self, state):
        if self.mode == "stub":
            return
        if self.mode == "planner":
            from planner.itinerary import ItineraryStore

            self.planner.store = ItineraryStore(backing_map=HashMap())
            self.planner.load_state(state)
        else:
            from backend.w3 import Itineraries

            self.index = HashMap()
            for key, value in state.items():
                self.index.put(key, value)
            self.plans = Itineraries(self.index)

    def dump(self):
        if self.mode == "stub":
            return {}
        if self.mode == "planner":
            return self.planner.dump_state()
        return dict(self.index.items())

    def route(self, source, target):
        if self.mode == "stub":
            raise W3Required("Routing requires a W3 engine")
        if self.mode == "planner":
            return self.planner.get_route(source, target)
        try:
            minutes, cost, path = self.graph.shortest_path(source, target)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        return {"minutes": minutes, "costRs": cost, "path": path}

    def best(self, responses, windows, k=3):
        """The top places for these answers."""
        if self.mode == "planner":
            return self.planner.recommend(responses, windows, k=k) if windows else []
        answers = HashMap()
        for uid, answer in responses.items():
            answers.put(uid, answer.model_dump())
        return self.ranking.recommend(answers, windows, k)

    def fits(self, responses, window):
        """Whether any place suits these people for this window."""
        return bool(self.best(responses, [window], 1))

    def forget(self, poll_id):
        """Drop an itinerary whose poll is taking answers again."""
        if self.mode == "planner":
            self.planner.store.remove(poll_id)
        elif self.mode == "alternate":
            self.index.remove(poll_id)

    def rank(self, poll):
        windows, responses = windows_of(poll), poll.coming
        results = self.best(responses, windows)
        if self.mode == "planner":
            if results:
                diag = {
                    "window": results[0]["window"],
                    "members": len(responses),
                    "minBudget": min(a.budgetMax for a in responses.values()),
                    "reason": None,
                }
            else:
                _, diag = self.planner.recommend_with_diagnostics(responses, windows)
        else:
            diag = {
                "reason": None
                if results
                else ("no_common_window" if not windows else "no_matching_spot"),
                "minBudget": min(a.budgetMax for a in responses.values()),
            }
        if self.mode == "stub":
            diag["stub"] = True
        for rank, rec in enumerate(results, start=1):
            rec["rank"] = rank
            rec["spot"] = self.spots[rec["spotId"]]
        return {"recommendations": results, "diagnostics": diag}

    def prepare(self, key, responses, windows, spot_id):
        """Create the itinerary that begins with this place. Reads must never undo an edit."""
        if self.mode == "planner":
            self.planner.plan_around(key, responses, windows, spot_id)
        elif self.mode == "alternate":
            others = [r["spotId"] for r in self.best(responses, windows)]
            self.plans.create(
                key,
                [spot_id, *(i for i in others if i != spot_id)],
                windows,
                [r.homeNodeId for r in responses.values()],
            )

    def draft(self, responses, window, spot_id):
        """The stops a plan would have, without keeping it."""
        if self.mode == "stub":
            return []
        self.prepare("draft", responses, [window], spot_id)
        try:
            if self.mode == "planner":
                return self.planner.store.get("draft").to_payload("draft")["stops"]
            return self.plans.get("draft")["stops"]
        finally:
            self.forget("draft")

    def itinerary(self, poll):
        if self.mode == "stub":
            raise W3Required("Itineraries require a W3 engine")
        key = poll.id
        if self.mode == "planner":
            plan = self.planner.store.get(key)
            if plan is not None:
                return plan.to_payload(key)
        elif key in self.index:
            return self.plans.get(key)
        raise ConflictError(
            "No feasible itinerary for this poll", code="no_recommendation"
        )

    def edit(self, poll, ops):
        self.itinerary(poll)
        if self.mode == "planner":
            return self.planner.patch_itinerary(poll.id, {"ops": ops})
        try:
            for op in ops:
                stops = self.plans.get(poll.id)["stops"]
                if not any(s["spotId"] == op["spotId"] for s in stops):
                    raise InvalidInputError("Unknown itinerary stop")
                if op["op"] == "remove" and len(stops) == 1:
                    raise ConflictError("Cannot remove the last stop")
                change = "move_before" if op["op"] == "move" else "remove"
                self.plans.edit(poll.id, change, op["spotId"], op.get("beforeSpotId"))
            return self.plans.get(poll.id)
        except (KeyError, ValueError) as exc:
            raise InvalidInputError(str(exc)) from exc
