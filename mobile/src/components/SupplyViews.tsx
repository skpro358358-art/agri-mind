// Phase 2 views on the Supply tab: rain against normal and 16-day warnings for onion districts, the onion
// supply-demand balance (each line marked official or estimate), and cold-storage capacity by state.
import { StyleSheet, Text, View } from "react-native";

import { C, Card, ErrorBox, H2, Loading, P, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { BalanceLine, RainCategory, RainWindow } from "@/lib/types";

const fmt = (n: number | null | undefined, d = 1) => (n == null ? "–" : n.toLocaleString("en-IN", { maximumFractionDigits: d }));

const CAT_COLOR: Record<RainCategory, string> = {
  large_excess: "#1F5FA8", excess: "#3C7DC4", normal: C.green, deficient: C.warn, large_deficient: C.down,
  no_rain: C.down, dry_season: C.muted, no_normal: C.muted,
};

function useLoad<T>(f: () => Promise<{ data: T }>, deps: unknown[] = []) {
  const r = useAsync(() => f().then((x) => x.data), deps);
  const none = r.error instanceof HttpError && r.error.status === 404;
  return { ...r, none };
}

export function WeatherView() {
  const { t, lang } = useSession();
  const w = useLoad(() => api.weather("MH"));
  if (w.loading && !w.data) return <Loading />;
  if (w.none) return <Card><P>{t("noWeather")}</P></Card>;
  if (w.error || !w.data) return <ErrorBox onRetry={w.reload} error={w.error} />;
  const d = w.data;
  const dates = (xs: string[]) => xs.map((x) => dayMonth(x, lang)).join(", ");

  const Rain = ({ label, r }: { label: string; r: RainWindow }) => (
    <View style={s.rainRow}>
      <Text style={s.rainLabel}>{label}</Text>
      <Text style={s.mid}>{fmt(r.rain_mm)} mm</Text>
      <View style={{ alignItems: "flex-end", minWidth: 130 }}>
        <Text style={[s.cat, { color: CAT_COLOR[r.category] }]}>
          {t(`cat_${r.category}`)}{r.departure_pct != null ? ` (${pct(r.departure_pct, 0)})` : ""}
        </Text>
        {r.normal_mm != null ? <Text style={s.small}>{t("normalMm", { n: fmt(r.normal_mm) })}</Text> : null}
        {r.days && r.days_with_data != null && r.days_with_data < r.days
          ? <Text style={s.small}>{t("daysWithData", { n: r.days_with_data, d: r.days })}</Text> : null}
      </View>
    </View>
  );

  return (
    <>
      <P muted>{t("weatherIntro", { date: dayMonth(d.observed_to, lang) })}</P>
      {d.districts.map((x) => {
        const f = x.forecast;
        const warn = f.heavy_rain_days.length || f.very_hot_days.length;
        return (
          <Card key={x.district}>
            <H2>{x.district}</H2>
            <Text style={s.small}>{x.points.join(", ")}</Text>
            <Rain label={t("rainLast7")} r={x.last_7_days} />
            <Rain label={t("rainLast30")} r={x.last_30_days} />
            <Rain label={t("rainSeason")} r={x.season} />
            <View style={[s.fc, { backgroundColor: warn ? C.warnSoft : C.greenSoft }]}>
              <Text style={s.fcTitle}>{t("nextDays", { n: f.days })}</Text>
              <Text style={s.fcText}>{t("forecastRain", { mm: fmt(f.rain_mm), d: f.rainy_days })}
                {f.max_temp_c != null ? ` · ${t("maxTemp", { c: fmt(f.max_temp_c, 0) })}` : ""}</Text>
              {f.heavy_rain_days.length ? <Text style={[s.fcText, { color: C.down }]}>
                {t("heavyRainOn", { mm: d.thresholds.heavy_rain_mm, dates: dates(f.heavy_rain_days) })}</Text> : null}
              {f.very_hot_days.length ? <Text style={[s.fcText, { color: C.down }]}>
                {t("veryHotOn", { c: d.thresholds.very_hot_c, dates: dates(f.very_hot_days) })}</Text> : null}
              {!warn ? <Text style={s.fcText}>{t("noWarnings")}</Text> : null}
            </View>
          </Card>
        );
      })}
      <P muted>{t("weatherSource")}{d.forecast_issued ? ` · ${t("forecastFrom", { date: dayMonth(d.forecast_issued, lang) })}` : ""}</P>
    </>
  );
}

export function BalanceView() {
  const { t } = useSession();
  const b = useLoad(() => api.onionBalance());
  if (b.loading && !b.data) return <Loading />;
  if (b.none) return <Card><P>{t("noEstimates")}</P></Card>;
  if (b.error || !b.data) return <ErrorBox onRetry={b.reload} error={b.error} />;
  const years = [...b.data.years].reverse();
  const status = (l: BalanceLine) =>
    l.status === "partial" ? t("st_partial", { n: l.months ?? 0 }) : t(`st_${l.status}`);
  return (
    <>
      {years.map((y, i) => (
        <Card key={y.crop_year}>
          <H2>{t("balanceIntro", { year: y.crop_year })}</H2>
          {y.lines.map((l) => (
            <View key={l.key} style={[s.balRow, l.key === "other" && s.balTotal]}>
              <View style={{ flex: 1 }}>
                <Text style={s.balName}>{l.key === "production" ? "" : l.key === "other" ? "= " : "− "}{t(`bal_${l.key}`)}</Text>
                <Text style={[s.small, { color: l.status === "verified" ? C.green : l.status === "residual" ? C.ink : C.warn }]}>
                  {status(l)}
                </Text>
              </View>
              <Text style={s.mid}>{fmt(l.lakh_t, 2)}</Text>
            </View>
          ))}
          {y.cover_ratio != null ? (
            <P muted>{t("coverRatio", { avail: fmt(y.available_after_exports_losses), x: fmt(y.cover_ratio, 2) })}</P>
          ) : null}
          {i === 0 ? <P muted>{t("balanceNote")}</P> : null}
        </Card>
      ))}
      <P muted>{t("balanceSources")}</P>
    </>
  );
}

export function StorageView() {
  const { t } = useSession();
  const c = useLoad(() => api.coldStorage());
  if (c.loading && !c.data) return <Loading />;
  if (c.none) return <Card><P>{t("noEstimates")}</P></Card>;
  if (c.error || !c.data) return <ErrorBox onRetry={c.reload} error={c.error} />;
  const d = c.data;
  return (
    <>
      <Card>
        <H2>{t("storageIntro", { year: d.year })}</H2>
        <View style={{ flexDirection: "row", alignItems: "baseline", gap: 8 }}>
          <Text style={s.big}>{fmt(d.india_lakh_t)}</Text><Text style={s.small}>{t("lakhTonnes")}</Text>
        </View>
        <P muted>{d.india_history.map((h) => `${h.year}: ${fmt(h.capacity_lakh_t)}`).join(" · ")}</P>
        <P muted>{t("storageNote")}</P>
      </Card>
      <Card>
        <H2>{t("byState")}</H2>
        {d.states.map((x) => (
          <View key={x.geo} style={s.balRow}>
            <Text style={[s.balName, { flex: 1 }]}>{x.name}</Text>
            <Text style={s.mid}>{fmt(x.capacity_lakh_t, 2)}</Text>
            <Text style={[s.small, { width: 70, textAlign: "right", color: (x.change_pct ?? 0) >= 0 ? C.up : C.down }]}>
              {x.change_pct != null ? pct(x.change_pct, 0) : ""}
            </Text>
          </View>
        ))}
        <P muted>{t("lakhTonnes")} · {t("changeSince", { year: d.since })}</P>
      </Card>
      <P muted>{t("storageSource")}</P>
    </>
  );
}

const s = StyleSheet.create({
  rainRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line },
  rainLabel: { flex: 1, fontSize: 16, color: C.ink },
  mid: { fontSize: 17, color: C.ink, fontWeight: "700" },
  cat: { fontSize: 15, fontWeight: "700" },
  small: { fontSize: 14, color: C.muted },
  big: { fontSize: 34, fontWeight: "800", color: C.ink },
  fc: { borderRadius: 10, padding: 10, marginTop: 10, gap: 4 },
  fcTitle: { fontSize: 16, fontWeight: "800", color: C.ink },
  fcText: { fontSize: 15, color: C.ink },
  balRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line },
  balTotal: { borderBottomWidth: 0, borderTopWidth: 2, borderColor: C.ink },
  balName: { fontSize: 17, color: C.ink },
});
