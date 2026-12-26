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
ONION = 403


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
        try:
            year = int(r.get("Year"))
        except (TypeError, ValueError):
            continue
        v = r.get("Value")
        out.append(ProductionRow(item_code=int(r.get("Item Code") or item_code), area=str(r.get("Area", "")).strip(),
                                 area_m49=(str(r["Area Code (M49)"]).strip("'") if r.get("Area Code (M49)") else None),
                                 year=year, production_t=float(v) if v not in (None, "") else None, flag=r.get("Flag")))
    return out


class FaostatConnector:
    def __init__(self, client: PoliteClient | None = None):
        self.client = client or PoliteClient(per_minute=6, timeout=180.0)

    def production(self, years: list[int], item_code: int = ONION) -> list[ProductionRow]:
        params = {"item": item_code, "element": 2510, "year": ",".join(map(str, years)), "output_type": "objects",
                  "show_codes": "true", "show_flags": "true", "null_values": "false"}
        return parse(self.client.get(URL, params=params).json(), item_code)
