"""Report only observed pairs. A feasible solution is not a certificate."""

from .experiment import measured, summarize, complete

# A descriptive screen only. No commercial hurdle rate is known.
SMALL_SHARE = 0.001


def display(value, style=".2f", scale=1):
    return format(value * scale, style) if measured(value) else "—"


def describe(delta):
    m = delta.get("mean")
    if not measured(m):
        return "No measured paired difference."
    if m == 0:
        direction = "Mean difference was zero"
    elif m > 0:
        direction = "Optimizer mean was higher"
    else:
        direction = "Optimizer mean was lower"
    relative = delta.get("relative")
    text = direction + " by CAD " + display(abs(m), ".4f", 0.01) if m else direction
    text += (
        ". Relative difference "
        + (display(relative, "+.4%") if measured(relative) else "undefined")
        + "."
    )
    lo, hi = delta.get("lower"), delta.get("upper")
    if not (measured(lo) and measured(hi)):
        text += " Interval unavailable."
    else:
        text += (
            f" Approximate paired 95% interval CAD {lo / 100:+.3f} to {hi / 100:+.3f}."
        )
        text += (
            " The interval includes zero."
            if lo <= 0 <= hi
            else " The interval excludes zero."
        )
    if measured(relative) and 0 < abs(relative) < SMALL_SHARE:
        text += " The observed magnitude is small under the illustrative 0.1% screen."
    return text


def analyze(report):
    raw = report.get("trials") or []
    expected = report.get("expected", report.get("n", len(raw)))
    return summarize(raw, expected)


def narrative(summary):
    row = summary["results"]["greedy"]["delta"]
    c = row["contribution"]
    text = f"{summary['n']} of {summary['expected']} complete synthetic trials. "
    if not summary["all_optimal"]:
        text += "Uncertified or incomplete run. "
    text += f"{summary['optimal']} of {summary['decisions']} recorded reviews certified, {summary['fallbacks']} fallbacks. "
    text += describe(c)
    if c["n"]:
        text += f" Wins {c['wins']}, ties {c['ties']}, losses {c['losses']}."
    for k, label, scale, units in [
        ("fill", "Fill", 100, "pp"),
        ("seconds", "Compute time", 1000, "ms"),
    ]:
        d = row[k]
        text += f" {label} difference " + (
            display(d["mean"], "+.4f", scale)
            + " "
            + units
            + f" ({d['n']} pair{'s' if d['n'] != 1 else ''})."
            if d["n"]
            else "unavailable."
        )
    return text


def experiment_section(report):
    s = analyze(report)
    lines = [
        "### "
        + str(report.get("mode", "Unspecified")).capitalize()
        + " · simulated outcomes",
        "",
        narrative(s),
        "",
        "Solver success "
        + display(s["success_rate"], ".2%")
        + " · fallback frequency "
        + display(s["fallback_rate"], ".2%")
        + " · total runtime "
        + display(report.get("seconds"))
        + " s.",
        "",
        "|Policy|Contribution CAD|Fill|Spend CAD|Lost|Closing|Inbound|ms|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m, r in s["results"].items():
        v = r["means"]
        values = [
            display(v["contribution"], scale=0.01),
            display(v["fill"], ".3%"),
            display(v["spend"], scale=0.01),
            *[display(v[k]) for k in ("lost", "ending", "pipeline")],
            display(v["seconds"], scale=1000),
        ]
        lines.append("|" + m + "|" + "|".join(values) + "|")
    lines += [
        "",
        "|Optimizer minus|Metric|Pairs|Mean|Median|95% lower|95% upper|Relative|Mean / SD|Positive|Tie|Negative|",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for method in ("greedy", "rule", "proportional"):
        for k, label, scale in [
            ("contribution", "CAD", 0.01),
            ("fill", "Fill pp", 100),
            ("lost", "Lost units", 1),
            ("seconds", "Runtime ms", 1000),
        ]:
            v = s["results"][method]["delta"][k]
            values = [
                method,
                label,
                str(v["n"]),
                *[
                    display(v[f], ".3f", scale)
                    for f in ("mean", "median", "lower", "upper")
                ],
                display(v["relative"], ".4%"),
                display(v["standardized"], ".3f"),
                *[display(v[f], ".2%") for f in ("win_rate", "tie_rate", "loss_rate")],
            ]
            lines.append("|" + "|".join(values) + "|")
    lines += [
        "",
        "Only complete trials enter the paired comparisons. Missing metrics are excluded pairwise. Rates are proportions of observed pairs. Positive contribution means a win, positive lost units or elapsed time means more loss or slower execution. Relative difference divides the mean delta by the absolute comparator mean. Mean / SD uses the sample SD of paired differences. Undefined ratios and unavailable intervals appear as —.",
        "",
    ]
    return "\n".join(lines)


def for_ui(report):
    summary = analyze(report)
    return {
        **summary,
        "trials": [t for t in report.get("trials", []) if complete(t)],
        "period": report.get("period", []),
        "narrative": narrative(summary),
        "mode": report.get("mode"),
    }
