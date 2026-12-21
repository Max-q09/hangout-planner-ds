"""W2's core structures. Arrays hold buckets. Each bucket is a chain of entries."""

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


class Slots:
    """Bit 0 is midnight IST. Every interval has an exclusive end."""

    FULL = (1 << 48) - 1

    def __init__(self, mask=0):
        if type(mask) is not int or not 0 <= mask <= self.FULL:
            raise ValueError("expected an unsigned 48-bit mask")
        self.mask = mask

    @staticmethod
    def _bit(i):
        if type(i) is not int or not 0 <= i < 48:
            raise ValueError("slot must be 0..47")
        return 1 << i

    def set(self, i):
        self.mask |= self._bit(i)

    def is_free(self, i):
        return bool(self.mask & self._bit(i))

    def and_(self, other):
        return Slots(self.mask & other.mask)

    def free_runs(self, min_len=4):
        if type(min_len) is not int or min_len <= 0:
            raise ValueError("min_len must be positive")
        runs, start = [], None
        # Sentinel at 48 flushes a run that ends exactly at midnight.
        for i in range(49):
            if i < 48 and self.is_free(i):
                if start is None:
                    start = i
            elif start is not None:
                if i - start >= min_len:
                    runs.append((start, i))
                start = None
        return runs


def availability(responses, min_len=4):
    """Return all runs of min_len or more, or the earliest best-attended half hour."""
    if not responses:
        return [], None
    common = Slots(Slots.FULL)
    for r in responses.values():
        common = common.and_(Slots(r.slots))
    runs = common.free_runs(min_len)
    if runs:
        return runs, None
    best, count = _busiest_half_hour(responses.values())
    if count == 0:
        return [], None
    return [], {"startSlot": best, "endSlot": best + 1, "availableCount": count}


def _busiest_half_hour(answers):
    counts = [0] * 48
    for r in answers:
        free = Slots(r.slots)
        for i in range(48):
            counts[i] += free.is_free(i)
    best = max(range(48), key=counts.__getitem__)
    return best, counts[best]


def group_duration(responses):
    """The shortest hangout anyone asked for, in half-hours, or None if nobody did."""
    asked = [r.durationSlots for r in responses.values() if r.durationSlots]
    return min(asked) if asked else None


def days_of(answer, dates):
    return dates if answer.days is None else answer.days


def schedule(responses, dates):
    """Pick the day and the runs for a closed poll.

    The first day every member can make, with a shared run as long as the group
    wants, wins. Otherwise report the half hour that most members are free,
    counting only the members who can make that day.
    Returns (date, runs, fallback, duration).
    """
    duration = group_duration(responses)
    first = dates[0]
    if not responses:
        return first, [], None, duration
    for day in dates:
        here = HashMap()
        for u, r in responses.items():
            if day in days_of(r, dates):
                here.put(u, r)
        if len(here) < len(responses):
            continue
        runs, _ = availability(here, duration or 4)
        if runs:
            return day, runs, None, duration
    top = None
    for day in dates:
        slot, count = _busiest_half_hour(
            r for r in responses.values() if day in days_of(r, dates)
        )
        if count and (top is None or count > top[0]):
            top = (count, day, slot)
    if top is None:
        return first, [], None, duration
    count, day, slot = top
    fallback = {"startSlot": slot, "endSlot": slot + 1, "availableCount": count}
    return day, [], fallback, duration


def plan_windows(runs, duration):
    """The part of each shared run the plan uses: the first `duration` half hours."""
    if not duration:
        return [tuple(r) for r in runs]
    return [(start, min(end, start + duration)) for start, end in runs]


@dataclass(slots=True)
class MessageNode:
    message: Any
    prev: MessageNode | None = None
    next: MessageNode | None = None


class ChatHistory:
    """Doubly linked list with a per-group ID index for exclusive cursors."""

    def __init__(self):
        self.head = self.tail = None
        self.index = HashMap()

    def append(self, message):
        if message.id in self.index:
            raise ValueError("duplicate message id")
        node = MessageNode(message, prev=self.tail)
        if self.tail is None:
            self.head = node
        else:
            self.tail.next = node
        self.tail = node
        self.index.put(message.id, node)

    def __iter__(self):
        node = self.head
        while node:
            yield node.message
            node = node.next

    def page(self, before=None):
        node = self.tail if before is None else self.index[before].prev
        messages = []
        while node is not None and len(messages) < 30:
            messages.append(node.message)
            node = node.prev
        messages.reverse()
        return messages, messages[0].id if node is not None else None
