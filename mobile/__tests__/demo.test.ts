/// <reference types="jest" />
import { demoAdvisor, demoExportCountry, demoExports, demoForecast, demoPrices } from "../src/lib/demo";

test("demo prices are the real MSAMB snapshot and not flagged synthetic", () => {
  const p = demoPrices(1);
  expect(p.is_synthetic).toBe(false);
  expect(p.points.at(-1)).toMatchObject({ date: "2026-12-19", modal: 1950, arrival_qtl: 24712 });   // main yard; arrivals all yards
  const pune18 = demoPrices(4).points.find((x) => x.date === "2026-12-18");
  expect(pune18).toMatchObject({ main_yard_reported: false, modal: null, arrival_qtl: 642 });   // sub-yards only: no price
});
test("demo forecasts are flagged synthetic", () => {
  expect(demoForecast(1)?.is_synthetic).toBe(true);
  expect(demoForecast(3)).toBeNull();
});
test("demo advisor applies storage loss and transport like the server", () => {
  const r = demoAdvisor(10, 1, { 1: 50, 5: 150 });
  const las28 = r.options.find((o) => o.market_id === 1 && o.horizon_days === 28)!;
  expect(las28.p50).toBe(Math.round(2080 * 0.96 - 50));
  // Pune's main yard last reported on 17 Dec (₹2,250); it still counts as the latest report, with its date
  expect(r.best_today).toMatchObject({ market_id: 4, p50: 2250, price_date: "2026-12-17" });
});

describe("demo crops and exports", () => {
  it("other crops show real single-day reports and no invented forecast", () => {
    expect(demoPrices(4, "tomato").points).toEqual([
      { date: "2026-12-20", modal: 1400, min: null, max: null, arrival_qtl: 3151, main_yard_reported: true, days: 1 }]);
    expect(demoPrices(1, "tomato").points).toEqual([]);
    expect(demoForecast(1, "tomato")).toBeNull();
    const a = demoAdvisor(10, 15, { 4: 0 }, "en", "tomato");
    expect(a.options.every((o) => o.horizon_days === 0)).toBe(true);
  });
  it("onion exports are the real June 2025 Comtrade table", () => {
    const e = demoExports("onion");
    expect(e.destinations.map((d) => d.iso3).slice(0, 3)).toEqual(["LKA", "MYS", "ARE"]);
    expect(e.destinations[0].unit_value_usd_t).toBe(312);
    expect(e.india_policy[0]).toMatchObject({ type: "EXPORT_DUTY", value: 0 });
    expect(demoExports("garlic").destinations).toEqual([]);
    expect(demoExportCountry("onion", "NPL").forecast).toEqual([]);   // one month of data: no outlook
  });
});
