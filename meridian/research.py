"""Nested rolling-origin benchmarks. Keep candidates separate from the frozen V1 policy."""

import gzip
import json
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from . import forecast as v1
from .data import HOME, ROOT, Retail, atomic, digest
from .forecast import H, scale

OUT = ROOT / "results/v2"
MODELS = [
    *v1.NAMES[:2],
    "Weekday mean",
    "Weekday median",
    "14-day mean",
    "Weekday EWMA",
    "Damped Holt",
    "SBA",
    v1.NAMES[2],
    "Robust boosting",
    "Robust blend",
]
ROUTES = ["Global", "Segment", "SKU"]
VERSION = digest(Path(__file__).read_bytes() + Path(v1.__file__).read_bytes())[:16]


def robust_features(y, promo, dates, idx):
    # trailing tensors contain no target row
    windows = np.lib.stride_tricks.sliding_window_view(y, 28, axis=0)[idx - 28]
    same = windows[:, :, ::7]
    base = v1.features(y, promo, dates, idx)
    mean = windows.mean(-1)
    extras = [
        np.median(windows, -1),
        windows.std(-1),
        (windows == 0).mean(-1),
        np.median(same, -1),
        same.mean(-1),
        same.mean(-1) / (mean + 1),
        windows.max(-1) / (mean + 1),
        np.log1p(windows[:, :, -1]),
    ]
    return np.column_stack([base, *[x.ravel() for x in extras]])


def robust_predict(model, y, promo, dates):
    buf = y[-28:].copy()
    rows = []
    for t in range(len(y), len(y) + H):
        x = robust_features(
            buf, promo[t - 28 : t + 1], dates[t - 28 : t + 1], np.array([28])
        )
        forecast = np.maximum(0, model.predict(x))
        rows.append(forecast)
        buf = np.vstack((buf[1:], forecast))
    return np.array(rows)


def smooth(y, method):
    if method == "Damped Holt":
        level = y[0].copy()
        trend = np.zeros_like(level)
        for observation in y[1:]:
            update = 0.18 * observation + 0.82 * (level + 0.85 * trend)
            trend = 0.04 * (update - level) + 0.96 * 0.85 * trend
            level = update
        return np.maximum(
            0, level + np.cumsum(0.85 ** np.arange(1, H + 1))[:, None] * trend
        )
    # Syntetos-Boylan adjustment to Croston. First gap includes initial zeros.
    size = np.zeros(y.shape[1])
    gap = np.ones_like(size)
    last = np.zeros_like(size)
    for t, x in enumerate(y, 1):
        pos = x > 0
        alpha = np.where(last == 0, 1.0, 0.15)
        size[pos] += alpha[pos] * (x[pos] - size[pos])
        gap[pos] += alpha[pos] * (t - last[pos] - gap[pos])
        last[pos] = t
    return np.tile(0.925 * size / gap, (H, 1))


def candidates(y, promo, dates):
    if len(y) < 56:
        raise ValueError("Need eight prior weeks")
    if len(promo) < len(y) + H or len(dates) < len(y) + H:
        raise ValueError("Missing known calendar")
    pred = {}
    timers = {}
    with threadpool_limits(limits=2):
        for name in MODELS:
            start = time.perf_counter()
            if name == "Pooled boosting":
                model = v1.fit(y, promo, dates)
            elif name == "Robust boosting":
                X = robust_features(y, promo, dates, np.arange(28, len(y)))
                model = HistGradientBoostingRegressor(
                    **v1.CONFIG, loss="absolute_error"
                ).fit(X, y[28:].ravel())
            trained = time.perf_counter()
            if name in v1.NAMES:
                result = v1.predict(
                    name, y, promo, dates, model if name == v1.NAMES[2] else None
                )
            elif name == "14-day mean":
                result = np.tile(y[-14:].mean(0), (H, 1))
            elif name in ["Weekday mean", "Weekday median"]:
                reducer = np.mean if name.endswith("mean") else np.median
                result = np.tile(reducer(y[-28:].reshape(4, 7, -1), axis=0), (4, 1))
            elif name == "Weekday EWMA":
                result = np.tile(
                    np.average(
                        y[-56:].reshape(8, 7, -1),
                        axis=0,
                        weights=0.7 ** np.arange(7, -1, -1),
                    ),
                    (4, 1),
                )
            elif name in ("Damped Holt", "SBA"):
                result = smooth(y, name)
            elif name == "Robust boosting":
                result = robust_predict(model, y, promo, dates)
            else:
                result = (
                    pred["Weekday median"]
                    + pred["Robust boosting"]
                    + pred["28-day mean"]
                ) / 3
            pred[name] = result
            timers[name] = dict(
                train_ms=1000 * (trained - start),
                predict_ms=1000 * (time.perf_counter() - trained),
            )
    return np.stack(list(pred.values())), timers


