// Satellite view map: the state's districts coloured by crop greenness against normal, onion towns as dots.
import { useState } from "react";
import { Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, G, Path, Text as SvgText } from "react-native-svg";

import { api } from "@/lib/api";
import { dayMonth, pct } from "@/lib/format";
import { NDVI_STEPS, ndviStep, NO_DATA_FILL, project, sameDistrict } from "@/lib/geo";
import type { Key } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import type { Satellite } from "@/lib/types";

import { C, Card, H2, P, useAccent, useAsync } from "./ui";

export function SatelliteMap({ sat }: { sat: Satellite }) {
  const { t, lang } = useSession();
  const accent = useAccent();
  const { width } = useWindowDimensions();
  const map = useAsync(() => api.districtMap(sat.state).then((r) => r.data).catch(() => null), [sat.state]);
  const [sel, setSel] = useState<string | null>(null);
  const m = map.data;
  if (!m) return null;
  const w = Math.min(width, 720) - 64;
  const h = (w * m.height) / m.width;
  const dataFor = (name: string) => sat.districts.find((x) => sameDistrict(x.district, name));
  const chosen = sel ? sat.districts.find((x) => x.district === sel) : null;
  const font = m.width / w;                     // SVG units per screen pixel, so labels stay readable
  return (
    <Card>
      <H2>{t("satMapTitle")}</H2>
      <P muted>{t("satMapIntro", { from: dayMonth(sat.districts[0].latest.from, lang), to: dayMonth(sat.districts[0].latest.to, lang) })}</P>
      <Svg width={w} height={h} viewBox={`0 0 ${m.width} ${m.height}`} accessibilityLabel={t("satMapTitle")}>
        {m.districts.map((d) => {
          const x = dataFor(d.name);
          const step = ndviStep(x?.latest.vs_normal_pct);
          const on = x && sel === x.district;
          return (
            <Path key={d.census_name} d={d.d} fill={step?.fill ?? NO_DATA_FILL} stroke={on ? C.ink : "#B8B8B0"}
              strokeWidth={(on ? 3 : 1) * font} onPress={x ? () => setSel(x.district) : undefined} />
          );
        })}
        {sat.districts.flatMap((x) => (x.points ?? []).map((p) => {
          const [cx, cy] = project(m, p.lon, p.lat);
          return (
            <G key={`${x.district}${p.town}`} onPress={() => setSel(x.district)}>
              <Circle cx={cx} cy={cy} r={5 * font} fill={accent} stroke="#fff" strokeWidth={1.5 * font} />
            </G>
          );
        }))}
        {m.districts.filter((d) => dataFor(d.name)).map((d) => {
          const name = dataFor(d.name)!.district;
          const at = { x: d.label[0], y: d.label[1], fontSize: 14 * font, fontWeight: "700" as const, textAnchor: "middle" as const,
                       fontFamily: "sans-serif" };
          return (
            <G key={`l${d.census_name}`} onPress={() => setSel(name)}>
              <SvgText {...at} fill="none" stroke="#fff" strokeWidth={4 * font} strokeLinejoin="round">{name}</SvgText>
              <SvgText {...at} fill={C.ink}>{name}</SvgText>
            </G>
          );
        })}
      </Svg>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        {NDVI_STEPS.map((s) => <Swatch key={s.key} fill={s.fill} label={t(s.key as Key)} />)}
        <Swatch fill={NO_DATA_FILL} label={t("satNoData")} />
        <Swatch fill={accent} label={t("satTownDot")} round />
      </View>
      {chosen ? (
        <View style={{ borderTopWidth: 1, borderColor: C.line, paddingTop: 8, gap: 2 }}>
          <Text style={{ fontSize: 18, fontWeight: "800", color: C.ink }}>{chosen.district}: {chosen.latest.ndvi.toFixed(2)}
            {chosen.latest.vs_normal_pct != null ? `  (${pct(chosen.latest.vs_normal_pct, 1)} ${t("satVsNormalShort")})` : ""}</Text>
          {(chosen.points ?? []).map((p) => (
            <Text key={p.town} style={{ fontSize: 15, color: C.ink }}>· {p.town}: {p.ndvi != null ? p.ndvi.toFixed(2) : t("satCloudy")}</Text>
          ))}
        </View>
      ) : <P muted>{t("satMapTap")}</P>}
      <P muted>{m.source}</P>
    </Card>
  );
}

function Swatch({ fill, label, round }: { fill: string; label: string; round?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
      <View style={{ width: 14, height: 14, borderRadius: round ? 7 : 3, backgroundColor: fill, borderWidth: 1, borderColor: "#9A9A90" }} />
      <Text style={{ fontSize: 14, color: C.ink }}>{label}</Text>
    </View>
  );
}
