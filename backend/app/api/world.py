"""Phase 3, trade and international. Public, no login.

  GET /v1/exports/onion/competitors   who supplies India's onion buyers (exporters' own reports, UN Comtrade),
                                      India's onion imports and dehydrated-onion exports
  GET /v1/world/onion                 world production by country (FAOSTAT)
  GET /v1/world/onion/exporters       the world's top onion exporters, latest well-reported year (UN Comtrade)
  GET /v1/costs                       USD/INR and AED/INR (ECB reference), diesel prices, road freight rates

Competitor shares count only exporters that report monthly to Comtrade (India, Pakistan, Egypt, Turkey,
Netherlands); China and Iran do not, so a buyer's real total is larger and the screen says so.
"""
from __future__ import annotations

import csv
from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_conn
from app.pipeline.load import SEED_DIR

router = APIRouter(prefix="/v1", tags=["world"])

BUYERS = ["ARE", "BGD", "MYS", "LKA", "NPL", "SGP"]
ORIGINS = ["IND", "PAK", "EGY", "TUR", "NLD"]
NOT_REPORTING = ["China", "Iran"]
# NCAER/DPIIT "Assessment of Logistics Cost in India" (Sept 2025): road average 3.78 Rs per tonne-km,
# 55-tonne trailer 1.51, light commercial vehicle 11.03.
FREIGHT = {"average": 3.78, "heavy_trailer": 1.51, "light_truck": 11.03,
           "source": "https://ncaer.org/logistics-dashboard/", "study": "NCAER/DPIIT logistics cost study, 2025"}
MIN_PREV_MONTHS = 10   # a year-earlier share is shown only when competitor reports cover most of that year
ROAD_FACTOR = 1.3      # road distance ~ 1.3 x straight-line distance (a common planning ratio; an estimate)


def _months_back(d: date, n: int) -> date:
    y, m = d.year, d.month - n
    while m <= 0:
        y, m = y - 1, m + 12
    return date(y, m, 1)


