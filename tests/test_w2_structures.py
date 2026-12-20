import ast
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from w2.structures import ChatHistory, HashMap, HashSet, Slots, availability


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
    assert h.head.prev is None and h.tail.next is None
    assert h.tail.prev.next is h.tail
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


def test_no_native_backing_containers():
    tree = ast.parse(Path("w2/structures.py").read_text(encoding="utf8"))
    for n in ast.walk(tree):
        assert not isinstance(n, (ast.Set, ast.SetComp, ast.DictComp))
        if isinstance(n, ast.Dict):
            assert [field.value for field in n.keys] == [
                "startSlot",
                "endSlot",
                "availableCount",
            ]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            assert n.func.id not in ("dict", "set", "deque", "defaultdict")
