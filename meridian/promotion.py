"""Fixed-order sensitivity. Elasticities are assumptions, never fitted on these data."""

import numpy as np
from .policy import REVIEW


def simulate(row, paths, discount, holding):
    lead = row["lead"]
    demand = paths[:, : lead + REVIEW, row["id"]]

    def estimate(price, elasticity):
        uplift = (price / row["price"]) ** elasticity
        stock = np.full(len(paths), row["stock"], float)
        sold = short = profit = 0.0
        for i, wanted in enumerate(demand.T):
            stock += row["inbound"][i] + (row["units"] if i == lead else 0)
            cycle = i >= lead
            q = wanted * (uplift if cycle else 1)
            actual = np.minimum(q, stock)
            stock -= actual
            if cycle:
                sold += actual.mean()
                short += (q - actual).mean()
                profit += actual.mean() * (price - row["cost"]) - stock.mean() * holding
        return dict(
            price=price,
            elasticity=elasticity,
            uplift=float(uplift - 1),
            sold=float(sold),
            lost=float(short),
            contribution=round(float(profit), 2),
        )

    reduced = (row["price"] * (100 - discount) + 50) // 100
    return [estimate(row["price"], 0), *[estimate(reduced, e) for e in (-0.5, -1, -2)]]
