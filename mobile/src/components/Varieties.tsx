// Price by onion type and variety at one market, as the market reported it (main yard, latest day in 30 days each).
import { Text, View } from "react-native";

import { api } from "@/lib/api";
import { dayMonth } from "@/lib/format";
import type { Key } from "@/lib/i18n";
import { useSession } from "@/lib/session";

import { Banner, C, Card, H2, P, useAsync } from "./ui";

export function VarietyCard({ mid }: { mid: number }) {
  const { t, lang, crop, price } = useSession();
  const res = useAsync(() => api.varieties(mid, crop), [mid, crop]);
  const d = res.data?.data;
  if (!d || !d.varieties.length) return null;
  const range = (mn: number | null, mx: number | null) =>
    mn != null && mx != null && mx > mn ? ` (${price(mn, true)} – ${price(mx)})` : "";
  return (
    <Card>
      <H2>{d.grouped ? t("vtTitle") : t("vtTitlePlain")}</H2>
      <P muted>{t("vtIntro")}</P>
      {d.grouped ? d.types.map((ty) => (
        <View key={ty.type} style={{ borderTopWidth: 1, borderColor: C.line, paddingTop: 8, gap: 2 }}>
          <Text style={{ fontSize: 19, fontWeight: "800", color: C.ink }}>
            {t(`type_${ty.type}` as Key)}: {price(ty.modal)}
          </Text>
          <P muted>{dayMonth(ty.date, lang)}{range(ty.min, ty.max)}</P>
          {d.varieties.filter((v) => v.type === ty.type).map((v) => (
            <Text key={`${v.variety}|${v.grade}`} style={{ fontSize: 16, color: C.ink }}>
              · {t("vtRow", { variety: v.variety || "–", grade: v.grade || "–", date: dayMonth(v.date, lang) })}: {price(v.modal)}
              {v.arrival_qtl ? ` · ${v.arrival_qtl.toLocaleString("en-IN")} ${t("qtl")}` : ""}
            </Text>
          ))}
        </View>
      )) : d.varieties.map((v) => (
        <Text key={`${v.variety}|${v.grade}`} style={{ fontSize: 17, color: C.ink }}>
          {t("vtRow", { variety: v.variety || "–", grade: v.grade || "–", date: dayMonth(v.date, lang) })}: {price(v.modal)}
        </Text>
      ))}
      {d.grouped && d.types.some((x) => x.type === "unstated") ? <P muted>{t("vtUnstatedNote")}</P> : null}
      <P muted>{t("vtHeadline")}</P>
      {d.is_synthetic ? <Banner tone="sample" text={t("sampleData")} /> : null}
    </Card>
  );
}
