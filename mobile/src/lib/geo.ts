// Map helpers (pure, tested): place a point on a district map, and the colour for greenness against normal.
import type { DistrictMap } from "./types";

/** Longitude/latitude to the map's SVG units (same equirectangular projection the map file was built with). */
export function project(map: DistrictMap, lon: number, lat: number): [number, number] {
  const p = map.projection;
  return [(lon - p.minx) * p.k * p.scale, (p.maxy - lat) * p.scale];
}

/** Five steps from much below normal (brown) through near normal (pale gray) to much above (green). */
export const NDVI_STEPS = [
  { key: "satMuchBelow", max: -25, fill: "#A1441A" },
  { key: "satBelow", max: -10, fill: "#E0A36B" },
  { key: "satNearNormal", max: 10, fill: "#E7E3D6" },
  { key: "satAbove", max: 25, fill: "#86C27F" },
  { key: "satMuchAbove", max: Infinity, fill: "#1B7837" },
] as const;
export const NO_DATA_FILL = "#F4F4F1";

export function ndviStep(vsNormalPct: number | null | undefined) {
  if (vsNormalPct == null) return null;
  return NDVI_STEPS.find((s) => vsNormalPct <= s.max)!;
}

/** Names match after dropping case, spaces, every h and doubled letters ("Chhatrapati" = "Chattrapati"). */
export const sameDistrict = (a: string, b: string) => {
  const n = (x: string) => x.toLowerCase().replace(/[^a-z]/g, "").replace(/h/g, "").replace(/(.)\1+/g, "$1");
  return n(a) === n(b);
};
