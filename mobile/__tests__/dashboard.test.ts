/// <reference types="jest" />
import { median, summarize } from "../src/lib/dashboard";
import type { BestMarketSnapshot } from "../src/lib/types";

const m = (id: number, state: string, price: number, extra: object = {}) => ({
  id, name: `M${id}`, names: {}, district: "D", state, state_name: state === "MH" ? "Maharashtra" : "Kerala", lat: 20, lon: 74,
  today: { price, date: "2026-12-26" }, arrivals_t_per_day: null, is_synthetic: false, ...extra });

const snap = {
  commodity: "onion", as_of: "2026-12-27", forecast_issue: "2026-12-27", days: [7, 14, 28], median_price: 2000, left_out_outliers: [],
  costs: { freight_rs_per_tonne_km: { light_truck: 11, average: 3.8, heavy_trailer: 1.5 }, freight_source: "", road_factor: 1.3,
           storage_loss_pct_week: 1, max_hold_days: 28 }, notes: {},
  markets: [
    m(1, "MH", 1600, { arrivals_t_per_day: 2000, today_by_type: { red: { price: 1650, date: "2026-12-25" } },
                       forecast: { "7": { p10: 1, p50: 1760, p90: 2, model: "x" } } }),
    m(2, "MH", 2000, { arrivals_t_per_day: 50, today_by_type: { unstated: { price: 2000, date: "2026-12-26" } },
                       forecast: { "7": { p10: 1, p50: 1900, p90: 2, model: "x" } } }),
    m(3, "KL", 6000, { today: { price: 6000, date: "2026-12-27" }, today_by_type: { unstated: { price: 6000, date: "2026-12-26" }, white: { price: 3000, date: "2026-12-26" } } }),
  ],
} as unknown as BestMarketSnapshot;

test("median", () => {
  expect(median([3, 1, 2])).toBe(2);
  expect(median([4, 1, 2, 3])).toBe(2.5);
  expect(median([])).toBeNull();
});

test("dashboard summary from the best-market snapshot", () => {
  const s = summarize(snap);
  expect(s.median).toBe(2000);
  expect(s.markets).toBe(3);
  expect(s.high?.id).toBe(3);
  expect(s.low?.id).toBe(1);
  expect(s.busiest?.id).toBe(1);
  expect(s.states).toEqual([{ state: "KL", name: "Kerala", median: 6000, markets: 1 }, { state: "MH", name: "Maharashtra", median: 1800, markets: 2 }]);
  expect(s.types.map((x) => [x.type, x.median, x.markets])).toEqual([["red", 1650, 1], ["white", 3000, 1], ["unstated", 4000, 2]]);
  expect(s.change).toEqual([{ day: 7, pct: expect.closeTo(2.5, 5), markets: 2, up: 1, down: 1 }]);   // +10% and -5% -> median +2.5%
});
