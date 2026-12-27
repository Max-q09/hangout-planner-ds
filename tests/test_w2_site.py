"""The hosted setup: one server gives out the built UI and the API."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from w2 import site
from w2.site import create_site


@pytest.fixture
def dist(tmp_path):
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>Hangout</title>", encoding="utf8")
    (folder / "assets" / "index-abc123.js").write_text("1", encoding="utf8")
    return folder


def test_ui_and_api_share_one_address(tmp_path, dist):
    state = tmp_path / "state.json"
    with TestClient(create_site(state, "planner", dist)) as c:
        page = c.get("/")
        assert "Hangout" in page.text and page.headers["cache-control"] == "no-cache"
        assert "immutable" in c.get("/assets/index-abc123.js").headers["cache-control"]
        assert c.get("/api/health").json()["status"] == "ok"
        home = next(n["id"] for n in c.get("/api/map").json()["nodes"] if n["kind"] == "home")
        body = {"username": "sai", "homeNodeId": home, "password": "longenough"}
        made = c.post("/api/users", json=body)
        assert made.status_code == 201
        # Errors keep the shape the UI expects, and the state file isn't reachable.
        assert c.get("/api/groups").json()["error"]["code"] == "unauthorized"
        assert c.get("/missing.js").status_code == 404
        assert c.get("/../state.json").status_code == 404
    assert json.loads(state.read_text(encoding="utf8"))["users"][0]["username"] == "sai"
    with TestClient(create_site(state, "planner", dist)) as c:
        me = c.get("/api/users/me", headers={"Authorization": "Bearer " + made.json()["token"]})
        assert me.json()["username"] == "sai"


def test_missing_build_is_explained(tmp_path):
    with pytest.raises(RuntimeError, match="npm run build"):
        create_site(tmp_path / "state.json", "planner", tmp_path)


def test_hosted_app_pings_itself_even_after_a_failure(tmp_path, dist, monkeypatch):
    paths, twice = [], threading.Event()

    class Public(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            self.send_response(503 if len(paths) == 1 else 200)
            self.end_headers()
            if len(paths) == 2:
                twice.set()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Public)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(site, "PING_SECONDS", 0.02)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        with TestClient(create_site(tmp_path / "state.json", "planner", dist)):
            assert twice.wait(5)
    finally:
        server.shutdown()
        server.server_close()
    assert set(paths) == {"/api/health"}


def test_laptop_does_not_ping(tmp_path, dist, monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.setattr(site, "keep_awake", lambda *_: pytest.fail("pinged"))
    with TestClient(create_site(tmp_path / "state.json", "planner", dist)) as c:
        assert c.get("/api/health").status_code == 200
