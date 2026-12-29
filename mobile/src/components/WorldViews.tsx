// Phase 3 views: the world's top onion exporters (UN Comtrade yearly reports), who else supplies India's onion buyers
// (mirror trade data), world production (FAOSTAT), and today's costs (exchange rate, diesel, road freight) on the
// Sell/Hold tab.
import { useState } from "react";
import { FlatList, Modal, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { C, Card, Chip, ErrorBox, H2, Loading, P, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { dayMonth, monthYear, pct, qty } from "@/lib/format";
import { marketName, useSession } from "@/lib/session";
import type { Market, WorldExporter } from "@/lib/types";

const n0 = (n: number | null | undefined) => (n == null ? "–" : Math.round(n).toLocaleString("en-IN"));
const mt = (t: number) => (t / 1e6).toLocaleString("en-IN", { maximumFractionDigits: 1 });

function useLoad<T>(f: () => Promise<{ data: T }>, deps: unknown[] = []) {
  const r = useAsync(() => f().then((x) => x.data), deps);
  return { ...r, none: r.error instanceof HttpError && r.error.status === 404 };
}

/** The countries that export the most fresh onion: each country's name, with its figures below it. */
export function ExportersView() {
  const { t } = useSession();
  const [year, setYear] = useState<number | undefined>(undefined);      // undefined: latest well-reported year
  const x = useLoad(() => api.worldExporters(year), [year]);
  if (x.loading && !x.data) return <Loading />;
  if (x.none) return <Card><P>{t("exportersWaiting")}</P></Card>;
  if (x.error || !x.data) return <ErrorBox onRetry={x.reload} error={x.error} />;
  const d = x.data;
  const yearLabel = (y: { year: number; complete: boolean }) =>
    y.complete ? String(y.year) : t("yearIncomplete", { year: y.year });
  return (
    <>
      {d.years.length > 1 ? (
        <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
          {d.years.slice(-3).map((y) => (
            <Chip key={y.year} label={yearLabel(y)} selected={y.year === d.year} onPress={() => setYear(y.year)} />
          ))}
        </View>
      ) : null}
      <P muted>{t("exportersIntro", { year: d.year })}</P>
      {!d.complete ? <Card><P>{t("exportersPartial", { year: d.year, n: d.reporters })}</P></Card> : null}
      <P>{t("exportersWorld", { n: mt(d.world_t), c: d.reporters })}{d.india_rank ? ` ${t("exportersIndiaRank", { n: d.india_rank })}` : ""}</P>
      {d.exporters.map((e) => <ExporterCard key={e.code} e={e} prevYear={d.prev_year} />)}
      {d.not_reported.length ? <P muted>{t("exportersNotReported", { year: d.year, list: d.not_reported.join(", ") })}</P> : null}
      <P muted>{t("exportersSource")}</P>
    </>
  );
}

function ExporterCard({ e, prevYear }: { e: WorldExporter; prevYear: number }) {
  const { t } = useSession();
  const india = e.iso3 === "IND";
  const up = (e.change_pct ?? 0) >= 0;
  return (
    <Card style={india ? { borderColor: C.green, borderWidth: 2, backgroundColor: C.greenSoft } : undefined}>
      <Text style={[s.country, india && { color: C.green }]}>{e.rank}. {e.name}</Text>
      <View style={s.headline}>
        <Text style={s.big}>{t("exportedTonnes", { n: qty(e.tonnes) })}</Text>
        {e.share_pct != null ? <Text style={s.share}>{t("shareOfWorld", { v: e.share_pct })}</Text> : null}
      </View>
      <View style={{ height: 10, backgroundColor: C.line, borderRadius: 5, marginVertical: 6 }}>
        <View style={{ width: `${Math.min(100, e.share_pct ?? 0)}%`, height: 10, borderRadius: 5,
                       backgroundColor: india ? C.green : "#4D8C86" }} />
      </View>
      {e.value_usd ? (
        <P>{t("worthUsd", { v: Math.round(e.value_usd / 1e6).toLocaleString("en-IN"), p: e.usd_per_kg != null ? e.usd_per_kg.toFixed(2) : "–" })}</P>
      ) : null}
      {e.change_pct != null ? (
        <Text style={[s.change, { color: up ? C.up : C.down }]}>{up ? "▲" : "▼"} {t("exportsVsYear", { v: pct(e.change_pct), year: prevYear })}</Text>
      ) : <P muted>{t("newThisYear", { year: prevYear })}</P>}
      {e.top_buyers.length ? (
        <P>{t("mainBuyers", { list: e.top_buyers.map((b) => b.share_pct != null ? `${b.name} ${Math.round(b.share_pct)}%` : b.name).join(", ") })}</P>
      ) : null}
    </Card>
  );
}

export function CompetitorsView() {
  const { t, lang } = useSession();
  const c = useLoad(() => api.competitors());
  if (c.loading && !c.data) return <Loading />;
  if (c.none) return <Card><P>{t("noCompetitors")}</P></Card>;
  if (c.error || !c.data) return <ErrorBox onRetry={c.reload} error={c.error} />;
  const d = c.data;
  return (
    <>
      <P muted>{t("compIntro", { from: monthYear(d.from, lang), to: monthYear(d.to, lang) })}</P>
      {d.buyers.map((b) => (
        <Card key={b.iso3}>
          <H2>{b.iso3 === "WLD" ? t("worldMarket") : b.name}</H2>
          {b.india_share_pct != null ? (
            <Text style={s.lead}>{b.india_prev_share_pct != null
              ? t("indiaShare", { v: `${Math.round(b.india_share_pct)}%`, p: `${Math.round(b.india_prev_share_pct)}%` })
              : t("indiaShareNow", { v: `${Math.round(b.india_share_pct)}%` })}</Text>
          ) : null}
          {b.origins.map((o) => (
            <View key={o.iso3} style={s.row}>
              <Text style={[s.name, o.iso3 === "IND" && { fontWeight: "800", color: C.green }]}>{o.name}</Text>
              <View style={{ flex: 2, height: 14, backgroundColor: C.line, borderRadius: 4 }}>
                <View style={{ width: `${o.share_pct ?? 0}%`, height: 14, borderRadius: 4,
                               backgroundColor: o.iso3 === "IND" ? C.green : "#9AA5A0" }} />
              </View>
              <Text style={s.val}>{n0(o.tonnes)} t</Text>
              <Text style={s.small}>{o.usd_per_kg != null ? `$${o.usd_per_kg.toFixed(2)}/kg` : ""}</Text>
            </View>
          ))}
        </Card>
      ))}
      <Card>
        {d.india_imports.tonnes ? <P>{t("indiaImports", { n: n0(d.india_imports.tonnes) })}</P> : null}
        <P>{t("dehydrated", { n: n0(d.india_dehydrated_exports.tonnes) })}</P>
      </Card>
      <P muted>{t("notReporting")} {t("sourceLine", { src: "UN Comtrade", date: monthYear(d.to, lang) })}</P>
    </>
  );
}

export function WorldView() {
  const { t } = useSession();
  const w = useLoad(() => api.worldOnion());
  if (w.loading && !w.data) return <Loading />;
  if (w.none) return <Card><P>{t("worldWaiting")}</P></Card>;
  if (w.error || !w.data) return <ErrorBox onRetry={w.reload} error={w.error} />;
  const d = w.data;
  const max = Math.max(...d.top.map((x) => x.production_t), 1);
  return (
    <>
      <Card>
        <H2>{t("worldIntro", { year: d.year })}</H2>
        {d.world_t ? <P>{t("worldTotal", { n: mt(d.world_t) })}{d.india_rank ? ` · ${t("indiaRank", { n: d.india_rank })}` : ""}</P> : null}
        {d.top.map((x) => (
          <View key={x.area} style={s.row}>
            <Text style={[s.name, x.area === "India" && { fontWeight: "800", color: C.green }]}>{x.area}</Text>
            <View style={{ flex: 2, height: 14, backgroundColor: C.line, borderRadius: 4 }}>
              <View style={{ width: `${(100 * x.production_t) / max}%`, height: 14, borderRadius: 4,
                             backgroundColor: x.area === "India" ? C.green : "#9AA5A0" }} />
            </View>
            <Text style={s.val}>{mt(x.production_t)}</Text>
            <Text style={s.small}>{x.share_pct != null ? `${x.share_pct}%` : ""}</Text>
          </View>
        ))}
        <P muted>{t("millionTonnes")}</P>
      </Card>
      <P muted>{t("worldNote")} {d.source}.</P>
    </>
  );
}

export function CostsCard() {
  const { t, lang } = useSession();
  const k = useLoad(() => api.costs());
  if (!k.data) return null;                     // optional card: say nothing while loading or if missing
  const d = k.data;
  return (
    <Card>
      <H2>{t("costsTitle")}</H2>
      {d.usd_inr ? (
        <>
          <P>{t("usdInr", { r: d.usd_inr.rate.toFixed(2), c: pct(Math.abs(d.usd_inr.change_30d_pct) < 0.05 ? 0 : d.usd_inr.change_30d_pct, 1), date: dayMonth(d.usd_inr.date, lang) })}</P>
          {d.usd_inr.aed_inr ? <P>{t("aedInr", { r: d.usd_inr.aed_inr.toFixed(2) })}</P> : null}
        </>
      ) : null}
      {d.diesel.map((x) => (
        <P key={x.city}>{t("dieselCity", { city: x.city, r: x.rs_per_litre.toFixed(2), date: dayMonth(x.as_of, lang) })}</P>
      ))}
      <P muted>{t("freightLine", { avg: d.freight_rs_per_tonne_km.average, lo: d.freight_rs_per_tonne_km.heavy_trailer,
        hi: d.freight_rs_per_tonne_km.light_truck })}</P>
      <P muted>{t("fxNote")}</P>
    </Card>
  );
}

export function MarketPicker({ markets, value, onChange }: { markets: Market[]; value: number | null; onChange: (id: number) => void }) {
  const { t, lang } = useSession();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const withGeo = markets.filter((m) => m.lat != null);
  const cur = markets.find((m) => m.id === value);
  const shown = withGeo.filter((m) => !q.trim() || marketName(m, lang).toLowerCase().includes(q.trim().toLowerCase())
    || m.name.toLowerCase().includes(q.trim().toLowerCase()));
  if (!withGeo.length) return null;
  return (
    <View>
      <P>{t("fromMarket")}</P>
      <Pressable onPress={() => setOpen(true)} accessibilityRole="button" accessibilityLabel={t("chooseMarket")} style={s.button}>
        <Text style={s.buttonText}>{cur ? marketName(cur, lang) : t("chooseMarket")} ▾</Text>
      </Pressable>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable style={s.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={s.sheet} onPress={() => undefined}>
            <TextInput value={q} onChangeText={setQ} placeholder={t("searchMarket")} style={s.search} />
            <FlatList data={shown} keyExtractor={(m) => String(m.id)} style={{ maxHeight: 420 }}
              renderItem={({ item }) => (
                <Pressable style={s.item} onPress={() => { onChange(item.id); setOpen(false); setQ(""); }}>
                  <Text style={s.itemText}>{marketName(item, lang)}</Text>
                  <Text style={s.small}>{item.district}</Text>
                </Pressable>
              )} />
            <Pressable onPress={() => setOpen(false)} style={{ padding: 12, alignItems: "center" }}>
              <Text style={{ fontSize: 18, color: C.green, fontWeight: "700" }}>{t("cancel")}</Text>
            </Pressable>
          </Pressable>
        </Pressable>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  country: { fontSize: 20, fontWeight: "800", color: C.ink, marginBottom: 4 },
  headline: { flexDirection: "row", alignItems: "baseline", gap: 10, flexWrap: "wrap" },
  big: { fontSize: 26, fontWeight: "800", color: C.ink },
  share: { fontSize: 16, color: C.muted, fontWeight: "600" },
  change: { fontSize: 16, fontWeight: "700", marginVertical: 2 },
  lead: { fontSize: 17, color: C.ink, fontWeight: "700", marginBottom: 6 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 6 },
  name: { flex: 2, fontSize: 16, color: C.ink },
  val: { width: 90, textAlign: "right", fontSize: 15, fontWeight: "700", color: C.ink },
  small: { width: 70, textAlign: "right", fontSize: 13, color: C.muted },
  button: { borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff" },
  buttonText: { fontSize: 18, color: C.ink, fontWeight: "600" },
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.4)", justifyContent: "center", padding: 20 },
  sheet: { backgroundColor: "#fff", borderRadius: 16, padding: 16, maxWidth: 520, width: "100%", alignSelf: "center" },
  search: { fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, marginBottom: 8 },
  item: { paddingVertical: 12, paddingHorizontal: 8, flexDirection: "row", justifyContent: "space-between" },
  itemText: { fontSize: 18, color: C.ink },
});
