"""Deterministic failure injection. No sleeps or special cases in the optimizer."""

import json
from types import SimpleNamespace
import numpy as np
import pytest
from hypothesis import given, settings, strategies as st
from meridian import policy as p, experiment as e, api
from meridian.replay import frozen


def options():
    # Density takes the six-cent pack. Two fives earn 19 instead of 12.
    items = [
        dict(cost=c, price=c + v, pack=1, cap=1, lead=0, supplier="A")
        for c, v in [(6, 12), (5, 10), (5, 9), (5, 8)]
    ]
    demand = np.ones((2, 7, len(items)))
    return p.options(
        items, [0] * len(items), np.zeros((len(items), 7)), demand, holding=0
    )


def force(monkeypatch, x, status=1, gap=0.2):
    monkeypatch.setattr(p, "exact_core", lambda *a: None)
    monkeypatch.setattr(
        p, "milp", lambda *a, **kw: SimpleNamespace(x=x, status=status, mip_gap=gap)
    )
    diagnostics = {}
    packs, label = p.optimize(
        options(), 10, limits=p.Limits("research"), diagnostics=diagnostics
    )
    assert diagnostics["spend"] <= 10 and diagnostics["objective_value"] >= 12
    assert p.verified(options(), 10, packs)
    return packs, label, diagnostics


@pytest.mark.parametrize(
    "incumbent",
    [
        None,
        [],
        [0, 1, 0],
        [0, 0, 0, 0, 0],
        [1, 1, 0, 0],
        [0, 0.5, 0.5, 0],
        [0, np.nan, 1, 0],
        [0, 1, np.inf, 0],
        [-1, 0, 0, 0],
        [0, 2, 0, 0],
        ["1", "0", "0", "0"],
    ],
)
def test_reject_incumbent(monkeypatch, incumbent):
    packs, status, d = force(monkeypatch, incumbent)
    assert "fallback" in status and not d["optimal"]
    assert d["incumbent"] == ("not returned" if incumbent is None else "rejected")
    assert packs == p.greedy(options(), 10) and d["fallback_method"] == "greedy"
    assert d["solver_gap"] == 0.2 and d["gap"] is None


def test_suboptimal_but_useful(monkeypatch):
    packs, status, d = force(monkeypatch, [0, 1, 0, 1])
    assert packs == [0, 1, 0, 1] and "fallback" in status
    assert (
        d["objective_value"] == 18
        and d["gap"] == 0.2
        and d["fallback_method"] == "incumbent"
    )
    assert p.verified(options(), 10, [0, 1, 1, 0])[2] == 19


@pytest.mark.parametrize(
    "status,gap,x",
    [
        (0, 0.05, [0, 1, 0, 1]),
        (0, 0, [0, 1, 0, 0]),
        (1, 0, [0, 1, 1, 0]),
        (0, 0, None),
        (3, None, None),
    ],
)
def test_unproven_not_certified(monkeypatch, status, gap, x):
    _, label, d = force(monkeypatch, x, status, gap)
    assert not d["optimal"] and label != "Optimal"


def test_verified_optimum(monkeypatch):
    packs, label, d = force(monkeypatch, [0, 1, 1, 0], 0, 0)
    assert (
        label == "Optimal"
        and d["gap"] == 0
        and d["fallback_method"] is None
        and packs == [0, 1, 1, 0]
    )


