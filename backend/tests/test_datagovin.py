import json
from datetime import date
from pathlib import Path

import httpx

from app.connectors.base import FetchRequest
from app.connectors.datagovin import DataGovInConnector, parse_json
from app.connectors.http import PoliteClient

FIX = json.loads((Path(__file__).parent / "fixtures" / "datagovin_variety_prices_onion.json").read_text())


def test_parse_real_response():
    recs = parse_json(FIX)
    assert len(recs) == 3
    r = recs[0]
    assert r.price_date == date(2010, 1, 20)
    assert (r.raw_state, r.raw_district, r.raw_market) == ("Maharashtra", "Nashik", "Chandvad")
    assert (r.min_price, r.modal_price, r.max_price) == (350, 1350, 1538)
    assert r.arrival_tonnes is None   # this resource has no arrivals


def test_fetch_paginates_and_redacts_key():
    calls = []

    def handler(request: httpx.Request):
        q = dict(request.url.params)
        calls.append(q)
        off = int(q["offset"])
        recs = FIX["records"][off:off + 2]
        return httpx.Response(200, json={**FIX, "total": 3, "count": len(recs), "records": recs})

    client = PoliteClient(per_minute=10_000, transport=httpx.MockTransport(handler))
    c = DataGovInConnector("SECRET-KEY", client=client, page_size=2, fmt="json")
    req = FetchRequest(start=date(2010, 1, 1), end=date(2010, 12, 31), commodity="Onion",
                       extra={"locations": [("Maharashtra", "Nashik")]})
    payloads = list(c.fetch(req))
    assert len(payloads) == 2
    assert [q["offset"] for q in calls] == ["0", "2"]
    assert calls[0]["filters[State]"] == "Maharashtra" and calls[0]["filters[District]"] == "Nashik"
    assert all("SECRET-KEY" not in p.url for p in payloads)
    assert sum(len(list(c.parse(p))) for p in payloads) == 3


CSV_HEAD = "Arrival_Date,Commodity,Commodity_Code,District,Grade,Market,Max_Price,Min_Price,Modal_Price,State,Variety\n"
CSV_ROWS = [
    "20/01/2010,Onion,23,Nashik,FAQ,Chandvad,1538,350,1350,Maharashtra,Other\n",
    "24/02/2010,Onion,23,Nashik,FAQ,Chandvad,725,150,600,Maharashtra,Other\n",
    "bad-date,Onion,23,Nashik,FAQ,Chandvad,725,150,600,Maharashtra,Other\n",   # still counts for paging
    "05/03/2010,Onion,23,Nashik,FAQ,Lasalgaon,900,300,800,Maharashtra,Red\n",
]


def _csv_client(calls):
    def handler(request: httpx.Request):
        q = dict(request.url.params)
        calls.append(q)
        assert q["format"] == "csv"
        off, lim = int(q["offset"]), int(q["limit"])
        return httpx.Response(200, text=CSV_HEAD + "".join(CSV_ROWS[off:off + lim]))
    return PoliteClient(per_minute=10_000, transport=httpx.MockTransport(handler))


def test_csv_is_default_and_pages_until_short_page():
    calls = []
    c = DataGovInConnector("SECRET-KEY", client=_csv_client(calls), page_size=2)
    req = FetchRequest(start=date(2010, 1, 1), end=date(2010, 12, 31), commodity="Onion",
                       extra={"locations": [("Maharashtra", "Nashik")]})
    payloads = list(c.fetch(req))
    # 4 rows at 2 per page: offsets 0, 2, then 4 returns no rows and stops
    assert [q["offset"] for q in calls] == ["0", "2", "4"]
    assert len(payloads) == 2 and all(p.content_type == "text/csv" for p in payloads)
    assert all("SECRET-KEY" not in p.url for p in payloads)
    recs = [r for p in payloads for r in c.parse(p)]
    assert len(recs) == 3                                     # bad date dropped at parse
    assert recs[-1].raw_market == "Lasalgaon" and recs[-1].modal_price == 800


def test_csv_and_json_parse_identically():
    from app.connectors.datagovin import parse_csv
    j = parse_json(FIX)
    rows = [CSV_HEAD] + [
        ",".join(str(r[k]) for k in CSV_HEAD.strip().split(",")) + "\n" for r in FIX["records"]]
    c = parse_csv("".join(rows))
    assert [(r.price_date, r.raw_market, r.modal_price) for r in c] == [(r.price_date, r.raw_market, r.modal_price) for r in j]


def test_csv_error_body_raises():
    import pytest

    def handler(request):
        return httpx.Response(200, text='{"error": "Invalid API key"}')
    c = DataGovInConnector("K", client=PoliteClient(per_minute=10_000, transport=httpx.MockTransport(handler)))
    with pytest.raises(RuntimeError, match="Invalid API key"):
        list(c.fetch(FetchRequest(start=date(2010, 1, 1), end=date(2010, 1, 2), commodity="Onion",
                                  extra={"locations": [("Maharashtra", "Nashik")]})))
