"""Order of the daily GitHub run, and the static file names (they must match mobile/src/lib/static.ts)."""
from datetime import datetime

from app.cloud_daily import todays_jobs
from app.jobs import IST
from app.static_site import fname


def names(d: str):
    return [j.name for j in todays_jobs(datetime.fromisoformat(d + "T22:15").replace(tzinfo=IST), ["onion", "tomato"])]


def test_data_first_then_each_crop_features_backtest_forecast():
    thu = names("2026-12-24")
    assert thu[:4] == ["msamb-daily", "weather-forecast", "weather-archive", "score"]
    assert thu[4:] == ["features:onion", "forecast:onion", "features:tomato", "forecast:tomato"]
    assert "alerts" not in thu and "plan" not in thu                      # need accounts
    sun = names("2026-12-27")
    assert sun.index("features:onion") < sun.index("backtest:onion") < sun.index("forecast:onion")
    assert "comtrade" in names("2027-01-05") and "comtrade" not in thu    # monthly, on the 5th


def test_file_names():
    assert fname("/v1/markets/1/prices", {"range": "1M", "commodity": "onion"}) == "markets/1/prices_commodity-onion_range-1M.json"
    assert fname("/v1/markets", {"state": "MH"}) == "markets_state-MH.json"
    assert fname("/v1/commodities") == "commodities.json"
