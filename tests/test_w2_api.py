from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from w2.api import create_app
from w2.demo import example_answer, invite, run, vote_in
from w2.engines import HAS_ALTERNATE, HAS_PLANNER
from w2.repository import Repository
from w2.seed import populate

MODES = (
    ["stub"]
    + (["planner"] if HAS_PLANNER else [])
    + (["alternate"] if HAS_ALTERNATE else [])
)
START = "/groups/g1/polls"
POLL = "/polls/p1"
CHAT = "/groups/g1/messages"
ANS = POLL + "/responses"
CLOSE = POLL + "/close"
PLAN = POLL + "/itinerary"
RANK = POLL + "/recommendations"
DAY = {"date": "2027-01-02"}


@pytest.fixture(params=MODES)
def api(request, tmp_path):
    with TestClient(create_app(tmp_path / "state.json", request.param)) as c:
        people = populate(c.app.state.repo)
        headers = [{"Authorization": "Bearer " + key} for _, key in people]
        c.headers.update(headers[0])
        yield c, headers


def complete(c, h, overrides=None):
    assert c.post(START, json=DAY).status_code == 201
    for i in range(4):
        answer = example_answer(i)
        if overrides:
            answer.update(overrides[i])
        assert c.post(ANS, headers=h[i], json=answer).status_code == 200
    result = c.post(CLOSE)
    assert result.status_code == 200, result.text
    return vote_in(c, h[:4], "p1")


@pytest.mark.parametrize("mode", MODES)
def test_acceptance(mode, tmp_path):
    run(tmp_path / "state", mode)


def test_users_groups(api):
    c, _h = api
    assert c.get("/groups", headers={"Authorization": "Bearer nope"}).status_code == 401
    data = c.get("/map").json()
    assert data["city"] == "Bengaluru" and data["synthetic"]
    home = next(n["id"] for n in data["nodes"] if n["kind"] == "home")
    nonhome = next(n["id"] for n in data["nodes"] if n["kind"] != "home")
    assert (
        c.post("/users", json={"username": "bob", "homeNodeId": nonhome, "password": "longenough"}).status_code
        == 422
    )
    u = c.post("/users", json={"username": "Bob", "homeNodeId": home, "password": "longenough"}).json()
    assert u["token"] not in c.app.state.repo.path.read_text(encoding="utf8")
    assert (
        c.post("/users", json={"username": "BOB", "homeNodeId": home, "password": "longenough"}).status_code
        == 409
    )
    assert len(c.get("/groups").json()) == 1
    g = c.post("/groups", json={"name": "RVCE"}).json()
    bob = {"Authorization": "Bearer " + u["token"]}
    assert c.post("/asks", json={"username": "missing", "groupId": g["id"]}).status_code == 404
    assert invite(c, _h[0], bob, "bob", g["id"])["memberIds"] == ["u1", "u13"]
    assert c.post("/asks", json={"username": "Bob", "groupId": g["id"]}).status_code == 409
    assert (
        c.get("/users/me", headers={"Authorization": "Bearer " + u["token"]}).json()[
            "username"
        ]
        == "Bob"
    )
    assert len(c.get("/groups").json()) == 2


def test_chat_cursor_and_permissions(api):
    c, h = api
    assert c.get(CHAT, headers=h[4]).status_code == 403
    assert c.post(CHAT, json={"text": "no"}, headers=h[4]).status_code == 403
    assert c.post(CHAT, json={"text": "   "}).status_code == 422
    assert c.post(CHAT, json={"text": "hi", "senderId": "u9"}).status_code == 422
    assert c.get(CHAT + "?before=g2-m1").status_code == 422
    for i in range(30):
        c.post(CHAT, json={"text": f"ಬೆಂಗಳೂರು {i}"}, headers=h[2]).raise_for_status()
    recent = c.get(CHAT).json()
    assert len(recent["messages"]) == 30
    assert recent["messages"][-1]["senderId"] == "u3"
    assert recent["messages"][-1]["text"] == "ಬೆಂಗಳೂರು 29"
    old = c.get(CHAT, params={"before": recent["nextBefore"]}).json()
    assert len(old["messages"]) == 3 and old["nextBefore"] is None


