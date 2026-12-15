"""Reproducible simulation, immutable warehouse snapshots and publication."""

import hashlib
import json
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from filelock import FileLock

from . import layers

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("MERIDIAN_HOME", ROOT / ".local")).resolve()
ASOF = pd.Timestamp("2025-09-01")
SEED = 416
SUPPLIER = "Northline"
CATALOG = {
    "Pantry": "Earl Grey Tea|Maple Granola|Wildflower Honey|Oat Clusters|Almond Butter|Sea Salt Crackers|Olive Oil|Dark Roast Coffee",
    "Home": "Stoneware Mug|Linen Tea Towel|Cedar Candle|Glass Canister|Cotton Apron|Oak Serving Board|Ceramic Bowl|Wool Throw",
    "Outdoors": "Trail Bottle|Insulated Flask|Day Hike Socks|Canvas Tote|Picnic Blanket|Travel Tumbler|Packable Cap|Lunch Cooler",
    "Care": "Citrus Hand Wash|Shea Hand Cream|Mineral Soak|Bamboo Brush|Lavender Soap|Mint Shampoo|Rose Lip Balm|Body Lotion",
    "Desk": "Graph Notebook|Gel Pen Set|Desk Pad|Weekly Planner|Brass Clips|Felt Pencil Case|Dot Journal|Letter Tray",
}
STORES = ["Queen West", "Leslieville", "Port Credit"]
SUPPLIERS = [SUPPLIER, "Harbour Goods", "Pine & Co.", "Eastbank"]


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + uuid.uuid4().hex[:16] + ".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False, indent=2), encoding="utf8")
    os.replace(tmp, path)


