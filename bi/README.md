# Meridian · Power BI handoff

Generate eight synthetic GTA Parquet tables and a DuckDB reconciliation manifest with `python -m meridian star` from the project, then use the files under MERIDIAN_HOME/star. No customer records, UCI data or private imports enter this model. Power BI Desktop was unavailable. DAX and theme require Desktop validation. No PBIX is supplied.

## Import and verify

1. Locate the generated star folder. In Power BI Desktop start a blank report. Disable automatic date/time for this file. Choose Get data → More → Parquet. Paste the full path of each file and use Import. Repeat for the eight files. Use Transform data to rename each query to its exact filename stem, without extension. [Microsoft Parquet instructions](https://learn.microsoft.com/en-us/power-query/connectors/parquet)
2. Set day and ordered to Date, identifiers and names to Text. Use Whole number for counts, cents and flags. Use Decimal number for forecast values, bounds and errors. Set identifiers and the year_month key to Do not summarize. Close & Apply.
3. In Model view remove guessed relationships. Create every solid relationship below as active, one to many with single-direction filtering from dimension to fact. DimSupplier filters through DimProduct only. Mark DimDate as the date table using day. Do not join facts to one another. Hide technical keys on the many side.
4. Open DAX query view, paste Measures.dax in a new query and run. Compare the output to the table below before using Update model with changes to persist measures. If that command is unavailable, use New measure on each target table and enter the name and expression after the table prefix individually, without DEFINE or EVALUATE. [Microsoft DAX query instructions](https://learn.microsoft.com/en-us/power-bi/transform-model/dax-query-view)
5. Format CAD with two decimals, rates, bias, coverage, WAPE, change and depletion as percentages. Use two decimals for turns and unit errors. Hide Daily Value CAD outside daily charts. Under View → Themes → Browse for themes select Meridian.json. Use dashed forecast lines, labels, markers and textual status. Avoid colour-only encodings.
6. Use a contiguous Between slicer on DimDate[day]. For each page sync DimStore[store], DimProduct[department], DimSupplier[supplier] and DimProduct[name]. Confirm that changing a store filters every panel. Compare three store totals with the all-store total and reset filters before saving.

| Slice | Revenue CAD | Prior CAD | Net units | Margin CAD | Closing CAD | WAPE |
|---|---:|---:|---:|---:|---:|---:|
| Aug 4–31, 2025 |287,562.09|279,359.98|19,814|115,341.50|34,742.93|35.31%|
| Entire model |5,440,771.29|blank|375,898|2,217,979.19|34,742.93|Only scored dates|

## Relationships

```mermaid
erDiagram
 DimSupplier ||--o{ DimProduct : supplier
 DimDate ||--o{ FactSales : day
 DimStore ||--o{ FactSales : store
 DimProduct ||--o{ FactSales : sku
 DimDate ||--o{ FactStock : day
 DimStore ||--o{ FactStock : store
 DimProduct ||--o{ FactStock : sku
 DimDate ||--o{ FactDelivery : day
 DimStore ||--o{ FactDelivery : store
 DimProduct ||--o{ FactDelivery : sku
 DimDate ||--o{ FactForecast : day
 DimStore ||--o{ FactForecast : store
 DimProduct ||--o{ FactForecast : sku
```

## Field dictionary

| Table | Rows | Unique grain | Columns and meaning |
|---|---:|---|---|
|DimDate|549|day|Contiguous local date, yr, mo, ISO weekday starting Monday at 1, year_month as YYYYMM|
|DimProduct|40|sku|name, department, supplier, unit price and cost in cents, pack units, lead days, cap packs per store review|
|DimStore|3|store|Location label|
|DimSupplier|4|supplier|Supplier label|
|FactSales|65,880|day × store × sku|sold and returned are positive flows. units is sold less returned. revenue, margin and cogs are net cents.|
|FactStock|65,880|day × store × sku|opening, received, closing units, investment in closing cents, active flag, exhausted flag before returns. Add across items on one day only.|
|FactDelivery|8,587|ordered × store × sku|day is actual receipt date. qty in units, elapsed and lead in days, punctual is 1 if elapsed ≤ lead. Future receipts excluded.|
|FactForecast|6,552|day × store × sku|117 eligible series × 56 test days. model selected globally for each window. actual gross units, forecast, lower80, upper80, absolute_error, signed_error as forecast minus actual, covered flag. Stored forecasts rounded to five decimals.|

## Report canvas

Use 16:9 pages with a consistent top slicer strip and left-aligned titles. Display the period, CAD and a synthetic-data label on each page.

- **Executive summary** · KPI strip for revenue, period change, gross margin, rate and units. Daily net revenue and margin lines below. Matrix by store and department with returns. Use a page tooltip for year-to-date and prior-year values. Compare identical calendar coverage before quoting YoY growth. The first year begins in March.
- **Stock and suppliers** · Show closing investment, period turns and depletion frequency. Trend investment by date. Sort suppliers by on-time percentage alongside received lines. Drill through on SKU and store to a date table of opening, receipts, sold, returned and closing units. Reconcile opening + received − sold + returned.
- **Forecast reliability** · Restrict to July 7 – August 31, 2025. Cards for WAPE, bias, MAE, coverage and width. Rank product errors by absolute units. Drill into a single product-store pair to show actual versus predicted units and lower/upper lines. Never sum marginal quantiles into an aggregate interval. Show a blank on unscored products.
- **Assurance** · Counts of each fact, distinct dates, total net units and sales, plus a loaded date-range caption. Compare to check.json. Refresh from an entire consistent export, never individual files from different runs.
