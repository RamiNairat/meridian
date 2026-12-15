"""Paired trials. The experimental unit is one independently generated history and path."""

import math
import uuid
import itertools
import json
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.stats import t as student

from .api import Scenario, retail
from .data import ROOT, Retail, atomic, digest
from .policy import METHODS, Limits
from .replay import frozen, simulate

FACTORS = ["budget", "delay", "volatility", "holding", "service", "stock_ratio"]
METRICS = ["contribution", "fill", "lost", "spend", "ending", "pipeline", "seconds"]
DEFAULT = ROOT / "experiment.json"
OUT = ROOT / "results/v21"


def measured(x):
    return isinstance(x, (int, float, np.number)) and math.isfinite(x)


def paired(values, base=None):
    x = np.asarray([v for v in values if measured(v)], float)
    if not len(x):
        return dict(
            n=0,
            wins=0,
            ties=0,
            losses=0,
            **dict.fromkeys(
                [
                    "mean",
                    "median",
                    "lower",
                    "upper",
                    "win_rate",
                    "loss_rate",
                    "tie_rate",
                    "relative",
                    "sd",
                    "standardized",
                ]
            ),
        )
    mean = float(x.mean())
    sd = float(x.std(ddof=1)) if len(x) > 1 else None
    half = (
        float(student.ppf(0.975, len(x) - 1) * sd / np.sqrt(len(x)))
        if sd is not None
        else None
    )
    return dict(
        n=len(x),
        mean=mean,
        median=float(np.median(x)),
        sd=sd,
        standardized=mean / sd if sd else None,
        relative=mean / abs(base) if measured(base) and base else None,
        lower=mean - half if half is not None else None,
        upper=mean + half if half is not None else None,
        wins=int(sum(x > 0)),
        ties=int(sum(x == 0)),
        losses=int(sum(x < 0)),
        win_rate=float(np.mean(x > 0)),
        loss_rate=float(np.mean(x < 0)),
        tie_rate=float(np.mean(x == 0)),
    )


def aggregate(trials):
    if len(set(t["seed"] for t in trials)) != len(trials):
        raise ValueError("Independent seeds required")
    results = {}
    for method in METHODS:
        means, delta = {}, {}
        for k in METRICS:
            pairs = [
                (t.get("optimized", {}).get(k), t.get(method, {}).get(k))
                for t in trials
            ]
            pairs = [(a, b) for a, b in pairs if measured(a) and measured(b)]
            means[k] = float(np.mean([b for a, b in pairs])) if pairs else None
            delta[k] = paired([a - b for a, b in pairs], means[k])
        results[method] = dict(means=means, delta=delta)
    return results


def complete(t):
    return all(
        len(t.get(m, {}).get("weeks", [])) == 4 and measured(t[m].get("contribution"))
        for m in METHODS
    )


def summarize(trials, expected):
    finished = [t for t in trials if complete(t)]
    weeks = [w for t in trials for w in t.get("optimized", {}).get("weeks", [])]
    good = sum(
        w.get("status") == "Optimal" and w.get("diagnostics", {}).get("optimal") is True
        for w in weeks
    )
    fallbacks = sum(
        bool(w.get("diagnostics", {}).get("fallback_method")) for w in weeks
    )
    total = len(weeks)
    return dict(
        n=len(finished),
        expected=expected,
        decisions=total,
        optimal=good,
        fallbacks=fallbacks,
        all_optimal=bool(
            expected
            and len(trials) == len(finished) == expected
            and fallbacks == 0
            and good == total == expected * 4
        ),
        success_rate=good / total if total else None,
        fallback_rate=fallbacks / total if total else None,
        status=dict(Counter(w.get("status", "unknown") for w in weeks)),
        results=aggregate(finished),
    )


def design(config):
    combinations = (
        list(itertools.product(*(config[k] for k in FACTORS))) * config["repetitions"]
    )
    if not combinations:
        raise ValueError("Choose nonempty factor levels")
    for i, levels in enumerate(combinations):
        yield dict(seed=config["seed_start"] + i, **dict(zip(FACTORS, levels)))


