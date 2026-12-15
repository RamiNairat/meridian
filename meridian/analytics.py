"""Period-consistent retail aggregates and out-of-sample facts."""

import json
from functools import lru_cache
from datetime import date
import pandas as pd
from fastapi import HTTPException, APIRouter
from .research import OUT, read_paths

router = APIRouter(prefix="/api")


@lru_cache(maxsize=3)
def results(key):
    if key not in {"demo", "uci", "fresh"}:
        raise HTTPException(404)
    return json.loads((OUT / (key + ".json")).read_text())


@router.get("/research/{key}")
def metrics(key: str, mode: str = "research"):
    if key == "experiment":
        from .findings import for_ui

        if mode not in ("research", "interactive", "stress"):
            raise HTTPException(404)
        folder = OUT.parent / "v21"
        path = folder / ("experiment.json" if mode == "research" else mode + ".json")
        if not path.is_file():
            raise HTTPException(404, "No released run in this mode")
        obj = for_ui(json.loads(path.read_text(encoding="utf8")))
        obj["history"] = json.loads((OUT / "historical.json").read_text())
        return obj
    return results(key)


@lru_cache(maxsize=3)
def paths(key):
    results(key)
    return read_paths(key)


@router.get("/research/{key}/paths")
def predictions(key: str, method: str = "Global"):
    return [r for r in paths(key) if r["fold"] == 4 and r["name"] == method]


def forecast_fact(d):
    info = results("demo")
    if d.meta["hash"] != info["hash"]:
        raise ValueError("Snapshot differs from benchmark")
    rows = []
    for r in paths("demo"):
        if r["name"] != "Global":
            continue
        item = d.items[r["id"]]
        fold = info["folds"][r["fold"]]
        for i, day in enumerate(pd.date_range(fold["start"], periods=28)):
            a, p, lo, hi = [r[k][i] for k in ("actual", "point", "low", "high")]
            rows.append(
                (
                    day,
                    item["sku"],
                    item["store"],
                    r["model"],
                    a,
                    p,
                    lo,
                    hi,
                    abs(p - a),
                    p - a,
                    int(lo <= a <= hi),
                )
            )
    return pd.DataFrame(
        rows,
        columns="day sku store model actual forecast lower80 upper80 absolute_error signed_error covered".split(),
    )


@lru_cache
def facts(d):
    df = d.sales.merge(
        d.frame[["day", "id", "active", "opening", "closing", "received"]],
        on=["id", "day"],
        validate="1:1",
    ).merge(pd.DataFrame(d.items)[["id", "supplier", "cost"]], on="id", validate="m:1")
    df["investment"] = df.cost * df.closing
    df["empty"] = (df.opening + df.received == df.sold) & (df.active == 1)
    df = df.merge(
        forecast_fact(d), on=["sku", "store", "day"], how="left", validate="1:1"
    )
    arrivals = d.orders.merge(pd.DataFrame(d.items)[["id", "lead"]], on="id")
    arrivals["ok"] = (arrivals.arrival - arrivals.ordered).dt.days <= arrivals.lead
    return df, arrivals


def ratio(x, y):
    return float(x / y) if y else None


def overview(d, start, end, filters, a, b, x, y):
    df, arrivals = facts(d)
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if not (
        0 < a < b < 100 and 0 < x < y and d.dates[0] <= start <= end <= d.dates[-1]
    ):
        raise HTTPException(422, "Check date range and classification thresholds")
    for field, value in filters.items():
        if value:
            df = df[df[field] == value]

    def period(lo, hi):
        frame = df[df.day.between(lo, hi)]
        if frame.empty:
            return None
        by_day = frame.groupby("day")[
            ["revenue", "margin", "investment", "units"]
        ].sum()
        net = int(by_day.revenue.sum())
        margin = int(by_day.margin.sum())
        received = arrivals[
            arrivals.id.isin(frame.id.unique()) & arrivals.arrival.between(lo, hi)
        ]
        return dict(
            net=net,
            margin=margin,
            margin_pct=ratio(margin, net),
            units=int(by_day.units.sum()),
            investment=int(by_day.investment.iloc[-1]),
            turns=ratio(net - margin, by_day.investment.mean()),
            stockouts=ratio(frame["empty"].sum(), frame.active.sum()),
            on_time=ratio(received.ok.sum(), len(received)),
            arrivals=len(received),
            wape=ratio(frame.absolute_error.sum(), frame.actual.sum()),
            scored=int(frame.actual.count()),
            rows=len(frame),
            days=len(by_day),
        )

    current = period(start, end)
    if current is None:
        return dict(current=None)
    previous = period(
        start - (end - start) - pd.Timedelta(days=1), start - pd.Timedelta(days=1)
    )
    f = df[df.day.between(start, end)]

    def rank(fields):
        return (
            f.groupby(fields)[["revenue", "margin", "units"]]
            .sum()
            .sort_values("revenue", ascending=False)
            .reset_index()
            .to_dict("records")
        )

    products = rank(["sku", "name"])
    daily = f.groupby(["sku", "day"]).sold.sum()
    totals = sum(max(0, r["revenue"]) for r in products)
    running = 0
    for r in products:
        demand = daily.loc[r["sku"]]
        cv = ratio(demand.std(ddof=0), demand.mean()) if len(demand) > 1 else None
        abc = (
            "A"
            if totals and running * 100 < a * totals
            else "B"
            if totals and running * 100 < b * totals
            else "C"
        )
        xyz = "?" if cv is None else "X" if cv <= x else "Y" if cv <= y else "Z"
        r.update(segment=abc + xyz, cv=cv)
        running += max(0, r["revenue"])
    trend = f.groupby("day")[["revenue", "margin", "units"]].sum().reset_index()
    trend.day = trend.day.dt.strftime("%Y-%m-%d")
    return dict(
        current=current,
        previous=previous,
        products=products,
        stores=rank(["store"]),
        trend=trend.to_dict("records"),
    )


@router.get("/overview")
def dashboard(
    start: date,
    end: date,
    store: str = "",
    sku: str = "",
    department: str = "",
    supplier: str = "",
    a: int = 80,
    b: int = 95,
    x: float = 0.5,
    y: float = 1,
):
    from .api import retail

    return overview(
        retail(),
        start,
        end,
        dict(store=store, sku=sku, department=department, supplier=supplier),
        a,
        b,
        x,
        y,
    )
