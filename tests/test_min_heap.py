"""Unit tests H1-H11 for MinHeap and TopK (07_test_plan_and_milestones.md §1)."""

from __future__ import annotations

import random

import pytest

from planner.errors import EmptyHeapError, InvalidInputError
from planner.structures.min_heap import MinHeap, TopK


def test_H1_push_1000_random_pop_sorted() -> None:
    rng = random.Random(42)
    vals = [rng.randint(-10_000, 10_000) for _ in range(1000)]
    h = MinHeap()
    for v in vals:
        h.push(v, v)
    out = [h.pop()[0] for _ in range(len(vals))]
    assert out == sorted(vals)
    assert h.is_empty()


def test_H2_H11_5000_random_interleaved_vs_reference_with_check() -> None:
    rng = random.Random(123)
    h = MinHeap()
    ref: list[int] = []
    for _ in range(5000):
        if not ref or rng.random() < 0.6:
            v = rng.randint(0, 500)
            h.push(v, v)
            ref.append(v)
        else:
            ref.sort()
            expected = ref.pop(0)
            got, _ = h.pop()
            assert got == expected
        assert len(h) == len(ref)
        h._check()
    while not h.is_empty():
        ref.sort()
        assert h.pop()[0] == ref.pop(0)
        h._check()


def test_H3_duplicate_keys_fifo() -> None:
    h = MinHeap()
    for k, item in [(1, "a"), (1, "b"), (1, "c")]:
        h.push(k, item)
    assert [h.pop()[1] for _ in range(3)] == ["a", "b", "c"]


def test_H4_non_comparable_items_equal_keys() -> None:
    h = MinHeap()
    d1, d2, d3 = {"id": 1}, {"id": 2}, {"id": 3}
    h.push(5, d1)
    h.push(5, d2)
    h.push(5, d3)
    h._check()
    assert [h.pop()[1] for _ in range(3)] == [d1, d2, d3]


def test_H5_peek_does_not_change_size() -> None:
    h = MinHeap()
    h.push(10, "x")
    h.push(3, "y")
    assert h.peek() == (3, "y")
    assert len(h) == 2
    h._check()


def test_H6_empty_operations_raise() -> None:
    h = MinHeap()
    with pytest.raises(EmptyHeapError):
        h.pop()
    with pytest.raises(EmptyHeapError):
        h.peek()
    with pytest.raises(EmptyHeapError):
        h.replace_top(1, "a")


def test_H7_heapify_500_random_pairs() -> None:
    rng = random.Random(99)
    pairs = [(rng.randint(-1000, 1000), i) for i in range(500)]
    h = MinHeap.heapify(pairs)
    h._check()
    out = [h.pop()[0] for _ in range(len(pairs))]
    assert out == sorted(k for k, _ in pairs)
    h.clear()
    assert len(h) == 0 and h.is_empty()


def test_H8_replace_top() -> None:
    h = MinHeap.heapify([(1, "a"), (5, "b"), (3, "c")])
    old = h.replace_top(4, "d")
    assert old == (1, "a")
    h._check()
    assert [h.pop()[0] for _ in range(3)] == [3, 4, 5]


def test_H9_topk_basic() -> None:
    tk = TopK(3)
    for x in [5, 1, 9, 7, 3]:
        tk.offer(x, x)
    assert [k for k, _ in tk.results_desc()] == [9, 7, 5]


def test_H10_topk_tie_lowest_spot_id() -> None:
    tk = TopK(1)
    assert tk.offer((2.0, -4), "spot4") is True
    assert tk.offer((2.0, -1), "spot1") is True
    assert tk.results_desc() == [((2.0, -1), "spot1")]

    tk2 = TopK(2)
    tk2.offer((2.0, -4), 4)
    tk2.offer((2.0, -1), 1)
    assert [it for _, it in tk2.results_desc()] == [1, 4]


def test_H10_topk_invalid_k_and_small_count() -> None:
    with pytest.raises(InvalidInputError):
        TopK(0)
    with pytest.raises(InvalidInputError):
        TopK(-2)
    tk = TopK(5)
    tk.offer(2, "b")
    tk.offer(8, "a")
    assert tk.results_desc() == [(8, "a"), (2, "b")]
