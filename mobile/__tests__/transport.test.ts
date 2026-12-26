import { kmBetween, transportRsPerQtl } from "../src/lib/transport";

const lasalgaon = { lat: 20.1427, lon: 74.2395 };
const pune = { lat: 18.5204, lon: 73.8567 };

test("Lasalgaon to Pune: about 185 km straight, about Rs 90 a quintal by road at Rs 3.78/t-km", () => {
  const km = kmBetween(lasalgaon, pune)!;
  expect(km).toBeGreaterThan(175);
  expect(km).toBeLessThan(195);
  expect(transportRsPerQtl(lasalgaon, pune)).toBe(Math.round((km * 1.3 * 3.78) / 10 / 5) * 5);
});

test("same market costs nothing; missing coordinates give no estimate", () => {
  expect(transportRsPerQtl(lasalgaon, lasalgaon)).toBe(0);
  expect(transportRsPerQtl(lasalgaon, { lat: null, lon: 73 })).toBeNull();
});
