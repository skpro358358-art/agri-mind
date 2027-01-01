"""Write the public app's data as static JSON files, for a website with no server (GitHub Pages).

Every file is the exact answer of the real API (called in-process), so the website shows what the laptop server would:
  states.json                                    states with at least one reporting yard
  markets_state-<XX>.json                        that state's main yards with recent prices (app filters by name)
  commodities.json
  markets/<id>/prices_commodity-<c>_range-<r>.json
  markets/<id>/forecast_commodity-<c>_lang-<l>.json
  advisor/<c>/<id>.json                          the sell/hold advisor's per-market base (the app adds transport,
                                                 storage loss and quantity, as the server does)
  exports/<c>/destinations.json, exports/<c>/countries/<ISO3>.json
  advisor_notes.json, meta.json
No personal data: only public endpoints are called, without a login.

  python -m app.static_site <out_dir>
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

LANGS = ["en", "hi", "mr", "gu", "kn", "te", "ta"]
RANGES = ["1M", "1Y", "10Y"]
IST = ZoneInfo("Asia/Kolkata")


def fname(path: str, params: dict[str, str] | None = None) -> str:
    """'/v1/markets/1/prices' + {range, commodity} -> 'markets/1/prices_commodity-onion_range-1M.json'.
    Same rule as staticPath() in mobile/src/lib/api.ts."""
    p = path.removeprefix("/v1/").strip("/")
    if params:
        p += "_" + "_".join(f"{k}-{params[k]}" for k in sorted(params))
    return p + ".json"


class Exporter:
    def __init__(self, out: Path, client: TestClient):
        self.out, self.c, self.n, self.bytes = out, client, 0, 0

    def _reset_limits(self):
        from app.core.ratelimit import limiter
        if hasattr(limiter, "reset"):
            limiter.reset()

    def save(self, name: str, data) -> None:
        f = self.out / name
        f.parent.mkdir(parents=True, exist_ok=True)
        b = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).encode()
        f.write_bytes(b)
        self.n += 1
        self.bytes += len(b)

    def get(self, path: str, params: dict[str, str] | None = None, save=True):
        if self.n % 200 == 0:
            self._reset_limits()
        r = self.c.get(path, params=params)
        if r.status_code == 200:
            if save:
                self.save(fname(path, params), r.json())
            return r.json()
        if r.status_code not in (404, 422):
            raise RuntimeError(f"{path} {params}: HTTP {r.status_code} {r.text[:200]}")
        return None


def pairs_with_data(conn) -> dict[str, set[int]]:
    """commodity -> main yards with any price in the last 10 years (skips thousands of empty requests)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT c.code, COALESCE(m.parent_market_id, m.id)
                       FROM mkt.v_prices_canonical p JOIN ref.markets m ON m.id = p.market_id
                       JOIN ref.commodities c ON c.id = p.commodity_id
                       WHERE c.is_active AND p.price_date >= current_date - 3660 GROUP BY 1, 2""")
        out: dict[str, set[int]] = {}
        for code, mid in cur.fetchall():
            out.setdefault(code, set()).add(mid)
    return out


def advisor_base(e: Exporter, crop: str, market_id: int):
    """The advisor for one market with no transport, no storage loss, 1 quintal: its rows are the market's own
    prices; the app applies the user's transport cost, storage loss and quantity (same formula as the server)."""
    e._reset_limits()
    r = e.c.post("/v1/advisor", json={"commodity": crop, "quantity_qtl": 1, "storage_loss_pct_per_week": 0,
                                       "lang": "en", "options": [{"market_id": market_id, "transport_rs_per_qtl": 0}]})
    if r.status_code != 200:
        return None
    j = r.json()
    rows = [{k: o.get(k) for k in ("horizon_days", "price_date", "p10", "p50", "p90", "confidence")} for o in j["options"]]
    return {"market_id": market_id, "rows": rows, "is_synthetic": j["is_synthetic"]}


