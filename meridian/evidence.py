"""Render measured values without refitting models or touching the V1 archive."""

import json
from .research import OUT
from .data import ROOT
from .findings import experiment_section, display
from .experiment import OUT as CURRENT, aggregate


def load(name):
    return json.loads((OUT / f"{name}.json").read_text(encoding="utf8"))


def fmt(value, style=".2f"):
    return display(value, style)


def report():
    lines = [
        "# Meridian V2.1 · Measured results",
        "",
        "All currency here is simulated CAD. UK metrics use recorded unit sales. Evidence comes from [V2.1](results/v21) and the [archived baseline](results/v2). See [methods](docs/METHODS.md) for cutoffs and definitions.",
        "",
    ]

    def table(headers, rows):
        lines.append("|" + "|".join(headers.split("/")) + "|")
        lines.append("|---|" + "---:|" * headers.count("/"))
        for row in rows:
            lines.append("|" + "|".join(map(str, row)) + "|")
        lines.append("")

    audit = json.loads((CURRENT / "reconciliation.json").read_text(encoding="utf8"))
    lines.extend(
        [
            "## Holding cost regression",
            "",
            f"Moving from 2¢ to 4¢ changes contribution by CAD {audit['correct_CAD']:.5f}. The old comparison returned {audit['old_CAD']:.5f}. Each row below independently rolls stock forward on 96 paths. A delay changes the protection dates.",
            "",
        ]
    )
    table(
        "Budget/Delay/Holding/Total/No order/Increment/Fill",
        [
            (
                x["params"]["budget"] / 100,
                x["params"]["delay"],
                x["params"]["holding"],
                fmt(x["walk"]["contribution"] / 100),
                fmt(x["baseline"]["contribution"] / 100),
                fmt(x["summary"]["objective"] / 100),
                fmt(x["walk"]["fill"], ".2%"),
            )
            for x in audit["plans"]
        ],
    )
    lines.extend(
        [
            "## Forecast study",
            "",
            "V1 used weekday naïve, 28-day mean and pooled boosting. Model selection uses earlier dates. The audited final UK period is exploratory. Nominal interval coverage is 80%.",
            "",
            "The two WAPE columns show consecutive 28-day outer windows. Other quality columns refer to the second. Fit and inference are mean milliseconds per full panel across all five origins. A dash means undefined or a selector reused predictions.",
            "",
        ]
    )
    for key, title in [
        ("uci", "UCI Online Retail · observed"),
        ("demo", "GTA · original simulation"),
        ("fresh", "GTA · alternative seed"),
    ]:
        d = load(key)
        first, last = d["folds"][-2:]
        lines.extend(
            [
                "### " + title,
                "",
                f"{d['series']} series. Outer starts {first['start']} and {last['start']}. Selected {first['winner']} then {last['winner']}. Evaluation took {display(d.get('seconds'))} s.",
                "",
            ]
        )
        rows = []
        for m, s in last["metrics"].items():
            times = d["timing"].get(m, {})
            rows.append(
                [
                    m,
                    fmt(first["metrics"].get(m, {}).get("wape"), ".2%"),
                    fmt(s.get("wape"), ".2%"),
                    fmt(s.get("mae")),
                    fmt(s.get("rmse")),
                    fmt(s.get("mase")),
                    display(s.get("mase_series"), ".0f"),
                    fmt(s.get("bias"), ".2%"),
                    fmt(s.get("coverage"), ".2%"),
                    fmt(s.get("width")),
                    fmt(times.get("train_ms"), ".3f"),
                    fmt(times.get("predict_ms"), ".3f"),
                ]
            )
        table(
            "Method/WAPE 1/WAPE 2/MAE/RMSE/MASE/Scaled N/Bias/Hit/Width/Fit ms/Infer ms",
            rows,
        )
        table(
            "Group/Series/Global WAPE/Segment WAPE/SKU WAPE/Global bias/Global hit",
            [
                [
                    g,
                    display(s.get("Global", {}).get("series"), ".0f"),
                    *[fmt(s.get(m, {}).get("wape"), ".2%") for m in d["routes"]],
                    fmt(s.get("Global", {}).get("bias"), ".2%"),
                    fmt(s.get("Global", {}).get("coverage"), ".2%"),
                ]
                for g, s in last["segments"].items()
            ],
        )
        if "censoring" in d:
            c = d["censoring"]
            lines.extend(
                [
                    f"Seed {c['seed']}. Of {c['demand']:,} latent units, {c['sold']:,} sold. {c['lost']:,} units were lost over {c['censored_days']} item-days. Global WAPE changes from {display(c.get('observed_wape'), '.2%')} on sales to {display(c.get('latent_wape'), '.2%')} on latent demand. The denominators refer to different targets.",
                    "",
                ]
            )
    lines.extend(
        [
            "## Realized policy performance in simulation",
            "",
            "### V2 overlapping historical starts",
            "",
            "The five starts reuse synthetic weeks. No interval or significance test uses them.",
            "",
        ]
    )
    policies = ["rule", "proportional", "greedy", "optimized"]
    table(
        "Monday/Cover/Proportional/Greedy/Optimizer/Optimizer − greedy",
        [
            [
                h["start"],
                *[fmt(h[k]["contribution"] / 100) for k in policies],
                fmt(
                    (h["optimized"]["contribution"] - h["greedy"]["contribution"]) / 100
                ),
            ]
            for h in load("historical")
        ],
    )
    old = aggregate(load("experiment")["trials"])["greedy"]["delta"]["contribution"]
    lines.extend(
        [
            "## Paired simulation experiments",
            "",
            "Archived V2 optimizer − greedy mean CAD "
            + display(old["mean"], ".3f", 0.01)
            + " from results/v2/experiment.json. The new measurements reuse these same simulated paths.",
            "",
        ]
    )
    for name in ["experiment", "interactive", "stress"]:
        path = CURRENT / (name + ".json")
        if path.exists():
            lines.extend(
                [
                    f"Source [{path.name}](results/v21/{path.name})",
                    "",
                    experiment_section(json.loads(path.read_text())),
                    "",
                ]
            )
        else:
            lines.extend([name + " · No released measurement.", ""])
    lines.extend(
        [
            "The strict run allows 30 seconds per review by default. The operational run uses the interactive deadline. Stress deliberately removes search time for reviews one and two of each path. All three use the same synthetic seeds. Rows are alternative policies on matched scenarios, so do not pool the modes as independent replications.",
            "",
            "Paired t intervals approximate uncertainty across the tested mix. One replication per cell confounds factor effects with random variation. There is no multiplicity adjustment. A difference detectable in this study alone cannot establish business value or pay for more computation. The 0.1% magnitude screen is illustrative. This study measures no commercial savings.",
            "",
        ]
    )
    bench = (
        json.loads((CURRENT / "bench.json").read_text())
        if (CURRENT / "bench.json").exists()
        else {}
    )
    if not bench:
        lines.append("Runtime measurements unavailable.")
        return "\n".join(lines) + "\n"
    lines.extend(
        [
            "## Local runtime",
            "",
            f"{bench['os']}, Python {bench['python']}, {bench['cpu']}, {bench['logical_cpus']} logical processors, {bench['ram_GiB']:.1f} GiB RAM. One run per workload in a separate Python process. Peak MiB includes interpreter and native libraries. Windows reports the worker peak working set. Host caches and background activity can affect comparisons.",
            "",
        ]
    )
    rows = []
    for size in ["5", "46", "228"]:
        for key in ("v2", "v21"):
            if key not in bench:
                continue
            if size not in bench[key]:
                continue
            s = bench[key][size]
            rows.append(
                [
                    key,
                    display(s.get("rows"), ","),
                    fmt(s.get("seconds"), ".3f"),
                    fmt(s["peak_MiB"], ".1f"),
                    format(round(s["rows"] / s["seconds"]), ",")
                    if s.get("seconds") and s.get("rows")
                    else "—",
                    s["sha"][:12],
                ]
            )
    table("Version/Daily rows/Warehouse s/Peak MiB/Rows per second/Source digest", rows)
    lines.extend(
        [
            "Warehouse only, including generation, Parquet, DuckDB, checks and publication. Forecast and planning timings below use only 120 store-product series and 65,880 daily records. Cold starts with empty storage. Warm reloads the disk bundle. Each process solves a base case then 31 distinct budgets. The final column repeats the budgets via the in-process cache. No HTTP time is included.",
            "",
        ]
    )
    rows = []
    for key in ("v2", "v21"):
        if key not in bench:
            continue
        for kind in ("cold", "warm"):
            if kind not in bench[key]:
                continue
            s = bench[key][kind]
            rows.append(
                [
                    key,
                    kind,
                    fmt(s["load"], ".3f"),
                    fmt(s["forecast"], ".3f"),
                    fmt(s["peak_MiB"], ".1f"),
                    fmt(s["fresh"]["median"]),
                    fmt(s["fresh"]["p95"]),
                    fmt(s["cached"]["median"], ".5f"),
                ]
            )
    table(
        "Version/Storage/Load s/Forecast s/Peak MiB/Plan median ms/Plan p95 ms/Cached median ms",
        rows,
    )
    lines.extend(
        [
            "Reproduce from the project root with the commands in [Deployment](docs/DEPLOYMENT.md). The paired historical runs, scenario comparisons and scale probes are separate workloads. Timing samples characterize this machine and do not establish a general speedup."
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--run",
        type=type(ROOT),
        help="Render a single run to stdout without touching the release",
    )
    args = cli.parse_args()
    if args.run:
        print(experiment_section(json.loads(args.run.read_text(encoding="utf8"))))
    else:
        (ROOT / "BENCHMARKS.md").write_text(report(), encoding="utf8")
