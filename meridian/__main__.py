"""Run from the repository root with python -m meridian --help."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def measure():
    from .data import ROOT, atomic

    probes = []
    with tempfile.TemporaryDirectory() as folder:
        for _ in range(2):
            env = dict(os.environ, MERIDIAN_HOME=folder)
            t = time.perf_counter()
            raw = subprocess.check_output(
                [sys.executable, "-m", "meridian", "probe"], env=env
            )
            result = json.loads(raw)
            result["process_s"] = time.perf_counter() - t
            probes.append(result)
    report = dict(
        cold=probes[0],
        cached=probes[1],
        python=platform.python_version(),
        os=platform.platform(),
        cpu=platform.processor(),
        logical_cpus=os.cpu_count(),
    )
    atomic(ROOT / "results/performance.json", report)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=[
            "seed",
            "evaluate",
            "uci",
            "scale",
            "star",
            "measure",
            "probe",
            "report",
        ],
    )
    parser.add_argument("--file", type=Path, help="Local UCI Online Retail.xlsx")
    parser.add_argument("--stores", type=int, default=46)
    parser.add_argument("--skus", type=int, default=40)
    parser.add_argument("--days", type=int, default=549)
    a = parser.parse_args()
    if a.task == "measure":
        measure()
        return
    from .data import HOME, ROOT, atomic, build

    out = ROOT / "results"
    if a.task in ["seed", "scale"]:
        sizes = (
            {} if a.task == "seed" else dict(stores=a.stores, skus=a.skus, days=a.days)
        )
        path = build(**sizes)
        meta = json.loads((path / "manifest.json").read_text())
        if sizes:
            atomic(out / "scale.json", dict(**meta, **sizes))
        print(path, meta)
    elif a.task == "uci":
        from .uci import run

        r = run(a.file)
        print(r["dataset"], r["winner"], r["audit"])
    elif a.task == "report":
        from .report import generate

        generate()
    elif a.task == "star":
        from .star import export

        print(export(HOME / "star"))
    else:
        from .api import Scenario, retail, reveal, solve, trained
        from .data import Retail
        from .forecast import bundle

        if a.task == "probe":
            t = time.perf_counter()
            data = Retail()
            warehouse = time.perf_counter() - t
            t = time.perf_counter()
            b = bundle(data)
            forecast = time.perf_counter() - t
            from .policy import plan

            t = time.perf_counter()
            p = plan(data.items, *data.snapshot(len(data.y)), b["paths"], 1500000)
            print(
                json.dumps(
                    dict(
                        warehouse_s=warehouse,
                        forecast_s=forecast,
                        plan_s=time.perf_counter() - t,
                        rows=data.meta["rows"],
                        spend=p["summary"]["spend"],
                        hash=data.meta["hash"],
                    )
                )
            )
            return
        import numpy as np

        report = trained()["report"]
        atomic(out / "demo.json", report)
        params = [Scenario(), Scenario(delay=4), Scenario(delay=4, budget=1700000)]
        plans = [solve(s) for s in params]
        assert all(p["status"] == "Optimal" for p in plans)
        atomic(out / "plans.json", plans)
        replays = [reveal(n, params[0]) for n in (56, 49, 42, 35, 28)]
        atomic(out / "replays.json", replays)
        # Vary cash to measure actual solving, then repeat for the memory cache.
        scenarios = [Scenario(budget=1400000 + 7777 * i) for i in range(31)]

        def sample():
            values = []
            for s in scenarios:
                t = time.perf_counter()
                solve(s)
                values.append(1000 * (time.perf_counter() - t))
            return dict(
                n=len(values),
                median_ms=float(np.median(values)),
                p95_ms=float(np.quantile(values, 0.95)),
            )

        speed = dict(fresh=sample(), memoized=sample())
        atomic(out / "planning.json", dict(speed=speed, warehouse=retail().meta))
        print(report["winner"], speed)
        for p in plans:
            print(p["summary"])


if __name__ == "__main__":
    main()
