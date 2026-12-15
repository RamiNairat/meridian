"""Pure order review. No catalogue, trained models, uploads or decision caches."""

import hashlib
import json
import logging
from contextvars import ContextVar
from datetime import timedelta
from pathlib import Path

import numpy as np

from . import policy
from .review_input import Parsed

DRAWS = 128
SEED = 2201
METHOD = "42-day available-day mean · 128 independent daily bootstrap paths"
VERSION = "review-2.2.0"
SOLVER = hashlib.sha256(Path(policy.__file__).read_bytes()).hexdigest()
# Suppress the legacy solver's financial diagnostics only inside a review call.
# The diagnostics still go to that buyer in the response.
_reviewing = ContextVar("reviewing", default=False)


class ReviewPrivacy(logging.Filter):
    def filter(self, record):
        return not (
            _reviewing.get()
            and record.getMessage().startswith('{"event": "optimization"')
        )


logging.getLogger("uvicorn.error").addFilter(ReviewPrivacy())


def history(p: Parsed, sku):
    days = [(sku, p.day - timedelta(days=i)) for i in reversed(range(42))]
    sample = [p.sales[k] for k in days if p.sales.get(k) is not None]
    missing = sum(k not in p.sales for k in days)
    unavailable = 42 - len(sample) - missing
    positive = sum(x > 0 for x in sample)
    problems = []
    if len(sample) < 28:
        problems.append(f"Only {len(sample)} of 28 required in-stock days.")
    if sample and positive * 2 < len(sample):
        problems.append(f"Sparse demand on {positive} of {len(sample)} in-stock days.")
    return (
        sample,
        dict(
            available=len(sample),
            unavailable=unavailable,
            missing=missing,
            missing_sales="zero, availability unknown"
            if p.terms.missing_zero
            else "unknown",
            zero=len(sample) - positive,
            positive=positive,
            observed=sum(sample),
            daily=sum(sample) / len(sample) if sample else None,
        ),
        problems,
    )


def draws(sample, sku, horizon):
    # Stable by SKU, independent of file order, budget and competing products.
    key = int.from_bytes(hashlib.sha256(sku.encode()).digest()[:8], "little")
    return np.random.default_rng([SEED, key]).choice(sample, (DRAWS, horizon))


def prepare(p: Parsed):
    h = p.terms.lead + 7
    lines = []
    paths = []
    rows = []
    blocked = list(p.blocked)
    for sku, it in sorted(p.items.items()):
        sample, hist, problems = history(p, sku)
        if not it["cost"]:
            problems.append("Supply a positive landed cost.")
        elif it["price"] <= it["cost"]:
            problems.append("Nonpositive unit margin. Review manually.")
        inbound = [r for r in p.receipts if r["sku"] == sku]
        due = np.zeros(h, dtype=np.int64)
        for r in inbound:
            d = (r["due_date"] - p.day).days - 1
            if 0 <= d < h:
                due[d] += r["outstanding_units"]
        events = [
            f"{r['line_id']} · {r['outstanding_units']} on {r['due_date']}"
            for r in inbound
        ]
        row = dict(
            **it,
            **hist,
            draft=p.draft.get(sku),
            inbound=int(due.sum()),
            receipts=events,
            later=sum(r["outstanding_units"] for r in inbound) - int(due.sum()),
            issues=problems,
            early=None,
            request=None,
        )
        rows.append(row)
        if not problems and not p.blocked:
            path = draws(sample, sku, h)
            line = policy.options(
                [it],
                [it["stock"]],
                due[None, :],
                path[:, :, None],
                delay=0,
                service=0.90,
                holding=p.holding,
            )[0]
            row.update(request=line.request, early=line.early)
            paths.append(path)
            lines.append(line)
    if len(lines) != len(rows) and any(r["issues"] for r in rows):
        blocked.append("Resolve every unscored item before comparing the basket.")
    return rows, lines, paths, blocked


