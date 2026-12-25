// Sign-up profile: name, district, taluka, village (asked once after the first login, editable from Settings),
// plus a separate, optional tick for news / new-feature messages. Saved with PATCH /v1/me.
import { router } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";

import { Banner, BigButton, C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";

const input = { fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff" };
const STATE = "MH";   // Maharashtra first; the state list comes from the server below

export default function Profile() {
  const { t } = useSession();
  const me = useAsync(() => api.me().then((r) => r.data), []);
  const [state, setState] = useState(STATE);
  const states = useAsync(() => api.states().then((r) => r.data), []);
  const dist = useAsync(() => api.districts(state).then((r) => r.data.districts), [state]);
  const [name, setName] = useState("");
  const [district, setDistrict] = useState("");
  const [q, setQ] = useState("");
  const [taluka, setTaluka] = useState("");
  const [village, setVillage] = useState("");
  const [optIn, setOptIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);

  useEffect(() => {          // editing an existing profile: start from what's saved
    const m = me.data;
    if (!m) return;
    setName(m.display_name ?? "");
    if (m.state) setState(m.state);
    setDistrict(m.district ?? "");
    setTaluka(m.taluka ?? "");
    setVillage(m.village ?? "");
    setOptIn(!!m.updates_opt_in);
  }, [me.data]);

  const ok = name.trim().length >= 2 && district && taluka.trim() && village.trim();
  const save = async () => {
    setBusy(true);
    setErr(false);
    try {
      await api.patchMe({ display_name: name.trim(), state_code: state, district, taluka: taluka.trim(),
                          village: village.trim(), updates_opt_in: optIn });
      router.replace("/(tabs)");
    } catch {
      setErr(true);
    } finally {
      setBusy(false);
    }
  };

  if (me.loading && !me.data) return <Screen><Loading /></Screen>;
  if (me.error) return <Screen><ErrorBox onRetry={me.reload} error={me.error} /></Screen>;
  const shown = (dist.data ?? []).filter((d) => !q || d.toLowerCase().includes(q.toLowerCase()));
  return (
    <Screen>
      <H1>{t("profileTitle")}</H1>
      <Card>
        <P>{t("yourName")}</P>
        <TextInput value={name} onChangeText={setName} maxLength={80} style={input} autoComplete="name"
          accessibilityLabel={t("yourName")} />
        {(states.data?.length ?? 0) > 1 ? (
          <>
            <P>{t("state")}</P>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {(states.data ?? []).map((s) => (
                <Chip key={s.code} label={s.name} selected={state === s.code}
                  onPress={() => { setState(s.code); setDistrict(""); }} />
              ))}
            </View>
          </>
        ) : null}
        <H2>{t("district")}{district ? `: ${district}` : ""}</H2>
        <TextInput value={q} onChangeText={setQ} placeholder={t("searchDistrict")} style={input}
          accessibilityLabel={t("searchDistrict")} />
        {dist.loading && !dist.data ? <Loading /> : dist.error ? <ErrorBox onRetry={dist.reload} error={dist.error} /> : (
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
            {shown.slice(0, 40).map((d) => <Chip key={d} label={d} selected={district === d} onPress={() => setDistrict(d)} />)}
          </View>
        )}
        <P>{t("taluka")}</P>
        <TextInput value={taluka} onChangeText={setTaluka} maxLength={60} style={input} accessibilityLabel={t("taluka")} />
        <P>{t("village")}</P>
        <TextInput value={village} onChangeText={setVillage} maxLength={80} style={input} accessibilityLabel={t("village")} />
        <Pressable onPress={() => setOptIn(!optIn)} accessibilityRole="checkbox" accessibilityState={{ checked: optIn }}
          style={{ flexDirection: "row", gap: 10, alignItems: "flex-start", paddingVertical: 8 }}>
          <Text style={{ fontSize: 24 }}>{optIn ? "☑" : "☐"}</Text>
          <Text style={{ fontSize: 16, color: C.ink, flex: 1 }}>{t("updatesOptIn")}</Text>
        </Pressable>
        <BigButton label={busy ? t("loading") : t("save")} disabled={!ok || busy} onPress={save} />
        {!ok ? <P muted>{t("profileRequired")}</P> : null}
        {err ? <Banner text={t("error")} /> : null}
      </Card>
    </Screen>
  );
}