@router.get("/exports/onion/competitors")
def competitors(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT max(period_month) FROM ext.trade_flows WHERE hs_code='070310' AND flow='EXPORT'
                       AND reporter_iso3 <> 'IND'""")
        last = cur.fetchone()[0]
        if last is None:
            raise HTTPException(404, "Competitor trade data not loaded yet")
        start, prev_start = _months_back(last, 11), _months_back(last, 23)
        # only months for which competitor reports are loaded (they arrive a few months a day), so India's months
        # never stand alone and inflate its share
        cur.execute("""SELECT DISTINCT period_month FROM ext.trade_flows WHERE hs_code='070310' AND flow='EXPORT'
                       AND reporter_iso3 = ANY(%s) AND reporter_iso3 <> 'IND' AND period_month BETWEEN %s AND %s""",
                    (ORIGINS, prev_start, last))
        covered = sorted(r[0] for r in cur.fetchall())
        recent_m = [m for m in covered if m >= start]
        prev_m = [m for m in covered if m < start]
        cur.execute("""SELECT partner_iso3, reporter_iso3, period_month >= %s AS recent, sum(qty_kg) / 1000.0,
                              sum(value_usd), count(DISTINCT period_month)
                       FROM ext.trade_flows WHERE hs_code='070310' AND flow='EXPORT' AND reporter_iso3 = ANY(%s)
                         AND partner_iso3 = ANY(%s) AND period_month = ANY(%s)
                       GROUP BY 1, 2, 3""", (start, ORIGINS, BUYERS + ["WLD"], covered))
        rows = cur.fetchall()
        cur.execute("SELECT iso3, name FROM ref.countries")
        names = dict(cur.fetchall())
        # India's own imports and dehydrated exports over the same 12 months
        cur.execute("""SELECT hs_code, flow, sum(qty_kg) / 1000.0, sum(value_usd), count(DISTINCT period_month)
                       FROM ext.trade_flows WHERE reporter_iso3='IND' AND partner_iso3='WLD'
                         AND ((hs_code='070310' AND flow='IMPORT') OR (hs_code='071220' AND flow='EXPORT'))
                         AND period_month BETWEEN %s AND %s GROUP BY 1, 2""", (start, last))
        india_other = {(h, f): (t, v, n) for h, f, t, v, n in cur.fetchall()}
    data: dict[str, dict] = {}
    for par, rep, recent, t, v, n in rows:
        b = data.setdefault(par, {"recent": {}, "prev": {}})
        b["recent" if recent else "prev"][rep] = {"t": float(t or 0), "usd": float(v or 0), "months": n}

    def share(d: dict) -> dict:
        tot = sum(x["t"] for x in d.values())
        return {k: round(100 * x["t"] / tot, 1) if tot else None for k, x in d.items()}

    buyers = []
    for b in BUYERS + ["WLD"]:
        if b not in data:
            continue
        rec, prev = data[b]["recent"], data[b]["prev"]
        sr = share(rec)
        sp = share(prev) if len(prev_m) >= MIN_PREV_MONTHS else {}
        origins = sorted(({"iso3": o, "name": names.get(o, o), "tonnes": round(x["t"]),
                           "usd_per_kg": round(x["usd"] / (x["t"] * 1000), 3) if x["t"] else None,
                           "share_pct": sr.get(o), "prev_share_pct": sp.get(o), "months": x["months"]}
                          for o, x in rec.items()), key=lambda r: -r["tonnes"])
        buyers.append({"iso3": b, "name": names.get(b, b), "total_t": round(sum(x["t"] for x in rec.values())),
                       "origins": origins, "india_share_pct": sr.get("IND"), "india_prev_share_pct": sp.get("IND"),
                       "reporting_origins": len(rec)})

    def other(key):
        t, v, n = india_other.get(key, (None, None, 0))
        return {"tonnes": round(float(t)) if t is not None else None, "usd": round(float(v)) if v is not None else None,
                "months": n}
    return {"commodity": "onion", "hs_code": "070310",
            "from": (recent_m[0] if recent_m else start).isoformat(), "to": last.isoformat(),
            "months": len(recent_m), "prev_months": len(prev_m), "prev_from": prev_start.isoformat(), "buyers": buyers,
            "india_imports": other(("070310", "IMPORT")), "india_dehydrated_exports": other(("071220", "EXPORT")),
            "not_reporting": NOT_REPORTING,
            "note": "Exporters' own monthly reports to UN Comtrade (mirror data). Buyers' totals here count only the "
                    "five exporters that report monthly.",
            "source": "UN Comtrade"}


TOP_SHOWN = 10
WELL_REPORTED = 0.8   # a year is shown once at least 80% as many countries have reported as in the best-covered year


def comtrade_names() -> dict[int, tuple[str, str]]:
    with open(SEED_DIR / "comtrade_areas.csv", encoding="utf-8") as f:
        return {int(r["comtrade_code"]): (r["name"], r["iso3"]) for r in csv.DictReader(f)}


@router.get("/world/onion/exporters")
def world_exporters(year: int | None = None, conn=Depends(get_conn)):
    """Top exporters for one year (default: the latest year most countries have reported)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT year, reporter_code, partner_code, qty_kg / 1000.0, value_usd FROM ext.trade_annual
                       WHERE hs_code='070310' AND flow='EXPORT' AND qty_kg > 0""")
        rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "World exporter data not loaded yet")
    names = comtrade_names()
    world: dict[int, dict[int, tuple[float, float]]] = {}
    buyers: dict[tuple[int, int], list[tuple[int, float]]] = {}
    for y, rep, par, t, v in rows:
        if par == 0:
            world.setdefault(y, {})[rep] = (float(t), float(v or 0))
        else:
            buyers.setdefault((y, rep), []).append((par, float(t)))
    best = max(len(x) for x in world.values())
    complete = {y: len(x) >= WELL_REPORTED * best for y, x in world.items()}
    latest_complete = max((y for y, ok in complete.items() if ok), default=max(world))
    if year is None:
        year = latest_complete
    elif year not in world:
        raise HTTPException(404, f"No exporter data for {year}")
    cur_y, prev_y = world[year], world.get(year - 1, {})
    total = sum(t for t, _ in cur_y.values())
    ranked = sorted(cur_y.items(), key=lambda kv: -kv[1][0])

    def name(code):
        return names.get(code, (f"Area {code}", ""))

    out = []
    for i, (rep, (t, v)) in enumerate(ranked[:TOP_SHOWN]):
        prev = prev_y.get(rep)
        bl = sorted(buyers.get((year, rep), []), key=lambda b: -b[1])
        out.append({"rank": i + 1, "code": rep, "name": name(rep)[0], "iso3": name(rep)[1], "tonnes": round(t),
                    "value_usd": round(v), "usd_per_kg": round(v / (t * 1000), 3) if t and v else None,
                    "share_pct": round(100 * t / total, 1) if total else None,
                    "prev_tonnes": round(prev[0]) if prev else None,
                    "change_pct": round(100 * (t - prev[0]) / prev[0], 1) if prev and prev[0] else None,
                    "buyers_count": len(bl),
                    "top_buyers": [{"name": name(p)[0], "iso3": name(p)[1], "tonnes": round(bt),
                                    "share_pct": round(100 * bt / t, 1) if t else None} for p, bt in bl[:3]]})
    india = next((i + 1 for i, (rep, _) in enumerate(ranked) if rep == 699), None)
    # big exporters of the year before that have not reported this year yet (their figures arrive late)
    prev_top = [rep for rep, _ in sorted(prev_y.items(), key=lambda kv: -kv[1][0])[:TOP_SHOWN] if rep not in cur_y]
    return {"commodity": "onion", "hs_code": "070310", "year": year, "prev_year": year - 1,
            "reporters": len(cur_y), "world_t": round(total), "india_rank": india, "exporters": out,
            "not_reported": [name(r)[0] for r in prev_top],
            "complete": complete[year], "latest_complete": latest_complete,
            "years": [{"year": y, "reporters": len(world[y]), "complete": complete[y]} for y in sorted(world)],
            "source": "UN Comtrade (exporters' own yearly reports)",
            "note": "Fresh onion, HS 070310. Totals add up only the countries that reported for that year."}


@router.get("/world/onion")
def world_onion(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT area, area_m49, year, production_t, flag FROM ext.world_production
                       WHERE item_code=403 AND production_t IS NOT NULL ORDER BY year""")
        rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "World production not loaded yet")
    world = {y: float(p) for a, _, y, p, _ in rows if a == "World"}
    latest = max(y for a, _, y, _, _ in rows if a == "World") if world else max(r[2] for r in rows)
    aggregates = ("World", "Asia", "Africa", "Europe", "Americas", "Oceania")
    countries = [r for r in rows if r[2] == latest and not str(r[0]).startswith(aggregates)
                 and not any(w in str(r[0]) for w in ("countries", "Union", "Developing", "Developed", "Least",
                                                      "Land Locked", "Small Island", "income", "Net Food", "regions",
                                                      "Eastern", "Western", "Southern", "Northern", "Central",
                                                      "South-eastern", "Caribbean", "Melanesia", "Polynesia",
                                                      "Micronesia", "Australia and New Zealand"))]
    countries.sort(key=lambda r: -float(r[3]))
    tot = world.get(latest)
    top = [{"area": a, "production_t": round(float(p)), "share_pct": round(100 * float(p) / tot, 1) if tot else None,
            "flag": f} for a, _, _, p, f in countries[:12]]
    india_rank = next((i + 1 for i, r in enumerate(countries) if r[0] == "India"), None)
    series = {}
    for name in ("World", "India", "China, mainland", "China", "Egypt", "Pakistan"):
        s = [{"year": y, "production_t": round(float(p))} for a, _, y, p, _ in rows if a == name]
        if s:
            series[name] = s
    return {"item": "Onions and shallots, dry", "year": latest, "world_t": round(tot) if tot else None,
            "top": top, "india_rank": india_rank, "series": series,
            "source": "FAOSTAT (FAO), CC BY 4.0", "note": "FAOSTAT figures lag by about 18 months and may differ "
            "from India's own estimates (different crop years and revisions)."}


