from itertools import product
from random import Random

import numpy as np
import pytest

from meridian.policy import optimize, options, plan


def item(pack, cost, margin, cap=1, lead=0):
    return dict(
        pack=pack,
        cost=cost,
        price=cost + margin,
        cap=cap,
        lead=lead,
        supplier="Northline",
    )


def demand(q):
    y = np.zeros((1, 28, len(q)))
    y[0, 0] = q
    return y


@pytest.mark.parametrize(
    "budget,expected,value", [(60, [0, 1, 1], 38), (70, [1, 1, 0], 44), (0, [0] * 3, 0)]
)
def test_hand(budget, expected, value):
    # CAD 40/4, 30/5, 30/6 per unit in cents.
    items = [item(4, 1000, 600), item(5, 600, 400), item(6, 500, 300)]
    p = plan(
        items, [0] * 3, np.zeros((3, 28)), demand([4, 5, 6]), budget * 100, holding=0
    )
    assert p["status"] == "Optimal"
    assert [r["packs"] for r in p["rows"]] == expected
    assert p["summary"]["objective"] == value * 100


def test_exhaustive():
    rng = Random(22)
    for trial in range(20):
        items = [
            item(rng.randint(1, 4), rng.randint(2, 50), rng.randint(3, 80), 3)
            for _ in range(4)
        ]
        lines = options(
            items,
            [0] * 4,
            np.zeros((4, 28)),
            np.random.default_rng(trial).poisson(0.6, (4, 28, 4)),
        )

        def obj(xs):
            return sum(line.gain[p] for line, p in zip(lines, xs))

        prev = 0
        for cash in [0, 80, 150, 260]:
            choices = product(*[range(len(line.gain)) for line in lines])
            best = max(
                obj(x)
                for x in choices
                if sum(p * line.cost for line, p in zip(lines, x)) <= cash
            )
            x, status = optimize(lines, cash)
            assert status == "Optimal" and obj(x) == pytest.approx(best)
            assert obj(x) >= prev - 1e-6
            prev = obj(x)


def test_timing():
    inbound = np.zeros((1, 28))

    def buy(stock=0, q=4, budget=80, delay=0):
        return plan([item(4, 20, 10)], [stock], inbound, demand([q]), budget, delay)[
            "rows"
        ][0]

    assert buy()["packs"] == 1
    assert buy(delay=4)["early"] == 4 and buy(delay=4)["packs"] == 0
    assert buy(5)["packs"] == buy(q=0)["packs"] == buy(budget=79)["packs"] == 0
    inbound[0, 1] = 8
    assert buy()["packs"] == 1
    inbound[0, 0] = 4
    assert buy()["packs"] == 0
