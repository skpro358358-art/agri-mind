"""Order of the daily GitHub run, and the static file names (they must match mobile/src/lib/static.ts)."""
from datetime import datetime

from app.cloud_daily import todays_jobs
from app.jobs import IST
from app.static_site import fname


def names(d: str):
    return [j.name for j in todays_jobs(datetime.fromisoformat(d + "T22:15").replace(tzinfo=IST), ["onion", "tomato"])]


def test_data_first_then_each_crop_features_backtest_forecast():
    thu = names("2026-12-24")
    assert thu[:14] == ["msamb-daily", "india-daily", "weather-forecast", "weather-archive", "comtrade-missing",
                       "comtrade-extra", "world-production", "world-exporters", "fx", "geocode", "eway", "satellite", "exports", "score"]
    assert thu[14:] == ["features:onion", "forecast:onion", "features:tomato", "forecast:tomato"]
    assert "alerts" not in thu and "plan" not in thu                      # need accounts
    sun = names("2026-12-27")
    assert sun.index("features:onion") < sun.index("backtest:onion") < sun.index("forecast:onion")
    assert "comtrade" in names("2027-01-05") and "comtrade" not in thu    # monthly, on the 5th


def test_file_names():
    assert fname("/v1/markets/1/prices", {"range": "1M", "commodity": "onion"}) == "markets/1/prices_commodity-onion_range-1M.json"
    assert fname("/v1/markets", {"state": "MH"}) == "markets_state-MH.json"
    assert fname("/v1/commodities") == "commodities.json"


def test_market_alias_is_per_state():
    from app.pipeline.markets import MarketRegistry, MarketRow
    reg = MarketRegistry([MarketRow(1, "Shahabad", "HR", "Kurukshetra"), MarketRow(2, "Shahabad", "UP", "Hardoi")], {})
    reg.add_alias("datagovin", "HR", "Shahabad APMC", 1)
    assert reg.resolve("datagovin", "HR", "Kurukshetra", "Shahabad APMC").market_id == 1
    assert reg.resolve("datagovin", "UP", "Hardoi", "Shahabad").market_id == 2       # not the Haryana alias
    near = reg.resolve("datagovin", "UP", "Rampur", "Shahabadpur")
    assert near.market_id is None and not near.same_district                         # may become a new market


def test_daily_feed_parser():
    import json

    from app.connectors.base import RawPayload
    from app.connectors.datagovin import parse_daily
    body = {"records": [{"state": "Keralam", "district": "Ernakulam", "market": "Aluva Market", "commodity": "Onion",
                         "variety": "Big", "grade": "FAQ", "arrival_date": "26/12/2026", "min_price": 3800,
                         "max_price": 5000, "modal_price": 4400}]}
    r = parse_daily(RawPayload(content=json.dumps(body).encode(), content_type="application/json", url="x"))[0]
    assert (r.raw_state, r.raw_market, r.modal_price, r.price_date.isoformat()) == ("Keralam", "Aluva Market", 4400, "2026-12-26")
