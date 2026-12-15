"""Offline, synthetic single-origin comparison. No use of V2.1 results or UK data."""

import csv
import io
import json
from datetime import date, timedelta
from itertools import product
from statistics import mean, median
from time import perf_counter
import numpy as np

from .data import ROOT
from . import policy
from .review import calculate, prepare, history, VERSION, SOLVER
from .review_input import worked, parse, Files, COLUMNS
from .review_web import export

OUT = ROOT / "results/v22"


def realized(items, units, demand, inbound, lead, holding):
    """Independent scalar ledger. Inventory receipts precede the sale on each date."""
    sales = contribution = spend = 0
    total = 0
    for it, qty, path, receipts in zip(items, units, demand, inbound, strict=True):
        spend += it["cost"] * qty
        balance = it["stock"]
        for d, need in enumerate(path):
            balance += int(receipts.get(d, 0)) + (qty if d == lead else 0)
            served = min(balance, int(need))
            total += int(need)
            sales += served
            balance -= served
            contribution += served * (it["price"] - it["cost"]) - balance * holding
    return dict(
        spend=int(spend),
        served=int(sales),
        fill=sales / total if total else None,
        contribution=int(contribution),
    )


def exhaustive(budget, receipt):
    # Fixed fixtures transcribed independently of the production sample generator.
    items = [
        dict(stock=a, cost=c, price=p)
        for a, c, p in [(8, 1200, 2400), (4, 1000, 2500), (3, 2000, 2800)]
    ]
    demand = [[2] * 10, [1] * 10, [1] * 10]
    inbound = [{}, {1: 12} if receipt else {}, {}]
    baskets = []
    for a, b, c in product(range(7), repeat=3):
        baskets.append(
            dict(
                packs=[a, b, c],
                **realized(items, [6 * a, 6 * b, 4 * c], demand, inbound, 3, 2),
            )
        )
    feasible = [v for v in baskets if v["spend"] <= budget]
    best = max(feasible, key=lambda v: v["contribution"])
    return dict(
        budget=budget,
        receipt=receipt,
        count=len(baskets),
        feasible=len(feasible),
        best=best,
        draft=next(v for v in baskets if v["packs"] == [1, 2, 2]),
        baskets=baskets,
    )


def synthetic(seed):
    rng = np.random.default_rng(seed)
    base = worked()
    day = date.fromisoformat(base.terms.asof)
    lead = int(rng.integers(1, 8))
    base.terms.lead = lead
    base.terms.budget = str(int(rng.integers(130, 490)))
    base.terms.holding = "0.04"
    rows = {k: [] for k in COLUMNS}
    receipts = []
    future = []
    for i in range(6):
        sku = f"P{i}"
        rate = rng.uniform(1.3, 6.5)
        cost = int(rng.integers(3, 26))
        price = cost + int(rng.integers(1, 21))
        pack = int(rng.integers(2, 10))
        stock = int(rng.uniform(0, lead + 6) * rate)
        rows["items"].append([sku, stock, cost, price, pack, 8])
        rows["draft"].append([sku, pack])
        observed = rng.poisson(rate, 42)
        available = rng.random(42) > rng.uniform(0, 0.23)
        for j in range(42):
            rows["sales"].append(
                [
                    day - timedelta(days=41 - j),
                    sku,
                    int(observed[j]) if available[j] else 0,
                    int(available[j]),
                ]
            )
        inc = {}
        if rng.random() < 0.48:
            due = int(rng.integers(0, lead + 5))
            inc[due] = int(rng.integers(1, 4)) * pack
            rows["inbound"].append(
                [f"L{i}", sku, day + timedelta(days=due + 1), inc[due]]
            )
        receipts.append(inc)
        future.append(rng.poisson(rate * rng.lognormal(-0.125, 0.5), lead + 7).tolist())
    base.terms.no_open = not rows["inbound"]
    for k, entries in rows.items():
        buf = io.StringIO()
        csv.writer(buf).writerows([COLUMNS[k], *entries])
        base.files[k] = Files(text=buf.getvalue())
    parsed, check = parse(base)
    if check["errors"]:
        raise ValueError(check["errors"])
    return parsed, future, receipts


