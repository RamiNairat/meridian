"""Sales-only workspace. No stock, customer or cost inference."""

import csv
import io
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import duckdb
import pandas as pd
from filelock import FileLock

from .data import HOME, atomic, digest

FIELDS = ["date", "store", "sku", "units", "price"]
DIRECTORY = HOME / "imports"


def summarize(frame):
    end = frame.day.max()
    start = frame.day.min()

    def period(offset):
        last = end - pd.Timedelta(days=offset)
        first = last - pd.Timedelta(days=27)
        if start > last:
            return None
        part = frame[frame.day.between(first, last)]
        values = {
            k: int(part[k].sum())
            for k in ["revenue", "units", "sold", "returned", "margin"]
            if k in part
        }
        mix = (
            part.groupby("sku")
            .agg({"revenue": "sum", "units": "sum"})
            .nlargest(10, "revenue")
        )
        return dict(
            start=str(max(first, start).date()),
            end=str(last.date()),
            complete=bool(first >= start),
            mix=mix.reset_index().to_dict("records"),
            **values,
        )

    return dict(
        current=period(0),
        prior=period(28),
        first=str(start.date()),
        last=str(end.date()),
        rows=len(frame),
    )


def validate(text, mapping):
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    names = []
    valid = []
    errors = []
    count = 0
    try:
        names = next(reader, [])
        if (
            len(set(names)) != len(names)
            or not names
            or len(names) > 30
            or any(not n or len(n) > 80 for n in names)
        ):
            raise ValueError("Use distinct headers, 1–30 columns.")
        fields = [mapping.get(f, f) for f in FIELDS]
        if any(f not in names for f in fields) or len(set(fields)) != len(fields):
            raise ValueError("Map five distinct columns before importing.")
        idx = [names.index(f) for f in fields]
        for row in reader:
            count += 1
            if count > 20000:
                raise ValueError("Maximum 20,000 rows per file.")
            try:
                if len(row) != len(names):
                    raise ValueError("Column count differs from header.")
                day, store, sku, units, price = [row[k].strip() for k in idx]
                if not re.fullmatch(r"20\d\d-\d\d-\d\d", day):
                    raise ValueError("Use date YYYY-MM-DD (2000–2099).")
                try:
                    day = date.fromisoformat(day)
                except ValueError:
                    raise ValueError("Invalid calendar date.") from None
                if not all(
                    re.fullmatch(r"[\w][\w. '&-]{0,59}", x) for x in (store, sku)
                ):
                    raise ValueError(
                        "Store and SKU require 1–60 letters, numbers or simple punctuation."
                    )
                if not re.fullmatch(r"-?\d{1,5}", units) or not int(units):
                    raise ValueError(
                        "Units must be a nonzero integer, absolute value below 100,000."
                    )
                if (
                    not re.fullmatch(r"\d{1,4}(\.\d{1,2})?", price)
                    or Decimal(price) <= 0
                ):
                    raise ValueError(
                        "Price must be positive CAD below 10,000 with at most two decimals."
                    )
                valid.append(
                    (
                        reader.line_num,
                        day.isoformat(),
                        store,
                        sku,
                        int(units),
                        int(Decimal(price) * 100),
                    )
                )
            except ValueError as ex:
                errors.append(dict(row=reader.line_num, error=str(ex)))
        if not count:
            raise ValueError("At least one sale or return is required.")
    except (ValueError, csv.Error) as ex:
        errors.append(dict(row=max(1, reader.line_num), error=str(ex)))
    return valid, dict(columns=names[:30], preview=valid[:5], errors=errors, rows=count)


def transform(valid, folder):
    staged = pd.DataFrame(valid, columns="source_row day store sku units price".split())
    staged.day = pd.to_datetime(staged.day)
    with duckdb.connect() as con:
        con.register("raw", staged)
        con.execute("""CREATE TABLE dim_item AS SELECT DISTINCT store,sku FROM raw;
        CREATE TABLE fact_line AS SELECT *,greatest(units,0) sold,greatest(-units,0) returned,
        units*price revenue FROM raw;
        ALTER TABLE fact_line ADD PRIMARY KEY(source_row);
        CREATE VIEW sales AS SELECT * FROM fact_line JOIN dim_item USING(store,sku)""")
        frame = con.sql("SELECT * FROM sales ORDER BY source_row").df()
        assert len(frame) == len(valid) and frame.revenue.sum() == sum(
            r[4] * r[5] for r in valid
        )
        con.execute("COPY sales TO ? (FORMAT PARQUET)", [str(folder / "typed.parquet")])
    return describe(frame)


