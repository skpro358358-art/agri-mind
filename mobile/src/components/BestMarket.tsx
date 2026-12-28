// Best market to sell in: from the market the farmer chooses, which market pays the most per quintal after transport
// (and storage loss for the days held), today and on day 7, 14 and 28. Uses one snapshot per crop
// (/v1/bestmarket/<crop>): today's prices for every market with a recent report, forecasts where they exist.
import { useEffect, useMemo, useState } from "react";
import { Linking, Text, TextInput, View } from "react-native";

import { MarketPicker } from "@/components/WorldViews";
import { Banner, C, Card, Chip, ErrorBox, H2, Loading, P, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { rupees, UNITS } from "@/lib/format";
import { marketName, useSession } from "@/lib/session";
import { BIG_YARD_FACTOR, bestPerState, rank, sizeOf, type TypeFilter, VEHICLES, type Ranked, type Vehicle } from "@/lib/bestmarket";
import type { Market } from "@/lib/types";

const num = { fontSize: 20, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff", minWidth: 110 };
const DEFAULT_ORIGIN = 4;          // Pimpalgaon Baswant, when no market is followed on this device

export function BestMarketView() {
  const { t, lang, crop, pendingMarkets, price, unit, setUnit } = useSession();
  const snap = useAsync(() => api.bestMarket(crop).then((r) => r.data), [crop]);
  const [origin, setOrigin] = useState<number | null>(null);
  const [qty, setQty] = useState("50");
  const [loss, setLoss] = useState("");
  const [vehicle, setVehicle] = useState<Vehicle>("average");
  const [day, setDay] = useState(0);
  const [bigOnly, setBigOnly] = useState(false);
  const [byState, setByState] = useState(false);
  const [otype, setOtype] = useState<TypeFilter>("all");
  const data = snap.data;

  useEffect(() => {            // start from a followed market, else Pimpalgaon; storage loss = the crop's default
    if (!data) return;
    const ids = new Set(data.markets.map((m) => m.id));
    setOrigin((o) => (o != null && ids.has(o) ? o : pendingMarkets.find((id) => ids.has(id)) ?? (ids.has(DEFAULT_ORIGIN) ? DEFAULT_ORIGIN : data.markets[0]?.id ?? null)));
    setLoss(String(data.costs.storage_loss_pct_week));
    setDay(0);
  }, [data, pendingMarkets.join(",")]);

  const lossN = Number(loss) || 0;
  const q = Number(qty) || 0;
  const minLoad = bigOnly ? Math.max(q, 1) : null;
  const allowed = (d: number) => d === 0 || (data ? d <= data.costs.max_hold_days : false);
  const hasForecasts = !!data?.markets.some((m) => m.forecast);
  const byDay = useMemo(() => {
    if (!data || origin == null) return {} as Record<number, Ranked[]>;
    return Object.fromEntries([0, ...data.days].map((d) => [d, allowed(d) ? rank(data, origin, d, vehicle, lossN, minLoad, otype) : []]));
  }, [data, origin, vehicle, lossN, minLoad, otype]);

  if (snap.loading && !data) return <Loading />;
  if (snap.error || !data) return <ErrorBox onRetry={snap.reload} error={snap.error} />;

  const pickerMarkets: Market[] = data.markets.map((m) => ({ id: m.id, name: m.name, names: m.names, lat: m.lat, lon: m.lon,
    district: m.district, state: m.state, tier: 0 } as Market));
  const originRow = data.markets.find((m) => m.id === origin);
  const originName = originRow ? marketName(originRow, lang) : "";
  const when = (d: number) => (d === 0 ? t("bmToday") : t("bmDay", { n: d }));
  // best across all days vs selling at the chosen market today
  const all = Object.entries(byDay).flatMap(([d, rows]) => rows.map((r) => ({ ...r, day: Number(d) })));
  const best = all.length ? all.reduce((a, b) => (b.net > a.net ? b : a)) : null;
  const bigAll = all.filter((r) => r.origin || sizeOf(r.m, Math.max(q, 1)) === "big");
  const bestBig = bigAll.length ? bigAll.reduce((a, b) => (b.net > a.net ? b : a)) : null;
  const here = byDay[0]?.find((r) => r.origin);
  const extra = best && here ? (best.net - here.net) * q : null;
  const rows = byDay[day] ?? [];
  const top = byState ? bestPerState(rows) : rows.slice(0, 10);
  const own = rows.find((r) => r.origin);

  return (
    <>
      <Card>
        <H2>{t("bmTitle")}</H2>
        <P muted>{t("bmIntro")}</P>
        <MarketPicker markets={pickerMarkets} value={origin} onChange={setOrigin} />
        <P>{t("quantity")}</P>
        <TextInput style={num} keyboardType="decimal-pad" value={qty} onChangeText={setQty} accessibilityLabel={t("quantity")} />
        {q > 0 ? <P muted>{t("qtyInTonnes", { t: Math.round(q * 10) / 100, kg: Math.round(q * 100).toLocaleString("en-IN") })}</P> : null}
        {crop === "onion" ? (
          <>
            <P>{t("bmType")}</P>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {(["all", "red", "white"] as TypeFilter[]).map((o) => (
                <Chip key={o} label={t(o === "all" ? "bmTypeAll" : o === "red" ? "bmTypeRed" : "bmTypeWhite")} selected={otype === o}
                  onPress={() => { setOtype(o); if (o !== "all") setDay(0); }} />
              ))}
            </View>
            {otype !== "all" ? <P muted>{t("bmTypeNote")}</P> : null}
          </>
        ) : null}
        <P>{t("unitTitle")}</P>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {UNITS.map((u) => (
            <Chip key={u} label={t(u === "t" ? "unitT" : u === "kg" ? "unitKg" : "unitQtl")} selected={unit === u} onPress={() => setUnit(u)} />
          ))}
        </View>
        <P>{t("bmVehicle")}</P>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {VEHICLES.map((v) => (
            <Chip key={v} label={t(`veh_${v}`, { r: data.costs.freight_rs_per_tonne_km[v] })} selected={vehicle === v} onPress={() => setVehicle(v)} />
          ))}
        </View>
        <P>{t("storageLoss")}</P>
        <TextInput style={num} keyboardType="decimal-pad" value={loss} onChangeText={setLoss} accessibilityLabel={t("storageLoss")} />
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          <Chip label={t("bmAllMarkets")} selected={!bigOnly} onPress={() => setBigOnly(false)} />
          <Chip label={t("bmBigOnly", { t: Math.round(BIG_YARD_FACTOR * Math.max(q, 1) / 10) })} selected={bigOnly} onPress={() => setBigOnly(true)} />
        </View>
      </Card>

      {best && originRow ? (
        <Card>
          <H2>{t("bestOption")}</H2>
          <Text style={{ fontSize: 22, fontWeight: "800", color: C.green }}>
            {marketName(best.m, lang)} · {when(best.day)}: {price(best.net)}
          </Text>
          <P>{extra != null && extra > 0 ? t("bmExtra", { amount: rupees(extra), market: originName })
            : t("bmNoExtra", { market: originName })}</P>
          <P muted>{marketPlace(best)} · {sizeText(best, q, t)}</P>
          {best.day > 0 && best.netLo != null ? <P muted>{t("likelyRange", { lo: price(best.netLo, true), hi: price(best.netHi) })}</P> : null}
          {bestBig && bestBig !== best && sizeOf(best.m, Math.max(q, 1)) !== "big" ? (
            <P>{t("bmBestBig", { market: `${marketName(bestBig.m, lang)}, ${bestBig.m.state_name}`, day: when(bestBig.day), v: price(bestBig.net) })}</P>
          ) : null}
        </Card>
      ) : null}

      <Card>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {[0, ...data.days].filter((d) => otype === "all" || d === 0)
            .map((d) => <Chip key={d} label={when(d)} selected={day === d} onPress={() => setDay(d)} />)}
        </View>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          <Chip label={t("bmByMarket")} selected={!byState} onPress={() => setByState(false)} />
          <Chip label={t("bmByState")} selected={byState} onPress={() => setByState(true)} />
        </View>
        {!allowed(day) ? <Banner tone="info" text={t("bmTooLong")} />
          : day > 0 && !hasForecasts ? <Banner tone="info" text={t("bmNoForecast")} /> : (
          <>
            {day > 0 ? <P muted>{t("bmForecastMarkets", { n: rows.length })}</P> : null}
            {byState ? <P muted>{t("bmStateCount", { n: top.length })}</P> : null}
            {own && !top.includes(own) ? <RowView r={own} q={q} day={day} /> : null}
            {top.map((r) => <RowView key={r.m.id} r={r} q={q} day={day} />)}
          </>
        )}
      </Card>

      <P muted>{t("bmNotes")}</P>
      <P muted>{t("bmLeftOut", { n: data.left_out_outliers.length })}</P>
      <Text style={{ color: C.green, fontSize: 15 }} onPress={() => Linking.openURL(data.costs.freight_source)}>{t("sourceLink")}</Text>
      {data.markets.some((m) => m.is_synthetic) ? <Banner tone="sample" text={t("sampleData")} /> : null}
      <Banner tone="info" text={t("decisionSupport")} />
    </>
  );
}

function RowView({ r, q, day }: { r: Ranked; q: number; day: number }) {
  const { t, lang, price } = useSession();
  return (
    <View style={{ borderTopWidth: 1, borderColor: C.line, paddingTop: 8, gap: 2, backgroundColor: r.origin ? C.greenSoft : undefined }}>
      <Text style={{ fontSize: 18, fontWeight: "700", color: C.ink }}>
        {marketName(r.m, lang)}{r.origin ? ` · ${t("bmYourMarket")}` : ""}: {price(r.net)}
      </Text>
      <Text style={{ fontSize: 15, color: C.muted }}>
        {marketPlace(r)} · {t("bmRowKm", { km: r.km, tr: price(r.transport) })} · {t("bmPrice", { p: price(r.price) })}
        {day === 0 ? ` (${r.m.today.date})` : ""}
      </Text>
      {!r.origin ? <Text style={{ fontSize: 14, color: sizeOf(r.m, Math.max(q, 1)) === "big" ? C.muted : C.ink }}>{sizeText(r, q, t)}</Text> : null}
      {q > 0 ? <Text style={{ fontSize: 15, color: C.ink }}>{t("bmTotal", { v: rupees(r.net * q) })}</Text> : null}
      {day > 0 && r.netLo != null ? <Text style={{ fontSize: 15, color: C.muted }}>{t("likelyRange", { lo: price(r.netLo, true), hi: price(r.netHi) })}</Text> : null}
      {r.model === "persistence" ? <Text style={{ fontSize: 14, color: C.muted }}>{t("bmNoChange")}</Text> : null}
    </View>
  );
}

function marketPlace(r: Ranked) {
  return `${r.m.district}, ${r.m.state_name}`;
}

function sizeText(r: Ranked, q: number, t: ReturnType<typeof useSession>["t"]) {
  const s = sizeOf(r.m, Math.max(q, 1));
  return s === "unknown" ? t("bmSizeUnknown") : t(s === "big" ? "bmSizeBig" : "bmSizeSmall", { t: r.m.arrivals_t_per_day ?? 0 });
}
