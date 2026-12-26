"""Dubai (UAE) onion market outlook, from India's monthly exports to the UAE (UN Comtrade) and Lasalgaon prices.

Trade data arrive months late, so the price for each month after the last published one is estimated from how far
Lasalgaon has moved since then:
    price(T) = price(last published) x (Lasalgaon(T) / Lasalgaon(last published)) ^ elasticity
The elasticity is fitted on the last 24 months of published pairs with the same gap (typically ~0.45: the export price
moves about half as much as the mandi price). Lasalgaon(T) is the actual monthly average for past and current months
and the 30-day forecast for next month. Ranges come from this method's own past errors at the same gap (walk-forward),
so an 80% range held about 80% of the time. Tested walk-forward: 11.6% typical error 1 month after the last published
month vs 13.4% for repeating the last price, 27.5% vs 36.5% at 4 months.

Quantities are India's export to the UAE (tonnes), price is the export (FOB) value per tonne: what UAE buyers pay at the
Indian port, before freight and duty, not the Dubai wholesale price. AED at the fixed peg 3.6725 per USD.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import psycopg

from app.core.timeutil import today_ist
from app.exports.summary import _add_months, forecast_monthly

AED_PER_USD = 3.6725
WINDOW = 24
METHOD = "india_export_price_x_lasalgaon_elasticity"
MARKET = "Lasalgaon"


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def elasticity(ly: np.ndarray, lx: np.ndarray, end: int, lag: int, window: int = WINDOW) -> float | None:
    """Fit on pairs (j-lag, j) with j <= end (all published at index `end`), last `window` of them."""
    idx = np.arange(max(lag, end - window + 1), end + 1)
    if len(idx) < 8:
        return None
    dy, dx = ly[idx] - ly[idx - lag], lx[idx] - lx[idx - lag]
    den = float(np.sum(dx * dx))
    return float(np.clip(np.sum(dx * dy) / den, 0.0, 1.2)) if den > 0 else 0.0


def walk_forward(ly: np.ndarray, lx: np.ndarray, lag: int) -> dict:
    """Past errors of the method at this gap: log errors (for ranges) and typical % error vs repeating the last price."""
    errs, naive = [], []
    for i in range(WINDOW + lag, len(ly)):
        b = elasticity(ly, lx, i - lag, lag)
        if b is None:
            continue
        pred = ly[i - lag] + b * (lx[i] - lx[i - lag])
        errs.append(ly[i] - pred)
        naive.append(ly[i] - ly[i - lag])
    if len(errs) < 12:
        return {"n": len(errs)}
    e, n = np.array(errs), np.array(naive)
    return {"n": len(errs), "lo": float(np.percentile(e, 10)), "hi": float(np.percentile(e, 90)),
            "mape_pct": round(100 * float(np.mean(np.abs(np.exp(-e) - 1))), 1),
            "naive_mape_pct": round(100 * float(np.mean(np.abs(np.exp(-n) - 1))), 1)}


def _load(cur, code: str):
    cur.execute("""SELECT period_month, qty_kg / 1000.0, value_usd FROM ext.trade_flows
                   WHERE reporter_iso3='IND' AND partner_iso3='ARE' AND flow='EXPORT' AND hs_code='070310'
                     AND qty_kg > 0 AND value_usd > 0 ORDER BY 1""")
    trade = [(m, float(q), float(v)) for m, q, v in cur.fetchall()]
    cur.execute("""SELECT date_trunc('month', p.price_date)::date, avg(p.modal_price), max(p.price_date)
                   FROM mkt.v_prices_canonical p JOIN ref.markets k ON k.id = p.market_id
                   JOIN ref.commodities c ON c.id = p.commodity_id
                   WHERE c.code=%s AND k.name=%s AND k.parent_market_id IS NULL AND p.modal_price > 0
                   GROUP BY 1 ORDER BY 1""", (code, MARKET))
    las = {m: (float(v), d) for m, v, d in cur.fetchall()}
    cur.execute("""SELECT f.target_date, f.p50 FROM ml.forecasts f JOIN ref.markets k ON k.id=f.market_id
                   JOIN ref.commodities c ON c.id=f.commodity_id
                   WHERE c.code=%s AND k.name=%s AND f.horizon_days IN (28, 30)
                   ORDER BY f.issue_date DESC, f.horizon_days DESC LIMIT 1""", (code, MARKET))
    fc = cur.fetchone()
    return trade, las, (fc[0], float(fc[1])) if fc else None


def outlook(conn: psycopg.Connection, code: str = "onion", today: date | None = None) -> dict:
    today = today or today_ist()
    if code != "onion":
        raise LookupError(code)
    with conn.cursor() as cur:
        trade, las, fc = _load(cur, code)
    # aligned monthly history where both are known
    hist = [(m, q, v / q, las[m][0]) for m, q, v in trade if m in las]
    if len(hist) < WINDOW + 4:
        raise LookupError("not enough history")
    ly = np.log([h[2] for h in hist])
    lx = np.log([h[3] for h in hist])
    last_m = hist[-1][0]
    cur_month = today.replace(day=1)
    targets = []
    m = _add_months(last_m, 1)
    while m <= _add_months(cur_month, 1):
        targets.append(m)
        m = _add_months(m, 1)
    est = []
    for t in targets:
        lag = _months_between(last_m, t)
        if t in las and t <= cur_month:
            las_t, kind = las[t][0], ("estimate" if t < cur_month else "estimate_month_to_date")
        elif fc is not None and t > cur_month:
            las_t, kind = fc[1], "forecast"
        else:
            continue
        b = elasticity(ly, lx, len(ly) - 1, lag)
        wf = walk_forward(ly, lx, lag)
        if b is None or "lo" not in wf:
            continue
        pred = float(ly[-1] + b * (np.log(las_t) - lx[-1]))
        p10, p50, p90 = (float(np.exp(pred + x)) for x in (wf["lo"], 0.0, wf["hi"]))
        est.append({"month": t.isoformat(), "kind": kind, "months_after_published": lag,
                    "lasalgaon_rs_qtl": round(las_t), "elasticity": round(b, 2),
                    "usd_t": {"p10": round(p10), "p50": round(p50), "p90": round(p90)},
                    "aed_kg": {k: round(v * AED_PER_USD / 1000, 2) for k, v in (("p10", p10), ("p50", p50), ("p90", p90))},
                    "typical_error_pct": wf["mape_pct"], "naive_error_pct": wf["naive_mape_pct"]})
    published = [{"month": m.isoformat(), "qty_t": round(q), "usd_t": round(p), "aed_kg": round(p * AED_PER_USD / 1000, 2),
                  "lasalgaon_rs_qtl": round(x)} for m, q, p, x in hist[-24:]]
    volume = forecast_monthly({m: q for m, q, _ in trade})
    return {"commodity": code, "market": "Dubai / UAE", "basis": "india_export_fob", "aed_per_usd": AED_PER_USD,
            "last_published_month": last_m.isoformat(), "published": published, "estimates": est,
            "volume_forecast": volume, "lasalgaon_forecast": {"target_date": fc[0].isoformat(), "p50": round(fc[1])} if fc else None,
            "method": METHOD}