def test_open_permissions_and_replacement(api):
    c, h = api
    assert c.post(START, json={"date": "2027-02-29"}).status_code == 422
    c.post(START, json=DAY).raise_for_status()
    assert c.post(START, json=DAY).status_code == 409
    assert c.post(CLOSE, headers=h[2]).status_code == 403
    assert c.post(CLOSE).status_code == 409
    assert c.get(RANK).status_code == 409
    assert c.get(PLAN).status_code == 409
    assert c.post(ANS, json=example_answer(0), headers=h[4]).status_code == 403
    for i in range(2):
        r = c.post(ANS, json=example_answer(i)).json()
        assert r["answeredIds"] == ["u1"] and len(r["pendingIds"]) == 3
        assert r["myResponse"]["budgetMax"] == example_answer(i)["budgetMax"]
    other = c.get(POLL, headers=h[2]).json()
    assert other["myResponse"] is None and "responses" not in other


def test_validation(api):
    c, _ = api
    c.post(START, json=DAY).raise_for_status()
    for val in [
        {"slots": True},
        {"slots": -1},
        {"slots": 1 << 48},
        {"slots": "12"},
        {"budgetMax": -1},
        {"budgetMax": 12.5},
        {"activities": []},
        {"activities": ["cars"]},
        {"activities": ["food", "food"]},
        {"homeNodeId": 151},
        {"userId": "u2"},
    ]:
        r = c.post(ANS, json={**example_answer(0), **val})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"
    assert c.get(POLL).json()["answeredIds"] == []


def test_fallback_and_no_slots(api):
    c, h = api
    result = complete(c, h, [{"slots": v} for v in (3, 3, 1, 2)])
    assert result["commonSlots"] == []
    assert result["fallback"] == {"startSlot": 0, "endSlot": 1, "availableCount": 3}
    assert c.get(RANK).json()["recommendations"] == []
    assert c.get(PLAN).status_code == (
        501 if c.app.state.repo.engine.mode == "stub" else 409
    )
    assert c.post(ANS, json=example_answer(1)).status_code == 409
    assert c.post(CLOSE).status_code == 409
    c.post(START, json=DAY).raise_for_status()
    for header in h[:4]:
        c.post(
            "/polls/p2/responses",
            headers=header,
            json={**example_answer(0), "slots": 0},
        ).raise_for_status()
    assert c.post("/polls/p2/close").json()["fallback"] is None


def test_zero_budget(api):
    c, h = api
    complete(c, h, [{"activities": ["movie"], "budgetMax": 0}] * 4)
    assert c.get(RANK).json()["recommendations"] == []


def test_member_leaves(api):
    c, h = api
    c.post(START, json=DAY).raise_for_status()
    c.post(ANS, json=example_answer(0)).raise_for_status()
    assert c.delete("/groups/g1/members/me").status_code == 204
    assert c.get(CHAT).status_code == 403
    poll = c.get(POLL, headers=h[1]).json()
    assert poll["createdBy"] == "u2" and poll["answeredIds"] == []
    for i in (1, 2, 3):
        c.post(ANS, json=example_answer(i), headers=h[i]).raise_for_status()
    assert c.post(CLOSE, headers=h[1]).status_code == 200
    assert c.get(RANK).status_code == 403


