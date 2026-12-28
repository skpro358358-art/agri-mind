import { bestPerState, rank, sizeOf } from "../src/lib/bestmarket";
import type { BestMarketSnapshot } from "../src/lib/types";

const f = (p50: number, model = "lightgbm") => ({ p10: p50 * 0.8, p50, p90: p50 * 1.2, model, from_horizons: [7] });
const snap: BestMarketSnapshot = {
  commodity: "onion", as_of: "2026-12-27", forecast_issue: "2026-12-27", days: [7, 14, 28], notes: {}, median_price: 2000, left_out_outliers: [],
  costs: { freight_rs_per_tonne_km: { light_truck: 11.03, average: 3.78, heavy_trailer: 1.51 }, freight_source: "x",
    road_factor: 1.3, storage_loss_pct_week: 1, max_hold_days: 28 },
  markets: [
    { id: 4, name: "Pimpalgaon", names: {}, district: "Nashik", state: "MH", state_name: "Maharashtra", lat: 20.17, lon: 73.99, is_synthetic: false, arrivals_t_per_day: 2000,
      today: { price: 1600, date: "2026-12-26" }, forecast: { "7": f(1600, "persistence"), "14": f(1700) } },
    { id: 7, name: "Pune", names: {}, district: "Pune", state: "MH", state_name: "Maharashtra", lat: 18.52, lon: 73.86, is_synthetic: false, arrivals_t_per_day: 1200,
      today: { price: 2000, date: "2026-12-26" }, forecast: { "7": f(2100) } },
    { id: 9, name: "Far", names: {}, district: "X", state: "KA", state_name: "Karnataka", lat: 12.97, lon: 77.59, is_synthetic: false, arrivals_t_per_day: 0.3,
      today: { price: 2100, date: "2026-12-25" } },
  ],
};

test("today: origin has no transport; far markets pay their transport", () => {
  const r = rank(snap, 4, 0, "average", 1);
  const pb = r.find((x) => x.origin)!;
  expect(pb.transport).toBe(0);
  expect(pb.net).toBe(1600);
  const pune = r.find((x) => x.m.id === 7)!;
  expect(pune.km).toBeGreaterThan(200);                       // ~184 km straight x 1.3
  expect(pune.net).toBe(2000 - pune.transport);
  expect(r[0].net).toBeGreaterThanOrEqual(r[1].net);          // sorted by net
  expect(r.find((x) => x.m.id === 9)!.net).toBeLessThan(2100 - 300); // ~1,000 km away
});

test("future days: storage loss applied, only markets with that day's forecast", () => {
  const r7 = rank(snap, 4, 7, "average", 1);
  expect(r7.map((x) => x.m.id).sort()).toEqual([4, 7]);
  expect(r7.find((x) => x.origin)!.net).toBe(Math.round(1600 * 0.99));
  expect(r7.find((x) => x.origin)!.model).toBe("persistence");
  expect(rank(snap, 4, 14, "average", 1).map((x) => x.m.id)).toEqual([4]);
});

test("bigger vehicle, cheaper transport", () => {
  const small = rank(snap, 4, 0, "light_truck", 1).find((x) => x.m.id === 7)!;
  const big = rank(snap, 4, 0, "heavy_trailer", 1).find((x) => x.m.id === 7)!;
  expect(small.transport).toBeGreaterThan(big.transport);
});

test("big yards only: tiny markets are left out, the chosen market stays", () => {
  const small = { ...snap, markets: snap.markets.map((m) => (m.id === 4 ? { ...m, arrivals_t_per_day: null } : m)) };
  const r = rank(small, 4, 0, "average", 1, 50);               // 50 qtl load -> needs >= 50 t a day
  expect(r.map((x) => x.m.id).sort()).toEqual([4, 7]);
  expect(rank(small, 4, 0, "average", 1, null).length).toBe(3);
});

test("best per state keeps one market per state, best first; size tags", () => {
  const r = bestPerState(rank(snap, 4, 0, "average", 1));
  expect(r.map((x) => x.m.state)).toEqual(["MH", "KA"].sort((a, b) => (a === r[0].m.state ? -1 : 1)));
  expect(r.length).toBe(2);
  expect(sizeOf(snap.markets[1], 50)).toBe("big");
  expect(sizeOf(snap.markets[2], 50)).toBe("small");
  expect(sizeOf({ arrivals_t_per_day: null }, 50)).toBe("unknown");
});

test("onion type filter uses that type's price today and gives no future days", () => {
  const typed = { ...snap, markets: snap.markets.map((m) => (m.id === 7 ? { ...m, today_by_type: { red: { price: 2600, date: "2026-12-26" } } } : m)) };
  const r = rank(typed, 4, 0, "average", 1, null, "red");
  expect(r.map((x) => x.m.id)).toEqual([7]);                    // only markets that reported red onion
  expect(r[0].price).toBe(2600);
  expect(rank(typed, 4, 7, "average", 1, null, "red")).toEqual([]);
});
