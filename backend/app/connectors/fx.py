"""Daily exchange rates from Frankfurter (European Central Bank reference rates), no key.

  GET https://api.frankfurter.app/2026-09-01..2026-12-24?from=USD&to=INR,AED
  -> {"amount":1.0,"base":"USD","start_date":"...","end_date":"...","rates":{"2026-09-01":{"INR":..,"AED":..},...}}
ECB publishes on working days around 16:00 CET; weekends and holidays have no row. These are reference rates,
not RBI's rate or a bank's buying rate, and the app says so.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.connectors.http import PoliteClient

URL = "https://api.frankfurter.app"


@dataclass
class FxRate:
    rate_date: date
    base: str
    quote: str
    rate: float


def parse(payload: dict) -> list[FxRate]:
    base = payload.get("base", "USD")
    rates = payload.get("rates", {})
    if rates and all(not isinstance(v, dict) for v in rates.values()):        # single-day answer
        rates = {payload.get("date"): rates}
    out = []
    for d, qs in rates.items():
        for q, v in (qs or {}).items():
            out.append(FxRate(date.fromisoformat(d), base, q, float(v)))
    return out


class FxConnector:
    source = "ECB via Frankfurter"

    def __init__(self, client: PoliteClient | None = None):
        self.client = client or PoliteClient(per_minute=10)

    def series(self, start: date, end: date, base: str = "USD", quotes: tuple[str, ...] = ("INR",)) -> list[FxRate]:
        r = self.client.get(f"{URL}/{start.isoformat()}..{end.isoformat()}", params={"from": base, "to": ",".join(quotes)})
        return parse(r.json())
