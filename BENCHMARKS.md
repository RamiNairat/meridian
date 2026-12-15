# Meridian V2.1 · Measured results

All currency here is simulated CAD. UK metrics use recorded unit sales. Evidence comes from [V2.1](results/v21) and the [archived baseline](results/v2). See [methods](docs/METHODS.md) for cutoffs and definitions.

## Holding cost regression

Moving from 2¢ to 4¢ changes contribution by CAD -566.97919. The old comparison returned -115.53560. Each row below independently rolls stock forward on 96 paths. A delay changes the protection dates.

|Budget|Delay|Holding|Total|No order|Increment|Fill|
|---|---:|---:|---:|---:|---:|---:|
|15000.0|0|2|40090.46|30046.28|10044.18|80.74%|
|15000.0|0|4|39523.48|29594.84|9928.64|80.58%|
|15000.0|4|2|40799.45|30116.20|10683.25|74.82%|
|17000.0|4|2|41749.50|30116.20|11633.30|76.67%|

## Forecast study

V1 used weekday naïve, 28-day mean and pooled boosting. Model selection uses earlier dates. The audited final UK period is exploratory. Nominal interval coverage is 80%.

The two WAPE columns show consecutive 28-day outer windows. Other quality columns refer to the second. Fit and inference are mean milliseconds per full panel across all five origins. A dash means undefined or a selector reused predictions.

### UCI Online Retail · observed

100 series. Outer starts 2011-10-14 and 2011-11-11. Selected Robust boosting then Robust boosting. Evaluation took 1.92 s.

|Method|WAPE 1|WAPE 2|MAE|RMSE|MASE|Scaled N|Bias|Hit|Width|Fit ms|Infer ms|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Weekday naïve|103.56%|105.72%|41.87|127.94|1.15|100|4.67%|82.54%|82.26|0.000|0.033|
|28-day mean|106.05%|86.74%|34.35|93.47|0.98|100|-15.44%|81.79%|63.53|0.000|0.052|
|Weekday mean|103.93%|86.71%|34.34|98.77|0.98|100|-15.44%|80.50%|63.97|0.000|0.031|
|Weekday median|85.66%|78.11%|30.93|97.36|0.90|100|-40.98%|80.79%|62.23|0.000|0.115|
|14-day mean|107.18%|94.75%|37.52|94.11|1.04|100|1.94%|82.32%|72.18|0.000|0.015|
|Weekday EWMA|98.61%|85.98%|34.05|97.95|0.97|100|-10.49%|80.54%|64.80|0.000|0.087|
|Damped Holt|107.46%|105.08%|41.62|99.51|1.14|100|19.59%|82.89%|79.70|0.000|1.319|
|SBA|104.11%|93.11%|36.88|94.02|1.04|100|-1.59%|81.61%|69.79|0.000|2.821|
|Pooled boosting|83.43%|110.19%|43.64|107.99|1.17|100|35.85%|82.82%|79.54|109.129|30.802|
|Robust boosting|82.37%|81.69%|32.35|99.09|0.96|100|-29.11%|69.57%|79.11|192.602|28.293|
|Robust blend|88.16%|79.55%|31.50|95.04|0.92|100|-28.51%|80.68%|65.73|192.603|28.476|
|Global|82.37%|81.69%|32.35|99.09|0.96|100|-29.11%|69.57%|79.11|—|—|
|Segment|82.37%|81.69%|32.35|99.09|0.96|100|-29.11%|69.57%|79.11|—|—|
|SKU|83.91%|82.25%|32.58|99.70|0.95|100|-27.47%|70.04%|75.34|—|—|

|Group|Series|Global WAPE|Segment WAPE|SKU WAPE|Global bias|Global hit|
|---|---:|---:|---:|---:|---:|---:|
|Intermittent|4|127.90%|127.90%|108.38%|-64.83%|77.68%|
|Regular|3|63.57%|63.57%|63.57%|-26.78%|66.67%|
|Volatile|93|81.76%|81.76%|82.57%|-28.79%|69.32%|

### GTA · original simulation

117 series. Outer starts 2025-07-07 and 2025-08-04. Selected Robust boosting then Robust boosting. Evaluation took 2.78 s.

