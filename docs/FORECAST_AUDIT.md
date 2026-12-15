# V2.1 · Forecast integrity review

The forecasting code is unchanged. The [audit program](../meridian/verify_forecasts.py) reconstructs the panels and calls the existing candidates to refit at the original cutoffs. It then independently calculates selector choices, errors, interval bounds and coverage. This is an independent calculation around the original estimators. It is not an independent implementation of scikit-learn.

## Results

All numbers below derive from [the executed audit](../results/v21/forecasts.json) and [the original UK panel results](../results/v2/uci.json).

| Evaluation | Recalculated WAPE | Interpretation |
|---|---:|---|
| UK V1 selected 28-day mean |86.74%| Repeated training-window mean |
| UK nested Global |81.69%| Robust boosting selected using prior dates |
| UK four-week weekday median |78.11%| Exploratory result on the audited window |
| GTA Global |35.31%| Synthetic seed 416 |
| Alternative GTA Global |35.96%| Synthetic seed 718031 |

The audit compared 1,500 UK paths and 1,755 paths on each simulated panel. These include all final methods and the earlier Global path. Archived point and interval files store five decimal places. The comparison allows half a final decimal unit plus floating-point tolerance. Across both outer windows, each panel passed 686 checks of MAE, RMSE, WAPE, signed bias, seasonal MASE, coverage and width over the full sample and demand segments.

## Why the median can mislead a replenishment decision

For November 11 through December 8, 2011 the median forecast totaled **65,446 units** across 2,800 SKU-days. Recorded sales totaled **110,889**. Signed bias was (65,446 − 110,889) / 110,889 = **−40.98%**. Only 1,261 SKU-days were underpredicted. The size of those misses matters.

The 28 largest observed SKU-days, selected after the fact for diagnosis, accounted for 20,978 units. Their forecasts summed to 3,224. That subset alone contributed a net shortfall of 17,754 units, about 39% of the entire signed shortfall. The model uses the middle of four observations for the same weekday. A rare wholesale order can have little influence on that middle value. It remains fully counted in the evaluation. The upper-tail calculation is descriptive and cannot identify a specific buyer or establish why an order occurred.

On a fixed panel WAPE and absolute unit error give identical rankings. A conditional median targets absolute loss. A replenishment decision can instead depend on the value of missed sales, the cost of excess stock, supply lead time and pack size. Under asymmetric costs even an accurate median can systematically leave a buyer short. A low WAPE can coexist with negative bias and large misses. A buyer should inspect bias by item, interval calibration and realized policy outcomes before choosing the forecast. The UK data cannot support an inventory profit calculation because costs and on-hand quantities are missing.

## Chronology, feature availability and uncertainty

- The archived V1 UCI product list was reconstructed using selling days through July 21, 2011. Selection used the original customer-free cleaned Parquet, whose digest was verified before scoring. The workbook was not downloaded again. Top-100 membership, boundary dates and interior zeros follow the original protocol.
- Every training slice ends on the day before its origin. The independent audit checked the actual dates, rankings and per-series overrides. Three earlier 28-day forecasts form each inner comparison. At the second outer origin the first outer outcomes are historical observations.
- Inspect [forecast.py](../meridian/forecast.py) and [research.py](../meridian/research.py). All sales lags and rolling features exclude the target. Recursive forecasts replace unavailable lagged sales with predictions. Calendar and the simulated promotion schedule are known in advance. UK promotion flags are zero. Hidden synthetic demand enters evaluation after training. The poison tests alter future sales and demand identical predictions, choices and intervals. No future outcome use was found in these paths.
- The verifier rebuilds scaled residuals, groups them by demand segment, computes 10th and 90th percentiles separately for each forecast day and truncates below zero. It calculates coverage using inclusive bounds before any display rounding. Research reporting uses full precision. The dashboard and exported forecast facts use the rounded path files. Tested differences are within precision tolerance.
- The audited window already informed candidate design. The second synthetic seed tests variation under the same simulator. Neither establishes performance on a new retailer. Reusing inner dates for selection and calibration can distort coverage.
- Order plan, Replay and policies still use the original operational model. Overview, forecast facts and Forecast lab use research results. The V2.1 correction concerns solver reliability and interpretation, with no new forecasting algorithm.

## Reproduction

With the original trusted clean snapshot available under 'MERIDIAN_HOME/uci/{workbook hash}/clean.parquet', run `python -m meridian.verify_forecasts`. Otherwise follow the [reproduction instructions](DEPLOYMENT.md) to reconstruct UCI in a working copy. The digest check is intentionally strict. A different serialization must be investigated before claiming byte-level reproduction. The bundled application, test suite and published audit outputs do not need the workbook.
