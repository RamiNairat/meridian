"""Reconcile displayed totals using direct inventory walks, independent of the optimizer."""

import numpy as np

from .data import ROOT, atomic


def walk(plan, paths, zero=False):
    nightly = plan["params"]["holding"]
    earned = held = lost = sold = 0.0
    for r in plan["rows"]:
        stock = np.full(len(paths), r["stock"], float)
        for t, receipt in enumerate(r["inbound"]):
            stock += receipt + (r["units"] if t == r["lead"] and not zero else 0)
            wanted = paths[:, t, r["id"]]
            units = np.minimum(wanted, stock)
            stock -= units
            held += float(stock.mean())
            earned += float(units.mean()) * (r["price"] - r["cost"])
            sold += float(units.mean())
            lost += float((wanted - units).mean())
    return dict(
        contribution=earned - held * nightly,
        lost=lost,
        fill=sold / (sold + lost),
        unit_nights=held,
        earned=earned,
    )


def audit():
    from .api import Scenario, solve, trained

    reports = []
    for s in (
        Scenario(),
        Scenario(holding=4),
        Scenario(delay=4),
        Scenario(delay=4, budget=1700000),
    ):
        p = solve(s)
        result = walk(p, trained()["paths"])
        base = walk(p, trained()["paths"], True)
        summary = p["summary"]
        for field in ["contribution", "fill", "lost"]:
            assert abs(result[field] - summary[field]) < 0.0051
        assert (
            sum(r["cost"] * r["pack"] * r["packs"] for r in p["rows"])
            == summary["spend"]
        )
        assert (
            abs(result["contribution"] - base["contribution"] - summary["objective"])
            < 0.0051
        )
        reports.append(
            dict(
                params=p["params"],
                run=p["run"],
                walk=result,
                baseline=base,
                summary=summary,
            )
        )
    a, b = reports[:2]
    return dict(
        plans=reports,
        correct_CAD=(b["walk"]["contribution"] - a["walk"]["contribution"]) / 100,
        old_CAD=(b["summary"]["objective"] - a["summary"]["objective"]) / 100,
    )


if __name__ == "__main__":
    out = audit()
    atomic(ROOT / "results/v21/reconciliation.json", out)
    print(out["correct_CAD"], out["old_CAD"])