|Method|WAPE 1|WAPE 2|MAE|RMSE|MASE|Scaled N|Bias|Hit|Width|Fit ms|Infer ms|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Weekday naïve|53.22%|51.12%|3.04|4.24|0.98|117|-1.95%|78.72%|8.83|0.001|0.046|
|28-day mean|42.48%|40.38%|2.40|3.34|0.78|117|-4.41%|76.71%|6.64|0.000|0.051|
|Weekday mean|42.43%|40.42%|2.40|3.28|0.78|117|-4.41%|77.84%|7.15|0.000|0.029|
|Weekday median|42.49%|40.31%|2.39|3.30|0.78|117|-7.38%|78.02%|7.27|0.000|0.148|
|14-day mean|43.44%|41.20%|2.45|3.39|0.80|117|-2.79%|78.30%|6.93|0.000|0.021|
|Weekday EWMA|41.78%|39.36%|2.34|3.21|0.77|117|-4.09%|78.17%|7.06|0.000|0.106|
|Damped Holt|46.67%|43.10%|2.56|3.54|0.83|117|3.86%|78.11%|7.15|0.000|1.967|
|SBA|43.95%|41.29%|2.45|3.43|0.80|117|-5.80%|77.44%|6.92|0.000|4.912|
|Pooled boosting|37.31%|35.72%|2.12|2.87|0.73|117|-0.14%|77.90%|6.26|153.709|31.822|
|Robust boosting|37.13%|35.31%|2.10|2.88|0.68|117|-5.84%|78.42%|6.30|303.952|29.346|
|Robust blend|38.72%|36.98%|2.20|3.02|0.72|117|-5.88%|77.11%|6.47|303.953|29.559|
|Global|37.13%|35.31%|2.10|2.88|0.68|117|-5.84%|78.42%|6.30|—|—|
|Segment|37.15%|35.40%|2.10|2.88|0.69|117|-5.49%|78.60%|6.32|—|—|
|SKU|36.92%|35.39%|2.10|2.87|0.69|117|-5.45%|77.41%|6.24|—|—|

|Group|Series|Global WAPE|Segment WAPE|SKU WAPE|Global bias|Global hit|
|---|---:|---:|---:|---:|---:|---:|
|Intermittent|11|97.47%|112.50%|109.52%|-86.15%|81.17%|
|Regular|105|34.84%|34.84%|34.86%|-5.25%|78.47%|
|Volatile|1|94.82%|94.82%|87.16%|-80.71%|42.86%|

Seed 416. Of 20,149 latent units, 19,459 sold. 690 units were lost over 121 item-days. Global WAPE changes from 35.31% on sales to 32.82% on latent demand. The denominators refer to different targets.

### GTA · alternative seed

117 series. Outer starts 2025-07-07 and 2025-08-04. Selected Robust boosting then Robust boosting. Evaluation took 2.80 s.

|Method|WAPE 1|WAPE 2|MAE|RMSE|MASE|Scaled N|Bias|Hit|Width|Fit ms|Infer ms|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Weekday naïve|51.79%|53.13%|2.88|3.95|0.97|117|1.79%|80.49%|8.72|0.000|0.039|
|28-day mean|42.34%|40.68%|2.20|3.04|0.76|117|-1.81%|77.56%|6.50|0.000|0.047|
|Weekday mean|43.39%|41.54%|2.25|3.07|0.77|117|-1.81%|79.91%|7.05|0.000|0.036|
|Weekday median|43.67%|42.00%|2.27|3.10|0.77|117|-4.04%|80.10%|7.19|0.000|0.126|
|14-day mean|42.58%|42.22%|2.28|3.14|0.78|117|0.22%|78.08%|6.74|0.000|0.015|
|Weekday EWMA|42.08%|40.59%|2.20|3.00|0.75|117|-1.29%|78.45%|6.89|0.000|0.094|
|Damped Holt|44.75%|45.03%|2.44|3.33|0.83|117|6.87%|77.41%|7.13|0.000|1.994|
|SBA|42.63%|42.08%|2.28|3.16|0.78|117|-2.20%|77.66%|6.76|0.000|4.986|
|Pooled boosting|37.13%|36.55%|1.98|2.66|0.70|117|3.28%|78.27%|6.22|157.281|33.777|
|Robust boosting|37.41%|35.96%|1.95|2.66|0.66|117|-3.47%|79.33%|6.23|311.886|30.410|
|Robust blend|39.14%|37.65%|2.04|2.79|0.70|117|-3.11%|79.40%|6.47|311.886|30.595|
|Global|37.41%|35.96%|1.95|2.66|0.66|117|-3.47%|79.33%|6.23|—|—|
|Segment|37.37%|36.05%|1.95|2.66|0.67|117|-3.25%|80.46%|6.26|—|—|
|SKU|37.32%|36.10%|1.95|2.67|0.67|117|-3.36%|79.18%|6.19|—|—|

