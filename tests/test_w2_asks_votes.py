"""Inviting people by username, and voting between several plans."""

import pytest
from fastapi.testclient import TestClient

from w2.api import create_app
from w2.demo import example_answer, invite
from w2.seed import populate
from w2.voting import leaders

POLL = "/polls/p1"
VOTE = POLL + "/vote"
DONE = POLL + "/finalize"


@pytest.fixture(params=["planner", "alternate"])
def api(request, tmp_path):
    with TestClient(create_app(tmp_path / "state.json", request.param)) as c:
        people = populate(c.app.state.repo)
        h = [{"Authorization": "Bearer " + key} for _, key in people]
        c.headers.update(h[0])
        yield c, h


def code(response):
    return response.json()["error"]["code"]


def plan(c, h, answers=None, dates=("2027-01-02",), people=4):
    c.post("/groups/g1/polls", json={"dates": list(dates)}).raise_for_status()
    for i in range(people):
        answer = {**example_answer(i), **(answers[i] if answers else {})}
        c.post(POLL + "/responses", headers=h[i], json=answer).raise_for_status()
    closed = c.post(POLL + "/close", json={"withoutPending": True})
    closed.raise_for_status()
    return closed.json()


def vote(c, headers, option):
    return c.put(VOTE, headers=headers, json={"option": option})


# ---------- Plans and votes ----------


def test_leaders():
    assert leaders({}) == ([], 0)
    assert leaders({"a": 2, "b": 0, "c": 2}) == ([2], 2)
    assert leaders({"a": 2, "b": 0}) == ([0, 2], 1)


def test_closing_offers_several_plans(api):
    c, h = api
    p = plan(c, h)
    assert p["voting"] and p["plan"] is None and p["chosen"] is None
    assert len(p["options"]) == 3 and p["voterIds"] == ["u1", "u2", "u3", "u4"]
    assert len({(o["date"], *o["window"], o["spotId"]) for o in p["options"]}) == 3
    for o in p["options"]:
        assert o["stops"][0]["spotId"] == o["spotId"] and sorted(o["trips"]) == p["voterIds"]
    # Nothing that needs a final plan works yet.
    assert code(c.get(POLL + "/itinerary")) == "still_voting"
    assert code(c.put(POLL + "/rsvp", json={"status": "going"})) == "still_voting"


def test_plans_offer_different_times(api):
    c, h = api
    days = ["2027-01-02", "2027-01-03"]
    p = plan(c, h, [{"durationSlots": 4}] * 4, days)
    windows = [(o["date"], *o["window"]) for o in p["options"]]
    assert len(set(windows)) == 3
    # Both days are on offer before a second time on the first day.
    assert [w[0] for w in windows] == [days[0], days[1], days[0]]
    assert all(o["leftOutIds"] == [] for o in p["options"])


def test_more_than_half_decides(api):
    c, h = api
    p = plan(c, h)
    assert vote(c, h[1], 2).json()["voting"]
    # Changing a vote replaces it, and null takes it back.
    assert vote(c, h[1], 1).json()["votes"] == {"u2": 1}
    assert vote(c, h[1], None).json()["votes"] == {}
    vote(c, h[1], 2).raise_for_status()
    assert vote(c, h[2], 2).json()["voting"]  # two of four is only half
    final = vote(c, h[3], 2).json()
    assert final["chosen"] == 2 and not final["voting"]
    assert final["plan"]["stops"] == p["options"][2]["stops"]
    assert final["planWindow"] == p["options"][2]["window"]
    assert c.get("/groups/g1/messages").json()["messages"][-1]["kind"] == "plan"
    assert code(vote(c, h[0], 0)) == "vote_over"
    assert c.put(POLL + "/rsvp", json={"status": "going"}).is_success


def test_everyone_voted_and_one_plan_leads(api):
    c, h = api
    plan(c, h)
    for i, option in enumerate([1, 1, 0]):
        assert vote(c, h[i], option).json()["voting"]
    assert vote(c, h[3], 2).json()["chosen"] == 1


def test_organiser_finishes_early_or_breaks_a_tie(api):
    c, h = api
    plan(c, h)
    assert code(c.post(DONE)) == "no_votes"
    vote(c, h[1], 1).raise_for_status()
    vote(c, h[2], 2).raise_for_status()
    assert c.post(DONE, headers=h[1]).status_code == 403
    assert code(c.post(DONE)) == "tied_vote"
    assert code(c.post(DONE, json={"option": 0})) == "not_leading"
    assert c.post(DONE, json={"option": 2}).json()["chosen"] == 2
    assert code(c.post(DONE)) == "vote_over"


def test_only_members_vote_for_real_plans(api):
    c, h = api
    plan(c, h)
    assert vote(c, h[4], 0).status_code == 403
    for bad in (3, 99, -1, "0"):
        assert vote(c, h[0], bad).status_code == 422
    # Someone who joins now hasn't seen the plans, so they don't count as a voter.
    invite(c, h[0], h[4], "ishan", "g1")
    assert vote(c, h[4], 0).status_code == 403
    assert "u5" not in c.get(POLL).json()["voterIds"]


def test_someone_who_never_answered_can_vote(api):
    c, h = api
    p = plan(c, h, people=2)
    assert p["skippedIds"] == ["u3", "u4"] and p["voting"]
    assert vote(c, h[3], 1).json()["votes"] == {"u4": 1}


