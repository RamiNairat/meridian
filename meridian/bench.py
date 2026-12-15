"""Isolate each workload in a new interpreter. Memory covers the whole process."""

import argparse
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter, sleep
import psutil
from .data import ROOT, atomic

PROBE = """
import time,json,sys
from meridian.data import build,HOME,Retail
import numpy as np
kind,n=sys.argv[1:]
if kind=="warehouse":
    t=time.perf_counter()
    d=build(stores=int(n),skus=40,days=549)
    m=json.loads((d/'manifest.json').read_text())
    record=dict(rows=m['rows'],units=m['units'],sha=m['hash'],seconds=time.perf_counter()-t,orders=m['orders'])
else:
    from meridian.api import Scenario,solve,trained,retail
    t=time.perf_counter()
    d=retail()
    loading=time.perf_counter()-t
    t=time.perf_counter()
    b=trained()
    fit=time.perf_counter()-t
    p=solve(Scenario())
    budgets=[Scenario(budget=1400000+i*7777) for i in range(31)]
    def run():
        times=[]
        for s in budgets:
            t=time.perf_counter()
            solve(s)
            times.append((time.perf_counter()-t)*1000)
        return dict(median=float(np.median(times)),p95=float(np.quantile(times,.95)))
    record=dict(rows=len(d.frame),load=loading,forecast=fit,spend=p['summary']['spend'],fresh=run(),cached=run())
import psutil
info=psutil.Process().memory_info()
record["worker_peak"]=getattr(info,"peak_wset",info.rss)
print(json.dumps(record))
"""


def measure(root, home, kind, n=0):
    then = perf_counter()
    # A subprocess can emit native progress output while its parent samples RSS.
    # A finite pipe can fill before the child exits, deadlocking both processes.
    with (
        TemporaryFile() as capture,
        subprocess.Popen(
            [sys.executable, "-c", PROBE, kind, str(n)],
            cwd=root,
            stdout=capture,
            env=dict(os.environ, MERIDIAN_HOME=str(home)),
        ) as child,
    ):
        proc = psutil.Process(child.pid)
        peak = 0
        while child.poll() is None:
            try:
                info = proc.memory_info()
                peak = max(peak, getattr(info, "peak_wset", info.rss))
            except psutil.NoSuchProcess:
                break
            sleep(0.025)
        capture.seek(0)
        raw = capture.read()
        if child.returncode:
            raise RuntimeError(f"Probe failed {kind} {n}")
    item = json.loads(raw.strip().splitlines()[-1])
    peak = max(peak, item.pop("worker_peak"))
    return dict(**item, process_s=perf_counter() - then, peak_MiB=peak / 2**20)


def benchmark(baseline=None):
    report = dict(
        os=platform.platform(),
        python=platform.python_version(),
        cpu=platform.processor(),
        ram_GiB=psutil.virtual_memory().total / 2**30,
        logical_cpus=os.cpu_count(),
    )
    for name, root in [("v2", baseline), ("v21", ROOT)]:
        if root is None:
            continue
        with TemporaryDirectory() as folder:
            tests = report[name] = {}
            for kind in ["cold", "warm", 5, 46, 228]:
                key = str(kind)
                result = measure(
                    root, folder, kind if isinstance(kind, str) else "warehouse", kind
                )
                print(name, key, result, flush=True)
                tests[key] = result
                atomic(ROOT / "results/v21/bench.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--v2", type=Path, help="Trusted V2 repository, extracted from the backup"
    )
    benchmark(parser.parse_args().v2)
