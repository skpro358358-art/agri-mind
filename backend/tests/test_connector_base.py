from datetime import date

from app.connectors.base import (
    Connector,
    FetchRequest,
    PriceRecord,
    QualityFlag,
    RawPayload,
    validate_price_record,
)


def rec(**kw):
    base = {"price_date": date(2026, 12, 19), "raw_state": "Maharashtra", "raw_district": "Nashik",
                "raw_market": "Lasalgaon", "commodity": "Onion", "variety": "Red", "grade": "FAQ",
                "arrival_tonnes": 1500.0, "min_price": 1200.0, "modal_price": 2100.0, "max_price": 2500.0}
    base.update(kw)
    return PriceRecord(**base)


def test_clean_record_has_no_flags():
    assert validate_price_record(rec()).flags == 0


def test_missing_modal_rejected():
    assert validate_price_record(rec(modal_price=None)).rejected


def test_missing_arrival_flagged_not_zeroed():
    res = validate_price_record(rec(arrival_tonnes=None))
    assert res.flags & QualityFlag.ARRIVAL_MISSING
    assert res.record.arrival_tonnes is None


def test_unit_suspect():
    res = validate_price_record(rec(min_price=12, modal_price=21, max_price=25))
    assert res.flags & QualityFlag.UNIT_SUSPECT


def test_order_violation():
    res = validate_price_record(rec(min_price=2200))          # modal 2100 below min: warning, kept
    assert res.flags & QualityFlag.ORDER_SWAPPED and not res.rejected


def test_absurd_price_is_rejected():
    # real data.gov.in row: Kalvan (Nashik) 23/12/2024, all three prices 917588483
    res = validate_price_record(rec(min_price=917588483, modal_price=917588483, max_price=917588483))
    assert res.rejected and any("above" in x for x in res.reasons)
    assert not validate_price_record(rec(min_price=5000, modal_price=9000, max_price=12000)).rejected


def test_min_above_max_is_rejected():
    # real data.gov.in row (NCT of Delhi, 2008-05-26): max reported as 0
    res = validate_price_record(rec(min_price=375, modal_price=437.5, max_price=0))
    assert res.rejected and "min_price > max_price" in res.reasons


class FakeConnector(Connector):
    source_code = "sample"

    def fetch(self, req):
        yield RawPayload(content=b"x", content_type="text/plain", url="mem://")

    def parse(self, payload):
        yield rec(is_synthetic=True)


def test_connector_run_pipeline():
    results, payloads = FakeConnector().run(FetchRequest(start=date(2026, 12, 1), end=date(2026, 12, 19)))
    assert len(results) == 1 and results[0].record.is_synthetic
    assert len(payloads[0].sha256) == 64
