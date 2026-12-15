"""Validate and compare three independent executions of the matched design."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from .data import ROOT, atomic
from .experiment import OUT, METHODS, design, same_summary
from .findings import analyze, display, experiment_section


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def strip(x):
    if isinstance(x, list):
        return [strip(y) for y in x]
    if isinstance(x, dict):
        return {
            k: strip(y) for k, y in x.items() if k not in {"seconds", "diagnostics"}
        }
    return x


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check(report, reference):
    """Independently recompute cash, unit conservation and recorded objective floor."""
    mode = report["mode"]
    expected = list(design(reference["config"]))
    summary = analyze(report)
    require(
        not report["errors"] and len(report["trials"]) == len(expected) == summary["n"],
        "Partial run",
    )
    require(
        all(same_summary(report[k], v) for k, v in summary.items()), "Stale aggregation"
    )
    require(
        report["source"] == reference["source"]
        and report["period"] == reference["period"],
        "Study mismatch",
    )
    decisions = []
    matching = 0
    for t, old, design_row in zip(
        report["trials"], reference["trials"], expected, strict=True
    ):
        require(
            all(t[k] == old[k] == v for k, v in design_row.items()), "Factor mismatch"
        )
        require(
            t["demand_hash"] == old["demand_hash"] and t["hash"] == old["hash"],
            "Different input paths",
        )
        matching += strip(t) == strip(old)
        for method in METHODS:
            v = t[method]
            require(v["spend"] == sum(w["spend"] for w in v["weeks"]), "Spend")
            require(
                all(0 <= w["spend"] <= t["budget"] for w in v["weeks"]),
                "Weekly constraint",
            )
            require(v["sold"] + v["lost"] == t["demand"], "Demand conservation")
            require(
                v["starting"] + sum(w["units"] for w in v["weeks"])
                == v["sold"] + v["ending"] + v["pipeline"],
                "Inventory conservation",
            )
            require(
                v["contribution"]
                == v["earned"] - t["holding"] * v["held"] - v["reserve"],
                "Contribution",
            )
        for i, w in enumerate(t["optimized"]["weeks"]):
            d = w["diagnostics"]
            require(
                d["optimal"]
                == (w["status"] == "Optimal")
                == (d["fallback_method"] is None),
                "Certificate label",
            )
            require(
                w["spend"] == d["spend"] and d["budget"] == t["budget"], "Solver spend"
            )
            require(d["limit_seconds"] == report["limits"][i], "Mode mismatch")
            require(
                d["objective_value"] == max(d["candidate_values"].values()),
                "Objective degraded",
            )
            require(
                d["objective_value"] >= d["candidate_values"]["greedy"], "Below greedy"
            )
            decisions.append(
                dict(
                    experiment=mode,
                    seed=t["seed"],
                    date=w["date"],
                    status=w["status"],
                    **{k: v for k, v in d.items() if k != "candidate_values"},
                    greedy=d["candidate_values"]["greedy"],
                    cover=d["candidate_values"]["cover"],
                )
            )
    deltas = [
        t["optimized"]["contribution"] - t["greedy"]["contribution"]
        for t in report["trials"]
    ]
    require(
        mean(deltas) == summary["results"]["greedy"]["delta"]["contribution"]["mean"],
        "Pairing",
    )
    return decisions, dict(
        matching_v2=matching,
        methods=dict(Counter(d["method"] for d in decisions)),
        fallback_methods=dict(
            Counter(d["fallback_method"] for d in decisions if not d["optimal"])
        ),
        termination=dict(Counter(d["termination"] for d in decisions)),
        min_advantage_cents=min(d["objective_value"] - d["greedy"] for d in decisions),
        max_solve_s=max(d["elapsed_seconds"] for d in decisions),
        **summary,
    )


def compare(reports):
    archived = read(ROOT / "results/v2/experiment.json")
    rows = []
    summaries = {}
    for mode, report in reports.items():
        require(report["mode"] == mode, "Check mode")
        require(
            report["solver_hash"] == reports["research"]["solver_hash"],
            "Different solver",
        )
        decisions, summary = check(report, archived)
        summaries[mode] = summary
        rows.extend(decisions)
    require(summaries["research"]["all_optimal"], "Cannot certify research run")
    require(summaries["stress"]["fallbacks"] > 0, "Stress did not exercise fallback")
    for name in ("interactive", "stress"):
        atomic(OUT / (name + ".json"), reports[name])
    atomic(OUT / "comparison.json", summaries)
    with (OUT / "decisions.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # An actual losing path illustrates the direction of the report, never an estimate.
    negative = next(
        (
            t
            for t in reports["research"]["trials"]
            if t["optimized"]["contribution"] < t["greedy"]["contribution"]
        ),
        None,
    )
    if negative:
        example = dict(mode="selected loss", expected=1, trials=[negative])
        atomic(OUT / "loss-example.json", example)
        (OUT / "loss-example.md").write_text(
            f"# Direction check · seed {negative['seed']}\n\nOne deliberately selected loss from the research run. This verifies reporting only. It is excluded from aggregate estimates as a separate experiment.\n\n"
            + experiment_section(example),
            encoding="utf8",
        )
    return summaries


def markdown(reports, summaries):
    lines = [
        "# Optimization reliability · Meridian V2.1",
        "",
        "All monetary outcomes are synthetic CAD over four weeks. Each mode uses the same inputs as V2. All three mode reports are compared to the archived V2 trials, removing only timings and the new diagnostic fields. The weekly ledger contains every attempted optimized review, including unproven outcomes.",
        "",
        "[Weekly decisions](results/v21/decisions.csv) · [Measured summary](results/v21/comparison.json) · [Forecast audit](results/v21/forecasts.json) · [Methods](docs/METHODS.md)",
        "",
        "## Paired outcomes against greedy",
        "",
        "|Mode|Paths|Certified|Fallbacks|Mean CAD|Median CAD|Relative|95% interval CAD|W / T / L|Fill Δ pp|Time Δ ms|V2 trials identical|",
        "|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|",
    ]
    for name, s in summaries.items():
        delta = s["results"]["greedy"]["delta"]
        d = delta["contribution"]
        lines.append(
            "|"
            + "|".join(
                map(
                    str,
                    [
                        name,
                        s["n"],
                        str(s["optimal"]) + "/" + str(s["decisions"]),
                        s["fallbacks"],
                        display(d["mean"], ".3f", 0.01),
                        display(d["median"], ".3f", 0.01),
                        display(d["relative"], ".4%"),
                        display(d["lower"], ".2f", 0.01)
                        + " to "
                        + display(d["upper"], ".2f", 0.01),
                        f"{d['wins']} / {d['ties']} / {d['losses']}",
                        display(delta["fill"]["mean"], ".4f", 100),
                        display(delta["seconds"]["mean"], ".2f", 1000),
                        s["matching_v2"],
                    ],
                )
            )
            + "|"
        )
    lines += [
        "",
        "A positive contribution delta favours the optimizer. A positive time delta means it took longer. The mean is across equally weighted trials. Even-sized samples can yield a half-cent median. The app rounds money to cents. Relative scale uses the absolute mean of the comparator. Wins, ties and losses refer to realized contribution. The approximate paired t interval describes this scenario mix. Each factor combination has a single seed. Timing includes each policy’s forecasts and four decisions, excludes generation and is sensitive to host load. See [all measures](BENCHMARKS.md).",
        "",
        "## Review status and feasibility",
        "",
        "The objective comparison is local to the optimizer’s current inventory, information and remaining options. Greedy in the separate replay can face a different inventory state. A guaranteed objective floor for a weekly solve cannot guarantee realized four-week superiority.",
        "",
    ]

    def counts(values):
        return (
            ", ".join(f"{name} ({count})" for name, count in values.items()) or "none"
        )

    for k, s in summaries.items():
        report = reports[k]
        lines.append(
            f"- **{k.capitalize()}** · Weekly search limits {report['limits']} s. Success {display(s['success_rate'], '.2%')}, fallback rate {display(s['fallback_rate'], '.2%')}. Methods {counts(s['methods'])}. Terminations {counts(s['termination'])}. Fallback selection {counts(s['fallback_methods'])}. Minimum selected minus greedy objective {s['min_advantage_cents']:.5f} cents. Longest solve {s['max_solve_s']:.3f} s."
        )
    lines += [
        "",
        "## Audited review dates",
        "",
        "The V2 Linux values below come from the independent audit supplied with the request. They are reference observations, not local measurements. The two dates are used only for regression checks. Isolated cases force only the indicated week to zero seconds and give all other weeks the research limit. Stress forces a zero search budget at the first two reviews of every seed. The other two reviews retain the interactive limit. Four-week values can change when other weeks also hit limits.",
        "",
        "|Seed|Review|Mode|Status on review|Four-week CAD|Greedy CAD|",
        "|---|---|---|---|---:|---:|",
    ]
    for seed, day, old in [
        (93202, "2025-08-11", 50131.32),
        (93206, "2025-08-04", 47303.69),
    ]:
        lines.append(f"|{seed}|{day}|V2 Linux audit|Cover fallback|{old:.2f}|—|")
        cases = dict(reports)
        single = OUT / "forced-dates.json"
        if single.exists():
            cases["[Isolated forced deadline](results/v21/forced-dates.json)"] = read(
                single
            )
        for k, report in cases.items():
            trial = next(t for t in report["trials"] if t["seed"] == seed)
            w = next(v for v in trial["optimized"]["weeks"] if v["date"] == day)
            lines.append(
                f"|{seed}|{day}|{k}|{w['status']}|{trial['optimized']['contribution'] / 100:.2f}|{trial['greedy']['contribution'] / 100:.2f}|"
            )
    lines += [
        "",
        "The supplied Linux audit reported 254 of 256 certified reviews and CAD −94.67 mean relative to greedy under V2. The archived all-optimal Windows reference is [preserved](results/v2/experiment.json). No replication of the auditor’s Linux environment is claimed.",
        "",
        "## Decision rule",
        "",
        "Each solve validates a zero order, greedy and coverage candidates before exact search. Service and maximum-fill modes also compare the monetary heuristics on the active objective. Dynamic programming or a successful MILP provides a certificate. Incumbent vectors must be finite, binary within 1e−7 and feasible after pack reconstruction. Budget, line caps, replenishment requests and supply limits are rechecked. The solver recomputes value on the returned line quantities. An unresolved solver gap, missing certificate or inferior candidate cannot be labelled optimal.",
        "",
        "The deadline covers queue wait and search. Feasibility construction and cleanup take time even at zero seconds. An executing native call may finish after the web request stops waiting. The durable worker serializes MILP calls. The interactive limit is per solve, so the frontier can require ten solves. A failed or partial research attempt stays in its run file. Only complete certified research on the configured design is eligible for the reference.",
        "",
        "## Practical significance",
        "",
        "The relative effect and median belong beside the interval. The 0.1% descriptive screen is an explicit illustration, with no evidence that it represents a buyer’s economic hurdle. Assess latency, engineering cost, error risk and service trade-offs before adopting a solver. No projected savings are inferred. The three modes reuse the same paths and cannot be pooled as independent evidence.",
    ]
    if summaries["research"]["results"]["greedy"]["delta"]["contribution"]["losses"]:
        lines.extend(
            [
                "",
                "[Example generated from one losing trial](results/v21/loss-example.md) demonstrates the negative direction and an unavailable interval. This deliberately selected observation is a rendering check only.",
            ]
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for name in ["interactive", "stress"]:
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    inputs = dict(
        research=read(OUT / "experiment.json"),
        interactive=read(args.interactive),
        stress=read(args.stress),
    )
    summary = compare(inputs)
    (ROOT / "RELIABILITY.md").write_text(markdown(inputs, summary), encoding="utf8")
