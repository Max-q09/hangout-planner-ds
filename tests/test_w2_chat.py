"""Chat features beyond plain text: receipts, reactions, media, admins, plans in chat."""

import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from w2.api import create_app
from w2.demo import example_answer, invite, vote_in
from w2.repository import Repository
from w2.seed import populate

CHAT = "/groups/g1/messages"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(tmp_path / "state.json", "planner")) as c:
        people = populate(c.app.state.repo)
        h = [{"Authorization": "Bearer " + key} for _, key in people]
        c.headers.update(h[0])
        yield c, h


def chat(c, headers, gid="g1"):
    return next(g for g in c.get("/groups", headers=headers).json() if g["id"] == gid)


def last(c, headers=None):
    return c.get(CHAT, headers=headers).json()["messages"][-1]


def test_unread_and_receipts(api):
    c, h = api
    c.post("/groups/g1/read", headers=h[1]).raise_for_status()
    assert chat(c, h[1])["unread"] == 0
    for text in ("one", "two"):
        c.post(CHAT, json={"text": text}).raise_for_status()
    seen = chat(c, h[1])
    assert seen["unread"] == 2 and seen["lastMessage"]["text"] == "two"
    assert chat(c, h[0])["unread"] == 0
    c.post("/groups/g1/read", headers=h[1], json={"messageId": "g1-m4"})
    assert chat(c, h[1])["unread"] == 1
    c.post("/groups/g1/read", headers=h[1])
    # Reading an older message never moves a receipt back.
    c.post("/groups/g1/read", headers=h[1], json={"messageId": "g1-m1"})
    assert chat(c, h[0])["receipts"]["u2"]["read"] == 5


def test_resending_does_not_duplicate(api):
    c, h = api
    body = {"text": "once", "clientId": "abcdef123456"}
    first = c.post(CHAT, json=body).json()
    assert c.post(CHAT, json=body).json()["id"] == first["id"]
    assert c.post(CHAT, json=body, headers=h[1]).json()["id"] != first["id"]


def test_direct_chats(api):
    c, h = api
    dm = invite(c, h[0], h[4], "ishan")
    assert dm["kind"] == "direct" and dm["name"] == "ishan" and dm["peerId"] == "u5"
    again = c.post("/asks", json={"username": "sai"}, headers=h[4]).json()["chat"]
    assert again["id"] == dm["id"] and again["name"] == "sai"
    assert c.post("/asks", json={"username": "sai"}).status_code == 422
    assert c.post("/asks", json={"username": "nobody"}).status_code == 404
    path = "/groups/" + dm["id"]
    assert c.get(path, headers=h[1]).status_code == 403
    assert c.post("/asks", json={"username": "diya", "groupId": dm["id"]}).status_code == 409
    assert c.delete(path + "/members/me").status_code == 409
    # Two people can plan a hangout in a direct chat too.
    poll = c.post(path + "/polls", json={"date": "2027-01-02"}).json()
    for i in (0, 4):
        c.post(f"/polls/{poll['id']}/responses", json=example_answer(0), headers=h[i])
    c.post(f"/polls/{poll['id']}/close").raise_for_status()
    assert vote_in(c, [h[0], h[4]], poll["id"])["plan"]["stops"]


def test_reply_react_edit_star(api):
    c, h = api
    m = c.post(CHAT, json={"text": "Lalbagh?"}).json()
    r = c.post(CHAT, json={"text": "Yes", "replyTo": m["id"]}, headers=h[1]).json()
    assert r["replyTo"]["text"] == "Lalbagh?" and r["replyTo"]["senderName"] == "sai"
    assert c.post(CHAT, json={"text": "x", "replyTo": "g1-m99"}).status_code == 404
    one = f"{CHAT}/{m['id']}"
    c.put(one + "/reaction", json={"emoji": "👍"}, headers=h[1])
    assert c.put(one + "/reaction", json={"emoji": "❤️"}, headers=h[1]).json()[
        "reactions"
    ] == {"u2": "❤️"}
    assert c.put(one + "/reaction", json={"emoji": None}, headers=h[1]).json()["reactions"] == {}
    assert c.patch(one, json={"text": "no"}, headers=h[1]).status_code == 403
    assert c.patch(one, json={"text": "Cubbon Park?"}).json()["editedAt"]
    assert last(c)["replyTo"]["text"] == "Cubbon Park?"
    c.put(one + "/star", json={"starred": True}, headers=h[1])
    starred = c.get("/search?starred=true", headers=h[1]).json()
    assert [x["id"] for x in starred] == [m["id"]]
    assert c.get("/search?starred=true").json() == []


