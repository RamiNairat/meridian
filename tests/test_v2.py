"""Independent invariants for research, decisions, publication and BI."""

import gzip
import itertools
import json
import numpy as np
import pandas as pd
import pytest
import duckdb
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from meridian import (
    api,
    imports,
    research as r,
    policy as p,
    experiment,
    layers,
    pipeline,
    star,
)
from meridian.checks import audit
from meridian.data import digest, simulate
from meridian.replay import frozen

client = TestClient(api.app)


def test_scenario_walk():
    result = audit()
    assert result["correct_CAD"] == pytest.approx(-566.97919, abs=0.001)
    assert abs(result["old_CAD"] - result["correct_CAD"]) > 450


def test_future_poison():
    rng = np.random.default_rng(96)
    y = rng.poisson(5, (245, 4)).astype(float)
    dates = pd.date_range("2024-01-01", periods=len(y))

    def fit():
        return r.evaluate(
            y, np.zeros_like(y), dates, list("abcd"), np.ones(4, bool), "test", "test"
        )

    a, x = fit()
    y[-28:] = 100000
    b, z = fit()
    assert a["folds"][-1]["choices"] == b["folds"][-1]["choices"]
    assert a["folds"][-1]["metrics"] != b["folds"][-1]["metrics"]
    for i, j in zip(x, z, strict=True):
        for key in ("low", "high", "point", "model"):
            assert i[key] == j[key]


def test_selection_and_shrinkage():
    actual = np.ones((84, 11))
    actual[11:, 10] = 0
    pred = np.array([actual + 1, actual + 2, actual + 4])
    pred[1, :, :5] = actual[:, :5]
    pred[2, :, 9:] = actual[:, 9:]
    pred[2, :, 8] = actual[:, 8] + 0.96
    sel = r.select(actual, pred, np.array(["A"] * 5 + ["B"] * 5 + ["C"]))
    assert list(sel["Global"]) == [0] * 11
    assert list(sel["Segment"]) == [1] * 5 + [0] * 6
    assert list(sel["SKU"]) == [1] * 5 + [0] * 4 + [2, 0]


def test_intervals_by_group_and_horizon():
    prior = np.ones((84, 2))
    obs = np.tile(np.column_stack([np.arange(28), np.zeros(28)]), (3, 1))
    lo, hi = r.intervals(np.ones((28, 2)), prior, obs, np.array(["A", "B"]))
    np.testing.assert_allclose(lo, obs[:28])
    np.testing.assert_allclose(hi, lo)
    assert np.all(lo >= 0)


def test_metrics():
    y = np.array([[2.0, 0.0], [4.0, 0.0]])
    pred = np.array([[1.0, 1.0], [2.0, 1.0]])
    m = r.scoring(y, pred, np.array([2.0, 0.0]), pred - 1, pred + 1)
    assert (m["mase"], m["mase_series"], m["coverage"], m["width"]) == (
        0.75,
        1,
        0.75,
        2,
    )
    assert m["bias"] == pytest.approx(-1 / 6)
    assert m["wape"] == pytest.approx(5 / 6)
    assert m["rmse"] == pytest.approx(np.sqrt(7 / 4))
    empty = r.scoring(y * 0, pred, np.zeros(2))
    assert empty["mase"] is empty["wape"] is empty["bias"] is None


def test_weekday_robustness():
    y = np.ones((112, 2))
    y[-7, 0] = 101
    y[:, 1] = 0
    predictions, _ = r.candidates(
        y, np.zeros((140, 2)), pd.date_range("2024", periods=140)
    )
    assert predictions[r.MODELS.index("Weekday mean"), 0, 0] == 26
    assert predictions[r.MODELS.index("Weekday median"), 0, 0] == 1
    assert np.all(predictions[r.MODELS.index("SBA"), :, 1] == 0)


@pytest.mark.parametrize("study", ["demo", "fresh", "uci"])
def test_study_artifact(study):
    report = client.get("/api/research/" + study).json()
    assert report["version"] == r.VERSION
    raw = gzip.decompress((r.OUT / (study + "-paths.json.gz")).read_bytes())
    assert digest(raw) == report["paths_hash"]
    paths = client.get("/api/research/" + study + "/paths").json()
    assert len(paths) == report["series"]
    score = report["folds"][-1]["metrics"]
    total = sum(sum(row["actual"]) for row in paths)
    error = sum(sum(abs(np.array(row["point"]) - row["actual"])) for row in paths)
    assert score["Global"]["wape"] == pytest.approx(error / total, abs=0.00001)
    if study == "uci":
        assert round(100 * score["Weekday median"]["wape"], 2) == 78.11
    else:
        c = report["censoring"]
        assert c["lost"] == c["demand"] - c["sold"] > 0


