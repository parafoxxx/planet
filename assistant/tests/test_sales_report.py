import json
from pathlib import Path
import pytest
from app.actions import sales_report as sales
from app.actions.apps import Clarify


def test_local_report(tmp_path):
    src = tmp_path / "sales.csv"
    src.write_text("Date,City,Product,Units,Notes\n2026-01-01,Mumbai,Tea,12,private\n"
                   "2026-01-01,Mumbai,Tea,3,redacted\n"
                   "2026-01-02,Delhi,</script><img>,5,private\n", encoding="utf-8-sig")
    rows = sales.aggregate(src)
    assert rows[0] == ["2026-01-01", "Mumbai", {"Tea": 15}]
    report = sales.create(src)
    assert sales.create(src) != report
    html = report.read_text(encoding="utf8")
    assert "</script><img>" not in html and "private" not in html
    assert json.loads(html.split('id="data">')[1].split("</script>")[0]) == rows


@pytest.mark.parametrize("bad", ["", "date,City,City,Product", "Date,City,Product\nx,,",
                                 "Date,City,Product,Units\n2025-01-01,A,B,-1"])
def test_bad_sales(tmp_path, bad):
    src = tmp_path / "sales.csv"
    src.write_text(bad)
    with pytest.raises(Clarify):
        sales.create(src)
    assert not list(tmp_path.glob("*.html"))


def test_intent():
    assert sales.requested("Build a sales report")
    assert sales.requested("Planet, is CSV ka dashboard bana do.")
    assert sales.requested("इस फाइल का डैशबोर्ड बना दो।")
    assert not sales.requested("don't build a report")
    assert not sales.requested("send the report")
    assert not sales.accepts(Path("test.csv"))

