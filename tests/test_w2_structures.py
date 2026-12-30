import random
from itertools import combinations
from types import SimpleNamespace

import pytest

from structures import HashMap, HashSet, Slots
from w2.availability import availability, good_times
from w2.chat_history import ChatHistory


class Collides(int):
    def __hash__(self):
        return 42


def test_collisions_resize_replace_remove():
    table = HashMap(4)
    for i in range(3):
        table.put(Collides(i), i)
    assert len(table.buckets) == 4
    table.put(Collides(1), None)
    assert table.contains(Collides(1)) and table.get(Collides(1)) is None
    assert len(table) == 3 and len(table.buckets) == 4
    for i in range(3, 100):
        table.put(Collides(i), i)
    assert len(table.buckets) == 256
    for i in (99, 1, 48, 0):
        assert table.remove(Collides(i))
        assert not table.remove(Collides(i))
    assert sorted(table.values()) == [i for i in range(100) if i not in (99, 1, 48, 0)]
    with pytest.raises(KeyError):
        table[Collides(100)]


def test_map_random_oracle():
    rng = random.Random(2)
    actual, expected = HashMap(), {}
    for i in range(3000):
        key = rng.randrange(-100, 100)
        if rng.random() < 0.6:
            actual.put(key, i)
            expected[key] = i
        else:
            assert actual.remove(key) == (key in expected)
            expected.pop(key, None)
        assert len(actual) == len(expected)
        assert actual.get(key) == expected.get(key)
    assert dict(actual.items()) == expected


def test_set():
    a, b = HashSet([1, 2, 3, 3]), HashSet([2, 3, 4])
    assert len(a) == 3 and sorted(a.intersection(b)) == [2, 3]
    assert a.remove(3) and 3 not in a and 3 in b


def test_midnight_and_boundary():
    s = Slots()
    assert s.free_runs() == []
    for i in (0, 1, 2, 31, 32, 33, 34, 44, 45, 46, 47):
        s.set(i)
    assert s.and_(Slots(Slots.FULL)).free_runs(4) == [(31, 35), (44, 48)]
    assert Slots(Slots.FULL).free_runs() == [(0, 48)]
    assert s.and_(Slots()).mask == 0
    assert s.is_free(47)


@pytest.mark.parametrize("bad", [-1, True, 1 << 48, 1.1, "5"])
def test_bad_masks(bad):
    with pytest.raises(ValueError):
        Slots(bad)
    with pytest.raises(ValueError):
        Slots().set(bad)


def test_random_slots_against_brute_force():
    rng = random.Random(41)
    for _ in range(500):
        masks = [rng.getrandbits(48) for _ in range(rng.randint(1, 6))]
        answers = HashMap()
        for i, mask in enumerate(masks):
            answers.put(i, SimpleNamespace(slots=mask))
        runs, fallback = availability(answers)
        counts = [sum((m >> i) & 1 for m in masks) for i in range(48)]
        actual = [i for start, end in runs for i in range(start, end)]
        possible = set()
        for start in range(45):
            if min(counts[start : start + 4]) == len(masks):
                possible.update(range(start, start + 4))
        assert sorted(possible) == actual
        if actual:
            assert fallback is None
        else:
            assert fallback["startSlot"] == counts.index(max(counts))


def test_61_messages():
    h = ChatHistory()
    assert h.page() == ([], None)
    for i in range(61):
        h.append(SimpleNamespace(id=i))
    h.list._check()
    page, cursor = h.page()
    assert cursor == 31
    earlier, cursor = h.page(cursor)
    assert cursor == 1
    first, cursor = h.page(cursor)
    assert cursor is None
    assert [m.id for m in first + earlier + page] == list(range(61))
    assert h.page(0) == ([], None)
    with pytest.raises(KeyError):
        h.page(999)


def test_agree_finds_the_largest_group():
    """Compare with trying every group of people at every time."""
    rng = random.Random(11)
    dates = ["2027-01-02", "2027-01-03"]
    # (activity, price, opens, closes)
    places = [("cafe", 100, 20, 30), ("movie", 300, 26, 40), ("park", 0, 12, 24)]

    def fits(answers, window):
        cap = min(r.budgetMax for r in answers.values())
        tags = [t for r in answers.values() for t in r.activities]
        return any(
            tag in tags and price <= cap and opens <= window[0] and window[1] <= closes
            for tag, price, opens, closes in places
        )

    planned = 0
    for _ in range(300):
        people = {}
        for i in range(rng.randint(1, 5)):
            start = rng.randint(10, 30)
            people[f"u{i}"] = SimpleNamespace(
                slots=(1 << min(48, start + rng.randint(6, 18))) - (1 << start),
                budgetMax=rng.choice([0, 100, 400]),
                activities=[rng.choice(["cafe", "movie", "park"])],
                days=rng.choice([None, dates[:1], dates[1:]]),
                durationSlots=4,
            )
        sizes = [
            size
            for size in range(len(people) // 2 + 1, len(people) + 1)
            for group in combinations(people, size)
            for day in dates
            for start in range(45)
            if all(
                (people[u].days is None or day in people[u].days)
                and (people[u].slots >> start) & 15 == 15
                for u in group
            )
            and fits({u: people[u] for u in group}, (start, start + 4))
        ]
        found = good_times(people, dates, fits, 3)
        assert bool(found) == bool(sizes)
        planned += bool(found)
        for day, _, window, out, _ in found:
            assert len(people) - len(out) == max(sizes)
            assert fits({u: r for u, r in people.items() if u not in out}, window)
        spans = [(day, *window) for day, _, window, _, _ in found]
        for (d1, s1, e1), (d2, s2, e2) in combinations(spans, 2):
            assert d1 != d2 or e1 <= s2 or e2 <= s1
    assert 60 < planned < 300