def test_delete(api):
    c, h = api
    m = c.post(CHAT, json={"text": "oops"}).json()
    one = f"{CHAT}/{m['id']}"
    assert c.delete(one, headers=h[1]).status_code == 204  # only hides it for diya
    assert last(c, h[1])["text"] != "oops" and last(c)["text"] == "oops"
    assert c.delete(one + "?everyone=true", headers=h[2]).status_code == 403
    assert c.delete(one + "?everyone=true").status_code == 204
    gone = last(c, h[2])
    assert gone["deleted"] and gone["text"] == ""
    assert "oops" not in c.app.state.repo.path.read_text(encoding="utf8")
    theirs = c.post(CHAT, json={"text": "spam"}, headers=h[2]).json()
    assert c.delete(f"{CHAT}/{theirs['id']}?everyone=true").status_code == 204  # admin


def test_media_is_private_and_removed(api):
    c, h = api
    up = c.post("/media", content=PNG).json()
    assert up["type"] == "image/png"
    url = "/media/" + up["id"]
    assert c.get(url, headers=h[1]).status_code == 404  # not shared yet
    m = c.post(CHAT, json={"mediaId": up["id"], "width": 4, "height": 3, "text": "hi"}).json()
    assert m["kind"] == "image" and m["media"]["width"] == 4
    assert c.get(url, headers=h[1]).content == PNG
    assert c.get(url, headers=h[4]).status_code == 404
    # Forwarding shares it with the other chat, and deleting one copy keeps the file.
    dm = invite(c, h[0], h[4], "ishan")["id"]
    f = c.post(f"/groups/{dm}/messages", json={"forwardOf": m["id"]}).json()
    assert f["forwarded"] and c.get(url, headers=h[4]).status_code == 200
    c.delete(f"{CHAT}/{m['id']}?everyone=true").raise_for_status()
    assert c.get(url, headers=h[1]).status_code == 404
    assert c.get(url, headers=h[4]).status_code == 200
    c.delete(f"/groups/{dm}/messages/{f['id']}?everyone=true").raise_for_status()
    assert not c.app.state.repo.files.path(up["id"]).exists()


