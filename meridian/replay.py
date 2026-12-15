"""One-way boundary between the decision loop and the environment."""

from functools import lru_cache

import numpy as np

from .forecast import NAMES, H, draws, fit, predict
from .policy import REVIEW, options, choose, METHODS


@lru_cache(maxsize=2)
def frozen(data):
    from .forecast import bundle

    b = bundle(data)
    t = len(data.y) - 2 * H
    name = b["report"]["winner"]
    model = fit(data.y[:t], data.promos, b["dates"]) if name == NAMES[2] else None
    return name, b["errors"], b["dates"], model


def decide(
    data,
    history,
    stock,
    pending,
    scenario,
    method,
    training=None,
    limits=None,
    diagnostics=None,
):
    name, errors, dates, model = training if training is not None else frozen(data)
    point = predict(name, history, data.promos, dates, model)
    lines = options(
        data.items,
        stock,
        pending,
        draws(point, errors),
        scenario.delay,
        scenario.service,
        scenario.holding,
    )
    packs, status = choose(
        lines, scenario.budget, method, scenario.premium, limits, diagnostics
    )
    return [(line.lead, p * line.item["pack"]) for line, p in zip(lines, packs)], status


def simulate(
    data, start, s, method, truth, training=None, stock_ratio=1.0, limits=None
):
    stock, pending = data.snapshot(start)
    stock = np.floor(stock * stock_ratio).astype(int)
    initial = int(stock.sum() + pending.sum())
    history = data.y[:start].copy()
    margin = np.array([i["price"] - i["cost"] for i in data.items])
    cost = np.array([i["cost"] for i in data.items])
    reference = history[-28:].mean(0) * 7
    weekly = []
    sold = held = spend = earned = 0
    for week in range(4):
        diagnostics = {}
        current = limits[week] if isinstance(limits, tuple) else limits
        order, status = decide(
            data, history, stock, pending, s, method, training, current, diagnostics
        )
        expense = 0
        for i, (lead, qty) in enumerate(order):
            pending[i, lead] += qty
            expense += qty * cost[i]
        assert expense <= s.budget
        spend += expense
        weekly.append(
            dict(
                date=str(data.dates[len(history)].date()),
                spend=int(expense),
                status=status,
                **({"diagnostics": diagnostics} if diagnostics else {}),
                units=sum(q for _, q in order),
            )
        )
        observed = []
        for day in range(REVIEW):
            stock += pending[:, 0]
            pending = np.roll(pending, -1, axis=1)
            pending[:, -1] = 0
            wanted = truth[week * REVIEW + day]
            sales = np.minimum(stock, wanted)
            stock -= sales
            observed.append(sales)
            held += stock.sum()
            earned += sales @ margin
            sold += sales.sum()
        history = np.vstack([history, observed])
    # Recover landed cost on residual assets (COGS only on sales), then penalize
    # deficient terminal cover. No access to demand beyond replay.
    reserve = round(
        float(0.10 * (np.maximum(0, reference - stock - pending.sum(1)) @ margin))
    )
    net = int(earned - held * s.holding - reserve)
    assert (
        initial + sum(w["units"] for w in weekly) == stock.sum() + pending.sum() + sold
    )
    return dict(
        starting=initial,
        sold=int(sold),
        held=int(held),
        earned=int(earned),
        fill=float(sold / truth.sum()) if truth.sum() else None,
        lost=int(truth.sum() - sold),
        spend=int(spend),
        ending=int(stock.sum()),
        pipeline=int(pending.sum()),
        reserve=reserve,
        contribution=net,
        sensitive=int(net - held * 2),
        weeks=weekly,
    )


def replay(data, offset, scenario, limits=None):
    if offset not in (28, 35, 42, 49, 56):
        raise ValueError("Select one of the five historical Mondays")
    t = len(data.y) - offset
    truth = np.load(data.path / "replay_only.npy")[t : t + H]
    return dict(
        start=str(data.dates[t].date()),
        end=str(data.dates[t + H - 1].date()),
        demand=int(truth.sum()),
        params=scenario.model_dump(),
        **{k: simulate(data, t, scenario, k, truth, limits=limits) for k in METHODS},
    )
