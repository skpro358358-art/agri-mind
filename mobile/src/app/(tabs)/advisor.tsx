// Sell or hold: best mandi + best day within 28 days, after transport cost and storage loss. Decision support only.
import { useEffect, useState } from "react";
import { Text, TextInput, View } from "react-native";

import { BestMarketView } from "@/components/BestMarket";
import { CropPicker, useCommodities } from "@/components/CropPicker";
import { CostsCard, MarketPicker } from "@/components/WorldViews";
import { Banner, BigButton, C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, SignInCard, useAsync } from "@/components/ui";
import { api, LOGIN_ENABLED } from "@/lib/api";
import { rupees, uniqueMarkets } from "@/lib/format";
import { marketName, useSession } from "@/lib/session";
import { transportRsPerQtl } from "@/lib/transport";
import type { AdvisorResult } from "@/lib/types";

const num = { fontSize: 20, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff", minWidth: 110 };

export default function Advisor() {
  const { t, lang, crop, guest, pendingMarkets } = useSession();
  const me = useAsync(async () => {
    if (!guest) return (await api.me()).data;
    // no account: compare the markets chosen on this device (names from the market list)
    const all = (await api.markets("", "MH", 500)).data;
    return { subscriptions: all.filter((m) => pendingMarkets.includes(m.id)).map((m) => ({ commodity: crop, market_id: m.id, market: m.name, names: m.names })) };
  }, [guest, pendingMarkets.join(",")]);
  const crops = useCommodities();
  const allMarkets = useAsync(() => api.markets("", "MH", 1000).then((r) => r.data), []);
  const [from, setFrom] = useState<number | null>(null);
  const info = crops.data?.find((c) => c.code === crop);
  const [qty, setQty] = useState("50");
  const [loss, setLoss] = useState("1");
  const [transport, setTransport] = useState<Record<number, string>>({});
  const [res, setRes] = useState<AdvisorResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);
  const [mode, setMode] = useState<"best" | "mine">("best");
  useEffect(() => {          // each crop has its own storage loss (tomato rots fast); reset when the crop changes
    if (info) setLoss(String(info.storage_loss_pct_week));
    setRes(null);
  }, [info, crop]);
  const subs = uniqueMarkets(me.data?.subscriptions ?? []);
  const geo = new Map((allMarkets.data ?? []).map((m) => [m.id, m]));
  const origin = from != null ? geo.get(from) : undefined;
  const estimate = (id: number) => (origin && geo.get(id) ? transportRsPerQtl(origin, geo.get(id)!) : null);
  const estimates = subs.map((x) => [x.market_id, estimate(x.market_id)] as const).filter(([, v]) => v != null);

  const run = async () => {
    if (!me.data) return;
    setBusy(true);
    setErr(false);
    try {
      const tr = Object.fromEntries(subs.map((s) => [s.market_id, Number(transport[s.market_id] || 0)]));
      setRes(await api.advisor(Number(qty) || 1, Number(loss) || 0, tr, lang, crop));
    } catch {
      setErr(true);
    } finally {
      setBusy(false);
    }
  };
  const when = (h: number) => (h === 0 ? t("whenToday") : t("inDays", { n: h }));

  return (
    <Screen>
      <H1>{t("advisor")}</H1>
      <CropPicker />
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Chip label={t("bmModeBest")} selected={mode === "best"} onPress={() => setMode("best")} />
        <Chip label={t("bmModeMine")} selected={mode === "mine"} onPress={() => setMode("mine")} />
      </View>
      {mode === "best" ? <BestMarketView /> : null}
      {mode === "best" ? null : guest && LOGIN_ENABLED ? <SignInCard /> : me.loading && !me.data ? <Loading /> : me.error || !me.data ? <ErrorBox onRetry={me.reload} error={me.error} /> : (
        <Card>
          <P>{t("quantity")}</P>
          <TextInput style={num} keyboardType="decimal-pad" value={qty} onChangeText={setQty} accessibilityLabel={t("quantity")} />
          <P>{t("storageLoss")}</P>
          <TextInput style={num} keyboardType="decimal-pad" value={loss} onChangeText={setLoss} accessibilityLabel={t("storageLoss")} />
          {subs.length ? <MarketPicker markets={allMarkets.data ?? []} value={from} onChange={setFrom} /> : null}
          {subs.map((s) => (
            <View key={s.market_id} style={{ gap: 6 }}>
              <P>{t("transport", { market: marketName({ name: s.market, names: s.names }, lang) })}</P>
              <TextInput style={num} keyboardType="decimal-pad" value={transport[s.market_id] ?? ""} placeholder="0"
                onChangeText={(v) => setTransport({ ...transport, [s.market_id]: v })} accessibilityLabel={t("transport", { market: marketName({ name: s.market, names: s.names }, lang) })} />
              {estimate(s.market_id) != null ? <P muted>{t("transportEst", { v: rupees(estimate(s.market_id)!) })}</P> : null}
            </View>
          ))}
          {estimates.length ? (
            <>
              <BigButton label={t("useEstimates")} onPress={() => setTransport({ ...transport,
                ...Object.fromEntries(estimates.map(([id, v]) => [id, String(v)])) })} />
              <P muted>{t("transportNote")}</P>
            </>
          ) : null}
          <BigButton label={t("compare")} onPress={run} disabled={busy} />
        </Card>
      )}
      {mode === "mine" && err ? <ErrorBox onRetry={run} /> : null}
      {mode === "mine" ? <CostsCard /> : null}
      {mode === "mine" && res ? (
        <Card>
          <H2>{t("bestOption")}</H2>
          <Text style={{ fontSize: 24, fontWeight: "800", color: C.green }}>
            {res.best.market} · {when(res.best.horizon_days)}: {rupees(res.best.p50)}{t("perQtl")}
          </Text>
          <P>{res.extra_vs_selling_today_rs && res.extra_vs_selling_today_rs > 0
            ? t("extraVsToday", { amount: rupees(res.extra_vs_selling_today_rs) }) : t("noExtra")}</P>
          {res.options.map((o, i) => (
            <View key={i} style={{ borderTopWidth: 1, borderColor: C.line, paddingTop: 8 }}>
              <Text style={{ fontSize: 18, fontWeight: "700", color: C.ink }}>{o.market} · {when(o.horizon_days)}: {rupees(o.p50)}</Text>
              {o.horizon_days > 0 ? <P muted>{t("likelyRange", { lo: rupees(o.p10), hi: rupees(o.p90) })}</P> : null}
            </View>
          ))}
          {res.is_synthetic ? <Banner tone="sample" text={t("sampleData")} /> : null}
          <Banner tone="info" text={t("decisionSupport")} />
        </Card>
      ) : null}
    </Screen>
  );
}
