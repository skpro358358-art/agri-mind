// Numbers for the dashboard, from the published best-market snapshot of each crop (pure functions, tested).
import type { BestMarketRow, BestMarketSnapshot, OnionType } from "./types";

export function median(xs: number[]): number | null {
  const v = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

const TYPE_ORDER: OnionType[] = ["red", "white", "small", "organic", "unstated"];

export interface Summary {
  asOf: string;
  median: number | null;
  markets: number;
  high: BestMarketRow | null;
  low: BestMarketRow | null;
  /** Busiest market (most tonnes a day), used for the trend chart. */
  busiest: BestMarketRow | null;
  states: { state: string; name: string; median: number; markets: number }[];
  types: { type: OnionType; median: number; markets: number }[];
  /** Median % change from today's price to the forecast for that day, over markets with a forecast. */
  change: { day: number; pct: number; markets: number; up: number; down: number }[];
}

export function summarize(snap: BestMarketSnapshot): Summary {
  const ms = snap.markets;
  const price = (m: BestMarketRow) => m.today.price;
  const sorted = [...ms].sort((a, b) => price(b) - price(a) || a.name.localeCompare(b.name));
  const byState = new Map<string, BestMarketRow[]>();
  for (const m of ms) byState.set(m.state, [...(byState.get(m.state) ?? []), m]);
  const states = [...byState.entries()]
    .map(([state, rows]) => ({ state, name: rows[0].state_name, median: median(rows.map(price))!, markets: rows.length }))
    .sort((a, b) => b.median - a.median || a.name.localeCompare(b.name));
  const types = TYPE_ORDER.map((type) => {
    const ps = ms.map((m) => m.today_by_type?.[type]?.price).filter((x): x is number => x != null);
    return { type, median: median(ps) ?? 0, markets: ps.length };
  }).filter((x) => x.markets > 0);
  const change = snap.days.map((day) => {
    const ch = ms.flatMap((m) => {
      const f = m.forecast?.[String(day)];
      return f ? [(f.p50 / price(m) - 1) * 100] : [];
    });
    return { day, pct: median(ch) ?? 0, markets: ch.length, up: ch.filter((x) => x > 0.5).length, down: ch.filter((x) => x < -0.5).length };
  }).filter((x) => x.markets > 0);
  const withArr = ms.filter((m) => m.arrivals_t_per_day != null);
  const busiest = withArr.length ? withArr.reduce((a, b) => ((b.arrivals_t_per_day ?? 0) > (a.arrivals_t_per_day ?? 0) ? b : a)) : null;
  const latest = ms.reduce((a, m) => (m.today.date > a ? m.today.date : a), "");
  return { asOf: latest || snap.as_of, median: median(ms.map(price)), markets: ms.length, high: sorted[0] ?? null,
           low: sorted[sorted.length - 1] ?? null, busiest, states, types, change };
}