|Group|Series|Global WAPE|Segment WAPE|SKU WAPE|Global bias|Global hit|
|---|---:|---:|---:|---:|---:|---:|
|Intermittent|10|105.98%|124.71%|124.71%|-70.99%|73.21%|
|Regular|105|35.49%|35.49%|35.53%|-3.03%|80.27%|
|Volatile|2|103.20%|103.20%|104.88%|-61.48%|60.71%|

Seed 718031. Of 18,388 latent units, 17,727 sold. 661 units were lost over 117 item-days. Global WAPE changes from 35.96% on sales to 33.37% on latent demand. The denominators refer to different targets.

## Realized policy performance in simulation

### V2 overlapping historical starts

The five starts reuse synthetic weeks. No interval or significance test uses them.

|Monday|Cover|Proportional|Greedy|Optimizer|Optimizer − greedy|
|---|---:|---:|---:|---:|---:|
|2025-07-07|62032.01|64295.47|70622.32|70634.44|12.12|
|2025-07-14|62896.63|64972.75|71683.13|71661.37|-21.76|
|2025-07-21|62709.77|64684.79|71979.90|72001.22|21.32|
|2025-07-28|62999.42|64443.07|71279.45|71297.20|17.75|
|2025-08-04|61789.00|64115.10|71100.84|71143.58|42.74|

## Paired simulation experiments

Archived V2 optimizer − greedy mean CAD 18.366 from results/v2/experiment.json. The new measurements reuse these same simulated paths.

Source [experiment.json](results/v21/experiment.json)

### Research · simulated outcomes

64 of 64 complete synthetic trials. 256 of 256 recorded reviews certified, 0 fallbacks. Optimizer mean was higher by CAD 18.3658. Relative difference +0.0272%. Approximate paired 95% interval CAD +5.593 to +31.138. The interval excludes zero. The observed magnitude is small under the illustrative 0.1% screen. Wins 46, ties 0, losses 18. Fill difference -0.0477 pp (64 pairs). Compute time difference +787.9601 ms (64 pairs).

Solver success 100.00% · fallback frequency 0.00% · total runtime 397.08 s.

|Policy|Contribution CAD|Fill|Spend CAD|Lost|Closing|Inbound|ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|rule|58596.43|51.508%|59973.60|9158.36|599.45|484.91|1041.72|
|greedy|67445.14|51.820%|59972.60|9098.34|384.12|594.53|1031.17|
|proportional|60260.77|52.708%|59972.74|8936.20|227.70|637.56|1032.22|
|optimized|67463.51|51.772%|59998.33|9107.27|382.11|594.31|1819.13|

|Optimizer minus|Metric|Pairs|Mean|Median|95% lower|95% upper|Relative|Mean / SD|Positive|Tie|Negative|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|greedy|CAD|64|18.366|14.640|5.593|31.138|0.0272%|0.359|71.88%|0.00%|28.12%|
|greedy|Fill pp|64|-0.048|-0.054|-0.068|-0.027|-0.0921%|-0.588|25.00%|1.56%|73.44%|
|greedy|Lost units|64|8.922|11.000|5.055|12.789|0.0981%|0.576|73.44%|1.56%|25.00%|
|greedy|Runtime ms|64|787.960|264.602|406.006|1169.914|76.4143%|0.515|98.44%|0.00%|1.56%|
|rule|CAD|64|8867.078|8899.200|8400.073|9334.082|15.1325%|4.743|100.00%|0.00%|0.00%|
|rule|Fill pp|64|0.264|0.461|-0.251|0.778|0.5118%|0.128|59.38%|0.00%|40.62%|
|rule|Lost units|64|-51.094|-88.500|-148.846|46.659|-0.5579%|-0.131|40.62%|0.00%|59.38%|
|rule|Runtime ms|64|777.405|240.441|389.649|1165.161|74.6268%|0.501|96.88%|0.00%|3.12%|
|proportional|CAD|64|7202.737|7265.880|6727.767|7677.707|11.9526%|3.788|100.00%|0.00%|0.00%|
|proportional|Fill pp|64|-0.936|-1.116|-1.442|-0.431|-1.7767%|-0.463|31.25%|0.00%|68.75%|
|proportional|Lost units|64|171.062|201.000|75.842|266.283|1.9143%|0.449|68.75%|0.00%|31.25%|
|proportional|Runtime ms|64|786.914|237.059|405.466|1168.361|76.2354%|0.515|100.00%|0.00%|0.00%|

Only complete trials enter the paired comparisons. Missing metrics are excluded pairwise. Rates are proportions of observed pairs. Positive contribution means a win, positive lost units or elapsed time means more loss or slower execution. Relative difference divides the mean delta by the absolute comparator mean. Mean / SD uses the sample SD of paired differences. Undefined ratios and unavailable intervals appear as —.


