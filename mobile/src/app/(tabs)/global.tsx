// Global tab. Opens on the world's top onion exporters (UN Comtrade yearly reports), then the UAE outlook (the price
// UAE buyers pay for Indian onion at the Indian port, estimated past the last published month), competitors and
// world production.
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { CompetitorsView, ExportersView, WorldView } from "@/components/WorldViews";

import { C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import type { Key } from "@/lib/i18n";
import { monthYear, qty } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { DubaiEstimate, DubaiOutlook } from "@/lib/types";

const KIND: Record<DubaiEstimate["kind"], Key> = {
  estimate: "kindEstimate", estimate_month_to_date: "kindMonthToDate", forecast: "kindForecast",
};
const dh = (n: number) => n.toFixed(2);

export default function Global() {
  const { t, lang, price } = useSession();
  const [view, setView] = useState<"exporters" | "outlook" | "competitors" | "world">("exporters");
  const data = useAsync(() => (view === "outlook" ? api.dubai().then((r) => r.data) : Promise.resolve(null)), [view]);
  const none = data.error instanceof HttpError && data.error.status === 404;
  return (
    <Screen>
      <H1>{t("globalTitle")}</H1>
      <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
        <Chip label={t("viewExporters")} selected={view === "exporters"} onPress={() => setView("exporters")} />
        <Chip label={t("viewOutlook")} selected={view === "outlook"} onPress={() => setView("outlook")} />
        <Chip label={t("viewCompetitors")} selected={view === "competitors"} onPress={() => setView("competitors")} />
        <Chip label={t("viewWorld")} selected={view === "world"} onPress={() => setView("world")} />
      </View>
      {view === "exporters" ? <ExportersView /> : view === "competitors" ? <CompetitorsView /> : view === "world" ? <WorldView /> : (<>
      <P muted>{t("dubaiIntro")}</P>
      {data.loading && !data.data ? <Loading /> : none ? <Card><P>{t("noTradeData")}</P></Card>
        : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : <Body d={data.data} />}
      </>)}
    </Screen>
  );

  function Body({ d }: { d: DubaiOutlook }) {
    const ahead = d.estimates[d.estimates.length - 1];
    const lastPub = d.published[d.published.length - 1];
    return (
      <>
        {ahead ? (
          <Card>
            <H2>{monthYear(ahead.month, lang)} · {t(KIND[ahead.kind])}</H2>
            <View style={s.row}>
              <Text style={s.big}>{t("aedKg", { v: dh(ahead.aed_kg.p50) })}</Text>
              <Text style={s.unit}>{t("usdT", { v: ahead.usd_t.p50 })}</Text>
            </View>
            <P>{t("rangeAed", { lo: dh(ahead.aed_kg.p10), hi: dh(ahead.aed_kg.p90) })}</P>
            {lastPub ? (
              <P muted>{t("comparedWith", { month: monthYear(lastPub.month, lang), v: dh(lastPub.aed_kg) })}</P>
            ) : null}
            <P muted>{t("lasalgaonAt", { v: price(ahead.lasalgaon_rs_qtl) })}</P>
          </Card>
        ) : null}
        <Card>
          <H2>{t("monthByMonth")}</H2>
          {[...d.estimates].reverse().map((e) => (
            <View key={e.month} style={s.line}>
              <View style={{ flex: 1 }}>
                <Text style={s.month}>{monthYear(e.month, lang)}</Text>
                <Text style={s.kind}>{t(KIND[e.kind])}</Text>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                <Text style={s.val}>{t("aedKg", { v: dh(e.aed_kg.p50) })}</Text>
                <Text style={s.kind}>{dh(e.aed_kg.p10)} – {dh(e.aed_kg.p90)}</Text>
              </View>
            </View>
          ))}
          {[...d.published].reverse().slice(0, 6).map((p) => (
            <View key={p.month} style={s.line}>
              <View style={{ flex: 1 }}>
                <Text style={s.month}>{monthYear(p.month, lang)}</Text>
                <Text style={s.kind}>{t("kindPublished")}</Text>
              </View>
              <Text style={s.val}>{t("aedKg", { v: dh(p.aed_kg) })}</Text>
            </View>
          ))}
        </Card>
        <Card>
          <H2>{t("shipmentsTitle")}</H2>
          {[...d.published].reverse().slice(0, 6).map((p) => (
            <View key={p.month} style={s.line}>
              <Text style={[s.month, { flex: 1 }]}>{monthYear(p.month, lang)}</Text>
              <Text style={s.val}>{t("tonnes", { n: qty(p.qty_t) })}</Text>
            </View>
          ))}
          {d.volume_forecast.map((v) => (
            <View key={v.month} style={s.line}>
              <Text style={[s.month, { flex: 1 }]}>{monthYear(v.month, lang)} · {t("kindExpected")}</Text>
              <Text style={[s.val, { color: C.muted }]}>{t("tonnes", { n: qty(Math.round(v.p50_t)) })}</Text>
            </View>
          ))}
        </Card>
        {ahead ? (
          <P muted>{t("dubaiNote", { e: ahead.typical_error_pct, n: ahead.naive_error_pct,
            month: monthYear(d.last_published_month, lang) })}</P>
        ) : null}
      </>
    );
  }
}

const s = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "baseline", gap: 10, flexWrap: "wrap" },
  big: { fontSize: 34, fontWeight: "800", color: C.ink },
  unit: { fontSize: 16, color: C.muted },
  line: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line },
  month: { fontSize: 17, color: C.ink },
  kind: { fontSize: 14, color: C.muted },
  val: { fontSize: 17, fontWeight: "700", color: C.ink },
});
