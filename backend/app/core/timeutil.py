"""Dates in India Standard Time. Mandi dates are IST calendar days, whatever the server's timezone."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> date:
    return datetime.now(IST).date()


def parse_dmy(s: str) -> date:
    """'19/12/2026' or '19-12-2026' -> date(2026, 12, 19). Raises ValueError on bad input."""
    d, m, y = s.strip().replace("-", "/").split("/")
    return date(int(y), int(m), int(d))
