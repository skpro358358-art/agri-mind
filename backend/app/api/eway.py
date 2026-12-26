"""GST e-way bills by state and month: overall goods movement (all goods, not crop-specific). Public, no login.

  GET /v1/eway?state=MH
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_conn

router = APIRouter(prefix="/v1", tags=["eway"])
SOURCE = "GSTN e-way bill statistics (tutorial.gst.gov.in)"


def _chg(new, old):
    return round(100 * (float(new) / float(old) - 1), 1) if new is not None and old else None


@router.get("/eway")
def eway(state: str = Query("MH", max_length=3), conn=Depends(get_conn)):
    st = state.upper()
    with conn.cursor() as cur:
        cur.execute("""SELECT month, state_code, flow, bills, value_rs_cr FROM ext.eway_monthly ORDER BY month""")
        rows = cur.fetchall()
        cur.execute("SELECT name FROM ref.states WHERE code=%s", (st,))
        nm = cur.fetchone()
    if not rows:
        raise HTTPException(404, "E-way bill data not loaded yet")
    months = sorted({r[0] for r in rows})
    mine = [r for r in rows if r[1] == st]
    if not mine:
        raise HTTPException(404, "No e-way bill data for this state")

    def series(rs):
        by: dict = {}
        for m, _, flow, bills, val in rs:
            d = by.setdefault(m, {"month": m.isoformat()})
            d[flow.lower()] = {"bills": int(bills) if bills is not None else None,
                               "value_rs_cr": round(float(val)) if val is not None else None}
        return [by[m] for m in months if m in by]

    s = series(mine)
    last, prev = s[-1], (s[-2] if len(s) > 1 else None)
    latest = {"month": last["month"]}
    for f in ("within", "outgoing", "incoming"):
        cur_v = last.get(f, {}).get("value_rs_cr")
        latest[f] = {**last.get(f, {}), "value_change_pct": _chg(cur_v, prev.get(f, {}).get("value_rs_cr") if prev else None),
                     "change_since_first_pct": _chg(cur_v, s[0].get(f, {}).get("value_rs_cr"))}
    out_v, in_v = last.get("outgoing", {}).get("value_rs_cr"), last.get("incoming", {}).get("value_rs_cr")
    latest["net_out_rs_cr"] = out_v - in_v if out_v is not None and in_v is not None else None
    # rank among states by goods sent to other states in the latest month
    lm = months[-1]
    out_rank = sorted(((float(v or 0), c) for m, c, f, _, v in rows if m == lm and f == "OUTGOING" and c != "OT"),
                      reverse=True)
    rank = next((i + 1 for i, (_, c) in enumerate(out_rank) if c == st), None)
    india = {}
    for f in ("WITHIN", "OUTGOING"):
        india[f.lower()] = [{"month": m.isoformat(),
                             "value_rs_cr": round(sum(float(v or 0) for mm, _, ff, _, v in rows if mm == m and ff == f))}
                            for m in months]
    return {"state": st, "name": nm[0] if nm else st, "months": s, "latest": latest,
            "outgoing_rank": rank, "states_ranked": len(out_rank), "india": india,
            "note": "All goods moved under GST e-way bills, not onion alone: a sign of overall trade activity.",
            "source": SOURCE}
