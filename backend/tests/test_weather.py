from datetime import date, timedelta

from app.api.weather import category, compare_window, season_start


def _series(years, daily):
    out = {}
    for y in years:
        d = date(y, 1, 1)
        while d.year == y:
            out[d] = daily(d)
            d += timedelta(days=1)
    return out


def test_imd_bands():
    assert category(65, 100, 165, 30) == "large_excess"
    assert category(25, 100, 125, 30) == "excess"
    assert category(-10, 100, 90, 30) == "normal"
    assert category(-30, 100, 70, 30) == "deficient"
    assert category(-70, 100, 30, 30) == "large_deficient"
    assert category(None, 100, 0, 30) == "no_rain"
    assert category(None, 10, 0, 30) == "dry_season"       # 10 mm normal over 30 days is dry season


def test_window_against_same_days_of_past_years():
    s = _series(range(2015, 2027), lambda d: 4.0 if d.year < 2026 else 2.0)   # this year half the normal
    end = date(2026, 8, 31)
    w = compare_window(s, end - timedelta(days=29), end)
    assert w["normal_mm"] == 120.0 and w["rain_mm"] == 60.0
    assert w["departure_pct"] == -50 and w["category"] == "deficient"
    assert w["normal_years"] == 11                          # 2015-2025, never the current year


def test_missing_recent_days_compare_like_for_like():
    s = _series(range(2015, 2027), lambda d: 3.0)
    end = date(2026, 8, 31)
    for i in (2, 3):                                   # two days not yet published
        s.pop(end - timedelta(days=i))
    w = compare_window(s, end - timedelta(days=6), end)
    assert (w["days_with_data"], w["rain_mm"], w["normal_mm"], w["category"]) == (5, 15.0, 15.0, "normal")
    for i in range(4, 7):
        s.pop(end - timedelta(days=i))
    assert compare_window(s, end - timedelta(days=6), end)["category"] == "no_normal"   # 2 of 7 days: too few


def test_rain_year_starts_in_june():
    assert season_start(date(2026, 12, 23)) == date(2026, 6, 1)
    assert season_start(date(2027, 3, 1)) == date(2026, 6, 1)