def test_leaving_drops_the_vote_and_can_settle_it(api):
    c, h = api
    plan(c, h)
    vote(c, h[0], 0).raise_for_status()
    vote(c, h[1], 1).raise_for_status()
    vote(c, h[2], 1).raise_for_status()
    # Two votes of three is a majority once the organiser has gone.
    c.delete("/groups/g1/members/me").raise_for_status()
    p = c.get(POLL, headers=h[1]).json()
    assert p["votes"] == {"u2": 1, "u3": 1} and p["chosen"] == 1 and p["plan"]


def test_majority_plans_leave_the_same_number_out(api):
    c, h = api
    late = {"slots": (1 << 46) - (1 << 40)}
    p = plan(c, h, [{}, {}, {}, late])
    assert p["options"] and all(o["leftOutIds"] == ["u4"] for o in p["options"])
    assert "u4" in p["voterIds"]


def test_votes_survive_a_restart_and_reopening_clears_them(api):
    c, h = api
    plan(c, h)
    vote(c, h[1], 1).raise_for_status()
    before = c.get(POLL).json()
    db = c.app.state.repo
    with TestClient(create_app(db.path, db.engine.mode)) as again:
        assert again.get(POLL, headers=h[0]).json() == before
        vote(again, h[0], 1).raise_for_status()
        assert vote(again, h[2], 1).json()["plan"]["stops"] == before["options"][1]["stops"]
        p = again.post(POLL + "/reopen", headers=h[0]).json()
        assert p["status"] == "open" and p["options"] == [] and p["votes"] == {}


# ---------- Invites ----------


def test_nobody_joins_a_chat_without_accepting(api):
    c, h = api
    sent = c.post("/asks", json={"username": "ISHAN"})
    assert sent.json() == {"chat": None}
    assert len(c.get("/groups").json()) == len(c.get("/groups", headers=h[4]).json()) == 1
    ask = c.get("/asks", headers=h[4]).json()[0]
    assert ask["fromName"] == "sai" and ask["toName"] == "ishan" and ask["groupId"] is None
    assert code(c.post("/asks", json={"username": "ishan"})) == "already_invited"
    # Neither the sender nor a stranger can accept for them.
    for other in (h[0], h[1]):
        assert c.post(f"/asks/{ask['id']}/accept", headers=other).status_code == 404
    assert c.delete(f"/asks/{ask['id']}", headers=h[1]).status_code == 404
    chat = c.post(f"/asks/{ask['id']}/accept", headers=h[4]).json()
    assert chat["kind"] == "direct" and chat["name"] == "sai"
    assert c.get("/asks").json() == []
    assert c.post("/asks", json={"username": "ishan"}).json()["chat"]["id"] == chat["id"]


def test_inviting_each_other_opens_the_chat(api):
    c, h = api
    c.post("/asks", json={"username": "ishan"}).raise_for_status()
    chat = c.post("/asks", headers=h[4], json={"username": "sai"}).json()["chat"]
    assert chat["name"] == "sai" and c.get("/asks").json() == []


def test_decline_and_take_back(api):
    c, h = api
    for person in (h[4], h[0]):
        c.post("/asks", json={"username": "ishan"}).raise_for_status()
        ask = c.get("/asks").json()[0]
        assert c.delete(f"/asks/{ask['id']}", headers=person).status_code == 204
        assert c.get("/asks", headers=h[4]).json() == []
        assert c.post(f"/asks/{ask['id']}/accept", headers=h[4]).status_code == 404


def test_group_invites(api):
    c, h = api
    assert c.post("/asks", headers=h[4], json={"username": "ria", "groupId": "g1"}).status_code == 403
    assert code(c.post("/asks", json={"username": "diya", "groupId": "g1"})) == "duplicate_member"
    c.post("/asks", json={"username": "ishan", "groupId": "g1"}).raise_for_status()
    # A second member can't stack another invite on top.
    again = c.post("/asks", headers=h[1], json={"username": "ishan", "groupId": "g1"})
    assert code(again) == "already_invited"
    group = c.get("/groups/g1").json()
    assert [i["username"] for i in group["invited"]] == ["ishan"] and "u5" not in group["memberIds"]
    ask = c.get("/asks", headers=h[4]).json()[0]
    assert ask["groupName"] == "RVCE after class"
    joined = c.post(f"/asks/{ask['id']}/accept", headers=h[4]).json()
    assert "u5" in joined["memberIds"] and joined["invited"] == []


def test_joining_by_link_or_leaving_clears_invites(api):
    c, h = api
    c.post("/asks", json={"username": "ishan", "groupId": "g1"}).raise_for_status()
    link = c.post("/groups/g1/invite").json()["code"]
    c.post("/invites/" + link, headers=h[4]).raise_for_status()
    assert c.get("/asks", headers=h[4]).json() == []
    c.post("/asks", json={"username": "nisha", "groupId": "g1"}).raise_for_status()
    c.delete("/groups/g1/members/me").raise_for_status()
    assert c.get("/asks", headers=h[5]).json() == []


def test_invites_survive_a_restart(api):
    c, h = api
    c.post("/asks", json={"username": "ishan", "groupId": "g1"}).raise_for_status()
    before = c.get("/asks", headers=h[4]).json()
    db = c.app.state.repo
    with TestClient(create_app(db.path, db.engine.mode)) as again:
        assert again.get("/asks", headers=h[4]).json() == before
        again.post(f"/asks/{before[0]['id']}/accept", headers=h[4]).raise_for_status()
