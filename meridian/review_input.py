"""Strict file boundary for a single unplaced purchase order. Never writes uploads."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

COLUMNS = {
    "items": "sku on_hand_units landed_cost_cad net_sale_price_cad units_per_pack max_packs".split(),
    "sales": "date sku units_sold in_stock".split(),
    "inbound": "line_id sku due_date outstanding_units".split(),
    "draft": ["sku", "units"],
}
MAX_ROWS = {"items": 60, "sales": 20000, "inbound": 500, "draft": 60}
MAX_BYTES = 750000


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Files(Strict):
    text: str = Field(max_length=MAX_BYTES)
    mapping: dict[str, str] = Field(default_factory=dict, max_length=6)


class Terms(Strict):
    store: str
    supplier: str
    asof: str
    budget: str
    lead: int = Field(ge=0, le=21)
    holding: str
    currency: str = "CAD"
    review: int = 7
    landed: bool = False
    simple: bool = False
    inbound_complete: bool = False
    history_complete: bool = False
    list_complete: bool = False
    missing_zero: bool = False
    no_open: bool = False
    separate: bool = False


class Basket(Strict):
    terms: Terms
    files: dict[str, Files] = Field(max_length=4)


@dataclass(frozen=True)
class Parsed:
    terms: Terms
    day: date
    cash: int
    holding: int
    items: dict
    sales: dict
    receipts: list
    draft: dict
    blocked: list[str]


def identifier(value):
    if not re.fullmatch(r"[\w][\w. '&-]{0,59}", value):
        raise ValueError(
            "Use 1–60 characters starting with a letter, digit or underscore. Use simple punctuation."
        )
    return value


def calendar(value):
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use YYYY-MM-DD in 2000–2099.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("Invalid calendar date.") from None


def cents(value, maximum=999999):
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", value):
        raise ValueError("Enter a nonnegative CAD amount with at most two decimals.")
    amount = int(Decimal(value) * 100)
    if amount > maximum:
        raise ValueError(f"Maximum CAD {maximum / 100:.2f}.")
    return amount


def count(value, low=0, high=99999):
    if not re.fullmatch("[0-9]{1,6}", value) or not low <= int(value) <= high:
        raise ValueError(f"Use a whole number from {low} to {high}.")
    return int(value)


def stock(value):
    if value not in {"1", "0"}:
        raise ValueError("Use 1 for fully in stock or 0 for unavailable.")
    return value == "1"


TYPES = {
    "sku": identifier,
    "line_id": identifier,
    "date": calendar,
    "due_date": calendar,
    "on_hand_units": count,
    "landed_cost_cad": lambda x: cents(x) if x else None,
    "net_sale_price_cad": cents,
    "units_per_pack": lambda x: count(x, 1, 999),
    "max_packs": lambda x: count(x, 0, 100),
    "units_sold": count,
    "in_stock": stock,
    "outstanding_units": lambda x: count(x, 1),
    "units": count,
}


def read_file(kind, upload, errors):
    info = dict(columns=[], preview=[], rows=0)
    result = []

    def issue(row, message):
        if len(errors) < 60:
            errors.append(dict(file=kind, row=row, error=message))

    if not upload:
        issue(1, f"Choose {kind}.csv.")
        return info, result
    data = upload.text.lstrip("\ufeff")
    if "\0" in data or "\ufffd" in data or len(data.encode("utf8")) > MAX_BYTES:
        issue(1, "Use valid UTF-8 without null bytes, at most 750,000 bytes.")
        return info, result
    reader = csv.reader(io.StringIO(data, newline=""), strict=True)
    try:
        names = next(reader, [])
        if (
            not 1 <= len(names) <= 30
            or len(set(names)) != len(names)
            or any(not n.strip() or len(n) > 80 for n in names)
        ):
            raise ValueError(
                "Use 1–30 distinct nonempty headers, at most 80 characters each."
            )
        info["columns"] = names
        fields = COLUMNS[kind]
        selected = [upload.mapping.get(k, k) for k in fields]
        if (
            set(upload.mapping) - set(fields)
            or len(set(selected)) != len(fields)
            or not set(selected) <= set(names)
        ):
            issue(1, "Map each required field to a different existing column.")
            info["preview"] = [row[:30] for _, row in zip(range(3), reader)]
            return info, result
        positions = [names.index(n) for n in selected]
        for row in reader:
            info["rows"] += 1
            if info["rows"] > MAX_ROWS[kind]:
                raise ValueError(f"Maximum {MAX_ROWS[kind]} rows.")
            if info["rows"] <= 3:
                info["preview"].append(row[:30])
            if len(row) != len(names):
                issue(reader.line_num, "Column count differs from the header.")
                continue
            parsed = {}
            for k, i in zip(fields, positions):
                try:
                    parsed[k] = TYPES[k](row[i].strip())
                except ValueError as ex:
                    issue(reader.line_num, f"{k} · {ex}")
            if len(parsed) == len(fields):
                result.append((reader.line_num, parsed))
    except (ValueError, csv.Error) as ex:
        issue(max(reader.line_num, 1), str(ex))
    return info, result


def parse(payload):
    t = payload.terms
    errors = []

    def issue(kind, row, message):
        if len(errors) < 60:
            errors.append(dict(file=kind, row=row, error=message))

    def term(name, convert):
        try:
            return convert(getattr(t, name))
        except ValueError as ex:
            issue("settings", 0, f"{name} · {ex}")

    term("store", identifier)
    term("supplier", identifier)
    day = term("asof", calendar)
    cash = term("budget", lambda v: cents(v, 100000000))
    holding = term("holding", cents)
    if t.currency != "CAD" or t.review != 7:
        issue("settings", 0, "Only CAD and a seven-day review are supported.")
    if set(payload.files) - set(COLUMNS):
        issue("settings", 0, "Use only the four order files.")
    preview = dict(files={}, errors=errors)
    items, sales, receipts, draft = {}, {}, [], {}
    seen = set()
    for kind in COLUMNS:
        info, rows = read_file(kind, payload.files.get(kind), errors)
        preview["files"][kind] = info
        for n, r in rows:
            sku = r["sku"]
            key = (kind, r["line_id"] if kind == "inbound" else sku, r.get("date"))
            if key in seen:
                issue(kind, n, "Duplicate key. Keep only one row per key.")
                continue
            seen.add(key)
            if kind != "items" and sku not in items:
                issue(kind, n, "Unknown SKU. Match items.csv exactly.")
            if kind == "items":
                items[sku] = dict(
                    sku=sku,
                    stock=r["on_hand_units"],
                    cost=r["landed_cost_cad"],
                    price=r["net_sale_price_cad"],
                    pack=r["units_per_pack"],
                    cap=r["max_packs"],
                    lead=t.lead,
                    supplier=t.supplier,
                )
            elif kind == "sales":
                if day and r["date"] > day:
                    issue(kind, n, "Sales after close are outside this review.")
                if not r["in_stock"] and r["units_sold"]:
                    issue(
                        kind,
                        n,
                        "Unavailable days must have zero fulfilled units. Resolve partial days first.",
                    )
                sales[sku, r["date"]] = r["units_sold"] if r["in_stock"] else None
            elif kind == "inbound":
                if day and r["due_date"] <= day:
                    issue(
                        kind,
                        n,
                        "Overdue or already due. Resolve delivery and update closing inventory.",
                    )
                if t.no_open:
                    issue(
                        kind,
                        n,
                        "Receipt contradicts the no-open-deliveries confirmation.",
                    )
                receipts.append(r)
            else:
                draft[sku] = r["units"]
    if not items:
        issue("items", 1, "Supply at least one item.")
    if errors:
        return None, preview
    blocked = [
        msg
        for ok, msg in [
            (t.landed, "Confirm fully landed costs."),
            (t.simple, "Resolve unsupported order constraints before comparing."),
            (t.inbound_complete, "Confirm all receipts known at close are included."),
            (t.history_complete, "Confirm historical sales coverage."),
            (
                t.separate,
                "Confirm draft quantities are unplaced and exclude commitments.",
            ),
            (
                receipts or t.no_open,
                "Confirm no open deliveries or include outstanding receipts.",
            ),
            (
                t.list_complete or set(draft) == set(items),
                "Confirm the complete product list before treating absent draft lines as zero.",
            ),
        ]
        if not ok
    ]
    if t.list_complete:
        for sku in items:
            draft.setdefault(sku, 0)
    return Parsed(
        t, day, cash, holding, items, sales, receipts, draft, blocked
    ), preview


def worked(budget="360.00", receipt=True):
    terms = Terms(
        store="Harbour Shop",
        supplier="Field & Finch",
        asof="2026-11-30",
        budget=budget,
        lead=3,
        holding="0.02",
        landed=True,
        simple=True,
        inbound_complete=True,
        history_complete=True,
        list_complete=True,
        no_open=not receipt,
        separate=True,
    )
    raw = {
        "items": "A,8,12,24,6,6\nB,4,10,25,6,6\nC,3,20,28,4,6\n",
        "draft": "A,6\nB,12\nC,8\n",
        "inbound": "BC1,B,2026-12-02,12\n" if receipt else "",
        "sales": "".join(
            f"{date(2026, 11, 30) - timedelta(days=d)},{sku},{rate},1\n"
            for d in reversed(range(56))
            for sku, rate in zip("ABC", [2, 1, 1])
        ),
    }
    return Basket(
        terms=terms,
        files={
            k: Files(text=",".join(COLUMNS[k]) + "\n" + rows) for k, rows in raw.items()
        },
    )