def test_plan_permissions_and_rollback(api):
    c, h = api
    complete(c, h)
    if c.app.state.repo.engine.mode == "stub":
        assert c.get(PLAN).status_code == 501
        assert c.get(PLAN, headers=h[5]).status_code == 403
        assert c.get(RANK, headers=h[5]).status_code == 403
        return
    before = c.get(PLAN).json()
    first = before["stops"][0]["spotId"]
    change = {"op": "remove", "spotId": first}
    assert c.patch(PLAN, json=change, headers=h[1]).status_code == 403
    assert c.get(PLAN, headers=h[5]).status_code == 403
    bad = {"ops": [change, {"op": "remove", "spotId": 999}]}
    assert c.patch(PLAN, json=bad).status_code == 422
    assert c.get(PLAN).json() == before
    assert len(c.patch(PLAN, json=change).json()["stops"]) == len(before["stops"]) - 1
    invite(c, h[0], h[4], "ishan", "g1")
    assert c.get(RANK, headers=h[4]).status_code == 403
    assert c.get(START, headers=h[4]).json() == []


def test_disk_error(api, monkeypatch):
    c, h = api
    complete(c, h)
    live = c.app.state.repo.engine.mode != "stub"
    previous = c.get(PLAN).json()
    chat = c.get(CHAT).json()
    path = c.app.state.repo.path
    data = path.read_bytes()

    def full(*_):
        raise OSError("disk full")

    with monkeypatch.context() as m:
        m.setattr("w2.storage.os.replace", full)
        if live:
            assert (
                c.patch(
                    PLAN,
                    json={"op": "remove", "spotId": previous["stops"][0]["spotId"]},
                ).status_code
                == 503
            )
        assert c.post(CHAT, json={"text": "unsaved"}).status_code == 503
    assert c.get(PLAN).json() == previous
    assert c.get(CHAT).json() == chat
    assert path.read_bytes() == data and len(list(path.parent.iterdir())) == 1


def test_concurrent_requests(api):
    c, h = api
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(
            pool.map(lambda _: c.post(START, json=DAY).status_code, range(8))
        )
        assert sorted(responses) == [201] + [409] * 7
        answers = list(
            pool.map(
                lambda i: c.post(ANS, json=example_answer(i), headers=h[i]), range(4)
            )
        )
        assert all(r.is_success for r in answers)
        results = list(pool.map(lambda _: c.post(CLOSE).status_code, range(5)))
        assert sorted(results) == [200] + [409] * 4
    assert len(c.get(RANK).json()["recommendations"]) == 3


def test_routes_and_cors(api):
    c, _h = api
    if c.app.state.repo.engine.mode == "stub":
        assert c.get("/routes?from=1&to=2").status_code == 501
    else:
        assert c.get("/routes?from=1&to=2").json()["path"][0] == 1
        assert c.get("/routes?from=1&to=999").status_code in (404, 422)
    spots = c.get("/spots?tag=cafe").json()
    assert spots and all("cafe" in s["tags"] for s in spots)
    assert c.get("/spots?tag=nothing").status_code == 422
    for origin, expected in (
        ("http://localhost:5173", 200),
        ("https://example.org", 400),
    ):
        assert (
            c.options(
                CHAT,
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            ).status_code
            == expected
        )


def test_state_mismatch(tmp_path):
    path = tmp_path / "data"
    populate(Repository(path, "stub"))
    import json

    data = json.loads(path.read_text())
    data["engine"] = "alternate"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        Repository(path, "stub")
    path.write_text("{invalid")
    with pytest.raises(ValueError):
        Repository(path, "stub")
    assert path.read_text() == "{invalid"


def test_closed_creator_leaves(api):
    c, h = api
    complete(c, h)
    ranked = c.get(RANK).json()
    c.delete("/groups/g1/members/me").raise_for_status()
    assert c.get(POLL, headers=h[1]).json()["editorId"] == "u2"
    assert c.get(RANK, headers=h[1]).json() == ranked
    if c.app.state.repo.engine.mode == "stub":
        assert c.get(RANK).status_code == 403
        return
    first = c.get(PLAN, headers=h[1]).json()["stops"][0]["spotId"]
    c.patch(
        PLAN, headers=h[1], json={"op": "move_before", "spotId": first, "before": None}
    ).raise_for_status()


