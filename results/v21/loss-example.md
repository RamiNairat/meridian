# Direction check · seed 93200

One deliberately selected loss from the research run. This verifies reporting only. It is excluded from aggregate estimates as a separate experiment.

### Selected loss · simulated outcomes

1 of 1 complete synthetic trials. 4 of 4 recorded reviews certified, 0 fallbacks. Optimizer mean was lower by CAD 44.0400. Relative difference -0.0785%. Interval unavailable. The observed magnitude is small under the illustrative 0.1% screen. Wins 0, ties 0, losses 1. Fill difference +0.0349 pp (1 pair). Compute time difference +351.2233 ms (1 pair).

Solver success 100.00% · fallback frequency 0.00% · total runtime — s.

|Policy|Contribution CAD|Fill|Spend CAD|Lost|Closing|Inbound|ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|rule|47024.78|36.714%|43994.54|12687.00|307.00|110.00|973.23|
|greedy|56074.19|37.671%|43978.58|12495.00|223.00|506.00|1012.57|
|proportional|47873.21|36.549%|43979.10|12720.00|48.00|368.00|1061.74|
|optimized|56030.15|37.706%|43999.50|12488.00|218.00|520.00|1363.80|

|Optimizer minus|Metric|Pairs|Mean|Median|95% lower|95% upper|Relative|Mean / SD|Positive|Tie|Negative|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|greedy|CAD|1|-44.040|-44.040|—|—|-0.0785%|—|0.00%|0.00%|100.00%|
|greedy|Fill pp|1|0.035|0.035|—|—|0.0927%|—|100.00%|0.00%|0.00%|
|greedy|Lost units|1|-7.000|-7.000|—|—|-0.0560%|—|0.00%|0.00%|100.00%|
|greedy|Runtime ms|1|351.223|351.223|—|—|34.6862%|—|100.00%|0.00%|0.00%|
|rule|CAD|1|9005.370|9005.370|—|—|19.1503%|—|100.00%|0.00%|0.00%|
|rule|Fill pp|1|0.993|0.993|—|—|2.7038%|—|100.00%|0.00%|0.00%|
|rule|Lost units|1|-199.000|-199.000|—|—|-1.5685%|—|0.00%|0.00%|100.00%|
|rule|Runtime ms|1|390.563|390.563|—|—|40.1305%|—|100.00%|0.00%|0.00%|
|proportional|CAD|1|8156.940|8156.940|—|—|17.0386%|—|100.00%|0.00%|0.00%|
|proportional|Fill pp|1|1.157|1.157|—|—|3.1664%|—|100.00%|0.00%|0.00%|
|proportional|Lost units|1|-232.000|-232.000|—|—|-1.8239%|—|0.00%|0.00%|100.00%|
|proportional|Runtime ms|1|302.059|302.059|—|—|28.4495%|—|100.00%|0.00%|0.00%|

Only complete trials enter the paired comparisons. Missing metrics are excluded pairwise. Rates are proportions of observed pairs. Positive contribution means a win, positive lost units or elapsed time means more loss or slower execution. Relative difference divides the mean delta by the absolute comparator mean. Mean / SD uses the sample SD of paired differences. Undefined ratios and unavailable intervals appear as —.
