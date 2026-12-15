import logging
import csv
from .analytics import router
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import lru_cache

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import imports, review_web
from .data import ASOF, ROOT, Retail, digest
from .forecast import VERSION, bundle
from .policy import plan, Limits
from .replay import replay

RELEASE = VERSION + "-" + digest((ROOT / "meridian/policy.py").read_bytes())[:8]

app = FastAPI(title="Meridian", docs_url=None, redoc_url=None)
READONLY = os.environ.get("MERIDIAN_READ_ONLY") == "1"
app.include_router(router)
logger = logging.getLogger("uvicorn.error")


@app.get("/health")
def health():
    data = retail()
    return dict(
        status="ready",
        rows=data.meta["rows"],
        read_only=READONLY,
        interactive_seconds=Limits().seconds,
        version=RELEASE,
        hash=data.meta["hash"],
    )


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-store, no-transform"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; connect-src 'self'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
            )
            response.headers["Referrer-Policy"] = "no-referrer"
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unknown")
        logger.info(
            json.dumps(
                dict(
                    event="http",
                    route=route,
                    method=request.method,
                    status=status,
                    ms=round((time.perf_counter() - start) * 1000, 2),
                )
            )
        )


@app.middleware("http")
async def limit(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or int(size) > 1_100_000
            or request.headers.get("transfer-encoding")
        ):
            return Response(status_code=413)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response(status_code=403)
    return await call_next(request)


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    budget: int = Field(1500000, ge=0, le=100000000)
    delay: int = Field(0, ge=0, le=10)
    service: float = Field(0.9, ge=0.5, le=0.98)
    holding: int = Field(2, ge=0, le=30)
    premium: int = Field(0, ge=0, le=6400)


@lru_cache
def retail():
    return Retail()


@lru_cache(maxsize=64)
def solve(s: Scenario):
    data = retail()
    b = trained()
    start = time.perf_counter()
    p = plan(data.items, *data.snapshot(len(data.y)), b["paths"], **s.model_dump())
    run = digest(
        (
            data.meta["hash"]
            + RELEASE
            + str(p["diagnostics"]["limit_seconds"])
            + p["status"]
            + s.model_dump_json()
            + str([r["packs"] for r in p["rows"]])
        ).encode()
    )[:16]
    return {
        **p,
        "asof": str(ASOF.date()),
        "params": s.model_dump(),
        "version": data.meta["hash"],
        "model": b["report"]["winner"],
        "model_version": RELEASE,
        "run": run,
        "elapsed": time.perf_counter() - start,
    }


@lru_cache
def trained():
    return worker.submit(bundle, retail()).result()


@app.get("/api/series/{idx}")
@lru_cache(maxsize=120)
def series(idx: int):
    d = retail()
    if idx < 0 or idx >= d.n:
        raise HTTPException(404)
    b = trained()
    lo, hi = np.quantile(b["paths"][:, :, idx], [0.1, 0.9], axis=0)
    return dict(
        actual=d.y[-28:, idx].tolist(),
        inventory=d.matrix("closing")[-28:, idx].tolist(),
        pred=b["point"][:, idx].round(3).tolist(),
        lo=lo.round(3).tolist(),
        hi=hi.round(3).tolist(),
        promo=d.promos[-28:, idx].tolist(),
        version=d.meta["hash"],
    )


@app.get("/api/models")
def metrics():
    file = ROOT / "results/uci.json"
    return dict(
        demo=trained()["report"],
        uci=json.loads(file.read_text(encoding="utf8")) if file.exists() else None,
    )


# Keep native numerical libraries on a durable worker across requests.
worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inference")


@app.post("/api/replay/{offset}")
@lru_cache(maxsize=24)
def reveal(offset: int, s: Scenario):
    if offset not in (28, 35, 42, 49, 56):
        raise HTTPException(400)
    return worker.submit(replay, retail(), offset, s).result()


@app.post("/api/promotion/{idx}/{discount}")
def promotion(idx: int, discount: int, s: Scenario):
    from .promotion import simulate

    if idx < 0 or idx >= retail().n or discount not in (5, 10, 15, 20):
        raise HTTPException(400)
    p = solve(s)
    return dict(
        run=p["run"],
        cases=simulate(p["rows"][idx], trained()["paths"], discount, s.holding),
    )


class Upload(BaseModel):
    text: str = Field(max_length=1_000_000)
    mapping: dict[str, str] = Field(default_factory=dict, max_length=5)
    commit: bool = False
    append: bool = False


@app.post("/api/import")
def ingest(payload: Upload):
    if READONLY:
        raise HTTPException(403)
    return imports.upload(payload.text, payload.mapping, payload.commit, payload.append)


@app.get("/api/data")
def data_quality():
    d = retail()
    from .pipeline import history

    return dict(
        pipeline=[] if READONLY else history(),
        demo=imports.summarize(d.sales),
        meta=d.meta,
        readonly=READONLY,
        uploads=imports.history() if not READONLY else None,
    )


@app.get("/api/sample")
def sample():
    return FileResponse(ROOT / "samples/sales.csv", filename="sales.csv")


@app.post("/api/frontier")
@lru_cache(maxsize=24)
def tradeoff(s: Scenario, target: float = 0.85):
    from .policy import frontier, options

    if not 0 <= target <= 1:
        raise HTTPException(400)
    d = retail()
    lines = options(
        d.items,
        *d.snapshot(len(d.y)),
        trained()["paths"],
        s.delay,
        s.service,
        s.holding,
    )
    return frontier(lines, s.budget, target)


@app.post("/api/plan")
def purchase(s: Scenario):
    return solve(s)


def safe(value):
    return (
        "'" + value
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
        else value
    )


@app.post("/api/export")
def export(s: Scenario):
    p = solve(s)
    buf = io.StringIO(newline="")
    cols = "id store sku name supplier lead stock in_transit target pack request packs units cost spend".split()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "order_date",
            "id",
            "arrival_date",
            "run_id",
            "unit_cost_CAD",
            *cols[1:-2],
            "cost_cents",
            "spend_cents",
            "total_CAD",
        ]
    )
    for row in p["rows"]:
        if row["packs"]:
            writer.writerow(
                [
                    p["asof"],
                    row["id"],
                    (ASOF + timedelta(days=row["lead"])).date().isoformat(),
                    p["run"],
                    f"{row['cost'] / 100:.2f}",
                    *[safe(row[k]) for k in cols[1:]],
                    f"{row['spend'] / 100:.2f}",
                ]
            )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=meridian.csv",
            "X-Plan-Run": p["run"],
        },
    )


review_web.install(app, lambda: READONLY)
app.mount("/", StaticFiles(directory=ROOT / "dist", html=True, check_dir=False))
