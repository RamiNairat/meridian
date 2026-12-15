# Data dictionary and decision rules

This page covers the simulated retail environment and the UK sales study. For the separate single-supplier workflow see [Order review](ORDER_REVIEW.md).

## Time and currency

The simulation closes Sunday 2025-08-31. Monday 2025-09-01 is forecast day 0, through 2025-09-28 inclusive. Dates are local calendar labels. Receipts arrive at opening. The 549 dates from 2024-03-01 include pre-launch inactive records. Canadian unit price, landed cost and cash constraints use integer cents. Expected values can include fractional cents and are rounded for display. UK values stay in sterling.

## Source and grain

| Object | One row and key | Definition |
|---|---|---|
| products.parquet → dim_item | Store × SKU, id | Stable zero-based index within a version. SKU identifies a product across stores. Department, supplier, unit price, landed cost, units per pack, lead days and per-line maximum packs per review. |
| daily.parquet → fact_day | id × day | Opening units, receipts, gross sales, same-day returns, closing units, scheduled promotion and active flag. This is a daily ledger, not a basket or invoice. |
| shipments.parquet → fact_order | id × ordered date | One supplier commitment per positive weekly line. Arrival and quantity are known at order time. |
| sales | id × day | Joined product attributes and daily facts with net units, revenue and gross margin. |
| exceptions | Violating id × date | Unmatched keys or receipts, negative balances, invalid packs, broken daily conservation or broken carry-forward. A published snapshot requires zero rows. |
| replay_only.npy | Date index × id | Realized latent draws for the simulator only. Absent from SQL, feature matrices, exports and forecast endpoints. |
| forecast-*.joblib | Dataset × cutoff × code version | Trusted local model, validation residuals, metrics, daily points and paths. Never deserialize an upload. |
| UCI clean.parquet | Workbook hash × source_row | Product code, timestamp, signed quantity and line pence. The endpoint does not accept workbooks. |
| UK daily view | SKU × calendar day | Positive units, returned units, net pence. The model panel fills interior missing dates with zero gross sales. |
| CSV raw.csv / typed.parquet | File and mapping digest × source_row | Valid input bytes and typed sales ledger. Ephemeral dim_item uses store and SKU. fact_line uses the source row. sales joins both for analytics. |
| ledger.json | Local workspace | Last good dataset plus up to 50 recent attempts, hashes, times, row counts, outcomes and first 25 errors per run. |
| Saved plan | Version × cutoff × scenario × run | Browser-local copy of order lines, costs, policy parameters, model and solver status. Explicit save retains the snapshot across reloads. |

The seed is 416. The generator uses fixed weekday multipliers, item-specific annual seasonality, a recurring known promotion with a 1.72 rate multiplier, slow sellers and a later product launch. Weekly historical replenishment is noisy and occasionally disrupted. Simulated same-day returns are binomial at 1.4% of fulfilled units. Closing = opening + receipts − sold + returned. Opening equals yesterday’s closing. A stockout truncates sales, so a forecast fitted to sales may understate unmet demand.

Every run manifest includes the Parquet SHA-256 hashes, row count and unique run ID. An exclusive file lock guards materialization in a temporary directory. The folder becomes visible through an atomic rename. Forecast bundles are replaced atomically and the API reads the published database in read-only mode. Budget edits reuse the existing model.

## Sales CSV

Use [the template](../samples/sales.csv) or [alternate headers](../samples/mapped.csv). The [malformed sample](../samples/invalid.csv) exercises four distinct errors. Supply UTF-8, comma-delimited, up to 1 MB and 20,000 lines of data. Choose five different column mappings. Never include customer data, credentials or personal identifiers, even in unused fields. Accepted original input is preserved locally.

| Column | Meaning |
|---|---|
| date | YYYY-MM-DD in 2000–2099 |
| store, sku | 1–60 characters each. Start with a letter, digit or underscore. Spaces and common punctuation allowed after that. |
| units | Nonzero integer from −99,999 to 99,999. Negative quantities are returns. |
| price | Positive unit price in CAD below 10,000 with at most two decimal places. |

Preview comes before commit. Errors identify source lines. A rejected batch leaves the active data unchanged. An identical accepted file and mapping reuses the same dataset. A different file replaces the active selection as its own snapshot. No costs or stock are imputed. After a series spans at least 28 dates through the file endpoint, its daily sales forecast is gross units over the last 28 calendar dates divided by 28. That constant applies to each of the next 28 dates. Missing dates are assumed to be zero. This simple upload forecast has no holdout claim.

## UK observed sales

The adapter reads only invoice number, stock code, quantity, invoice date and price. No invoice ID or customer ID enters the curated output. C-prefixed invoices and negative quantities are returns. Repeated identical lines are retained. Missing invoice, product or date, codes outside five digits plus up to two letters, nonpositive prices, and invalid quantities are mutually exclusive exclusions in that order. The product-code pattern is a heuristic. A missing customer or description does not invalidate a keyed sale. Signed line amounts round half up to whole pence.

