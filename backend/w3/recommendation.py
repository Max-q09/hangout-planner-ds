"""W3 ranking. W2 supplies the already intersected common availability."""
from math import inf
from .graph import CITY, network
from .heap import MinHeap


def windows(commonSlots):
    """Accept W2 free runs as half-open slot pairs, or the intersected 48-bit mask."""
    if type(commonSlots) is int:
        if not 0 <= commonSlots < (1 << 48):
            raise ValueError("expected a 48-bit mask")
        start = None
        result = []
        for i in range(49):
            if commonSlots & (1 << i):
                if start is None:
                    start = i
            elif start is not None:
                result.append((start, i))
                start = None
        return result
    pairs = list(commonSlots)
    if len(pairs) == 2 and all(type(x) is int for x in pairs):
        pairs = [pairs]
    result = []
    for a, b in pairs:
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= 48:
            raise ValueError("expected half-open ranges within [0,48]")
        result.append((a, b))
    return sorted(result)


def open_for(spot, window):
    return spot['opensAt'] <= window[0] and window[1] <= spot['closesAt']


def recommend(responses, commonSlots, k=3):
    """Return up to k eligible spots using the PRD score, with one tree per member.

    responses.items() yields (userId, response) pairs from W2's map or JSON.
    Only result records use dictionaries. No map is used to implement the heap,
    graph or itinerary. A zero-rupee limit admits free spots with full budget fit.
    """
    if type(k) is not int or k < 0:
        raise ValueError("k must be a non-negative integer")
    entries = list(responses.items())
    runs = windows(commonSlots)
    if not entries or not runs or not k:
        return []
    for _, r in entries:
        if type(r['budgetMax']) is not int or r['budgetMax'] < 0:
            raise ValueError("budgets must be non-negative integer rupee amounts")
    cap = min(r['budgetMax'] for _, r in entries)
    trees = [network.dijkstra(r['homeNodeId']) for _, r in entries]
    heap = MinHeap()
    for spot in CITY['spots']:
        price = spot['priceLevel']
        if price > cap or not any(open_for(spot, run) for run in runs):
            continue
        votes = sum(any(tag in r['activities'] for tag in spot['tags']) for _,r in entries)
        if votes == 0:
            continue
        dest = spot['nodeId']
        times = [t.minutes[dest] for t in trees]
        longest = max(times)
        if longest == inf:
            continue
        spread = longest - min(times)
        share = votes / len(entries)
        fit = 1 - price / cap if cap else 1.0
        score = 3 * share + fit - 2 * (longest / 60) - (spread / 60)
        # Negating makes a min-heap return the highest score. Prefer a shorter
        # worst trip on ties, then a smaller gap and finally a stable spot ID.
        # Scale the score by 60 * member count * max(1, cap) to compare
        # exact integers. This keeps floating-point noise out of tie breaks.
        n, divisor = len(entries), max(1, cap)
        key = (180 * votes * divisor + 60 * n * (divisor-price)
               - (2*longest+spread) * n * divisor)
        heap.push((-key, longest, spread, spot['id'], score))

    results = []
    while heap and len(results) < k:
        _, _, _, i, score = heap.pop()
        dest = CITY['spots'][i]['nodeId']
        per_user = {
            uid: dict(minutes=t.minutes[dest], costRs=t.costs[dest], path=t.path(dest))
            for (uid, _), t in zip(entries, trees)
        }
        results.append(dict(spotId=i, score=score, perUser=per_user))
    return results
