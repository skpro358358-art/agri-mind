// Ranking for "best market to sell in": net Rs per quintal at each market from a chosen starting market, for one day.
import { kmBetween } from "./transport";
import type { BestMarketRow, BestMarketSnapshot } from "./types";

export const VEHICLES = ["light_truck", "average", "heavy_trailer"] as const;
export type Vehicle = (typeof VEHICLES)[number];

export type Ranked = {
  m: BestMarketRow; km: number; transport: number; price: number; net: number; netLo: number | null; netHi: number | null;
  model: string | null; origin: boolean;
};

/** Net Rs per quintal at each market for one day (0 = today), from `originId`: price x (1 - storage loss for the
 * days held) - transport (road km x freight rate / 10). Markets without that day's forecast are left out. */
/** A yard is "big enough" when its average daily arrivals are at least this many times the farmer's load,
 *  so one load does not swamp the day's trade and the reported price is a real wholesale price. */
export const BIG_YARD_FACTOR = 10;

export function bigEnough(m: { arrivals_t_per_day: number | null }, loadQuintals: number): boolean {
  return m.arrivals_t_per_day != null && m.arrivals_t_per_day >= (BIG_YARD_FACTOR * loadQuintals) / 10;
}

export type Size = "big" | "small" | "unknown";

/** big: takes 10x the load a day; small: reports arrivals below that; unknown: reports no arrival quantities. */
export function sizeOf(m: { arrivals_t_per_day: number | null }, loadQuintals: number): Size {
  if (m.arrivals_t_per_day == null) return "unknown";
  return bigEnough(m, loadQuintals) ? "big" : "small";
}

/** The best market of each state, from rows already sorted best first. */
export function bestPerState(rows: Ranked[]): Ranked[] {
  const seen = new Set<string>();
  return rows.filter((r) => (seen.has(r.m.state) ? false : (seen.add(r.m.state), true)));
}

/** "all" = every type except small onion (the snapshot's today price); otherwise one onion type, today only. */
export type TypeFilter = "all" | "red" | "white";

export function rank(snap: BestMarketSnapshot, originId: number, day: number, vehicle: Vehicle, lossPctWeek: number,
  minLoadQuintals: number | null = null, type: TypeFilter = "all"): Ranked[] {
  if (type !== "all" && day > 0) return [];            // forecasts are for all types together
  const origin = snap.markets.find((m) => m.id === originId);
  if (!origin) return [];
  const rate = snap.costs.freight_rs_per_tonne_km[vehicle];
  const keep = day === 0 ? 1 : Math.max(0, 1 - (lossPctWeek / 100) * (day / 7));
  const out: Ranked[] = [];
  for (const m of snap.markets) {
    const f = day === 0 ? null : m.forecast?.[String(day)];
    if (day > 0 && !f) continue;
    const today = type === "all" ? m.today : m.today_by_type?.[type];
    if (!today) continue;
    if (minLoadQuintals != null && m.id !== originId && !bigEnough(m, minLoadQuintals)) continue;
    const km = m.id === originId ? 0 : (kmBetween(origin, m) ?? NaN) * snap.costs.road_factor;
    if (!Number.isFinite(km)) continue;
    const transport = Math.round((km * rate) / 10);              // Rs per quintal (1 tonne = 10 quintals)
    const price = day === 0 ? today.price : f!.p50;
    out.push({
      m, km: Math.round(km), transport, price, net: Math.round(price * keep - transport),
      netLo: f ? Math.round(f.p10 * keep - transport) : null, netHi: f ? Math.round(f.p90 * keep - transport) : null,
      model: f ? f.model : null, origin: m.id === originId,
    });
  }
  return out.sort((a, b) => b.net - a.net);
}