def describe(frame):
    report = summarize(frame)
    last = frame.day.max()
    history = frame.groupby(["store", "sku"]).day.min()
    recent = (
        frame[frame.day > last - pd.Timedelta(days=28)]
        .groupby(["store", "sku"])
        .sold.sum()
    )
    forecasts = [
        dict(
            store=k[0],
            sku=k[1],
            daily=round(recent.get(k, 0) / 28, 3),
            total=int(recent.get(k, 0)),
        )
        for k, v in history.items()
        if (last - v).days >= 27
    ]
    return dict(
        **report,
        forecast=forecasts,
        start=str((last + pd.Timedelta(days=1)).date()),
        end=str((last + pd.Timedelta(days=28)).date()),
        net=int(frame.revenue.sum()),
        units=int(frame.units.sum()),
        returns=int(frame.returned.sum()),
    )


def history():
    path = DIRECTORY / "ledger.json"
    return (
        json.loads(path.read_text(encoding="utf8"))
        if path.exists()
        else dict(runs=[], active=None)
    )


def upload(text, mapping, commit, append=False):
    valid, check = validate(text, mapping)
    if not commit:
        return check
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    sha = digest(text.encode())
    key = digest((sha + json.dumps(mapping, sort_keys=True)).encode())
    with FileLock(str(DIRECTORY / "writer.lock")):
        state = history()
        entry = dict(
            hash=sha,
            key=key,
            rows=check["rows"],
            id=uuid.uuid4().hex,
            at=datetime.now(timezone.utc).isoformat(),
            errors=check["errors"][:25],
        )
        active = state["active"]
        prior = active.get("batches", [active["key"]]) if append and active else []
        if (
            prior
            and key not in prior
            and valid
            and min(r[1] for r in valid) <= active["last"]
        ):
            check["errors"].append(
                dict(
                    row=next(r[0] for r in valid if r[1] <= active["last"]),
                    error="Append requires dates after "
                    + active["last"]
                    + ". Choose a separate snapshot for corrections.",
                )
            )
            entry["errors"] = check["errors"][:25]
        entry["append"] = append
        entry["parent"] = active["key"] if active else None
        if check["errors"]:
            entry["status"] = "Rejected"
        elif key in prior:
            entry["status"] = "Reused"
        else:
            folder = DIRECTORY / key
            folder.mkdir(exist_ok=True)
            report = folder / "summary.json"
            if report.exists():
                entry["status"] = "Reused"
            else:
                entry["status"] = "Imported"
                (folder / "raw.csv").write_bytes(text.encode())
                atomic(folder / "mapping.json", mapping)
                atomic(report, transform(valid, folder))
            batches = [*prior, key]
            version = digest("|".join(batches).encode()) if prior else key
            summary = json.loads(report.read_text())
            if prior:
                with duckdb.connect() as db:
                    frame = db.read_parquet(
                        [str(DIRECTORY / k / "typed.parquet") for k in batches]
                    ).df()
                if (
                    len(frame) != active["rows"] + len(valid)
                    or int(frame.revenue.sum()) != active["net"] + summary["net"]
                ):
                    raise ValueError("Append reconciliation failed")
                summary = describe(frame)
                entry["status"] = "Appended"
            state["active"] = dict(key=version, hash=sha, batches=batches, **summary)
            atomic(DIRECTORY / "versions" / (version + ".json"), state["active"])
        entry["version"] = state["active"]["key"] if state["active"] else None
        state["runs"] = [entry, *state["runs"][:49]]
        atomic(DIRECTORY / "ledger.json", state)
        return dict(**check, status=entry["status"])
