// Pieces of the colourful dashboard: stat tiles, labelled bar lists and rise/fall bars. Plain RN views (no new
// libraries). Every bar carries its name and value in text, so colour is never the only cue.
import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";

import { DOWN, UP } from "@/lib/colors";
import { C } from "./ui";

export function Tile({ label, value, sub, color }: { label: string; value: string; sub?: string; color: string }) {
  return (
    <View style={[s.tile, { borderTopColor: color }]} accessible accessibilityLabel={`${label}: ${value}${sub ? `, ${sub}` : ""}`}>
      <Text style={s.tileLabel}>{label}</Text>
      <Text style={s.tileValue} numberOfLines={1} adjustsFontSizeToFit>{value}</Text>
      {sub ? <Text style={s.tileSub} numberOfLines={2}>{sub}</Text> : null}
    </View>
  );
}

export function Tiles({ children }: { children: ReactNode }) {
  return <View style={s.tiles}>{children}</View>;
}

export interface BarRow { key: string; label: string; value: number; valueText: string; fill: string; stroke?: string; sub?: string }

/** Horizontal bars from zero, longest = full width; name above, value at the end of the bar. */
export function BarList({ rows }: { rows: BarRow[] }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <View style={{ gap: 10 }}>
      {rows.map((r) => (
        <View key={r.key} accessible accessibilityLabel={`${r.label}: ${r.valueText}${r.sub ? `, ${r.sub}` : ""}`}>
          <Text style={s.barLabel}>{r.label}{r.sub ? <Text style={s.barSub}>  {r.sub}</Text> : null}</Text>
          <View style={s.barLine}>
            <View style={{ flex: 1 }}>
              <View style={[s.bar, { width: `${Math.max(2, (100 * r.value) / max)}%`, backgroundColor: r.fill },
                            r.stroke ? { borderWidth: 1.5, borderColor: r.stroke } : null]} />
            </View>
            <Text style={s.barValue}>{r.valueText}</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

/** Rise / fall bars around a centre line: green ▲ to the right, red ▼ to the left. */
export function ChangeBars({ rows }: { rows: { key: string; label: string; pct: number; sub?: string; word: string }[] }) {
  const flat = (pct: number) => Math.abs(pct) < 0.5;
  const max = Math.max(...rows.map((r) => Math.abs(r.pct)), 1);
  return (
    <View style={{ gap: 12 }}>
      {rows.map((r) => {
        const up = r.pct >= 0;
        const w = `${Math.max(1, (50 * Math.abs(r.pct)) / max)}%` as const;
        return (
          <View key={r.key} accessible accessibilityLabel={`${r.label}: ${r.word} ${r.pct.toFixed(1)}%`}>
            <Text style={s.barLabel}>{r.label}{r.sub ? <Text style={s.barSub}>  {r.sub}</Text> : null}</Text>
            <View style={s.changeTrack}>
              <View style={s.centre} />
              <View style={[s.changeBar, up ? { left: "50%", width: w, backgroundColor: UP } : { right: "50%", width: w, backgroundColor: DOWN }]} />
            </View>
            <Text style={[s.changeText, flat(r.pct) ? { color: C.muted, textAlign: "center" }
                                         : { color: up ? UP : DOWN, textAlign: up ? "right" : "left" }]}>
              {flat(r.pct) ? "▶" : up ? "▲" : "▼"} {r.word} {up ? "+" : ""}{r.pct.toFixed(1)}%
            </Text>
          </View>
        );
      })}
    </View>
  );
}

/** Small coloured key: swatch + name. */
export function Key({ items }: { items: { label: string; fill: string; stroke?: string }[] }) {
  return (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
      {items.map((i) => (
        <View key={i.label} style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <View style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: i.fill, borderWidth: i.stroke ? 1.5 : 0, borderColor: i.stroke }} />
          <Text style={{ fontSize: 14, color: C.ink }}>{i.label}</Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  tiles: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  tile: { flexGrow: 1, flexBasis: "45%", minWidth: 150, backgroundColor: C.card, borderRadius: 12, padding: 12, gap: 2,
          borderTopWidth: 6, borderWidth: 1, borderColor: C.line },
  tileLabel: { fontSize: 14, color: C.muted, fontWeight: "600" },
  tileValue: { fontSize: 26, color: C.ink, fontWeight: "800" },
  tileSub: { fontSize: 14, color: C.muted },
  barLabel: { fontSize: 16, color: C.ink, fontWeight: "700" },
  barSub: { fontSize: 14, color: C.muted, fontWeight: "400" },
  barLine: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 4 },
  bar: { height: 18, borderTopRightRadius: 4, borderBottomRightRadius: 4 },
  barValue: { fontSize: 15, color: C.ink, fontWeight: "700", minWidth: 96, textAlign: "right" },
  changeTrack: { height: 18, marginTop: 4, position: "relative" },
  centre: { position: "absolute", left: "50%", top: -2, bottom: -2, width: 2, backgroundColor: C.muted },
  changeBar: { position: "absolute", top: 0, bottom: 0, borderRadius: 4 },
  changeText: { fontSize: 15, fontWeight: "700", marginTop: 2 },
});
