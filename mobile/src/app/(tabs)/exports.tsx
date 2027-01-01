// Export markets (for exporters and FPOs): where India's crop goes, share, price per tonne, India's current export rules.
import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { HsCodeFinder } from "@/components/HsCodeFinder";
import { useState } from "react";
import { Banner, C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { cropColor } from "@/lib/colors";
import { tint } from "@/lib/theme";
import { monthYear, pct, qty, usd } from "@/lib/format";
import type { Key } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import type { ExportDestinations, PolicyStatus } from "@/lib/types";

export function policyText(p: PolicyStatus, t: (k: Key, v?: Record<string, string | number>) => string): string {
  return t(`policy_${p.type}` as Key, { v: p.value == null ? "–" : Math.round(p.value) });
}

export default function Exports() {
  const { t, lang, crop, price } = useSession();
  const [view, setView] = useState<"markets" | "hs">("markets");
  const data = useAsync(() => api.exports(crop).then((r) => r.data), [crop]);
  return (
    <Screen>
      <H1>{t("exportMarkets")}</H1>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Chip label={t("hsTabMarkets")} selected={view === "markets"} onPress={() => setView("markets")} />
        <Chip label={t("hsTab")} selected={view === "hs"} onPress={() => setView("hs")} />
      </View>
      {view === "hs" ? <HsCodeFinder /> : (
        <>
          <CropPicker />
          {data.loading && !data.data ? <Loading /> : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : (
            <Body d={data.data} />
          )}
          <P muted>{t("tradeSource")}</P>
        </>
      )}
    </Screen>
  );

  function Body({ d }: { d: ExportDestinations }) {
    const maxShare = Math.max(1, ...d.destinations.map((x) => x.share_value_pct));
    return (
      <>
        <Card>
          <H2>{t("indiaPolicy")}</H2>
          {d.india_policy.length ? d.india_policy.map((p) => <P key={p.type}>• {policyText(p, t)}</P>) : <P>{t("noPolicy")}</P>}
          {d.domestic_7d ? (
            <P muted>{t("domesticPrice")}: {price(d.domestic_7d.modal_rs_qtl)}</P>
          ) : null}
        </Card>
        {!d.period || d.destinations.length === 0 ? <Card><P>{t("noTradeData")}</P></Card> : (
          <>
            <H2>{t("topDestinations")}</H2>
            <P muted>
              {d.period.from === d.period.to ? monthYear(d.period.from, lang)
                : t("periodRange", { from: monthYear(d.period.from, lang), to: monthYear(d.period.to, lang) })}
              {d.totals ? ` · ${t("tonnes", { n: qty(d.totals.qty_t) })} · ${usd(d.totals.value_usd)}` : ""}
            </P>
            <P muted>{t("exportsUnitNote")}</P>
            {d.destinations.map((x, i) => (
              <Card key={x.iso3} onPress={() => router.push({ pathname: "/exports/[iso3]", params: { iso3: x.iso3, name: x.name } })}>
                <View style={s.row}>
                  <Text style={s.rank}>{i + 1}</Text>
                  <View style={{ flex: 1, gap: 4 }}>
                    <Text style={s.name}>{x.name}</Text>
                    <Text style={s.big}>{t("tonnes", { n: qty(x.qty_t) })} · {usd(x.value_usd)}</Text>
                    <View style={[s.track, { backgroundColor: tint(cropColor(crop), 0.15) }]}><View style={[s.bar, { width: `${(100 * x.share_value_pct) / maxShare}%`, backgroundColor: cropColor(crop) }]} /></View>
                    <Text style={s.muted}>{t("shareOfExports", { n: x.share_qty_pct })}</Text>
                    {x.unit_value_usd_t ? (
                      <Text style={s.muted}>
                        {t("unitValue", { v: usd(x.unit_value_usd_t) })}
                        {x.unit_value_rs_qtl ? ` (≈ ${price(x.unit_value_rs_qtl)})` : ""}
                      </Text>
                    ) : null}
                    {x.change_qty_pct != null ? (
                      <Text style={[s.muted, { color: x.change_qty_pct >= 0 ? C.up : C.down }]}>
                        {t("changeYoY", { n: pct(x.change_qty_pct, 0) })}
                      </Text>
                    ) : null}
                    {x.rules.length ? <Banner tone="warn" text={`${t("importRule")}: ${x.rules[0].description}`} /> : null}
                  </View>
                </View>
              </Card>
            ))}
          </>
        )}
      </>
    );
  }
}

const s = StyleSheet.create({
  row: { flexDirection: "row", gap: 12, alignItems: "flex-start" },
  rank: { fontSize: 22, fontWeight: "800", color: C.muted, width: 28 },
  name: { fontSize: 20, fontWeight: "800", color: C.ink },
  big: { fontSize: 18, color: C.ink },
  muted: { fontSize: 16, color: C.muted },
  track: { height: 10, backgroundColor: C.greenSoft, borderRadius: 5, overflow: "hidden" },
  bar: { height: 10, backgroundColor: C.green, borderRadius: 5 },
});