def test_before_milp(monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail("MILP called after deadline")

    ticks = iter([0.0, 0.5, 2.0, 2.0])
    monkeypatch.setattr(p, "time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    monkeypatch.setattr(p, "exact_core", lambda *a: None)
    monkeypatch.setattr(p, "milp", forbidden)
    d = {}
    packs, status = p.optimize(options(), 10, timeout=1, diagnostics=d)
    assert packs == p.greedy(options(), 10)
    assert "deadline before MILP" in status and not d["optimal"]


def test_queue_deadline(monkeypatch):
    cancelled = []

    def expired(**kw):
        raise TimeoutError

    task = SimpleNamespace(result=expired, cancel=lambda: cancelled.append(True))
    monkeypatch.setattr(p, "exact_core", lambda *a: None)
    monkeypatch.setattr(p, "_solver", SimpleNamespace(submit=lambda f: task))
    x, label = p.optimize(options(), 10)
    assert (
        cancelled and "deadline while waiting" in label and x == p.greedy(options(), 10)
    )


def test_native_failure(monkeypatch):
    def broken(*a, **kw):
        raise RuntimeError

    monkeypatch.setattr(p, "exact_core", lambda *a: None)
    monkeypatch.setattr(p, "milp", broken)
    x, label = p.optimize(options(), 10)
    assert x == p.greedy(options(), 10) and "fallback" in label


def test_cover_can_be_stronger():
    opts = options()
    # Lower cover first for the two five-cent packs.
    opts[0] = p.replace(opts[0], stock=2)
    diag = {}
    xs, _ = p.optimize(opts, 10, 0, diagnostics=diag)
    assert xs == [0, 1, 1, 0] and diag["fallback_method"] == "cover"


@pytest.mark.parametrize("premium", [100, None])
def test_active_objective(premium):
    opts = options()
    diag = {}
    x, label = p.optimize(opts, 10, 0, premium, diagnostics=diag)
    assert x == [0, 1, 1, 0] and x != p.greedy(opts, 10)
    assert "fallback" in label and diag["objective_value"] == (
        2 if premium is None else 219
    )
    assert diag["objective"] == (
        "maximum fill" if premium is None else "service weighted"
    )


def test_supply_and_money():
    opts = options()
    assert p.verified(opts, 100, [2, 0, 0, 0]) is None
    assert p.verified(opts, 4, [0, 1, 0, 0]) is None
    opts[0].item["cap"] = 0
    assert p.verified(opts, 100, [1, 0, 0, 0]) is None
    with pytest.raises(ValueError):
        p.optimize(opts, 10)


def test_zero_and_nonfinite(monkeypatch):
    diag = {}
    x, _ = p.optimize(options(), 0, diagnostics=diag)
    assert x == [0] * 4 and diag["utilization"] is None
    monkeypatch.setenv("MERIDIAN_INTERACTIVE_SECONDS", "0")
    assert "fallback" in p.optimize(options(), 10)[1]
    assert p.Limits("research").seconds == 30
    for bad in [-1, float("inf"), float("nan"), 11]:
        with pytest.raises(ValueError):
            p.Limits("interactive", bad)
    opts = options()
    opts[0].gain[1] = np.nan
    with pytest.raises(ValueError):
        p.optimize(opts, 10)


@given(
    st.integers(0, 400), st.sampled_from([0, 100, 6400, None]), st.integers(1, 99999)
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_floor(budget, premium, seed):
    rng = np.random.default_rng(seed)
    items = [
        dict(
            cost=int(c),
            price=int(c + v),
            pack=int(q),
            cap=int(cap),
            lead=1,
            supplier="A",
        )
        for c, v, q, cap in rng.integers(1, 10, (10, 4))
    ]
    lines = p.options(
        items, rng.integers(0, 30, 10), np.zeros((10, 8)), rng.poisson(3, (8, 8, 10))
    )
    diag = {}
    x, _ = p.optimize(lines, budget, 0, premium, diagnostics=diag)
    active = p.valued(lines, premium)
    assert p.verified(lines, budget, x) and diag["spend"] <= budget
    assert all(
        0 <= n <= min(line.request, line.item["cap"]) for line, n in zip(lines, x)
    )
    assert (
        p.verified(active, budget, x)[2]
        >= p.verified(active, budget, p.greedy(active, budget))[2]
    )


@pytest.mark.parametrize(
    "seed,week,day", [(93202, 1, "2025-08-11"), (93206, 0, "2025-08-04")]
)
def test_audited_dates(seed, week, day):
    row = next(
        r for r in e.design(json.loads(e.DEFAULT.read_text())) if r["seed"] == seed
    )
    schedule = [p.Limits("research")] * 4
    schedule[week] = p.Limits("research", 0)
    t = e.trial(row, frozen(api.retail()), tuple(schedule))
    w = t["optimized"]["weeks"][week]
    d = w["diagnostics"]
    assert w["date"] == day and "fallback" in w["status"] and not d["optimal"]
    assert d["objective_value"] >= d["candidate_values"]["greedy"]
    assert (
        d["spend"] == w["spend"] <= row["budget"]
        and d["fallback_reason"] == "deadline before DP"
    )
    assert t["demand"] == t["optimized"]["sold"] + t["optimized"]["lost"]


def test_expired_in_native_queue(monkeypatch):
    ticks = iter([0.0, 0.2, 0.3, 0.4, 1.1, 1.2])
    monkeypatch.setattr(p, "time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    monkeypatch.setattr(p, "exact_core", lambda *a: None)
    monkeypatch.setattr(p, "milp", lambda *a, **kw: pytest.fail("Expired work started"))
    monkeypatch.setattr(
        p,
        "_solver",
        SimpleNamespace(submit=lambda f: SimpleNamespace(result=lambda **kw: f())),
    )
    packs, label = p.optimize(options(), 10, timeout=1)
    assert "deadline in queue" in label and packs == p.greedy(options(), 10)


def test_expired_dp(monkeypatch):
    ticks = iter([0.0, 0.2, 1.1, 1.2, 1.3])
    monkeypatch.setattr(p, "time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    packs, label = p.optimize(options(), 10, timeout=1)
    assert "deadline before MILP" in label and packs == p.greedy(options(), 10)


def test_invalid_limits_and_candidate_fail_closed(monkeypatch):
    with pytest.raises(ValueError, match="Unknown"):
        p.Limits("unbounded")
    for seconds in [-1, float("nan"), 11, float("inf")]:
        with pytest.raises(ValueError):
            p.Limits("interactive", seconds)
    with pytest.raises(ValueError, match="Invalid budget"):
        p.optimize(options(), -1)
    with pytest.raises(ValueError, match="Invalid weight"):
        p.optimize(options(), 10, premium=float("nan"))
    assert p.valid_vector([[1], [1, 2]], [1, 1]) is None
    monkeypatch.setattr(p, "greedy", lambda *a: [999] * 4)
    with pytest.raises(ValueError, match="Greedy candidate failed"):
        p.optimize(options(), 10)


def test_no_demand_no_fill():
    items = [dict(cost=1, price=2, pack=1, cap=4, lead=0, supplier="A")]
    lines = p.options(items, [0], np.zeros((1, 7)), np.zeros((2, 7, 1)))
    result = p.frontier(lines, 10, 0.95)
    assert result["feasibility"] == "Undefined"
    assert all(x["fill"] is None for x in result["points"])
