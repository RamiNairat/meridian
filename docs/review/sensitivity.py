"""Read-only companion calculation. From the project root run python -m docs.review.sensitivity."""

import json
from pathlib import Path

import numpy as np

from meridian.review_eval import synthetic


def main():
    report = Path("results/v22/study.json")
    trials = json.loads(report.read_text(encoding="utf8"))["trials"]
    statistics = {threshold: [] for threshold in [21, 28, 35]}
    for trial in trials:
        p, future, _ = synthetic(trial["seed"])
        samples = [
            [
                v
                for (key, day), v in p.sales.items()
                if key == sku and v is not None and 0 <= (p.day - day).days < 42
            ]
            for sku in sorted(p.items)
        ]
        for threshold, rows in statistics.items():
            eligible = all(
                len(x) >= threshold and 2 * sum(v > 0 for v in x) >= len(x)
                for x in samples
            )
            assert eligible == trial["accepted"][str(threshold)]
            if eligible:
                point = np.array([np.mean(x) for x in samples])[:, None]
                errors = point - np.asarray(future)
                rows.append((np.abs(errors).sum(), errors.sum(), np.sum(future)))
    print("days eligible WAPE bias")
    for threshold, rows in statistics.items():
        absolute, signed, actual = np.sum(rows, axis=0)
        print(threshold, len(rows), f"{absolute / actual:.2%}", f"{signed / actual:+.2%}")

    print("optimizer minus comparator in CAD: min max lower95 upper95")
    for name in ["greedy", "cover"]:
        delta = np.array(
            [
                (r["optimizer"]["contribution"] - r[name]["contribution"]) / 100
                for r in trials
                if not r["exclusions"]
            ]
        )
        samples = np.random.default_rng(2215).choice(delta, size=(10000, len(delta)))
        lower, upper = np.quantile(samples.mean(axis=1), [0.025, 0.975])
        print(name, delta.min(), delta.max(), f"{lower:.2f}", f"{upper:.2f}")


if __name__ == "__main__":
    main()
