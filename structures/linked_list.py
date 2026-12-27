"""Data structure 5: doubly linked list with a sentinel at each end.

The sentinels mean inserting or removing never has to special-case an empty list.

    operation                                  time
    append, prepend, insert_*, remove          O(1), given the node
    move_before                                O(1), relinks without copying
    find                                       O(n)

Used for: the messages of each chat (w2/chat_history.py pages backwards from any
message) and the stops of an itinerary (drag to reorder is one move_before).
"""

from __future__ import annotations

from typing import Any, Callable, Iterator

from .errors import InvalidInputError


class DNode:
    """One node in a DoublyLinkedList."""

    __slots__ = ("value", "prev", "next", "_owner")

    def __init__(self, value: Any = None, owner: DoublyLinkedList | None = None) -> None:
        self.value = value
        self.prev: DNode | None = None
        self.next: DNode | None = None
        self._owner: DoublyLinkedList | None = owner


class DoublyLinkedList:
    """Doubly linked list with head/tail sentinels. O(1) insert, remove, and move_before."""

    def __init__(self) -> None:
        self.head = DNode(owner=self)
        self.tail = DNode(owner=self)
        self.head.next = self.tail
        self.tail.prev = self.head
        self._size: int = 0

    def __len__(self) -> int:
        """O(1)."""
        return self._size

    def _link_between(self, node: DNode, a: DNode, b: DNode) -> None:
        node.prev = a
        node.next = b
        a.next = node
        b.prev = node

    def _unlink(self, node: DNode) -> None:
        assert node.prev is not None and node.next is not None
        node.prev.next = node.next
        node.next.prev = node.prev
        node.prev = None
        node.next = None
        node._owner = None

    def _require_real(self, node: Any) -> DNode:
        if not isinstance(node, DNode) or node._owner is not self or node is self.head or node is self.tail:
            raise InvalidInputError("node is not a live member of this list")
        return node

    def insert_after(self, node: DNode, value: Any) -> DNode:
        """Insert value immediately after node (node may be head sentinel). Time: O(1)."""
        if not isinstance(node, DNode) or node._owner is not self or node is self.tail:
            raise InvalidInputError("cannot insert_after invalid node or tail")
        new_node = DNode(value, owner=self)
        assert node.next is not None
        self._link_between(new_node, node, node.next)
        self._size += 1
        return new_node

    def insert_before(self, node: DNode, value: Any) -> DNode:
        """Insert value immediately before node (node may be tail sentinel). Time: O(1)."""
        if not isinstance(node, DNode) or node._owner is not self or node is self.head:
            raise InvalidInputError("cannot insert_before invalid node or head")
        assert node.prev is not None
        return self.insert_after(node.prev, value)

    def append(self, value: Any) -> DNode:
        """Insert value at end of list. Time: O(1)."""
        return self.insert_before(self.tail, value)

    def prepend(self, value: Any) -> DNode:
        """Insert value at start of list. Time: O(1)."""
        return self.insert_after(self.head, value)

    def remove(self, node: DNode) -> Any:
        """Unlink and return value of a live node. Time: O(1)."""
        self._require_real(node)
        val = node.value
        self._unlink(node)
        self._size -= 1
        return val

    def move_before(self, node: DNode, target: DNode | None) -> None:
        """Move live node before target (None = move to end). Time: O(1)."""
        self._require_real(node)
        if target is None:
            target = self.tail
        elif not isinstance(target, DNode) or target._owner is not self or target is self.head:
            raise InvalidInputError("invalid target node for move_before")
        if node is target or node.next is target:
            return
        self._unlink(node)
        node._owner = self
        assert target.prev is not None
        self._link_between(node, target.prev, target)

    def find(self, predicate: Callable[[Any], bool]) -> DNode | None:
        """Return first node whose value satisfies predicate, or None. Time: O(n)."""
        for n in self.iter_nodes():
            if predicate(n.value):
                return n
        return None

    def iter_nodes(self) -> Iterator[DNode]:
        """Yield live DNodes forward. Time: O(n)."""
        cur = self.head.next
        while cur is not None and cur is not self.tail:
            yield cur
            cur = cur.next

    def __iter__(self) -> Iterator[Any]:
        """Yield values forward. Time: O(n)."""
        for n in self.iter_nodes():
            yield n.value

    def iter_reverse(self, before: DNode | None = None) -> Iterator[Any]:
        """Yield values backwards, from the end or from just before a live node.

        Lazy, so reading one page of k values costs O(k) however long the list is.
        """
        cur = self.tail.prev if before is None else self._require_real(before).prev
        while cur is not None and cur is not self.head:
            yield cur.value
            cur = cur.prev

    def to_list(self) -> list[Any]:
        """Return a plain Python list of all values in order. Time: O(n)."""
        return list(self)

    def _check(self) -> None:
        """Test-only verification of invariants L1-L3. Time: O(n)."""
        assert self.head.prev is None and self.tail.next is None
        fwd: list[DNode] = []
        cur = self.head.next
        while cur is not self.tail:
            assert cur is not None and cur._owner is self
            assert cur.prev is not None and cur.prev.next is cur
            assert cur.next is not None and cur.next.prev is cur
            fwd.append(cur)
            cur = cur.next
        assert len(fwd) == self._size
        bwd: list[DNode] = []
        cur = self.tail.prev
        while cur is not self.head:
            assert cur is not None
            bwd.append(cur)
            cur = cur.prev
        bwd.reverse()
        assert fwd == bwd
