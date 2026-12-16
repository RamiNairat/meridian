"""Compare the actual hosted demo against an isolated release engine."""

from pathlib import Path
import csv
import io
import json
import math
import os
import tempfile
import time
import urllib.request as http
from urllib.error import HTTPError

base = os.environ["MERIDIAN_URL"]
assert base.startswith("https://") and base.endswith(".vercel.app")
metrics = []


def request(path, body=None, code=200, headers=None):
    req = http.Request(
        base + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers or {"Content-Type": "application/json"},
    )
    t = time.perf_counter()
    try:
        res = http.urlopen(req, timeout=70)
    except HTTPError as e:
        res = e
    raw = res.read()
    assert res.status == code, (path, res.status, raw[:150])
    assert res.url == base + path
    metrics.append([path, code, round(1000 * (time.perf_counter() - t)), len(raw)])
    print(*metrics[-1], flush=True)
    if code != 200:
        assert b"Traceback" not in raw
        return
    if path == "/":
        assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]
        assert "meridian-rami.vercel.app/social.png" in raw.decode()
    if path == "/api/export":
        return res.headers["X-Plan-Run"], raw
    if res.headers.get_content_type() == "application/json":
        assert "no-store" in res.headers["Cache-Control"]
        return json.loads(raw)
    return raw


def same(a, b):
    if isinstance(a, dict):
        assert a.keys() == b.keys(), a.keys() ^ b.keys()
        for k in a:
            if k not in ("elapsed", "elapsed_seconds", "seconds"):
                same(a[k], b[k])
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x, y in zip(a, b, strict=True):
            same(x, y)
    elif isinstance(a, float):
        assert math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-7), (a, b)
    else:
        assert a == b, (str(a)[:75], str(b)[:75])


def check():
    from meridian import api
    from meridian.review_web import run
    from meridian.analytics import dashboard
    from fastapi.encoders import jsonable_encoder

    request("/")
    for data in (
        {},
        {"budget": "240.00"},
        {"receipt": False},
        {"budget": "0.00"},
        {"budget": "199.99", "receipt": False},
        {"budget": "303.99"},
        {"budget": "304.00"},
        {"edits": {"A": 7, "B": 0, "C": 8}},
        {"edits": {"A": 6, "B": 0, "C": 8}},
    ):
        actual = request("/api/review/example", data)
        same(run("example", data), actual)
        print(
            "review",
            data,
            actual["run"],
            actual["cases"]["optimizer"]["spend"],
            flush=True,
        )
    same(api.health(), request("/health"))
    for params in (
        {},
        {"budget": 1700000, "delay": 4},
        {"budget": 0},
        {"budget": 745321, "service": 0.85, "holding": 4, "premium": 50},
    ):
        plan = request("/api/plan", params)
        local = jsonable_encoder(api.solve(api.Scenario(**params)))
        same(local, plan)
        run_id, raw = request("/api/export", params)
        assert run_id == plan["run"]
        lines = list(csv.DictReader(io.StringIO(raw.decode())))
        assert sum(int(x["spend_cents"]) for x in lines) == plan["summary"]["spend"]
        assert len(lines) == plan["summary"]["lines"]
        print("retail", params, run_id, plan["summary"]["spend"], flush=True)
    for i in [0, 57, 119]:
        same(api.series(i), request("/api/series/" + str(i)))
    for store in ["", "Leslieville"]:
        same(
            dashboard("2025-08-04", "2025-08-31", store),
            request("/api/overview?start=2025-08-04&end=2025-08-31&store=" + store),
        )
    same(
        jsonable_encoder(api.reveal(42, api.Scenario())), request("/api/replay/42", {})
    )
    same(
        jsonable_encoder(api.promotion(0, 15, api.Scenario())),
        request("/api/promotion/0/15", {}),
    )
    same(jsonable_encoder(api.tradeoff(api.Scenario())), request("/api/frontier", {}))
    for key in [
        "demo",
        "fresh",
        "uci",
        "experiment",
        "experiment?mode=interactive",
        "experiment?mode=stress",
    ]:
        assert request("/api/research/" + key)
    assert request("/api/data")["uploads"] is None
    for path in ["import", "review/preview", "review/calculate", "review/export"]:
        request("/api/" + path, {}, 403)
    for body in (
        {"budget": "-1"},
        {"budget": "1e6"},
        {"receipt": "no"},
        {"edits": {"A": -8}},
        {"basket": {}},
    ):
        request("/api/review/example", body, 422)
    for body in (
        {"delay": 11},
        {"budget": 100000001},
        {"service": 0.99},
        {"holding": -1},
        {"budget": True},
    ):
        request("/api/plan", body, 422)
    request("/api/plan", {"x": "x" * 1100}, 413)
    request("/api/plan", {}, 415, {"Content-Type": "text/plain"})
    request(
        "/api/plan",
        {},
        403,
        {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
    )
    request("/api/replay/27", {}, 400)
    for path in [
        "/api/series/120",
        "/api/openapi.json",
        "/openapi.json",
        "/.env",
        "/meridian/api.py",
        "/api/index.py",
        "/results/v21/experiment.json",
        "/docs",
    ]:
        request(path, code=404)
    for path in ["/review", "/social.png", "/meridian.svg", "/api/sample"]:
        assert request(path)
    print("PASS", len(metrics), "hosted requests")
    Path(os.environ["SHOTS"]).mkdir(parents=True, exist_ok=True)
    (Path(os.environ["SHOTS"]) / "api.json").write_text(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as fresh:
        os.environ.update(MERIDIAN_HOME=fresh, MERIDIAN_READ_ONLY="1")
        check()