def export(out: Path, conn, client: TestClient) -> dict:
    from app.api.advisor import NOTE
    t0 = time.time()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    e = Exporter(out, client)
    states = [s for s in (e.get("/v1/states", save=False) or []) if s["markets"] or s["code"] == "MH"]
    e.save("states.json", states)
    markets = []
    for st in states:     # one list per state for the app's state dropdown (yards with a price in ~13 months)
        ms = e.get("/v1/markets", {"state": st["code"], "limit": "3000", "with_data": "true"}, save=False) or []
        e.save(f"markets_state-{st['code']}.json", ms)
        markets += ms
    commodities = e.get("/v1/commodities") or []
    e.get("/v1/hscodes")                                    # fruit & vegetable HS/HSN code finder
    have = pairs_with_data(conn)
    main_ids = {m["id"] for m in markets}
    stats = {}
    for c in [x["code"] for x in commodities]:
        ids = sorted(have.get(c, set()) & main_ids)
        nf = na = 0
        for mid in ids:
            for rg in RANGES:
                e.get(f"/v1/markets/{mid}/prices", {"range": rg, "commodity": c})
            e.get(f"/v1/markets/{mid}/varieties", {"commodity": c})        # 404 (not saved): no price in 30 days
            if e.get(f"/v1/markets/{mid}/forecast", {"lang": "en", "commodity": c}) is not None:
                nf += 1
                for lang in LANGS[1:]:
                    e.get(f"/v1/markets/{mid}/forecast", {"lang": lang, "commodity": c})
            base = advisor_base(e, c, mid)
            if base:
                e.save(f"advisor/{c}/{mid}.json", base)
                na += 1
        e.get(f"/v1/supply/{c}")
        e.get(f"/v1/accuracy/{c}")
        e.get(f"/v1/bestmarket/{c}")
        for st in states:
            e.get(f"/v1/compare/{c}", {"state": st["code"]})
        e.get(f"/v1/exports/{c}/dubai")
        dest = e.get(f"/v1/exports/{c}/destinations")
        for d in (dest or {}).get("destinations", []):
            if d.get("iso3"):
                e.get(f"/v1/exports/{c}/countries/{d['iso3']}")
        stats[c] = {"markets": len(ids), "forecasts": nf, "advisor": na}
    e.get("/v1/gov/onion/buffer")
    e.get("/v1/supply/onion/districts", {"state": "MH"})
    for st in states:
        e.get("/v1/satellite", {"state": st["code"]})     # 404 (not saved) until Sentinel-2 data are loaded
        e.get(f"/v1/geo/districts/{st['code']}")           # 404 (not saved) for states without a map file
    for st in states:
        e.get("/v1/weather", {"state": st["code"]})       # 404 (not saved) where we have no weather points
    e.get("/v1/supply/onion/balance")
    e.get("/v1/supply/storage/cold")
    e.get("/v1/supply/onion/storage")
    e.get("/v1/exports/onion/competitors")                 # 404 (not saved) until Comtrade mirror data arrive
    e.get("/v1/world/onion")
    ex = e.get("/v1/world/onion/exporters")                # 404 (not saved) until Comtrade yearly data arrive
    for y in (ex or {}).get("years", [])[-3:]:               # the year chips on the Global tab
        e.get("/v1/world/onion/exporters", {"year": str(y["year"])})
    e.get("/v1/costs")
    for st in states:
        e.get("/v1/eway", {"state": st["code"]})          # 404 (not saved) for a state with no e-way bill rows
    e.save("advisor_notes.json", NOTE)
    with conn.cursor() as cur:
        cur.execute("SELECT max(price_date) FROM mkt.market_prices")
        latest = cur.fetchone()[0]
        cur.execute("SELECT max(issue_date) FROM ml.forecasts")
        fc = cur.fetchone()[0]
    meta = {"generated_at": datetime.now(IST).isoformat(timespec="minutes"), "latest_price_date": latest,
            "latest_forecast_date": fc, "states": len(states), "markets": len(markets), "files": e.n + 1, "bytes": e.bytes, "commodities": stats,
            "seconds": round(time.time() - t0)}
    e.save("meta.json", meta)
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    a = ap.parse_args(argv)
    from app.core.config import get_settings
    from app.core.db import pool
    from app.main import app
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as conn, TestClient(app) as client:
        print(json.dumps(export(Path(a.out), conn, client), default=str, indent=2))
    pool().close()


if __name__ == "__main__":
    main()
