"""Public entry point. Never mount the local file server or accept uploads."""

import asyncio
import os
import re
import tempfile
from threading import BoundedSemaphore

os.environ.update(
    MERIDIAN_HOME=tempfile.mkdtemp(prefix="meridian-"),
    MERIDIAN_READ_ONLY="1",
    MERIDIAN_INTERACTIVE_SECONDS="3",
    OPENBLAS_NUM_THREADS="1",
    OMP_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    LOKY_MAX_CPU_COUNT="1",
)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from meridian import api  # noqa: E402

if not api.READONLY:
    raise RuntimeError("Refusing to expose a writable application")

# Reuse the original routes with a second, explicit allowlist. A new local
# endpoint must never become public merely because it was added to api.py.
GET = {
    "/health",
    "/api/overview",
    "/api/research/{key}",
    "/api/research/{key}/paths",
    "/api/series/{idx}",
    "/api/models",
    "/api/data",
    "/api/sample",
    "/api/review/templates",
}
POST = {
    "/api/plan",
    "/api/export",
    "/api/promotion/{idx}/{discount}",
    "/api/frontier",
    "/api/replay/{offset}",
    "/api/review/{action}",
}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
for route in api.app.routes:
    if route.path in GET | POST:
        app.router.routes.append(route)

# Bound concurrent native work per instance. Different visitors can only
# share deterministic synthetic inputs and identical computed results.
capacity = BoundedSemaphore(3)
heavy = BoundedSemaphore(1)
waiting = BoundedSemaphore(8)


def refuse(code, message="Check the supplied values."):
    return JSONResponse(
        {"detail": message}, code, headers={"Cache-Control": "no-store"}
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return refuse(422)


@app.middleware("http")
async def guard(request: Request, call_next):
    path, headers = request.url.path, request.headers
    if len(path) > 128 or len(request.scope["query_string"]) > 512:
        return refuse(414)
    if path.startswith("/api/import") or (
        path.startswith("/api/review/")
        and path not in {"/api/review/example", "/api/review/templates"}
    ):
        return refuse(403, "Private files are disabled.")
    if request.method not in {"GET", "POST"}:
        return refuse(405)
    if request.method == "POST":
        if (
            path == "/api/review/templates"
            or headers.get("sec-fetch-site") == "cross-site"
        ):
            return refuse(403)
        if headers.get("content-type", "").split(";")[0] != "application/json":
            return refuse(415)
        size = headers.get("content-length", "")
        if (
            not re.fullmatch("[0-9]{1,4}", size)
            or int(size) > 1024
            or headers.get("transfer-encoding")
        ):
            return refuse(413)
        if len(await request.body()) != int(size):
            return refuse(400)
    ticket = heavy if path.startswith(("/api/frontier", "/api/replay/")) else capacity
    # A slider change or a second visitor may overlap a solve. Bound the
    # queue as well as execution, without blocking the event loop.
    if not waiting.acquire(False):
        return refuse(429, "Queue full. Please retry shortly.")
    try:
        for _ in range(100):
            if ticket.acquire(False):
                break
            await asyncio.sleep(0.1)
        else:
            return refuse(429, "Calculation in progress. Please retry shortly.")
    finally:
        waiting.release()
    try:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    except Exception:
        return refuse(500, "Calculation unavailable. Please retry.")
    finally:
        ticket.release()
