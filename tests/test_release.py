"""Cross-check the released evidence and reject corrupted weekly ledgers."""

import csv

import pytest
from meridian import reliability as audit
from meridian import verify_forecasts as forecasts
from meridian.experiment import OUT
from meridian.findings import for_ui


def test_generated_release(tmp_path, monkeypatch):
    reports = {
        k: audit.read(OUT / (file + ".json"))
        for k, file in [
            ("research", "experiment"),
            ("interactive", "interactive"),
            ("stress", "stress"),
        ]
    }
    monkeypatch.setattr(audit, "OUT", tmp_path)
    summary = audit.compare(reports)
    assert summary["research"]["all_optimal"]
    assert summary["stress"]["fallbacks"] >= 128
    assert all(s["min_advantage_cents"] >= 0 for s in summary.values())
    with (tmp_path / "decisions.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert (
        len(rows) == len({(r["experiment"], r["seed"], r["date"]) for r in rows}) == 768
    )
    for row in rows:
        assert float(row["utilization"]) == pytest.approx(
            int(row["spend"]) / int(row["budget"])
        )
        assert (row["optimal"] == "True") == (row["status"] == "Optimal")
    text = audit.markdown(reports, summary)
    for mode, report in reports.items():
        view = for_ui(report)
        assert f"|{mode}|64|{view['optimal']}/256|" in text
        assert view["results"] == summary[mode]["results"]
    if summary["research"]["results"]["greedy"]["delta"]["contribution"]["losses"]:
        assert "mean was lower" in (tmp_path / "loss-example.md").read_text(
            encoding="utf8"
        )


def test_bad_reconciliation():
    ref = audit.read(OUT.parent / "v2/experiment.json")
    actual = audit.read(OUT / "stress.json")
    actual["trials"][0]["optimized"]["weeks"][0]["diagnostics"]["objective_value"] -= 1
    with pytest.raises(ValueError, match="Objective degraded"):
        audit.check(actual, ref)
    actual["errors"] = [{"error": "forced"}]
    with pytest.raises(ValueError, match="Partial run"):
        audit.check(actual, ref)


def test_synthetic_rolling_origin_refit():
    assert forecasts.audit("demo") == audit.read(OUT / "forecasts.json")["demo"]


def test_missing_experiment_and_timing(tmp_path, monkeypatch):
    from meridian import evidence, analytics
    from fastapi import HTTPException
    from shutil import copyfile

    copyfile(OUT / "reconciliation.json", tmp_path / "reconciliation.json")
    monkeypatch.setattr(evidence, "CURRENT", tmp_path)
    text = evidence.report()
    assert "Runtime measurements unavailable" in text
    assert text.count("No released measurement.") == 3
    assert evidence.fmt(float("nan")) == "—"
    monkeypatch.setattr(analytics, "OUT", tmp_path / "v2")
    for name in ["bogus", "stress"]:
        with pytest.raises(HTTPException) as e:
            analytics.metrics("experiment", name)
        assert e.value.status_code == 404


def test_failed_attempt_is_archived(tmp_path, monkeypatch):
    from meridian import experiment as e

    config = audit.read(e.DEFAULT)
    for factor in e.FACTORS:
        config[factor] = config[factor][:1]
    path = tmp_path / "design.json"
    e.atomic(path, config)

    def fail(*args):
        raise RuntimeError("private text")

    monkeypatch.setattr(e, "trial", fail)
    record = e.run(path, tmp_path, "research", 0)
    assert record["errors"] == [dict(seed=config["seed_start"], error="RuntimeError")]
    assert not record["all_optimal"] and not (tmp_path / "experiment.json").exists()
    archived = next((tmp_path / "runs").glob("*.json"))
    assert audit.read(archived) == record and "private text" not in archived.read_text()
    assert e.same_summary({"rate": 0.2}, {"rate": 0.2 + 1e-15})
    assert not e.same_summary({"rate": 0.2}, {"rate": 0.3})
    assert not e.same_summary(1, True)
