// Colourful dashboard: today's all-India picture for the chosen crop, from the published daily files only.
import { useWindowDimensions, View } from "react-native";

import { PriceChart } from "@/components/charts";
import { cropName, CropPicker, useCommodities } from "@/components/CropPicker";
import { BarList, ChangeBars, Key, Tile, Tiles } from "@/components/Dashboard";
import { Banner, Card, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { cropColor, TYPE_COLOR } from "@/lib/colors";
import { summarize } from "@/lib/dashboard";
import { dayMonth, monthYear, pointsInUnit, qty, usd } from "@/lib/format";
import type { Key as I18nKey } from "@/lib/i18n";
import { marketName, useSession } from "@/lib/session";
import type { BestMarketSnapshot } from "@/lib/types";

export default function Dashboard() {
  const { t, lang, crop, price, unit, per } = useSession();
  const { width } = useWindowDimensions();
  const chartW = Math.min(width, 720) - 64;
  const comms = useCommodities();
  const codes = (comms.data ?? []).map((c) => c.code);
  const snaps = useAsync(async () => {
    const res = await Promise.allSettled((codes.length ? codes : [crop]).map((c) => api.bestMarket(c)));
    return Object.fromEntries((codes.length ? codes : [crop]).map((c, i) => {
      const r = res[i];
      return [c, r.status === "fulfilled" ? r.value.data : null];
    })) as Record<string, BestMarketSnapshot | null>;
  }, [codes.join(","), crop]);
  const snap = snaps.data?.[crop] ?? null;
  const sum = snap ? summarize(snap) : null;
  const busiest = sum?.busiest ?? null;
  const trend = useAsync(() => (busiest ? api.prices(busiest.id, "1Y", crop).then((r) => r.data) : Promise.resolve(null)),
    [busiest?.id, crop]);
  const exp = useAsync(() => api.exports(crop).then((r) => r.data).catch(() => null), [crop]);
  const color = cropColor(crop);
  const name = cropName(comms.data?.find((c) => c.code === crop), crop, lang);

  const crops = codes.map((c) => ({ c, s: snaps.data?.[c] ? summarize(snaps.data[c]!) : null }))
    .filter((x) => x.s?.median != null);
  const dests = (exp.data?.destinations ?? []).slice(0, 6);

  return (
    <Screen>
      <H1>{t("dashTitle")}</H1>
      <CropPicker />
      {snaps.loading && !snaps.data ? <Loading /> : snaps.error ? <ErrorBox onRetry={snaps.reload} error={snaps.error} /> : !sum ? (
        <Card><P>{t("dashNone")}</P></Card>
      ) : (
        <>
          <P muted>{t("dashAsOf", { date: dayMonth(sum.asOf, lang), n: sum.markets })}</P>
          <Tiles>
            <Tile color={color} label={t("dashMedian", { crop: name })} value={price(sum.median)} />
            <Tile color={color} label={t("dashMarkets")} value={String(sum.markets)} sub={t("dashStatesN", { n: sum.states.length })} />
            {sum.high ? <Tile color="#0F7B3F" label={`▲ ${t("dashHigh")}`} value={price(sum.high.today.price)}
              sub={`${marketName(sum.high, lang)}, ${sum.high.state_name}`} /> : null}
            {sum.low ? <Tile color="#B3261E" label={`▼ ${t("dashLow")}`} value={price(sum.low.today.price)}
              sub={`${marketName(sum.low, lang)}, ${sum.low.state_name}`} /> : null}
          </Tiles>

          {crops.length > 1 ? (
            <Card>
              <H2>{t("dashCrops")}</H2>
              <BarList rows={crops.map(({ c, s }) => ({
                key: c, label: cropName(comms.data?.find((x) => x.code === c), c, lang), value: s!.median!, valueText: price(s!.median),
                fill: cropColor(c), sub: t("dashMarketsN", { n: s!.markets }) }))} />
            </Card>
          ) : null}

          {crop === "onion" && sum.types.length ? (
            <Card>
              <H2>{t("dashTypes")}</H2>
              <Key items={sum.types.map((x) => ({ label: t(`type_${x.type}` as I18nKey), ...TYPE_COLOR[x.type] }))} />
              <BarList rows={sum.types.map((x) => ({
                key: x.type, label: t(`type_${x.type}` as I18nKey), value: x.median, valueText: price(x.median),
                fill: TYPE_COLOR[x.type].fill, stroke: TYPE_COLOR[x.type].stroke, sub: t("dashMarketsN", { n: x.markets }) }))} />
              {sum.types.some((x) => x.type === "unstated") ? <P muted>{t("vtUnstatedNote")}</P> : null}
            </Card>
          ) : null}

          {busiest && trend.data ? (
            <Card>
              <H2>{t("dashTrend", { market: `${marketName(busiest, lang)}, ${busiest.state_name}` })}</H2>
              <P muted>{t("dashTrendSub", { unit: per })}</P>
              <PriceChart points={pointsInUnit(trend.data.points, unit)}
                width={chartW} label={t("dashTrend", { market: marketName(busiest, lang) })} lang={lang} color={color} />
            </Card>
          ) : null}

          {sum.change.length ? (
            <Card>
              <H2>{t("dashChange")}</H2>
              <ChangeBars rows={sum.change.map((c) => ({
                key: String(c.day), label: t("bmDay", { n: c.day }), pct: c.pct,
                word: t(Math.abs(c.pct) < 0.5 ? "dir_STABLE" : c.pct > 0 ? "dir_UP" : "dir_DOWN"),
                sub: t("dashChangeSub", { n: c.markets, up: c.up, down: c.down }) }))} />
              <P muted>{t("dashChangeNote")}</P>
            </Card>
          ) : null}

          <Card>
            <H2>{t("dashStates")}</H2>
            <BarList rows={sum.states.map((x) => ({
              key: x.state, label: x.name, value: x.median, valueText: price(x.median), fill: color,
              sub: t("dashMarketsN", { n: x.markets }) }))} />
          </Card>

          {dests.length && exp.data?.period ? (
            <Card>
              <H2>{t("dashExports")}</H2>
              <P muted>{monthYear(exp.data.period.from, lang)} – {monthYear(exp.data.period.to, lang)}</P>
              <BarList rows={dests.map((d) => ({
                key: d.iso3, label: d.name, value: d.qty_t, valueText: t("tonnes", { n: qty(d.qty_t) }), fill: color,
                sub: d.unit_value_usd_t ? `${usd(d.unit_value_usd_t)}/t` : undefined }))} />
            </Card>
          ) : null}

          <View style={{ gap: 6 }}>
            <P muted>{t("dashNote")}</P>
            <P muted>{t("sourceLine", { src: "MSAMB, Agmarknet (data.gov.in), UN Comtrade", date: dayMonth(sum.asOf, lang) })}</P>
            {snap?.markets.some((m) => m.is_synthetic) ? <Banner tone="sample" text={t("sampleData")} /> : null}
          </View>
        </>
      )}
    </Screen>
  );
}