def test_uploads_are_checked(api):
    c, _ = api
    page = c.post("/media", content=b"<html><script>alert(1)</script>",
                  headers={"Content-Type": "image/png"}).json()
    assert page["type"] == "application/octet-stream"
    assert c.get("/media/" + page["id"]).headers["content-disposition"] == "attachment"
    assert c.patch("/users/me", json={"photoId": page["id"]}).status_code == 422
    assert c.post("/media", content=b"").status_code == 422
    assert c.post("/media", content=b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    assert c.get("/media/../state.json").status_code == 404


def test_forward_needs_access(api):
    c, h = api
    assert c.post("/groups/g2/messages", json={"forwardOf": "g1-m1"}, headers=h[4]).status_code == 403
    assert c.post(CHAT, json={"forwardOf": "g1-m1", "spotId": 1}).status_code == 422


def test_quick_vote(api):
    c, h = api
    q = {"text": "Where?", "options": ["Cafe", "Park"]}
    m = c.post(CHAT, json={"question": q}).json()
    path = f"{CHAT}/{m['id']}/vote"
    assert m["kind"] == "poll"
    c.put(path, json={"options": [0]}, headers=h[1])
    assert c.put(path, json={"options": [1]}, headers=h[1]).json()["votes"] == {"u2": [1]}
    assert c.put(path, json={"options": [0, 1]}).status_code == 422
    assert c.put(path, json={"options": [5]}).status_code == 422
    assert c.put(path, json={"options": []}, headers=h[1]).json()["votes"] == {}
    assert c.post(CHAT, json={"question": {"text": "?", "options": ["a", "A"]}}).status_code == 422


def test_spot_and_search(api):
    c, h = api
    assert c.post(CHAT, json={"spotId": 3}).json()["kind"] == "spot"
    assert c.post(CHAT, json={"spotId": 9999}).status_code == 422
    c.post(CHAT, json={"text": "Filter COFFEE at six"}).raise_for_status()
    assert [m["text"] for m in c.get("/search?q=coffee").json()] == ["Filter COFFEE at six"]
    assert "Filter coffee this week?" in [
        m["text"] for m in c.get("/search?q=coffee", headers=h[4]).json()
    ]
    for i in range(70):
        c.post(CHAT, json={"text": f"tea {i}"})
    assert [m["text"] for m in c.get("/search?q=tea").json()] == [
        f"tea {i}" for i in range(69, 19, -1)
    ]


def test_admins_and_invites(api):
    c, h = api
    assert c.delete("/groups/g1/members/u3", headers=h[1]).status_code == 403
    c.put("/groups/g1/admins/u2", json={"admin": True}).raise_for_status()
    assert c.delete("/groups/g1/members/u3", headers=h[1]).status_code == 200
    assert last(c)["text"] == "diya removed aditya"
    assert c.get(CHAT, headers=h[2]).status_code == 403
    code = c.post("/groups/g1/invite", headers=h[3]).json()["code"]
    assert c.get("/invites/" + code, headers=h[4]).json()["name"] == "RVCE after class"
    joined = c.post("/invites/" + code, headers=h[4]).json()
    assert "u5" in joined["memberIds"] and joined["unread"] == 0
    assert c.post("/groups/g1/invite?reset=true", headers=h[3]).status_code == 403
    c.post("/groups/g1/invite?reset=true").raise_for_status()
    assert c.post("/invites/" + code, headers=h[5]).status_code == 404
    c.put("/groups/g1/admins/u2", json={"admin": False}).raise_for_status()
    assert c.put("/groups/g1/admins/u1", json={"admin": False}).status_code == 409
    c.delete("/groups/g1/members/me").raise_for_status()
    assert chat(c, h[1])["adminIds"] == ["u2"]  # someone always is


def test_group_details_and_common_groups(api):
    c, h = api
    c.patch("/groups/g1", json={"name": "Lab gang", "description": "After lab"}).raise_for_status()
    assert last(c)["kind"] == "system"
    assert [g["name"] for g in c.get("/users/u2/common-groups").json()] == ["Lab gang"]
    assert c.get("/users/u5/common-groups").json() == []
    assert c.get("/users?q=di").json()[0]["username"] == "diya"


def test_clear_and_prefs(api):
    c, h = api
    c.patch("/groups/g1/prefs", json={"muted": True, "pinned": True}).raise_for_status()
    c.post("/groups/g1/clear").raise_for_status()
    mine = chat(c, h[0])
    assert mine["muted"] and mine["pinned"] and mine["lastMessage"] is None
    assert c.get(CHAT).json() == {"messages": [], "nextBefore": None}
    assert len(c.get(CHAT, headers=h[1]).json()["messages"]) == 3
    assert not chat(c, h[1])["muted"]


def test_hangout_lives_in_the_chat(api):
    c, h = api
    c.post("/groups/g1/polls", json={"date": "2027-01-02"}).raise_for_status()
    assert last(c)["kind"] == "hangout" and last(c)["pollId"] == "p1"
    assert c.put("/polls/p1/rsvp", json={"status": "going"}).status_code == 409
    for i in range(3):
        c.post("/polls/p1/responses", json=example_answer(i), headers=h[i]).raise_for_status()
    assert c.post("/polls/p1/close").status_code == 409
    poll = c.post("/polls/p1/close", json={"withoutPending": True}).json()
    assert poll["skippedIds"] == ["u4"] and poll["voting"] and poll["plan"] is None
    assert last(c)["kind"] == "plan"
    assert vote_in(c, h[:4], "p1")["plan"]["stops"]
    assert last(c)["kind"] == "plan"
    # The person left out can still open the plan and reply to it.
    assert c.get("/polls/p1/recommendations", headers=h[3]).status_code == 200
    poll = c.put("/polls/p1/rsvp", json={"status": "maybe"}, headers=h[3]).json()
    assert poll["rsvps"] == {"u4": "maybe"}
    assert c.get("/hangouts", headers=h[3]).json()[0]["groupName"] == "RVCE after class"
    assert c.get("/hangouts", headers=h[4]).json() == []


def test_cancel_a_stuck_poll(api):
    c, h = api
    c.post("/groups/g1/polls", json={"date": "2027-01-02"}, headers=h[1]).raise_for_status()
    assert c.post("/polls/p1/close", json={"withoutPending": True}, headers=h[1]).status_code == 409
    assert c.post("/polls/p1/cancel", headers=h[2]).status_code == 403
    assert c.post("/polls/p1/cancel", headers=h[1]).json()["status"] == "cancelled"
    assert c.post("/groups/g1/polls", json={"date": "2027-01-02"}).status_code == 201


def test_everything_survives_a_restart(api):
    c, h = api
    m = c.post(CHAT, json={"question": {"text": "?", "options": ["a", "b"]}}).json()
    c.put(f"{CHAT}/{m['id']}/vote", json={"options": [1]}, headers=h[1])
    c.put(f"{CHAT}/{m['id']}/reaction", json={"emoji": "🔥"}, headers=h[1])
    c.put(f"{CHAT}/{m['id']}/star", json={"starred": True})
    invite(c, h[0], h[4], "ishan")
    c.post("/asks", json={"username": "nisha", "groupId": "g1"}).raise_for_status()
    c.post("/groups/g1/invite")
    c.patch("/users/me", json={"about": "At the lab"})
    before = [c.get(p).json() for p in ("/groups", CHAT, "/users/me", "/search?starred=1")]
    with TestClient(create_app(c.app.state.repo.path, "planner")) as again:
        again.headers.update(h[0])
        assert before == [again.get(p).json() for p in ("/groups", CHAT, "/users/me", "/search?starred=1")]


def test_loads_saves_from_before_these_features(api):
    c, _ = api
    path = c.app.state.repo.path
    state = json.loads(path.read_text(encoding="utf8"))
    for key in ("media", "seen"):
        del state[key]
    keep = ("id", "name", "createdBy", "memberIds", "pollIds", "messages")
    state["groups"] = [{k: g[k] for k in keep} for g in state["groups"]]
    state["users"] = [{k: u[k] for k in ("id", "username", "homeNodeId")} for u in state["users"]]
    path.write_text(json.dumps(state), encoding="utf8")
    db = Repository(path, "planner")
    view = db.group_view(db.groups["g1"], "u2")
    assert view["unread"] == 0 and view["adminIds"] == ["u1"] and len(view["members"]) == 4


def test_live_stream(tmp_path):
    app = create_app(tmp_path / "live.json", "stub")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", timeout_graceful_shutdown=1)
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.02)
        try:
            people = populate(app.state.repo)
            h = [{"Authorization": "Bearer " + key} for _, key in people]
            with httpx.Client(base_url=base, timeout=5) as c:
                assert c.get("/events").status_code == 401
                with c.stream("GET", "/events", headers=h[1]) as live:
                    lines = (json.loads(x[6:]) for x in live.iter_lines() if x.startswith("data: "))
                    assert next(lines)["type"] == "ready"
                    with httpx.Client(base_url=base) as other:
                        other.post("/groups/g2/messages", json={"text": "private"}, headers=h[4])
                        sent = other.post(CHAT, json={"text": "Hello"}, headers=h[0]).json()
                        got = [next(lines), next(lines)]
                        assert [e["type"] for e in got] == ["message", "chat"]
                        assert got[0]["message"]["id"] == sent["id"] and got[1]["chat"]["unread"] >= 1
                        view = other.get("/groups/g1", headers=h[0]).json()
                        # Diya has a device connected, aditya does not.
                        assert view["receipts"]["u2"]["delivered"] == 4
                        assert view["receipts"]["u3"]["delivered"] < 4
                        assert view["members"][1]["online"] and not view["members"][2]["online"]
                        other.post("/groups/g1/typing", headers=h[0])
                        assert next(lines) == {"type": "typing", "groupId": "g1", "userId": "u1"}
                limit = time.monotonic() + 5
                while app.state.repo.hub.online("u2") or not app.state.repo.seen.get("u2"):
                    assert time.monotonic() < limit
                    time.sleep(0.05)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
        assert not thread.is_alive()
