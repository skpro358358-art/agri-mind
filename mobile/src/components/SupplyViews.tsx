// Phase 2 views on the Supply tab: rain against normal and 16-day warnings for onion districts, the onion
// supply-demand balance (each line marked official or estimate), and cold-storage capacity by state.
import { Linking, StyleSheet, Text, View } from "react-native";

import { StatePicker } from "@/components/StatePicker";
import { SatelliteMap } from "@/components/SatelliteMap";
import { C, Card, ErrorBox, H2, Loading, P, useAccent, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import { monthYear } from "@/lib/format";
import type { BalanceLine, BufferFig, BufferMonth, EwayFlow, NdviWindow, RainCategory, RainWindow } from "@/lib/types";
import { useState } from "react";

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

/** Rs crore as "₹2.86 lakh cr" (100,000 crore = 1 lakh crore) or "₹4,920 cr". */
const crore = (v: number | null | undefined) =>
  v == null ? "–" : v >= 1e5 ? `₹${(v / 1e5).toLocaleString("en-IN", { maximumFractionDigits: 2 })} lakh cr`
    : `₹${Math.round(v).toLocaleString("en-IN")} cr`;

export function EwayView() {
  const { t, lang } = useSession();
  const accent = useAccent();
  const [state, setState] = useState("MH");
  const r = useAsync(() => api.eway(state).then((x) => x.data), [state]);
  const none = r.error instanceof HttpError && r.error.status === 404;
  const d = r.data;
  const Flow = ({ label, f }: { label: string; f: EwayFlow }) => (
    <View style={s.balRow}>
      <View style={{ flex: 1 }}>
        <Text style={s.balName}>{label}</Text>
        <Text style={s.small}>{t("ewayBills", { n: (f.bills ?? 0).toLocaleString("en-IN") })}</Text>
      </View>
      <View style={{ alignItems: "flex-end" }}>
        <Text style={s.mid}>{crore(f.value_rs_cr)}</Text>
        {f.value_change_pct != null ? (
          <Text style={[s.small, { color: f.value_change_pct >= 0 ? C.up : C.down }]}>{t("ewayVsPrev", { v: pct(f.value_change_pct, 1) })}</Text>
        ) : null}
      </View>
    </View>
  );
  const max = Math.max(...(d?.months ?? []).map((m) => m.outgoing?.value_rs_cr ?? 0), 1);
  return (
    <>
      <StatePicker value={state} onChange={setState} />
      {r.loading && !d ? <Loading /> : none ? <Card><P>{t("noEway")}</P></Card>
        : r.error || !d ? <ErrorBox onRetry={r.reload} error={r.error} /> : (
        <>
          <P muted>{t("ewayIntro", { state: d.name })}</P>
          <Card>
            <H2>{monthYear(d.latest.month, lang)}</H2>
            <Flow label={t("ewayOut")} f={d.latest.outgoing} />
            <Flow label={t("ewayIn")} f={d.latest.incoming} />
            <Flow label={t("ewayWithin")} f={d.latest.within} />
            {d.outgoing_rank ? <P muted>{t("ewayRank", { n: d.outgoing_rank, of: d.states_ranked })}</P> : null}
          </Card>
          <Card>
            <H2>{t("ewayMonthly")}</H2>
            {d.months.map((m) => (
              <View key={m.month} style={s.histRow}>
                <Text style={s.histYear}>{monthYear(m.month, lang)}</Text>
                <View style={{ flex: 1, height: 16, backgroundColor: C.line, borderRadius: 4 }}>
                  <View style={{ width: `${(100 * (m.outgoing?.value_rs_cr ?? 0)) / max}%`, height: 16, borderRadius: 4, backgroundColor: accent }} />
                </View>
                <Text style={s.histVal}>{crore(m.outgoing?.value_rs_cr)}</Text>
              </View>
            ))}
          </Card>
          <P muted>{t("ewaySource", { date: monthYear(d.latest.month, lang) })}</P>
        </>
      )}
    </>
  );
}

// Sentinel-2 greenness (NDVI) around onion-belt towns against the same 10-day window in earlier years. For
// information only: not used in price forecasts until it has been checked against government crop estimates.
export function SatelliteView() {
  const { t, lang } = useSession();
  const [state, setState] = useState("MH");
  const r = useAsync(() => api.satellite(state).then((x) => x.data), [state]);
  const none = r.error instanceof HttpError && r.error.status === 404;
  const d = r.data;
  const Bar = ({ w }: { w: NdviWindow }) => (
    <View style={s.histRow}>
      <Text style={s.histYear}>{dayMonth(w.from, lang)}</Text>
      <View style={{ flex: 1, height: 16, backgroundColor: C.line, borderRadius: 4 }}>
        {w.ndvi != null ? <View style={{ width: `${Math.max(0, Math.min(1, w.ndvi)) * 100}%`, height: 16, borderRadius: 4, backgroundColor: C.green }} /> : null}
        {w.normal != null ? <View style={{ position: "absolute", left: `${Math.max(0, Math.min(1, w.normal)) * 100}%`, top: -2, width: 2, height: 20, backgroundColor: C.ink }} /> : null}
      </View>
      <Text style={s.histVal}>{w.ndvi != null ? w.ndvi.toFixed(2) : t("satCloudy")}</Text>
    </View>
  );
  return (
    <>
      <StatePicker value={state} onChange={setState} />
      {r.loading && !d ? <Loading /> : none ? <><SatelliteMap state={state} sat={null} /><Card><P>{t("noSatellite")}</P></Card></>
        : r.error || !d ? <ErrorBox onRetry={r.reload} error={r.error} /> : (
        <>
          <P muted>{t("satIntro")}</P>
          <SatelliteMap state={state} sat={d} />
          {d.districts.map((x) => (
            <Card key={x.district}>
              <H2>{x.district}</H2>
              <P muted>{x.towns.join(", ")}</P>
              <View style={s.balRow}>
                <View style={{ flex: 1 }}>
                  <Text style={s.balName}>{t("satLatest", { from: dayMonth(x.latest.from, lang), to: dayMonth(x.latest.to, lang) })}</Text>
                  <Text style={s.small}>{t("satClear", { n: x.latest.clear_pct })}</Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={s.mid}>{x.latest.ndvi.toFixed(2)}</Text>
                  {x.latest.vs_normal_pct != null ? (
                    <Text style={[s.small, { color: x.latest.vs_normal_pct >= 0 ? C.up : C.down }]}>{t("satVsNormal", { v: pct(x.latest.vs_normal_pct, 1), n: x.latest.normal_years })}</Text>
                  ) : <Text style={s.small}>{t("satNoNormal")}</Text>}
                </View>
              </View>
              {x.series.map((w) => <Bar key={w.from} w={w} />)}
              {x.water ? (
                <View style={[s.balRow, { marginTop: 8 }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.balName}>{t("satWater")}</Text>
                    <Text style={s.small}>{t("satLatest", { from: dayMonth(x.water.latest.from, lang), to: dayMonth(x.water.latest.to, lang) })}</Text>
                    {x.water.flagged.length ? (
                      <Text style={[s.small, { color: C.down }]}>{t("satWaterFlagged", { dates: x.water.flagged.map((w) => dayMonth(w.from, lang)).join(", ") })}</Text>
                    ) : null}
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    <Text style={s.mid}>{x.water.latest.water_pct.toFixed(1)}%</Text>
                    {x.water.latest.usual_pct != null ? (
                      <Text style={[s.small, { color: x.water.latest.flag ? C.down : C.muted }]}>{t("satWaterUsual", { u: x.water.latest.usual_pct.toFixed(1) })}</Text>
                    ) : <Text style={s.small}>{t("satNoNormal")}</Text>}
                  </View>
                </View>
              ) : null}
            </Card>
          ))}
          <P muted>{t("satNote")}</P>
          <P muted>{t("satSource")}</P>
        </>
      )}
    </>
  );
}

// Government onion buffer (Price Stabilisation Fund, NAFED and NCCF) by season: announced targets apart from actual
// purchases, releases as reported, and "left in the buffer" only as a labelled Agri Mind estimate.
export function BufferView() {
  const { t, lang } = useSession();
  const r = useLoad(() => api.govBuffer());
  if (r.loading && !r.data) return <Loading />;
  if (r.none) return <Card><P>{t("noBuffer")}</P></Card>;
  if (r.error || !r.data) return <ErrorBox onRetry={r.reload} error={r.error} />;
  const lakh = (v: number | null) => (v == null ? "–" : t("lakhT", { v: fmt(v / 1e5, 2) }));
  const Line = ({ label, f, value }: { label: string; f: BufferFig; value: string }) => (
    <View style={s.balRow}>
      <View style={{ flex: 1 }}>
        <Text style={s.balName}>{label}</Text>
        <Text style={s.small}>{t("bufferAsOf", { d: dayMonth(f.as_of, lang), y: f.as_of.slice(0, 4) })} · {t(`conf_${f.confidence}`)}
          {f.source_url ? <Text style={{ color: C.green }} onPress={() => Linking.openURL(f.source_url!)}> · {t("sourceLink")}</Text> : null}
        </Text>
      </View>
      <Text style={s.mid}>{value}</Text>
    </View>
  );
  return (
    <>
      <P muted>{t("bufferIntro")}</P>
      {r.data.seasons.map((x) => (
        <Card key={x.season}>
          <H2>{x.season}</H2>
          {x.target ? <Line label={t("bufferTarget")} f={x.target} value={lakh(x.target.value)} /> : null}
          {x.procured ? <Line label={t("bufferProcured")} f={x.procured} value={lakh(x.procured.value)} /> : null}
          {x.procurement_price.map((f) => <Line key={f.as_of} label={t("bufferPrice")} f={f} value={`₹${fmt(f.value, 0)}/q`} />)}
          {x.release_start ? <Line label={t("bufferReleaseStart")} f={x.release_start} value={dayMonth(x.release_start.as_of, lang)} /> : null}
          {x.retail_price.map((f) => <Line key={f.as_of} label={t("bufferRetail")} f={f} value={`₹${fmt(f.value, 0)}/kg`} />)}
          {x.released.map((f) => <Line key={f.as_of} label={t("bufferReleased")} f={f} value={lakh(f.value)} />)}
          {x.transport.map((f) => <Line key={f.as_of} label={t("bufferRail")} f={f} value={lakh(f.value)} />)}
          {x.loss ? <Line label={t("bufferLoss")} f={x.loss} value={lakh(x.loss.value)} /> : null}
          {x.left_estimate ? <Line label={t("bufferLeft")} f={x.left_estimate} value={lakh(x.left_estimate.value)} /> : null}
          {x.account && x.account.length ? <AccountTable rows={x.account} /> : null}
          {x.movements && x.movements.length ? (
            <View style={{ marginTop: 8 }}>
              <Text style={s.fcTitle}>{t("bufferMovesTitle")}</Text>
              {x.movements.map((m, i) => (
                <View key={i} style={s.balRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.balName}>{[m.origin, m.destination].filter(Boolean).join(" → ")}</Text>
                    <Text style={s.small}>{dayMonth(m.date, lang)} {m.date.slice(0, 4)} · {t(`move_${m.status}`)}
                      {m.rakes ? ` · ${t("moveRakes", { n: m.rakes })}` : ""} · {t(`conf_${m.confidence}`)}
                      <Text style={{ color: C.green }} onPress={() => Linking.openURL(m.source_url)}> · {t("sourceLink")}</Text>
                    </Text>
                  </View>
                  <Text style={s.mid}>{m.quantity_t != null ? `${fmt(m.quantity_t, 0)} t` : "–"}</Text>
                </View>
              ))}
              <Text style={s.small}>{t("bufferMovesNote")}</Text>
            </View>
          ) : null}
        </Card>
      ))}
      <P muted>{r.data.note}</P>
      {r.data.account_note ? <P muted>{r.data.account_note}</P> : null}
    </>
  );
}

/** Monthly government stock balance: only months where a reported figure changed, plus the newest month. */
function AccountTable({ rows }: { rows: BufferMonth[] }) {
  const { t } = useSession();
  const keep = rows.filter((m, i) => i === 0 || i === rows.length - 1 || m.procured !== rows[i - 1].procured
    || m.released !== rows[i - 1].released || m.lost !== rows[i - 1].lost);
  const last = rows[rows.length - 1];
  return (
    <View style={{ marginTop: 8 }}>
      <Text style={s.fcTitle}>{t("bufferAccountTitle")}</Text>
      {keep.map((m) => (
        <View key={m.month} style={s.histRow}>
          <Text style={s.histYear}>{m.month}</Text>
          <Text style={[s.small, { flex: 1 }]}>{t("bufferAccountLine", { p: fmt(m.procured / 1e5, 2), r: fmt(m.released / 1e5, 2), l: fmt(m.lost / 1e5, 2) })}</Text>
          <Text style={s.histVal}>{t("lakhT", { v: fmt(m.balance / 1e5, 2) })}</Text>
        </View>
      ))}
      {last.last_report ? <Text style={s.small}>{t("bufferAccountAsOf", { d: last.last_report })}</Text> : null}
      {last.release_started ? <Text style={[s.small, { color: C.warn }]}>{t("bufferAccountUpper")}</Text> : null}
    </View>
  );
}

// Onion figures by district and taluka, as published: the only official district series for Maharashtra is
// 2003-04 (DES); recent rows are planting progress reported through newspapers. Each row shows its stage and source.
export function DistrictsView() {
  const { t } = useSession();
  const r = useLoad(() => api.onionDistricts("MH"));
  if (r.loading && !r.data) return <Loading />;
  if (r.none) return <Card><P>{t("noEstimates")}</P></Card>;
  if (r.error || !r.data) return <ErrorBox onRetry={r.reload} error={r.error} />;
  const val = (x: { value: number; unit: string }) =>
    x.unit === "t" ? t("lakhT", { v: fmt(x.value / 1e5, 2) }) : `${x.value.toLocaleString("en-IN", { maximumFractionDigits: 0 })} ${x.unit}`;
  return (
    <>
      <P muted>{r.data.note}</P>
      {r.data.districts.map((d) => (
        <Card key={d.district}>
          <H2>{d.district}</H2>
          {d.rows.map((x, i) => (
            <View key={i} style={s.balRow}>
              <View style={{ flex: 1 }}>
                <Text style={s.balName}>{[x.crop_year, x.taluka, x.season].filter(Boolean).join(" · ")}</Text>
                <Text style={s.small}>{t(`measure_${x.measure}`)} · {x.stage} · {t(`conf_${x.confidence}`)}
                  <Text style={{ color: C.green }} onPress={() => Linking.openURL(x.source_url)}> · {t("sourceLink")}</Text>
                </Text>
                {x.note ? <Text style={s.small}>{x.note}</Text> : null}
              </View>
              <Text style={s.mid}>{val(x)}</Text>
            </View>
          ))}
        </Card>
      ))}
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
      <OnionStorageCard />
    </>
  );
}

/** Onion storage figures as published (mostly ventilated stores, not cold storage). Capacity is not stock. */
function OnionStorageCard() {
  const { t, lang } = useSession();
  const o = useLoad(() => api.onionStorage());
  if (!o.data) return null;
  return (
    <Card>
      <H2>{t("onionStorageTitle")}</H2>
      <P muted>{t("onionStorageNote")}</P>
      {o.data.rows.map((x, i) => (
        <View key={i} style={s.balRow}>
          <View style={{ flex: 1 }}>
            <Text style={s.balName}>{x.geo} · {x.period}</Text>
            <Text style={s.small}>{t(`storeMeasure_${x.measure}`)}{x.units ? ` · ${x.units.toLocaleString("en-IN")}` : ""} · {t(`conf_${x.confidence}`)} · {dayMonth(x.as_of, lang)} {x.as_of.slice(0, 4)}
              <Text style={{ color: C.green }} onPress={() => Linking.openURL(x.source_url)}> · {t("sourceLink")}</Text>
            </Text>
          </View>
          <Text style={s.mid}>{t("lakhT", { v: fmt(x.quantity_t / 1e5, 2) })}</Text>
        </View>
      ))}
    </Card>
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
  histRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 5 },
  histYear: { width: 80, fontSize: 15, color: C.ink },
  histVal: { width: 120, textAlign: "right", fontSize: 15, fontWeight: "700", color: C.ink },
});
