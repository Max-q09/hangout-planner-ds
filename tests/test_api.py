"""Cross-cutting tests X2 (API contract shapes) and X3 (error mapping) per 06 & 07 §6."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api_planner import create_app
from planner.city.loader import build_city_from_dict, load_city
from planner.errors import (
    ConflictError,
    InvalidInputError,
    ItineraryInfeasible,
    NoPathError,
    UnknownNodeError,
    UnknownSpotError,
)
from planner.service import Planner, StubW2Backend, error_response


def _make_client():
    city = load_city()
    w2 = StubW2Backend()
    homes = city.homes[:3]
    responses = {
        "u1": {"activities": ["cafe", "movie"], "budgetMax": 500, "homeNodeId": homes[0]},
        "u2": {"activities": ["cafe", "park"], "budgetMax": 500, "homeNodeId": homes[1]},
        "u3": {"activities": ["food", "cafe"], "budgetMax": 500, "homeNodeId": homes[2]},
    }
    w2.add_poll("closed-1", status="closed", responses=responses, common_slots=[(22, 36)])
    w2.add_poll("open-1", status="open", responses=responses, common_slots=[(22, 36)])
    w2.add_poll(
        "empty-rec",
        status="closed",
        responses={"u1": {"activities": ["movie"], "budgetMax": 10, "homeNodeId": homes[0]}},
        common_slots=[(22, 30)],
    )
    planner = Planner(city, w2=w2)
    app = create_app(planner)
    return TestClient(app), planner, w2


def test_X2_get_map_shape_and_etag() -> None:
    client, _, _ = _make_client()
    r = client.get("/map")
    assert r.status_code == 200
    assert "etag" in r.headers
    body = r.json()
    assert set(body.keys()) == {"nodes", "edges", "spots"}
    assert len(body["nodes"]) == 150
    assert len(body["edges"]) == 301
    assert len(body["spots"]) == 60
    assert set(body["nodes"][0].keys()) == {"id", "x", "y", "kind"}
    assert set(body["edges"][0].keys()) == {"from", "to", "minutes", "costRs", "mode"}
    assert set(body["spots"][0].keys()) == {
        "id", "nodeId", "name", "tags", "priceLevel", "opensAt", "closesAt"
    }
    # All edges sent once with from < to
    assert all(e["from"] < e["to"] for e in body["edges"])


def test_X2_get_routes_shape() -> None:
    client, planner, _ = _make_client()
    a, b = planner.city.homes[0], planner.city.homes[1]
    r = client.get(f"/routes?from={a}&to={b}")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"minutes", "costRs", "path", "modes"}
    assert isinstance(body["minutes"], int) and isinstance(body["costRs"], int)
    assert body["path"][0] == a and body["path"][-1] == b
    assert len(body["modes"]) == len(body["path"]) - 1


def test_X2_get_and_patch_itinerary_and_persistence() -> None:
    client, planner, w2 = _make_client()
    r = client.get("/polls/closed-1/itinerary")
    assert r.status_code == 200
    itin = r.json()
    assert set(itin.keys()) == {"pollId", "stops", "window", "warnings"}
    assert itin["pollId"] == "closed-1"
    assert len(itin["stops"]) >= 2
    for st in itin["stops"]:
        assert set(st.keys()) == {"spotId", "startSlot", "endSlot"}

    # Reorder last stop to front via PATCH and verify persistence hook + dump/load
    first_id = itin["stops"][0]["spotId"]
    last_id = itin["stops"][-1]["spotId"]
    saves_before = w2.save_calls
    r2 = client.patch(
        "/polls/closed-1/itinerary",
        json={"ops": [{"op": "move", "spotId": last_id, "beforeSpotId": first_id}]},
    )
    assert r2.status_code == 200
    patched = r2.json()
    assert patched["stops"][0]["spotId"] == last_id
    assert w2.save_calls == saves_before + 1

    # Simulate refresh: dump state -> fresh Planner -> GET returns persisted order
    dumped = planner.dump_state()
    planner2 = Planner(planner.city, itinerary_state=dumped, w2=w2)
    client2 = TestClient(create_app(planner2))
    r3 = client2.get("/polls/closed-1/itinerary")
    assert r3.status_code == 200
    assert r3.json()["stops"] == patched["stops"]


def test_X3_error_mapping_table_and_routes() -> None:
    # Direct mapping check for every row in 06 §5
    cases = [
        (InvalidInputError("bad"), 422, "invalid_input"),
        (UnknownNodeError("no node"), 404, "unknown_node"),
        (UnknownSpotError("no spot"), 404, "unknown_spot"),
        (NoPathError("no path"), 404, "no_path"),
        (ItineraryInfeasible("infeasible"), 422, "itinerary_infeasible"),
        (ConflictError("conflict"), 409, "conflict"),
        (RuntimeError("boom"), 500, "internal"),
    ]
    for exc, status, code in cases:
        got_status, body = error_response(exc)
        assert got_status == status
        assert body["error"]["code"] == code
        assert "message" in body["error"]

    # Route-level error checks (06 §3)
    client, _, _ = _make_client()

    # /routes missing / non-integer -> 422 invalid_input
    r = client.get("/routes?from=abc&to=1")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"
    r = client.get("/routes?from=1")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"

    # /routes out-of-range node -> 404 unknown_node
    r = client.get("/routes?from=0&to=999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_node"

    # /routes disconnected node -> 404 no_path
    disc = build_city_from_dict(
        {
            "nodes": [
                {"id": 0, "x": 0.0, "y": 0.0, "kind": "home"},
                {"id": 1, "x": 1.0, "y": 0.0, "kind": "home"},
            ],
            "edges": [],
            "spots": [],
        },
        validate=False,
    )
    disc_client = TestClient(create_app(Planner(disc)))
    r = disc_client.get("/routes?from=0&to=1")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_path"

    # GET /polls/{id}/itinerary errors
    r = client.get("/polls/missing/itinerary")
    assert r.status_code == 404 and r.json()["error"]["code"] == "poll_not_found"
    r = client.get("/polls/open-1/itinerary")
    assert r.status_code == 409 and r.json()["error"]["code"] == "poll_not_closed"
    r = client.get("/polls/empty-rec/itinerary")
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_recommendation"

    # PATCH /polls/{id}/itinerary errors
    r = client.patch("/polls/closed-1/itinerary", json={"ops": []})
    assert r.status_code == 404 and r.json()["error"]["code"] == "itinerary_not_found"

    # Create itinerary, then test bad op (422) and removing last stop (409)
    itin = client.get("/polls/closed-1/itinerary").json()
    r = client.patch("/polls/closed-1/itinerary", json={"ops": [{"op": "remove", "spotId": 9999}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"

    remove_all = [{"op": "remove", "spotId": s["spotId"]} for s in itin["stops"]]
    r = client.patch("/polls/closed-1/itinerary", json={"ops": remove_all})
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"


def test_X2_module_public_contract_functions() -> None:
    import planner

    p = planner.init("data/city.json")
    h0, h1 = p.city.homes[0], p.city.homes[1]
    mins, cost, path = planner.shortest_path(h0, h1)
    assert isinstance(mins, int) and isinstance(cost, int) and path[0] == h0 and path[-1] == h1

    responses = {
        "a": {"activities": ["cafe"], "budgetMax": 500, "homeNodeId": h0},
        "b": {"activities": ["cafe", "park"], "budgetMax": 500, "homeNodeId": h1},
    }
    recs = planner.recommend(responses, [(22, 32)], k=3)
    assert len(recs) == 3
    itin = planner.build_itinerary([recs[0]["spotId"]], [(22, 32)], [h0, h1])
    assert itin["stops"][0]["spotId"] == recs[0]["spotId"]
