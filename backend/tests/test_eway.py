"""GST e-way bill statistics: workbook parsing (GSTN layout) and the state summary."""
import io
from datetime import date

import openpyxl
import pytest

from app.pipeline.eway import financial_years, parse_xlsx, state_codes
from app.pipeline.load import SEED_DIR
from tests.conftest import ADMIN, fresh_db


def _book(rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["EWAY BILL STATISITICS  FOR THE PERIOD APR - 2026 TO MAR- 2027"])
    ws.append([])
    ws.append(["State Code", "STATE NAME", "Year", "Month", "WITHIN-STATE", None, None, "OUTGOING TO OTHER STATES"])
    ws.append([None, None, None, None, "NO.OF SUPPLIERS", "NO.OF EWB", "ASSESSABLE VALUE\n(Rs. In Crore)"])
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


ROWS = [(27, "MAHARASHTRA", 2026, 9, 206332, 14986830, 346940.6, 144359, 7430924, 268782.4, 266801, 5070775, 273008.2),
        (27, "MAHARASHTRA", 2026, 10, 218878, 16918425, 388326.5, 150796, 7738195, 285698.8, 284268, 5678143, 291652.5),
        (24, "GUJARAT", 2026, 10, 1, 2, 3.0, 1, 2, 300000.0, 1, 2, 3.0),
        (26, "DADRA AND NAGAR HAVELI", 2026, 10, 1, 2, 3.0, 1, 2, 3.0, 1, 2, 3.0)]


def test_parse_gstn_layout():
    rows, unknown = parse_xlsx(_book(ROWS), state_codes(SEED_DIR))
    assert unknown == set() and len(rows) == 12
    mh = [r for r in rows if r.state_code == "MH" and r.month == date(2026, 10, 1)]
    assert {r.flow: (r.bills, r.value_rs_cr) for r in mh} == {
        "WITHIN": (16918425, 388326.5), "OUTGOING": (7738195, 285698.8), "INCOMING": (5678143, 291652.5)}


def test_financial_year_files():
    assert financial_years(date(2026, 12, 26)) == ["2026-27"]
    assert financial_years(date(2027, 4, 20)) == ["2027-28", "2026-27"]       # new file may still be empty in April


@pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
def test_state_summary_rank_and_changes():
    from app.api.eway import eway
    from app.pipeline import load as L
    from app.pipeline.eway import load
    with fresh_db("agrimind_test_eway") as conn:
        L.seed_reference(conn)
        rows, _ = parse_xlsx(_book(ROWS), state_codes(SEED_DIR))
        load(conn, rows, "test.xlsx")
        mh = eway("MH", conn)
        assert mh["latest"]["month"] == "2026-10-01" and mh["latest"]["outgoing"]["value_change_pct"] == 6.3
        assert mh["latest"]["net_out_rs_cr"] == 285699 - 291652 and mh["outgoing_rank"] == 2   # Gujarat 3 lakh cr first
        assert [m["month"] for m in mh["months"]] == ["2026-09-01", "2026-10-01"]
        assert mh["india"]["outgoing"][-1]["value_rs_cr"] == round(285698.8 + 300000 + 3)
