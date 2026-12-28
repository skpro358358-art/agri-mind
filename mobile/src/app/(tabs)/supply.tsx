// Crop supply: government area and production estimates for the chosen crop, India and the main states,
// compared with last year. Less onion grown means higher prices later in the season.
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { BalanceView, BufferView, DistrictsView, EwayView, SatelliteView, StorageView, WeatherView } from "@/components/SupplyViews";
import { C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { cropColor } from "@/lib/colors";
import { tint } from "@/lib/theme";
import { HttpError } from "@/lib/cache";
import { dayMonth, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { CropSupply, SupplyEntry } from "@/lib/types";

const fmt = (n: number | null) => (n == null ? "–" : n.toLocaleString("en-IN", { maximumFractionDigits: 2 }));

export default function Supply() {
  const { t, crop, lang } = useSession();
  const [view, setView] = useState<"production" | "weather" | "balance" | "storage" | "eway" | "satellite" | "buffer" | "districts">("production");
  const data = useAsync(() => (view === "production" ? api.supply(crop).then((r) => r.data) : Promise.resolve(null)), [crop, view]);
  const none = data.error instanceof HttpError && data.error.status === 404;
  return (
    <Screen>
      <H1>{t("supplyTitle")}</H1>
      <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
        <Chip label={t("viewProduction")} selected={view === "production"} onPress={() => setView("production")} />
        <Chip label={t("viewWeather")} selected={view === "weather"} onPress={() => setView("weather")} />
        <Chip label={t("viewBalance")} selected={view === "balance"} onPress={() => setView("balance")} />
        <Chip label={t("viewStorage")} selected={view === "storage"} onPress={() => setView("storage")} />
        <Chip label={t("viewEway")} selected={view === "eway"} onPress={() => setView("eway")} />
        <Chip label={t("viewDistricts")} selected={view === "districts"} onPress={() => setView("districts")} />
        <Chip label={t("viewBuffer")} selected={view === "buffer"} onPress={() => setView("buffer")} />
        <Chip label={t("viewSatellite")} selected={view === "satellite"} onPress={() => setView("satellite")} />
      </View>
      {view === "weather" ? <WeatherView /> : view === "balance" ? <BalanceView /> : view === "storage" ? <StorageView /> : view === "eway" ? <EwayView /> : view === "satellite" ? <SatelliteView /> : view === "buffer" ? <BufferView /> : view === "districts" ? <DistrictsView /> : (<>
      <CropPicker />
      {data.loading && !data.data ? <Loading /> : none ? <Card><P>{t("noEstimates")}</P></Card>
        : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : <Body d={data.data} />}
      </>)}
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
        <History d={d} />
        <P muted>{t("supplyNote")}</P>
      </>
    );
  }
}

function History({ d }: { d: CropSupply }) {
  const { t, crop } = useSession();
  const cc = cropColor(crop);
  // newest estimate of each crop year
  const byYear = new Map<string, CropSupply["history"][number]>();
  for (const h of d.history) byYear.set(h.crop_year, h);
  const rows = [...byYear.values()];
  const max = Math.max(...rows.map((r) => r.production_lakh_t ?? 0), 1);
  if (rows.length < 2) return null;
  return (
    <Card>
      <H2>{t("productionHistory")}</H2>
      {rows.map((r) => (
        <View key={r.crop_year} style={s.histRow}>
          <Text style={s.histYear}>{r.crop_year}</Text>
          <View style={{ flex: 1, height: 18, backgroundColor: C.line, borderRadius: 4 }}>
            <View style={{ width: `${(100 * (r.production_lakh_t ?? 0)) / max}%`, height: 18, borderRadius: 4,
                           backgroundColor: r.release === "final" ? cc : tint(cc, 0.45) }} />
          </View>
          <Text style={s.histVal}>{fmt(r.production_lakh_t)}</Text>
        </View>
      ))}
      <P muted>{t("lakhTonnes")} · {t("historyLegend")}</P>
    </Card>
  );
}

const s = StyleSheet.create({
  histRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 5 },
  histYear: { width: 70, fontSize: 15, color: C.ink },
  histVal: { width: 64, textAlign: "right", fontSize: 15, fontWeight: "700", color: C.ink },
  row: { flexDirection: "row", alignItems: "baseline", gap: 8, flexWrap: "wrap" },
  big: { fontSize: 34, fontWeight: "800", color: C.ink },
  unit: { fontSize: 16, color: C.muted },
  mid: { fontSize: 17, color: C.ink, fontWeight: "600" },
  chg: { fontSize: 17, fontWeight: "700" },
  stateRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line },
  state: { flex: 1, fontSize: 17, color: C.ink },
});
