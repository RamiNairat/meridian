import re

import duckdb
import numpy as np
import pytest

from meridian import api
from meridian.data import ROOT
from meridian.promotion import simulate
from meridian.star import export


def test_sensitivity():
    r = dict(price=1000, cost=500, lead=1, stock=1000, inbound=[0] * 8, units=0, id=0)
    paths = np.full((3, 8, 1), 10.0)
    a, _, unit, _ = simulate(r, paths, 10, 0)
    assert a["sold"] == 70 and a["contribution"] == 35000
    assert unit["sold"] == pytest.approx(70 / 0.9)
    assert unit["contribution"] == round(70 / 0.9 * 400, 2)
    r["stock"] = 10
    assert all(c["sold"] == 0 for c in simulate(r, paths, 10, 2))
    base = api.solve(api.Scenario())
    cases = api.promotion(32, 15, api.Scenario())
    assert len(cases["cases"]) == 4 and cases["run"] == base["run"]


def test_measure_parity(tmp_path):
    # Evaluate the small SUM / DIVIDE subset over product-store filters.
    # Separately recompute the business measures from source movement and cost.
    export(tmp_path)
    query = (ROOT / "docs/Measures.dax").read_text()
    formulas = dict(re.findall(r"MEASURE FactSales\[([^]]+)\] = (.+)", query))
    with duckdb.connect() as db:
        db.read_parquet(str(tmp_path / "FactSales.parquet")).create_view("f")
        frame = db.sql("select * from f").df()
    source = api.retail().frame.merge(
        api.retail().sales[["day", "id", "store", "sku"]], on=["day", "id"]
    )
    for store in [None, "Queen West", "Leslieville", "Port Credit"]:
        actual = frame if store is None else frame[frame.store == store]
        ledger = source if store is None else source[source.store == store]
        group = ledger.groupby("id")[["sold", "returned"]].sum()
        items = api.retail().items
        amounts = [
            (
                (r.sold - r.returned) * items[i]["price"],
                (r.sold - r.returned) * (items[i]["price"] - items[i]["cost"]),
            )
            for i, r in group.iterrows()
        ]
        revenue, margin = np.sum(amounts, axis=0)
        expected = {
            "Net Sales CAD": revenue / 100,
            "Margin CAD": margin / 100,
            "Net Units": ledger.sold.sum() - ledger.returned.sum(),
            "Return Rate": ledger.returned.sum() / ledger.sold.sum(),
            "Margin Rate": margin / revenue,
        }

        def value(formula):
            if formula == "100":
                return 100
            match = re.fullmatch(r"SUM\(FactSales\[(\w+)\]\)", formula)
            if match:
                return actual[match.group(1)].sum()
            match = re.fullmatch(r"DIVIDE\((.+), (.+)\)", formula)
            assert match
            divisor = value(match.group(2))
            return value(match.group(1)) / divisor if divisor else None

        assert formulas.keys() == expected.keys()
        for name, formula in formulas.items():
            assert value(formula) == pytest.approx(expected[name])
