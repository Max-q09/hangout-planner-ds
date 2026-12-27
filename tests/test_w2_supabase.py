"""Saving to Supabase, against a small stand-in for its Data API."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from w2 import supabase
from w2.api import create_app

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class Fake:
    """Two tables, and a switch for each way a request can go wrong."""

    def __init__(self):
        self.state = {"id": 1, "version": "first", "data": None}
        self.media = {}
        self.fail = None
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        fail, self.fail = self.fail, None
        if fail == "refused":
            raise httpx.ConnectError("down", request=request)
        reply = self.answer(request)
        if fail == "reply lost":
            raise httpx.ReadTimeout("slow", request=request)
        return reply

    def answer(self, request):
        query = {k: v.removeprefix("eq.") for k, v in request.url.params.items()}
        body = json.loads(request.content) if request.content else None
        if request.url.path == "/rest/v1/hangout_state":
            if request.method == "PATCH":
                if query["version"] != self.state["version"]:
                    return httpx.Response(200, json=[])
                self.state |= body
            columns = query["select"].split(",")
            return httpx.Response(200, json=[{c: self.state[c] for c in columns}])
        assert request.url.path == "/rest/v1/hangout_media"
        if request.method == "POST":
            self.media[body["id"]] = body["data"]
            return httpx.Response(201)
        if request.method == "DELETE":
            self.media.pop(query["id"], None)
            return httpx.Response(200, json=[])
        found = self.media.get(query["id"])
        return httpx.Response(200, json=[{"data": found}] if found else [])


@pytest.fixture
def fake(monkeypatch):
    fake = Fake()
    real = supabase.Supabase.__init__
    monkeypatch.setattr(
        supabase.Supabase,
        "__init__",
        lambda self, url, key: real(self, url, key, httpx.MockTransport(fake)),
    )
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    return fake


@pytest.fixture
def server(fake, tmp_path, monkeypatch):
    """Start a server whose disk is empty, like a fresh Render deploy."""
    count = iter(range(99))

    def start():
        monkeypatch.setenv("W2_STATE", str(tmp_path / str(next(count)) / "state.json"))
        return TestClient(create_app(mode="planner"))

    return start


def signup(c, name):
    home = next(n["id"] for n in c.get("/map").json()["nodes"] if n["kind"] == "home")
    body = {"username": name, "homeNodeId": home, "password": "longenough"}
    return c.post("/users", json=body)


def auth(reply):
    return {"Authorization": "Bearer " + reply.json()["token"]}


def test_everything_survives_a_wiped_disk(fake, server):
    with server() as c:
        me = auth(signup(c, "sai"))
        gid = c.post("/groups", json={"name": "Trip"}, headers=me).json()["id"]
        photo = c.post("/media", content=PNG, headers=me).json()["id"]
        sent = c.post(f"/groups/{gid}/messages", json={"mediaId": photo}, headers=me)
        assert sent.status_code == 201
    with server() as c:
        assert c.get("/users/me", headers=me).json()["username"] == "sai"
        assert c.get(f"/media/{photo}", headers=me).content == PNG
        before = len(fake.requests)
        assert c.get(f"/media/{photo}", headers=me).content == PNG
        assert len(fake.requests) == before  # Served from the local cache.
    assert all(r.headers["apikey"] == "sb_secret_test" for r in fake.requests)
    assert all("sb_secret" not in str(r.url) for r in fake.requests)


@pytest.mark.parametrize("problem", ["refused", "reply lost"])
def test_failed_save_is_undone_and_can_be_retried(fake, server, problem):
    with server() as c:
        me = auth(signup(c, "sai"))
        fake.fail = problem
        lost = signup(c, "asha")
        assert lost.status_code == 503
        assert lost.json()["error"]["code"] == "storage_unavailable"
        again = signup(c, "asha")
        assert again.status_code == 201
    with server() as c:
        assert c.get("/users/me", headers=me).status_code == 200
        assert c.get("/users/me", headers=auth(again)).json()["username"] == "asha"


def test_failed_upload_leaves_nothing_behind(fake, server):
    with server() as c:
        me = auth(signup(c, "sai"))
        fake.fail = "refused"
        assert c.post("/media", content=PNG, headers=me).status_code == 503
        assert not fake.media and not c.app.state.repo.media


def test_overlapping_servers_do_not_overwrite_each_other(fake, server):
    with server() as old, server() as new:
        first = signup(old, "sai")
        # The new server started before that save, so it is told to catch up.
        moved = signup(new, "asha")
        assert (moved.status_code, moved.json()["error"]["code"]) == (409, "state_moved")
        assert new.get("/users/me", headers=auth(first)).json()["username"] == "sai"
        assert signup(new, "asha").status_code == 201
        assert signup(old, "ravi").status_code == 409
    names = [u["username"] for u in json.loads(fake.state["data"])["users"]]
    assert names == ["sai", "asha"]


def test_emptied_row_is_saved_again(fake, server):
    with server() as c:
        me = auth(signup(c, "sai"))
        fake.state |= {"version": "by hand", "data": None}
        assert signup(c, "asha").status_code == 503
        assert signup(c, "asha").status_code == 201
        assert c.get("/users/me", headers=me).status_code == 200


def test_settings_are_checked(monkeypatch, tmp_path):
    def check(url, key):
        monkeypatch.setenv("SUPABASE_URL", url)
        monkeypatch.setenv("SUPABASE_SECRET_KEY", key)
        return supabase.configured()

    assert check("", " ") is None
    for url, key in [
        ("https://x.supabase.co", ""),
        ("https://x.supabase.co", "sb_publishable_1"),
        ("http://x.supabase.co", "sb_secret_1"),
    ]:
        with pytest.raises(RuntimeError, match="SUPABASE"):
            check(url, key)
    # A path given in code always means a local file.
    with TestClient(create_app(tmp_path / "state.json", "planner")) as c:
        assert signup(c, "sai").status_code == 201
    assert (tmp_path / "state.json").exists()
