"""HS / HSN codes of all fruits and vegetables (chapters 07 and 08), for the Exports tab's code finder.

data/seed/hs_codes_fruit_veg.csv holds every 8-digit Indian tariff item (ITC-HS) of the two chapters as printed in
CBIC's Customs Tariff of India, First Schedule (Chapter 7 with the 2025 Finance Act changes, e.g. onion 0703 10 19;
Chapter 8 as amended to 2022), with the HS 2022 six-digit heading in UN Comtrade's wording (PDDL) and common local
names for searching. Each 8-digit code was checked to sit under a real HS 2022 six-digit code, and every six-digit code
of the two chapters has at least one 8-digit item.
"""
import csv
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends

from app.api.deps import get_conn

router = APIRouter(prefix="/v1", tags=["hscodes"])
SEED = Path(__file__).resolve().parents[3] / "data" / "seed" / "hs_codes_fruit_veg.csv"
SOURCES = [
    {"name": "CBIC, Customs Tariff of India (First Schedule), chapters 7 and 8", "url": "https://www.cbic.gov.in/"},
    {"name": "UN Comtrade, HS 2022 codes (six-digit wording)",
     "url": "https://comtradeapi.un.org/files/v1/app/reference/H6.json"},
]


@lru_cache(maxsize=1)
def _rows() -> list[dict]:
    with SEED.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@router.get("/hscodes")
def hscodes(conn=Depends(get_conn)):
    """All fruit and vegetable tariff items; `tracked` marks the six-digit codes whose trade this app follows."""
    with conn.cursor() as cur:
        cur.execute("SELECT code, hs_codes FROM ref.commodities WHERE is_active")
        tracked = {hs: c for c, codes in cur.fetchall() for hs in (codes or [])}
    items = [{**r, "keywords": [k.strip() for k in r["keywords"].split(";") if k.strip()],
              "tracked_crop": tracked.get(r["hs6"])} for r in _rows()]
    return {"items": items, "chapters": {"07": "Edible vegetables and certain roots and tubers",
                                         "08": "Edible fruit and nuts; peel of citrus fruit or melons"},
            "sources": SOURCES,
            "note": "Check the latest CBIC tariff and DGFT export policy before filing a shipping bill; codes change "
                    "with Finance Acts (onion 0703 10 10 became 0703 10 11 / 0703 10 19)."}
