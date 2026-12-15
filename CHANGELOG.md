# Meridian release history

## V2.2 · 15 December 2026

- Review one unplaced basket against a cash limit. The worked example and private file preview share a stateless adapter and the preserved V2.1 order engine.
- Inspect receipt timing, selling history, quantities, assumptions and reasons. Compare the draft, greedy and constrained order. Check an edit, print the summary, export every line and record the final choice locally.
- Added independent reconciliation, exhaustive fixtures and a [paired synthetic study](results/v22/EVALUATION.md). See [validation and limitations](docs/VALIDATION-V22.md). No new package dependencies.
- The local launcher uses port 8742 by default to coexist with the earlier release.

## V2.1 · 14 December 2026

- Validated every candidate against pack, supply, integrality and cash constraints. The decision engine retains greedy, stock coverage and any valid incumbent, with the active objective applied consistently. Feasible fallbacks carry a warning and per-review diagnostics.
- Separated operational deadlines from research limits. Preserved every experiment attempt under a unique ID. Only a complete certified run of the reference design can update the strict result.
- Replaced fixed interpretations with shared paired statistics and text. Added practical scale, time, fill, sign rates, uncertainty and explicit missing measurements. Policy lab exposes all three experiments and the four reviews per path.
- Rechecked the original forecasts, selection, chronology, errors and intervals. Documented the UK median’s underforecast. Forecasting algorithms and the operational forecast remain unchanged.
- Extended the original suite with deterministic audit-date failures, solver edge cases, browser warnings and independent reconciliation. The benchmark runner now captures native output in temporary storage to avoid blocking a child process behind a full pipe.
- Preserved [V2 results](results/v2). Added [V2.1 evidence](results/v21), [validation](docs/VALIDATION.md), [reliability](RELIABILITY.md) and [forecast review](docs/FORECAST_AUDIT.md). No new runtime dependencies.

## V2

The [original results](RESULTS.md) and [V2 benchmarks](results/v2) provide the comparison baseline.

| Area | V1 | V2 | Verification |
|---|---|---|---|
| Scenario banner | Difference in gains over changing baselines | Difference in total contribution with horizon warning | Independent path walk and Chrome cost-slider regression |
| Forecasts | Naïve, 28-day mean, pooled boosting | 11 candidates plus three selection rules, two outer windows, extra simulated seed | Reconstructed UK ranking and poisoned future test |
| Diagnostics | MAE, WAPE, signed bias and pooled band | RMSE, seasonal MASE, scaled-series count, coverage, width, timing by method, group and product inspection | Path hashes, metric fixtures, BI error checks |
| Sales censoring | Hidden simulation restricted to replay | Post-fit observed versus latent study | Volume reconciliation on two seeds |
| Planning | Cover and exact | Adds density greedy, proportional and service-weighted exact with maximum-fill test | Enumeration, randomized properties and cost checks |
| Replay | Two policies on overlapping windows | Four policies, plus paired trials across six factors | Five audit differences and 64 generated paths |
| Warehouse | Versioned DuckDB and Parquet | Typed staging, analytical views, five QA checks, receipts and totals reconciliation | Manifest, failure recovery and dbt tests |
| CSV | Isolated snapshots | Later-batch append, immutable history, row errors and duplicate handling | API and browser append tests |
| Workspaces | Four views | Adds Overview, Forecast lab and Policy lab while keeping the original controls | Five viewport sizes, keyboard inspection, axe and console checks |
| Integration | Smaller sales export | Four dimensions and four facts, DAX, theme, relationships and report design | DuckDB read-back and field checks, Desktop pending |
| Operations | Local server and basic CI | JSON events, publication history, recovery pointer, health, container recipe and extended CI | Local clean install plus two server modes |
| Tests | 19 Python cases | 47 Python cases plus expanded browser journeys | 80% branch-aware coverage |

The original forecasting policy remains available for decision comparisons. Research challengers drive the new historical analytics. A change to the live policy would require a separate paired experiment to isolate forecast effects. The new comparisons take additional computation. Consult [runtime measurements](BENCHMARKS.md) before claiming a speed improvement.