def simulate(stores=3, skus=40, days=549, seed=SEED):
    rng = np.random.default_rng(seed)
    catalog = [
        (dep, name) for dep, names in CATALOG.items() for name in names.split("|")
    ]
    j = np.arange(skus)
    cost = rng.integers(280, 1450, skus)
    price = (cost * rng.uniform(1.35, 2.15, skus)).round().astype(int)
    pack = rng.choice([4, 6, 8, 12], skus)
    base = rng.uniform(2, 10, skus)
    base[j % 9 == 7] *= 0.06
    n = stores * skus
    ids = np.arange(n)
    rows = []
    for i in ids:
        k = i % skus
        dept, name = catalog[k % 40]
        rows.append(
            (
                i,
                f"MR-{1001 + k}",
                STORES[i // skus] if i // skus < 3 else f"Branch {i // skus + 1}",
                dept,
                name,
                SUPPLIERS[k % 4],
                int(cost[k]),
                int(price[k]),
                int(pack[k]),
                [5, 3, 7, 4][k % 4],
                5 + k % 10,
            )
        )
    prod = pd.DataFrame(
        rows,
        columns="id sku store department name supplier cost price pack lead cap".split(),
    )
    dates = pd.date_range(end=ASOF - pd.Timedelta(days=1), periods=days)
    rate = base[ids % skus] * np.take([1.12, 0.94, 0.81], ids // skus % 3)
    leads = prod.lead.to_numpy()
    packs = prod.pack.to_numpy()
    start = np.where(ids % skus == skus - 1, max(0, days - 74), 0)
    pending = np.zeros((days + 15, n), dtype="int32")
    inv = np.ceil(rate * 10).astype(int) * (start == 0)
    ledger = np.empty((days, n, 7), dtype="int32")
    demand = np.empty((days, n), dtype="int32")
    orders = []
    for t, date in enumerate(dates):
        promo = ((t + (ids % skus) * 17) % 61 < 6) & (t >= start)
        factor = 1 + 0.22 * np.sin((date.dayofyear + ids % skus * 6) * 2 * np.pi / 365)
        factor *= [0.83, 0.84, 0.95, 1, 1.16, 1.41, 1.09][date.weekday()]
        demand[t] = rng.poisson(rate * factor * (1 + 0.72 * promo) * (t >= start))
        available = inv + pending[t]
        sold = np.minimum(demand[t], available)
        returned = rng.binomial(sold, 0.014)
        close = available - sold + returned
        ledger[t] = np.column_stack(
            [inv, pending[t], sold, returned, close, promo, t >= start]
        )
        inv = close
        if date.weekday() == 0:
            disrupted = (t // 7 % 11 == 5) & (ids % skus % 4 == 0)
            eta = leads + 4 * disrupted
            target = rate * (leads + rng.uniform(6, 11, n))
            qty = (
                np.maximum(
                    0, np.ceil((target - inv - pending[t + 1 : t + 12].sum(0)) / packs)
                ).astype(int)
                * packs
            )
            qty *= t >= start
            pending[t + eta, ids] += qty
            orders.extend(
                (int(i), date, date + pd.Timedelta(days=int(eta[i])), int(qty[i]))
                for i in np.flatnonzero(qty)
            )
    frame = pd.DataFrame(
        ledger.reshape(-1, 7),
        columns="opening received sold returned closing promo active".split(),
    )
    frame["id"] = np.tile(ids, days)
    frame["day"] = np.repeat(dates.to_numpy(), n)
    orders = pd.DataFrame(orders, columns=["id", "ordered", "arrival", "qty"])
    return prod, frame, orders, demand


@contextmanager
def stage(home):
    # Use the parent directory's access rules so future sessions can read the snapshot.
    folder = home / ("building-" + uuid.uuid4().hex)
    folder.mkdir()
    try:
        yield folder
    finally:
        if not any(folder.iterdir()):
            folder.rmdir()


def build(home=HOME, **sizes):
    home.mkdir(exist_ok=True, parents=True)
    sql = layers.sql_text()
    version = digest(
        (
            sql
            + Path(layers.__file__).read_text()
            + str(sorted(sizes.items()))
            + Path(__file__).read_text()
        ).encode()
    )[:16]
    dest = home / version
    with FileLock(str(home / "writer.lock")):
        if not dest.exists():
            then = time.perf_counter()
            with stage(home) as tmp:
                p = Path(tmp) / "snapshot"
                p.mkdir()
                prod, frame, orders, latent = simulate(**sizes)
                np.save(p / "replay_only.npy", latent)
                with duckdb.connect(str(p / "mart.duckdb")) as db:
                    db.execute("SET threads=4")
                    for name, table in zip(
                        ["products", "daily", "shipments"], [prod, frame, orders]
                    ):
                        layers.validate(table, name)
                        db.register("raw", table)
                        file = p / (name + ".parquet")
                        db.execute("COPY raw TO ? (FORMAT PARQUET)", [str(file)])
                        db.read_parquet(str(file)).create_view("raw_" + name)
                    db.execute(sql)
                    count, sold, quality = layers.reconcile(db, prod, frame, orders)
                hashes = {f.name: digest(f.read_bytes()) for f in p.glob("*.parquet")}
                atomic(
                    p / "manifest.json",
                    dict(
                        version=version,
                        quality=quality,
                        sql_hash=digest(sql.encode()),
                        run=uuid.uuid4().hex,
                        files=hashes,
                        hash=digest(json.dumps(hashes, sort_keys=True).encode()),
                        rows=count,
                        orders=len(orders),
                        units=sold,
                        seed=sizes.get("seed", SEED),
                        seconds=time.perf_counter() - then,
                    ),
                )
                os.replace(p, dest)
    return dest


class Retail:
    def __init__(self, home=HOME, **sizes):
        self.path = build(home, **sizes)
        self.meta = json.loads((self.path / "manifest.json").read_text())
        with duckdb.connect(str(self.path / "mart.duckdb"), read_only=True) as con:
            self.items = (
                con.sql("select * from dim_item order by id").df().to_dict("records")
            )
            self.orders = con.sql("select * from fact_order order by ordered,id").df()
            self.frame = con.sql("select * from fact_day order by day,id").df()
            self.sales = con.sql("select * from sales order by day,id").df()
        self.n = len(self.items)
        self.dates = pd.DatetimeIndex(self.frame.day.unique())
        self.y = self.matrix("sold").astype(float)
        self.promos = np.array(
            [
                ((t + np.arange(self.n) % sizes.get("skus", 40) * 17) % 61 < 6)
                for t in range(len(self.dates) + 28)
            ],
            float,
        )
        self.promos[: len(self.y)] = self.matrix("promo")

    def matrix(self, key):
        return self.frame[key].to_numpy().reshape(-1, self.n)

    def snapshot(self, t):
        date = self.dates[0] + pd.Timedelta(days=t)
        receipts = np.zeros((self.n, 28), int)
        for r in self.orders[
            (self.orders.ordered < date) & (self.orders.arrival >= date)
        ].itertuples():
            receipts[r.id, (r.arrival - date).days] += r.qty
        return self.matrix("closing")[t - 1].copy(), receipts
