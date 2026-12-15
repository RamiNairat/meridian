"""Independent arithmetic and boundary checks on the deployed workflow."""

import numpy as np
import pandas as pd

from meridian import api, forecast, policy


def test_against_daily_inventory_walk():
    rng = np.random.default_rng(911)
    for lead in [0, 2, 6]:
        item = dict(price=590, cost=400, pack=3, cap=9, lead=lead, supplier="Local")
        receipts = rng.integers(0, 3, (1, 28))
        paths = rng.poisson(3, (20, 28, 1))
        line = policy.options([item], [5], receipts, paths, holding=7)[0]
        for packs, gain in enumerate(line.gain):
            profits = []
            for j, sequence in enumerate(paths):
                stock = 5
                lost = profit = 0
                for day in range(lead + 7):
                    stock += receipts[0, day] + (packs * 3 if day == lead else 0)
                    sales = min(stock, sequence[day, 0])
                    lost += sequence[day, 0] - sales
                    stock -= sales
                    profit += 190 * sales - 7 * stock
                profits.append(profit)
                assert lost == line.lost[packs, j]
            np.testing.assert_allclose(np.mean(profits), line.baseline + gain)


def test_poison_holdout():
    rng = np.random.default_rng(111)
    panel = rng.poisson(5, (210, 6)).astype(float)
    dates = pd.date_range("2022-01-01", periods=len(panel))

    def run():
        return forecast.evaluate(
            panel, np.zeros_like(panel), dates, list(range(6)), "test", "hash"
        )

    original, errors = run()
    panel[-28:] += 4000
    changed, other = run()
    assert original["winner"] == changed["winner"]
    assert original["validation"] == changed["validation"]
    np.testing.assert_array_equal(errors, other)
    for m in forecast.NAMES:
        # Bias numerator + actuals recovers the sum of forecasts.
        def expected(report):
            row = report["folds"][-1]["metrics"][m]
            return (1 + row["bias"]) * row["units"]

        np.testing.assert_allclose(expected(original), expected(changed), atol=1e-6)


def test_budget_never_fits(monkeypatch):
    api.trained()

    def forbid(*args, **kwargs):
        raise AssertionError("budget edits must not retrain")

    monkeypatch.setattr(forecast, "fit", forbid)
    p = api.solve(api.Scenario(budget=1498765))
    assert p["summary"]["spend"] <= 1498765
    for r in p["rows"]:
        assert 0 <= r["packs"] <= min(r["cap"], r["request"])
        assert r["units"] == r["packs"] * r["pack"]
        assert r["spend"] == r["units"] * r["cost"]


def test_repeatable_replay_and_no_budget():
    s = api.Scenario(budget=0)
    result = api.reveal(28, s)
    assert result["rule"]["spend"] == result["optimized"]["spend"] == 0
    assert result["optimized"]["contribution"] == result["rule"]["contribution"]
    assert result["rule"]["lost"] == result["optimized"]["lost"]
