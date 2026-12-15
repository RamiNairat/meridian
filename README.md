# Meridian

**Retail intelligence and inventory optimization for purchasing decisions under uncertainty.**

A buyer has CAD 360 to spend. Which packs should they add, keep or drop once deliveries already on the way are counted? Meridian checks a draft purchase order against stock, demand and cash, then shows the trade-offs for each line.

[Run locally](#quick-start) · [Review the numbers](results/v22/Worked-example.pdf) · [Inspect the data](results/v22/sample.csv) · [Read the evaluation](docs/VALIDATION-V22.md)

![Meridian order review showing the draft, greedy and proposed orders with line-level explanations for three synthetic products](docs/review/desktop.png)

## A purchase decision in three lines

In this **synthetic example**, product B has four units on hand and 12 due tomorrow. That covers ten days of expected sales. Removing two packs of B frees enough cash for one more pack of A, which would otherwise miss six sales. The order for C stays unchanged.

| Ten-day projection | Draft | Recommended |
|---|---:|---:|
| Spend (CAD) | $352.00 | $304.00 |
| Units served | 34 | 40 |
| Unit fill rate | 85% | 100% |
| Contribution (CAD) | $393.36 | $466.44 |

The recommendation commits **CAD 48 less cash** and raises **projected contribution by CAD 73.08**. Contribution measures sales margin less nightly holding costs. Unsold goods retain their landed value. Greedy finds the same order. These figures illustrate inventory arithmetic and provide no evidence of realized customer savings.

Try the CAD 240 scenario to see how Meridian handles an over-budget draft. Then remove the incoming delivery and inspect B again. [Worked calculation](docs/VALIDATION-V22.md) · [Phone view](docs/review/phone.png)

## Quick start

Install **Python 3.12** and **Node.js 22** with npm. From a fresh shell outside a virtual environment, clone the source and run the launcher.

```sh
git clone https://github.com/RamiNairat/meridian.git
cd meridian
python3.12 launch.py
```

On Windows use `py -3.12 launch.py` or double-click **Start-Meridian.cmd**. The first run needs network access to install the locked packages and build the client. Open [Review an order](http://127.0.0.1:8742/#review). Stop the server with Ctrl+C.

- **Review a draft.** Compare the original, greedy and optimized baskets on identical demand paths. Edit quantities, check feasibility, print a summary or export the line-level CSV. Meridian never sends an order.
- **Try local files.** Select **Load private files** and preview [items, sales, inbound and draft](samples/review) using the [example settings and data dictionary](docs/ORDER_REVIEW.md). Use a trusted single-user machine. Read-only mode accepts synthetic reviews only.
- **Explore the simulated retailer.** Use Overview for store metrics and ABC–XYZ segmentation, Forecast lab for rolling comparisons and Policy lab for budget, service and supplier-delay scenarios. Replay follows inventory across weekly decisions.

## Architecture

```mermaid
flowchart LR
    A[Four order files or worked example] --> B[Validate and resample demand]
    B --> C[Pack allocation and inventory simulation]
    D[Synthetic retail ledger] --> E[DuckDB and SQL marts]
    E --> F[Operational forecasts]
    F --> C
    E --> G[Parquet star schema]
    G --> H[dbt tests and Power BI model inputs]
    C --> I[FastAPI]
    J[Sales-only CSV] --> K[Sales analytics]
    K --> I
    I --> L[React and TypeScript]
```

The order review uses a request-scoped Python adapter. The original retail simulation supplies its own inventory and forecast paths. A sales-only import stays in the analytics workspace. The [solver](meridian/policy.py) uses dynamic programming and mixed-integer linear programming, with verified feasible alternatives when a deadline prevents proof of optimality.

[Data architecture](docs/ARCHITECTURE.md) · [Forecasting and policy methods](docs/METHODS.md) · [Power BI model, DAX and theme](bi/README.md) · [dbt SQL](dbt/models)

## What the experiments found

| Evidence | Result |
|---|---|
| [V2.2 order review](results/v22/EVALUATION.md) | 78 of 80 independent synthetic histories qualified. On unseen demand the optimizer averaged **CAD 0.85 less contribution than greedy**. It won 18 times, tied 51 and lost 9. |
| [V2.2 arithmetic checks](results/v22/enumeration.json) | Three scenarios, each checked against all 343 possible baskets before budget filtering. |
| [V2.1 policy experiment](RELIABILITY.md) | 64 paired simulated scenarios with four weekly reviews each. All 256 research decisions were certified under the study constraints. |
| [Warehouse scale benchmark](BENCHMARKS.md#local-runtime) | 5,006,880 synthetic daily records processed. This measures warehouse throughput. |
| [UK sales study](docs/FORECAST_AUDIT.md) | 541,909 source transaction lines. Historical sales support forecast evaluation but cannot establish replenishment performance. |

The review supports regular sellers, one store, one supplier, CAD, full packs and a common lead time. Optimality is limited to the searched pack grid. Demand shifts, promotions and longer-term inventory effects can change realized outcomes. Field performance and native Power BI Desktop rendering remain unverified.

## Testing and data sources

The V2.2 release passed [144 Python tests](results/v22/tests.txt) with [83% branch-aware coverage](results/v22/coverage.txt). See the [reproduction commands](docs/DEPLOYMENT.md), [browser tests](tests/review.mjs), [CI workflow](.github/workflows/check.yml) and [release history](CHANGELOG.md).

CAD examples and inventory outcomes use seeded synthetic data. The separate UK study derives daily product sales from Daqing Chen's [Online Retail](https://doi.org/10.24432/C5BW33), UCI Machine Learning Repository, 2015, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Meridian filters merchandise, separates returns and aggregates sales. The workbook and customer identifiers are excluded. [Data transformations](docs/DATA.md) · [Third-party notices](docs/Third-party-notices.txt)
