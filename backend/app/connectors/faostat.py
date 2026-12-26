"""FAOSTAT world crop production (domain QCL), no key.

  GET https://fenixservices.fao.org/faostat/api/v1/en/data/QCL?item=403&element=2510&year=2020,...&output_type=objects
      &show_codes=true&show_flags=true&null_values=false
Records carry "Area", "Area Code (M49)", "Item Code", "Element", "Year", "Unit", "Value", "Flag". The filter code for
Production is 2510 but records label it 5510, so rows are kept by element name and unit (tonnes), not by code.
Item 403 = "Onions and shallots, dry (excluding dehydrated)". Licence CC BY 4.0. Data lag: about 18 months.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.connectors.http import PoliteClient

URL = "https://fenixservices.fao.org/faostat/api/v1/en/data/QCL"
# The API is often down (HTTP 521 on 2026-12-26); the bulk file of the whole domain (~34 MB zip) is the fallback.
BULK_URLS = [   # tried in order; the server answers 403 for a name it does not have
    "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data_(Normalized).zip",
    "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data_NOFLAG.zip",
]
ONION = 403
WORLD_CODE = 5000          # FAOSTAT area codes 5000+ are regions and groups (World = 5000)
CHINA_TOTAL = 351          # "China" = mainland + Hong Kong + Macao + Taiwan; "China, mainland" (41) is kept instead


def keep_area(code) -> bool:
    """Countries and World only: no regions, income groups or the China total (it would double-count)."""
    try:
        c = int(str(code).strip("'"))
    except (TypeError, ValueError):
        return True                      # no code given: keep (names are filtered again by the API)
    return c == WORLD_CODE or (c < WORLD_CODE and c != CHINA_TOTAL)


@dataclass
class ProductionRow:
    item_code: int
    area: str
    area_m49: str | None
    year: int
    production_t: float | None
    flag: str | None


def parse(payload: dict, item_code: int = ONION) -> list[ProductionRow]:
    out = []
    for r in payload.get("data", []):
        if "production" not in str(r.get("Element", "")).lower() or str(r.get("Unit", "")).lower() not in ("t", "tonnes"):
            continue
        if not keep_area(r.get("Area Code")):
            continue
        try:
            year = int(r.get("Year"))
        except (TypeError, ValueError):
            continue
        v = r.get("Value")
        out.append(ProductionRow(item_code=int(r.get("Item Code") or item_code), area=str(r.get("Area", "")).strip(),
                                 area_m49=(str(r["Area Code (M49)"]).strip("'") if r.get("Area Code (M49)") else None),
                                 year=year, production_t=float(v) if v not in (None, "") else None, flag=r.get("Flag")))
    return out


def parse_bulk_csv(lines, item_code: int = ONION, years: set[int] | None = None) -> list[ProductionRow]:
    """FAOSTAT bulk CSV, wide ("Y2023" columns) or normalized ("Year", "Value" columns). Only the item's
    production in tonnes is kept, so the 34 MB file never sits in memory as rows."""
    import csv
    out = []
    for r in csv.DictReader(lines):
        if str(r.get("Item Code", "")).strip("'") != str(item_code):
            continue
        if "production" not in str(r.get("Element", "")).lower() or str(r.get("Unit", "")).lower() not in ("t", "tonnes"):
            continue
        if not keep_area(r.get("Area Code")):
            continue
        m49 = str(r.get("Area Code (M49)") or "").strip("'") or None
        if "Year" in r:
            pairs = [(r["Year"], r.get("Value"))]
        else:
            pairs = [(k[1:], v) for k, v in r.items() if k and k.startswith("Y") and k[1:].isdigit()]
        for y, v in pairs:
            try:
                yi = int(y)
            except (TypeError, ValueError):
                continue
            if years and yi not in years or v in (None, ""):
                continue
            out.append(ProductionRow(item_code, str(r.get("Area", "")).strip(), m49, yi, float(v), r.get("Flag")))
    return out


class FaostatConnector:
    def __init__(self, client: PoliteClient | None = None):
        self.client = client or PoliteClient(per_minute=6, timeout=180.0)

    def production(self, years: list[int], item_code: int = ONION) -> list[ProductionRow]:
        params = {"item": item_code, "element": 2510, "year": ",".join(map(str, years)), "output_type": "objects",
                  "show_codes": "true", "show_flags": "true", "null_values": "false"}
        try:
            rows = parse(self.client.get(URL, params=params).json(), item_code)
            if rows:
                return rows
        except Exception as e:  # noqa: BLE001 - fall back to the bulk file
            print(f"FAOSTAT API failed ({str(e)[:80]}); using the bulk file", flush=True)
        return self.production_bulk(set(years), item_code)

    def production_bulk(self, years: set[int], item_code: int = ONION) -> list[ProductionRow]:
        import io
        import zipfile
        r, err = None, None
        for url in BULK_URLS:
            try:
                r = self.client.get(url)
                break
            except Exception as e:  # noqa: BLE001 - try the next name
                err = e
        if r is None:
            raise RuntimeError(f"FAOSTAT bulk file unavailable: {err}")
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv") and "All_Data" in n
                        and not any(x in n for x in ("AreaCodes", "ItemCodes", "Elements", "Flags")))
            with z.open(name) as f:
                return parse_bulk_csv(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace"), item_code, years)
