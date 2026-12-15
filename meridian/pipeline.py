"""Run the local publication DAG. Only promote complete, reconciled outputs."""

import json
import time
import uuid
from datetime import UTC, datetime
from filelock import FileLock
from .data import HOME, Retail, atomic, digest
from .forecast import bundle
from .star import export
from .research import OUT, VERSION


def history(home=HOME):
    files = sorted((home / "runs").glob("*/run.json"), reverse=True)
    return [json.loads(file.read_text()) for file in files[:20]]


def verify(data):
    meta = data.meta
    for file, expected in meta["files"].items():
        if digest((data.path / file).read_bytes()) != expected:
            raise ValueError("Source checksum mismatch: " + file)
    if (
        any(meta["quality"]["tests"].values())
        or len(data.sales) != meta["rows"]
        or data.sales.revenue.sum() != meta["quality"]["net_cents"]
    ):
        raise ValueError("Warehouse totals differ")
    return meta


def publish(home=HOME):
    home.mkdir(parents=True, exist_ok=True)
    with FileLock(str(home / "pipeline.lock")):
        stamp = (
            datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
        )
        folder = home / "runs" / stamp
        state = dict(id=stamp, status="running", steps=[])

        def log():
            atomic(folder / "run.json", state)
            print(json.dumps(state), flush=True)

        def stage(name, fn, *args):
            state["stage"] = name
            log()
            t = time.perf_counter()
            result = fn(*args)
            state["steps"].append(
                dict(stage=name, seconds=round(time.perf_counter() - t, 4))
            )
            return result

        try:
            d = stage("ingest and transform", Retail, home)
            meta = stage("validate", verify, d)
            state.update(snapshot=meta["version"], dataset=meta["hash"])
            atomic(folder / "quality.json", meta)
            model = stage("forecast", bundle, d)
            state.update(model=model["report"]["version"], research=VERSION)
            atomic(folder / "forecast.json", model["report"])

            def report():
                info = json.loads((OUT / "demo.json").read_text())
                if info["version"] != VERSION or info["hash"] != meta["hash"]:
                    raise ValueError("Refresh research artifacts before publishing")
                return export(folder / "star", d)

            result = stage("report and reconcile", report)
            state.update(status="success", rows=result["rows"])
            log()
            atomic(home / "published.json", state)
            return state
        except Exception as exc:
            state.update(status="failed", error=type(exc).__name__)
            log()
            raise


if __name__ == "__main__":
    publish()