def lines(data):
    items = [
        dict(cost=cost, pack=pack, price=cost + margin, cap=cap, lead=0, supplier="A")
        for cost, pack, margin, cap in data
    ]
    n = len(items)
    return p.options(
        items,
        np.zeros(n, int),
        np.zeros((n, 7)),
        np.arange(4.0)[:, None, None] * np.ones((4, 7, n)),
        holding=1,
    )


@given(
    st.lists(
        st.tuples(
            st.integers(1, 100),
            st.integers(1, 6),
            st.integers(0, 150),
            st.integers(1, 3),
        ),
        min_size=1,
        max_size=5,
    ),
    st.integers(0, 1200),
    st.sampled_from([0, 200, 6400]),
)
@settings(max_examples=100, deadline=None, derandomize=True)
def test_random_small(data, budget, weight):
    options = lines(data)
    valued = p.valued(options, weight)

    def spend(xs):
        return sum(line.cost * x for line, x in zip(options, xs))

    def objective(xs):
        return sum(line.gain[x] for line, x in zip(valued, xs))

    brute = max(
        objective(q)
        for q in itertools.product(*(range(len(line.gain)) for line in options))
        if spend(q) <= budget
    )
    for method in p.METHODS:
        q, status = p.choose(options, budget, method, weight)
        assert spend(q) <= budget
        assert all(0 <= x < len(line.gain) for x, line in zip(q, options))
        if method == "optimized":
            assert objective(q) == pytest.approx(brute) and status == "Optimal"


def test_greedy_skip_and_ties():
    options = lines([(120, 1, 600, 1), (50, 1, 140, 2), (50, 1, 140, 2), (1, 1, 0, 2)])
    assert p.greedy(options, 100) == [0, 1, 1, 0]
    assert p.greedy(options, 122) == [1, 0, 0, 0]
    assert p.greedy(options, 50) == [0, 1, 0, 0]
    assert p.proportional(options, 300) == [1, 2, 1, 2]


def test_frontier_feasibility(monkeypatch):
    opts = lines([(20, 1, 1, 2)])
    assert p.frontier(opts, 40, 1)["feasibility"] == "Infeasible"
    assert p.frontier(opts, 40, 0.05)["feasibility"] == "Feasible"
    monkeypatch.setattr(p, "optimize", lambda *args: ([0], "fallback"))
    assert p.frontier(opts, 40, 1)["feasibility"] == "Unproven"


def test_frontier_matches_orders():
    res = client.post("/api/frontier?target=1", json={}).json()
    assert res["feasibility"] == "Infeasible"
    rows = res["points"]
    assert min(np.diff([v["fill"] for v in rows])) >= -1e-9
    assert (
        rows[5]["contribution"]
        == api.solve(api.Scenario(premium=800))["summary"]["contribution"]
    )
    assert client.post("/api/frontier?target=-1", json={}).status_code == 400


def test_paired():
    assert experiment.paired([2])["lower"] is None
    v = experiment.paired([-1, 0, 1])
    assert v["mean"] == 0 and v["lower"] == -v["upper"] and v["ties"] == 1
    with pytest.raises(ValueError):
        experiment.aggregate([dict(seed=1)] * 2)


def test_paired_flow():
    config = json.loads(experiment.DEFAULT.read_text())
    row = next(experiment.design(config))
    result = experiment.trial(row, frozen(api.retail()))
    assert len({result[m]["starting"] for m in p.METHODS}) == 1
    for method in p.METHODS:
        v = result[method]
        assert v["sold"] + v["lost"] == result["demand"]
        assert (
            v["starting"] + sum(w["units"] for w in v["weeks"])
            == v["sold"] + v["ending"] + v["pipeline"]
        )
        assert (
            v["contribution"] == v["earned"] - v["held"] * row["holding"] - v["reserve"]
        )
        assert max(w["spend"] for w in v["weeks"]) <= row["budget"]


def test_archived_results():
    obj = client.get("/api/research/experiment").json()
    assert experiment.aggregate(obj["trials"]) == obj["results"]
    assert [
        z["optimized"]["contribution"] - z["greedy"]["contribution"]
        for z in obj["history"]
    ] == [1212, -2176, 2132, 1775, 4274]


