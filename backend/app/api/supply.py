"""Crop supply: government area and production estimates (India and the main states) for a crop.

Source: data/seed/hort_estimates.csv (Dept. of Agriculture & Farmers Welfare releases; see data/seed/README.md).
The newest release of the newest crop year is compared with the previous crop year's final figure. Public, no login.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.pipeline.load import SEED_DIR

router = APIRouter(prefix="/v1/supply", tags=["supply"])
RANK = {"final": 9, "AE3": 3, "AE2": 2, "AE1": 1}
STATE_NAMES: dict[str, str] = {}


def _num(x: str) -> float | None:
    return float(x) if x not in ("", None) else None


@lru_cache(maxsize=4)
def _rows(path: str, mtime: float) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        out = []
        for r in csv.DictReader(f):
            out.append({**r, "area_lakh_ha": _num(r["area_lakh_ha"]), "production_lakh_t": _num(r["production_lakh_t"])})
        return out


def rows(seed_dir: Path = SEED_DIR) -> list[dict]:
    p = seed_dir / "hort_estimates.csv"
    return _rows(str(p), p.stat().st_mtime) if p.exists() else []


def _state_names(seed_dir: Path = SEED_DIR) -> dict[str, str]:
    if not STATE_NAMES and (seed_dir / "states.csv").exists():
        with open(seed_dir / "states.csv", encoding="utf-8") as f:
            STATE_NAMES.update({r["code"]: r["name"] for r in csv.DictReader(f)})
        STATE_NAMES["IN"] = "India"
    return STATE_NAMES


def _chg(new: float | None, old: float | None) -> float | None:
    return round(100 * (new - old) / old, 1) if new is not None and old else None


def summary(crop: str, seed_dir: Path = SEED_DIR) -> dict:
    rs = [r for r in rows(seed_dir) if r["crop"] == crop]
    if not rs:
        raise LookupError(crop)
    names = _state_names(seed_dir)
    years = sorted({r["crop_year"] for r in rs})
    cur_year = years[-1]
    prev_year = years[-2] if len(years) > 1 else None

    def best(geo: str, year: str | None, final_only=False) -> dict | None:
        c = [r for r in rs if r["geo"] == geo and r["crop_year"] == year and (not final_only or r["release"] == "final")]
        return max(c, key=lambda r: (RANK.get(r["release"], 0), r["release_date"])) if c else None

    def entry(geo: str) -> dict | None:
        now, before = best(geo, cur_year), best(geo, prev_year, final_only=True) or best(geo, prev_year)
        if now is None:
            return None
        return {"geo": geo, "name": names.get(geo, geo), "release": now["release"], "release_date": now["release_date"],
                "area_lakh_ha": now["area_lakh_ha"], "production_lakh_t": now["production_lakh_t"],
                "prev_area_lakh_ha": before["area_lakh_ha"] if before else None,
                "prev_production_lakh_t": before["production_lakh_t"] if before else None,
                "production_change_pct": _chg(now["production_lakh_t"], before["production_lakh_t"] if before else None),
                "area_change_pct": _chg(now["area_lakh_ha"], before["area_lakh_ha"] if before else None)}

    national = entry("IN")
    states = [e for g in sorted({r["geo"] for r in rs} - {"IN"}) if (e := entry(g))]
    states.sort(key=lambda e: -(e["production_lakh_t"] or 0))
    history = [{"crop_year": r["crop_year"], "release": r["release"], "release_date": r["release_date"],
                "area_lakh_ha": r["area_lakh_ha"], "production_lakh_t": r["production_lakh_t"]}
               for r in sorted((r for r in rs if r["geo"] == "IN"), key=lambda r: (r["crop_year"], r["release_date"]))]
    return {"commodity": crop, "crop_year": cur_year, "prev_crop_year": prev_year, "national": national,
            "states": states, "history": history, "sources": sorted({r["source_url"] for r in rs})}


@router.get("/{commodity}")
def supply(commodity: str):
    try:
        return summary(commodity)
    except LookupError:
        raise HTTPException(404, f"No production estimates for '{commodity}'") from None
