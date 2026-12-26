// Crop supply: government area and production estimates for the chosen crop, India and the main states,
// compared with last year. Less onion grown means higher prices later in the season.
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { C, Card, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { CropSupply, SupplyEntry } from "@/lib/types";

const fmt = (n: number | null) => (n == null ? "–" : n.toLocaleString("en-IN", { maximumFractionDigits: 2 }));

export default function Supply() {
  const { t, crop, lang } = useSession();
  const data = useAsync(() => api.supply(crop).then((r) => r.data), [crop]);
  const none = data.error instanceof HttpError && data.error.status === 404;
  return (
    <Screen>
      <H1>{t("supplyTitle")}</H1>
      <CropPicker />
      {data.loading && !data.data ? <Loading /> : none ? <Card><P>{t("noEstimates")}</P></Card>
        : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : <Body d={data.data} />}
    </Screen>
  );

  function Change({ n }: { n: number | null }) {
    if (n == null) return null;
    return <Text style={[s.chg, { color: n < 0 ? C.down : C.up }]}>{(n < 0 ? "▼ " : "▲ ") + pct(n, 1)}</Text>;
  }

  function releaseLabel(e: SupplyEntry) {
    return `${e.release === "final" ? t("releaseFinal") : t("releaseAE", { n: e.release.slice(2) })} · ${dayMonth(e.release_date, lang)}`;
  }

  function Body({ d }: { d: CropSupply }) {
    const n = d.national;
    return (
      <>
        {n ? (
          <Card>
            <H2>{t("productionIn", { place: t("india"), year: d.crop_year })}</H2>
            <View style={s.row}>
              <Text style={s.big}>{fmt(n.production_lakh_t)}</Text>
              <Text style={s.unit}>{t("lakhTonnes")}</Text>
              <Change n={n.production_change_pct} />
            </View>
            {n.prev_production_lakh_t != null && d.prev_crop_year ? (
              <P muted>{t("vsYear", { year: d.prev_crop_year, v: fmt(n.prev_production_lakh_t) })}</P>
            ) : null}
            {n.area_lakh_ha != null ? (
              <View style={s.row}>
                <Text style={s.mid}>{t("areaLabel")}: {fmt(n.area_lakh_ha)} {t("lakhHa")}</Text>
                <Change n={n.area_change_pct} />
              </View>
            ) : null}
            <P muted>{releaseLabel(n)}</P>
          </Card>
        ) : null}
        {d.states.length ? (
          <Card>
            <H2>{t("byState")}</H2>
            {d.states.map((e) => (
              <View key={e.geo} style={s.stateRow}>
                <Text style={s.state}>{e.name}</Text>
                <Text style={s.mid}>{fmt(e.production_lakh_t)}</Text>
                <View style={{ width: 84, alignItems: "flex-end" }}><Change n={e.production_change_pct} /></View>
              </View>
            ))}
            <P muted>{t("lakhTonnes")}{d.prev_crop_year ? ` · ${t("changeVsYear", { year: d.prev_crop_year })}` : ""}</P>
          </Card>
        ) : null}
        <P muted>{t("supplyNote")}</P>
      </>
    );
  }
}

const s = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "baseline", gap: 8, flexWrap: "wrap" },
  big: { fontSize: 34, fontWeight: "800", color: C.ink },
  unit: { fontSize: 16, color: C.muted },
  mid: { fontSize: 17, color: C.ink, fontWeight: "600" },
  chg: { fontSize: 17, fontWeight: "700" },
  stateRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line },
  state: { flex: 1, fontSize: 17, color: C.ink },
});
