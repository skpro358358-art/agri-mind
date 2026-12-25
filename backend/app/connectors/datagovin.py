"""data.gov.in – "Variety-wise Daily Market Prices Data of Commodity" (Agmarknet feed, GODL licence).

Verified 2026-12-20:
  GET https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24
      ?api-key=KEY&format=json&offset=0&limit=N
      &filters[State]=Maharashtra&filters[District]=Nashik&filters[Commodity]=Onion
      [&filters[Arrival_Date]=dd-mm-yyyy]
- State and District filters are mandatory.
- History goes back to 2010 (Nashik onion: 72,613 rows).
- Fields: Arrival_Date (dd/mm/yyyy), State, District, Market, Commodity, Commodity_Code,
  Variety, Grade, Min_Price, Max_Price, Modal_Price (strings, Rs/qtl).
- NO ARRIVAL QUANTITY in this resource, so arrival_tonnes is always None.
- The public sample key returns at most 10 rows; a registered key is required.
- format=csv carries the same fields at ~1/6 the bytes of JSON (no repeated keys, no metadata), which
  matters because the server is often slow (seen 2026-12-21: ~3 KB/s, so 1,000-row JSON pages timed
  out). CSV has no 'total', so paging stops at the first short page. CSV is the default.
- District renames: history stays under the OLD name, only recent rows use the new one
  (Ahmednagar/Ahilyanagar, Sholapur/Solapur, Bangalore/Bengaluru, Bijapur/Vijayapura). Delhi is
  State "NCT of Delhi". Backfill both names; see data/seed/datagovin_districts.csv.
"""
from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable
from datetime import date

from app.connectors.base import Connector, FetchRequest, PriceRecord, RawPayload
from app.connectors.http import PoliteClient
from app.core.timeutil import parse_dmy

RESOURCE_ID = "35985678-0d79-46b4-9ed6-6f13308a1d24"
URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"


def _num(v) -> float | None:
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    if not s or s.upper() in {"NA", "NR", "-"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_json(data: dict) -> list[PriceRecord]:
    return _records(data.get("records", []))


def parse_csv(text: str) -> list[PriceRecord]:
    return _records(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def _records(rows) -> list[PriceRecord]:
    out = []
    for r in rows:
        try:
            d = parse_dmy(r["Arrival_Date"])
        except (KeyError, ValueError):
            continue
        out.append(PriceRecord(
            price_date=d, raw_state=r.get("State", "").strip(), raw_district=(r.get("District") or "").strip(),
            raw_market=r.get("Market", "").strip(), commodity=r.get("Commodity", "").strip(),
            variety=(r.get("Variety") or "Other").strip(), grade=(r.get("Grade") or "FAQ").strip(),
            arrival_tonnes=None, min_price=_num(r.get("Min_Price")),
            modal_price=_num(r.get("Modal_Price")), max_price=_num(r.get("Max_Price")),
            raw={"commodity_code": r.get("Commodity_Code")},
        ))
    return out


class DataGovInConnector(Connector):
    source_code = "datagovin"
    max_requests_per_minute = 30

    def __init__(self, api_key: str, client: PoliteClient | None = None, page_size: int = 1000, fmt: str = "csv"):
        if not api_key:
            raise ValueError("DATA_GOV_IN_API_KEY is required (register free at data.gov.in)")
        self.api_key = api_key
        self.page_size = page_size
        if fmt not in ("csv", "json"):
            raise ValueError("fmt must be csv or json")
        self.fmt = fmt
        self.client = client or PoliteClient(per_minute=self.max_requests_per_minute, timeout=180.0)

    def _params(self, state: str, district: str, commodity: str, day: date | None, offset: int) -> dict:
        p = {"api-key": self.api_key, "format": self.fmt, "offset": offset, "limit": self.page_size,
             "filters[State]": state, "filters[District]": district, "filters[Commodity]": commodity}
        if day:
            p["filters[Arrival_Date]"] = day.strftime("%d-%m-%Y")
        return p

    def fetch(self, req: FetchRequest) -> Iterable[RawPayload]:
        """req.extra['locations'] = [(state, district), ...]; req.extra['day'] optional single date."""
        commodity = req.commodity or "Onion"
        day = req.extra.get("day")
        for state, district in req.extra["locations"]:
            offset, total = 0, None
            while total is None or offset < total:
                r = self.client.get(URL, params=self._params(state, district, commodity, day, offset))
                safe_url = str(r.url).replace(self.api_key, "REDACTED")
                if self.fmt == "csv":
                    text = r.text.lstrip("\ufeff")
                    if text.lstrip().startswith("{"):   # errors come back as JSON even for format=csv
                        raise RuntimeError(f"data.gov.in error for {state}/{district}: {text[:200]}")
                    n = sum(1 for _ in csv.DictReader(io.StringIO(text)))
                    if n == 0:
                        break
                    yield RawPayload(content=r.content, content_type="text/csv", url=safe_url)
                    if n < self.page_size:
                        break
                    offset += n
                    continue
                data = r.json()
                total = int(data.get("total") or 0)
                yield RawPayload(content=r.content, content_type="application/json", url=safe_url)
                n = int(data.get("count") or 0)
                if n == 0:
                    break
                offset += n

    def parse(self, payload: RawPayload) -> Iterable[PriceRecord]:
        return parse_payload(payload)


def parse_payload(payload: RawPayload) -> list[PriceRecord]:
    if payload.content_type == "text/csv":
        return parse_csv(payload.content.decode("utf-8-sig"))
    return parse_json(json.loads(payload.content))
