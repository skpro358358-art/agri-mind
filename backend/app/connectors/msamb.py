"""MSAMB (Maharashtra State Agricultural Marketing Board) daily arrivals and prices.

Endpoint (public, no CAPTCHA, verified 2026-12-20):
  GET https://www.msamb.com/ApmcDetail/DataGridBind?commodityCode=08035&apmcCode=null
Returns an HTML <tr> fragment covering the last ~8 days for every Maharashtra APMC and sub-yard.
Date header rows have one cell. Data rows have 7: market, variety, unit, arrival, min, max, modal.
Names are in Marathi. Arrivals are mostly in quintals; some markets report pieces ('नग').

Since 2026-12-21 the endpoint answers 200 with an EMPTY body unless the request carries the price page as
Referer (no cookie or XHR header needed). An empty body is now an error, not "0 rows, SUCCESS".
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

from app.connectors.base import Connector, FetchRequest, PriceRecord, RawPayload
from app.connectors.http import PoliteClient
from app.core.timeutil import parse_dmy

URL = "https://www.msamb.com/ApmcDetail/DataGridBind"
REFERER = "https://www.msamb.com/ApmcDetail/APMCPriceInformation"


class EmptyResponseError(RuntimeError):
    """MSAMB returned nothing: blocked or the site changed. Never treat as a day with no trading."""
def _codes() -> dict[str, str]:
    """MSAMB's own commodity codes (dropdown #drpCommodities, captured 2026-12-21), from data/seed/commodities.csv."""
    import csv
    from pathlib import Path
    seed = Path(__file__).resolve().parents[3] / "data" / "seed" / "commodities.csv"
    with open(seed, encoding="utf-8") as f:
        return {r["code"]: r["msamb_code"] for r in csv.DictReader(f) if r["msamb_code"]}


COMMODITY_CODES = _codes()
COMMODITY_NAMES = {v: k.replace("_", " ").title() for k, v in COMMODITY_CODES.items()}   # "08071" -> "Tomato"

# MSAMB variety (Marathi) -> canonical variety name (matches Agmarknet variety names)
VARIETY_MAP = {
    "लाल": "Red", "उन्हाळी": "Unhali", "पोळ": "Pole", "लोकल": "Local", "पांढरा": "White",
    "चिंचवड": "Chinchwad", "फुरसुंगी": "Fursungi", "हालवा": "Halva", "हायब्रीड": "Hybrid",
    "---": "Other", "": "Other",
}
# Some markets put a grade in the variety column.
GRADE_IN_VARIETY = {"नं. १": "No.1", "नं. २": "No.2", "नं. ३": "No.3"}
QUINTAL = "क्विंटल"


class _RowParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag == "td" and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == "td" and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _num(s: str) -> float | None:
    s = s.replace(",", "").strip()
    if not s or s in {"-", "---", "NA"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_rows(rows: Iterable[list[str]], commodity: str = "Onion") -> list[PriceRecord]:
    out: list[PriceRecord] = []
    current: date | None = None
    for cells in rows:
        if len(cells) == 1:
            try:
                current = parse_dmy(cells[0])
            except ValueError:
                current = None
            continue
        if len(cells) != 7 or current is None:
            continue
        market, variety_mr, unit, arrival, mn, mx, modal = cells
        variety, grade = VARIETY_MAP.get(variety_mr), "FAQ"
        if variety is None and variety_mr in GRADE_IN_VARIETY:
            variety, grade = "Other", GRADE_IN_VARIETY[variety_mr]
        if variety is None:
            variety = variety_mr  # unknown spelling kept as-is; the loader queues it for review
        arr = _num(arrival)
        arrival_t = arr / 10.0 if (arr is not None and unit == QUINTAL) else None
        out.append(PriceRecord(
            price_date=current, raw_state="Maharashtra", raw_district=None, raw_market=market,
            commodity=commodity, variety=variety, grade=grade, arrival_tonnes=arrival_t,
            min_price=_num(mn), modal_price=_num(modal), max_price=_num(mx),
            raw={"unit": unit, "arrival": arrival, "variety": variety_mr},
        ))
    return out


def parse_html(html: str, commodity: str = "Onion") -> list[PriceRecord]:
    p = _RowParser()
    p.feed(html)
    return parse_rows(p.rows, commodity)


def parse_tsv(text: str, commodity: str = "Onion") -> list[PriceRecord]:
    """Parse the snapshot TSV in data/snapshots (same columns as the HTML)."""
    rows, cur = [], None
    for line in text.splitlines():
        if not line or line.startswith(("#", "date\t")):
            continue
        d, *rest = line.split("\t")
        if d != cur:
            rows.append([d])
            cur = d
        rows.append(rest)
    return parse_rows(rows, commodity)


def validate_unit(rec: PriceRecord) -> list[str]:
    """MSAMB-specific: arrivals in pieces can't be compared with quintal prices, so reject them."""
    unit = rec.raw.get("unit")
    return [] if unit == QUINTAL else [f"unsupported unit '{unit}'"]


class MsambConnector(Connector):
    source_code = "msamb"
    max_requests_per_minute = 10

    def __init__(self, client: PoliteClient | None = None):
        self.client = client or PoliteClient(per_minute=self.max_requests_per_minute)

    def fetch(self, req: FetchRequest) -> Iterable[RawPayload]:
        code = COMMODITY_CODES[(req.commodity or "onion").lower().replace(" ", "_")]
        r = self.client.get(URL, params={"commodityCode": code, "apmcCode": "null"}, headers={"Referer": REFERER})
        if not r.content.strip():
            raise EmptyResponseError(f"MSAMB returned an empty body for commodity {code}; check the Referer/endpoint")
        yield RawPayload(content=r.content, content_type="text/html", url=str(r.url))

    def parse(self, payload: RawPayload) -> Iterable[PriceRecord]:
        code = parse_qs(urlparse(payload.url).query).get("commodityCode", ["08035"])[0]
        recs = parse_html(payload.content.decode("utf-8", errors="replace"), COMMODITY_NAMES.get(code, "Onion"))
        return recs  # date-window filtering happens in the pipeline (source returns ~8 days)
