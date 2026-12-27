"""The whole app on one address, for hosting: the built UI at /, the API under /api.

Build the UI first (npm run build in frontend), then run uvicorn --factory w2.site:create_site.
On the laptop, Vite does this job instead, so RUN_DEMO.cmd doesn't use this file.
"""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.request import Request, urlopen

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import create_app
from .engines import ROOT

DIST = ROOT / "frontend" / "dist"
# Render's free plan sleeps after 15 quiet minutes, which erases the saved data.
PING_SECONDS = 5 * 60


async def keep_awake(address, every, touch=None):
    """Visit our own public address, because only requests from outside count."""

    # Some firewalls turn away Python's default User-Agent.
    request = Request(address + "/api/health", headers={"User-Agent": "hangout-ping"})

    def visit():
        with urlopen(request, timeout=30) as reply:
            reply.read()
        if touch:
            touch()

    while True:
        await asyncio.sleep(every)
        try:
            await asyncio.to_thread(visit)
        except Exception as exc:
            print("Keep-awake ping failed:", exc, flush=True)


class Site(StaticFiles):
    """Built files have a hash in their name, so only the page itself can go stale."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        hashed = Path(full_path).parent.name == "assets"
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if hashed else "no-cache"
        )
        return response


def create_site(path=None, mode=None, dist=DIST):
    if not (Path(dist) / "index.html").is_file():
        raise RuntimeError("Build the UI first: run npm run build in frontend")
    api = create_app(path, mode)

    @asynccontextmanager
    async def lifespan(_):
        # A mounted app doesn't get startup and shutdown on its own.
        async with api.router.lifespan_context(api):
            # Render sets this address. Nothing is pinged on the laptop.
            address = os.getenv("RENDER_EXTERNAL_URL")
            touch = getattr(api.state.repo.storage, "touch", None)
            ping = address and asyncio.create_task(
                keep_awake(address, PING_SECONDS, touch)
            )
            try:
                yield
            finally:
                if ping:
                    ping.cancel()

    site = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    site.state.api = api
    site.mount("/api", api)
    site.mount("/", Site(directory=dist, html=True))
    return site
