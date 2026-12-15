"""Synthetic-only tests for the new order boundary and the independent ledger."""

import csv
from datetime import timedelta
import io
import json
import logging
from dataclasses import replace
from copy import deepcopy

import numpy as np
import pytest
from fastapi.testclient import TestClient
from meridian import api, policy
from meridian import review as engine
from meridian.review_input import worked, parse, MAX_BYTES, cents
from meridian.review_eval import OUT, exhaustive, render, synthetic, realized
from meridian.review_web import sheet

client = TestClient(api.app)


def post(route, **kwargs):
    return client.post("/api/review/" + route, json=kwargs)


def valid(payload):
    p, status = parse(payload)
    assert not status["errors"]
    return p


def review(payload):
    return engine.calculate(valid(payload), "Private local files")


def files(obj):
    return obj.model_dump()


def preview(obj):
    return post("preview", basket=files(obj)).json()


@pytest.mark.parametrize(
    "budget,receipt,packs,cost,sold,net",
    [
        (36000, True, [2, 0, 2], 30400, 40, 46644),
        (24000, True, [2, 0, 1], 22400, 37, 44288),
        (36000, False, [2, 1, 1], 28400, 37, 44420),
    ],
)
def test_worked(budget, receipt, packs, cost, sold, net):
    demo = post("example", budget=str(budget // 100), receipt=receipt).json()
    p = worked(str(budget // 100), receipt)
    private = post(
        "calculate", basket=files(p), preview_id=preview(p)["preview_id"]
    ).json()
    assert private["cases"] == demo["cases"] and private["run"] != demo["run"]
    assert [demo[k] for k in ("origin", "arrival", "end")] == [
        "2026-12-01",
        "2026-12-04",
        "2026-12-10",
    ]
    assert all(
        np.array_equal(path, np.full((128, 10), daily))
        for path, daily in zip(engine.prepare(valid(p))[2], [2, 1, 1], strict=True)
    )
    ref = exhaustive(budget, receipt)
    assert ref["count"] == len({tuple(t["packs"]) for t in ref["baskets"]}) == 343
    assert ref["best"]["packs"] == packs
    assert ref["best"]["contribution"] == net
    for key in ("optimizer", "greedy"):
        c = demo["cases"][key]
        assert (c["spend"], c["served"], c["contribution"]) == (cost, sold, net)
        assert [
            x["units"] // size for x, size in zip(c["lines"], [6, 6, 4], strict=True)
        ] == packs
    d = demo["cases"]["draft"]
    assert d["spend"] == 35200
    if budget < 35200:
        assert d["feasible"] is False and d["contribution"] is None
        assert "112.00" in str(d["issues"])
    else:
        assert d["contribution"] == ref["draft"]["contribution"]
        if receipt:
            assert (d["served"], d["contribution"]) == (34, 39336)
            assert d["spend"] - cost == 4800 and net - d["contribution"] == 7308
            assert demo["rows"][1]["request"] == 0 and d["lines"][1]["units"] == 12


def test_independent_evaluation():
    report = json.loads((OUT / "study.json").read_text(encoding="utf8"))
    assert render(report) == (OUT / "EVALUATION.md").read_text(encoding="utf8")
    assert len({t["seed"] for t in report["trials"]}) == 80
    for t in report["trials"]:
        if t["exclusions"]:
            continue
        p, actual, due = synthetic(t["seed"])
        for method in ["optimizer", "greedy", "cover"]:
            v = t[method]
            obs = realized(
                list(p.items.values()), v["units"], actual, due, p.terms.lead, p.holding
            )
            assert all(obs[k] == v[k] for k in obs)
            assert v["spend"] <= p.cash and v["seconds"] >= 0
    assert all(v["losses"] and v["ties"] for v in report["paired"].values())


def test_normalized_cash_and_print_identity():
    x = post("example", budget="360").json()
    y = post("example", budget="0360.00").json()
    assert x["run"] == y["run"] == post("example").json()["run"]
    assert x["csv"] == (OUT / "sample.csv").read_bytes().decode("utf8")


def test_stand_and_edit_above_request():
    p = worked()
    p.files["draft"].text = "sku,units\nA,12\nB,0\nC,8\n"
    original = files(p)
    result = review(p)
    assert result["choice"] == "draft" and original == files(p)
    changed = post("example", edits={"A": 6, "B": 12, "C": 8}).json()
    assert changed["cases"]["edit"] == changed["cases"]["draft"]
    assert changed["cases"]["optimizer"]["contribution"] == 46644
    assert all(
        "uncertified" in r["case_status"]
        for r in csv.DictReader(io.StringIO(changed["csv"]))
        if r["case"] == "edit"
    )
    assert post("example", edits={"A": 2}).status_code == 422


@pytest.mark.parametrize("bad", [7, 42])
def test_bad_pack_saved_separately(bad):
    p = worked()
    p.files["draft"].text = p.files["draft"].text.replace("A,6", f"A,{bad}")
    result = review(p)
    v = result["cases"]["draft"]
    assert v["lines"][0]["units"] == bad and v["issues"] and v["served"] is None
    assert v["spend"] == bad * 1200 + 28000
    assert result["choice"] == "optimizer"


def test_zero_and_timeout():
    result = post("example", budget="0").json()
    assert (
        result["cases"]["optimizer"]["spend"] == 0
        and result["cases"]["optimizer"]["served"] > 0
    )
    x = engine.calculate(
        valid(worked("240")), "test", limits=policy.Limits("interactive", 0)
    )
    assert "fallback" in x["status"] and not x["diagnostics"]["optimal"]
    assert (
        x["cases"]["optimizer"]["contribution"] >= x["cases"]["greedy"]["contribution"]
    )


def test_same_day_receipt_and_early_losses():
    obj = worked()
    obj.files["items"].text = obj.files["items"].text.replace("B,4,", "B,0,")
    obj.files["inbound"].text = obj.files["inbound"].text.replace("-02,", "-01,")
    r = review(obj)
    assert r["rows"][1]["early"] == 0
    obj.files["inbound"].text = obj.files["inbound"].text.replace("-01,", "-03,")
    r = review(obj)
    assert r["rows"][1]["early"] == 2
    assert r["cases"]["draft"]["lines"][1]["served"] == 8
    obj.terms.lead = 0
    assert review(obj)["cases"]["draft"]["lines"][1]["served"] == 7


def test_threshold_and_unknown_availability():
    p = valid(worked())
    for i in range(14):
        p.sales["A", p.day - timedelta(days=i)] = None
    assert len(engine.history(p, "A")[0]) == 28
    assert engine.calculate(p, "synthetic")["choice"]
    del p.sales["A", p.day - timedelta(days=14)]
    p.sales["A", p.day - timedelta(days=15)] = 0
    p.terms.missing_zero = True
    result = engine.calculate(p, "synthetic")
    r = result["rows"][0]
    assert (r["available"], r["unavailable"], r["missing"], r["zero"]) == (27, 14, 1, 1)
    assert not result["choice"] and result["cases"]["draft"]["spend"] == 35200
    p.terms.missing_zero = False
    assert (
        engine.history(p, "A")[0]
        == engine.history(
            replace(p, sales={**p.sales, ("A", p.day + timedelta(days=1)): 99999}), "A"
        )[0]
    )


def test_sparse_and_new():
    obj = worked()
    obj.files["sales"].text = obj.files["sales"].text.replace(",A,2,1", ",A,0,1")
    obj.files["items"].text += "D,8,1,9,1,1\n"
    r = review(obj)
    assert "Sparse" in str(r["rows"][0]["issues"])
    assert (
        r["rows"][-1]["available"] == 0
        and r["rows"][-1]["draft"] == 0
        and not r["choice"]
    )


@pytest.mark.parametrize(
    "confirm",
    [
        "simple",
        "landed",
        "inbound_complete",
        "history_complete",
        "separate",
        "no_open",
        "list_complete",
    ],
)
def test_mechanical_only(confirm):
    obj = worked(receipt=confirm != "no_open")
    if confirm == "list_complete":
        obj.files["draft"].text = obj.files["draft"].text.replace("A,6\n", "")
    setattr(obj.terms, confirm, False)
    x = review(obj)
    assert (
        not x["choice"] and x["blocked"] and x["cases"]["draft"]["contribution"] is None
    )
    assert x["cases"]["draft"]["spend"] == (
        None if confirm == "list_complete" else 35200
    )


@pytest.mark.parametrize("cost", ["", "0", "24", "25"])
def test_margin_and_missing_cost(cost):
    obj = worked()
    obj.files["items"].text = obj.files["items"].text.replace(",12,24,", f",{cost},24,")
    x = review(obj)
    assert x["blocked"] and x["rows"][0]["issues"]
    if not cost or cost == "0":
        assert (
            x["cases"]["draft"]["spend"] is None
            and x["cases"]["draft"]["known"] == 28000
        )


@pytest.mark.parametrize(
    "kind,line",
    [
        ("sales", "2026-12-01,A,9,1"),
        ("sales", "2026-02-31,A,0,0"),
        ("sales", "2026-01-01,A,2,0"),
        ("sales", "2026-11-30,A,2,1"),
        ("draft", "A,0"),
        ("draft", "X,-2"),
        ("draft", "Z,1"),
        ("items", "A,1,3,4,1,8"),
        ("items", "F,1,NaN,1,1,1"),
        ("items", "Z,1,1.301,2,1,1"),
        ("items", "Y,0,1,2,0,3"),
        ("items", "=FORMULA,9,10,20,1,1"),
        ("inbound", "BC1,C,2026-12-05,1"),
        ("inbound", "X,A,2026-11-29,1"),
        ("inbound", "x,B,2026-12-01,0"),
        ("draft", '"unbalanced'),
        ("draft", "A,2,extra"),
    ],
)
def test_invalid(kind, line):
    obj = worked()
    obj.files[kind].text += line + "\n"
    info = preview(obj)
    assert (
        info["errors"]
        and info["errors"][0]["file"] == kind
        and info["errors"][0]["row"] >= 2
    )
    assert (
        "preview_id" not in info
        and post("calculate", basket=files(obj)).status_code == 422
    )


def test_boundaries():
    assert cents("0.29") == 29
    obj = worked()
    obj.terms.no_open = True
    assert preview(obj)["errors"]
    obj.terms.lead = 22
    assert post("preview", basket=files(obj)).status_code == 422
    obj = worked()
    obj.files["items"].text = "a" * (MAX_BYTES + 1)
    assert post("preview", basket=files(obj)).status_code == 422
    obj.files["items"].text = "x" * 1100001
    assert post("preview", basket=files(obj)).status_code == 413
    obj = worked()
    obj.terms.currency = "USD"
    assert preview(obj)["errors"]


def test_unscored_csv_and_formula_fields():
    for text in [" =A1", "+1", "-3", "@x", "\t=1+1"]:
        assert sheet(text).startswith("'")
    obj = worked()
    obj.files["items"].text = obj.files["items"].text.replace(",12,24,", ",,24,")
    result = post(
        "calculate", basket=files(obj), preview_id=preview(obj)["preview_id"]
    ).json()
    rows = list(csv.DictReader(io.StringIO(result["csv"])))
    assert len(rows) == 3 and rows[0]["item_warnings"] and rows[0]["case_spend"] == ""


def test_mapping_stale_and_private_logs(monkeypatch, caplog):
    def forbidden(*a, **k):
        raise AssertionError("Used a demo cache")

    for k in ("trained", "retail", "solve"):
        monkeypatch.setattr(api, k, forbidden)
    obj = worked()
    obj.terms.store = "Private sentinel"
    obj.files["draft"].text = obj.files["draft"].text.replace("sku,units", "code,qty")
    assert preview(obj)["errors"]
    obj.files["draft"].mapping = {"sku": "code", "units": "qty"}
    first = preview(obj)["preview_id"]
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    res = post("calculate", basket=files(obj), preview_id=first)
    assert (
        "Private sentinel" not in caplog.text and "candidate_values" not in caplog.text
    )
    assert res.headers["cache-control"] == "no-store"
    obj.files["items"].text = obj.files["items"].text.replace("A,8", "A,50")
    assert post("calculate", basket=files(obj), preview_id=first).status_code == 409
    other = post(
        "calculate", basket=files(obj), preview_id=preview(obj)["preview_id"]
    ).json()
    assert (
        res.json()["run"] != other["run"]
        and other["cases"]["optimizer"]["lines"][0]["units"] == 0
    )
    assert post("example").json()["cases"]["optimizer"]["lines"][0]["units"] == 12


def test_public_server_boundaries(monkeypatch):
    monkeypatch.setattr(api, "READONLY", True)
    for path in ("calculate", "preview", "results", "export"):
        assert post(path, basket=files(worked())).status_code == 403
    assert post("example", basket=files(worked())).status_code == 422
    assert post("example").json()["source"].startswith("Synthetic")
    assert client.get("/api/review/templates").json()["readonly"]


def test_csv_and_independent_failure(monkeypatch):
    demo = post("example").json()
    records = list(csv.DictReader(io.StringIO(demo["csv"])))
    for case in ("draft", "optimizer", "greedy"):
        data = [v for v in records if v["case"] == case]
        assert len(data) == 3 and all(row["run"] == demo["run"] for row in data)
        for field in ("spend", "served", "contribution"):
            assert sum(float(row[field]) for row in data) == demo["cases"][case][field]
    original = engine.walk

    def broken(*args):
        v = deepcopy(original(*args))
        v["contribution"] += 1
        return v

    monkeypatch.setattr(engine, "walk", broken)
    assert post("example").status_code == 409


def test_held_out_metrics_and_ledger_rebuilt():
    """Independently check every study seed with cumulative deficits, including exclusions."""
    report = json.loads((OUT / "study.json").read_text(encoding="utf8"))
    scored = []
    actual = []
    forecasts = []
    for trial in report["trials"]:
        p, future, inbound = synthetic(trial["seed"])
        daily = []
        for sku in sorted(p.items):
            seen = [
                value
                for (code, d), value in p.sales.items()
                if code == sku and 0 <= (p.day - d).days < 42 and value is not None
            ]
            if len(seen) >= 28 and 2 * sum(x > 0 for x in seen) >= len(seen):
                daily.append(np.mean(seen))
        assert (len(daily) != len(p.items)) == bool(trial["exclusions"])
        if trial["exclusions"]:
            continue
        scored.append(trial)
        demand = np.array(future)
        actual.extend(demand.ravel())
        forecasts.extend(np.repeat(daily, demand.shape[1]))
        for key in ("optimizer", "greedy", "cover"):
            measured = trial[key]
            units = measured["units"]
            spend = served = profit = 0
            for item, need, due, q in zip(
                p.items.values(), demand, inbound, units, strict=True
            ):
                assert q % item["pack"] == 0 and 0 <= q <= item["cap"] * item["pack"]
                spend += item["cost"] * q
                receipts = np.array([due.get(i, 0) for i in range(len(need))])
                receipts[p.terms.lead] += q
                stock = item["stock"] + np.cumsum(receipts - need)
                lost = np.maximum.accumulate(np.maximum(0, -stock))
                n = need.sum() - lost[-1]
                served += n
                profit += (
                    n * (item["price"] - item["cost"])
                    - (stock + lost).sum() * p.holding
                )
            assert (spend, served, profit) == (
                measured["spend"],
                measured["served"],
                measured["contribution"],
            )
            assert measured["fill"] == pytest.approx(served / demand.sum())
    e = np.subtract(forecasts, actual)
    assert np.abs(e).sum() / sum(actual) == pytest.approx(report["forecast"]["wape"])
    assert e.sum() / sum(actual) == pytest.approx(report["forecast"]["bias"])
    assert (
        sum(not x["diagnostics"]["optimal"] for x in scored) == report["fallback_count"]
    )
    for key in ("optimizer", "greedy", "cover"):
        for field, reported in report["means"][key].items():
            assert np.mean([x[key][field] for x in scored]) == pytest.approx(reported)
        if key != "optimizer":
            diffs = np.array(
                [
                    x["optimizer"]["contribution"] - x[key]["contribution"]
                    for x in scored
                ]
            )
            value = report["paired"][key]
            assert (np.sum(diffs > 0), np.sum(diffs == 0), np.sum(diffs < 0)) == (
                value["wins"],
                value["ties"],
                value["losses"],
            )
            assert value["mean"] == pytest.approx(diffs.mean()) and value[
                "median"
            ] == np.median(diffs)


def test_empty_and_unknown_file_sets():
    obj = worked()
    del obj.files["inbound"]
    assert "Choose inbound.csv" in str(preview(obj)["errors"])
    obj = worked()
    obj.files["draft"].text = "sku,sku\nA,1\n"
    assert "distinct" in str(preview(obj)["errors"])
    obj.files[
        "items"
    ].text = "sku,on_hand_units,landed_cost_cad,net_sale_price_cad,units_per_pack,max_packs\n"
    assert preview(obj)["errors"]


def test_readonly_and_local_html_headers():
    response = client.get("/")
    assert "no-transform" in response.headers["cache-control"]
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "no-referrer"
