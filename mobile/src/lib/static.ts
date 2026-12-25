// The website without a server (GitHub Pages): the data are JSON files written each morning by
// backend/app/static_site.py. These helpers map an API request to its file and redo, in the browser, the two things
// the server computed per request: market search and the sell/hold advisor.
import { HttpError } from "./cache";
import type { AdvisorOption, AdvisorResult, Market } from "./types";

/** "/v1/markets/1/prices?range=1M&commodity=onion" -> "markets/1/prices_commodity-onion_range-1M.json".
 *  Same rule as fname() in backend/app/static_site.py. */
export function staticPath(path: string): string {
  const [p, q = ""] = path.split("?");
  const base = p.replace(/^\/v1\//, "").replace(/^\/+|\/+$/g, "");
  const params = new URLSearchParams(q);
  const keys = [...new Set([...params.keys()])].sort();
  return base + (keys.length ? "_" + keys.map((k) => `${k}-${params.get(k)}`).join("_") : "") + ".json";
}

/** The server's search: name or Marathi name contains the text (any case); first `limit` in the server's order. */
export function filterMarkets(all: Market[], q: string, limit: number): Market[] {
  const s = q.trim().toLowerCase();
  const hit = s ? all.filter((m) => m.name.toLowerCase().includes(s) || (m.names?.mr ?? "").toLowerCase().includes(s)) : all;
  return hit.slice(0, limit);
}

export interface AdvisorBase {
  market_id: number;
  rows: { horizon_days: number; price_date?: string | null; p10: number; p50: number; p90: number; confidence: number | null }[];
  is_synthetic: boolean;
}

/** backend/app/api/advisor.py, from each market's base (its prices with no transport, no storage loss, 1 qtl). */
export function combineAdvisor(
  bases: (AdvisorBase | null)[], marketName: (id: number) => string, transport: Record<number, number>,
  lossPctWeek: number, quantity: number, note: string,
): AdvisorResult {
  const rows: AdvisorOption[] = [];
  let synthetic = false;
  for (const b of bases) {
    if (!b) continue;
    const t = transport[b.market_id] ?? 0;
    synthetic ||= b.is_synthetic;
    for (const r of b.rows) {
      const keep = r.horizon_days === 0 ? 1 : Math.max(0, 1 - (lossPctWeek / 100) * (r.horizon_days / 7));
      const net = (p: number) => Math.round(p * keep - t);
      const o: AdvisorOption = { market_id: b.market_id, market: marketName(b.market_id), horizon_days: r.horizon_days,
        p10: net(r.p10), p50: net(r.p50), p90: net(r.p90), confidence: r.confidence, total_rs_p50: 0 };
      if (r.price_date) o.price_date = r.price_date;
      o.total_rs_p50 = Math.round(o.p50 * quantity);
      rows.push(o);
    }
  }
  if (!rows.length) throw new HttpError(404, { detail: "No recent prices or forecasts for these markets" });
  const ranked = [...rows].sort((a, b) => b.p50 - a.p50);
  const now = rows.filter((r) => r.horizon_days === 0);
  const bestToday = now.reduce<AdvisorOption | null>((m, r) => (m === null || r.p50 > m.p50 ? r : m), null);
  return {
    best: ranked[0], best_today: bestToday,
    extra_vs_selling_today_rs: bestToday ? Math.round((ranked[0].p50 - bestToday.p50) * quantity) : null,
    options: ranked, is_synthetic: synthetic, note,
  };
}
