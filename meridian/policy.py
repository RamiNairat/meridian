"""Periodic review with lost sales and a single shared cash constraint.

Additional units sell against the no-order path's *post-arrival* lost sales,
FIFO. This makes pack marginal values non-increasing for nonnegative margin.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
import math
import time
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .data import SUPPLIER

REVIEW = 7
# Keep the native HiGHS runtime on one durable thread across web requests.
_solver = ThreadPoolExecutor(max_workers=1, thread_name_prefix="highs")


@dataclass(frozen=True)
class Option:
    item: dict
    lead: int
    stock: int
    inbound: np.ndarray
    target: int
    need: int
    request: int
    demand: float
    early: float
    lost: np.ndarray
    gain: np.ndarray
    baseline: float

    @property
    def cost(self):
        return self.item["cost"] * self.item["pack"]


def options(items, stock, receipts, paths, delay=0, service=0.90, holding=2):
    # paths: draw x day x item. Receipts precede sales, even on day zero.
    result = []
    for i, item in enumerate(items):
        lead = item["lead"] + (delay if item["supplier"] == SUPPLIER else 0)
        h = lead + REVIEW
        if paths.shape[1] < h:
            raise ValueError("Forecast does not cover protection period")
        demand = paths[:, :h, i]
        incoming = receipts[i, :h]
        balance = stock[i] + (incoming - demand).cumsum(1)
        missed = np.maximum.accumulate(np.maximum(-balance, 0), axis=1)
        early = missed[:, lead - 1] if lead else np.zeros(len(paths))
        after = missed[:, lead:] - early[:, None]
        target = math.ceil(np.quantile(demand.sum(1), service, method="higher"))
        need = math.ceil(np.quantile(after[:, -1], service, method="higher"))
        request = math.ceil(need / item["pack"])
        qty = np.arange(min(request, item["cap"]) + 1) * item["pack"]
        extra = np.minimum(qty[:, None, None], after)
        margin = item["price"] - item["cost"]
        assert margin >= 0 and holding >= 0
        gain = margin * extra[:, :, -1].mean(1) - holding * (
            qty[:, None, None] - extra
        ).sum(2).mean(1)
        base = (
            margin * (demand.sum(1) - missed[:, -1]).mean()
            - holding * (balance + missed).sum(1).mean()
        )
        lost = missed[:, -1] - extra[:, :, -1]
        result.append(
            Option(
                item,
                lead,
                int(stock[i]),
                incoming,
                target,
                need,
                request,
                float(demand.sum(1).mean()),
                float(early.mean()),
                lost,
                gain,
                float(base),
            )
        )
    return result


def rule(lines, budget):
    # Fill lowest days of cover first. Stop at the last profitable pack.
    choice = [0] * len(lines)
    for i in sorted(
        range(len(lines)),
        key=lambda i: (
            (lines[i].stock + sum(lines[i].inbound))
            * (lines[i].lead + REVIEW)
            / max(0.001, lines[i].demand),
            i,
        ),
    ):
        line = lines[i]
        choice[i] = int(min((np.diff(line.gain) > 1e-7).sum(), budget // line.cost))
        budget -= choice[i] * line.cost
    return choice


def exact_core(ids, costs, values, budget, n, deadline):
    """Shrink the knapsack by the fractional relaxation's dual bound.

    For price lambda at the fractional break, every deviation from selecting
    positive reduced values consumes |value - lambda*cost| of the bound.
    Fix only offers whose deviation would fall strictly below a feasible plan.
    """
    order = np.argsort(-values / costs, kind="stable")
    split = int(np.searchsorted(costs[order].cumsum(), budget, side="right"))
    j = order[split]
    price = values[j] / costs[j]
    reduced = values - price * costs
    upper = budget * price + np.maximum(reduced, 0).sum()
    lower = 0.0
    # Try the density prefix and a few single omissions near its boundary.
    for skip in [-1, *order[max(0, split - 12) : split]]:
        cash = budget
        gain = 0.0
        for k in order:
            if k != skip and costs[k] <= cash:
                cash -= costs[k]
                gain += values[k]
        lower = max(gain, lower)
    gap = max(0.0, upper - lower) + 1e-6
    fixed = reduced > gap
    core = np.flatnonzero(abs(reduced) <= gap)
    picks = np.bincount(ids[fixed], minlength=n)
    cash = budget - costs[fixed].sum()
    if not len(core):
        return picks.tolist()
    step = np.gcd.reduce(costs[core])
    capacity = int(cash // step)
    if len(core) * (capacity + 1) > 35_000_000:
        return None
    best = np.zeros(capacity + 1)
    take = np.zeros((len(core), capacity + 1), bool)
    for row, k in enumerate(core):
        if time.perf_counter() > deadline:
            return None
        w = costs[k] // step
        if w <= capacity:
            new = best[:-w] + values[k]
            take[row, w:] = new > best[w:]
            np.maximum(best[w:], new, out=best[w:])
    for row in reversed(range(len(core))):
        if take[row, capacity]:
            k = core[row]
            picks[ids[k]] += 1
            capacity -= costs[k] // step
    return picks.tolist()


@dataclass(frozen=True)
class Limits:
    mode: str = "interactive"
    seconds: float | None = None

    def __post_init__(self):
        if self.mode not in ("interactive", "research"):
            raise ValueError("Unknown solve mode")
        seconds = self.seconds
        if seconds is None:
            key = "MERIDIAN_" + self.mode.upper() + "_SECONDS"
            seconds = float(os.getenv(key, "30" if self.mode == "research" else "3"))
        if (
            not math.isfinite(seconds)
            or seconds < 0
            or (self.mode == "interactive" and seconds > 10)
        ):
            raise ValueError("Invalid solve deadline (interactive range 0–10 seconds)")
        object.__setattr__(self, "seconds", float(seconds))


def valid_vector(value, limits):
    """Reject fractional or malformed incumbents before any integer conversion."""
    try:
        a = np.asarray(value)
        caps = np.asarray(limits)
        if (
            a.shape != caps.shape
            or a.dtype.kind not in "iuf"
            or not np.all(np.isfinite(a))
        ):
            return None
        rounded = np.rint(a)
        if (
            np.any(np.abs(a - rounded) > 1e-7)
            or np.any(rounded < 0)
            or np.any(rounded > caps)
        ):
            return None
        return rounded.astype(int).tolist()
    except (ValueError, TypeError, OverflowError):
        return None


def verified(lines, budget, packs):
    caps = [min(line.item["cap"], line.request, len(line.gain) - 1) for line in lines]
    xs = valid_vector(packs, caps)
    if xs is None:
        return None
    cost = sum(int(line.cost) * x for line, x in zip(lines, xs))
    value = math.fsum(float(line.gain[x]) for line, x in zip(lines, xs))
    if cost > budget or not math.isfinite(value):
        return None
    return xs, cost, value


def optimize(lines, budget, timeout=None, premium=0, limits=None, diagnostics=None):
    """Keep a feasible portfolio while attempting to prove optimality.

    Values are incremental cents, or 1000 times incremental units for max fill.
    Capture the objective on the actual reconstructed line counts.
    """
    start = time.perf_counter()
    settings = limits or Limits()
    if timeout is not None:
        settings = Limits(settings.mode, timeout)
    deadline = start + settings.seconds
    if not isinstance(budget, (int, np.integer)) or budget < 0:
        raise ValueError("Invalid budget")
    if premium is not None and (not math.isfinite(premium) or premium < 0):
        raise ValueError("Invalid weight")
    active = valued(lines, premium) if premium != 0 else lines
    for line in active:
        if (
            not isinstance(line.cost, (int, np.integer))
            or line.cost <= 0
            or line.item["pack"] <= 0
            or len(line.gain) != 1 + min(line.request, line.item["cap"])
            or not np.isfinite(line.gain).all()
            or not np.isfinite(line.lost).all()
            or np.any(np.diff(line.gain, n=2) > 1e-6)
        ):
            raise ValueError("Invalid or nonconcave pack schedule")
    choices = {}

    def consider(name, packs):
        candidate = verified(active, budget, packs)
        if candidate is not None:
            choices[name] = candidate
        return candidate

    consider("greedy", greedy(active, budget))
    consider("cover", rule(active, budget))
    consider("no order", [0] * len(active))
    if premium != 0:
        consider("profit greedy", greedy(lines, budget))
        consider("profit cover", rule(lines, budget))
    if "greedy" not in choices:
        raise ValueError("Greedy candidate failed validation")
    factor = 1000 if premium is None else 1
    info = dict(
        mode=settings.mode,
        limit_seconds=settings.seconds,
        objective="maximum fill"
        if premium is None
        else "service weighted"
        if premium
        else "contribution",
        premium=premium,
        objective_unit="extra units" if premium is None else "incremental cents",
        solver_gap=None,
        solver_status=None,
        incumbent="not returned",
        budget=int(budget),
    )

    def finish(method, termination, proof=None, reason=None):
        best = max(choices, key=lambda name: choices[name][2])
        if proof in choices:
            if choices[proof][2] >= choices[best][2]:
                best = proof
            else:
                proof = None
                reason = "certificate below a verified candidate"
        proven = proof is not None and proof == best
        xs, cost, value = choices[best]
        info.update(
            method=method,
            termination=termination,
            optimal=proven,
            elapsed_seconds=time.perf_counter() - start,
            objective_value=value / factor,
            candidate_values={k: v[2] / factor for k, v in choices.items()},
            spend=cost,
            utilization=cost / budget if budget else None,
            selected=best,
            fallback_method=None if proven else best,
            fallback_reason=None if proven else reason or termination,
            gap=0.0 if proven else info["solver_gap"] if best == "incumbent" else None,
        )
        if diagnostics is not None:
            diagnostics.update(info)
        logging.getLogger("uvicorn.error").info(
            json.dumps(dict(event="optimization", **info), allow_nan=False)
        )
        status = (
            "Optimal"
            if proven
            else f"Feasible fallback · {best} · {info['fallback_reason']}"
        )
        return xs, status

    offers = [
        (i, line.cost, float(v))
        for i, line in enumerate(active)
        for v in np.diff(line.gain)
        if v > 0 and line.cost <= budget
    ]
    if not offers or sum(int(a[1]) for a in offers) <= budget:
        consider("direct", np.bincount([a[0] for a in offers], minlength=len(lines)))
        return finish("direct", "complete", "direct")
    ids, costs, values = map(np.array, zip(*offers))
    if time.perf_counter() >= deadline:
        return finish("precheck", "deadline before DP")
    solution = exact_core(ids, costs, values, budget, len(lines), deadline)
    if solution is not None and consider("dynamic programming", solution):
        return finish("dynamic programming", "complete", "dynamic programming")
    remaining = deadline - time.perf_counter()
    if remaining <= 0:
        return finish("dynamic programming", "deadline before MILP")

    def native():
        # Queue time is part of the deadline, including concurrent web requests.
        left = deadline - time.perf_counter()
        if left <= 0:
            return None
        return milp(
            -values,
            integrality=1,
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(costs, -np.inf, budget),
            options={"time_limit": left * 0.97, "mip_rel_gap": 0.0},
        )

    try:
        task = _solver.submit(native)
        try:
            result = task.result(timeout=max(0, deadline - time.perf_counter()))
        except TimeoutError:
            task.cancel()
            return finish("MILP", "deadline while waiting")
    except Exception as error:
        return finish("MILP", "solver error", reason=type(error).__name__)
    if result is None:
        return finish("MILP", "deadline in queue")
    code = getattr(result, "status", None)
    info["solver_status"] = int(code) if isinstance(code, (int, np.integer)) else None
    gap = getattr(result, "mip_gap", None)
    if isinstance(gap, (float, int, np.number)) and math.isfinite(gap) and gap >= 0:
        info["solver_gap"] = float(gap)
    raw = getattr(result, "x", None)
    binary = valid_vector(raw, np.ones(len(offers)))
    if raw is not None:
        info["incumbent"] = "rejected"
    if binary is not None:
        counts = np.bincount(ids[np.asarray(binary) == 1], minlength=len(lines))
        if consider("incumbent", counts):
            info["incumbent"] = "validated"
    termination = {
        0: "complete",
        1: "time or iteration limit",
        2: "infeasible",
        3: "unbounded",
    }.get(code, "solver error")
    if (
        code == 0
        and "incumbent" in choices
        and (gap is None or info["solver_gap"] == 0)
    ):
        return finish("MILP", termination, "incumbent")
    return finish(
        "MILP",
        termination,
        reason=termination + " · " + info["incumbent"] + " incumbent"
        if code != 0
        else "invalid incumbent or unresolved gap",
    )


def summary(lines, packs, budget):
    spend = sum(line.cost * p for line, p in zip(lines, packs))
    lost = sum(line.lost[p].mean() for line, p in zip(lines, packs))
    total = sum(line.demand for line in lines)
    gain = sum(line.gain[p] for line, p in zip(lines, packs))
    assert 0 <= spend <= budget
    return dict(
        spend=spend,
        remaining=budget - spend,
        lost=round(float(lost), 2),
        fill=float(1 - lost / total) if total else None,
        objective=round(float(gain), 2),
        contribution=round(float(gain + sum(line.baseline for line in lines)), 2),
        units=sum(p * line.item["pack"] for line, p in zip(lines, packs)),
        lines=sum(p > 0 for p in packs),
    )


def greedy(lines, budget):
    # Descending density, with stable line/pack ties. Skip unaffordable offers.
    packs = [0] * len(lines)
    offers = sorted(
        (-float(gain) / line.cost, i, j)
        for i, line in enumerate(lines)
        for j, gain in enumerate(np.diff(line.gain))
        if gain > 1e-7
    )
    for _, i, _ in offers:
        if lines[i].cost <= budget:
            packs[i] += 1
            budget -= lines[i].cost
    return packs


def proportional(lines, budget):
    # Equal funded fraction of each capped request, then largest remainders.
    wanted = [len(line.gain) - 1 for line in lines]
    cost = sum(line.cost * n for line, n in zip(lines, wanted))
    if cost <= budget:
        return wanted
    packs = [int(n * budget // cost) for n in wanted]
    left = budget - sum(line.cost * n for line, n in zip(lines, packs))
    for i in sorted(range(len(lines)), key=lambda i: (-(wanted[i] * budget % cost), i)):
        if lines[i].cost <= left and packs[i] < wanted[i]:
            packs[i] += 1
            left -= lines[i].cost
    return packs


def valued(lines, premium):
    # premium in cents per additional fulfilled unit. Cash and reported profit never include it.
    reordered = []
    for line in lines:
        served = (line.lost[0] - line.lost).mean(1)
        values = served * 1000 if premium is None else line.gain + premium * served
        reordered.append(replace(line, gain=values))
    return reordered


METHODS = ("rule", "greedy", "proportional", "optimized")


def choose(lines, budget, method, premium=0, limits=None, diagnostics=None):
    if method == "optimized":
        return optimize(lines, budget, None, premium, limits, diagnostics)
    return {"rule": rule, "greedy": greedy, "proportional": proportional}[method](
        lines, budget
    ), method


def evaluate_choice(lines, packs, budget):
    stats = summary(lines, packs, budget)
    stats["risk"] = float(
        np.mean([np.mean(line.lost[n] > 1e-7) for line, n in zip(lines, packs)])
    )
    return stats


def frontier(lines, budget, target, limits=None):
    points = []
    for fee in [0, 50, 100, 200, 400, 800, 1600, 3200, 6400, None]:
        diagnostics = {}
        xs, status = optimize(lines, budget, None, fee, limits, diagnostics)
        points.append(
            dict(
                premium=fee,
                status=status,
                diagnostics=diagnostics,
                **evaluate_choice(lines, xs, budget),
            )
        )
    maximum = points[-1]
    if maximum["fill"] is None:
        feasibility = "Undefined"
    elif any((r["fill"] or 0) >= target - 1e-10 for r in points):
        feasibility = "Feasible"
    elif maximum["status"] == "Optimal":
        feasibility = "Infeasible"
    else:
        feasibility = "Unproven"
    return dict(points=points, feasibility=feasibility, target=target)


def plan(
    items, stock, receipts, paths, budget, delay=0, service=0.9, holding=2, premium=0
):
    lines = options(items, stock, receipts, paths, delay, service, holding)
    diagnostics = {}
    packs, status = choose(lines, budget, "optimized", premium, diagnostics=diagnostics)
    simple = rule(lines, budget)
    weights = valued(lines, premium) if premium else lines
    rows = []
    for index, (line, p, r) in enumerate(zip(lines, packs, simple)):
        next_gain = (
            float(line.gain[p + 1] - line.gain[p]) if p + 1 < len(line.gain) else None
        )
        if not line.request:
            reason = "Covered"
        elif p == line.request:
            reason = "Full"
        elif p == line.item["cap"]:
            reason = "Supply cap"
        elif next_gain is not None and np.diff(weights[index].gain)[p] <= 1e-7:
            reason = "Low return"
        else:
            reason = "Partial" if p else "Deferred"
        rows.append(
            {
                **line.item,
                "lead": line.lead,
                "target": line.target,
                "need": line.need,
                "request": line.request,
                "stock": line.stock,
                "inbound": line.inbound.tolist(),
                "in_transit": int(line.inbound.sum()),
                "expected": round(line.demand, 2),
                "early": round(line.early, 2),
                "risk": float((line.lost[p] > 1e-7).mean()),
                "lost": round(float(line.lost[p].mean()), 2),
                "gain": round(float(line.gain[p]), 2),
                "next_gain": next_gain,
                "packs": p,
                "rule": r,
                "spend": p * line.cost,
                "units": p * line.item["pack"],
                "reason": reason,
            }
        )
    return dict(
        status=status,
        diagnostics=diagnostics,
        rows=rows,
        summary=evaluate_choice(lines, packs, budget),
        rule=evaluate_choice(lines, simple, budget),
        greedy=evaluate_choice(lines, greedy(lines, budget), budget),
        proportional=evaluate_choice(lines, proportional(lines, budget), budget),
    )
