import io
import itertools
from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from meridian import api, imports, policy, uci
from meridian.data import ROOT, Retail
from meridian.forecast import NAMES, predict, score
from meridian.replay import decide

client = TestClient(api.app)


def test_tiny(tmp_path):
    d = Retail(tmp_path, stores=1, skus=4, days=70)
    assert d.meta["rows"] == 280
    assert np.array_equal(d.matrix("closing")[:-1], d.matrix("opening")[1:])
    assert d.meta == Retail(tmp_path, stores=1, skus=4, days=70).meta


def test_no_lookahead():
    rng = np.random.default_rng(17)
    dates = pd.date_range("2024-01-01", periods=130)
    y = rng.poisson(4, (130, 5)).astype(float)
    promo = np.zeros_like(y)
    for name in NAMES:

        def forecast(panel):
            return predict(name, panel[:95], promo, dates)

        before = forecast(y)
        y[95:] = rng.integers(100, 1000, (35, 5))
        np.testing.assert_allclose(before, forecast(y), rtol=0, atol=0)
    assert score(np.zeros((5, 3)), np.ones((5, 3)))["wape"] is None


def test_uci(tmp_path):
    book = Workbook()
    s = book.active
    s.append(uci.FIELDS + ["CustomerID"])
    for inv, code, q, price in [
        (1, 12345, 2, 3.05),
        (1, 12345, 2, 3.05),
        ("C1", 12345, 1, 3.05),
        ("2", 12345, -2, 3.05),
        (4, "POST", 1, 1),
        (5, None, 1, 2),
        (6, 12345, 1, 0),
    ]:
        s.append([inv, code, q, datetime(2011, 1, 3), price, 123])
    buf = io.BytesIO()
    book.save(buf)
    frame, a = uci.extract(buf.getvalue(), tmp_path)
    assert (a["raw"], a["sale_lines"], a["return_lines"], a["net_pence"]) == (
        7,
        2,
        2,
        305,
    )
    assert "CustomerID" not in frame


def test_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(imports, "DIRECTORY", tmp_path)
    monkeypatch.setattr(api, "READONLY", False)

    def send(file, mapping={}):
        return client.post(
            "/api/import",
            json={
                "text": (ROOT / "samples" / file).read_text(),
                "mapping": mapping,
                "commit": True,
            },
        ).json()

    assert send("sales.csv")["status"] == "Imported"
    before = imports.history()["active"]
    assert before["rows"] == 70 and len(before["forecast"]) == 2
    assert send("sales.csv")["status"] == "Reused"
    assert len(send("invalid.csv")["errors"]) == 4
    assert imports.history()["active"] == before
    assert (
        send(
            "mapped.csv",
            dict(
                zip(imports.FIELDS, ["sold_on", "location", "code", "qty", "unit_cad"])
            ),
        )["status"]
        == "Imported"
    )
    assert client.post("/api/import", json={"text": "x" * 1100000}).status_code == 413
    monkeypatch.setattr(api, "READONLY", True)
    assert client.post("/api/import", json={"text": ""}).status_code == 403
    assert client.get("/api/data").json()["uploads"] is None


def test_purchase():
    import csv

    current = client.post("/api/plan", json={}).json()
    delayed = client.post("/api/plan", json={"delay": 4}).json()
    params = {"delay": 4, "budget": 1700000}
    revised = client.post("/api/plan", json=params).json()
    for x, y in zip(current["rows"], delayed["rows"]):
        assert y["lead"] - x["lead"] == (4 if x["supplier"] == "Northline" else 0)
    assert revised["summary"]["objective"] >= delayed["summary"]["objective"]
    assert all(x["status"] == "Optimal" for x in [current, revised, delayed])
    assert any(
        a["packs"] != b["packs"] for a, b in zip(revised["rows"], delayed["rows"])
    )
    export = client.post("/api/export", json=params)
    rows = list(csv.DictReader(io.StringIO(export.text)))
    assert (
        len(rows) == revised["summary"]["lines"]
        and export.headers["X-Plan-Run"] == revised["run"]
    )
    assert sum(int(row["spend_cents"]) for row in rows) == revised["summary"]["spend"]
    assert api.safe(" =A1").startswith("'")
    assert client.post("/api/plan", json={"budget": -1}).status_code == 422
    assert client.get("/api/series/500").status_code == 404
    assert "latent" not in client.get("/api/series/0").text


def test_replay_future(monkeypatch):
    d = api.retail()
    t = len(d.y) - 56
    original = decide(d, d.y[:t], *d.snapshot(t), api.Scenario(), "optimized")
    changed = d.y.copy()
    changed[t:] = 50000
    monkeypatch.setattr(d, "y", changed)
    assert original == decide(d, d.y[:t], *d.snapshot(t), api.Scenario(), "optimized")
    r = client.post("/api/replay/56", json={}).json()
    for k in ["rule", "optimized"]:
        assert r[k]["fill"] == pytest.approx(1 - r[k]["lost"] / r["demand"])
        assert sum(w["spend"] for w in r[k]["weeks"]) == r[k]["spend"]


def test_exact_solver_random():
    rng = np.random.default_rng(11)
    for _ in range(60):
        n = 10
        c = rng.integers(1, 150, n)
        v = rng.integers(1, 100, n) / 3
        b = int(rng.integers(1, c.sum()))
        x = policy.exact_core(np.arange(n), c, v, b, n, float("inf"))
        choices = np.array(list(itertools.product([0, 1], repeat=n)))
        assert c @ x <= b and v @ x == pytest.approx(
            (choices[choices @ c <= b] @ v).max()
        )


def test_fallback(monkeypatch):
    items = [dict(cost=5, price=12, pack=1, cap=10, lead=0, supplier="Local")] * 2
    lines = policy.options(
        items, [0, 0], np.zeros((2, 28)), np.ones((1, 28, 2)), holding=0
    )
    monkeypatch.setattr(policy, "exact_core", lambda *args: None)
    assert policy.optimize(lines, 25)[1] == "Optimal"
    packs, status = policy.optimize(lines, 25, timeout=0)
    assert "fallback" in status and packs == policy.rule(lines, 25)
