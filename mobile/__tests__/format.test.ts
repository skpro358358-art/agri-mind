/// <reference types="jest" />
import { changePct, dayMonth, indianGroup, pct, rupees } from "../src/lib/format";
import { bandsInUnit, inUnit, monthYear, pointsInUnit, uniqueMarkets, unitRupees, usd } from "../src/lib/format";

test("Indian digit grouping", () => {
  expect(indianGroup(1928)).toBe("1,928");
  expect(indianGroup(24712)).toBe("24,712");
  expect(indianGroup(123456)).toBe("1,23,456");
  expect(indianGroup(12345678)).toBe("1,23,45,678");
  expect(indianGroup(999)).toBe("999");
  expect(indianGroup(-1500)).toBe("-1,500");
  expect(rupees(1927.7)).toBe("₹1,928");
  expect(rupees(null)).toBe("–");
});
test("dates in each language without timezone shift", () => {
  expect(dayMonth("2026-12-19", "en")).toBe("19 Dec");
  expect(dayMonth("2026-12-19", "mr")).toBe("19 डिसेंबर");
  expect(dayMonth("2026-01-01T00:00:00Z", "hi")).toBe("1 जनवरी");
});
test("change and percent", () => {
  expect(changePct(1928, 2016)).toBeCloseTo(-4.37, 2);
  expect(changePct(1, null)).toBeNull();
  expect(pct(4.36)).toBe("+4.4%");
  expect(pct(-4.37)).toBe("-4.4%");
});

describe("export formatting", () => {
  it("formats months, dollars and de-duplicates markets", () => {
    expect(monthYear("2025-06-01", "en")).toBe("Jun 2025");
    expect(monthYear("2025-06-01", "ta")).toBe("ஜூன் 2025");
    expect(usd(6762772)).toBe("$6.76 M");
    expect(usd(810396)).toBe("$810 K");
    expect(uniqueMarkets([{ market_id: 1 }, { market_id: 1 }, { market_id: 5 }])).toEqual([{ market_id: 1 }, { market_id: 5 }]);
  });
});

import { toggleSubscription } from "../src/lib/format";

test("toggleSubscription adds or removes one market for one crop and keeps the rest", () => {
  const subs = [{ market_id: 1, commodity: "onion", market: "Lasalgaon" }, { market_id: 1, commodity: "tomato", market: "Lasalgaon" }];
  expect(toggleSubscription(subs, 4, "onion")).toEqual([
    { market_id: 1, commodity: "onion" }, { market_id: 1, commodity: "tomato" }, { market_id: 4, commodity: "onion" }]);
  expect(toggleSubscription(subs, 1, "onion")).toEqual([{ market_id: 1, commodity: "tomato" }]);   // tomato kept
  const many = Array.from({ length: 20 }, (_, i) => ({ market_id: i + 10, commodity: "onion" }));
  expect(toggleSubscription(many, 99, "onion")).toHaveLength(20);
});

test("prices in quintal, tonne and kg (1 t = 10 qtl = 1,000 kg)", () => {
  expect(unitRupees(1650, "qtl")).toBe("₹1,650");
  expect(unitRupees(1650, "t")).toBe("₹16,500");
  expect(unitRupees(1650, "kg")).toBe("₹16.5");
  expect(unitRupees(1600, "kg")).toBe("₹16");
  expect(unitRupees(1625, "kg")).toBe("₹16.25");
  expect(unitRupees(null, "t")).toBe("–");
  expect(inUnit(2000, "t")).toBe(20000);
  expect(pointsInUnit([{ modal: 1000, min: 800, max: null }], "kg")).toEqual([{ modal: 10, min: 8, max: null }]);
  expect(bandsInUnit([{ p10: 1, p50: 2, p90: 3 }], "t")).toEqual([{ p10: 10, p50: 20, p90: 30 }]);
});

import { ndviStep, project, sameDistrict } from "../src/lib/geo";

test("map helpers: projection, greenness colour steps, district names", () => {
  const map = { state: "MH", width: 1000, height: 800, projection: { minx: 72.6, maxy: 22.0, k: 0.94, scale: 120 }, districts: [], source: "" };
  expect(project(map, 72.6, 22.0)).toEqual([0, 0]);
  const [x, y] = project(map, 73.6, 21.0);
  expect(x).toBeCloseTo(112.8, 5);
  expect(y).toBeCloseTo(120, 5);
  expect(ndviStep(-36.7)?.key).toBe("satMuchBelow");
  expect(ndviStep(-2.3)?.key).toBe("satNearNormal");
  expect(ndviStep(12)?.key).toBe("satAbove");
  expect(ndviStep(null)).toBeNull();
  expect(sameDistrict("Chhatrapati Sambhajinagar", "Chattrapati Sambhajinagar")).toBe(true);
  expect(sameDistrict("Nashik", "Pune")).toBe(false);
});
