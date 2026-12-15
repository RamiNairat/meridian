# Meridian V2.1 validation · 14 December 2026

These measurements describe V2.1. See [V2.2 validation](VALIDATION-V22.md) for the single-supplier workflow and [the runbook](DEPLOYMENT.md) for reproduction.

## What ran

| Check | Local result | Evidence |
|---|---|---|
| Dependency consistency | Python 3.12.14, pip check clean. A clean Node 22 install resolved 171 packages offline from the lock. The current lock pins a deprecated ESLint version. | [Build](../results/v21/build.txt) |
| Static and build checks | Ruff, ESLint, TypeScript no-emit and Vite production build passed. | [Build](../results/v21/build.txt) |
| Python | **96 passed**, including the 47 original cases. Branch-aware coverage **83%**, against 80% for V2. | [Test output](../results/v21/tests.txt), [per-module coverage](../results/v21/coverage.txt), [V2 coverage](../results/v2/coverage.txt) |
| Solver | Exhaustive small instances, greedy objective floor, coverage wins, nonfinite and infeasible candidates, deadline before and during search, expired work queue, low and high quality incumbents, service weights, zero demand, maximum fill and both audit dates. | [Tests](../tests/test_reliability.py), [audit-date outputs](../results/v21/forced-dates.json) |
| Paired study | Three complete experiments, 64 paired paths each. Rechecked source and demand hashes, weekly budgets, inventory, sales, terminal quantities, cash, paired means and assignment of certificates. All three compare against the archived V2 reference. | [Comparison](../RELIABILITY.md), [weekly ledger](../results/v21/decisions.csv), [raw attempts](../results/v21/runs) |
| Findings | Positive, negative, tied and negligible differences, an interval containing zero, undefined metrics, missing trials and failed admission. A real losing trial exercised the same report function as the full experiments. | [Reporting tests](../tests/test_findings.py), [release checks](../tests/test_release.py), [loss example](../results/v21/loss-example.md) |
| Forecasting | Refit original candidates. Recomputed ranks, cutoffs, paths, bounds and scores. The poison test changes future outcomes without changing the forecast. Both model source files match V2 byte for byte. | [Audit](FORECAST_AUDIT.md), [measurements](../results/v21/forecasts.json) |
| Warehouse | Default publication succeeded. All five exception counts were zero. Separate V2 and V2.1 runs matched at each scale through 5,006,880 daily rows. | [Run](../results/v21/pipeline.json), [manifest](../results/v21/quality.json), [timings](../results/v21/bench.json) |
| Power BI data | Exported eight Parquet files. Reconciled grain, joins, sales, daily stock, delivery and forecast facts using DuckDB. Checked DAX field references, theme structure and the eight file digests. | [Reconciliation](../results/v21/star.json), [independent queries](../tests/test_evidence.py), [Desktop instructions](../bi/README.md) |
| dbt | Built daily_performance and monthly_stores. Grain, limits and reconcile passed. | [Build log](../results/v21/dbt.txt) |
| Browser | Private, read-only and forced-deadline sessions passed on the built client. Read-only import returned HTTP 403. The private CSV reconciled 77 lines to CAD 16,999.48. | [Browser output](../results/v21/browser.txt), [private](../tests/journey.mjs), [read-only](../tests/public.mjs), [zero deadline](../tests/fallback.mjs) |
| Running application | Compared the served index and linked assets with the build. Verified the three forecast datasets and three experiment responses against their JSON, including every paired trial. Reconciled default plan spend to its order lines and diagnostics. | [Local check](../results/v21/live.json) |

## Performance and coverage review

[Measured V2 and V2.1 costs](../BENCHMARKS.md#local-runtime) use separate worker processes on the same host. With a warm disk bundle and 31 distinct budgets, median uncached planning moved from **25.06 to 27.83 ms**, p95 from **46.26 to 54.89 ms**. Additional scoring and validation have a cost. The largest warehouse build moved from **5.904 to 6.045 s** and its worker peak from **775.8 to 768.9 MiB**. The warehouse code is unchanged. These single measurements do not isolate causes or establish a speed trend.

The [earlier concurrent measurement](../results/v21/bench-concurrent.json) overlapped other validation work and showed substantial variability. The main comparison ran after the other jobs finished. An earlier V2 probe stalled while output was piped. The runner now captures child output in temporary storage while sampling memory. The two completed comparisons are retained. The three policy experiments include ordinary host contention, so the operational timeout count can change. The 5-million-row test covers the warehouse. The order benchmark covers 120 store-product lines.

The original six Python test files and all V2 machine results match the backup. Policy coverage increased from 96% to 99% and experiment coverage from 66% to 86%. Evidence rendering fell from 94% to 84% with new optional-output branches. The full measured report is rebuilt and compared in tests. The CLI-only path, partially populated timing tables and some error paths remain outside unit coverage. The benchmark driver and legacy CLI modules have zero unit coverage. Benchmark execution and the independent UK audit ran separately. No application module was excluded from the coverage denominator.

## Scope

The browser checks cover selected WCAG 2.0 and 2.1 A and AA rules. Manual screen-reader testing and native Power BI Desktop validation remain separate. The UK study covers sales only. The synthetic experiments use one path per factor cell and cannot establish performance for a new retailer.
