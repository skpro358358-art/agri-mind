import * as Speech from "expo-speech";
import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { changePct, dayMonth, DIRECTION_ARROW, pct } from "@/lib/format";
import { SPEECH_LOCALE, type Key, type Lang } from "@/lib/i18n";
import { marketName, useSession } from "@/lib/session";
import type { Forecast, Prices } from "@/lib/types";
import { cropName, useCommodities } from "./CropPicker";
import { Banner, C, Card, DIR_COLOR, ErrorBox, Loading, P, useAsync } from "./ui";

export function useMarketData(id: number) {
  const { lang, crop } = useSession();
  return useAsync(async () => {
    try {
      const [p, f] = await Promise.all([api.prices(id, "1M", crop), api.forecast(id, lang, crop)]);
      return { prices: p.data, forecast: f.data, offline: p.offline || f.offline, savedAt: Math.min(p.savedAt, f.savedAt),
               missing: null };
    } catch (e) {
      // 404: this market does not trade (or report) this crop. Say so, with the market's name from another crop.
      if (!(e instanceof HttpError && e.status === 404)) throw e;
      let name: Prices["market"] | null = null;
      for (const c of ["onion", "tomato", "potato", "garlic"].filter((c) => c !== crop)) {
        try {
          name = (await api.prices(id, "1M", c)).data.market;
          break;
        } catch {
          /* try the next crop */
        }
      }
      return { prices: null, forecast: null, offline: false, savedAt: Date.now(), missing: name ?? { id, name: `#${id}`, names: {} } };
    }
  }, [id, lang, crop]);
}

/** Compose the same text as the 7 AM brief, for the Listen button. */
export function briefText(prices: Prices, fc: Forecast | null, t: (k: Key, v?: Record<string, string | number>) => string,
  lang: Lang, price: (v: number | null | undefined) => string): string {
  const pts = prices.points.filter((p) => p.modal != null);
  const last = pts.at(-1);
  const parts: string[] = [marketName(prices.market, lang)];
  if (last) parts.push(`${t("latest", { date: dayMonth(last.date, lang) })}: ${price(last.modal)}`);
  for (const f of fc?.price ?? []) parts.push(`${t("inDays", { n: f.horizon_days })} ${price(f.p50)}`);
  const lead = fc?.price.find((x) => x.horizon_days === 7);
  if (lead) parts.push(`${t("trend")} ${t(`dir_${lead.direction}` as Key)}, ${t("confidence", { n: Math.round(lead.confidence * 100) })}`);
  return parts.join(". ");
}

export function MarketCard({ id, alertText }: { id: number; alertText?: string }) {
  const { t, lang, price, per, crop } = useSession();
  const comms = useCommodities();
  const cropLabel = cropName(comms.data?.find((c) => c.code === crop), crop, lang);
  const { data, loading, error, reload } = useMarketData(id);
  if (loading && !data) return <Card><Loading /></Card>;
  if (error || !data) return <ErrorBox onRetry={reload} error={error} />;
  if (data.missing || !data.prices) {
    const m = data.missing!;
    return (
      <Card onPress={() => router.push("/markets")}>
        <Text style={st.title}>{marketName(m, lang)}</Text>
        <P>{t("noCropHere", { crop: cropLabel })}</P>
        <P muted>{t("noCropHereHint")}</P>
      </Card>
    );
  }
  const { prices, forecast, offline, savedAt } = data;
  const pts = prices.points.filter((p) => p.modal != null);
  const last = pts.at(-1);
  const prev = pts.at(-2);
  const chg = changePct(last?.modal, prev?.modal);
  const lead = forecast?.price.find((f) => f.horizon_days === 7) ?? forecast?.price[0];
  const synthetic = prices.is_synthetic || !!forecast?.is_synthetic;
  const speak = () => Speech.speak(briefText(prices, forecast, t, lang, price), { language: SPEECH_LOCALE[lang], rate: 0.9 });

  return (
    <Card onPress={() => router.push({ pathname: "/market/[id]", params: { id: String(id) } })}>
      <View style={st.row}>
        <Text style={st.title}>{marketName(prices.market, lang)}</Text>
        <Pressable onPress={speak} accessibilityRole="button" accessibilityLabel={t("listen")} style={st.listen}>
          <Text style={st.listenText}>🔊 {t("listen")}</Text>
        </Pressable>
      </View>
      {offline ? <Banner text={t("offline", { time: new Date(savedAt).toLocaleString() })} /> : null}
      {last ? (
        <>
          <P muted>{t("latest", { date: dayMonth(last.date, lang) })}</P>
          <View style={st.row}>
            <Text style={st.price}>{price(last.modal, true)}<Text style={st.unit}>{per}</Text></Text>
            {chg != null ? <Text style={[st.chg, { color: chg >= 0 ? C.up : C.down }]}>{chg >= 0 ? "▲" : "▼"} {pct(chg)}</Text> : null}
          </View>
          {last.arrival_qtl != null ? <P>{t("arrival")}: {last.arrival_qtl.toLocaleString("en-IN")} {t("qtl")}</P> : null}
        </>
      ) : <P>{t("noPrice")}</P>}
      {forecast && lead ? (
        <>
          <View style={st.fcRow}>
            {cardHorizons(forecast.price).map((f) => (
              <View key={f.horizon_days} style={st.fcBox}>
                <Text style={st.fcH}>{t("days", { n: f.horizon_days })}</Text>
                <Text style={st.fcV}>{price(f.p50)}</Text>
              </View>
            ))}
          </View>
          <Text style={[st.trend, { color: DIR_COLOR[lead.direction] }]}>
            {DIRECTION_ARROW[lead.direction]} {t("trend")}: {t(`dir_${lead.direction}` as Key)} · {t("confidence", { n: Math.round(lead.confidence * 100) })}
          </Text>
          {lead.low_confidence ? <Banner text={t("lowConfidence")} /> : null}
        </>
      ) : <P muted>{t("noForecast")}</P>}
      {alertText ? <Banner text={`⚠ ${t("alert")}: ${alertText}`} /> : null}
      {synthetic ? <Banner tone="sample" text={t("sampleData")} /> : null}
    </Card>
  );
}

/** Cards have room for three boxes: a week, a month and three months when available. */
function cardHorizons<T extends { horizon_days: number }>(items: T[]): T[] {
  const want = [7, 30, 90];
  const pick = items.filter((f) => want.includes(f.horizon_days));
  return pick.length ? pick : items.slice(0, 3);
}

const st = StyleSheet.create({
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" },
  title: { fontSize: 24, fontWeight: "800", color: C.ink, flexShrink: 1 },
  price: { fontSize: 36, fontWeight: "800", color: C.ink },
  unit: { fontSize: 18, fontWeight: "600", color: C.muted },
  chg: { fontSize: 20, fontWeight: "800" },
  listen: { minHeight: 48, paddingHorizontal: 14, borderRadius: 24, backgroundColor: C.greenSoft, justifyContent: "center" },
  listenText: { fontSize: 17, fontWeight: "700", color: C.green },
  fcRow: { flexDirection: "row", gap: 8 },
  fcBox: { flex: 1, backgroundColor: C.greenSoft, borderRadius: 12, padding: 10, alignItems: "center" },
  fcH: { fontSize: 15, color: C.muted, fontWeight: "700" },
  fcV: { fontSize: 20, color: C.ink, fontWeight: "800" },
  trend: { fontSize: 19, fontWeight: "800" },
});
