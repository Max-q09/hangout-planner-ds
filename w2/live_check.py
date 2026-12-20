"""Optional Node integration check in a disposable localhost server."""

import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

from .api import create_app
from .engines import HAS_ALTERNATE, HAS_PLANNER, ROOT


def check(mode):
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        app = create_app(Path(tmp) / "test.json", mode)
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            limit = time.monotonic() + 15
            while not server.started:
                if time.monotonic() > limit or not thread.is_alive():
                    raise RuntimeError("Local server could not start")
                time.sleep(0.02)
            print("Checking", mode, flush=True)
            subprocess.run(
                [
                    "node",
                    str(ROOT / "tests/w2-live.mjs"),
                    f"http://127.0.0.1:{sock.getsockname()[1]}",
                ],
                check=True,
                timeout=30,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    check("stub")
    if HAS_PLANNER:
        check("planner")
    if HAS_ALTERNATE:
        check("alternate")
