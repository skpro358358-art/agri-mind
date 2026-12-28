// Market detail: price & arrival history (1M / 1Y / 10Y), forecast fan chart, drivers, summary.
import { router, Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Text, useWindowDimensions, View } from "react-native";

import { FanChart, PriceChart } from "@/components/charts";
import { VarietyCard } from "@/components/Varieties";
import { cropName, CropPicker, useCommodities } from "@/components/CropPicker";
import { HttpError } from "@/lib/cache";
import { Banner, BigButton, C, Card, Chip, DIR_COLOR, ErrorBox, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { bandsInUnit, dayMonth, DIRECTION_ARROW, pointsInUnit, toggleSubscription, type Unit } from "@/lib/format";
import type { Key } from "@/lib/i18n";
import { marketName, useSession } from "@/lib/session";
import type { Range, Trust } from "@/lib/types";

const RANGES: Range[] = ["1M", "1Y", "10Y"];

/** "Add to my markets" / "Remove": on the device for guests, on the account when signed in. */
function FollowButton({ mid }: { mid: number }) {
  const { t, crop, guest, pendingMarkets, setPendingMarkets } = useSession();
  const me = useAsync(() => (guest ? Promise.resolve(null) : api.me().then((r) => r.data)), [guest]);
  const [busy, setBusy] = useState(false);
  const following = guest ? pendingMarkets.includes(mid)
    : !!me.data?.subscriptions.some((s) => s.market_id === mid && s.commodity === crop);
  if (!guest && !me.data) return null;
  const toggle = async () => {
    setBusy(true);
    try {
      if (guest) {
        setPendingMarkets(following ? pendingMarkets.filter((x) => x !== mid) : [...pendingMarkets, mid].slice(0, 20));
      } else if (me.data) {
        await api.putSubscriptions(toggleSubscription(me.data.subscriptions, mid, crop));
        me.reload();
      }
    } finally {
      setBusy(false);
    }
  };
  return <BigButton kind={following ? "secondary" : "primary"} disabled={busy}
    label={following ? t("removeFromMyMarkets") : t("addToMyMarkets")} onPress={toggle} />;
}

/** How much to trust one price forecast: past error here vs "no change", how often the range held, warnings. */
function TrustPanel({ tr }: { tr: Trust }) {
  const { t } = useSession();
  return (
    <View style={{ backgroundColor: C.bg, borderRadius: 10, padding: 10, gap: 4 }}>
      <Text style={{ fontSize: 17, fontWeight: "700", color: C.ink }}>{t("trustTitle")}</Text>
      {!tr.measured ? <P muted>{t("trustNotMeasured")}</P> : (
        <>
          {tr.served === "no_change" ? <P>{t("trustNoChange")}</P> : null}
          {tr.error_pct != null ? <P>{t("trustError", { e: tr.error_pct, n: tr.error_no_change_pct ?? "–" })}</P> : null}
          {tr.range_held_pct != null ? <P muted>{t("trustRange", { r: Math.round(tr.range_held_pct) })}</P> : null}
        </>
      )}
      {tr.big_move ? <Banner text={t("trustBigMove")} /> : null}
    </View>
  );
}

export default function MarketDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const mid = Number(id);
  const { t, lang, crop, price, unit, per } = useSession();
  const { width } = useWindowDimensions();
  const chartW = Math.min(width, 720) - 64;
  const [range, setRange] = useState<Range>("1M");
  const comms = useCommodities();
  const prices = useAsync(() => api.prices(mid, range, crop), [mid, range, crop]);
  const fc = useAsync(() => api.forecast(mid, lang, crop), [mid, lang, crop]);
  const p = prices.data?.data;
  const f = fc.data?.data;
  const missing = prices.error instanceof HttpError && prices.error.status === 404;
  // the market's name from another crop when this crop is not reported here
  const other = useAsync(async () => {
    if (!missing) return null;
    for (const c of ["onion", "tomato", "potato", "garlic"].filter((c) => c !== crop)) {
      try { return (await api.prices(mid, "1M", c)).data.market; } catch { /* next crop */ }
    }
    return null;
  }, [missing, mid, crop]);

  return (
    <Screen>
      <Stack.Screen options={{ title: p ? marketName(p.market, lang) : other.data ? marketName(other.data, lang) : "" }} />
      <CropPicker logo />
      <FollowButton mid={mid} />
      <Card>
        <H2>{t("priceHistory")}</H2>
        <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
          {RANGES.map((r) => <Chip key={r} label={t(`range_${r}` as Key)} selected={range === r} onPress={() => setRange(r)} />)}
        </View>
        {prices.loading && !p ? <Loading /> : missing ? (
          <>
            <P>{t("noCropHere", { crop: cropName(comms.data?.find((c) => c.code === crop), crop, lang) })}</P>
            <P muted>{t("noCropHereHint")}</P>
          </>
        ) : prices.error || !p ? <ErrorBox onRetry={prices.reload} error={prices.error} /> : (
          <>
            {prices.data?.offline ? <Banner text={t("offline", { time: new Date(prices.data.savedAt).toLocaleString() })} /> : null}
            <PriceChart points={pointsInUnit(p.points, unit as Unit)} width={chartW} label={`${t("priceHistory")} (${per})`} lang={lang} />
            <P muted>{t("arrivals")} ▮ · {t("mainYardMissing")}</P>
            <P muted>{t("sourceLine", { src: "MSAMB, Agmarknet (data.gov.in)", date: p.points.length ? dayMonth(p.points[p.points.length - 1].date, lang) : "–" })}</P>
            {p.is_synthetic ? <Banner tone="sample" text={t("sampleData")} /> : null}
          </>
        )}
      </Card>
      <VarietyCard mid={mid} />
      <Card>
        <H2>{t("forecastTitle")}</H2>
        <Text onPress={() => router.push("/accuracy")} accessibilityRole="link"
          style={{ fontSize: 17, color: C.green, fontWeight: "700", textDecorationLine: "underline" }}>{t("accuracyLink")}</Text>
        {fc.loading && !fc.data ? <Loading /> : !f ? <P muted>{t("noForecast")}</P> : (
          <>
            {p ? <FanChart history={pointsInUnit(p.points, unit as Unit)} forecast={bandsInUnit(f.price, unit as Unit)} issueDate={f.issue_date} width={chartW} legend={t("chartLegend")} lang={lang} /> : null}
            {f.price.map((x) => (
              <View key={x.horizon_days} style={{ borderTopWidth: 1, borderColor: C.line, paddingTop: 10, gap: 4 }}>
                <Text style={{ fontSize: 20, fontWeight: "800", color: C.ink }}>
                  {t("inDays", { n: x.horizon_days })}: {price(x.p50)}
                </Text>
                <P muted>{t("likelyRange", { lo: price(x.p10, true), hi: price(x.p90) })}</P>
                <Text style={{ fontSize: 18, fontWeight: "700", color: DIR_COLOR[x.direction] }}>
                  {DIRECTION_ARROW[x.direction]} {t(`dir_${x.direction}` as Key)} · {t("confidence", { n: Math.round(x.confidence * 100) })}
                </Text>
                {x.prob_up != null && x.prob_down != null ? (
                  <P>{t("chanceRiseFall", { up: Math.round(x.prob_up * 100), down: Math.round(x.prob_down * 100) })}</P>
                ) : null}
                {x.horizon_days >= 60 ? <P muted>{t("longRangeNote")}</P> : null}
                {x.low_confidence ? <Banner text={t("lowConfidence")} /> : null}
                {x.drivers.length ? (
                  <View style={{ gap: 4 }}>
                    <P muted>{t("drivers")}:</P>
                    {x.drivers.map((d) => (
                      <View key={d.key} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                        <View style={{ width: Math.min(120, Math.abs(d.impact_pct) * 10), height: 14, borderRadius: 7,
                                       backgroundColor: d.impact_pct >= 0 ? C.up : C.down }} />
                        <Text style={{ fontSize: 17, color: C.ink }}>
                          {t(`driver_${d.key}` as Key)} ({d.impact_pct > 0 ? "+" : ""}{Math.round(d.impact_pct)}%)
                        </Text>
                      </View>
                    ))}
                  </View>
                ) : null}
                {x.summary ? <P>{x.summary}</P> : null}
                {x.trust ? <TrustPanel tr={x.trust} /> : null}
              </View>
            ))}
            {f.is_synthetic ? <Banner tone="sample" text={t("sampleData")} /> : null}
            <P muted>{t("disclaimer")}</P>
          </>
        )}
      </Card>
    </Screen>
  );
}