Source [interactive.json](results/v21/interactive.json)

### Interactive · simulated outcomes

64 of 64 complete synthetic trials. Uncertified or incomplete run. 252 of 256 recorded reviews certified, 4 fallbacks. Optimizer mean was higher by CAD 20.2183. Relative difference +0.0300%. Approximate paired 95% interval CAD +7.614 to +32.823. The interval excludes zero. The observed magnitude is small under the illustrative 0.1% screen. Wins 48, ties 0, losses 16. Fill difference -0.0465 pp (64 pairs). Compute time difference +545.6348 ms (64 pairs).

Solver success 98.44% · fallback frequency 1.56% · total runtime 359.10 s.

|Policy|Contribution CAD|Fill|Spend CAD|Lost|Closing|Inbound|ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|rule|58596.43|51.508%|59973.60|9158.36|599.45|484.91|1037.36|
|greedy|67445.14|51.820%|59972.60|9098.34|384.12|594.53|1006.41|
|proportional|60260.77|52.708%|59972.74|8936.20|227.70|637.56|993.29|
|optimized|67465.36|51.773%|59998.33|9107.02|381.86|594.28|1552.04|

|Optimizer minus|Metric|Pairs|Mean|Median|95% lower|95% upper|Relative|Mean / SD|Positive|Tie|Negative|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|greedy|CAD|64|20.218|16.525|7.614|32.823|0.0300%|0.401|75.00%|0.00%|25.00%|
|greedy|Fill pp|64|-0.046|-0.052|-0.067|-0.026|-0.0896%|-0.573|25.00%|1.56%|73.44%|
|greedy|Lost units|64|8.672|10.500|4.813|12.530|0.0953%|0.561|73.44%|1.56%|25.00%|
|greedy|Runtime ms|64|545.635|238.992|308.464|782.805|54.2161%|0.575|85.94%|0.00%|14.06%|
|rule|CAD|64|8868.930|8899.200|8402.073|9335.788|15.1356%|4.745|100.00%|0.00%|0.00%|
|rule|Fill pp|64|0.265|0.461|-0.250|0.779|0.5143%|0.129|59.38%|0.00%|40.62%|
|rule|Lost units|64|-51.344|-88.500|-149.037|46.349|-0.5606%|-0.131|40.62%|0.00%|59.38%|
|rule|Runtime ms|64|514.687|214.022|269.632|759.742|49.6153%|0.525|85.94%|0.00%|14.06%|
|proportional|CAD|64|7204.590|7265.880|6729.727|7679.453|11.9557%|3.790|100.00%|0.00%|0.00%|
|proportional|Fill pp|64|-0.935|-1.116|-1.440|-0.430|-1.7743%|-0.463|31.25%|0.00%|68.75%|
|proportional|Lost units|64|170.812|201.000|75.623|266.002|1.9115%|0.448|68.75%|0.00%|31.25%|
|proportional|Runtime ms|64|558.752|191.766|315.902|801.602|56.2526%|0.575|87.50%|0.00%|12.50%|

Only complete trials enter the paired comparisons. Missing metrics are excluded pairwise. Rates are proportions of observed pairs. Positive contribution means a win, positive lost units or elapsed time means more loss or slower execution. Relative difference divides the mean delta by the absolute comparator mean. Mean / SD uses the sample SD of paired differences. Undefined ratios and unavailable intervals appear as —.


Source [stress.json](results/v21/stress.json)

### Stress · simulated outcomes

64 of 64 complete synthetic trials. Uncertified or incomplete run. 127 of 256 recorded reviews certified, 129 fallbacks. Optimizer mean was higher by CAD 10.5463. Relative difference +0.0156%. Approximate paired 95% interval CAD +0.945 to +20.148. The interval excludes zero. The observed magnitude is small under the illustrative 0.1% screen. Wins 35, ties 2, losses 27. Fill difference -0.0203 pp (64 pairs). Compute time difference +136.7499 ms (64 pairs).

Solver success 49.61% · fallback frequency 50.39% · total runtime 202.55 s.

|Policy|Contribution CAD|Fill|Spend CAD|Lost|Closing|Inbound|ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|rule|58596.43|51.508%|59973.60|9158.36|599.45|484.91|608.46|
|greedy|67445.14|51.820%|59972.60|9098.34|384.12|594.53|563.41|
|proportional|60260.77|52.708%|59972.74|8936.20|227.70|637.56|586.98|
|optimized|67455.69|51.799%|59985.02|9102.16|382.31|594.81|700.16|

