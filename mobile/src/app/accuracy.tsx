// Forecast accuracy: how the forecasts did on past prices (walk-forward backtest) and since they went live,
// by horizon and by market, always next to the "no change" benchmark.
import { StyleSheet, Text, View } from "react-native";

import { CropPicker } from "@/components/CropPicker";
import { C, Card, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Accuracy, AccuracyRow, RuleResult } from "@/lib/types";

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

  function Row({ r, label, method, rule }: { r: AccuracyRow; label: string; method?: string; rule?: RuleResult }) {
    const better = r.MAPE != null && r.MAPE_no_change != null && r.MAPE < r.MAPE_no_change;
    return (
      <View style={s.row}>
        <Text style={s.h}>{label}</Text>
        <Text style={[s.v, { color: better ? C.up : C.ink }]}>
          {t("accRow", { e: r.MAPE ?? "–", n: r.MAPE_no_change ?? "–" })}
        </Text>
        <Text style={s.muted}>{t("accDetail", { c: r.coverage_latest ?? r.coverage_80 ?? "–", d: r.direction_acc ?? "–" })}</Text>
        {method ? <Text style={s.muted}>{t("methodLabel", { m: METHOD[method] ?? method })}</Text> : null}
        {rule && rule.gain_pct != null ? (
          <Text style={s.muted}>{rule.served === "baseline"
            ? t("ruleNoChange", { m: METHOD[rule.model_tested] ?? rule.model_tested, g: rule.gain_pct, lo: rule.gain_lo ?? "–", hi: rule.gain_hi ?? "–" })
            : t("ruleModel", { g: rule.gain_pct, lo: rule.gain_lo ?? "–", hi: rule.gain_hi ?? "–" })}</Text>
        ) : null}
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
            {d.backtest.by_horizon.map((r) => <Row key={r.horizon} r={r} label={t("inDays", { n: r.horizon })} method={r.champion} rule={r.rule} />)}
            <P muted>{t("updatedOn", { date: dayMonth(d.backtest.updated, lang) })}</P>
          </Card>
        ) : null}
        {d.backtest?.detail ? (
          <>
            <Card>
              <H2>{t("bigMovesTitle", { p: d.backtest.detail.big_move_pct })}</H2>
              <P muted>{t("bigMovesIntro", { p: d.backtest.detail.big_move_pct })}</P>
              {d.backtest.detail.big_moves.map((r) => (
                <View key={r.horizon} style={s.row}>
                  <Text style={s.h}>{t("inDays", { n: r.horizon })}</Text>
                  <Text style={[s.v, { color: r.WAPE != null && r.WAPE_no_change != null && r.WAPE < r.WAPE_no_change ? C.up : C.ink }]}>
                    {t("accRow", { e: r.WAPE ?? "–", n: r.WAPE_no_change ?? "–" })}
                  </Text>
                  <Text style={s.muted}>{t("bigMovesShare", { s: r.share_pct })}</Text>
                </View>
              ))}
            </Card>
            {d.backtest.detail.weak_markets.length ? (
              <Card>
                <H2>{t("weakMarketsTitle", { h: d.backtest.detail.weak_horizon })}</H2>
                <P muted>{t("weakMarketsIntro", { n: d.backtest.detail.markets_measured })}</P>
                {d.backtest.detail.weak_markets.map((m) => (
                  <View key={m.market_id} style={s.row}>
                    <Text style={s.h}>{m.market}</Text>
                    <Text style={[s.v, { color: m.WAPE_no_change != null && m.WAPE > m.WAPE_no_change ? C.down : C.ink }]}>
                      {t("accRow", { e: m.WAPE, n: m.WAPE_no_change ?? "–" })}
                    </Text>
                    {m.WAPE_no_change != null && m.WAPE > m.WAPE_no_change ? (
                      <Text style={[s.muted, { color: C.down }]}>{t("worseThanNoChange")}{m.served === "no_change" ? " " + t("weakServedNoChange") : ""}</Text>
                    ) : null}
                  </View>
                ))}
              </Card>
            ) : null}
          </>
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
