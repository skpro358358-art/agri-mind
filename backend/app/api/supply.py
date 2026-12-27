"""Crop supply: government area and production estimates (India and the main states) for a crop.

Source: data/seed/hort_estimates.csv (Dept. of Agriculture & Farmers Welfare releases; see data/seed/README.md).
The newest release of the newest crop year is compared with the previous crop year's final figure. Public, no login.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_conn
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
               for r in sorted((r for r in rs if r["geo"] == "IN"),
                              key=lambda r: (r["crop_year"], RANK.get(r["release"], 0), r["release_date"]))]
    state_history: dict[str, list] = {}
    for g in sorted({r["geo"] for r in rs} - {"IN"}):
        yrs = sorted({r["crop_year"] for r in rs if r["geo"] == g})
        state_history[g] = [{"crop_year": y, "release": b["release"], "production_lakh_t": b["production_lakh_t"]}
                            for y in yrs if (b := best(g, y))]
    return {"commodity": crop, "crop_year": cur_year, "prev_crop_year": prev_year, "national": national,
            "states": states, "history": history, "state_history": state_history,
            "sources": sorted({r["source_url"] for r in rs})}


# ------------------------------------------------------------------ onion supply-demand balance
LOSS_PCT = 7.27          # NABCONS 2022 post-harvest loss study (ref. 2020-22): onion 5.31% farm + 1.96% market
LOSS_SOURCE = "https://pib.gov.in/PressReleasePage.aspx?PRID=2151371"
EXPORT_HS = "070310"     # fresh or chilled onions and shallots (dehydrated onion, 071220, is processed: not counted)


def _household(seed_dir: Path = SEED_DIR) -> dict | None:
    p = seed_dir / "onion_household_consumption.csv"
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["geo"] == "IN":
                return {"lakh_t": float(r["household_consumption_lakh_t"]), "year": r["year"], "source": r["source_url"]}
    return None


def _crop_year_months(cy: str) -> tuple[str, str]:
    y = int(cy[:4])
    return f"{y}-07-01", f"{y + 1}-06-01"


def balance(conn, seed_dir: Path = SEED_DIR) -> dict:
    """Onion balance per crop year (July-June). Every line says whether it is verified (an official figure) or
    estimated (a ratio or survey carried forward); the last line is what is left unexplained, never forced to zero."""
    rs = [r for r in rows(seed_dir) if r["crop"] == "onion" and r["geo"] == "IN"]
    hh = _household(seed_dir)
    years = sorted({r["crop_year"] for r in rs})
    out = []
    for cy in years:
        rel = max((r for r in rs if r["crop_year"] == cy), key=lambda r: (RANK.get(r["release"], 0), r["release_date"]))
        prod = rel["production_lakh_t"]
        start, end = _crop_year_months(cy)
        with conn.cursor() as cur:
            cur.execute("""SELECT sum(qty_kg) / 1e8, count(DISTINCT period_month), max(period_month) FROM ext.trade_flows
                           WHERE reporter_iso3 = 'IND' AND partner_iso3 = 'WLD' AND flow = 'EXPORT' AND hs_code = %s
                             AND period_month BETWEEN %s AND %s""", (EXPORT_HS, start, end))
            exp, months, last = cur.fetchone()
        exp = round(float(exp), 2) if exp is not None else None
        with conn.cursor() as cur:
            cur.execute("""SELECT sum(qty_kg) / 1e8, count(DISTINCT period_month) FROM ext.trade_flows
                           WHERE reporter_iso3 = 'IND' AND partner_iso3 = 'WLD' AND flow = 'IMPORT' AND hs_code = %s
                             AND period_month BETWEEN %s AND %s""", (EXPORT_HS, start, end))
            imp, imp_months = cur.fetchone()
        imp = round(float(imp), 2) if imp is not None else None
        loss = round(prod * LOSS_PCT / 100, 2)
        lines = [
            {"key": "production", "lakh_t": prod, "status": "verified",
             "note": f"Govt estimate ({rel['release']})", "source": rel["source_url"]},
            {"key": "exports", "lakh_t": exp, "status": "verified" if months == 12 else "partial",
             "months": months, "last_month": last.isoformat() if last else None,
             "note": "India-reported exports to the world, HS 070310 (fresh)", "source": "UN Comtrade"},
            {"key": "losses", "lakh_t": loss, "status": "estimated",
             "note": f"{LOSS_PCT}% of production (NABCONS 2022 study); storage losses in chawls can be higher",
             "source": LOSS_SOURCE},
        ]
        if imp is not None:
            lines.insert(1, {"key": "imports", "lakh_t": imp, "status": "verified" if imp_months == 12 else "partial",
                             "months": imp_months, "note": "India-reported imports, HS 070310", "source": "UN Comtrade"})
        avail = round(prod + (imp or 0) - (exp or 0) - loss, 2)
        if hh:
            lines.append({"key": "household", "lakh_t": hh["lakh_t"], "status": "estimated",
                          "note": f"Household consumption from MoSPI survey {hh['year']}, carried forward unchanged",
                          "source": hh["source"]})
            other = round(avail - hh["lakh_t"], 2)
            lines.append({"key": "other", "lakh_t": other, "status": "residual",
                          "note": "Left over: hotels and restaurants, processing, seed, change in stocks, and errors "
                                  "in the other lines"})
        out.append({"crop_year": cy, "lines": lines, "available_after_exports_losses": avail,
                    "cover_ratio": round(avail / hh["lakh_t"], 2) if hh else None})
    return {"commodity": "onion", "unit": "lakh tonnes", "crop_year_months": "July-June", "years": out,
            "imports_note": "Imports are added where loaded (UN Comtrade); they are small.",
            "not_public": ["opening and closing stocks (farm chawls and trader stores)", "processing use"]}


@router.get("/onion/balance")
def onion_balance(conn=Depends(get_conn)):
    return balance(conn)


def cold_storage(seed_dir: Path = SEED_DIR) -> dict:
    p = seed_dir / "cold_storage_capacity.csv"
    with open(p, encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    names = _state_names(seed_dir)
    years = sorted({int(r["year"]) for r in data})
    by: dict[str, dict[int, int]] = {}
    for r in data:
        by.setdefault(r["geo"], {})[int(r["year"])] = int(r["capacity_t"])
    latest, first = years[-1], years[0]
    states = [{"geo": g, "name": names.get(g, g), "capacity_lakh_t": round(v[latest] / 1e5, 2),
               "change_pct": _chg(v.get(latest), v.get(first))}
              for g, v in by.items() if g != "IN" and v.get(latest)]
    states.sort(key=lambda x: -x["capacity_lakh_t"])
    return {"year": latest, "since": first, "india_lakh_t": round(by["IN"][latest] / 1e5, 2),
            "india_history": [{"year": y, "capacity_lakh_t": round(by["IN"][y] / 1e5, 2)} for y in years],
            "states": states,
            "note": "Cold stores hold mostly potato; onion is kept in ventilated farm stores (kanda chawl) that these "
                    "figures do not count.",
            "source": data[0]["source_url"]}


@router.get("/onion/districts")
def onion_districts(state: str = "MH", conn=Depends(get_conn)):
    """District and taluka onion figures as published, grouped by district; each row keeps its stage and source.
    Official district production for Maharashtra exists only for 2003-04 (DES); later rows are planting progress
    reported by the state Agriculture Department through newspapers (low confidence)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT s.district, s.taluka, s.season, s.crop_year, s.measure, s.value::float, s.unit, s.stage,
                              s.as_of, s.source_url, s.note, r.confidence
                       FROM ext.district_crop_stats s JOIN ext.source_reliability r ON r.source_key = s.source_key
                       WHERE s.crop = 'onion' AND s.state_code = %s
                       ORDER BY s.district, s.crop_year DESC, s.taluka NULLS FIRST, s.season, s.measure""", (state.upper(),))
        rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "No district figures")
    out: dict[str, list] = {}
    for d, t, season, cy, m, v, unit, stage, as_of, url, note, conf in rows:
        out.setdefault(d, []).append({"taluka": t, "season": season, "crop_year": cy, "measure": m, "value": v,
                                      "unit": unit, "stage": stage, "as_of": as_of.isoformat() if as_of else None,
                                      "source_url": url, "note": note, "confidence": conf})
    order = sorted(out, key=lambda d: (-len(out[d]), d))
    return {"state": state.upper(), "districts": [{"district": d, "rows": out[d]} for d in order],
            "note": "Official district onion production for Maharashtra is published only for 2003-04. Recent rows "
                    "are planting progress (area planted to date) reported by the state Agriculture Department "
                    "through newspapers, not final estimates."}


@router.get("/onion/storage")
def onion_storage(conn=Depends(get_conn)):
    """Onion storage figures as published (ext.storage_capacity). Capacity is not stock: a full store and an empty one
    have the same capacity, so these figures are never used as a stock estimate."""
    with conn.cursor() as cur:
        cur.execute("SELECT source_key, confidence FROM ext.source_reliability")
        conf = dict(cur.fetchall())
        cur.execute("""SELECT geo, storage_type, measure, quantity_t::float, units, period, as_of, status, description,
                              source_url, source_key FROM ext.storage_capacity WHERE commodity='onion'
                       ORDER BY geo, as_of DESC""")
        rows = [{"geo": g, "storage_type": t, "measure": m, "quantity_t": q, "units": u, "period": p,
                 "as_of": a.isoformat(), "status": st, "description": d, "source_url": url,
                 "confidence": conf.get(sk, "low")} for g, t, m, q, u, p, a, st, d, url, sk in cur.fetchall()]
    if not rows:
        raise HTTPException(404, "No storage figures yet")
    return {"commodity": "onion", "rows": rows,
            "note": "Published storage figures. Capacity is how much could be stored, not how much is stored now; "
                    "'quantity stored' and 'capacity added' are shown as such. Figures come from different years and "
                    "sources and are not added together."}


@router.get("/storage/cold")
def storage():
    return cold_storage()


@router.get("/{commodity}")
def supply(commodity: str):
    try:
        return summary(commodity)
    except LookupError:
        raise HTTPException(404, f"No production estimates for '{commodity}'") from None