|Optimizer minus|Metric|Pairs|Mean|Median|95% lower|95% upper|Relative|Mean / SD|Positive|Tie|Negative|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|greedy|CAD|64|10.546|4.375|0.945|20.148|0.0156%|0.274|54.69%|3.12%|42.19%|
|greedy|Fill pp|64|-0.020|-0.018|-0.032|-0.008|-0.0392%|-0.425|26.56%|7.81%|65.62%|
|greedy|Lost units|64|3.812|3.500|1.518|6.107|0.0419%|0.415|65.62%|7.81%|26.56%|
|greedy|Runtime ms|64|136.750|55.292|40.850|232.650|24.2718%|0.356|93.75%|0.00%|6.25%|
|rule|CAD|64|8859.258|8880.620|8393.483|9325.034|15.1191%|4.751|100.00%|0.00%|0.00%|
|rule|Fill pp|64|0.291|0.471|-0.224|0.806|0.5650%|0.141|62.50%|0.00%|37.50%|
|rule|Lost units|64|-56.203|-96.000|-154.039|41.632|-0.6137%|-0.143|37.50%|0.00%|62.50%|
|rule|Runtime ms|64|91.705|38.793|-7.626|191.036|15.0717%|0.231|89.06%|0.00%|10.94%|
|proportional|CAD|64|7194.918|7262.220|6720.768|7669.067|11.9396%|3.790|100.00%|0.00%|0.00%|
|proportional|Fill pp|64|-0.909|-1.047|-1.413|-0.405|-1.7247%|-0.450|31.25%|1.56%|67.19%|
|proportional|Lost units|64|165.953|198.500|70.866|261.040|1.8571%|0.436|67.19%|1.56%|31.25%|
|proportional|Runtime ms|64|113.179|40.120|16.747|209.612|19.2816%|0.293|90.62%|0.00%|9.38%|

Only complete trials enter the paired comparisons. Missing metrics are excluded pairwise. Rates are proportions of observed pairs. Positive contribution means a win, positive lost units or elapsed time means more loss or slower execution. Relative difference divides the mean delta by the absolute comparator mean. Mean / SD uses the sample SD of paired differences. Undefined ratios and unavailable intervals appear as —.


The strict run allows 30 seconds per review by default. The operational run uses the interactive deadline. Stress deliberately removes search time for reviews one and two of each path. All three use the same synthetic seeds. Rows are alternative policies on matched scenarios, so do not pool the modes as independent replications.

Paired t intervals approximate uncertainty across the tested mix. One replication per cell confounds factor effects with random variation. There is no multiplicity adjustment. A difference detectable in this study alone cannot establish business value or pay for more computation. The 0.1% magnitude screen is illustrative. This study measures no commercial savings.

## Local runtime

Windows-11-10.0.26300-SP0, Python 3.12.14, Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, 20 logical processors, 15.6 GiB RAM. One run per workload in a separate Python process. Peak MiB includes interpreter and native libraries. Windows reports the worker peak working set. Host caches and background activity can affect comparisons.

|Version|Daily rows|Warehouse s|Peak MiB|Rows per second|Source digest|
|---|---:|---:|---:|---:|---:|
|v2|109,800|0.267|141.0|411,410|1f7dc82507ef|
|v21|109,800|0.298|140.7|369,063|1f7dc82507ef|
|v2|1,010,160|1.202|281.9|840,623|37886038cf5c|
|v21|1,010,160|1.255|284.3|804,591|37886038cf5c|
|v2|5,006,880|5.904|775.8|848,042|d1f6564c70fc|
|v21|5,006,880|6.045|768.9|828,290|d1f6564c70fc|

Warehouse only, including generation, Parquet, DuckDB, checks and publication. Forecast and planning timings below use only 120 store-product series and 65,880 daily records. Cold starts with empty storage. Warm reloads the disk bundle. Each process solves a base case then 31 distinct budgets. The final column repeats the budgets via the in-process cache. No HTTP time is included.

|Version|Storage|Load s|Forecast s|Peak MiB|Plan median ms|Plan p95 ms|Cached median ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|v2|cold|0.263|1.208|247.1|24.88|47.92|0.00050|
|v2|warm|0.075|0.021|250.6|25.06|46.26|0.00040|
|v21|cold|0.255|1.137|248.9|28.57|51.32|0.00040|
|v21|warm|0.069|0.021|251.2|27.83|54.89|0.00030|

Reproduce from the project root with the commands in [Deployment](docs/DEPLOYMENT.md). The paired historical runs, scenario comparisons and scale probes are separate workloads. Timing samples characterize this machine and do not establish a general speedup.
