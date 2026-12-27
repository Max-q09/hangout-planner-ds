"""Data structure 4: binary min-heap in an array, and TopK built on it.

The children of index i are 2i + 1 and 2i + 2, and no child is smaller than its parent.

    operation        time
    push, pop        O(log n)
    peek             O(1)
    heapify          O(n)
    TopK.offer       O(log k), so the best k of n cost O(n log k)

Used for: Dijkstra's frontier, the top 3 hangout spots, and the newest matches when
searching messages.
"""

from __future__ import annotations

from typing import Any, Iterable

from .errors import EmptyHeapError, InvalidInputError


class MinHeap:
    """Binary min-heap storing (key, seq, item) for O(log n) push/pop and FIFO ties."""

    def __init__(self) -> None:
        self._a: list[tuple[Any, int, Any]] = []
        self._seq: int = 0

    def __len__(self) -> int:
        """O(1)."""
        return len(self._a)

    def is_empty(self) -> bool:
        """O(1)."""
        return not self._a

    def clear(self) -> None:
        """O(1)."""
        self._a.clear()

    def push(self, key: Any, item: Any) -> None:
        """Insert (key, item). Time: O(log n)."""
        self._a.append((key, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._a) - 1)

    def peek(self) -> tuple[Any, Any]:
        """Return (key, item) of minimum entry without removing. Time: O(1)."""
        if not self._a:
            raise EmptyHeapError("heap is empty")
        k, _, it = self._a[0]
        return k, it

    def pop(self) -> tuple[Any, Any]:
        """Remove and return minimum (key, item). Time: O(log n)."""
        if not self._a:
            raise EmptyHeapError("heap is empty")
        k, _, it = self._a[0]
        last = self._a.pop()
        if self._a:
            self._a[0] = last
            self._sift_down(0)
        return k, it

    def replace_top(self, key: Any, item: Any) -> tuple[Any, Any]:
        """Fused pop+push at root; returns old (key, item). Time: O(log n)."""
        if not self._a:
            raise EmptyHeapError("heap is empty")
        k, _, it = self._a[0]
        self._a[0] = (key, self._seq, item)
        self._seq += 1
        self._sift_down(0)
        return k, it

    @classmethod
    def heapify(cls, pairs: Iterable[tuple[Any, Any]]) -> MinHeap:
        """Bottom-up heap construction. Time: O(n), Space: O(n)."""
        h = cls()
        h._a = [(k, s, it) for s, (k, it) in enumerate(pairs)]
        h._seq = len(h._a)
        for i in range(len(h._a) // 2 - 1, -1, -1):
            h._sift_down(i)
        return h

    def _sift_up(self, i: int) -> None:
        a = self._a
        while i > 0:
            p = (i - 1) // 2
            if a[i] < a[p]:
                a[i], a[p] = a[p], a[i]
                i = p
            else:
                break

    def _sift_down(self, i: int) -> None:
        a = self._a
        n = len(a)
        while True:
            l = 2 * i + 1
            r = l + 1
            m = i
            if l < n and a[l] < a[m]:
                m = l
            if r < n and a[r] < a[m]:
                m = r
            if m == i:
                break
            a[i], a[m] = a[m], a[i]
            i = m

    def _check(self) -> None:
        """Test-only check of heap-order invariant I1. Time: O(n)."""
        for i in range(1, len(self._a)):
            p = (i - 1) // 2
            assert self._a[p][:2] <= self._a[i][:2], f"heap violation at {i}"


class TopK:
    """Bounded min-heap retaining the k largest keys. Time: O(n log k), Space: O(k)."""

    def __init__(self, k: int) -> None:
        if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
            raise InvalidInputError(f"k must be a positive int, got {k!r}")
        self._k = k
        self._h = MinHeap()

    def offer(self, key: Any, item: Any) -> bool:
        """Offer (key, item); return True if kept. Time: O(log k)."""
        if len(self._h) < self._k:
            self._h.push(key, item)
            return True
        if key > self._h.peek()[0]:
            self._h.replace_top(key, item)
            return True
        return False

    def results_desc(self) -> list[tuple[Any, Any]]:
        """Drain kept items from best to worst. Time: O(k log k)."""
        out: list[tuple[Any, Any]] = []
        while not self._h.is_empty():
            out.append(self._h.pop())
        out.reverse()
        return out