@pytest.mark.parametrize("mode", MODES)
def test_no_token_and_recovery(tmp_path, mode):
    path = tmp_path / "db"
    with TestClient(create_app(path, mode)) as c:
        assert c.get("/groups").status_code == 401
        people = populate(c.app.state.repo)
        auth = {"Authorization": "Bearer " + people[0][1]}
        c.post(START, json=DAY, headers=auth).raise_for_status()
        c.post(ANS, json=example_answer(0), headers=auth).raise_for_status()
        c.post(CHAT, json={"text": "ಬೆಂಗಳೂರು"}, headers=auth).raise_for_status()
    with TestClient(create_app(path, mode)) as c:
        assert c.get(POLL, headers=auth).json()["pendingIds"] == ["u2", "u3", "u4"]
        assert c.get(CHAT, headers=auth).json()["messages"][-1]["text"] == "ಬೆಂಗಳೂರು"


def test_fixed_stub():
    from w2.stub import recommend

    answers = {"u1": {**example_answer(0), "homeNodeId": 4}}
    recs = recommend(answers, [(24, 38)])
    assert [r["spotId"] for r in recs] == [0, 1, 2]
    assert recommend(answers, [(24, 38)], 2) == recs[:2]
    assert recommend(answers, []) == []
    assert recommend(answers, [(24, 38)], 0) == []
    assert all(r["stub"] and r["perUser"]["u1"]["path"][0] == 4 for r in recs)


def test_seed_and_multiple_windows(api):
    c, h = api
    db = c.app.state.repo
    assert len(db.users) == 12 and len(db.groups) == 3
    assert all(
        len(group.memberIds) == 4 and len(group.chat) for group in db.groups.values()
    )
    mask = (15 << 24) | (31 << 43) | (7 << 9)
    response = complete(c, h, [{"slots": mask}] * 4)
    assert response["commonSlots"] == [[24, 28], [43, 48]]
    assert response["fallback"] is None
    assert c.get(RANK).json()["commonSlots"] == response["commonSlots"]


def test_closed_poll_restores(api):
    c, h = api
    complete(c, h)
    before = c.get(RANK).json()
    db = c.app.state.repo
    with TestClient(create_app(db.path, db.engine.mode)) as after:
        assert after.get(RANK, headers=h[3]).json() == before
        assert after.get(POLL, headers=h[2]).json()["status"] == "closed"
        assert after.get(START, headers=h[2]).json()[0]["answeredIds"] == [
            "u1",
            "u2",
            "u3",
            "u4",
        ]


def test_recommend_contract(api, monkeypatch):
    c, h = api
    complete(c, h)
    engine = c.app.state.repo.engine
    target = engine.planner if engine.mode == "planner" else engine.ranking
    original = target.recommend
    calls = []

    def capture(responses, commonSlots, k=3):
        calls.append((sorted(responses), commonSlots, k))
        return original(responses, commonSlots, k)

    monkeypatch.setattr(target, "recommend", capture)
    assert len(c.get(RANK).json()["recommendations"]) == 3
    assert calls == [(["u1", "u2", "u3", "u4"], [(24, 38)], 3)]


def test_changed_city_cannot_reuse_ids(tmp_path):
    import json

    path = tmp_path / "demo.json"
    populate(Repository(path, "stub"))
    state = json.loads(path.read_text(encoding="utf8"))
    state["cityId"] = "different city"
    path.write_text(json.dumps(state), encoding="utf8")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="saved map"):
        Repository(path, "stub")
    assert path.read_bytes() == before


def test_stale_server_does_not_overwrite_a_newer_snapshot(tmp_path):
    path = tmp_path / "demo.json"
    with TestClient(create_app(path, "stub")) as c:
        headers = {"Authorization": "Bearer " + populate(c.app.state.repo)[0][1]}
        original = c.get(CHAT, headers=headers).json()
        newer = Repository(path, "stub")
        with newer.transaction():
            newer.send(newer.groups["g1"], "u1", "Written elsewhere")
        saved = path.read_bytes()
        response = c.post(CHAT, headers=headers, json={"text": "Stale write"})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "state_changed"
        assert c.get(CHAT, headers=headers).json() == original
    assert path.read_bytes() == saved
    assert (
        Repository(path, "stub").groups["g1"].chat.list.tail.prev.value.text
        == "Written elsewhere"
    )


