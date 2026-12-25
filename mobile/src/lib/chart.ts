// Pure chart geometry for the SVG price and fan charts (no React here, so it's unit-testable).
export interface Pt {
  t: number; // epoch ms
  y: number | null;
}
export interface Frame {
  width: number;
  height: number;
  pad: { left: number; right: number; top: number; bottom: number };
}
export interface Scales {
  x: (t: number) => number;
  y: (v: number) => number;
  yMin: number;
  yMax: number;
  ticks: number[];
}

export const toMs = (iso: string): number => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));

export function niceTicks(min: number, max: number, count = 4): number[] {
  if (!isFinite(min) || !isFinite(max)) return [];
  if (min === max) return [min];
  const raw = (max - min) / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(Math.round(v * 100) / 100);
  return out;
}

export function scales(values: number[], tMin: number, tMax: number, f: Frame): Scales {
  const finite = values.filter((v) => Number.isFinite(v));
  let lo = Math.min(...finite);
  let hi = Math.max(...finite);
  if (!finite.length) {
    lo = 0;
    hi = 1;
  }
  const padY = (hi - lo || hi || 1) * 0.08;
  lo -= padY;
  hi += padY;
  const w = f.width - f.pad.left - f.pad.right;
  const h = f.height - f.pad.top - f.pad.bottom;
  const span = tMax - tMin || 1;
  return {
    x: (t) => f.pad.left + ((t - tMin) / span) * w,
    y: (v) => f.pad.top + (1 - (v - lo) / (hi - lo)) * h,
    yMin: lo,
    yMax: hi,
    ticks: niceTicks(lo, hi),
  };
}

/** SVG path for a line; null values break the line (missing days are shown as gaps, not invented). */
export function linePath(pts: Pt[], s: Scales): string {
  let d = "";
  let pen = false;
  for (const p of pts) {
    if (p.y == null) {
      pen = false;
      continue;
    }
    d += `${pen ? "L" : "M"}${s.x(p.t).toFixed(1)},${s.y(p.y).toFixed(1)}`;
    pen = true;
  }
  return d;
}

/** Closed SVG path for a band between lower and upper series (same timestamps). */
export function bandPath(lower: Pt[], upper: Pt[], s: Scales): string {
  const lo = lower.filter((p) => p.y != null);
  const up = upper.filter((p) => p.y != null);
  if (!lo.length || lo.length !== up.length) return "";
  const top = up.map((p, i) => `${i ? "L" : "M"}${s.x(p.t).toFixed(1)},${s.y(p.y as number).toFixed(1)}`).join("");
  const bottom = [...lo].reverse().map((p) => `L${s.x(p.t).toFixed(1)},${s.y(p.y as number).toFixed(1)}`).join("");
  return top + bottom + "Z";
}