def segments(history):
    x = history[-84:]
    return np.where(
        (x > 0).mean(0) < 0.5,
        "Intermittent",
        np.where(x.std(0) > x.mean(0), "Volatile", "Regular"),
    )


def select(actual, predicted, group):
    # 84 inner days. Matrix dimensions are method × day × product.
    loss = abs(predicted - actual).mean(1)
    global_choice = int(loss.mean(1).argmin())
    global_ids = np.full(len(group), global_choice)
    regional = global_ids.copy()
    for segment in np.unique(group):
        mask = group == segment
        if mask.sum() >= 5:
            regional[mask] = loss[:, mask].mean(1).argmin()
    local = regional.copy()
    for i in range(len(group)):
        best = loss[:, i].argmin()
        if (actual[:, i] > 0).sum() >= 12 and loss[best, i] < 0.95 * loss[
            regional[i], i
        ]:
            local[i] = best
    return {"Global": global_ids, "Segment": regional, "SKU": local}


def scoring(y, p, denom, lo=None, hi=None):
    err = p - y
    d = y.sum()
    valid = denom > 0
    res = dict(
        n=y.size,
        units=float(d),
        series=y.shape[-1],
        mae=float(abs(err).mean()),
        rmse=float(np.sqrt((err**2).mean())),
        wape=float(abs(err).sum() / d) if d else None,
        bias=float(err.sum() / d) if d else None,
        mase=float((abs(err[:, valid]) / denom[valid]).mean()) if valid.any() else None,
        mase_series=int(valid.sum()),
    )
    if lo is not None:
        res.update(
            coverage=float(((lo <= y) & (y <= hi)).mean()),
            width=float((hi - lo).mean()),
        )
    return res


def intervals(point, prior_pred, prior_y, groups):
    # Cross-series pool within a demand segment, keeping each entire 28-day path.
    errors = np.stack(
        [
            (obs - pr) / scale(pr)
            for obs, pr in zip(np.split(prior_y, 3), np.split(prior_pred, 3))
        ]
    )
    lo, hi = np.empty_like(point), np.empty_like(point)
    for g in np.unique(groups):
        mask = g == groups
        pool = errors[:, :, mask].transpose(0, 2, 1).reshape(-1, H)
        a, b = np.quantile(pool, [0.10, 0.90], axis=0)
        lo[:, mask] = point[:, mask] + a[:, None] * scale(point)[mask]
        hi[:, mask] = point[:, mask] + b[:, None] * scale(point)[mask]
    return np.maximum(0, lo), np.maximum(0, hi)


def routed(pred, ids):
    return pred[ids, :, np.arange(len(ids))].T


def evaluate(y, promo, dates, labels, eligible, source, key):
    start = time.perf_counter()
    dates = pd.DatetimeIndex(dates)
    times = []
    folds = []
    predictions = []
    details = []
    actual = []
    selected = np.flatnonzero(eligible)
    for j, t in enumerate(range(len(y) - 5 * H, len(y), H)):
        hist = y[:t, eligible]
        groups = segments(hist)
        denom = np.mean(abs(hist[7:] - hist[:-7]), axis=0)
        forecasts, timer = candidates(y[:t], promo[: t + H], dates[: t + H])
        forecasts = forecasts[:, :, eligible]
        times.append(timer)
        info = dict(
            start=str(dates[t].date()),
            end=str(dates[t + H - 1].date()),
            train_start=str(dates[0].date()),
            train_end=str(dates[t - 1].date()),
            metrics={},
            segments={},
        )
        choices = {}
        if j >= 3:
            inner = np.concatenate(predictions[-3:], axis=1)
            outcomes = np.vstack(actual[-3:])
            choices = select(outcomes, inner, groups)
            info["choices"] = {
                route: [MODELS[i] for i in ids] for route, ids in choices.items()
            }
            info["winner"] = MODELS[choices["Global"][0]]
        # Current outcomes enter only after candidate prediction and selection.
        truth = y[t : t + H, eligible]
        for idx, name in enumerate(MODELS + list(choices)):
            ids = choices[name] if name in choices else np.full(len(groups), idx)
            p = routed(forecasts, ids)
            if j < 3:
                info["metrics"][name] = scoring(truth, p, denom)
                continue
            lo, hi = intervals(p, routed(inner, ids), outcomes, groups)
            info["metrics"][name] = scoring(truth, p, denom, lo, hi)
            for g in np.unique(groups):
                mask = groups == g
                info["segments"].setdefault(g, {})[name] = scoring(
                    truth[:, mask], p[:, mask], denom[mask], lo[:, mask], hi[:, mask]
                )
            if j == 4 or name == "Global":
                for i, series in enumerate(selected):
                    details.append(
                        dict(
                            fold=j,
                            id=int(series),
                            name=name,
                            model=MODELS[ids[i]],
                            group=groups[i],
                            label=labels[series],
                            actual=truth[:, i].tolist(),
                            point=p[:, i].round(5).tolist(),
                            low=lo[:, i].round(5).tolist(),
                            high=hi[:, i].round(5).tolist(),
                        )
                    )
        folds.append(info)
        predictions.append(forecasts)
        actual.append(truth)
    timing = {
        m: {
            k: float(np.mean([f[m][k] for f in times]))
            for k in ("train_ms", "predict_ms")
        }
        for m in MODELS
    }
    # The blend depends on all three predictors, so report total standalone cost.
    for k in timing["Robust blend"]:
        timing["Robust blend"][k] += sum(
            timing[m][k] for m in ("Robust boosting", "Weekday median", "28-day mean")
        )
    result = dict(
        key=key,
        hash=source,
        version=VERSION,
        dates=[str(dates[0].date()), str(dates[-1].date())],
        models=MODELS,
        routes=ROUTES,
        folds=folds,
        timing=timing,
        series=len(selected),
        seconds=time.perf_counter() - start,
        config=dict(
            weeks=4,
            inner_windows=3,
            segment_min=5,
            sku_min_positive=12,
            switch_ratio=0.95,
            trees=v1.CONFIG,
            weights=[1 / 3] * 3,
            ewma_decay=0.7,
            sba_alpha=0.15,
            holt=[0.18, 0.04, 0.85],
        ),
    )
    return result, details