def test_empty_server_can_still_be_seeded(tmp_path):
    path = tmp_path / "new.json"
    with TestClient(create_app(path, "stub")) as c:
        assert c.get("/health").is_success
    assert not path.exists()


def test_join_during_poll_and_creator_handoff(api):
    c, h = api
    c.post(START, json=DAY, headers=h[1]).raise_for_status()
    invite(c, h[0], h[4], "ishan", "g1")
    for i in range(4):
        c.post(ANS, json=example_answer(i), headers=h[i]).raise_for_status()
    assert c.get(POLL).json()["pendingIds"] == ["u5"]
    assert c.post(CLOSE, headers=h[1]).status_code == 409
    c.delete("/groups/g1/members/me", headers=h[1]).raise_for_status()
    assert c.get(POLL).json()["createdBy"] == "u1"
    c.post(ANS, json=example_answer(1), headers=h[4]).raise_for_status()
    assert c.post(CLOSE).json()["answeredIds"] == ["u1", "u3", "u4", "u5"]
    assert c.get(RANK, headers=h[1]).status_code == 403


WEEK = {"dates": ["2027-01-04", "2027-01-02", "2027-01-03"]}


def answer_all(c, h, days, duration=None):
    for i in range(4):
        body = {**example_answer(i), "days": days[i]}
        if duration:
            body["durationSlots"] = duration[i]
        assert c.post(ANS, headers=h[i], json=body).status_code == 200


def test_poll_offers_several_days(api):
    c, h = api
    poll = c.post(START, json=WEEK).json()
    assert poll["dates"] == ["2027-01-02", "2027-01-03", "2027-01-04"]
    assert poll["date"] == "2027-01-02" and poll["durationSlots"] is None
    for bad in (
        {},
        {"date": "2027-01-02", "dates": ["2027-01-02"]},
        {"dates": []},
        {"dates": ["2027-1-2"]},
        {"dates": [f"2027-01-{d:02}" for d in range(1, 9)]},
    ):
        assert c.post("/groups/g1/polls", json=bad).status_code == 422
    answer = example_answer(0)
    assert c.post(ANS, json={**answer, "days": ["2027-02-01"]}).status_code == 422
    assert c.post(ANS, json={**answer, "days": ["2027-01-02"] * 2}).status_code == 422
    assert c.post(ANS, json={**answer, "durationSlots": 3}).status_code == 422
    mine = c.post(ANS, json=answer).json()["myResponse"]
    assert mine["days"] == poll["dates"] and mine["durationSlots"] is None


def test_closing_picks_the_first_day_everyone_can_make(api):
    c, h = api
    c.post(START, json=WEEK).raise_for_status()
    everyone = ["2027-01-03", "2027-01-04"]
    answer_all(c, h, [["2027-01-02", *everyone], everyone, everyone, ["2027-01-03"]])
    closed = c.post(CLOSE).json()
    assert closed["date"] == "2027-01-03" and closed["commonSlots"] == [[24, 38]]
    assert c.get(RANK).json()["recommendations"]


def test_plan_goes_with_the_majority(api):
    c, h = api
    c.post(START, json=WEEK).raise_for_status()
    one, two, three = "2027-01-02", "2027-01-03", "2027-01-04"
    answer_all(c, h, [[one, two], [two], [two, three], [one, three]])
    closed = c.post(CLOSE).json()
    assert closed["date"] == two and closed["leftOutIds"] == ["u4"]
    assert closed["commonSlots"] == [[24, 38]] and closed["fallback"] is None
    ranked = c.get(RANK).json()
    for rec in ranked["recommendations"]:
        assert sorted(rec["perUser"]) == ["u1", "u2", "u3"]
    # The person left out still sees the plan.
    assert c.get(RANK, headers=h[3]).json() == ranked
    db = c.app.state.repo
    with TestClient(create_app(db.path, db.engine.mode)) as again:
        assert again.get(POLL, headers=h[0]).json() == c.get(POLL).json()
        assert again.get(RANK, headers=h[0]).json() == ranked