def test_append_retry_and_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(imports, "DIRECTORY", tmp_path)

    def add(day):
        return imports.upload(
            "date,store,sku,units,price\n2025-02-" + day + ",Shop,A,2,3.45",
            {},
            True,
            True,
        )["status"]

    assert add("02") == "Imported" and add("03") == "Appended"
    before = imports.history()["active"]
    assert before["net"] == 1380 and len(before["batches"]) == 2
    assert add("02") == "Reused" and add("01") == "Rejected"
    assert before == imports.history()["active"]
    assert len(list((tmp_path / "versions").glob("*.json"))) == 2


def test_quality_schema():
    prod, frame, _, _ = simulate(1, 4, 70)
    with pytest.raises(ValueError):
        layers.validate(prod.drop(columns="price"), "products")
    with pytest.raises(ValueError):
        layers.validate(frame.astype({"sold": float}), "daily")
    d = api.retail()
    assert pipeline.verify(d)["quality"]["lineage"]["daily.parquet"] == "fact_day"


def test_publish_recovery(tmp_path, monkeypatch):
    run = pipeline.publish(tmp_path)
    pointer = tmp_path / "published.json"
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError("outage")

        patch.setattr(pipeline, "export", fail)
        with pytest.raises(RuntimeError):
            pipeline.publish(tmp_path)
    assert json.loads(pointer.read_text()) == run
    assert pipeline.history(tmp_path)[0]["status"] == "failed"
    assert pipeline.publish(tmp_path)["dataset"] == run["dataset"]


@pytest.mark.parametrize(
    "filters",
    [
        {},
        {"store": "Queen West"},
        {"sku": "MR-1002"},
        {"supplier": "Northline", "department": "Home"},
    ],
)
def test_filtered_kpis(filters):
    res = client.get(
        "/api/overview", params=dict(start="2025-08-04", end="2025-08-31", **filters)
    ).json()
    c = res["current"]
    d = api.retail()
    ids = [row["id"] for row in d.items if all(row[k] == v for k, v in filters.items())]
    part = d.sales[d.sales.id.isin(ids) & (d.sales.day >= "2025-08-04")]
    assert (
        c["net"]
        == part.revenue.sum()
        == sum(t["revenue"] for t in res["trend"])
        == sum(t["revenue"] for t in res["stores"])
    )
    assert c["margin"] == part.margin.sum() == sum(t["margin"] for t in res["products"])
    assert c["investment"] == sum(
        d.matrix("closing")[-1, i] * d.items[i]["cost"] for i in ids
    )


def test_api_limits(monkeypatch):
    monkeypatch.setattr(api, "READONLY", True)
    assert client.get("/health").json()["read_only"]
    assert client.get("/api/data").json()["pipeline"] == []
    assert client.get("/api/research/no").status_code == 404
    url = "/api/overview?start=2025-07-01&end=2025-07-01"
    assert client.get(url + "&a=99").status_code == 422
    assert client.get(url + "&sku=invalid").json() == {"current": None}
    assert client.get(url).json()["products"][0]["segment"].endswith("?")
    assert client.post("/api/plan", json={"premium": -100}).status_code == 422


def test_export_and_history_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(imports, "DIRECTORY", tmp_path)
    monkeypatch.setattr(api, "READONLY", True)
    assert (
        client.post(
            "/api/import", json={"text": "date,store,sku,units,price", "commit": True}
        ).status_code
        == 403
    )
    assert not list(tmp_path.iterdir())
    assert client.post("/api/export", json={}).status_code == 200


def test_bi_consistency(tmp_path):
    report = star.export(tmp_path)
    with duckdb.connect() as db:
        for name in report["tables"]:
            db.read_parquet(str(tmp_path / (name + ".parquet"))).create_view(name)
        calc = db.sql(
            "select sum(absolute_error)/sum(actual),avg(covered) from FactForecast where day>='2025-08-04'"
        ).fetchone()
        forecast = json.loads((r.OUT / "demo.json").read_text())["folds"][4]["metrics"][
            "Global"
        ]
        assert calc == pytest.approx((forecast["wape"], forecast["coverage"]), abs=1e-5)
        assert (
            db.sql(
                "select sum(investment) from FactStock where day='2025-08-31'"
            ).fetchone()[0]
            == 3474293
        )
        assert (
            db.sql(
                "select count(*) from FactDelivery where elapsed>lead and punctual=1"
            ).fetchone()[0]
            == 0
        )
