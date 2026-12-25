/// <reference types="jest" />
import { bandPath, linePath, niceTicks, scales, toMs, type Frame } from "../src/lib/chart";

const F: Frame = { width: 300, height: 200, pad: { left: 50, right: 10, top: 10, bottom: 20 } };

test("toMs parses calendar dates as UTC", () => {
  expect(toMs("2026-12-19")).toBe(Date.UTC(2026, 11, 19));
});
test("scales map data into the frame", () => {
  const s = scales([1600, 2000], toMs("2026-12-14"), toMs("2026-12-19"), F);
  expect(s.x(toMs("2026-12-14"))).toBe(50);
  expect(s.x(toMs("2026-12-19"))).toBe(290);
  expect(s.y(s.yMax)).toBeCloseTo(10);
  expect(s.y(s.yMin)).toBeCloseTo(180);
  expect(s.ticks.length).toBeGreaterThan(1);
});
test("missing days break the line instead of being invented", () => {
  const s = scales([1, 3], 0, 2, F);
  const d = linePath([{ t: 0, y: 1 }, { t: 1, y: null }, { t: 2, y: 3 }], s);
  expect(d.match(/M/g)?.length).toBe(2);
  expect(d).not.toContain("L");
});
test("band path closes and needs matching series", () => {
  const s = scales([1, 5], 0, 2, F);
  const lo = [{ t: 0, y: 2 }, { t: 2, y: 1 }];
  const hi = [{ t: 0, y: 2 }, { t: 2, y: 5 }];
  expect(bandPath(lo, hi, s).endsWith("Z")).toBe(true);
  expect(bandPath(lo, hi.slice(0, 1), s)).toBe("");
});
test("nice ticks", () => {
  expect(niceTicks(1500, 2300)).toEqual([1600, 1800, 2000, 2200]);
});
