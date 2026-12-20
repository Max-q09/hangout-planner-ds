"""Doubly linked itinerary stops."""
class Link:
    def __init__(self, value):
        self.value = value
        self.prev = self.next = self


class StopList:
    """Circular sentinel avoids special cases at either end. Values are unique IDs."""
    def __init__(self, values=()):
        self.root = Link(None)
        for value in values:
            self.insert_after(self.root.prev.value, value)

    def __iter__(self):
        cur = self.root.next
        while cur is not self.root:
            yield cur.value
            cur = cur.next

    def _find(self, value):
        cur = self.root.next
        while cur is not self.root:
            if cur.value == value:
                return cur
            cur = cur.next
        raise ValueError("stop missing from itinerary")

    @staticmethod
    def _after(anchor, node):
        node.prev, node.next = anchor, anchor.next
        anchor.next.prev = node
        anchor.next = node

    def insert_after(self, after, value):
        if value is None or value in self:
            raise ValueError("invalid or duplicate stop")
        self._after(self.root if after is None else self._find(after), Link(value))

    def remove(self, value):
        node = self._find(value)
        node.prev.next, node.next.prev = node.next, node.prev
        node.prev = node.next = node
        return node

    def move_before(self, value, before=None):
        anchor = self.root if before is None else self._find(before)
        if value == before and before is not None:
            return
        node = self.remove(value)
        self._after(anchor.prev, node)
