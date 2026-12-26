"""Feature store on REAL inputs (MSAMB snapshot, Open-Meteo, policy timeline, Comtrade) – no DB needed."""
import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.connectors import comtrade, msamb, openmeteo
from app.connectors.base import QualityFlag
from app.features.build import build, calendar_features, policy_features, trade_features
from app.pipeline.clean import clean

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures"
SEED = ROOT / "data" / "seed"


def prices_df() -> pd.DataFrame:
    with open(SEED / "market_aliases.csv", encoding="utf-8") as fh:
        aliases = {r["raw_name"]: r for r in csv.DictReader(fh) if r["source"] == "msamb"}
    names = sorted({r["market"] for r in aliases.values()} | {r["parent_market"] for r in aliases.values() if r["parent_market"]})
    mid = {n: i + 1 for i, n in enumerate(names)}
    recs = msamb.parse_tsv((ROOT / "data/snapshots/msamb_onion_2026-12-20_subset.tsv").read_text(encoding="utf-8"))
    acc, _ = clean(recs, [msamb.validate_unit])
    rows = []
    for a in acc:
        r, al = a.record, aliases[a.record.raw_market]
        m = mid[al["market"]]
        rows.append({"price_date": r.price_date, "market_id": m, "group_id": mid[al["parent_market"]] if al["parent_market"] else m,
                         "arrival_tonnes": r.arrival_tonnes, "modal_price": r.modal_price, "min_price": r.min_price,
                         "max_price": r.max_price, "flags": a.flags})
    return pd.DataFrame(rows), mid


