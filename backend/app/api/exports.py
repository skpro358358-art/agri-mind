"""Export markets for exporters and FPOs: top destinations and one country's history + 3-month outlook.
Public (UN Comtrade data is public). No login needed."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import settings
from app.core.db import get_conn
from app.core.timeutil import today_ist
from app.exports import dubai as D
from app.exports import summary as S

router = APIRouter(prefix="/v1/exports", tags=["exports"])


def _fx():
    s = settings()
    return (s.export_fx_usd_inr, s.export_fx_date) if s.export_fx_usd_inr > 0 else None


@router.get("/{commodity}/destinations")
def destinations(commodity: str, months: int = Query(12, ge=1, le=36), top: int = Query(25, ge=1, le=50),
                 conn=Depends(get_conn)):
    try:
        return S.destinations(conn, commodity, months, top, today_ist(), _fx())
    except LookupError:
        raise HTTPException(404, f"Unknown or inactive commodity '{commodity}'") from None


@router.get("/{commodity}/countries/{iso3}")
def country(commodity: str, iso3: str, conn=Depends(get_conn)):
    try:
        return S.country(conn, commodity, iso3.upper(), today_ist())
    except LookupError as e:
        raise HTTPException(404, f"Unknown '{e}'") from None


@router.get("/{commodity}/dubai")
def dubai(commodity: str, conn=Depends(get_conn)):
    """Dubai/UAE outlook: India's export price to the UAE, published months and estimates up to next month."""
    try:
        return D.outlook(conn, commodity, today_ist())
    except LookupError:
        raise HTTPException(404, f"No Dubai outlook for '{commodity}'") from None
