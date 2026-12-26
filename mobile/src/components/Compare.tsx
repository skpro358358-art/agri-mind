// Market comparison: today's price in every market of the chosen state for the chosen crop, the week's change,
// arrivals and the gap to the state median. Small markets (under 5 t a week) are marked: one lot can set the price.
import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { C, Card, ErrorBox, Loading, P, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth, pct, rupees } from "@/lib/format";
import { useSession } from "@/lib/session";

export function Compare({ state = "MH" }: { state?: string }) {
  const { t, lang, crop } = useSession();
  const data = useAsync(() => api.compare(crop, state).then((r) => r.data), [crop, state]);
  const none = data.error instanceof HttpError && data.error.status === 404;
  const d = data.data;
  return (
    <>
      <CropPicker />
      {data.loading && !d ? <Loading /> : none ? <Card><P>{t("noPrice")}</P></Card>
        : data.error || !d ? <ErrorBox onRetry={data.reload} error={data.error} /> : (
        <>
          <P muted>{t("compareIntro", { median: rupees(d.median_rs_qtl), n: d.markets.length })}</P>
          {d.markets.map((m) => (
            <Card key={m.market_id} onPress={() => router.push({ pathname: "/market/[id]", params: { id: String(m.market_id) } })}>
              <View style={s.row}>
                <View style={{ flex: 1 }}>
                  <Text style={s.name}>{m.names?.[lang] || m.market}</Text>
                  <Text style={s.muted}>{m.district ?? ""} · {dayMonth(m.price_date, lang)}</Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={s.price}>{rupees(m.modal_rs_qtl)}</Text>
                  <Text style={[s.muted, { color: m.vs_median_pct >= 0 ? C.up : C.down }]}>
                    {t("vsMedian", { v: pct(m.vs_median_pct, 0) })}
                  </Text>
                </View>
              </View>
              <Text style={s.muted}>
                {m.change_7d_pct != null ? `${t("weekChange")}: ${pct(m.change_7d_pct, 1)}` : ""}
                {m.arrivals_7d_t != null ? ` · ${t("arrivalsWeek", { n: m.arrivals_7d_t.toLocaleString("en-IN") })}` : ""}
              </Text>
              {m.low_volume ? <Text style={[s.muted, { color: C.warn }]}>{t("smallMarket")}</Text> : null}
            </Card>
          ))}
          <P muted>{t("sourceLine", { src: "MSAMB, Agmarknet (data.gov.in)", date: dayMonth(d.as_of, lang) })}</P>
        </>
      )}
    </>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  name: { fontSize: 19, fontWeight: "700", color: C.ink },
  price: { fontSize: 22, fontWeight: "800", color: C.ink },
  muted: { fontSize: 15, color: C.muted },
});