def test_a_budget_nothing_fits_does_not_stop_the_rest(api):
    c, h = api
    # Films cost money everywhere, so nothing suits a budget of zero.
    films = [{"activities": ["movie"], "budgetMax": b} for b in (500, 500, 0, 500)]
    if c.app.state.repo.engine.mode == "stub":
        films = [{"activities": ["cafe"], "budgetMax": f["budgetMax"]} for f in films]
    closed = complete(c, h, films)
    assert closed["leftOutIds"] == ["u3"]
    recs = c.get(RANK).json()["recommendations"]
    assert recs and all("u3" not in r["perUser"] for r in recs)


def test_a_later_start_beats_leaving_someone_out(api):
    c, h = api
    if c.app.state.repo.engine.mode == "stub":
        return  # Its places never close.
    c.post(START, json=DAY).raise_for_status()
    for i in range(4):
        # Free from midnight, when nothing is open. The last person has to go by 16:00.
        answer = {**example_answer(i), "slots": (1 << (32 if i == 3 else 48)) - 1}
        c.post(ANS, headers=h[i], json={**answer, "durationSlots": 4}).raise_for_status()
    closed = c.post(CLOSE).json()
    assert closed["leftOutIds"] == [] and closed["commonSlots"] == [[0, 32]]
    start, end = closed["planWindow"]
    assert start > 0 and end == start + 4 <= 32
    for rec in c.get(RANK).json()["recommendations"]:
        assert rec["spot"]["opensAt"] <= start and end <= rec["spot"]["closesAt"]


def reopen(c, headers=None):
    return c.post(POLL + "/reopen", headers=headers)


def test_organiser_reopens_the_poll(api):
    c, h = api
    engine = c.app.state.repo.engine
    assert c.post(START, json=DAY).status_code == 201
    assert reopen(c).status_code == 409
    for i in range(4):
        c.post(ANS, headers=h[i], json=example_answer(i)).raise_for_status()
    c.post(CLOSE).raise_for_status()
    first = vote_in(c, h[:4], "p1")
    if engine.mode != "stub":
        c.put(POLL + "/rsvp", json={"status": "going"}).raise_for_status()
    assert c.post(ANS, headers=h[1], json=example_answer(1)).status_code == 409
    assert reopen(c, h[1]).status_code == 403
    assert reopen(c, h[4]).status_code == 403
    poll = reopen(c).json()
    assert poll["status"] == "open" and poll["pendingIds"] == []
    assert poll["plan"] is None and poll["rsvps"] == {} and poll["commonSlots"] == []
    assert poll["planWindow"] is None and poll["myResponse"]["budgetMax"] == 500
    assert c.get(RANK).status_code == 409
    assert c.get("/groups/g1").json()["openPollId"] == "p1"
    changed = {**example_answer(1), "slots": ((1 << 34) - (1 << 26))}
    c.post(ANS, headers=h[1], json=changed).raise_for_status()
    assert c.get(POLL).json()["options"] == [] and c.get(POLL).json()["votes"] == {}
    c.post(CLOSE).raise_for_status()
    second = vote_in(c, h[:4], "p1")
    assert first["commonSlots"] == [[24, 38]] and second["commonSlots"] == [[26, 34]]
    if engine.mode != "stub":
        assert second["plan"]["stops"][0]["startSlot"] >= 26