def _diesel() -> list[dict]:
    p = SEED_DIR / "fuel_prices.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["fuel"] == "diesel"]
    out = []
    for city in sorted({r["city"] for r in rows}):
        rs = sorted((r for r in rows if r["city"] == city), key=lambda r: r["as_of"])
        cur, first = rs[-1], rs[0]
        out.append({"city": city, "rs_per_litre": float(cur["rs_per_litre"]), "as_of": cur["as_of"],
                    "earlier": {"rs_per_litre": float(first["rs_per_litre"]), "as_of": first["as_of"]},
                    "source": cur["source_url"]})
    return out


@router.get("/costs")
def costs(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT rate_date, quote, rate, source FROM ext.fx_daily WHERE base='USD'
                       AND rate_date >= current_date - 400 ORDER BY rate_date""")
        fx = cur.fetchall()
    inr = [(d, float(r)) for d, q, r, _ in fx if q == "INR"]
    aed = {d: float(r) for d, q, r, _ in fx if q == "AED"}
    usd_inr = None
    if inr:
        d, r = inr[-1]
        ago = [x for x in inr if (d - x[0]).days >= 30]
        ref = ago[-1] if ago else inr[0]
        usd_inr = {"rate": round(r, 4), "date": d.isoformat(), "change_30d_pct": round(100 * (r / ref[1] - 1), 2),
                   "series": [{"date": x.isoformat(), "rate": round(y, 3)} for x, y in inr[-90:]],
                   "aed_inr": round(r / aed[d], 4) if d in aed else None, "source": fx[-1][3]}
    return {"usd_inr": usd_inr, "diesel": _diesel(),
            "freight_rs_per_tonne_km": FREIGHT, "road_factor": ROAD_FACTOR,
            "fx_note": "European Central Bank reference rate, not RBI's or a bank's buying rate.",
            "freight_note": "Study averages published in Sept 2025; diesel rose about 9% in May 2026, so current rates may be higher."}
