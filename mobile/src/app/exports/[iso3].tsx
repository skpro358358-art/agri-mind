// One destination: monthly exports (bars) and a simple 3-month outlook when there is enough history.
import { Stack, useLocalSearchParams } from "expo-router";
import { StyleSheet, Text, View } from "react-native";

import { Banner, C, Card, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { cropColor } from "@/lib/colors";
import { tint } from "@/lib/theme";
import { monthYear, qty, usd } from "@/lib/format";
import { useSession } from "@/lib/session";

export default function ExportCountry() {
  const { iso3, name } = useLocalSearchParams<{ iso3: string; name?: string }>();
  const { t, lang, crop } = useSession();
  const cc = cropColor(crop);
  const d = useAsync(() => api.exportCountry(crop, String(iso3)).then((r) => r.data), [crop, iso3]);
  const rows = d.data?.monthly.slice(-24) ?? [];
  const max = Math.max(1, ...rows.map((r) => r.qty_t), ...(d.data?.forecast.map((f) => f.p90_t) ?? []));
  return (
    <Screen>
      <Stack.Screen options={{ title: d.data?.country ?? name ?? String(iso3) }} />
      <H1>{d.data?.country ?? name ?? String(iso3)}</H1>
      {d.loading && !d.data ? <Loading /> : d.error || !d.data ? <ErrorBox onRetry={d.reload} error={d.error} /> : (
        <>
          {d.data.rules.map((r) => <Banner key={r.type + r.from} tone="warn" text={`${t("importRule")}: ${r.description}`} />)}
          <Card>
            <H2>{t("monthlyExports")}</H2>
            {rows.length === 0 ? <P>{t("noTradeData")}</P> : rows.map((r) => (
              <View key={r.month} style={s.line} accessible accessibilityLabel={`${monthYear(r.month, lang)} ${qty(r.qty_t)}`}>
                <Text style={s.month}>{monthYear(r.month, lang)}</Text>
                <View style={[s.track, { backgroundColor: tint(cc, 0.15) }]}><View style={[s.bar, { width: `${(100 * r.qty_t) / max}%`, backgroundColor: cc }]} /></View>
                <Text style={s.val}>{qty(r.qty_t)}</Text>
              </View>
            ))}
            {rows.length ? <P muted>{usd(rows.at(-1)?.unit_value_usd_t ?? null)}/t · {monthYear(rows.at(-1)!.month, lang)}</P> : null}
          </Card>
          <Card>
            <H2>{t("outlook")}</H2>
            {d.data.forecast.length === 0 ? <P>{t("noOutlook")}</P> : d.data.forecast.map((f) => (
              <View key={f.month} style={s.line}>
                <Text style={s.month}>{monthYear(f.month, lang)}</Text>
                <View style={s.track}>
                  <View style={[s.band, { backgroundColor: tint(cc, 0.35), left: `${(100 * f.p10_t) / max}%`, width: `${(100 * (f.p90_t - f.p10_t)) / max}%` }]} />
                  <View style={[s.tick, { backgroundColor: cc, left: `${(100 * f.p50_t) / max}%` }]} />
                </View>
                <Text style={s.val}>{qty(f.p50_t)}</Text>
              </View>
            ))}
            {d.data.forecast.length ? <P muted>{t("likelyRange", { lo: qty(d.data.forecast[0].p10_t), hi: qty(d.data.forecast[0].p90_t) })}</P> : null}
          </Card>
        </>
      )}
      <P muted>{t("tradeSource")}</P>
    </Screen>
  );
}

const s = StyleSheet.create({
  line: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 32 },
  month: { width: 92, fontSize: 15, color: C.ink },
  val: { width: 70, fontSize: 15, textAlign: "right", color: C.ink },
  track: { flex: 1, height: 14, backgroundColor: C.greenSoft, borderRadius: 7, overflow: "hidden" },
  bar: { height: 14, backgroundColor: C.green },
  band: { position: "absolute", top: 0, bottom: 0, backgroundColor: "#9CC9AA" },
  tick: { position: "absolute", top: 0, bottom: 0, width: 3, backgroundColor: C.green },
});
