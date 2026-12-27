"""Live updates: one event stream per open tab or phone, held in memory only."""

import asyncio
import json
from threading import Lock

from structures import HashMap

BACKLOG = 500


class Stream:
    def __init__(self, loop):
        self.loop = loop
        self.queue = asyncio.Queue()

    def put(self, data):
        # A device this far behind is gone or asleep. End its stream, and it will
        # reconnect and reload instead of working through a stale backlog.
        if self.queue.qsize() < BACKLOG:
            self.queue.put_nowait(data)
        elif self.queue.qsize() == BACKLOG:
            self.queue.put_nowait(None)


class Hub:
    """Requests run on worker threads, so events hop to each stream's event loop."""

    def __init__(self):
        self.lock = Lock()
        self.streams = HashMap()

    def online(self, uid):
        with self.lock:
            return bool(self.streams.get(uid))

    def everyone(self):
        with self.lock:
            return list(self.streams)

    def open(self, uid):
        stream = Stream(asyncio.get_running_loop())
        with self.lock:
            self.streams.put(uid, [*self.streams.get(uid, []), stream])
        return stream

    def close(self, uid, stream):
        """Return True when that was the user's last open stream."""
        with self.lock:
            rest = [s for s in self.streams.get(uid, []) if s is not stream]
            if rest:
                self.streams.put(uid, rest)
            else:
                self.streams.remove(uid)
            return not rest

    def push(self, uid, event):
        with self.lock:
            streams = self.streams.get(uid, [])
        if not streams:
            return
        data = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        for stream in streams:
            try:
                stream.loop.call_soon_threadsafe(stream.put, data)
            except RuntimeError:
                pass  # That event loop has already shut down.