def walk(line, path, units, holding):
    """Direct forward pass over every day, including orders above the request grid."""
    stock = np.full(len(path), line.stock, dtype=np.int64)
    sold = held = 0
    for d, incoming in enumerate(line.inbound):
        stock += int(incoming) + (units if d == line.lead else 0)
        served = np.minimum(stock, path[:, d])
        stock -= served
        sold += int(served.sum())
        held += int(stock.sum())
    margin = line.item["price"] - line.item["cost"]
    profit = margin * sold - holding * held
    return dict(
        served=sold / len(path),
        held=held / len(path),
        contribution=profit / len(path),
        ending=float(stock.mean()),
        demand=float(path.sum() / len(path)),
    )


def verify(rows, paths, p, units, totals):
    """Second implementation for every scored column. Derive shortages from the
    running maximum deficit including the actual order, without using option gains."""
    cost = 0
    served = held = profit = demand = ending = 0
    for row, path, q, result in zip(rows, paths, units, totals["lines"], strict=True):
        sku = row["sku"]
        item = p.items[sku]
        if q % item["pack"] or q > item["pack"] * item["cap"] or q < 0:
            raise ArithmeticError("Infeasible quantities")
        cost += item["cost"] * q
        receipts = np.zeros(path.shape[1], dtype=np.int64)
        for r in p.receipts:
            n = (r["due_date"] - p.day).days - 1
            if r["sku"] == sku and 0 <= n < len(receipts):
                receipts[n] += r["outstanding_units"]
        receipts[p.terms.lead] += q
        open_balance = item["stock"] + np.cumsum(receipts) - np.cumsum(path, axis=1)
        loss = np.maximum.accumulate(np.maximum(0, -open_balance), axis=1)
        stock = open_balance + loss
        n = int(path.sum() - loss[:, -1].sum())
        carrying = int(stock.sum())
        value = (item["price"] - item["cost"]) * n - p.holding * carrying
        if (
            result["served"] != n / len(path)
            or result["contribution"] != value / len(path)
            or result["held"] != carrying / len(path)
            or result["ending"] != stock[:, -1].mean()
            or result["spend"] != q * item["cost"]
        ):
            raise ArithmeticError("Line totals disagree")
        held += carrying
        served += n
        profit += value
        demand += int(path.sum())
        ending += int(stock[:, -1].sum())
    expected = dict(
        spend=cost,
        served=served / DRAWS,
        held=held / DRAWS,
        contribution=profit / DRAWS,
        ending=ending / DRAWS,
        demand=demand / DRAWS,
        fill=served / demand if demand else None,
    )
    if cost > p.cash or any(totals[k] != v for k, v in expected.items()):
        raise ArithmeticError("Basket totals disagree")


def score(p, rows, lines, paths, units, enabled):
    issues = []
    detail = []
    for r, q in zip(rows, units, strict=True):
        flags = []
        if q is None:
            flags.append("Missing draft quantity.")
        elif q % r["pack"]:
            flags.append(f"Use full packs of {r['pack']} units.")
        if q is not None and q > r["pack"] * r["cap"]:
            flags.append(f"Exceeds cap of {r['cap']} packs.")
        if not r["cost"]:
            flags.append("Unknown landed spend.")
        issues.extend(f"{r['sku']} · {msg}" for msg in flags)
        detail.append(
            dict(
                units=q,
                spend=q * r["cost"] if q is not None and r["cost"] else None,
                issues=flags,
            )
        )
    known = sum(d["spend"] or 0 for d in detail)
    total = known if all(d["spend"] is not None for d in detail) else None
    if known > p.cash:
        issues.append(
            f"Over budget by {'at least ' if total is None else ''}CAD {(known - p.cash) / 100:,.2f}."
        )
    scored = not issues and enabled
    result = dict(
        lines=detail,
        spend=total,
        known=known,
        issues=issues,
        scored=scored,
        feasible=False if issues else True if enabled else None,
        served=None,
        fill=None,
        contribution=None,
        held=None,
        ending=None,
        demand=None,
    )
    if scored:
        for v, line, path in zip(detail, lines, paths, strict=True):
            v.update(walk(line, path, v["units"], p.holding))
        for field in ("served", "demand", "held", "ending", "contribution"):
            result[field] = sum(d[field] for d in detail)
        result["fill"] = (
            result["served"] / result["demand"] if result["demand"] else None
        )
        verify(rows, paths, p, units, result)
    return result


