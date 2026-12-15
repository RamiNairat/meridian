"""Rebuild the original panels and independently audit selection, bands and scores."""

import json
import duckdb
import numpy as np
import pandas as pd
from . import research as r
from .data import HOME, ROOT, Retail, atomic, digest


def panel(key):
    if key != "uci":
        d = Retail(**({"seed": 718031} if key == "fresh" else {}))
        return d.y, d.promos, d.dates, (d.y[-168:-140] > 0).any(0)
    archive = json.loads((ROOT / "results/uci.json").read_text())
    path = HOME / "uci" / archive["hash"] / "clean.parquet"
    if (
        digest(path.read_bytes())
        != json.loads((r.OUT / "uci.json").read_text())["clean_sha256"]
    ):
        raise ValueError("Reconcile the original cleaned UCI snapshot first")
    with duckdb.connect() as con:
        raw = con.read_parquet(str(path)).df()
    dates = pd.date_range(raw.stamp.min().normalize(), raw.stamp.max().normalize())[
        1:-1
    ]
    daily = (
        raw.units.clip(lower=0)
        .groupby([raw.stamp.dt.normalize(), raw.sku])
        .sum()
        .unstack(fill_value=0)
        .reindex(dates, fill_value=0)
    )
    n = (daily.iloc[:-140] > 0).sum()
    codes = sorted([k for k in n.index if n[k] >= 45], key=lambda k: (-int(n[k]), k))[
        :100
    ]
    assert codes == archive["sku_list"]
    y = daily[codes].to_numpy(float)
    return y, np.zeros_like(y), dates, np.ones(100, bool)


def audit(key):
    y, promo, dates, mask = panel(key)
    ref = json.loads((r.OUT / (key + ".json")).read_text())
    assert ref["version"] == r.VERSION
    paths = r.read_paths(key)
    predictions = []
    checks = 0
    for j, f in enumerate(ref["folds"]):
        t = len(y) - 140 + 28 * j
        assert (
            str(dates[t - 1].date()) == f["train_end"]
            and str(dates[t].date()) == f["start"]
            and str(dates[t + 27].date()) == f["end"]
        )
        # Only known calendar fields and scheduled flags cross the cutoff.
        forecasts, _ = r.candidates(y[:t].copy(), promo[: t + 28], dates[: t + 28])
        history = y[:t, mask]
        truth = y[t : t + 28, mask]
        forecast = forecasts[:, :, mask]
        np.testing.assert_allclose(
            forecast[3],
            np.vstack([np.median(history[-28 + i :: 7], axis=0) for i in range(7)] * 4),
        )
        predictions.append(forecast)
        if j < 3:
            continue
        last = history[-84:]
        group = np.array(
            [
                "Intermittent"
                if np.count_nonzero(a) < 42
                else "Volatile"
                if np.std(a) > np.mean(a)
                else "Regular"
                for a in last.T
            ]
        )
        prior = np.concatenate(predictions[j - 3 : j], axis=1)
        losses = np.abs(prior - last).mean(axis=1)
        chosen = int(losses.mean(axis=1).argmin())
        assert f["winner"] == r.MODELS[chosen]
        local = []
        for i, g in enumerate(group):
            ids = group == g
            segment = (
                int(losses[:, ids].mean(axis=1).argmin()) if ids.sum() >= 5 else chosen
            )
            best = int(losses[:, i].argmin())
            sku = (
                best
                if np.count_nonzero(last[:, i]) >= 12
                and losses[best, i] < 0.95 * losses[segment, i]
                else segment
            )
            local.append([chosen, segment, sku])
        for method, expected in f["metrics"].items():
            if method in r.MODELS:
                indices = [r.MODELS.index(method)] * len(group)
            else:
                indices = np.array(local)[:, r.ROUTES.index(method)]
                assert [r.MODELS[i] for i in indices] == f["choices"][method]
            point = np.column_stack([forecast[m, :, i] for i, m in enumerate(indices)])
            residual = []
            for k in range(3):
                q = np.column_stack(
                    [prior[m, k * 28 : (k + 1) * 28, i] for i, m in enumerate(indices)]
                )
                residual.append(
                    (last[k * 28 : (k + 1) * 28] - q) / np.sqrt(q.mean(0).clip(min=1))
                )
            low, high = np.empty_like(point), np.empty_like(point)
            for g in set(group):
                ix = group == g
                pool = np.hstack([a[:, ix] for a in residual])
                for dest, percentile in [(low, 10), (high, 90)]:
                    error = np.percentile(pool, percentile, axis=1)
                    dest[:, ix] = (
                        point[:, ix]
                        + np.outer(error, np.sqrt(point[:, ix].mean(0).clip(min=1)))
                    ).clip(min=0)
            rows = [z for z in paths if z["fold"] == j and z["name"] == method]
            if rows:
                for field, data in [
                    ("actual", truth),
                    ("point", point),
                    ("low", low),
                    ("high", high),
                ]:
                    np.testing.assert_allclose(
                        [z[field] for z in rows], data.T, atol=5.01e-6, rtol=0
                    )
            scale = np.abs(history[7:] - history[:-7]).mean(0)
            for segment, score in [(None, expected)] + [
                (g, m[method]) for g, m in f["segments"].items()
            ]:
                valid = group == segment if segment else np.ones(len(group), bool)
                errors = (point - truth)[:, valid]
                denom = truth[:, valid].sum()
                use = valid & (scale > 0)
                values = dict(
                    mae=np.abs(errors).mean(),
                    rmse=np.linalg.norm(errors) / np.sqrt(errors.size),
                    bias=errors.sum() / denom if denom else None,
                    wape=np.abs(errors).sum() / denom if denom else None,
                    coverage=((truth >= low) & (truth <= high))[:, valid].mean(),
                    width=(high - low)[:, valid].mean(),
                    mase=np.mean(np.abs(point - truth)[:, use] / scale[use])
                    if use.any()
                    else None,
                )
                for metric, actual in values.items():
                    if actual is None:
                        assert score[metric] is None
                    else:
                        np.testing.assert_allclose(
                            actual, score[metric], rtol=1e-10, atol=1e-10
                        )
                    checks += 1
    result = dict(
        dataset=key,
        version=r.VERSION,
        metric_checks=checks,
        paths_checked=len(paths),
        global_wape=ref["folds"][-1]["metrics"]["Global"]["wape"],
    )
    if key == "uci":
        archived = json.loads((ROOT / "results/uci.json").read_text())
        base = np.broadcast_to(history[-28:].mean(0), truth.shape)
        assert archived["winner"] == "28-day mean"
        original = np.abs(base - truth).sum() / truth.sum()
        np.testing.assert_allclose(
            original, archived["folds"][-1]["metrics"][archived["winner"]]["wape"]
        )
        med = forecast[3]
        top = np.argsort(-truth.ravel())[: int(0.01 * truth.size)]
        result.update(
            v1_selected_wape=float(original),
            median_wape=float(np.abs(med - truth).sum() / truth.sum()),
            median_bias=float((med - truth).sum() / truth.sum()),
            actual=int(truth.sum()),
            median_units=float(med.sum()),
            n=truth.size,
            top_n=len(top),
            top_actual=int(truth.ravel()[top].sum()),
            top_forecast=float(med.ravel()[top].sum()),
            underforecast=int((med < truth).sum()),
        )
    return result


if __name__ == "__main__":
    result = {}
    for name in ["uci", "demo", "fresh"]:
        result[name] = audit(name)
        print(result[name], flush=True)
    atomic(ROOT / "results/v21/forecasts.json", result)
