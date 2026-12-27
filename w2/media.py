"""Photos, voice notes and files. Bytes sit beside the JSON snapshot, one file each."""

import secrets
from pathlib import Path

from .errors import ApiError

MAX_BYTES = 10 * 1024 * 1024
FILE = "application/octet-stream"


class TooLarge(ApiError):
    code, http_status = "file_too_large", 413


def sniff(data: bytes):
    """Trust the bytes, not the sender. Anything unrecognised is a plain download."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    if data.startswith(b"OggS"):
        return "audio/ogg"
    if data[4:11] in (b"ftypM4A", b"ftypmp4", b"ftypiso"):
        return "audio/mp4"
    return FILE


def kind_of(mime):
    head = mime.split("/")[0]
    return head if head in ("image", "audio") else "file"


class MediaFolder:
    def __init__(self, state_path: Path):
        self.folder = state_path.with_name(state_path.stem + "-media")

    def path(self, media_id):
        return self.folder / media_id

    def fetch(self, media_id):
        """The path of a file that is ready to be sent."""
        return self.path(media_id)

    def write(self, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        media_id = secrets.token_hex(16)
        self.path(media_id).write_bytes(data)
        return media_id

    def remove(self, media_id):
        try:
            self.path(media_id).unlink(missing_ok=True)
        except OSError:
            pass  # Still open for a download on Windows. The record is gone anyway.