def study(n=80):
    trials = []
    for seed in range(22000, 22000 + n):
        p, actual, receipts = synthetic(seed)
        start = perf_counter()
        rows, lines, _, blocked = prepare(p)
        observed = [history(p, r["sku"])[0] for r in rows]
        rec = dict(
            seed=seed,
            lead=p.terms.lead,
            budget=p.cash,
            accepted={
                str(t): all(
                    len(x) >= t and sum(v > 0 for v in x) * 2 >= len(x)
                    for x in observed
                )
                for t in [21, 28, 35]
            },
            exclusions={r["sku"]: r["issues"] for r in rows if r["issues"]},
        )
        trials.append(rec)
        if blocked:
            continue
        rec["prepare_s"] = perf_counter() - start
        rec["truth"] = sum(map(sum, actual))
        rec["absolute_error"] = sum(
            abs(r["daily"] - v) for r, path in zip(rows, actual) for v in path
        )
        rec["signed_error"] = sum(
            r["daily"] - v for r, path in zip(rows, actual) for v in path
        )
        for key in (
            np.random.default_rng([seed, 12])
            .permutation(["optimizer", "greedy", "cover"])
            .tolist()
        ):
            diag = {}
            start = perf_counter()
            if key == "optimizer":
                packs, status = policy.optimize(
                    lines,
                    p.cash,
                    limits=policy.Limits("interactive", 3),
                    diagnostics=diag,
                )
                rec.update(status=status, diagnostics=diag)
            else:
                packs = (policy.greedy if key == "greedy" else policy.rule)(
                    lines, p.cash
                )
            elapsed = perf_counter() - start
            units = [int(a * b["pack"]) for a, b in zip(packs, rows, strict=True)]
            values = realized(rows, units, actual, receipts, p.terms.lead, p.holding)
            if values["spend"] > p.cash:
                raise ArithmeticError("Budget violation")
            rec[key] = dict(units=units, seconds=elapsed, **values)
    used = [t for t in trials if not t["exclusions"]]
    result = dict(
        version=VERSION,
        solver=SOLVER,
        generated=n,
        included=len(used),
        threshold_counts={
            k: sum(t["accepted"][k] for t in trials) for k in ("21", "28", "35")
        },
        fallback_count=sum(not t["diagnostics"]["optimal"] for t in used),
        trials=trials,
    )
    if not used:
        return result
    result["fallback_rate"] = result["fallback_count"] / len(used)
    result["prepare_ms"] = mean(t["prepare_s"] for t in used) * 1000
    result["means"] = {
        k: {
            v: mean(t[k][v] for t in used)
            for v in ("spend", "fill", "contribution", "seconds")
        }
        for k in ("optimizer", "greedy", "cover")
    }
    total = sum(t["truth"] for t in used)
    result["forecast"] = {
        m: sum(t[e] for t in used) / total
        for m, e in (("wape", "absolute_error"), ("bias", "signed_error"))
    }
    result["paired"] = {}
    for method in ("greedy", "cover"):
        diff = [
            t["optimizer"]["contribution"] - t[method]["contribution"] for t in used
        ]
        result["paired"][method] = dict(
            mean=mean(diff),
            median=median(diff),
            wins=sum(d > 0 for d in diff),
            ties=diff.count(0),
            losses=sum(d < 0 for d in diff),
            loss_seed=next((t["seed"] for t, d in zip(used, diff) if d < 0), None),
            tie_seed=next((t["seed"] for t, d in zip(used, diff) if d == 0), None),
        )
    return result


