// Satellite view map, for any state: districts coloured by crop greenness against normal (where the satellite watches
// onion towns), the watched towns as large dots, and every market of the chosen crop as a small dot.
import { useState } from "react";
import { Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, G, Path, Text as SvgText } from "react-native-svg";

import { api } from "@/lib/api";
import { dayMonth, pct } from "@/lib/format";
import { NDVI_STEPS, ndviStep, NO_DATA_FILL, project, sameDistrict } from "@/lib/geo";
import type { Key } from "@/lib/i18n";
import { marketName, useSession } from "@/lib/session";
import type { BestMarketRow, Satellite } from "@/lib/types";

import { C, Card, H2, P, useAccent, useAsync } from "./ui";

type Pick = { kind: "district"; name: string } | { kind: "market"; m: BestMarketRow };

export function SatelliteMap({ state, sat }: { state: string; sat: Satellite | null }) {
  const { t, lang, crop, price } = useSession();
  const accent = useAccent();
  const { width } = useWindowDimensions();
  const map = useAsync(() => api.districtMap(state).then((r) => r.data).catch(() => null), [state]);
  const mk = useAsync(() => api.bestMarket(crop).then((r) => r.data).catch(() => null), [crop]);
  const [sel, setSel] = useState<Pick | null>(null);
  const m = map.data;
  if (!m) return null;
  const markets = (mk.data?.markets ?? []).filter((x) => x.state === state);
  const w = Math.min(width, 720) - 64;
  const h = (w * m.height) / m.width;
  const districts = sat?.districts ?? [];
  const dataFor = (d: { name: string; census_name: string }) =>
    districts.find((x) => sameDistrict(x.district, d.name) || sameDistrict(x.district, d.census_name));
  const chosen = sel?.kind === "district" ? districts.find((x) => x.district === sel.name) : null;
  const font = m.width / w;                     // SVG units per screen pixel, so marks and labels keep their size
  const inside = (x: number, y: number) => x >= -5 && y >= -5 && x <= m.width + 5 && y <= m.height + 5;
  return (
    <Card>
      <H2>{t("satMapTitle")}</H2>
      <P muted>{districts.length
        ? t("satMapIntro", { from: dayMonth(districts[0].latest.from, lang), to: dayMonth(districts[0].latest.to, lang) })
        : t("satMapNoWatch")}</P>
      <Svg width={w} height={h} viewBox={`0 0 ${m.width} ${m.height}`} accessibilityLabel={t("satMapTitle")}>
        {m.districts.map((d) => {
          const x = dataFor(d);
          const step = ndviStep(x?.latest.vs_normal_pct);
          const on = x && sel?.kind === "district" && sel.name === x.district;
          return (
            <Path key={d.census_name} d={d.d} fill={step?.fill ?? NO_DATA_FILL} stroke={on ? C.ink : "#B8B8B0"}
              strokeWidth={(on ? 3 : 1) * font} onPress={x ? () => setSel({ kind: "district", name: x.district }) : undefined} />
          );
        })}
        {markets.map((x) => {
          const [cx, cy] = project(m, x.lon, x.lat);
          if (!inside(cx, cy)) return null;
          const on = sel?.kind === "market" && sel.m.id === x.id;
          return (
            <G key={`m${x.id}`} onPress={() => setSel({ kind: "market", m: x })}>
              <Circle cx={cx} cy={cy} r={(on ? 6 : 3.5) * font} fill="#fff" stroke={C.ink} strokeWidth={1.5 * font} />
            </G>
          );
        })}
        {districts.flatMap((x) => (x.points ?? []).map((p) => {
          const [cx, cy] = project(m, p.lon, p.lat);
          return (
            <G key={`${x.district}${p.town}`} onPress={() => setSel({ kind: "district", name: x.district })}>
              <Circle cx={cx} cy={cy} r={5.5 * font} fill={accent} stroke="#fff" strokeWidth={1.5 * font} />
            </G>
          );
        }))}
        {m.districts.filter((d) => dataFor(d)).map((d) => {
          const name = dataFor(d)!.district;
          const at = { x: d.label[0], y: d.label[1], fontSize: 14 * font, fontWeight: "700" as const, textAnchor: "middle" as const,
                       fontFamily: "sans-serif" };
          return (
            <G key={`l${d.census_name}`} onPress={() => setSel({ kind: "district", name })}>
              <SvgText {...at} fill="none" stroke="#fff" strokeWidth={4 * font} strokeLinejoin="round">{name}</SvgText>
              <SvgText {...at} fill={C.ink}>{name}</SvgText>
            </G>
          );
        })}
      </Svg>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        {districts.length ? NDVI_STEPS.map((s) => <Swatch key={s.key} fill={s.fill} label={t(s.key as Key)} />) : null}
        <Swatch fill={NO_DATA_FILL} label={t("satNoData")} />
        {districts.length ? <Swatch fill={accent} label={t("satTownDot")} round /> : null}
        <Swatch fill="#fff" label={t("satMarketDot", { n: markets.length })} round />
      </View>
      {chosen ? (
        <View style={s.info}>
          <Text style={s.infoTitle}>{chosen.district}: {chosen.latest.ndvi.toFixed(2)}
            {chosen.latest.vs_normal_pct != null ? `  (${pct(chosen.latest.vs_normal_pct, 1)} ${t("satVsNormalShort")})` : ""}</Text>
          {(chosen.points ?? []).map((p) => (
            <Text key={p.town} style={s.infoLine}>· {p.town}: {p.ndvi != null ? p.ndvi.toFixed(2) : t("satCloudy")}</Text>
          ))}
        </View>
      ) : sel?.kind === "market" ? (
        <View style={s.info}>
          <Text style={s.infoTitle}>{marketName(sel.m, lang)}, {sel.m.district}</Text>
          <Text style={s.infoLine}>{t("satMarketPrice", { p: price(sel.m.today.price), date: dayMonth(sel.m.today.date, lang) })}</Text>
        </View>
      ) : <P muted>{t("satMapTap")}</P>}
      <P muted>{m.source}</P>
    </Card>
  );
}

function Swatch({ fill, label, round }: { fill: string; label: string; round?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
      <View style={{ width: 14, height: 14, borderRadius: round ? 7 : 3, backgroundColor: fill, borderWidth: 1.5, borderColor: round ? C.ink : "#9A9A90" }} />
      <Text style={{ fontSize: 14, color: C.ink }}>{label}</Text>
    </View>
  );
}

const s = {
  info: { borderTopWidth: 1, borderColor: C.line, paddingTop: 8, gap: 2 },
  infoTitle: { fontSize: 18, fontWeight: "800" as const, color: C.ink },
  infoLine: { fontSize: 15, color: C.ink },
};
