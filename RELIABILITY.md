# Optimization reliability · Meridian V2.1

All monetary outcomes are synthetic CAD over four weeks. Each mode uses the same inputs as V2. All three mode reports are compared to the archived V2 trials, removing only timings and the new diagnostic fields. The weekly ledger contains every attempted optimized review, including unproven outcomes.

[Weekly decisions](results/v21/decisions.csv) · [Measured summary](results/v21/comparison.json) · [Forecast audit](results/v21/forecasts.json) · [Methods](docs/METHODS.md)

## Paired outcomes against greedy

|Mode|Paths|Certified|Fallbacks|Mean CAD|Median CAD|Relative|95% interval CAD|W / T / L|Fill Δ pp|Time Δ ms|V2 trials identical|
|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|
|research|64|256/256|0|18.366|14.640|0.0272%|5.59 to 31.14|46 / 0 / 18|-0.0477|787.96|64|
|interactive|64|252/256|4|20.218|16.525|0.0300%|7.61 to 32.82|48 / 0 / 16|-0.0465|545.63|60|
|stress|64|127/256|129|10.546|4.375|0.0156%|0.94 to 20.15|35 / 2 / 27|-0.0203|136.75|0|

A positive contribution delta favours the optimizer. A positive time delta means it took longer. The mean is across equally weighted trials. Even-sized samples can yield a half-cent median. The app rounds money to cents. Relative scale uses the absolute mean of the comparator. Wins, ties and losses refer to realized contribution. The approximate paired t interval describes this scenario mix. Each factor combination has a single seed. Timing includes each policy’s forecasts and four decisions, excludes generation and is sensitive to host load. See [all measures](BENCHMARKS.md).

## Review status and feasibility

The objective comparison is local to the optimizer’s current inventory, information and remaining options. Greedy in the separate replay can face a different inventory state. A guaranteed objective floor for a weekly solve cannot guarantee realized four-week superiority.

- **Research** · Weekly search limits [30.0, 30.0, 30.0, 30.0] s. Success 100.00%, fallback rate 0.00%. Methods dynamic programming (242), MILP (14). Terminations complete (256). Fallback selection none. Minimum selected minus greedy objective 0.00000 cents. Longest solve 7.076 s.
- **Interactive** · Weekly search limits [3.0, 3.0, 3.0, 3.0] s. Success 98.44%, fallback rate 1.56%. Methods dynamic programming (242), MILP (14). Terminations complete (252), time or iteration limit (4). Fallback selection incumbent (4). Minimum selected minus greedy objective 0.00000 cents. Longest solve 2.932 s.
- **Stress** · Weekly search limits [0.0, 0.0, 3.0, 3.0] s. Success 49.61%, fallback rate 50.39%. Methods precheck (128), dynamic programming (124), MILP (4). Terminations deadline before DP (128), complete (127), time or iteration limit (1). Fallback selection greedy (128), incumbent (1). Minimum selected minus greedy objective 0.00000 cents. Longest solve 2.924 s.

## Audited review dates

The V2 Linux values below come from the independent audit supplied with the request. They are reference observations, not local measurements. The two dates are used only for regression checks. Isolated cases force only the indicated week to zero seconds and give all other weeks the research limit. Stress forces a zero search budget at the first two reviews of every seed. The other two reviews retain the interactive limit. Four-week values can change when other weeks also hit limits.

|Seed|Review|Mode|Status on review|Four-week CAD|Greedy CAD|
|---|---|---|---|---:|---:|
|93202|2025-08-11|V2 Linux audit|Cover fallback|50131.32|—|
|93202|2025-08-11|research|Optimal|53848.37|53841.08|
|93202|2025-08-11|interactive|Feasible fallback · incumbent · time or iteration limit · validated incumbent|53848.37|53841.08|
|93202|2025-08-11|stress|Feasible fallback · greedy · deadline before DP|53878.13|53841.08|
|93202|2025-08-11|[Isolated forced deadline](results/v21/forced-dates.json)|Feasible fallback · greedy · deadline before DP|53860.55|53841.08|
|93206|2025-08-04|V2 Linux audit|Cover fallback|47303.69|—|
|93206|2025-08-04|research|Optimal|50821.14|50865.10|
|93206|2025-08-04|interactive|Feasible fallback · incumbent · time or iteration limit · validated incumbent|50894.67|50865.10|
|93206|2025-08-04|stress|Feasible fallback · greedy · deadline before DP|50850.93|50865.10|
|93206|2025-08-04|[Isolated forced deadline](results/v21/forced-dates.json)|Feasible fallback · greedy · deadline before DP|50913.01|50865.10|

The supplied Linux audit reported 254 of 256 certified reviews and CAD −94.67 mean relative to greedy under V2. The archived all-optimal Windows reference is [preserved](results/v2/experiment.json). No replication of the auditor’s Linux environment is claimed.

## Decision rule

Each solve validates a zero order, greedy and coverage candidates before exact search. Service and maximum-fill modes also compare the monetary heuristics on the active objective. Dynamic programming or a successful MILP provides a certificate. Incumbent vectors must be finite, binary within 1e−7 and feasible after pack reconstruction. Budget, line caps, replenishment requests and supply limits are rechecked. The solver recomputes value on the returned line quantities. An unresolved solver gap, missing certificate or inferior candidate cannot be labelled optimal.

The deadline covers queue wait and search. Feasibility construction and cleanup take time even at zero seconds. An executing native call may finish after the web request stops waiting. The durable worker serializes MILP calls. The interactive limit is per solve, so the frontier can require ten solves. A failed or partial research attempt stays in its run file. Only complete certified research on the configured design is eligible for the reference.

## Practical significance

The relative effect and median belong beside the interval. The 0.1% descriptive screen is an explicit illustration, with no evidence that it represents a buyer’s economic hurdle. Assess latency, engineering cost, error risk and service trade-offs before adopting a solver. No projected savings are inferred. The three modes reuse the same paths and cannot be pooled as independent evidence.

[Example generated from one losing trial](results/v21/loss-example.md) demonstrates the negative direction and an unavailable interval. This deliberately selected observation is a rendering check only.
