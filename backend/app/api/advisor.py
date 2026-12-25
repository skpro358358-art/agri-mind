"""Sell/Hold advisor: which mandi and which day (within 28 days) gives the best net price.

net per quintal of today's stock = expected price × (1 − storage loss) − transport cost
  storage loss = loss % per week × weeks held (defaults per commodity: onion 1 %, tomato 15 %, ...)
  Days beyond the commodity's max_hold_days (tomato: 7) are never suggested.
Uses the P50 for ranking and shows P10/P90 so the risk is visible. Decision support only.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, client_ip, optional_user, rate_limit
from app.core.db import get_conn
from app.core.lang import fill
from app.core.timeutil import today_ist

router = APIRouter(prefix="/v1/advisor", tags=["advisor"])
NOTE = {"en": "Decision support only. Prices are estimates; check with your commission agent before selling.",
        "hi": "केवल निर्णय में मदद के लिए। भाव अनुमान हैं; बेचने से पहले अपने आढ़तिया से पुष्टि करें।",
        "mr": "फक्त निर्णयासाठी मदत. दर अंदाजे आहेत; विक्रीपूर्वी आपल्या अडत्याकडून खात्री करा."}
fill(NOTE, "advisor.NOTE")


class Option(BaseModel):
    market_id: int
    transport_rs_per_qtl: float = Field(0, ge=0, le=5000)


class AdvisorRequest(BaseModel):
    commodity: str = "onion"
    quantity_qtl: float = Field(10, gt=0, le=100000)
    storage_loss_pct_per_week: float | None = Field(None, ge=0, le=50)   # None -> the commodity's default
    options: list[Option] = []          # empty -> the user's subscribed markets, no transport cost
    lang: str | None = None


@router.post("")
def advise(body: AdvisorRequest, request: Request, u: CurrentUser | None = Depends(optional_user), conn=Depends(get_conn)):
    """Works without login (public website): then the markets to compare must be sent in `options`."""
    if u is None:
        rate_limit(f"advisor-ip:{client_ip(request)}", 60, 600)
    d = today_ist()
    lang = body.lang or (u.language if u else "mr")
    with conn.cursor() as cur:
        cur.execute("SELECT id, storage_loss_pct_week, max_hold_days FROM ref.commodities WHERE code=%s AND is_active",
                    (body.commodity,))
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, "Unknown commodity")
        cid, default_loss, max_hold = r[0], float(r[1]), int(r[2])
        loss = default_loss if body.storage_loss_pct_per_week is None else body.storage_loss_pct_per_week
        opts = body.options
        if not opts and u is not None:
            cur.execute("SELECT market_id FROM app.subscriptions WHERE user_id=%s AND commodity_id=%s", (u.id, cid))
            opts = [Option(market_id=m) for (m,) in cur.fetchall()]
        if not opts:
            raise HTTPException(422, "Add markets to compare (or subscribe to some)")
        rows, synthetic = [], False
        for o in opts[:15]:
            cur.execute("SELECT name, names_i18n FROM ref.markets WHERE id=%s AND parent_market_id IS NULL", (o.market_id,))
            m = cur.fetchone()
            if not m:
                continue
            name = (m[1] or {}).get(lang) or m[0]
            cur.execute("""SELECT p.price_date, coalesce(sum(p.modal_price*p.arrival_tonnes)/nullif(sum(p.arrival_tonnes),0),
                                  avg(p.modal_price))::float, bool_or(p.is_synthetic)
                           FROM mkt.v_prices_canonical p
                           -- main yard's last report within 7 days (the forecasts' base rule); a sub-yard-only day
                           -- is not "the market's price"
                           WHERE p.market_id = %s
                             AND p.commodity_id=%s AND p.price_date BETWEEN %s - 7 AND %s
                           GROUP BY 1 ORDER BY 1 DESC LIMIT 1""", (o.market_id, cid, d, d))
            today = cur.fetchone()
            if today:
                synthetic |= bool(today[2])
                net = today[1] - o.transport_rs_per_qtl
                rows.append({"market_id": o.market_id, "market": name, "horizon_days": 0, "price_date": today[0].isoformat(),
                             "p10": net, "p50": net, "p90": net, "confidence": None, "basis": "latest_report"})
            cur.execute("""SELECT horizon_days, p10::float, p50::float, p90::float, confidence, low_confidence, is_synthetic
                           FROM ml.forecasts WHERE market_id=%s AND commodity_id=%s AND target='PRICE' AND level='MARKET'
                             AND issue_date = (SELECT max(issue_date) FROM ml.forecasts WHERE market_id=%s AND commodity_id=%s
                                               AND target='PRICE' AND issue_date BETWEEN %s - 3 AND %s)""",
                        (o.market_id, cid, o.market_id, cid, d, d))
            for h, p10, p50, p90, conf, low, syn in cur.fetchall():
                if h > max_hold:            # e.g. tomato: never suggest holding 2-4 weeks
                    continue
                synthetic |= bool(syn)
                keep = max(0.0, 1 - loss / 100 * h / 7)
                n10, n50, n90 = (p * keep - o.transport_rs_per_qtl for p in (p10, p50, p90))
                rows.append({"market_id": o.market_id, "market": name, "horizon_days": int(h), "p10": n10, "p50": n50,
                             "p90": n90, "confidence": float(conf), "low_confidence": bool(low), "basis": "forecast"})
    if not rows:
        raise HTTPException(404, "No recent prices or forecasts for these markets")
    for r in rows:
        for k in ("p10", "p50", "p90"):
            r[k] = round(r[k])
        r["total_rs_p50"] = round(r["p50"] * body.quantity_qtl)
    ranked = sorted(rows, key=lambda r: -r["p50"])
    now = [r for r in rows if r["horizon_days"] == 0]
    best_now = max(now, key=lambda r: r["p50"]) if now else None
    best = ranked[0]
    gain = (best["p50"] - best_now["p50"]) * body.quantity_qtl if best_now else None
    return {"best": best, "best_today": best_now, "extra_vs_selling_today_rs": round(gain) if gain is not None else None,
            "options": ranked, "assumptions": {"quantity_qtl": body.quantity_qtl,
                                               "storage_loss_pct_per_week": loss,
                                               "max_hold_days": max_hold},
            "is_synthetic": synthetic, "note": NOTE.get(lang, NOTE["en"])}
