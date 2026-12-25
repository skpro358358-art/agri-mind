/// <reference types="jest" />
import { changePct, dayMonth, indianGroup, pct, rupees } from "../src/lib/format";
import { monthYear, uniqueMarkets, usd } from "../src/lib/format";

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
