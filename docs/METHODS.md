# Forecasts and replenishment decisions

This page covers the simulated retail environment and the UK sales study. For the separate single-supplier workflow see [Order review](ORDER_REVIEW.md).

The [benchmark tables](../BENCHMARKS.md) come directly from the recorded outputs. All orders, costs, shortages, margins and supplier events belong to the GTA simulation. The historical UK experiment measures unit sales only.

## Information available at a forecast origin

Each forecast starts before trading on day t. Model inputs end at t−1 except for the calendar and the scheduled GTA promotion flag. Forecasts cover 28 dates without revealing intervening sales. The original and robust boosters recursively insert their previous predictions into the lag buffer. A wholesale order on day t remains an evaluation target, even if surprising.

- GTA has a complete calendar and 120 store-product pairs. Select the 117 pairs with positive sales during the 28 days immediately preceding the first inner window. The three late launches remain in operational planning. The second simulation uses seed 718031 and the same generator. It checks sensitivity to draws within this generator.
- The UK study uses [Daqing Chen, Online Retail, 2015](https://doi.org/10.24432/C5BW33), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derived results aggregate sales by date and normalized stock code. V2 reconciled V1's cleaned Parquet to the archived workbook audit and product list. The workbook and customer identifiers are excluded from distribution. Out of 541,909 original rows, 527,725 sales and 8,704 returns survived the key, merchandise-code, date, quantity and positive-price checks. Cancellations use negative quantities. Duplicate-looking lines remain because identical transactions are possible. Gaps between the first and last date become zero sales, including 69 interior zero dates. Both boundary dates are excluded. Gaps could reflect closures or missing reporting.
- Freeze the top 100 UK products by positive selling days through 21 July 2011, minimum 45 days. Use a stable tie order. The panel predicts gross positive units. It is biased toward established products. Wholesale transactions stay in the data. Promotions and availability are unknown.

## Candidate models

| Candidate | Mechanism | Expected weakness |
|---|---|---|
| Weekday naïve | Repeat the last seven days | One anomalous week propagates |
| 14 and 28 day means | Repeat the unconditional window average | Blurs weekday effects |
| Weekday mean and median | Four values on the same weekday, held fixed across the horizon | Four observations give a noisy estimate. The median can understate volume. |
| Weekday EWMA | Eight same-weekday observations with weights proportional to 0.7 raised to weeks of age | Finite memory, sensitive to recent extremes |
| Damped Holt | Recursive level and trend with α 0.18, β 0.04 and damping 0.85 | No explicit seasonality |
| SBA | Smooth positive sizes and inter-arrival gaps separately at 0.15, multiply their ratio by 0.925 | Stable demand assumption between events |
| Pooled boosting | Histogram trees with squared error, panel pooling and sparse-series mean fallback | Large orders dominate squared loss |
| Robust boosting | Histogram trees with absolute error and added distributional features | Conditional medians can miss aggregate demand |
| Robust blend | Equal mix of robust boosting, weekday median and 28-day mean | Fixed weights hedge model error but may dilute a strong individual forecast |

Features include lags 1, 7, 14, 21 and 28, means over 7 and 28 days, day of week, month, day of year and known promo. Robust inputs add rolling median, standard deviation, zero frequency, same-weekday summaries, weekday-to-level ratio, maximum-to-level ratio and log of the last sale plus one. Trees can interact these inputs. The learner pools products without customer identity or future product totals. Both use 65 iterations, 18 leaves at most, learning rate 0.09, L2 of 3, seed 416 and no random early-stopping split. The blend was evaluated as a candidate without fitting weights to test outcomes.

## Selection, calibration and testing

Five contiguous, nonoverlapping 28-day windows follow expanding histories. At window four, rank methods using windows one through three. At window five, roll forward and use windows two through four. The second outer window can use results from the first because that month has elapsed. Only dates before the relevant outer origin inform selection. Model families were developed with knowledge of the original audit. The protocol cannot undo that exposure.

1. Global selects lowest mean absolute unit error across all inner series-days. Identical denominators make this ranking equivalent to aggregate WAPE when there is positive volume.
2. Segment reclassifies at the outer origin using the preceding 84 days. Fewer than half positive days means intermittent. Otherwise standard deviation above the mean means volatile. The rest are regular. At least five series are needed to override the global choice.
3. SKU starts from the segment choice. A series needs at least 12 positive days and a strictly greater than 5% inner MAE reduction to switch. Thresholds are heuristics. The final panel did not establish a consistent benefit from granular selection.
4. For each method and eligible item, scale observed minus predicted errors by the square root of the larger of one and that item's mean forecast for its 28-day path. Pool the three inner paths per series within group. Take empirical 10th and 90th percentiles at each horizon, rescale to the new path and clamp below zero. For selectors use the chosen candidate's corresponding historical paths. Selection and calibration reuse inner dates, so coverage must be measured out of sample. Nominal 80% intervals have no distribution-free guarantee.

The order engine and original Models tab preserve the V1 selection and residual sampling procedure to isolate policy changes. Their three validation windows end before the earliest replay. The last 28 days are the archived evaluation and there is a 28-day gap between validation and that evaluation. The live plan refits through August 31. It samples 96 intact scaled residual paths per line with seed 416 from the pooled out-of-fold library. It does not preserve cross-product dependence. Forecast lab, Overview and FactForecast use the new research outputs. Changing a research selector has no effect on open purchase lines.

## Metric contracts

Let e be forecast minus gross observed sales for one series-day. MAE averages |e| and RMSE is the square root of mean e². WAPE divides summed |e| by summed actuals. Signed bias divides summed e by summed actuals. Positive bias means overforecast. Zero total volume returns a missing ratio. MASE averages absolute errors normalized by each series' training mean absolute difference at lag seven. Drop zero-scale series only from MASE and report their eligible count. Coverage counts observations inside or on both bounds. Width averages upper minus lower. Times separate fitting and prediction, including blend dependencies. Online smoothing work runs inside prediction. Times near zero may round to zero.

After forecasting, compare the fixed prediction to both gross sales and uncensored demand in the evaluation-only array. The original GTA cohort lost 690 of 20,149 possible units over 121 item-days. A lower latent WAPE can partly reflect its larger denominator. Depletion in Overview includes exact sell-through, while a lost unit requires demand exceeding supply. They answer different questions.

## Decision economics

A line is one product in one store. Its protection period is lead time L plus seven days. Known receipts enter before sales. Demand that cannot be served is lost. An order arrives at opening on day L. On each sampled path, let A(t) denote cumulative shortages on the no-order path after arrival, excluding early losses. For q newly ordered units, extra sales through t equal min(q, A(t)). The ending unsold balance of the new order is q minus those extra sales.

**Incremental contribution** equals unit margin times expected extra sales minus the nightly holding charge times expected additional unit-nights. The no-order path has its own sales and holding costs. Total expected contribution adds that baseline back. The independent check in `checks.py` instead loops through receipts, demand, sales and nightly closing stocks. It reproduced the 2¢ to 4¢ comparison at CAD −566.98. Comparing increments alone missed a change in baseline carrying costs. Delay changes also change the horizon, so those totals require caution.

Quantile qₛ of post-arrival shortage determines the requested units using the higher empirical order statistic. Round up to complete packs and limit by supplier cap. Allowed packs range from zero to this bound. Cash cost uses integer cents. Across lines constrain total purchases to the weekly budget. The request quantile affects admissible orders. It cannot guarantee service when demand precedes arrival or budget binds.

| Policy | Choice |
|---|---|
| Cover | Prioritize the fewest days of stock including inbound, buying affordable profitable packs |
| Proportional | Fund a common fraction of capped requests, floor to packs, then make one affordable largest-remainder pass. No profit screen. |
| Greedy | Rank positive marginal contribution per cent of landed cost, skip unaffordable packs, break ties by line then pack |
| Exact | Maximize total expected incremental value under the shared cash constraint |

With nonnegative margin and holding rates, the next pack can sell no more and sit no less than the preceding pack. Thus marginal values are nonincreasing. A subset of k packs is dominated by the first k on its line. The solver can treat positive marginal packs as binary items then recover line quantities by count. A fractional density relaxation gives a dual upper bound. A greedy feasible lower bound shrinks the unresolved set by reduced cost. Solve that core by integer-capacity dynamic programming after dividing costs by their greatest common divisor. A large core can fall back to SciPy MILP on a persistent worker. Before search, score zero, greedy and cover on the active objective. A service-weighted or maximum-fill solve also considers the monetary greedy and cover orders. Validate finite, integral pack counts, line requests, supply caps and spend. A returned MILP vector must be within 1e−7 of binary values. Reconstruct prefix counts and reprice them before comparison. Keep the highest verified objective. Require a successful certificate at that value before showing Optimal. A fallback can match a certified plan by chance.

The interactive deadline defaults to three seconds per solve and includes the worker queue. Research defaults to thirty. Candidate checks and request setup add latency. Native work already in progress can continue after the caller has stopped waiting. A gap refers to a solver incumbent. Replacing it with a heuristic does not transfer its reported gap. [Weekly decisions](../results/v21/decisions.csv) record both solver and selected-plan gaps.

### Service and risk

Policy lab solves for contribution plus λ times additional expected units served. λ ranges from CAD 0 to 64 per unit. The cash limit and reported contribution exclude that preference value. Fill equals one minus expected lost units over expected requested demand. Risk averages the per-line probability of at least one shortage. The separate maximum-fill solve establishes an upper limit within the current capped requests. A witnessed plan establishes feasibility. An optimal upper limit below target establishes infeasibility. Otherwise the result is unproven, or undefined for no demand. The chart samples supported trade-offs. Discrete packs can yield repeats and unsupported Pareto points. The threshold tests feasibility only. Select a weight and inspect its achieved fill before applying.

### Multi-period experiment

Each 28-day simulation has four weekly decisions. Procedures share starting balances, open shipments, supplier terms, budget, hidden path, forecast rule and terminal accounting. Each learns from its own realized sales between reviews. Freeze the common predictor and residual pool using the original demo through July 6. Separate seeds create alternative histories, unit economics and demand. Apply mean-one lognormal shocks with randomized rounding to future latent quantities. Rescale opening stock only. Returns are excluded from these replays. Unspent money expires weekly.

Ending and pending inventory retain cost. Charge COGS on sales, nightly holding on closing inventory and a terminal reserve of 10% of margin on any shortage against seven days of pre-replay average sales, allowing for pending stock. The sensitivity line increases holding by 2¢ at fixed orders. These are assumed economics. A weekly optimum can lose across four weeks because lumpy purchases, future cash constraints, forecast error, censored feedback and the terminal adjustment change future state.

The historical Mondays overlap and are descriptive. The factorial experiment uses seeds 93200–93263 and the levels in [experiment.json](../experiment.json). Pair policies within each generated path. Report mean pathwise differences and mean ± t₀.₉₇₅,₆₃ × sample SD / √64. One draw per cell mixes cell heterogeneity and Monte Carlo variation. Treat intervals as approximate summaries for this design. Confidence does not extend to another retailer. No multiplicity adjustment or causal claim. A stronger next study would pre-register service and profit objectives, repeat each cell with many independent seeds, evaluate on a later untouched retailer panel and investigate correlated errors.

### Interpreting the report

Only four-review paths complete for every policy enter paired comparisons. A missing metric drops just that pair. Differences use optimizer minus comparator. Relative size divides the mean difference by the absolute mean of matched comparator values. Standardized effect divides by the paired sample standard deviation. Undefined ratios and unavailable intervals display a dash. The paired t calculation uses the available pair count minus one degree of freedom. A zero variance gives a degenerate descriptive interval. The 0.1% screen is illustrative. A buyer needs local service costs, operating overhead and a decision threshold.

[Strict, operational and stress results](../RELIABILITY.md) reuse the same demand paths. Their time limits differ. Deadline-driven fallbacks depend on host load. The controlled stress schedule gives the first two reviews zero search time across every path. The two single-date failure cases are separate regressions. Only a complete, certified reference design may update the strict benchmark.