def input_id(p, source, deadline):
    content = [
        source,
        VERSION,
        SOLVER,
        METHOD,
        SEED,
        DRAWS,
        deadline,
        {
            **p.terms.model_dump(),
            "budget": f"{p.cash // 100}.{p.cash % 100:02d}",
            "holding": f"{p.holding // 100}.{p.holding % 100:02d}",
        },
        p.items,
        sorted((s, str(d), u) for (s, d), u in p.sales.items()),
        sorted(p.receipts, key=lambda r: r["line_id"]),
        p.draft,
    ]
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, default=str).encode()
    ).hexdigest()


def change(row, original, plan):
    q = plan["units"]
    previous = original["units"]
    size = row["pack"]
    n = q // size
    prefix = f"{row['stock']} on hand + {row['inbound']} inbound. "
    if not row["request"]:
        reason = "No extra packs requested at the 90th percentile."
    elif n < min(row["request"], row["cap"]):
        reason = f"Fund {n} of {row['request']} requested packs under cash and contribution limits."
    elif n == row["cap"] and n < row["request"]:
        reason = f"Supply caps the {row['request']}-pack request at {n}."
    elif n > row["request"]:
        reason = f"Draft retained beyond the {row['request']}-pack request."
    else:
        reason = f"{n} pack{'s' if n != 1 else ''} {'meet' if n != 1 else 'meets'} the model request."
    if q == previous:
        reason = "Unchanged. " + reason
    return (
        prefix
        + reason
        + f" Expected sales {plan['served']:.2f} units, closing stock {plan['ending']:.2f}."
    )


def calculate(p: Parsed, source, edits=None, limits=None):
    limits = limits or policy.Limits()
    rows, lines, paths, blocked = prepare(p)
    original = score(p, rows, lines, paths, [r["draft"] for r in rows], not blocked)
    cases = {"draft": original}
    diag = {}
    choice = None
    status = "Checks only"
    if edits is not None and (set(edits) != set(p.items) or blocked):
        raise ValueError("Review every SKU before editing.")
    if not blocked:
        token = _reviewing.set(True)
        try:
            packs, status = policy.optimize(
                lines, p.cash, limits=limits, diagnostics=diag
            )
        finally:
            _reviewing.reset(token)
        for key, quantities in (
            ("greedy", policy.greedy(lines, p.cash)),
            ("optimizer", packs),
        ):
            units = [n * r["pack"] for n, r in zip(quantities, rows, strict=True)]
            cases[key] = score(p, rows, lines, paths, units, True)
            if not cases[key]["scored"]:
                raise ArithmeticError("Unverified allocation")
        choice = "optimizer"
        if (
            original["scored"]
            and original["contribution"] >= cases[choice]["contribution"]
        ):
            choice = "draft"
        if edits is not None:
            cases["edit"] = score(
                p, rows, lines, paths, [edits[r["sku"]] for r in rows], True
            )
        for i, r in enumerate(rows):
            r["reason"] = change(r, original["lines"][i], cases[choice]["lines"][i])
    else:
        for row in rows:
            row["reason"] = " ".join(row["issues"] or blocked)
    identity = input_id(p, source, limits.seconds)
    key = [identity, cases, status, choice]
    run = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]
    return dict(
        source=source,
        run=run,
        input_hash=identity,
        version=VERSION,
        solver_hash=SOLVER,
        store=p.terms.store,
        supplier=p.terms.supplier,
        asof=str(p.day),
        budget=p.cash,
        lead=p.terms.lead,
        holding=p.holding,
        origin=str(p.day + timedelta(days=1)),
        arrival=str(p.day + timedelta(days=p.terms.lead + 1)),
        end=str(p.day + timedelta(days=p.terms.lead + 7)),
        forecast=METHOD,
        seed=SEED,
        rows=rows,
        cases=cases,
        choice=choice,
        status=status,
        diagnostics=diag,
        blocked=blocked,
    )
