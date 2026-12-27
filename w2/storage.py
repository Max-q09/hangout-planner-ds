"""Single-writer JSON file. Refuse a stale save if the file changed externally."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .errors import ConflictError


class StateMoved(ConflictError):
    """Another server saved first, as happens while a host swaps old for new."""

    def __init__(self, latest):
        super().__init__("The app just moved to a new server. Try again.", code="state_moved")
        self.latest = latest


class SnapshotFile:
    def __init__(self, path: Path):
        self.path = path
        self.previous = self.read()

    def read(self):
        try:
            return self.path.read_text(encoding="utf8")
        except FileNotFoundError:
            return None

    def write(self, data: str):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(
                "w", encoding="utf8", dir=self.path.parent, delete=False
            ) as stream:
                temp = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if self.read() != self.previous:
                raise ConflictError(
                    "State changed on disk. Restart the server with the latest snapshot.",
                    code="state_changed",
                )
            os.replace(temp, self.path)
            self.previous = data
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
