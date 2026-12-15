"""Chronological folds. All histories are exclusive of their forecast origin."""

import os
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from filelock import FileLock
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from .data import SEED, digest

H = 28
CONFIG = dict(
    max_iter=65,
    max_leaf_nodes=18,
    learning_rate=0.09,
    l2_regularization=3.0,
    random_state=SEED,
    early_stopping=False,
)
NAMES = ["Weekday naïve", "28-day mean", "Pooled boosting"]
VERSION = digest(Path(__file__).read_bytes())[:12]


def features(y, promo, dates, idx):
    # Batches of (target day, series). Nothing from the target day except known calendar.
    x = [y[idx - i] for i in (1, 7, 14, 21, 28)]
    sums = np.vstack([np.zeros((1, y.shape[1])), np.cumsum(y, axis=0)])
    x += [(sums[idx] - sums[idx - lag]) / lag for lag in (7, 28)]
    x += [promo[idx]]
    for cal in [dates.weekday, dates.month, dates.dayofyear]:
        x.append(np.broadcast_to(cal.to_numpy()[idx, None], x[0].shape))
    return np.stack(x, axis=-1).reshape(-1, len(x))


def fit(y, promo, dates):
    idx = np.arange(H, len(y))
    X = features(y, promo, dates, idx)
    with threadpool_limits(limits=2):
        return HistGradientBoostingRegressor(**CONFIG).fit(X, y[H:].ravel())


def predict(name, y, promo, dates, model=None):
    if len(y) < H:
        raise ValueError("At least 28 complete dates required")
    if name == NAMES[0]:
        return np.tile(y[-7:], (4, 1))
    avg = y[-H:].mean(0)
    if name == NAMES[1]:
        return np.tile(avg, (H, 1))
    if model is None:
        model = fit(y, promo, dates)
    # Recursive forecasts: replace every unavailable lag by the earlier prediction.
    result = np.zeros((len(y) + H, y.shape[1]))
    result[: len(y)] = y
    sparse = (y[-H:] > 0).sum(0) < 4
    with threadpool_limits(limits=2):
        for t in range(len(y), len(result)):
            row = model.predict(
                features(
                    result[t - 28 : t], promo[t - 28 :], dates[t - 28 :], np.array([28])
                )
            )
            result[t] = np.where(sparse, avg, np.maximum(0, row))
    return result[-H:]


def score(actual, predicted):
    err = predicted - actual
    d = float(actual.sum())
    return dict(
        mae=float(abs(err).mean()) if err.size else None,
        wape=float(abs(err).sum() / d) if d else None,
        bias=float(err.sum() / d) if d else None,
        n=int(err.size),
        units=d,
        series=actual.shape[-1],
    )


def scale(pred):
    return np.sqrt(np.maximum(1, pred.mean(0)))


def draws(point, errors, count=96):
    # Sample entire 28-day out-of-fold residual paths. Never sum daily quantiles.
    rng = np.random.default_rng(SEED)
    chosen = rng.integers(0, len(errors), size=(count, point.shape[1]))
    paths = point + errors[chosen].transpose(0, 2, 1) * scale(point)
    return np.maximum(paths, 0)


def evaluate(y, promo, dates, labels, dataset, source, eligible=None):
    begin = time.perf_counter()
    if eligible is None:
        eligible = np.ones(y.shape[1], dtype=bool)
    origins = [len(y) - i * H for i in (5, 4, 3, 1)]
    if origins[0] < 56 or not eligible.any():
        raise ValueError("Insufficient eligible series or dates")
    folds = []
    errors = {m: [] for m in NAMES}
    actuals = []
    forecasts = {m: [] for m in NAMES}
    segments = {"Sparse": (y[origins[0] - H : origins[0]] > 0).sum(0) < 14}
    segments["Regular"] = ~segments["Sparse"]
    for t in origins:
        final = t == origins[-1]
        if final:
            validation = {
                m: score(np.vstack(actuals), np.vstack(forecasts[m])) for m in NAMES
            }
            winner = min(NAMES, key=lambda m: validation[m]["mae"])
            pool = np.vstack(errors[winner])
        actual = y[t : t + H, eligible]
        fold = dict(
            start=str(dates[t].date()),
            end=str(dates[t + H - 1].date()),
            training=[str(dates[0].date()), str(dates[t - 1].date())],
            stage="Holdout" if final else "Validation",
            metrics={},
            segments={},
        )
        actuals.append(actual)
        for m in NAMES:
            pred = predict(m, y[:t], promo, dates)[:, eligible]
            fold["metrics"][m] = score(actual, pred)
            fold["segments"][m] = {
                k: score(actual[:, mask[eligible]], pred[:, mask[eligible]])
                for k, mask in segments.items()
            }
            forecasts[m].append(pred)
            if not final:
                errors[m].append(((actual - pred) / scale(pred)).T)
            elif m == winner:
                bounds = np.quantile(draws(pred, pool), [0.1, 0.9], axis=0)
                coverage = float(((bounds[0] <= actual) & (bounds[1] >= actual)).mean())
                width = float((bounds[1] - bounds[0]).mean())
                i, j = np.unravel_index(abs(actual - pred).argmax(), actual.shape)
                failure = dict(
                    date=str(dates[t + i].date()),
                    series=str(np.array(labels)[eligible][j]),
                    actual=float(actual[i, j]),
                    forecast=float(pred[i, j]),
                )
        folds.append(fold)
    return dict(
        dataset=dataset,
        hash=source,
        seed=SEED,
        config=CONFIG,
        version=VERSION,
        horizon=H,
        eligible=int(eligible.sum()),
        validation=validation,
        winner=winner,
        folds=folds,
        coverage=coverage,
        width=width,
        failure=failure,
        seconds=time.perf_counter() - begin,
    ), pool


def bundle(data):
    """Local trusted cache only. Imports never supply serialized models."""
    dates = pd.date_range(data.dates[0], periods=len(data.y) + H)
    last = len(data.y)
    file = data.path / f"forecast-{VERSION}-{data.meta['hash'][:12]}-{last}.joblib"
    with FileLock(str(file) + ".lock"):
        if file.exists():
            return joblib.load(file)
        y = data.y
        eligible = (y[last - 6 * H : last - 5 * H] > 0).any(0)
        report, errors = evaluate(
            y,
            data.promos,
            dates,
            [f"{i['store']} · {i['name']}" for i in data.items],
            "GTA simulation · CAD",
            data.meta["hash"],
            eligible,
        )
        model = fit(y, data.promos, dates) if report["winner"] == NAMES[2] else None
        point = predict(report["winner"], y, data.promos, dates, model)
        paths = draws(point, errors)
        cache = dict(
            report=report,
            point=point,
            paths=paths,
            errors=errors,
            model=model,
            dates=dates,
        )
        tmp = file.with_suffix(".tmp")
        joblib.dump(cache, tmp, compress=3)
        os.replace(tmp, file)
        return cache