def render(s):
    count = s["included"]
    rows = [
        "# V2.2 · Synthetic order evaluation",
        "",
        f"{count} of {s['generated']} independent six-item histories qualified. Excluded {s['generated'] - count} whole baskets. Each history contributes one decision per policy. [All seeds and exclusions](study.json).",
        "",
    ]
    if not count:
        return "\n".join(rows)
    rows += [
        "## Forecast error",
        "",
        f"Across qualified items and dates the recent available-day mean had WAPE {s['forecast']['wape']:.2%} and signed bias {s['forecast']['bias']:+.2%} against future generated demand. Both use total actual units as denominator. Positive bias means overforecast. Eligible basket counts when requiring 21, 28 or 35 available days were {', '.join(str(s['threshold_counts'][k]) for k in ('21', '28', '35'))}. Only the 28-day rule determined the evaluation set.",
        "",
        "## Simulated inventory outcomes",
        "",
        "|Rule|Mean spend CAD|Mean fill|Mean contribution CAD|Mean solve ms|",
        "|---|---:|---:|---:|---:|",
    ]
    for k, v in s["means"].items():
        rows.append(
            f"|{k}|{v['spend'] / 100:.2f}|{v['fill']:.3%}|{v['contribution'] / 100:.2f}|{v['seconds'] * 1000:.3f}|"
        )
    rows += [
        "",
        f"Optimizer fallbacks {s['fallback_count']} of {count} ({s['fallback_rate']:.2%}) at three seconds. Policy time excludes shared path and option preparation ({s['prepare_ms']:.2f} ms mean), parsing and scoring. Timings vary with hardware. Fill is averaged over basket-level unit ratios.",
        "",
        "|Optimizer minus|Mean CAD|Median CAD|Wins|Ties|Losses|First loss seed|First tie seed|",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for k, v in s["paired"].items():
        rows.append(
            f"|{k}|{v['mean'] / 100:+.2f}|{v['median'] / 100:+.2f}|{v['wins']}|{v['ties']}|{v['losses']}|{v['loss_seed'] or '—'}|{v['tie_seed'] or '—'}|"
        )
    rows += [
        "",
        "## Design",
        "",
        "Seeds begin at 22000. Each item has 42 Poisson sales opportunities with a daily rate drawn uniformly from 1.3 to 6.5 and an independent availability mask. Future Poisson rates include a mean-one lognormal shock with log SD 0.5. Histories with insufficient in-stock or selling days are excluded as a whole. This selects regular sellers. A common budget, lead time, receipts and bootstrap draws define all three policies within a basket. The cover rule and greedy ranking are unchanged from V2.1. Order of policy execution is randomized per seed.",
        "",
        "A separate scalar ledger scores the same unseen demand for each policy through lead plus seven days. Better expected contribution on sampled paths does not guarantee better realized performance. These are descriptive simulations under one generator, with no field evidence, causal inference or willingness-to-pay estimate. Do not pool with the V2.1 study.",
    ]
    return "\n".join(rows) + "\n"


def main():
    OUT.mkdir(exist_ok=True)
    checks = []
    for budget, receipt in [(36000, True), (24000, True), (36000, False)]:
        oracle = exhaustive(budget, receipt)
        p, _ = parse(worked(str(budget // 100), receipt))
        result = calculate(p, "Synthetic worked example")
        choice = result["cases"][result["choice"]]
        for k in ("spend", "served", "contribution", "fill"):
            if choice[k] != oracle["best"][k]:
                raise ArithmeticError(k)
        checks.append(oracle)
        if len(checks) == 1:
            (OUT / "sample.csv").write_text(
                export(result, p.terms), encoding="utf8", newline=""
            )
    study_data = study()
    for name, data in [("enumeration", checks), ("study", study_data)]:
        (OUT / (name + ".json")).write_text(
            json.dumps(data, indent=2, allow_nan=False), encoding="utf8"
        )
    (OUT / "EVALUATION.md").write_text(render(study_data), encoding="utf8")
    print(render(study_data))


if __name__ == "__main__":
    main()
