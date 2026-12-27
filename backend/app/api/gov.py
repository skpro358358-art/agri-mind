"""Government onion buffer (Price Stabilisation Fund, bought and released by NAFED and NCCF), by season.

Announced targets are kept apart from actual procurement, and release starts and quantities are shown only as
reported. "Left in the buffer" is never official: it is procurement minus the releases and losses reported so far,
labelled as an Agri Mind estimate and dated, because later releases are usually not published.

Each season also carries the monthly government stock account (est.stock_accounts, account G, app.est.stock_g) and
the buffer's rail and road movements (ext.logistics_flows), which are part of releases and never subtracted again.

  GET /v1/gov/onion/buffer
"""
from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_conn

router = APIRouter(prefix="/v1/gov", tags=["government"])


def _f(v):
    return float(v) if v is not None else None


def seasons(proc: list[dict], stock: list[dict], conf: dict) -> list[dict]:
    by = defaultdict(lambda: {"procurement": [], "stock": []})
    for r in proc:
        by[r["season"]]["procurement"].append(r)
    for r in stock:
        by[r["season"]]["stock"].append(r)
    out = []
    for season in sorted(by, reverse=True):
        p, s = by[season]["procurement"], by[season]["stock"]

        def fig(r):
            return {"value": _f(r["quantity_t"]) if r["quantity_t"] is not None else _f(r["price"]),
                    "unit": "t" if r["quantity_t"] is not None else r["price_unit"], "as_of": r["as_of"].isoformat(),
                    "status": r["status"], "agency": r["agency"], "description": r["description"],
                    "source_url": r["source_url"], "confidence": conf.get(r["source_key"], "low")}

        def latest(rows, event):
            rs = sorted((r for r in rows if r["event"] == event), key=lambda r: r["as_of"])
            return rs[-1] if rs else None

        # actual procurement: agencies reported on the same date add up; the latest date wins
        acts = defaultdict(float)
        act_rows = [r for r in p if r["event"] == "PROCUREMENT" and r["status"] == "actual" and r["quantity_t"] is not None]
        for r in act_rows:
            acts[r["as_of"]] += float(r["quantity_t"])
        procured = None
        if acts:
            d = max(acts)
            rows = [r for r in act_rows if r["as_of"] == d]
            procured = {"value": acts[d], "unit": "t", "as_of": d.isoformat(), "status": "actual",
                        "agency": "+".join(sorted({r["agency"] for r in rows})),
                        "description": "; ".join(r["description"] for r in rows), "source_url": rows[0]["source_url"],
                        "confidence": min((conf.get(r["source_key"], "low") for r in rows), key=["low", "medium", "high"].index)}
        tgt, start, rel = latest(p, "TARGET"), latest(s, "RELEASE_START"), latest(s, "RELEASED")
        loss = latest(p, "LOSS")
        left = None
        if procured and (rel or loss):
            v = procured["value"] - (float(rel["quantity_t"]) if rel else 0) - (float(loss["quantity_t"]) if loss else 0)
            as_of = max(x["as_of"] for x in (rel, loss) if x)
            left = {"value": max(v, 0.0), "unit": "t", "as_of": as_of.isoformat(), "status": "estimate",
                    "confidence": "low", "description": "Procured minus releases and losses reported so far; "
                    "later releases are usually not published"}
        out.append({"season": season, "target": fig(tgt) if tgt else None, "procured": procured,
                    "procurement_price": [fig(r) for r in sorted((r for r in p if r["event"] == "PROCUREMENT_PRICE"),
                                                                 key=lambda r: r["as_of"])],
                    "release_start": fig(start) if start else None,
                    "released": [fig(r) for r in sorted((r for r in s if r["event"] == "RELEASED"), key=lambda r: r["as_of"])],
                    "retail_price": [fig(r) for r in s if r["event"] == "RETAIL_PRICE"],
                    "transport": [fig(r) for r in s if r["event"] == "TRANSPORT"],
                    "loss": fig(loss) if loss else None, "left_estimate": left})
    return out


@router.get("/onion/buffer")
def buffer(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT source_key, confidence FROM ext.source_reliability")
        conf = dict(cur.fetchall())
        cols = "season, agency, event, status, quantity_t, price, price_unit, as_of, description, source_url, source_key"
        cur.execute(f"SELECT {cols} FROM ext.gov_procurement ORDER BY as_of")
        names = [d.name for d in cur.description]
        proc = [dict(zip(names, r, strict=True)) for r in cur.fetchall()]
        cur.execute(f"SELECT {cols} FROM ext.gov_stock_movements ORDER BY as_of")
        names = [d.name for d in cur.description]
        stock = [dict(zip(names, r, strict=True)) for r in cur.fetchall()]
        cur.execute("""SELECT season, month, procured_cum_t::float, released_cum_t::float, lost_cum_t::float,
                              closing_t::float, last_report, inputs->>'release_started', inputs->>'release_reported'
                       FROM est.stock_accounts WHERE account='G' AND geo='IN' ORDER BY season, month""")
        acc = defaultdict(list)
        for se, m, p, r, lo, c, lr, st, rr in cur.fetchall():
            acc[se].append({"month": m.isoformat()[:7], "procured": p, "released": r, "lost": lo, "balance": c,
                            "last_report": lr.isoformat() if lr else None, "release_started": st == "true",
                            "release_reported": rr == "true"})
        cur.execute("""SELECT season, kind, event_date, origin, destination, quantity_t::float, rakes, wagons, status,
                              description, source_url, source_key
                       FROM ext.logistics_flows WHERE commodity='onion' AND is_buffer ORDER BY event_date""")
        moves = defaultdict(list)
        for se, k, d, o, de, q, rk, w, st, desc, url, sk in cur.fetchall():
            moves[se].append({"kind": k, "date": d.isoformat(), "origin": o, "destination": de, "quantity_t": q,
                              "rakes": rk, "wagons": w, "status": st, "description": desc, "source_url": url,
                              "confidence": conf.get(sk, "low")})
    if not proc and not stock:
        raise HTTPException(404, "No buffer data yet")
    ss = seasons(proc, stock, conf)
    for x in ss:
        x["account"] = acc.get(x["season"], [])
        x["movements"] = moves.get(x["season"], [])
    return {"commodity": "onion", "seasons": ss,
            "account_note": "Monthly balance = procurement reported so far - releases reported - losses reported "
                            "(Agri Mind calculation, not an official stock figure). Releases and losses are usually "
                            "reported late or not at all, so once a release is under way the real stock is likely "
                            "lower than this balance.",
            "note": "Price Stabilisation Fund onion buffer, bought and sold by NAFED and NCCF for the Department of "
                    "Consumer Affairs. Targets are announcements, not purchases. 'Left in the buffer' is an Agri Mind "
                    "estimate from the releases reported so far.",
            "source": "PIB press releases, parliamentary answers and news reports quoting officials (each figure links "
                      "to its source)"}
