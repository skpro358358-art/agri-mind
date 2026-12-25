import fx from "./fixtures/advisor_static.json";
import { combineAdvisor, filterMarkets, staticPath } from "../src/lib/static";
import type { Market } from "../src/lib/types";

test("request -> file name, same rule as backend/app/static_site.py", () => {
  expect(staticPath("/v1/markets/1/prices?range=1M&commodity=onion")).toBe("markets/1/prices_commodity-onion_range-1M.json");
  expect(staticPath("/v1/markets/7/forecast?lang=mr&commodity=onion")).toBe("markets/7/forecast_commodity-onion_lang-mr.json");
  expect(staticPath("/v1/markets?state=MH")).toBe("markets_state-MH.json");
  expect(staticPath("/v1/commodities")).toBe("commodities.json");
  expect(staticPath("/v1/exports/onion/countries/BGD")).toBe("exports/onion/countries/BGD.json");
});

test("market search like the server's (English or Marathi name, any case)", () => {
  const all = [{ id: 1, name: "Lasalgaon", names: { mr: "लासलगाव" } }, { id: 7, name: "Pune", names: { mr: "पुणे" } }] as unknown as Market[];
  expect(filterMarkets(all, "lasal", 10).map((m) => m.id)).toEqual([1]);
  expect(filterMarkets(all, "पुणे", 10).map((m) => m.id)).toEqual([7]);
  expect(filterMarkets(all, "", 1).map((m) => m.id)).toEqual([1]);
});

test("sell/hold advisor in the browser matches the server's answer (real data)", () => {
  const tr = Object.fromEntries(Object.entries(fx.transport).map(([k, v]) => [Number(k), v]));
  const r = combineAdvisor(fx.bases, (id) => (fx.names as Record<string, string>)[String(id)], tr,
    fx.body.storage_loss_pct_per_week, fx.body.quantity_qtl, fx.note);
  const s = fx.server;
  expect(r.best.market_id).toBe(s.best.market_id);
  expect(r.best.horizon_days).toBe(s.best.horizon_days);
  expect(r.best.market).toBe(s.best.market);
  expect(r.options.length).toBe(s.options.length);
  for (const o of s.options) {   // prices were rounded once more in the files: within ₹1/qtl
    const m = r.options.find((x) => x.market_id === o.market_id && x.horizon_days === o.horizon_days)!;
    for (const k of ["p10", "p50", "p90"] as const) expect(Math.abs(m[k] - o[k])).toBeLessThanOrEqual(1);
    expect(Math.abs(m.total_rs_p50 - o.total_rs_p50)).toBeLessThanOrEqual(fx.body.quantity_qtl);
  }
  expect(r.best_today?.market_id).toBe(s.best_today.market_id);
  expect(Math.abs((r.extra_vs_selling_today_rs ?? 0) - s.extra_vs_selling_today_rs)).toBeLessThanOrEqual(2 * fx.body.quantity_qtl);
  expect(r.note).toBe(s.note);
  expect(r.is_synthetic).toBe(s.is_synthetic);
});
