import json
import re
import duckdb
import pytest
from meridian.data import ROOT
from meridian.evidence import report
from meridian.star import export


def test_render_reproducible():
    text = report()
    assert "78.11%" in text and "18.366" in text and "−" in text
    assert text == (ROOT / "BENCHMARKS.md").read_text(encoding="utf8")


def test_bi_handoff(tmp_path):
    manifest = export(tmp_path)
    dax = (ROOT / "bi/Measures.dax").read_text()
    theme = json.loads((ROOT / "bi/Meridian.json").read_text())
    assert len(set(theme["dataColors"])) >= 4
    measures = re.findall(r"MEASURE (\w+)\[([^\]]+)\]", dax)
    assert len(measures) == len(set(measures)) >= 25
    with duckdb.connect() as db:
        for name in manifest["tables"]:
            table = db.read_parquet(str(tmp_path / (name + ".parquet")))
            for table_name, field in re.findall(r"(\w+)\[([^\]]+)\]", dax):
                assert table_name in manifest["tables"]
                if table_name == name and (name, field) not in measures:
                    assert field in table.columns
            table.create_view(name)
        current = db.sql("""select sum(revenue),sum(margin),sum(units)
          from FactSales where day between '2025-08-04' and '2025-08-31'""").fetchone()
        assert current == (28756209, 11534150, 19814)
        assert (
            db.sql(
                "select sum(revenue) from FactSales where day between '2025-07-07' and '2025-08-03'"
            ).fetchone()[0]
            == 27935998
        )
        turns = db.sql("""select (select sum(cogs) from FactSales where day>='2025-08-04')/avg(stock)
            from (select day,sum(investment) stock from FactStock where day>='2025-08-04' group by day)""").fetchone()[
            0
        ]
        assert turns == pytest.approx(4.92219498)
        for name in ["FactSales", "FactStock", "FactForecast", "FactDelivery"]:
            key = "ordered" if name == "FactDelivery" else "day"
            assert (
                db.sql(
                    f"select count(*)-count(distinct ({key},store,sku)) from {name}"
                ).fetchone()[0]
                == 0
            )