Reconciliation includes both endpoint dates. Modeling drops both as potentially partial, regardless of the invoice times. Zero dates could represent closures or missing reporting. Qualification uses only dates through 2011-07-21. Rank products with at least 45 positive-sales days by selling-day count, retaining 100 with stable code order for ties. Each product is pooled across locations. No store, inventory, lead time, profit or lost sales are inferred.

## Forecast protocol

Three expanding origins use 28-day validation windows. The next 28 days separate validation from the last 28-day holdout and allow as-of replay. The holdout refit can use this intervening history. For the GTA cohort require a positive sale during the 28 dates before the first validation origin. All methods share the scored cells. Sparse reporting segments have fewer than 14 selling days in that same prior window.

Weekday naïve repeats the final seven observations. The mean repeats the prior 28-day average. Pooled histogram boosting fits fresh trees per fold with lags 1, 7, 14, 21 and 28, shifted 7- and 28-day means, weekday, month, day of year and scheduled promotion. UK promotion flags are zero. Predictions replace unavailable observations at every recursive step. Predictions are floored at zero. Fewer than four selling days in the latest 28 triggers a mean fallback for boosting, including zero for no sales. This conservative cold start can miss launches.

Minimum pooled validation MAE wins. The default tie order favours the simpler methods. The selected method is refit through the final historical date for planning. The workbook and simulation have independent winners. Reported errors target observed gross units.

- **MAE** is the mean absolute error per series-day. **WAPE** is summed absolute error divided by summed actuals. **Bias** is summed prediction minus actual divided by summed actuals. Ratios with zero denominators are unavailable.
- **Interval coverage** is the share of actuals inside the inclusive 10th–90th percentile band. Width is mean upper minus lower in units. Sample 96 whole validation residual paths per series with replacement. Divide each historical error path by the square root of its mean forecast floored at one, then restore scale at the new forecast and floor demand at zero. This preserves within-path dependence. It pools heterogeneous products and ignores cross-series shocks. Clipping can lift simulated means above point forecasts.
- **Net units** equal gross sold less returned. **Revenue** equals net units × unit price. **Gross margin** equals net units × (unit price − cost). The sales view compares two adjacent 28-day periods ending at source freshness.

## Planning and replay

For lead L and weekly review, evaluate days 0 through L+6. In each no-order path, let B be starting stock plus cumulative firm receipts less cumulative demand. Cumulative lost units are the running maximum of max(−B, 0). Subtract losses through L−1 to isolate avoidable loss. The stock target is the rounded-up service quantile of cumulative demand. Requested units use the same higher empirical quantile of avoidable loss, rounded up. Divide by pack size and round up again. This correctly handles a receipt arriving after a shortage. The quantile bounds requests and does not guarantee the achieved service level.

For q new units arriving on L, incremental cumulative sold equals min(q, cumulative avoidable loss). Additional closing stock is q minus those sales. **Contribution** is fulfilled sales × unit margin less unit-night holding charges. Ending inventory and outstanding orders retain landed cost. Acquisition cost is expensed once on sales. Budget independently limits cash paid for all packs. **Incremental contribution** subtracts the no-new-order result. **Unit fill** divides expected fulfilled units by expected demand. **Stockout risk** is the fraction of paths with any lost units. A shortage on one day can coexist with a high fill rate.

[Worked replenishment example](../RESULTS.md#worked-line--graph-notebook-at-queen-west) uses 88 units on hand and no inbound at Queen West. Northline's added four days move delivery from September 6 to September 10. The 16-day target is 236 units. Avoidable need is 107, giving 14 packs of eight before a seven-pack supply cap. Cash funds six at CAD 100.56 each. The line costs CAD 603.36 and adds CAD 284.97 expected contribution.

Replay freezes the fit at the first eligible Monday and refreshes lag features weekly from each policy’s sales. Shared starting commitments come only from orders placed before the chosen date. After that, policies maintain private inventory and pipelines, omit returns, and reset the same weekly cash allowance. The simulator reveals daily demand only after decisions. Remaining inventory and firm pipeline offset a terminal reserve of seven days of initial trailing sales. Apply a penalty of 10% of unit margin to any reserve deficit. Holding sensitivity reprices fixed paths by an additional 2¢ per night. The five windows overlap.

Price sensitivity fixes the approved packs and uses the same demand paths. During the seven days starting at expected delivery, multiply demand by (marked price ÷ original price) raised to an assumed elasticity of −0.5, −1 or −2. The simulated contribution change includes stock constraints and unit-night charges. These assumptions have no causal interpretation.
