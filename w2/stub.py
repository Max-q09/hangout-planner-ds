"""Week-three W2 fixture. These fixed results only exercise the API contract."""

from collections.abc import Mapping

FIXED = (
    ("Cubbon Green", "park", 0),
    ("Jayanagar Coffee Corner", "cafe", 100),
    ("Koramangala Kitchen", "food", 200),
)


def city():
    homes = [{"id": i, "kind": "home", "x": i % 4, "y": i // 4} for i in range(12)]
    nodes = [{"id": 12 + i, "kind": "spot", "x": i, "y": 3} for i in range(3)]
    spots = [
        {
            "id": i,
            "nodeId": 12 + i,
            "name": name,
            "tags": [tag],
            "priceLevel": price,
            "opensAt": 0,
            "closesAt": 48,
        }
        for i, (name, tag, price) in enumerate(FIXED)
    ]
    return {"nodes": homes + nodes, "edges": [], "spots": spots, "stub": True}


def recommend(responses, commonSlots, k=3):
    """Fixed display order and sample times, with a real budget guard. No graph."""
    if type(k) is not int or k < 0:
        raise ValueError("k must be a nonnegative integer")
    if not commonSlots or not responses or k == 0:
        return []

    def read(r, key):
        return r[key] if isinstance(r, Mapping) else getattr(r, key)

    cap = min(read(r, "budgetMax") for r in responses.values())
    results = []
    for i, (_, tag, price) in enumerate(FIXED):
        if len(results) == k:
            break
        if not any(tag in read(r, "activities") for r in responses.values()):
            continue
        if price > cap:
            continue
        per_user = {
            uid: {
                "minutes": 10 + 5 * i,
                "costRs": 0,
                "path": [read(r, "homeNodeId"), 12 + i],
            }
            for uid, r in responses.items()
        }
        results.append(
            {"spotId": i, "score": float(3 - i), "perUser": per_user, "stub": True}
        )
    return results
