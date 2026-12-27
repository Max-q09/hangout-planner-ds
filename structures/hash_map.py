"""Data structure 1: hash map with separate chaining, and a hash set on top of it.

An array of buckets, each the head of a singly linked chain of entries. When the
table would pass 75% full it doubles, and every entry is linked into its new bucket.

    operation               average   worst (every key in one bucket)
    get, put, remove        O(1)      O(n)
    contains                O(1)      O(n)
    HashSet.intersection    O(min)    looks up each item of the smaller set

Used for: users, usernames, sign-in tokens, chats, members and admins, reactions,
votes, read receipts, poll answers, invite codes, live connections, the message index
of each chat, spots by activity, and the graph's nodes and adjacency lists.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class Entry:
    key: Any
    value: Any
    next: Entry | None = None


class HashMap(Mapping):
    """Mapping supplies the read-only protocol W3 expects. All storage is ours."""

    def __init__(self, capacity=8):
        if type(capacity) is not int or capacity < 2:
            raise ValueError("capacity must be at least 2")
        self.buckets = [None] * capacity
        self.size = 0

    def __len__(self):
        return self.size

    def __iter__(self):
        for head in self.buckets:
            while head is not None:
                yield head.key
                head = head.next

    def _find(self, key):
        item = self.buckets[hash(key) % len(self.buckets)]
        while item is not None and item.key != key:
            item = item.next
        return item

    def __getitem__(self, key):
        item = self._find(key)
        if item is None:
            raise KeyError(key)
        return item.value

    def get(self, key, default=None):
        item = self._find(key)
        return default if item is None else item.value

    def contains(self, key):
        return self._find(key) is not None

    __contains__ = contains

    def put(self, key, value):
        item = self._find(key)
        if item is not None:
            item.value = value
            return
        if (self.size + 1) * 4 > 3 * len(self.buckets):
            self._resize()
        i = hash(key) % len(self.buckets)
        self.buckets[i] = Entry(key, value, self.buckets[i])
        self.size += 1

    def _resize(self):
        old = self.buckets
        self.buckets = [None] * (2 * len(old))
        for item in old:
            while item is not None:
                following = item.next
                i = hash(item.key) % len(self.buckets)
                item.next = self.buckets[i]
                self.buckets[i] = item
                item = following

    def remove(self, key):
        i = hash(key) % len(self.buckets)
        previous, item = None, self.buckets[i]
        while item is not None:
            if item.key == key:
                if previous is None:
                    self.buckets[i] = item.next
                else:
                    previous.next = item.next
                self.size -= 1
                return True
            previous, item = item, item.next
        return False


class HashSet:
    def __init__(self, values=()):
        self.table = HashMap()
        for value in values:
            self.add(value)

    def add(self, value):
        self.table.put(value, True)

    def remove(self, value):
        return self.table.remove(value)

    def contains(self, value):
        return self.table.contains(value)

    __contains__ = contains

    def __iter__(self):
        return iter(self.table)

    def __len__(self):
        return len(self.table)

    def intersection(self, other):
        small, large = (self, other) if len(self) <= len(other) else (other, self)
        return HashSet(v for v in small if v in large)
