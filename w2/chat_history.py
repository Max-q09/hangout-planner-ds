"""One chat's messages: our linked list for order, our hash map to jump to any of them."""

from itertools import islice

from structures import DoublyLinkedList, HashMap

PAGE = 30


class ChatHistory:
    def __init__(self):
        self.list = DoublyLinkedList()
        # Message ID to its list node, so paging or replying never walks the chat.
        self.index = HashMap()

    def __len__(self):
        return len(self.list)

    def __iter__(self):
        return iter(self.list)

    def append(self, message):
        if message.id in self.index:
            raise ValueError("duplicate message id")
        self.index.put(message.id, self.list.append(message))

    def get(self, message_id):
        node = self.index.get(message_id)
        return node.value if node else None

    def newest(self):
        """Walk back from the latest message."""
        return self.list.iter_reverse()

    def page(self, before=None):
        """The 30 messages before a cursor, oldest first, and the next cursor."""
        start = None if before is None else self.index[before]
        messages = list(islice(self.list.iter_reverse(start), PAGE + 1))
        more = len(messages) > PAGE
        messages = messages[:PAGE]
        messages.reverse()
        return messages, messages[0].id if more else None
