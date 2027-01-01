// Exports tab: find the exact 8-digit HS/HSN code of any fruit or vegetable (Indian tariff, chapters 07 and 08).
import { useState } from "react";
import { Linking, Pressable, Text, TextInput, View } from "react-native";

import { api } from "@/lib/api";
import { formatCode, searchCodes } from "@/lib/hscodes";
import { useSession } from "@/lib/session";

import { C, Card, Chip, ErrorBox, H2, Loading, P, useAccent, useAsync } from "./ui";

export function HsCodeFinder() {
  const { t } = useSession();
  const accent = useAccent();
  const res = useAsync(() => api.hscodes().then((r) => r.data), []);
  const [q, setQ] = useState("");
  const [ch, setCh] = useState<"all" | "07" | "08">("all");
  const d = res.data;
  if (res.loading && !d) return <Loading />;
  if (res.error || !d) return <ErrorBox onRetry={res.reload} error={res.error} />;
  const pool = ch === "all" ? d.items : d.items.filter((i) => i.chapter === ch);
  const hits = searchCodes(pool, q);
  return (
    <>
      <Card>
        <H2>{t("hsTitle")}</H2>
        <P muted>{t("hsIntro")}</P>
        <TextInput value={q} onChangeText={setQ} placeholder={t("hsSearch")} accessibilityLabel={t("hsSearch")}
          autoCorrect={false} autoCapitalize="none"
          style={{ borderWidth: 2, borderColor: accent, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12,
                   fontSize: 18, color: C.ink, backgroundColor: "#fff" }} />
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          <Chip label={t("hsAll")} selected={ch === "all"} onPress={() => setCh("all")} />
          <Chip label={t("hsVeg")} selected={ch === "07"} onPress={() => setCh("07")} />
          <Chip label={t("hsFruit")} selected={ch === "08"} onPress={() => setCh("08")} />
        </View>
        <P muted>{t("hsCount", { n: hits.length, total: pool.length })}</P>
      </Card>
      {hits.length ? hits.map((i) => (
        <Card key={i.code}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <Text selectable style={{ fontSize: 24, fontWeight: "800", color: accent, letterSpacing: 1 }}>{formatCode(i.code)}</Text>
            <Text style={{ fontSize: 14, color: C.muted }}>{t("hsUnit", { u: i.unit })}</Text>
          </View>
          <Text style={{ fontSize: 18, fontWeight: "700", color: C.ink }}>{i.description}</Text>
          <P muted>{t("hsUnder", { hs6: i.hs6, d: i.hs6_description })}</P>
          {i.keywords.length ? <P muted>{i.keywords.join(" · ")}</P> : null}
          {i.tracked_crop ? <Text style={{ fontSize: 14, color: accent, fontWeight: "700" }}>{t("hsTracked")}</Text> : null}
        </Card>
      )) : <Card><P>{t("hsNone")}</P></Card>}
      <Card>
        <P muted>{t("hsNote")}</P>
        {d.sources.map((s) => (
          <Pressable key={s.url} onPress={() => Linking.openURL(s.url)} accessibilityRole="link">
            <Text style={{ fontSize: 15, color: accent, textDecorationLine: "underline" }}>{s.name}</Text>
          </Pressable>
        ))}
      </Card>
    </>
  );
}