def read_paths(key):
    with gzip.open(OUT / (key + "-paths.json.gz"), "rt", encoding="utf8") as f:
        return json.load(f)


def run(key):
    if key == "uci":
        audit = json.loads((ROOT / "results/uci.json").read_text())
        file = HOME / "uci" / audit["hash"] / "clean.parquet"
        if not file.exists():
            from .uci import run as extract

            extract(output=HOME / "uci-report.json")
        with duckdb.connect() as db:
            db.read_parquet(str(file)).create_view("source")
            totals = db.sql(
                "select count(*),sum(greatest(units,0)),sum(pence) from source"
            ).fetchone()
            a = audit["audit"]
            if totals != (
                a["sale_lines"] + a["return_lines"],
                a["sold"],
                a["net_pence"],
            ):
                raise ValueError("Reconcile UCI inputs")
            frame = db.sql(
                "select stamp::date as day,sku,sum(greatest(units,0))::double as sold from source group by all"
            ).df()
        dates = pd.date_range(frame.day.min(), frame.day.max())[1:-1]
        panel = (
            frame.pivot(index="day", columns="sku", values="sold")
            .reindex(dates)
            .fillna(0)
        )
        active = (panel.iloc[: -5 * H] > 0).sum()
        codes = list(
            active[active >= 45]
            .sort_values(ascending=False, kind="stable")
            .head(100)
            .index
        )
        if codes != audit["sku_list"]:
            raise ValueError("Cohort changed")
        y = panel[codes].to_numpy(float)
        result, details = evaluate(
            y,
            np.zeros_like(y),
            dates,
            codes,
            np.ones(len(codes), bool),
            audit["hash"],
            key,
        )
        result["clean_sha256"] = digest(file.read_bytes())
    else:
        d = Retail(**({"seed": 718031} if key == "fresh" else {}))
        mask = (d.y[-6 * H : -5 * H] > 0).any(0)
        result, details = evaluate(
            d.y,
            d.promos,
            d.dates,
            [r["store"] + " · " + r["name"] for r in d.items],
            mask,
            d.meta["hash"],
            key,
        )
        # Evaluation only. Never pass latent paths to model fitting or selection.
        hidden = np.load(d.path / "replay_only.npy")
        observed = d.y[-H:, mask]
        real = hidden[-H:, mask]
        chosen = np.array(
            [s["point"] for s in details if s["name"] == "Global" and s["fold"] == 4]
        ).T
        result["censoring"] = dict(
            demand=int(real.sum()),
            sold=int(observed.sum()),
            lost=int((real - observed).sum()),
            censored_days=int((real > observed).sum()),
            latent_wape=float(abs(chosen - real).sum() / real.sum()),
            observed_wape=float(abs(chosen - observed).sum() / observed.sum()),
            seed=d.meta["seed"],
        )
    OUT.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(details, separators=(",", ":"), allow_nan=False).encode()
    result["paths_hash"] = digest(raw)
    (OUT / (key + "-paths.json.gz")).write_bytes(gzip.compress(raw, mtime=0))
    atomic(OUT / (key + ".json"), result)
    return result


if __name__ == "__main__":
    for key in ["demo", "uci", "fresh"]:
        r = run(key)
        print(
            key,
            r["seconds"],
            [(f["winner"], f["metrics"]["Global"]["wape"]) for f in r["folds"][-2:]],
            flush=True,
        )
