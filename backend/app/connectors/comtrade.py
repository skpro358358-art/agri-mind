"""UN Comtrade monthly trade by partner (India onion = HS 070310).

Verified 2026-12-20: the public preview endpoint works without a key (max 500 rows per call):
  https://comtradeapi.un.org/public/v1/preview/C/M/HS?reporterCode=699&period=202506&cmdCode=070310&flowCode=X
Preview rows carry partner *codes* only (partnerISO/partnerDesc empty), so codes are mapped via
data/seed/countries.csv. India's Comtrade reporter code is 699 (not M49 356).
With a free subscription key use https://comtradeapi.un.org/data/v1/get/C/M/HS (same params, higher limits).
June 2025 check: exports to World = 100,191 t, USD 27.4 M (Sri Lanka, Malaysia, UAE, Nepal top).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.connectors.http import PoliteClient

PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"
DATA_URL = "https://comtradeapi.un.org/data/v1/get/C/M/HS"
PREVIEW_URL_ANNUAL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
DATA_URL_ANNUAL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
INDIA = 699


@dataclass
class TradeRecord:
    period_month: date
    reporter_code: int
    partner_code: int
    hs_code: str
    flow: str              # EXPORT | IMPORT
    qty_kg: float | None
    value_usd: float | None


def parse(payload: dict) -> list[TradeRecord]:
    out = []
    for r in payload.get("data", []):
        p = str(r["period"])
        out.append(TradeRecord(
            period_month=date(int(p[:4]), int(p[4:6]), 1), reporter_code=int(r["reporterCode"]),
            partner_code=int(r["partnerCode"]), hs_code=str(r["cmdCode"]),
            flow="EXPORT" if r["flowCode"] == "X" else "IMPORT",
            qty_kg=r.get("netWgt") if r.get("netWgt") is not None else r.get("qty"),
            value_usd=r.get("primaryValue"),
        ))
    return out


@dataclass
class AnnualRecord:
    year: int
    reporter_code: int
    partner_code: int
    hs_code: str
    flow: str              # EXPORT | IMPORT
    qty_kg: float | None
    value_usd: float | None


def parse_annual(payload: dict) -> list[AnnualRecord]:
    """Yearly rows. Only the plain totals (no customs-procedure, transport-mode or second-partner split) are kept,
    so a reporter-partner pair is never counted twice."""
    out = []
    for r in payload.get("data", []):
        if (r.get("partner2Code") or 0) != 0 or (r.get("motCode") or 0) != 0 or r.get("customsCode", "C00") != "C00":
            continue
        out.append(AnnualRecord(
            year=int(str(r["period"])[:4]), reporter_code=int(r["reporterCode"]), partner_code=int(r["partnerCode"]),
            hs_code=str(r["cmdCode"]), flow="EXPORT" if r["flowCode"] == "X" else "IMPORT",
            qty_kg=r.get("netWgt") if r.get("netWgt") is not None else r.get("qty"), value_usd=r.get("primaryValue"),
        ))
    return out


class ComtradeConnector:
    source_code = "comtrade"

    def __init__(self, client: PoliteClient | None = None, api_key: str | None = None):
        self.client = client or PoliteClient(per_minute=10)
        self.api_key = api_key

    def query(self, period: date, hs_code: str, reporters: list[int], flow: str,
              partners: list[int] | None = None) -> list[TradeRecord]:
        """Several reporters (and optionally only some partners) in one call: mirror data, e.g. what Pakistan,
        Egypt, Turkey and the Netherlands report exporting to the UAE (the UAE itself does not report monthly).
        Verified 2026-12-26: reporterCode=586,818,792,528&partnerCode=784,0 returns one row per pair."""
        params = {"reporterCode": ",".join(map(str, reporters)), "period": f"{period:%Y%m}", "cmdCode": hs_code,
                  "flowCode": flow}
        if partners:
            params["partnerCode"] = ",".join(map(str, partners))
        url = PREVIEW_URL
        if self.api_key:
            url, params["subscription-key"] = DATA_URL, self.api_key
        return parse(self.client.get(url, params=params).json())

    def monthly(self, period: date, hs_code: str = "070310", reporter: int = INDIA, flow: str = "X") -> list[TradeRecord]:
        params = {"reporterCode": reporter, "period": f"{period:%Y%m}", "cmdCode": hs_code, "flowCode": flow}
        url = PREVIEW_URL
        if self.api_key:
            url, params["subscription-key"] = DATA_URL, self.api_key
        return parse(self.client.get(url, params=params).json())

    def annual(self, year: int, hs_code: str = "070310", flow: str = "X", reporters: list[int] | None = None,
               partners: list[int] | None = (0,)) -> list[AnnualRecord]:
        """Yearly trade. Default: every reporting country's exports to the World (one row each).
        partners=None returns every buyer of the given reporters (keep to ~3 reporters per call: 500-row cap).
        Verified 2026-12-29: period=2025, partnerCode=0 -> 99 reporters (Netherlands 1.95 Mt, India 1.50 Mt,
        China 1.35 Mt); reporterCode=528,156,699 with no partnerCode -> 272 rows."""
        params = {"period": str(year), "cmdCode": hs_code, "flowCode": flow}
        if reporters:
            params["reporterCode"] = ",".join(map(str, reporters))
        if partners is not None:
            params["partnerCode"] = ",".join(map(str, partners))
        url = PREVIEW_URL_ANNUAL
        if self.api_key:
            url, params["subscription-key"] = DATA_URL_ANNUAL, self.api_key
        return parse_annual(self.client.get(url, params=params).json())
