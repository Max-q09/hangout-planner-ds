"""Run the four-person acceptance scenario in isolation, with a real restart."""

from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi.testclient import TestClient

from .api import create_app
from .engines import selected_mode
from .seed import populate

TAGS = ["cafe", "food", "park", "movie", "shopping", "gaming"]


def example_answer(i):
    start, end = [(22, 38), (23, 39), (24, 40), (22, 39)][i]
    return {
        "activities": TAGS[i:] + TAGS[:i],
        "budgetMax": [500, 600, 550, 650][i],
        "slots": (1 << end) - (1 << start),
    }


def invite(client, host, guest, username, gid=None):
    """One person invites another by username, who accepts. Returns the host's chat."""
    sent = client.post("/asks", headers=host, json={"username": username, "groupId": gid})
    sent.raise_for_status()
    ask = client.get("/asks", headers=guest).json()[-1]
    chat = client.post(f"/asks/{ask['id']}/accept", headers=guest)
    chat.raise_for_status()
    return client.get("/groups/" + chat.json()["id"], headers=host).json()


def vote_in(client, headers, pid, option=0):
    """Vote until the group has chosen. Returns the poll as the first voter sees it."""
    base = "/polls/" + pid
    for person in headers:
        if not client.get(base, headers=headers[0]).json()["voting"]:
            break
        client.put(base + "/vote", headers=person, json={"option": option}).raise_for_status()
    return client.get(base, headers=headers[0]).json()


def run(path, mode, samples=1):
    with TestClient(create_app(path, mode)) as client:
        people = populate(client.app.state.repo)
        headers = [{"Authorization": "Bearer " + key} for _, key in people]
        client.headers.update(headers[0])
        print(f"Bengaluru | {mode} | RVCE after class")
        client.post(
            "/groups/g1/messages", json={"text": "Saturday after lab?"}
        ).raise_for_status()
        poll = client.post(
            "/groups/g1/polls",
            json={
                "date": str(
                    date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
                )
            },
        )
        poll.raise_for_status()
        base = "/polls/" + poll.json()["id"]
        for i, (u, _) in enumerate(people[:4]):
            client.post(
                base + "/responses", headers=headers[i], json=example_answer(i)
            ).raise_for_status()
            print(
                f"  {u.username:8s} home {u.homeNodeId}, budget INR {example_answer(i)['budgetMax']}"
            )
        start = perf_counter()
        result = client.post(base + "/close")
        result.raise_for_status()
        assert result.json()["commonSlots"] == [[24, 38]]
        plans = result.json()["options"]
        assert len(plans) == 3 and result.json()["voting"]
        ranked = client.get(base + "/recommendations")
        ranked.raise_for_status()
        elapsed = perf_counter() - start
        recs = ranked.json()["recommendations"]
        assert len(recs) == 3 and elapsed < 2
        print(f"12:00 - 19:00 IST | close + top 3 in {elapsed * 1000:.1f} ms")
        for r in recs:
            spot = r["spot"]
            assert spot["priceLevel"] <= 500
            assert len(r["perUser"]) == 4
            times = []
            for u, _ in people[:4]:
                route = r["perUser"][u.id]
                assert (
                    route["path"][0] == u.homeNodeId
                    and route["path"][-1] == spot["nodeId"]
                )
                times.append(route["minutes"])
            print(
                f"  {r['rank']}. {spot['displayName']} | INR {spot['priceLevel']} | minutes {times}"
            )
        if mode == "stub":
            assert ranked.json()["diagnostics"]["stub"]
            print(
                "PASS | W2 only. The three venues, times and paths are fixed examples."
            )
            return
        chosen = vote_in(client, headers[:4], poll.json()["id"], 1)
        assert chosen["chosen"] == 1 and len(chosen["votes"]) == 3
        print("  Voted for plan 2 of 3. The third vote decided it")
        plan = client.get(base + "/itinerary").json()
        assert plan["stops"] == plans[1]["stops"]
        assert 2 <= len(plan["stops"]) <= 4
        order = [s["spotId"] for s in plan["stops"]]
        revised = client.patch(
            base + "/itinerary",
            json={"ops": [{"op": "move", "spotId": order[0], "beforeSpotId": None}]},
        )
        revised.raise_for_status()
        assert [s["spotId"] for s in revised.json()["stops"]] == order[1:] + order[:1]
        assert client.get(base + "/itinerary").json() == revised.json()
        if samples > 1:
            times = []
            for _ in range(samples):
                start = perf_counter()
                client.get(base + "/recommendations").raise_for_status()
                times.append((perf_counter() - start) * 1000)
            times.sort()
            print(
                f"  GET results n={samples} median {times[samples // 2]:.2f} ms, p95 {times[(95 * samples - 1) // 100]:.2f} ms"
            )
    with TestClient(create_app(path, mode)) as again:
        assert (
            again.get(base + "/itinerary", headers=headers[0]).json() == revised.json()
        )
        assert (
            again.get(base + "/recommendations", headers=headers[2]).json()
            == ranked.json()
        )
        print("PASS | 4 routes per result and edited itinerary verified after restart")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        run(Path(tmp) / "demo.json", selected_mode(), 100)
