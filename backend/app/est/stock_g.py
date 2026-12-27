"""Government buffer stock account (account G, proposal rev. 2 section 2), monthly, from reported figures only.

For each PSF season (1 April to 31 March):
  procured_cum(t) = newest actual procurement figure dated on or before t. Agency figures on the same date add up;
                    a combined NAFED+NCCF figure on a date is used instead of the agency figures (never added to them).
  released_cum(t) = newest completed RELEASED figure (cumulative quantity sold or dispatched) on or before t.
  lost_cum(t)     = newest reported LOSS on or before t.
  closing(t)      = max(0, procured_cum - released_cum - lost_cum)   -> "reported balance", never "actual".

Monthly flows are the change in those cumulative figures in the month the figure was REPORTED. Releases and losses
are usually reported late or not at all, so once procurement has ended the true stock is at most the reported
balance. Rail-rake tonnes (ext.logistics_flows) are part of releases, not extra to them, so they are never subtracted
again here.

Each month carries flags: release_started (a release start was reported), release_reported (a released quantity has
been reported since the start). When the release has started but no quantity is reported, the balance is an upper
bound and the app says so.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

METHOD = "g-v1"


@dataclass
class Points:
    """Dated cumulative figures for one season: sorted (as_of, value, keys)."""
    rows: list

    def at(self, d: date) -> tuple[float, date | None, list]:
        best = (0.0, None, [])
        for as_of, v, keys in self.rows:
            if as_of <= d:
                best = (v, as_of, keys)
        return best


def season_of(d: date) -> str:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def _proc_points(proc: pd.DataFrame, season: str) -> Points:
    p = proc[(proc["season"] == season) & (proc["event"] == "PROCUREMENT") & (proc["status"] == "actual")
             & proc["quantity_t"].notna()]
    rows = []
    for as_of, g in p.groupby("as_of"):
        combined = g[g["agency"].str.contains(r"\+", regex=True)]
        use = combined if len(combined) else g
        v = float(use["quantity_t"].max() if len(combined) else use["quantity_t"].sum())
        rows.append((pd.Timestamp(as_of).date(), v, list(use["key"])))
    return Points(sorted(rows))


def _latest_points(df: pd.DataFrame, season: str, event: str, statuses: tuple) -> Points:
    x = df[(df["season"] == season) & (df["event"] == event) & df["status"].isin(statuses) & df["quantity_t"].notna()]
    return Points(sorted((pd.Timestamp(r.as_of).date(), float(r.quantity_t), [r.key]) for r in x.itertuples()))


def _month_ends(season: str, last: date | None) -> list[date]:
    y = int(season[:4])
    months = pd.date_range(f"{y}-04-01", f"{y + 1}-03-01", freq="MS")
    if last is not None and last > date(y + 1, 3, 31):           # releases reported after the season's March
        months = pd.date_range(f"{y}-04-01", pd.Timestamp(last).to_period("M").to_timestamp(), freq="MS")[:24]
    return [(m + pd.offsets.MonthEnd(0)).date() for m in months]


def account(proc: pd.DataFrame, stock: pd.DataFrame, today: date | None = None) -> list[dict]:
    """proc / stock: rows of ext.gov_procurement / ext.gov_stock_movements with columns season, agency, event, status,
    quantity_t, as_of, key (seed key or source url). Returns monthly G account rows (dicts) for every season with a
    reported procurement, up to the month containing `today` (no future months)."""
    from app.core.timeutil import today_ist
    today = today or today_ist()
    proc, stock = proc.copy(), stock.copy()
    for d in (proc, stock):
        d["as_of"] = pd.to_datetime(d["as_of"]).dt.date
    out = []
    seasons = sorted(set(proc.loc[(proc["event"] == "PROCUREMENT") & (proc["status"] == "actual"), "season"]))
    for s in seasons:
        P = _proc_points(proc, s)
        if not P.rows:
            continue
        R = _latest_points(stock, s, "RELEASED", ("completed", "actual"))
        L = _latest_points(proc, s, "LOSS", ("actual",))
        starts = sorted(r.as_of for r in stock[(stock["season"] == s) & (stock["event"] == "RELEASE_START")].itertuples())
        last = max([p[0] for p in P.rows + R.rows + L.rows])
        first_month = P.rows[0][0].replace(day=1)
        prev = {"p": 0.0, "r": 0.0, "lo": 0.0, "close": 0.0}
        for me in _month_ends(s, last):
            if me < first_month:
                continue
            if me.replace(day=1) > today:
                break
            p, pd_, pk = P.at(me)
            r, rd, rk = R.at(me)
            lo, ld, lk = L.at(me)
            close = max(0.0, p - r - lo)
            started = any(x <= me for x in starts)
            rep = [d for d in (pd_, rd, ld) if d]
            out.append({
                "account": "G", "geo": "IN", "season": s, "month": me.replace(day=1),
                "opening_t": round(prev["close"], 1), "procured_t": round(p - prev["p"], 1),
                "released_t": round(r - prev["r"], 1), "lost_t": round(lo - prev["lo"], 1), "closing_t": round(close, 1),
                "closing_lo_t": None, "closing_hi_t": None,
                "procured_cum_t": round(p, 1), "released_cum_t": round(r, 1), "lost_cum_t": round(lo, 1),
                "last_report": max(rep) if rep else None, "status": "reported_balance", "method_version": METHOD,
                "inputs": {"procurement": pk, "released": rk, "loss": lk, "release_started": started,
                           "release_reported": bool(rd and (not starts or rd >= min(starts)))}})
            prev = {"p": p, "r": r, "lo": lo, "close": close}
    return out


def balance_on(proc: pd.DataFrame, stock: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Series:
    """Reported balance (tonnes) of the season containing each day, using only figures dated on or before it."""
    proc, stock = proc.copy(), stock.copy()
    for d in (proc, stock):
        d["as_of"] = pd.to_datetime(d["as_of"]).dt.date
    cache: dict[str, tuple] = {}
    vals = []
    for t in days:
        d = t.date()
        s = season_of(d)
        if s not in cache:
            cache[s] = (_proc_points(proc, s), _latest_points(stock, s, "RELEASED", ("completed", "actual")),
                        _latest_points(proc, s, "LOSS", ("actual",)))
        P, R, L = cache[s]
        vals.append(max(0.0, P.at(d)[0] - R.at(d)[0] - L.at(d)[0]))
    return pd.Series(vals, index=days, dtype=float)


def save(conn, rows: list[dict]) -> int:
    from psycopg.types.json import Jsonb
    cols = ["account", "geo", "season", "month", "opening_t", "procured_t", "released_t", "lost_t", "closing_t",
            "closing_lo_t", "closing_hi_t", "procured_cum_t", "released_cum_t", "lost_cum_t", "last_report", "status",
            "method_version", "inputs"]
    with conn.cursor() as cur:
        # derived rows of this method are recomputed in full from the source tables, which are never changed here
        cur.execute("DELETE FROM est.stock_accounts WHERE account='G' AND method_version=%s", (METHOD,))
        cur.executemany(f"INSERT INTO est.stock_accounts ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                        [tuple(Jsonb(r[c]) if c == "inputs" else r[c] for c in cols) for r in rows])
    conn.commit()
    return len(rows)


def load_sources(conn) -> tuple[pd.DataFrame, pd.DataFrame]:
    q = "SELECT season, agency, event, status, quantity_t::float, as_of, COALESCE(seed_key, source_url) AS key FROM "
    with conn.cursor() as cur:
        cur.execute(q + "ext.gov_procurement")
        proc = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
        cur.execute(q + "ext.gov_stock_movements")
        stock = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
    return proc, stock


def run(conn) -> int:
    proc, stock = load_sources(conn)
    return save(conn, account(proc, stock)) if len(proc) else 0
