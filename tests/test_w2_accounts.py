"""Sign up, sign in and sign out."""

import json

import pytest
from fastapi.testclient import TestClient

from w2 import passwords
from w2.api import create_app
from w2.repository import Repository
from w2.seed import populate

PASSWORD = "correct horse"


@pytest.fixture
def path(tmp_path):
    return tmp_path / "state.json"


@pytest.fixture
def c(path):
    with TestClient(create_app(path, "planner")) as client:
        yield client


def home(c):
    return next(n["id"] for n in c.get("/map").json()["nodes"] if n["kind"] == "home")


def signup(c, name="sai", password=PASSWORD):
    body = {"username": name, "homeNodeId": home(c), "password": password}
    return c.post("/users", json=body)


def signin(c, name="sai", password=PASSWORD):
    return c.post("/sessions", json={"username": name, "password": password})


def auth(reply):
    return {"Authorization": "Bearer " + reply.json()["token"]}


def test_sign_in_from_another_device_and_sign_out(c, path):
    first = signup(c)
    second = signin(c, "SAI")
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["token"] != first.json()["token"]
    assert second.headers["cache-control"] == "no-store"
    # Signing out ends that one sign-in, not the others.
    assert c.delete("/sessions", headers=auth(second)).status_code == 204
    assert c.get("/users/me", headers=auth(second)).status_code == 401
    assert c.get("/users/me", headers=auth(first)).status_code == 200
    assert c.delete("/sessions").status_code == 401


def test_a_taken_username_is_refused_whatever_its_capitals(c):
    assert signup(c, "Sai").status_code == 201
    again = signup(c, "sAI", "another password")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "duplicate_username")
    assert signin(c, "sai", "another password").status_code == 401


def test_wrong_name_and_wrong_password_look_the_same(c):
    signup(c)
    wrong, missing = signin(c, password="not it at all"), signin(c, "nobody")
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()
    assert wrong.json()["error"]["code"] == "wrong_login"


@pytest.mark.parametrize("password", ["", "1234567", "x" * 129, None])
def test_unsuitable_passwords_are_refused_without_repeating_them(c, password):
    reply = signup(c, password=password)
    assert reply.status_code == 422
    assert not password or password not in reply.text


def test_spaces_and_other_alphabets_count(c):
    signup(c, password="  ಕನ್ನಡ café  ")
    assert signin(c, password="ಕನ್ನಡ café").status_code == 401
    # The same letters typed on a phone that sends é as two characters.
    assert signin(c, password="  ಕನ್ನಡ cafe\u0301  ").status_code == 201


def test_only_a_salted_hash_is_kept_and_nobody_is_sent_it(c, path):
    first, second = signup(c), signup(c, "asha")
    raw = path.read_text(encoding="utf8")
    assert PASSWORD not in raw and first.json()["token"] not in raw
    (_, one), (_, two) = json.loads(raw)["passwords"]
    assert one.startswith("scrypt:") and one != two
    for route in ("/users/me", "/users?q=asha"):
        assert "scrypt" not in c.get(route, headers=auth(first)).text
    assert "scrypt" not in first.text + second.text


def test_password_survives_a_restart(c, path):
    signup(c)
    with TestClient(create_app(path, "planner")) as again:
        assert signin(again).status_code == 201


def test_guessing_is_slowed_down(c, monkeypatch):
    signup(c)
    signup(c, "asha")
    monkeypatch.setattr(passwords, "TRIES", 3)
    clock = [1000.0]
    monkeypatch.setattr(passwords, "monotonic", lambda: clock[0])
    assert signin(c, password="wrong one").status_code == 401
    assert signin(c).status_code == 201  # A right answer clears the count.
    for _ in range(3):
        assert signin(c, password="wrong one").status_code == 401
    blocked = signin(c)
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (429, "too_many_tries")
    assert signin(c, "asha").status_code == 201
    clock[0] += passwords.PAUSE + 1
    assert signin(c).status_code == 201


def test_accounts_from_before_passwords_still_load(c, path):
    first = signup(c)
    state = json.loads(path.read_text(encoding="utf8"))
    del state["passwords"]
    old = path.with_name("old.json")
    old.write_text(json.dumps(state), encoding="utf8")
    with TestClient(create_app(old, "planner")) as again:
        assert again.get("/users/me", headers=auth(first)).status_code == 200
        assert signin(again).status_code == 401
        assert signin(again, password="").status_code == 401


def test_sample_users_share_one_password(path):
    populate(Repository(path, "planner"), PASSWORD)
    with TestClient(create_app(path, "planner")) as c:
        assert signin(c, "diya").status_code == signin(c, "neha").status_code == 201
