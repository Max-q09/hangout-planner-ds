"""Data structure 2: bitmask. One day of free time as a single 48-bit integer.

Bit i is the half-hour starting at i * 30 minutes, so ANDing everyone's integers
leaves exactly the half-hours they all share.

    operation        time
    set, is_free     O(1)
    and_, covers     O(1), one machine instruction per person
    free_runs        O(48), a single scan

Used for: each person's free time in a hangout poll, and the shared window.
"""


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

    def covers(self, other):
        """True if every half-hour in other is free here too."""
        return self.mask & other.mask == other.mask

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
