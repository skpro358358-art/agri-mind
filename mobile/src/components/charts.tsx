import { Text, View } from "react-native";
import Svg, { Circle, Line, Path, Rect, Text as SvgText } from "react-native-svg";

import { bandPath, linePath, scales, toMs, type Frame, type Pt } from "@/lib/chart";
import { dayMonth, indianGroup } from "@/lib/format";
import type { Lang } from "@/lib/i18n";
import type { ForecastItem, PricePoint } from "@/lib/types";
import { cropColor } from "@/lib/colors";
import { useSession } from "@/lib/session";
import { tint } from "@/lib/theme";

import { C } from "./ui";

const FRAME = (width: number, height = 200): Frame => ({ width, height, pad: { left: 56, right: 12, top: 12, bottom: 24 } });

/** Modal price line + arrivals bars underneath. Missing days are gaps, never interpolated. */
export function PriceChart({ points, width, label, lang, color: colorIn }: { points: PricePoint[]; width: number; label: string; lang: Lang;
  color?: string }) {
  const { crop } = useSession();
  const color = colorIn ?? cropColor(crop);          // the crop's colour (onion purple, tomato red, ...)
  if (!points.length) return null;
  const f = FRAME(width);
  const pts: Pt[] = points.map((p) => ({ t: toMs(p.date), y: p.modal }));
  const tMin = pts[0].t;
  const tMax = pts[pts.length - 1].t;
  const s = scales(pts.map((p) => p.y ?? NaN), tMin, tMax, f);
  const maxArr = Math.max(...points.map((p) => p.arrival_qtl ?? 0), 1);
  const barW = Math.max(2, (f.width - f.pad.left - f.pad.right) / Math.max(points.length, 1) - 2);
  return (
    <View accessible accessibilityLabel={label}>
      <Svg width={f.width} height={f.height + 60}>
        {s.ticks.map((v) => (
          <SvgText key={v} x={f.pad.left - 6} y={s.y(v) + 5} fontSize={12} fill={C.muted} textAnchor="end">₹{indianGroup(v)}</SvgText>
        ))}
        {s.ticks.map((v) => <Line key={"g" + v} x1={f.pad.left} x2={f.width - f.pad.right} y1={s.y(v)} y2={s.y(v)} stroke={C.line} />)}
        <Path d={linePath(pts, s)} stroke={color} strokeWidth={3} fill="none" />
        {/* few days of history (new markets): a dot per day so a single price is still visible */}
        {points.length <= 3 ? pts.map((p, i) => p.y == null ? null : (
          <Circle key={"d" + i} cx={tMax === tMin ? (f.pad.left + f.width - f.pad.right) / 2 : s.x(p.t)} cy={s.y(p.y)} r={6} fill={color} />
        )) : null}
        {points.length === 1 && pts[0].y != null ? (
          <SvgText x={(f.pad.left + f.width - f.pad.right) / 2} y={s.y(pts[0].y) - 12} fontSize={15} fontWeight="700"
                   fill={C.ink} textAnchor="middle">₹{indianGroup(pts[0].y)}</SvgText>
        ) : null}
        <SvgText x={f.pad.left} y={f.height - 4} fontSize={12} fill={C.muted}>{dayMonth(points[0].date, lang)}</SvgText>
        <SvgText x={f.width - f.pad.right} y={f.height - 4} fontSize={12} fill={C.muted} textAnchor="end">
          {dayMonth(points[points.length - 1].date, lang)}
        </SvgText>
        {points.map((p, i) => {
          const h = ((p.arrival_qtl ?? 0) / maxArr) * 50;
          const x = Math.min(Math.max(s.x(pts[i].t) - barW / 2, f.pad.left), f.width - f.pad.right - barW);
          return <Rect key={i} x={x} y={f.height + 55 - h} width={barW} height={h}
                       fill={p.main_yard_reported ? tint(color, 0.45) : "#E0B860"} />;
        })}
      </Svg>
    </View>
  );
}

/** Last actual prices plus the forecast fan: P10–P90 band and P50 line at each forecast horizon. */
export function FanChart({ history, forecast, issueDate, width, legend, lang }: {
  history: PricePoint[]; forecast: ForecastItem[]; issueDate: string; width: number; legend: string; lang: Lang;
}) {
  const { crop } = useSession();
  const color = cropColor(crop);
  const f = FRAME(width, 220);
  const recent = history.slice(-21);
  const act: Pt[] = recent.map((p) => ({ t: toMs(p.date), y: p.modal }));
  const t0 = toMs(issueDate);
  const last = [...recent].reverse().find((p) => p.modal != null)?.modal ?? null;
  const fc = [...forecast].sort((a, b) => a.horizon_days - b.horizon_days);
  const at = (h: number) => t0 + h * 86400000;
  const p50: Pt[] = [{ t: t0, y: last }, ...fc.map((x) => ({ t: at(x.horizon_days), y: x.p50 }))];
  const lo: Pt[] = [{ t: t0, y: last }, ...fc.map((x) => ({ t: at(x.horizon_days), y: x.p10 }))];
  const hi: Pt[] = [{ t: t0, y: last }, ...fc.map((x) => ({ t: at(x.horizon_days), y: x.p90 }))];
  const all = [...act, ...lo, ...hi].map((p) => p.y ?? NaN);
  const tMin = act[0]?.t ?? t0;
  const tMax = at(fc.at(-1)?.horizon_days ?? 30);
  const s = scales(all, tMin, tMax, f);
  // actual line in the crop's colour; forecast green if it ends higher than today, red if lower, gray if flat
  const end = fc.at(-1)?.p50 ?? last;
  const dir = last == null || end == null || Math.abs(end / last - 1) < 0.005 ? C.stable : end > last ? C.up : C.down;
  return (
    <View>
      <Svg width={f.width} height={f.height}>
        {s.ticks.map((v) => (
          <SvgText key={v} x={f.pad.left - 6} y={s.y(v) + 5} fontSize={12} fill={C.muted} textAnchor="end">₹{indianGroup(v)}</SvgText>
        ))}
        {s.ticks.map((v) => <Line key={"g" + v} x1={f.pad.left} x2={f.width - f.pad.right} y1={s.y(v)} y2={s.y(v)} stroke={C.line} />)}
        <Path d={bandPath(lo, hi, s)} fill={tint(dir, 0.18)} />
        <Path d={linePath(act, s)} stroke={color} strokeWidth={3} fill="none" />
        <Path d={linePath(p50, s)} stroke={dir} strokeWidth={3} strokeDasharray="6,5" fill="none" />
        <Line x1={s.x(t0)} x2={s.x(t0)} y1={f.pad.top} y2={f.height - f.pad.bottom} stroke={C.muted} strokeDasharray="3,4" />
        <SvgText x={s.x(t0)} y={f.height - 4} fontSize={12} fill={C.muted} textAnchor="middle">{dayMonth(issueDate, lang)}</SvgText>
        <SvgText x={f.width - f.pad.right} y={f.height - 4} fontSize={12} fill={C.muted} textAnchor="end">
          +{fc.at(-1)?.horizon_days ?? 30}
        </SvgText>
      </Svg>
      <Text style={{ fontSize: 14, color: C.muted }}>{legend}</Text>
    </View>
  );
}
