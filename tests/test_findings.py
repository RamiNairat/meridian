"""The evidence renderer must never infer performance from a policy name."""

import json
from copy import deepcopy
import pytest
from meridian import experiment as e
from meridian.findings import analyze, describe, experiment_section, for_ui


def synthetic(diffs):
    rows = []
    for seed, diff in enumerate(diffs):
        row = {"seed": seed}
        for method in e.METHODS:
            row[method] = dict(
                contribution=100000 + (diff if method == "optimized" else 0),
                fill=0.7,
                lost=30,
                seconds=0.1,
                spend=500,
                ending=5,
                pipeline=0,
                weeks=[
                    dict(status="Optimal", diagnostics=dict(optimal=True))
                    for _ in range(4)
                ],
            )
        rows.append(row)
    return dict(mode="fixture", expected=len(diffs), trials=rows)


@pytest.mark.parametrize(
    "values,direction,interval",
    [
        ([1, 2, 3, 4], "higher", "excludes zero"),
        ([-99, -99, -99], "lower", "excludes zero"),
        ([0, 0, 0], "zero", "includes zero"),
        ([-1, 1], "zero", "includes zero"),
        ([200, -190, 0], "higher", "includes zero"),
        ([-200, 190, 0], "lower", "includes zero"),
        ([100], "higher", "unavailable"),
    ],
)
def test_dynamic(values, direction, interval):
    report = synthetic(values)
    report["results"] = {"greedy": {"delta": 123456}}
    text = experiment_section(report)
    assert direction in text and interval in text and "123456" not in text
    assert for_ui(report)["narrative"] in text
    assert "Exact narrowly" not in text


def test_practical_and_statistical():
    d = e.paired([2, 3, 4, 4, 3], 100000)
    assert d["median"] == 3 and d["relative"] == pytest.approx(0.000032)
    assert "small" in describe(d) and "excludes zero" in describe(d)
    mixed = e.paired([-1, 0, 2], 0)
    assert mixed["relative"] is None and "undefined" in describe(mixed)
    assert (
        mixed["win_rate"]
        == mixed["loss_rate"]
        == mixed["tie_rate"]
        == pytest.approx(1 / 3)
    )


def test_incomplete_and_unknown():
    report = synthetic([5, -2, 1])
    report["trials"][1]["optimized"]["weeks"].pop()
    w = report["trials"][0]["optimized"]["weeks"][0]
    w.update(
        status="Feasible fallback",
        diagnostics=dict(optimal=False, fallback_method="greedy"),
    )
    report["trials"][2]["optimized"]["seconds"] = None
    report["trials"][0]["greedy"]["fill"] = None
    info = analyze(report)
    assert not info["all_optimal"] and info["n"] == 2 and info["fallbacks"] == 1
    assert info["results"]["greedy"]["delta"]["seconds"]["n"] == 1
    assert info["results"]["greedy"]["delta"]["fill"]["n"] == 1
    assert "2 of 3" in experiment_section(report)
    assert "Uncertified" in for_ui(report)["narrative"]
    assert "No measured" in experiment_section({})
    assert "nan" not in experiment_section({}).lower()


def test_rejected_run_cannot_displace_reference(tmp_path):
    reference = json.loads((e.OUT / "experiment.json").read_text())
    e.publish(tmp_path, reference)
    path = tmp_path / "experiment.json"
    before = path.read_bytes()
    for i in range(4):
        bad = deepcopy(reference)
        bad["id"] = str(i)
        if i == 0:
            bad["trials"][0]["optimized"]["weeks"][0]["diagnostics"]["optimal"] = False
        if i == 1:
            bad["trials"].pop()
        if i == 2:
            bad["mode"] = "interactive"
        if i == 3:
            bad["trials"][0]["greedy"]["contribution"] = None
        archive = e.publish(tmp_path, bad)
        assert archive.exists() and path.read_bytes() == before
        with pytest.raises(FileExistsError):
            e.publish(tmp_path, bad)


def test_trial_reconciliation():
    report = json.loads((e.OUT / "experiment.json").read_text())
    s = analyze(report)
    assert s["optimal"] == 4 * s["n"] and s["all_optimal"]
    for t in report["trials"]:
        for week in t["optimized"]["weeks"]:
            d = week["diagnostics"]
            assert d["objective_value"] >= max(d["candidate_values"].values())
            assert d["spend"] == week["spend"] <= t["budget"] and d["gap"] == 0
            assert d["fallback_method"] is None and d["elapsed_seconds"] >= 0
