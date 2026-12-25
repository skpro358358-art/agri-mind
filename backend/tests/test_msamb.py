from datetime import date
from pathlib import Path

from app.connectors import msamb
from app.connectors.base import QualityFlag
from app.pipeline.clean import clean

FIX = Path(__file__).parent / "fixtures" / "msamb_datagridbind_onion.html"
SNAP = Path(__file__).resolve().parents[2] / "data" / "snapshots" / "msamb_onion_2026-12-20_subset.tsv"


def records():
    return msamb.parse_html(FIX.read_text(encoding="utf-8"))


def test_parses_real_html_fragment():
    recs = records()
    assert len(recs) == 7
    las = recs[0]
    assert las.raw_market == "लासलगाव" and las.price_date == date(2026, 12, 19)
    assert las.variety == "Red" and las.grade == "FAQ"
    assert las.arrival_tonnes == 1442.2            # 14,422 quintals -> tonnes
    assert (las.min_price, las.modal_price, las.max_price) == (500, 1950, 2301)


def test_variety_and_grade_mapping():
    recs = records()
    by_market = {r.raw_market: r for r in recs}
    assert by_market["पिंपळगाव बसवंत"].variety == "Pole"
    assert by_market["मुंबई - कांदा बटाटा मार्केट"].variety == "Other"
    shev = by_market["शेवगाव"]
    assert shev.variety == "Other" and shev.grade == "No.1"
    assert shev.arrival_tonnes is None            # reported in pieces, not converted


def test_clean_rejects_piece_units_and_merges_duplicates():
    accepted, rejected = clean(records(), [msamb.validate_unit])
    assert [r.record.raw_market for r in rejected] == ["शेवगाव"]
    kop = [a for a in accepted if a.record.raw_market == "कोपरगाव"]
    assert len(kop) == 1
    k = kop[0]
    assert k.flags & QualityFlag.DUPLICATE_MERGED
    assert k.record.arrival_tonnes == 468.0       # 114.0 + 354.0
    assert (k.record.min_price, k.record.max_price, k.record.modal_price) == (800, 2139, 1800)


def test_snapshot_tsv_parses():
    recs = msamb.parse_tsv(SNAP.read_text(encoding="utf-8"))
    assert len(recs) == 123
    assert {r.price_date for r in recs} == {date(2026, 12, d) for d in range(13, 21)}


def _client(handler):
    import httpx

    from app.connectors.http import PoliteClient
    return PoliteClient(per_minute=10_000, transport=httpx.MockTransport(handler))


def test_fetch_sends_referer_and_parses():
    import httpx

    from app.connectors.base import FetchRequest
    seen = {}
    fragment = ('<tr><td colspan="7">21/12/2026</td></tr><tr><td>लासलगाव</td><td>लाल</td><td>क्विंटल</td>'
                '<td>1442</td><td>500</td><td>2301</td><td>1950</td></tr>')

    def handler(request: httpx.Request):
        seen["referer"] = request.headers.get("referer")
        return httpx.Response(200, text=fragment if seen["referer"] else "")

    c = msamb.MsambConnector(client=_client(handler))
    payloads = list(c.fetch(FetchRequest(start=date(2026, 12, 14), end=date(2026, 12, 21), commodity="onion")))
    assert seen["referer"] == msamb.REFERER
    recs = list(c.parse(payloads[0]))
    assert len(recs) == 1 and recs[0].modal_price == 1950


def test_empty_body_is_an_error_not_zero_rows():
    import httpx
    import pytest

    from app.connectors.base import FetchRequest
    c = msamb.MsambConnector(client=_client(lambda req: httpx.Response(200, text="")))
    with pytest.raises(msamb.EmptyResponseError):
        list(c.fetch(FetchRequest(start=date(2026, 12, 14), end=date(2026, 12, 21), commodity="onion")))
