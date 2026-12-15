"""Chen (2015) UCI Online Retail 352, CC BY 4.0. Observed product sales only."""

import io
import json
import re
import time
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import duckdb
import numpy as np
import pandas as pd
from filelock import FileLock
from openpyxl import load_workbook

from .data import HOME, ROOT, atomic, digest
from .forecast import VERSION, H, evaluate

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
SOURCE = "https://doi.org/10.24432/C5BW33"
FIELDS = "InvoiceNo StockCode Quantity InvoiceDate UnitPrice".split()


def extract(blob, folder):
    book = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    rows = book.active.values
    headers = list(next(rows))
    indices = [headers.index(c) for c in FIELDS]
    kept = []
    reasons = Counter()
    total = 0
    for num, row in enumerate(rows, 2):
        total += 1
        invoice, sku, q, when, price = [row[i] for i in indices]
        if not invoice or not sku or not isinstance(when, datetime):
            reasons["missing key/date"] += 1
        elif not re.fullmatch(r"[0-9]{5}[A-Za-z]{0,2}", str(sku).strip()):
            reasons["non-product code"] += 1
        elif (
            not isinstance(price, (float, int)) or not np.isfinite(price) or price <= 0
        ):
            reasons["invalid price"] += 1
        elif not isinstance(q, (float, int)) or not q or not float(q).is_integer():
            reasons["invalid quantity"] += 1
        else:
            units = -abs(int(q)) if str(invoice).upper().startswith("C") else int(q)
            pence = int(
                (Decimal(str(price)) * 100 * units).quantize(
                    Decimal(1), rounding=ROUND_HALF_UP
                )
            )
            kept.append((num, str(sku).strip().upper(), when, units, pence))
    book.close()
    table = pd.DataFrame(kept, columns=["source_row", "sku", "stamp", "units", "pence"])
    if table.empty:
        raise ValueError("No usable product rows")
    with duckdb.connect() as con:
        con.register("staged", table)
        con.execute(
            "COPY staged TO ? (FORMAT PARQUET)", [str(folder / "clean.parquet")]
        )
        con.execute("""create table dim_product as select distinct sku from staged;
        create view daily as select cast(stamp as date) as day,sku,
        sum(greatest(units,0))::bigint sold,sum(greatest(-units,0))::bigint returned,
        sum(pence)::bigint net from staged join dim_product using(sku) group by all""")
        daily = con.sql("select * from daily order by day,sku").df()
        assert con.sql("select count(distinct source_row) from staged").fetchone()[
            0
        ] == len(kept)
    sold = table.units > 0
    assert total == len(table) + sum(reasons.values())
    assert (
        daily.net.sum() == table.pence.sum()
        and daily.sold.sum() - daily.returned.sum() == table.units.sum()
    )
    report = dict(
        raw=total,
        sale_lines=int(sold.sum()),
        return_lines=int((~sold).sum()),
        excluded=dict(reasons),
        sold=int(daily.sold.sum()),
        returns=int(daily.returned.sum()),
        net_pence=int(daily.net.sum()),
        sales_pence=int(table.pence[sold].sum()),
        return_pence=int(-table.pence[~sold].sum()),
        first=str(table.stamp.min()),
        last=str(table.stamp.max()),
    )
    return daily, report


def run(file=None, output=ROOT / "results/uci.json"):
    begin = time.perf_counter()
    if file:
        blob = file.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=180) as stream:
            blob = zipfile.ZipFile(io.BytesIO(stream.read())).read("Online Retail.xlsx")
    key = digest(blob)
    folder = HOME / "uci" / key
    folder.mkdir(parents=True, exist_ok=True)
    cache = (
        folder / f"metrics-{VERSION}-{digest(open(__file__, 'rb').read())[:10]}.json"
    )
    with FileLock(str(folder / "lock")):
        if cache.exists():
            report = json.loads(cache.read_text())
        else:
            daily, audit = extract(blob, folder)
            # Exclude both potentially partial boundary dates, retain interior zero days.
            dates = pd.date_range(daily.day.min(), daily.day.max())[1:-1]
            panel = (
                daily.pivot(index="day", columns="sku", values="sold")
                .reindex(dates)
                .fillna(0)
            )
            history = panel.iloc[: -5 * H]
            active = (history > 0).sum()
            codes = (
                active[active >= 45]
                .sort_values(ascending=False, kind="stable")
                .head(100)
                .index
            )
            audit.update(
                zero_days=int((panel.sum(axis=1) == 0).sum()),
                products=len(panel.columns),
                selection_end=str(history.index[-1].date()),
                qualifying=int((active >= 45).sum()),
            )
            y = panel[codes].to_numpy(float)
            report, _ = evaluate(
                y,
                np.zeros_like(y),
                dates,
                list(codes),
                "UCI Online Retail 352 · GBP",
                key,
            )
            report.update(
                audit=audit,
                attribution="Daqing Chen (2015) · CC BY 4.0",
                source=SOURCE,
                sku_list=list(codes),
                total_seconds=time.perf_counter() - begin,
            )
            atomic(cache, report)
        atomic(output, report)
    return report
