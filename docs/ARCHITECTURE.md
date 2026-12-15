# Data architecture

```mermaid
flowchart LR
 A[Seeded GTA ledger] --> B[Raw Parquet and hashes]
 B --> C[Typed staging SQL]
 C --> D[(DuckDB warehouse)]
 D --> Q[Quality gates and reconciliation]
 Q --> E[Daily marts]
 E --> M[Order forecasts and residual paths]
 M --> P[Cash and pack policies]
 E --> R[Rolling research]
 U[UCI workbook] --> V[Clean SKU sales]
 V --> R
 R --> T[Forecast facts and research JSON]
 E --> F[Dimensional export]
 T --> F
 F --> G[Power BI handoff]
 F --> H[dbt reporting tables and tests]
 X[Local CSV] --> Y[Validated batches and version ledger]
 Y --> S[Sales-only workspace]
 A -. evaluation only .-> Z[Hidden demand]
 Z --> W[Replay and censoring audit]
 P --> W
 W --> J[FastAPI]
 P --> J
 S --> J
 T --> J
 E --> J
 O[Order files or worked example] --> N[Review validation and bootstrap paths]
 N --> L[Shared pack solver]
 L --> I[Independent inventory reconciliation]
 I --> J
 J --> K[React workspaces]
```

## Order review

The [review API](../meridian/review_web.py) keeps an unplaced order separate from the sales importer. A preview validates four files and binds the original quantities to a digest of the normalized inputs. The [adapter](../meridian/review.py) builds its own demand paths and calls the same pack solver as the simulated retailer. It walks the inventory ledger directly for buyer quantities, including quantities beyond the search grid. A separate cumulative shortage calculation checks the totals before export. The review never calls the demo forecast cache. See the [input contract](ORDER_REVIEW.md).

## Local store

```mermaid
erDiagram
 dim_item ||--o{ fact_day : id
 dim_item ||--o{ fact_order : id
 dim_supplier ||--o{ dim_product : supplier
 dim_product ||--o{ dim_item : sku
 dim_store ||--o{ dim_item : store
 dim_date ||--o{ fact_day : day
 dim_item {
   int id PK
   string store
   string sku
   int pack
   int cost
   int lead
 }
 fact_day {
   int id PK
   date day PK
   int opening
   int received
   int sold
   int returned
   int closing
 }
 fact_order {
   int id PK
   date ordered PK
   date arrival
   int qty
 }
```

[Source dictionary](DATA.md) describes the ledger. [BI dictionary and all 13 relationships](../bi/README.md) cover the analytical export. The operational key is the local item index. The exported keys are stable store, SKU and day. Pending shipments can arrive beyond DimDate. FactDelivery contains only completed lines.

## Contracts and versions

1. `data.simulate` generates three input tables. `layers.validate` checks ordered columns, nulls and primitive types. Raw Parquet files have SHA-256 identities. The warehouse folder includes a code, SQL and parameter digest. The source hash stays stable when only derived logic changes.
2. `staging.sql` controls casts. `warehouse.sql` establishes primary keys, stock conservation, carry-forward and receipt checks. `marts.sql` builds product, store, supplier and date lookups and inventory and delivery views. Recompute units and cents from the source independently. The manifest contains lineage, tests, SQL digest, source counts, version and run ID.
3. A writer lock and same-volume rename publish complete warehouse directories. `pipeline.publish` records ordered stages, timestamps and status in runs/ID/run.json. It verifies raw digests, builds or loads the forecast bundle, checks research identity, exports and rereads the facts, and updates published.json only after success. The web service resolves its deterministic warehouse directly. The publication pointer is for downstream reporting. A pipeline failure leaves the previous pointer untouched.
4. Version the forecast bundle by source, model code and cutoff. Hash solver code into the plan version and include parameters and quantities in each run ID. Browser saves remain local. The browser checks the API's X-Plan-Run header and blocks a download if it differs from the displayed plan. In-memory caches reset on process restart. Only use a trusted local cache directory.
5. Optional dbt builds a daily conformed join and a monthly store rollup from the exports. Three SQL tests check grain, domains and reconciliation. The app works without dbt. This avoids a second database writer on the interactive path.

## Incremental sales

Sales imports accept the five mapped fields in [the template](../samples/sales.csv). The app validates encoding, column uniqueness, domain and row values before publishing. Only submit non-sensitive files. Valid uploads preserve original bytes as decoded text and store mapping, typed Parquet and totals. An immutable batch key covers contents and mapping. A snapshot can replace the active selection. Append adds a later, disjoint date range, reuses earlier Parquet, checks counts and cents and materializes a new version manifest. Replaying the same mapped batch is idempotent. Similar transactions inside a file are not deduplicated without a business key. Late corrections need a separate snapshot. Summaries scan the union of active batches. This is incremental ingestion with full summary refresh.

An atomic local ledger retains the latest 50 attempts, parent version, batch key and row errors. A rejected file leaves the last good selection intact. Restore GTA demo changes the view only. Sales CSVs have no lead time, on-hand or cost commitments and cannot feed purchase orders. The public configuration refuses import and hides both local histories.

## Executive measures and segmentation

Store, supplier, department, SKU and inclusive dates restrict the same item cohort. The prior period immediately precedes it and must have equal calendar length. Gross margin excludes holding. Turns are period COGS over mean daily inventory value. Delivery punctuality counts received lines whose actual lead did not exceed quoted lead. WAPE uses only scored days in the intersection with the last 56 dates. Closing investment is a last-date balance.

ABC ranks filtered SKUs by descending net revenue. Assign A while prior cumulative share of positive revenue is below 80%, B below 95%, then C. The crossing product stays in the earlier class. XYZ uses population SD divided by mean daily gross sales summed across selected stores. X ≤ 0.5, Y ≤ 1, Z above 1. Zero mean or a single day yields ?. Calendar zeros, including pre-launch dates, can inflate variability. The controls support sensitivity analysis. Defaults concentrate review on high-value lines and distinguish stable, moderate and high relative dispersion. They are operating assumptions. Changing product scope recomputes classes. A matrix cell filters the product list locally and displays a recommendation. A store or product link changes the whole dashboard.
