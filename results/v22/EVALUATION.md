# V2.2 · Synthetic order evaluation

78 of 80 independent six-item histories qualified. Excluded 2 whole baskets. Each history contributes one decision per policy. [All seeds and exclusions](study.json).

## Forecast error

Across qualified items and dates the recent available-day mean had WAPE 57.52% and signed bias +2.41% against future generated demand. Both use total actual units as denominator. Positive bias means overforecast. Eligible basket counts when requiring 21, 28 or 35 available days were 80, 78, 13. Only the 28-day rule determined the evaluation set.

## Simulated inventory outcomes

|Rule|Mean spend CAD|Mean fill|Mean contribution CAD|Mean solve ms|
|---|---:|---:|---:|---:|
|optimizer|295.47|59.881%|1604.42|1.771|
|greedy|291.50|60.029%|1605.26|0.132|
|cover|290.95|59.447%|1497.72|0.242|

Optimizer fallbacks 0 of 78 (0.00%) at three seconds. Policy time excludes shared path and option preparation (6.40 ms mean), parsing and scoring. Timings vary with hardware. Fill is averaged over basket-level unit ratios.

|Optimizer minus|Mean CAD|Median CAD|Wins|Ties|Losses|First loss seed|First tie seed|
|---|---:|---:|---:|---:|---:|---|---|
|greedy|-0.85|+0.00|18|51|9|22023|22003|
|cover|+106.69|+38.10|52|6|20|22001|22003|

## Design

Seeds begin at 22000. Each item has 42 Poisson sales opportunities with a daily rate drawn uniformly from 1.3 to 6.5 and an independent availability mask. Future Poisson rates include a mean-one lognormal shock with log SD 0.5. Histories with insufficient in-stock or selling days are excluded as a whole. This selects regular sellers. A common budget, lead time, receipts and bootstrap draws define all three policies within a basket. The cover rule and greedy ranking are unchanged from V2.1. Order of policy execution is randomized per seed.

A separate scalar ledger scores the same unseen demand for each policy through lead plus seven days. Better expected contribution on sampled paths does not guarantee better realized performance. These are descriptive simulations under one generator, with no field evidence, causal inference or willingness-to-pay estimate. Do not pool with the V2.1 study.