def events_df() -> pd.DataFrame:
    with open(SEED / "policy_events.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    df = pd.DataFrame(rows)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["effective_to"] = df["effective_to"].replace("", None)
    df["is_reviewed"] = df["reviewed"].str.lower() == "true"
    return df


def weather_df() -> pd.DataFrame:
    pts = [openmeteo.Point("Lasalgaon", 20.1427, 74.23946), openmeteo.Point("Niphad", 20.07935, 74.10926)]
    recs = openmeteo.parse(json.loads((FIX / "openmeteo_archive_lasalgaon_niphad.json").read_text()), pts, False)
    return pd.DataFrame([{"point": r.point, "obs_date": r.obs_date, **r.values} for r in recs])


def trade_df() -> pd.DataFrame:
    recs = comtrade.parse(json.loads((FIX / "comtrade_india_onion_exports_202506.json").read_text()))
    return pd.DataFrame([{"period_month": r.period_month, "qty_kg": r.qty_kg, "value_usd": r.value_usd}
                         for r in recs if r.partner_code == 0])


@pytest.fixture(scope="module")
def feats():
    prices, mid = prices_df()
    catch = {mid["Lasalgaon"]: {"Lasalgaon": 1, "Niphad": 1, "Yeola": 1, "Sinnar": 1}}
    f = build(prices, date(2026, 12, 20), events_df(), weather_df(), catch, trade=trade_df())
    return f, mid


def row(f, gid, d):
    return f[(f.group_id == gid) & (f.feature_date == pd.Timestamp(d))].iloc[0]


def test_lasalgaon_group_price_features(feats):
    f, mid = feats
    r = row(f, mid["Lasalgaon"], "2026-12-19")
    # price = main yard only (Lasalgaon red, 19 Dec); arrivals = main + Niphad + Vinchur
    assert r.modal_last == pytest.approx(1950, abs=0.5)
    assert r.arrival_last == pytest.approx(2471.2)        # tonnes
    assert r.modal_lag_1 == pytest.approx(row(f, mid["Lasalgaon"], "2026-12-18").modal_last)
    assert pd.isna(r.modal_lag_7)                          # 12 Dec is outside the snapshot -> missing, not invented
    assert r.main_reported == 1.0
    assert r.days_since_report == 0


def test_main_yard_gap_is_visible(feats):
    f, mid = feats
    pune18 = row(f, mid["Pune"], "2026-12-18")            # only sub-yards reported that day
    assert pune18.main_reported == 0.0
    # the price carries the main yard's last report forward instead of switching to a sub-yard average
    pune17 = row(f, mid["Pune"], "2026-12-17")            # last main-yard report before the gap
    assert pune17.main_reported == 1.0
    assert pune18.modal_last == pytest.approx(pune17.modal_last)


def test_duplicate_merge_flag_survives():
    prices, _ = prices_df()
    assert (prices["flags"] & QualityFlag.DUPLICATE_MERGED).any()


def test_weather_features_from_real_obs(feats):
    f, mid = feats
    r = row(f, mid["Lasalgaon"], "2026-12-19")
    w = weather_df()
    w["obs_date"] = pd.to_datetime(w["obs_date"])
    last7 = w[(w.obs_date > "2026-12-12") & (w.obs_date <= "2026-12-19")]
    assert r.tmax_mean_7 == pytest.approx(last7.groupby("obs_date")["tmax_c"].mean().mean())
    assert r.rain_sum_28 == 0 and r.heat_days_14 == 0
    assert pd.isna(r.rain_anom_28)                         # < 3 years of history -> no anomaly, not a guess


def test_policy_timeline():
    d = pd.to_datetime(["2023-11-15", "2024-01-15", "2024-06-01", "2024-10-01", "2025-04-02", "2026-09-01", "2026-12-19"])
    p = policy_features(pd.DatetimeIndex(d), events_df())
    assert list(p["export_duty_pct"]) == [40, 0, 40, 20, 0, 0, 0]
    assert list(p["mep_usd"]) == [800, 0, 550, 0, 0, 0, 0]
    assert list(p["export_ban"]) == [0, 1, 0, 0, 0, 0, 0]
    assert p.loc["2026-09-01", "buffer_release_active"] == 1 and p.loc["2026-12-19", "buffer_release_active"] == 1  # 120-day window to 24 Dec
    assert policy_features(pd.DatetimeIndex(["2027-01-15"]), events_df())["buffer_release_active"].iloc[0] == 0
    assert p.loc["2026-12-19", "procurement_price"] == 2125
    assert pd.isna(p.loc["2023-11-15", "procurement_price"])
    # 2019 and 2020 bans are verified against the DGFT notifications: on from the ban day to the day before exports resumed
    b = policy_features(pd.DatetimeIndex(["2019-09-28", "2019-12-01", "2020-03-15", "2020-10-01", "2021-01-01"]), events_df())
    assert list(b["export_ban"]) == [0, 1, 0, 1, 0]
    # an unreviewed event is still ignored unless asked for
    ev = events_df().assign(is_reviewed=False)
    assert policy_features(pd.DatetimeIndex(["2019-12-01"]), ev)["export_ban"].iloc[0] == 0
    assert policy_features(pd.DatetimeIndex(["2019-12-01"]), ev, include_unreviewed=True)["export_ban"].iloc[0] == 1


def test_calendar_diwali_and_seasons():
    c = calendar_features(pd.DatetimeIndex(pd.to_datetime(["2026-11-01", "2026-11-08", "2026-12-19"])))
    assert c.loc["2026-11-01", "days_to_festival"] == 7 and c.loc["2026-11-01", "festival_within_7d"] == 1
    assert c.loc["2026-11-08", "is_public_holiday"] == 1
    assert c.loc["2026-12-19", "season_kharif_arrivals"] == 1


def test_trade_publication_lag():
    t = trade_features(pd.DatetimeIndex(pd.to_datetime(["2025-07-31", "2025-08-01", "2025-08-31"])), trade_df())
    assert pd.isna(t.loc["2025-07-31", "export_qty_t"])     # June data not yet published in July
    assert t.loc["2025-08-01", "export_qty_t"] == pytest.approx(100190.832)
    assert t.loc["2025-08-31", "export_unit_usd_t"] == pytest.approx(273.2, abs=0.1)


def test_no_leakage_future_rows_do_not_change_past_features():
    prices, _mid = prices_df()
    cut = pd.Timestamp("2026-12-17")
    past_only = build(prices[pd.to_datetime(prices.price_date) <= cut], date(2026, 12, 17), events_df())
    full = build(prices, date(2026, 12, 20), events_df())
    a = past_only[past_only.feature_date <= cut].set_index(["group_id", "feature_date"]).sort_index()
    b = full[full.feature_date <= cut].set_index(["group_id", "feature_date"]).sort_index().loc[a.index]
    pd.testing.assert_frame_equal(a, b[a.columns], check_dtype=False)


def test_policy_features_without_any_events():
    """Garlic/potato have no policy events: an empty table must give zero features, not crash (KeyError seen on the laptop)."""
    import pandas as pd

    from app.features.build import policy_features
    dates = pd.date_range("2026-12-01", periods=5)
    cols = ["event_type", "effective_from", "effective_to", "value", "unit", "is_reviewed"]
    f = policy_features(dates, pd.DataFrame([], columns=cols))
    assert len(f) == 5 and f["export_ban"].sum() == 0


def test_buffer_release_size_in_lakh_tonnes_and_top_ups_add():
    import pandas as pd

    from app.features.build import policy_features
    ev = pd.DataFrame([
        {"event_type": "BUFFER_RELEASE", "effective_from": "2023-08-11", "effective_to": None, "value": 300000, "unit": "TONNES", "is_reviewed": True},
        {"event_type": "BUFFER_RELEASE", "effective_from": "2023-10-28", "effective_to": None, "value": 200000, "unit": "TONNES", "is_reviewed": True},
    ])
    f = policy_features(pd.DatetimeIndex(["2023-08-01", "2023-09-01", "2023-11-01", "2024-01-15", "2024-03-01"]), ev)
    assert list(f["buffer_release_lmt"]) == [0.0, 3.0, 5.0, 2.0, 0.0]
    assert list(f["buffer_release_active"]) == [0, 1, 1, 1, 0]


def test_seed_buffer_rows_are_reviewed_and_sourced():
    import csv
    from pathlib import Path
    with open(Path(__file__).resolve().parents[2] / "data/seed/policy_events.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    buf = [r for r in rows if r["event_type"].startswith("BUFFER")]
    assert len(buf) >= 10 and all(r["source_url"].startswith("https://") and r["reviewed"] == "true" for r in buf)
    assert len({(r["event_type"], r["effective_from"]) for r in rows}) == len(rows)      # seed keys unique
