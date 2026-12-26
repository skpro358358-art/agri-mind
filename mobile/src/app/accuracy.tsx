// Forecast accuracy: how the forecasts did on past prices (walk-forward backtest) and since they went live,
// by horizon and by market, always next to the "no change" benchmark.
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { C, Card, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Accuracy, AccuracyRow } from "@/lib/types";

const METHOD: Record<string, string> = {
  persistence: "No change", seasonal_naive: "Last year's pattern", lightgbm: "LightGBM", xgboost: "XGBoost",
  catboost: "CatBoost", ensemble: "Ensemble (LightGBM + XGBoost + CatBoost)",
};

export default function AccuracyScreen() {
  const { t, crop, lang } = useSession();
  const data = useAsync(() => api.accuracy(crop).then((r) => r.data), [crop]);
  const none = data.error instanceof HttpError && data.error.status === 404;
  return (
    <Screen>
      <H1>{t("accuracyTitle")}</H1>
      <CropPicker />
      {data.loading && !data.data ? <Loading /> : none ? <Card><P>{t("noForecast")}</P></Card>
        : data.error || !data.data ? <ErrorBox onRetry={data.reload} error={data.error} /> : <Body d={data.data} />}
      <P muted>{t("accuracyNote")}</P>
    </Screen>
  );

  function Row({ r, label, method }: { r: AccuracyRow; label: string; method?: string }) {
    const better = r.MAPE != null && r.MAPE_no_change != null && r.MAPE < r.MAPE_no_change;
    return (
      <View style={s.row}>
        <Text style={s.h}>{label}</Text>
        <Text style={[s.v, { color: better ? C.up : C.ink }]}>
          {t("accRow", { e: r.MAPE ?? "–", n: r.MAPE_no_change ?? "–" })}
        </Text>
        <Text style={s.muted}>{t("accDetail", { c: r.coverage_80 ?? "–", d: r.direction_acc ?? "–" })}</Text>
        {method ? <Text style={s.muted}>{t("methodLabel", { m: METHOD[method] ?? method })}</Text> : null}
      </View>
    );
  }

  function Body({ d }: { d: Accuracy }) {
    const marketH = d.live.by_market.some((m) => m.horizon === 7) ? 7 : d.live.by_market[0]?.horizon;
    return (
      <>
        {d.backtest ? (
          <Card>
            <H2>{t("backtestTitle")}</H2>
            {d.backtest.by_horizon.map((r) => <Row key={r.horizon} r={r} label={t("inDays", { n: r.horizon })} method={r.champion} />)}
            <P muted>{t("updatedOn", { date: dayMonth(d.backtest.updated, lang) })}</P>
          </Card>
        ) : null}
        <Card>
          <H2>{t("liveTitle", { d: d.days })}</H2>
          {d.live.scored ? (
            <>
              {d.live.by_horizon.map((r) => <Row key={r.horizon} r={r} label={`${t("inDays", { n: r.horizon })} · ${t("scoredN", { n: r.n })}`} />)}
            </>
          ) : <P>{t("noLiveYet")}</P>}
        </Card>
        {marketH ? (
          <Card>
            <H2>{t("byMarketTitle", { h: marketH })}</H2>
            {d.live.by_market.filter((m) => m.horizon === marketH).map((m) => (
              <Row key={m.market_id} r={m} label={`${m.market} · ${t("scoredN", { n: m.n })}`} />
            ))}
          </Card>
        ) : null}
      </>
    );
  }
}

const s = StyleSheet.create({
  row: { borderTopWidth: 1, borderColor: C.line, paddingTop: 10, gap: 2 },
  h: { fontSize: 18, fontWeight: "800", color: C.ink },
  v: { fontSize: 17, fontWeight: "700" },
  muted: { fontSize: 15, color: C.muted },
});
