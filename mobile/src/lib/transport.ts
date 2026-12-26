// Road transport estimate between two markets, in Rs per quintal: straight-line distance x road factor x a
// published average freight rate per tonne-km. A planning estimate only: the farmer's own quote is better.
export const ROAD_FACTOR = 1.3;
export const RS_PER_TONNE_KM = 3.78;       // NCAER/DPIIT logistics cost study (Sept 2025), road average

type LatLon = { lat?: number | null; lon?: number | null };

export function kmBetween(a: LatLon, b: LatLon): number | null {
  if (a.lat == null || a.lon == null || b.lat == null || b.lon == null) return null;
  const r = Math.PI / 180;
  const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/** Rs per quintal (1 tonne = 10 quintals), rounded to Rs 5; 0 for the same place; null without coordinates. */
export function transportRsPerQtl(a: LatLon, b: LatLon, rate = RS_PER_TONNE_KM, factor = ROAD_FACTOR): number | null {
  const km = kmBetween(a, b);
  if (km == null) return null;
  return Math.round((km * factor * rate) / 10 / 5) * 5;
}
