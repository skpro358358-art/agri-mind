"""Global tab: the world's top onion exporters (UN Comtrade yearly data, real 2025 sample)."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.connectors.comtrade import AnnualRecord, parse_annual
from app.pipeline.world import exporter_years, fetch_exporters, load_exporters
from tests.conftest import ADMIN, fresh_db

FIX = json.loads((Path(__file__).parent / "fixtures" / "comtrade_annual_onion_2025.json").read_text(encoding="utf-8"))
pytestmark_db = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


def test_parse_annual_real_rows_and_skips_split_rows():
    rows = parse_annual(FIX["world"])
    nl = rows[0]
    assert (nl.year, nl.reporter_code, nl.partner_code, nl.flow) == (2025, 528, 0, "EXPORT")
    assert round(nl.qty_kg / 1e9, 3) == 1.955                        # Netherlands 1.95 Mt in 2025
    split = dict(FIX["world"]["data"][0], motCode=2100)               # a transport-mode split of the same total
    assert parse_annual({"data": [split]}) == []


class FakeConnector:
    def __init__(self):
        self.calls = []

    def annual(self, year, hs_code="070310", flow="X", reporters=None, partners=(0,)):
        self.calls.append((reporters, partners))
        src = FIX["world"] if partners == (0,) else {"data": [r for r in FIX["buyers"]["data"]
                                                              if r["reporterCode"] in reporters]}
        return parse_annual(src)


def test_fetch_exporters_asks_for_buyers_three_countries_at_a_time():
    c = FakeConnector()
    rows = fetch_exporters(c, 2025, top_n=5)
    assert c.calls[0] == (None, (0,))
    assert [r for r, p in c.calls[1:]] == [[528, 699, 156], [484, 842]]   # top 5 by tonnes, in chunks of 3
    assert all(p is None for _, p in c.calls[1:])
    assert len({(r.reporter_code, r.partner_code) for r in rows}) == len(rows) == 12 + 12


@pytestmark_db
def test_exporters_endpoint_ranks_shares_change_and_buyers():
    from app.api.world import world_exporters
    with fresh_db("agrimind_test_exporters") as conn:
        load_exporters(conn, fetch_exporters(FakeConnector(), 2025, top_n=3), 2025)
        prev = [AnnualRecord(2024, 528, 0, "070310", "EXPORT", 1804866160.0, 1001254800.0),
                AnnualRecord(2024, 699, 0, "070310", "EXPORT", 893708929.0, 416065994.0),
                AnnualRecord(2024, 818, 0, "070310", "EXPORT", 215545441.0, 180850836.0)]   # Egypt: 2024 only
        load_exporters(conn, prev, 2024)
        d = world_exporters(conn=conn)
        assert d["year"] == 2025 and d["reporters"] == 12
        top = d["exporters"]
        assert [x["name"] for x in top[:3]] == ["Netherlands", "India", "China"] and d["india_rank"] == 2
        nl, ind = top[0], top[1]
        assert nl["tonnes"] == 1954854
        assert nl["change_pct"] == round(100 * (nl["tonnes"] - 1804866) / 1804866, 1)
        assert [b["name"] for b in ind["top_buyers"]] == ["Malaysia", "United Arab Emirates", "Sri Lanka"]
        assert ind["top_buyers"][0]["share_pct"] == round(100 * 316228 / ind["tonnes"], 1)
        assert top[3]["top_buyers"] == [] and top[3]["prev_tonnes"] is None       # Mexico: no buyers fetched, no 2024 row
        assert sum(x["share_pct"] for x in top) <= 100
        assert d["complete"] and [(y["year"], y["complete"]) for y in d["years"]] == [(2024, False), (2025, True)]
        d24 = world_exporters(year=2024, conn=conn)
        assert d24["year"] == 2024 and not d24["complete"] and [x["name"] for x in d24["exporters"]] == [
            "Netherlands", "India", "Egypt"] and d24["latest_complete"] == 2025
        from fastapi import HTTPException
        with pytest.raises(HTTPException):
            world_exporters(year=2019, conn=conn)


@pytestmark_db
def test_years_to_fetch_first_run_then_two_latest_then_weekly():
    with fresh_db("agrimind_test_exporter_years") as conn:
        assert exporter_years(conn, date(2026, 12, 29)) == [2021, 2022, 2023, 2024, 2025]
        for y in range(2021, 2026):
            load_exporters(conn, [AnnualRecord(y, 699, 0, "070310", "EXPORT", 1e9, 4e8)], y)
        today = date.today()                                  # fetched_on is the real load date
        assert exporter_years(conn, today) == []                                  # fetched today
        later = today + timedelta(days=8)
        assert exporter_years(conn, later) == [later.year - 2, later.year - 1]
