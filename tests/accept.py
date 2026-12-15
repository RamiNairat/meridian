"""Boot from an empty home and run browser tests, never touching local uploads."""

import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as home:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        MERIDIAN_HOME=home,
        MERIDIAN_READ_ONLY="1" if "--public" in sys.argv else "0",
        MERIDIAN_URL=origin,
    )
    if "--fallback" in sys.argv:
        env["MERIDIAN_INTERACTIVE_SECONDS"] = "0"
    t = perf_counter()
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "meridian.api:app",
            "--port",
            str(port),
            "--no-access-log",
        ],
        cwd=root,
        env=env,
    )
    try:
        for i in range(240):
            if server.poll() is not None:
                raise RuntimeError("Server stopped during boot")
            try:
                with urllib.request.urlopen(origin, timeout=1) as res:
                    if res.status == 200:
                        break
            except OSError:
                sleep(0.25)
        print("HTTP startup seconds", round(perf_counter() - t, 3), flush=True)
        script = "tests/public.mjs" if "--public" in sys.argv else "tests/journey.mjs"
        if "--fallback" in sys.argv:
            script = "tests/fallback.mjs"
        if "--review" in sys.argv:
            script = "tests/review.mjs"
        subprocess.run(["node", script], cwd=root, env=env, check=True)
    finally:
        server.terminate()
        server.wait(timeout=12)
