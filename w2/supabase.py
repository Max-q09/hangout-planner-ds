"""Save to Supabase instead of a local file, so a host that wipes its disk loses nothing.

Everything still runs on our own structures in memory. Supabase holds the saved copy:
one row with the same JSON as the local file, and one row per photo or file.
"""

import base64
import os
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from .errors import NotFoundError
from .media import MediaFolder
from .storage import StateMoved

STATE, MEDIA = "hangout_state", "hangout_media"


def configured():
    """The project's (url, key), or None to save to a local file."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not url and not key:
        return None
    if not url or not key:
        raise RuntimeError("Set both SUPABASE_URL and SUPABASE_SECRET_KEY, or neither")
    if not key.startswith("sb_secret_"):
        raise RuntimeError("SUPABASE_SECRET_KEY must be a secret key, starting sb_secret_")
    if not url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
        raise RuntimeError("SUPABASE_URL must start with https://, to keep the key private")
    return url, key


class Supabase:
    def __init__(self, url, key, transport=None):
        self.client = httpx.Client(
            base_url=url.rstrip("/").removesuffix("/rest/v1") + "/rest/v1",
            headers={"apikey": key, "User-Agent": "hangout-planner"},
            timeout=15,
            transport=transport,
        )

    def call(self, method, table, params=None, body=None):
        """Raise OSError on any failure. The API already answers that with a 503."""
        prefer = "return=minimal" if method == "POST" else "return=representation"
        try:
            reply = self.client.request(
                method, "/" + table, params=params, json=body, headers={"Prefer": prefer}
            )
            reply.raise_for_status()
            return reply.json() if reply.content else []
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            hint = {401: " Check SUPABASE_SECRET_KEY.", 404: " Run supabase/setup.sql."}
            problem = f"Supabase answered {status}.{hint.get(status, '')}"
        except (httpx.HTTPError, ValueError) as exc:
            problem = f"Supabase could not be reached ({type(exc).__name__})."
        print(problem, flush=True)
        raise OSError(problem)


class SupabaseState:
    """Stands in for SnapshotFile. A save only lands on the version this server last saw."""

    def __init__(self, supabase):
        self.supabase = supabase
        self.lost = None
        self.previous = self.read()

    def _row(self, columns):
        rows = self.supabase.call("GET", STATE, {"id": "eq.1", "select": columns})
        if not rows:
            raise RuntimeError("The saved state row is missing. Run supabase/setup.sql")
        return rows[0]

    def read(self):
        row = self._row("version,data")
        self.version, self.previous = row["version"], row["data"]
        return self.previous

    def touch(self):
        """Free Supabase projects pause after a week without queries."""
        self._row("version")

    def write(self, data):
        if self.lost:
            # The last save failed without a clear answer, so it may have landed.
            found = self._row("version")["version"]
            if found == self.lost:
                self.version = found
            self.lost = None
        version = str(uuid4())
        try:
            saved = self.supabase.call(
                "PATCH",
                STATE,
                {"id": "eq.1", "version": f"eq.{self.version}", "select": "version"},
                {"version": version, "data": data, "saved_at": datetime.now(UTC).isoformat()},
            )
        except OSError:
            self.lost = version
            raise
        if not saved:
            latest = self.read()
            if latest is None:
                raise OSError("The saved row was emptied while the app was running.")
            if self.version != version:
                raise StateMoved(latest)
        self.version, self.previous = version, data


class SupabaseMedia(MediaFolder):
    """Files live in Supabase. The local folder is only a cache for serving them."""

    def __init__(self, state_path, supabase):
        super().__init__(state_path)
        self.supabase = supabase

    def write(self, data):
        media_id = super().write(data)
        try:
            row = {"id": media_id, "data": base64.b64encode(data).decode("ascii")}
            self.supabase.call("POST", MEDIA, body=row)
        except OSError:
            super().remove(media_id)
            raise
        return media_id

    def remove(self, media_id):
        super().remove(media_id)
        try:
            self.supabase.call("DELETE", MEDIA, {"id": f"eq.{media_id}", "select": "id"})
        except OSError:
            pass  # Nothing refers to it any more. It only takes up space.

    def fetch(self, media_id):
        path = self.path(media_id)
        if not path.exists():
            rows = self.supabase.call("GET", MEDIA, {"id": f"eq.{media_id}", "select": "data"})
            if not rows:
                raise NotFoundError("File not found", code="media_not_found")
            self.folder.mkdir(parents=True, exist_ok=True)
            part = path.with_name(f"{media_id}.{uuid4().hex}")
            part.write_bytes(base64.b64decode(rows[0]["data"]))
            part.replace(path)
        return path
