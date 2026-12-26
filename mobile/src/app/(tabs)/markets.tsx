import { router } from "expo-router";
import { useState } from "react";
import { Text, TextInput, View } from "react-native";

import { Compare } from "@/components/Compare";
import { StatePicker } from "@/components/StatePicker";
import { C, Card, Chip, ErrorBox, H1, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { marketName, useSession } from "@/lib/session";

export default function Markets() {
  const { t, lang } = useSession();
  const [q, setQ] = useState("");
  const [view, setView] = useState<"list" | "compare">("compare");
  const [state, setState] = useState("MH");
  const list = useAsync(() => (view === "list" ? api.markets(q, state, 1000).then((r) => r.data) : Promise.resolve(null)), [q, view, state]);
  return (
    <Screen>
      <H1>{t("markets")}</H1>
      <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
        <Chip label={t("comparePrices")} selected={view === "compare"} onPress={() => setView("compare")} />
        <Chip label={t("allMarkets")} selected={view === "list"} onPress={() => setView("list")} />
      </View>
      <StatePicker value={state} onChange={setState} />
      {state !== "MH" ? <P muted>{t("pricesOnlyState")}</P> : null}
      {view === "compare" ? <Compare state={state} /> : (<>
      <TextInput value={q} onChangeText={setQ} placeholder={t("searchMarket")} accessibilityLabel={t("searchMarket")}
        style={{ fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 14, backgroundColor: "#fff" }} />
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorBox onRetry={list.reload} error={list.error} /> : (list.data ?? []).map((m) => (
        <Card key={m.id} onPress={() => router.push({ pathname: "/market/[id]", params: { id: String(m.id) } })}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <Text style={{ fontSize: 21, fontWeight: "700", color: C.ink }}>{marketName(m, lang)}</Text>
            {m.tier === 1 ? <Text style={{ fontSize: 16, color: C.green, fontWeight: "700" }}>★</Text> : null}
          </View>
          <Text style={{ fontSize: 16, color: C.muted }}>
            {m.district}{m.sub_yards ? ` · ${t("subYards", { n: m.sub_yards })}` : ""}
          </Text>
        </Card>
      ))}
      </>)}
    </Screen>
  );
}
