"""Consistent dimensional export, re-read and reconcile every fact."""

import duckdb
from .data import Retail, atomic, digest
from .analytics import forecast_fact


def export(folder, d=None):
    d = d or Retail()
    folder.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(d.path / "mart.duckdb"), read_only=True) as db:
        db.register("predictions", forecast_fact(d))
        views = {
            "DimDate": "select *,year(day)*100+month(day) as year_month from dim_date order by day",
            "DimStore": "select * from dim_store",
            "DimProduct": "select * from dim_product",
            "DimSupplier": "select * from dim_supplier",
            "FactSales": "select day,sku,store,sold,returned,units,revenue,margin,revenue-margin as cogs from sales",
            "FactStock": "select day,sku,store,opening,received,closing,investment,exhausted,active from inventory",
            "FactDelivery": "select arrival as day,sku,store,ordered,qty,elapsed,lead,on_time::int as punctual from deliveries where arrival<=(select max(day) from dim_date)",
            "FactForecast": "select * replace (day::date as day) from predictions",
        }
        for name, q in views.items():
            db.execute(
                f"COPY ({q}) TO ? (FORMAT PARQUET)", [str(folder / (name + ".parquet"))]
            )
    with duckdb.connect() as db:
        sizes = {}
        for name in views:
            db.read_parquet(str(folder / (name + ".parquet"))).create_view(name)
            sizes[name] = db.sql(f"select count(*) from {name}").fetchone()[0]
        for fact in ("FactForecast", "FactSales", "FactDelivery", "FactStock"):
            joined = db.sql(
                f"select count(*) from {fact} join DimDate using(day) join DimProduct using(sku) join DimSupplier using(supplier) join DimStore using(store)"
            ).fetchone()[0]
            if joined != sizes[fact]:
                raise ValueError(fact)
        rows, net, margin, units = db.sql(
            "select count(*),sum(revenue),sum(margin),sum(units) from FactSales join FactStock using(day,sku,store)"
        ).fetchone()
        errors = db.sql(
            "select count(*) from FactForecast f join FactSales s using(day,sku,store) where f.actual<>s.sold"
        ).fetchone()[0]
        if errors or (rows, net, margin, units) != (
            d.meta["rows"],
            d.sales.revenue.sum(),
            d.sales.margin.sum(),
            d.sales.units.sum(),
        ):
            raise ValueError("Star reconciliation")
    report = dict(
        hash=d.meta["hash"],
        rows=rows,
        net_cents=net,
        margin_cents=margin,
        units=units,
        tables=sizes,
        hashes={k: digest((folder / (k + ".parquet")).read_bytes()) for k in views},
    )
    atomic(folder / "check.json", report)
    return report