def trial(row, training, limits=None):
    seed = row["seed"]
    if not 0 < row["stock_ratio"] <= 2 or not 0 <= row["volatility"] <= 2:
        raise ValueError("Outside stress range")
    s = Scenario(**{k: row[k] for k in ("budget", "delay", "holding", "service")})
    with TemporaryDirectory() as tmp:
        d = Retail(home=Path(tmp), seed=seed)
        hidden = np.load(d.path / "replay_only.npy")[-28:]
        rng = np.random.default_rng([seed, 901])
        sigma = row["volatility"]
        multiplier = rng.lognormal(-(sigma**2) / 2, sigma, hidden.shape)
        demand = np.floor(hidden * multiplier + rng.random(hidden.shape)).astype(int)
        result = dict(
            **row,
            demand=int(demand.sum()),
            hash=d.meta["hash"],
            demand_hash=digest(demand.astype("<i8").tobytes()),
        )
        # Randomize execution order to spread cold-start effects across policies.
        for method in rng.permutation(METHODS).tolist():
            then = time.perf_counter()
            stats = simulate(
                d,
                len(d.y) - 28,
                s,
                method,
                demand,
                training,
                row["stock_ratio"],
                limits,
            )
            stats["seconds"] = time.perf_counter() - then
            if stats["sold"] + stats["lost"] != demand.sum():
                raise ValueError("Flow mismatch")
            result[method] = stats
        return result


def same_summary(stored, expected):
    """Allow roundoff across numerical libraries, keeping statuses and counts exact."""
    if isinstance(expected, dict):
        return (
            isinstance(stored, dict)
            and stored.keys() == expected.keys()
            and all(same_summary(stored[k], value) for k, value in expected.items())
        )
    if isinstance(expected, float):
        return measured(stored) and math.isclose(
            stored, expected, rel_tol=1e-12, abs_tol=1e-12
        )
    return type(stored) is type(expected) and stored == expected


def publish(output, report):
    # All attempts are immutable. Only complete, certified research can replace the reference.
    snapshot = output / "runs" / (report["mode"] + "-" + report["id"] + ".json")
    if snapshot.exists():
        raise FileExistsError(snapshot)
    atomic(snapshot, report)
    # Never trust a cached status bit when admitting an artifact.
    settings = json.loads(DEFAULT.read_text())
    expected = list(design(settings))
    trials = report["trials"]
    if (
        report["mode"] != "research"
        or report.get("errors")
        or report["config"] != settings
    ):
        return snapshot
    if report["design_hash"] != digest(DEFAULT.read_bytes()) or len(trials) != len(
        expected
    ):
        return snapshot
    if any(
        any(t.get(k) != v for k, v in row.items()) for row, t in zip(expected, trials)
    ):
        return snapshot
    check = summarize(trials, len(expected))
    if (
        check["all_optimal"]
        and all(same_summary(report.get(k), v) for k, v in check.items())
        and all(measured(t[m].get(k)) for t in trials for m in METHODS for k in METRICS)
    ):
        atomic(output / "experiment.json", report)
    return snapshot


def run(config=DEFAULT, output=OUT, mode="research", seconds=None):
    start = time.perf_counter()
    settings = json.loads(config.read_text())
    limits = Limits("interactive" if mode == "stress" else mode, seconds)
    schedule = (
        (Limits("interactive", 0),) * 2 + (limits,) * 2
        if mode == "stress"
        else (limits,) * 4
    )
    d = retail()
    training = frozen(d)
    rows = list(design(settings))
    trials = []
    errors = []
    for row in rows:
        try:
            trials.append(trial(row, training, schedule))
        except Exception as exc:
            errors.append(dict(seed=row["seed"], error=type(exc).__name__))
            print(row["seed"], type(exc).__name__, flush=True)
        if len(trials) % 8 == 0:
            print(mode, len(trials), "paired trials", flush=True)
    report = dict(
        id=uuid.uuid4().hex,
        mode=mode,
        limits=[s.seconds for s in schedule],
        config=settings,
        design_hash=digest(config.read_bytes()),
        model=training[0],
        source=d.meta["hash"],
        solver_hash=digest(Path(__file__).with_name("policy.py").read_bytes()),
        cutoff=str(d.dates[-57].date()),
        period=[str(d.dates[-28].date()), str(d.dates[-1].date())],
        **summarize(trials, len(rows)),
        trials=trials,
        errors=errors,
        seconds=time.perf_counter() - start,
    )
    path = publish(output, report)
    print(
        path.name,
        report["optimal"],
        report["fallbacks"],
        report["results"]["greedy"]["delta"]["contribution"],
        flush=True,
    )
    return report


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--config", type=Path, default=DEFAULT)
    cli.add_argument("--out", type=Path, default=OUT)
    cli.add_argument(
        "--mode",
        choices=["interactive", "research", "stress", "all"],
        default="research",
    )
    cli.add_argument("--seconds", type=float)
    args = cli.parse_args()
    modes = ["research", "interactive", "stress"] if args.mode == "all" else [args.mode]
    failed = False
    for mode in modes:
        r = run(args.config, args.out, mode, args.seconds)
        failed |= bool(r["errors"] or (mode == "research" and not r["all_optimal"]))
    raise SystemExit(int(failed))
