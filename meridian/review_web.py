"""Request-scoped adapter and fully reconciled review download."""

import csv
import io
import json
from typing import Annotated
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import Field, ValidationError
from starlette.concurrency import run_in_threadpool
from .review_input import Strict, Basket, worked, parse, COLUMNS
from .review import calculate, input_id
from .policy import Limits

Quantity = Annotated[int, Field(ge=0, le=99999)]


class Example(Strict):
    budget: str = "360.00"
    receipt: bool = True
    edits: dict[str, Quantity] | None = None


class Private(Strict):
    basket: Basket
    preview_id: str = ""
    edits: dict[str, Quantity] | None = None


def sheet(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + value
    return value


def export(result, terms):
    # One row per SKU and case. Keep fractional expected cents until display.
    output = io.StringIO(newline="")
    fields = "run source version input_hash solver_hash store supplier asof origin arrival end lead budget holding forecast seed choice".split()
    base = {k: result[k] for k in fields}
    base.update(
        currency="CAD",
        money_unit="cents",
        review_days=7,
        quantile=0.90,
        service_premium=0,
        objective="sales margin less nightly holding",
        inventory="retains landed value; no terminal adjustment",
        coverage="last 42 days, at least 28 available and half positive",
        search="full packs up to lesser of request and cap",
        checks=" | ".join(result["blocked"]),
        confirmations=json.dumps(
            terms.model_dump(
                exclude={
                    "supplier",
                    "store",
                    "asof",
                    "lead",
                    "holding",
                    "budget",
                    "currency",
                    "review",
                }
            ),
            sort_keys=True,
        ),
        optimizer_status=result["status"],
        solver_method=result["diagnostics"].get("method"),
        solver_gap=result["diagnostics"].get("gap"),
        solver_termination=result["diagnostics"].get("termination"),
    )
    writer = None
    for key, case in result["cases"].items():
        for r, line in zip(result["rows"], case["lines"], strict=True):
            record = {
                **base,
                "case": key,
                "case_status": (
                    "Buyer edit · uncertified"
                    if key == "edit"
                    else result["status"]
                    if key == "optimizer"
                    else key
                ),
                "selected": key == result["choice"],
                "case_scored": case["scored"],
                "case_feasible": case["feasible"],
                "case_problems": " | ".join(case["issues"]),
                "case_spend": case["spend"],
                "case_known_spend": case["known"],
                "case_served": case["served"],
                "case_fill": case["fill"],
                "case_contribution": case["contribution"],
                **{
                    k: v
                    for k, v in r.items()
                    if k not in {"issues", "receipts", "reason"}
                },
                "receipts": " | ".join(r["receipts"]),
                "item_warnings": " | ".join(r["issues"]),
                "recommendation_reason": r["reason"],
                "line_warnings": " | ".join(line["issues"]),
                **{
                    k: line.get(k)
                    for k in (
                        "units",
                        "spend",
                        "served",
                        "demand",
                        "held",
                        "ending",
                        "contribution",
                    )
                },
            }
            if writer is None:
                writer = csv.DictWriter(output, fieldnames=list(record))
                writer.writeheader()
            writer.writerow({k: sheet(v) for k, v in record.items()})
    return output.getvalue()


def run(action, raw):
    if action == "example":
        data = Example.model_validate(raw)
        payload = worked(data.budget, data.receipt)
        source = "Synthetic worked example"
    else:
        data = Private.model_validate(raw)
        payload = data.basket
        source = "Private local files"
    parsed, preview = parse(payload)
    if not parsed:
        if action == "preview":
            return preview
        raise HTTPException(422, detail=preview["errors"])
    limits = Limits()
    if action == "preview":
        preview.update(
            preview_id=input_id(parsed, source, limits.seconds),
            blocked=parsed.blocked,
            submitted=[
                dict(
                    sku=sku,
                    units=parsed.draft.get(sku),
                    cost=it["cost"],
                    pack=it["pack"],
                )
                for sku, it in sorted(parsed.items.items())
            ],
        )
        return preview
    if action == "calculate" and data.preview_id != input_id(
        parsed, source, limits.seconds
    ):
        raise HTTPException(409, "Inputs changed. Preview this draft again.")
    result = calculate(parsed, source, data.edits, limits)
    result["csv"] = export(result, parsed.terms)
    return result


def install(app, readonly):
    @app.get("/api/review/templates")
    def templates():
        return dict(
            columns=COLUMNS,
            files={name: upload.text for name, upload in worked().files.items()},
            readonly=readonly(),
        )

    @app.post("/api/review/{action}")
    async def review_api(action: str, request: Request):
        if action != "example" and readonly():
            raise HTTPException(403, "Private reviews disabled.")
        if action not in {"preview", "calculate", "example"}:
            raise HTTPException(404)
        try:
            raw = await request.json()
            result = await run_in_threadpool(run, action, raw)
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except ValidationError as ex:
            errors = []
            for err in ex.errors(include_input=False, include_url=False)[:10]:
                field = ".".join(str(v) for v in err["loc"])
                errors.append(
                    {"file": "settings", "row": 0, "error": field + " · " + err["msg"]}
                )
            raise HTTPException(422, detail=errors) from None
        except (ValueError, RecursionError):
            raise HTTPException(
                422, "Check the fields and file encoding, then preview again."
            ) from None
        except ArithmeticError:
            raise HTTPException(
                409, "Totals did not reconcile. No recommendation was issued."
            ) from None

    @app.middleware("http")
    async def private_response(request: Request, call_next):
        if not request.url.path.startswith("/api/review/"):
            return await call_next(request)
        if (
            readonly()
            and request.method == "POST"
            and request.url.path != "/api/review/example"
        ):
            return Response(status_code=403, headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