def test_only_one_poll_is_open_after_reopening(api):
    c, h = api
    complete(c, h)
    c.post(START, json=DAY).raise_for_status()
    assert reopen(c).json()["error"]["code"] == "open_poll_exists"
    c.post("/polls/p2/cancel").raise_for_status()
    reopen(c).raise_for_status()
    assert c.post(START, json=DAY).json()["error"]["code"] == "open_poll_exists"


def test_reopening_after_the_organiser_left(api):
    c, h = api
    complete(c, h)
    c.delete("/groups/g1/members/me").raise_for_status()
    invite(c, h[1], h[4], "ishan", "g1")
    poll = reopen(c, h[1]).json()
    assert poll["createdBy"] == "u2" and poll["answeredIds"] == ["u2", "u3", "u4"]
    assert poll["pendingIds"] == ["u5"]


def test_older_saves_keep_the_result_they_showed(api):
    import json

    c, h = api
    c.post(START, json=WEEK).raise_for_status()
    one, two, three = WEEK["dates"]
    answer_all(c, h, [[one, two], [two], [two, three], [one, three]])
    db = c.app.state.repo
    c.post(CLOSE).raise_for_status()
    state = json.loads(db.path.read_text(encoding="utf8"))
    for row in state["polls"]:
        del row["outcome"]
    old = db.path.with_name("old.json")
    old.write_text(json.dumps(state), encoding="utf8")
    poll = Repository(old, db.engine.mode).polls["p1"]
    assert poll.common == [] and poll.fallback["availableCount"] == 3
    assert poll.leftOut == [] and poll.window is None


def test_half_the_group_is_not_a_majority(api):
    c, h = api
    c.post(START, json=WEEK).raise_for_status()
    one, two, three = "2027-01-02", "2027-01-03", "2027-01-04"
    answer_all(c, h, [[one, two], [two], [three], [one, three]])
    closed = c.post(CLOSE).json()
    assert closed["commonSlots"] == []
    assert closed["date"] == one and closed["fallback"]["availableCount"] == 2
    assert closed["leftOutIds"] == [] and closed["planWindow"] is None
    assert c.get(RANK).json()["recommendations"] == []


def test_duration_sets_the_planned_window(api):
    c, h = api
    c.post(START, json=DAY).raise_for_status()
    answer_all(c, h, [["2027-01-02"]] * 4, duration=[8, 6, 12, 16])
    closed = c.post(CLOSE).json()
    # Shared 24-38 is seven hours, the shortest ask is three, and the plan keeps to it.
    assert closed["durationSlots"] == 6
    assert closed["commonSlots"] == [[24, 38]]
    assert c.app.state.repo.common_slots(c.app.state.repo.polls["p1"]) == [(24, 30)]
    for rec in c.get(RANK).json()["recommendations"]:
        assert rec.get("window", [24, 30]) == [24, 30]
    plan = c.get(PLAN)
    if plan.status_code == 200:
        assert plan.json().get("window", [24, 30]) == [24, 30]
        assert all(s["endSlot"] <= 30 for s in plan.json()["stops"])


def test_a_long_hangout_needs_a_long_shared_window(api):
    c, h = api
    c.post(START, json=DAY).raise_for_status()
    answer_all(c, h, [["2027-01-02"]] * 4, duration=[16, 16, 16, 16])
    closed = c.post(CLOSE).json()
    assert closed["commonSlots"] == [] and closed["fallback"]["availableCount"] == 4


def test_days_and_duration_survive_a_restart(api):
    c, h = api
    c.post(START, json=WEEK).raise_for_status()
    answer_all(c, h, [["2027-01-04"]] * 4, duration=[6] * 4)
    c.post(CLOSE).raise_for_status()
    with TestClient(create_app(c.app.state.repo.path, c.app.state.repo.engine.mode)) as again:
        poll = again.get(POLL, headers=h[0]).json()
        assert poll["date"] == "2027-01-04" and poll["durationSlots"] == 6
        assert poll["dates"] == ["2027-01-02", "2027-01-03", "2027-01-04"]
        assert poll["commonSlots"] == [[24, 38]]
