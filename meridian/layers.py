"""Schema contracts and reconciliation executed before a snapshot becomes visible."""

from pathlib import Path

import pandas as pd

CONTRACTS = {
    "products": "id sku store department name supplier cost price pack lead cap",
    "daily": "opening received sold returned closing promo active id day",
    "shipments": "id ordered arrival qty",
}
SCRIPTS = ["staging.sql", "warehouse.sql", "marts.sql"]


def sql_text():
    return "\n".join(
        Path(__file__).with_name(k).read_text(encoding="utf8") for k in SCRIPTS
    )


def validate(frame, name):
    if list(frame.columns) != CONTRACTS[name].split():
        raise ValueError(f"{name} schema mismatch")
    for field, dtype in frame.dtypes.items():
        if field in ("day", "arrival", "ordered"):
            valid = pd.api.types.is_datetime64_any_dtype(dtype)
        elif field in ("sku", "store", "name", "supplier", "department"):
            valid = pd.api.types.is_string_dtype(dtype)
        else:
            valid = pd.api.types.is_integer_dtype(dtype)
        if not valid or frame[field].isna().any():
            raise ValueError(f"{name}.{field} type/null violation")


def reconcile(db, prod, frame, orders):
    tests = dict(db.sql("SELECT * FROM qa").fetchall())
    count, sold, returns, net = db.sql(
        "SELECT count(*),sum(sold),sum(returned),sum(revenue) FROM sales"
    ).fetchone()
    amounts = (
        frame.sold.to_numpy() - frame.returned.to_numpy()
    ) * prod.price.to_numpy()[frame.id.to_numpy()]
    if not (
        count == len(frame) == len(prod) * frame.day.nunique()
        and sold == frame.sold.sum()
        and returns == frame.returned.sum()
        and net == amounts.sum()
        and db.sql("select count(*) from deliveries").fetchone()[0] == len(orders)
    ):
        raise ValueError("Source totals differ")
    if any(tests.values()):
        raise ValueError("Quality checks failed: " + str(tests))
    return (
        count,
        sold,
        dict(
            tests=tests,
            source_rows=len(frame),
            net_cents=int(net),
            returns=int(returns),
            steps=SCRIPTS,
            lineage={
                name + ".parquet": k
                for name, k in zip(CONTRACTS, ["dim_item", "fact_day", "fact_order"])
            },
        ),
    )
