// Language, morning message, quiet hours, channels, push registration, data export, account deletion.
import * as Notifications from "expo-notifications";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import { Alert, Platform, Share, Switch, TextInput, View } from "react-native";

import { Banner, BigButton, C, Card, Chip, H1, H2, P, Screen, SignInCard, useAsync } from "@/components/ui";
import { api, DEMO, LOGIN_ENABLED, SAME_ORIGIN, siteMeta, STATIC } from "@/lib/api";
import { dayMonth, UNITS } from "@/lib/format";
import { LANGS, type Key } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import type { Prefs } from "@/lib/types";

const CHANNELS = ["push", "sms", "whatsapp"] as const;
const hhmm = (v: string | null) => (v ?? "").slice(0, 5);
const confirmAsync = (msg: string): Promise<boolean> =>
  Platform.OS === "web"
    ? Promise.resolve(globalThis.confirm?.(msg) ?? false)
    : new Promise((res) => Alert.alert("", msg, [{ text: "Cancel", onPress: () => res(false) }, { text: "OK", style: "destructive", onPress: () => res(true) }]));

export default function Settings() {
  const { t, lang, setLang, signOut, server, guest, unit, setUnit } = useSession();
  const meta = useAsync(() => (STATIC ? siteMeta().then((r) => r.data) : Promise.resolve(null)), []);
  const loaded = useAsync(() => (guest ? Promise.resolve(null) : api.prefs().then((r) => r.data)), [guest]);
  const [p, setP] = useState<Prefs | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (loaded.data) setP(loaded.data);
  }, [loaded.data]);

  const save = async (next: Prefs) => {
    setP(next);
    setSaved(false);
    await api.putPrefs({ ...next, brief_local_time: hhmm(next.brief_local_time), quiet_start: hhmm(next.quiet_start) || null,
                         quiet_end: hhmm(next.quiet_end) || null });
    setSaved(true);
  };
  const changeLang = async (l: (typeof LANGS)[number]["code"]) => {
    setLang(l);
    if (!guest) await api.patchMe({ language: l }).catch(() => undefined);
  };
  const enablePush = async () => {
    if (Platform.OS === "web") return;
    const { status } = await Notifications.requestPermissionsAsync();
    if (status !== "granted") return;
    const tok = await Notifications.getDevicePushTokenAsync();   // native FCM token (Android); backend sends via FCM
    await api.registerDevice(String(tok.data), Platform.OS);
    setSaved(true);
  };
  const exportData = async () => {
    const data = await api.exportData();
    await Share.share({ message: JSON.stringify(data, null, 2) });
  };
  const del = async () => {
    if (!(await confirmAsync(t("deleteConfirm")))) return;
    await api.deleteMe();
    await signOut();
    router.replace("/onboarding");
  };

  return (
    <Screen>
      <H1>{t("settings")}</H1>
      <Card>
        <H2>{t("language")}</H2>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
          {LANGS.map((l) => <Chip key={l.code} label={l.label} selected={lang === l.code} onPress={() => changeLang(l.code)} />)}
        </View>
      </Card>
      <Card>
        <H2>{t("unitTitle")}</H2>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
          {UNITS.map((u) => (
            <Chip key={u} label={t(u === "t" ? "unitT" : u === "kg" ? "unitKg" : "unitQtl")} selected={unit === u} onPress={() => setUnit(u)} />
          ))}
        </View>
        <P muted>{t("unitNote")}</P>
      </Card>
      <BigButton kind="secondary" label={`🌍 ${t("exportMarkets")}`} onPress={() => router.push("/(tabs)/exports")} />
      {p ? (
        <Card>
          <H2>{t("notifications")}</H2>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <P>{t("dailyBrief")}</P>
            <Switch value={p.daily_brief} onValueChange={(v) => save({ ...p, daily_brief: v })} accessibilityLabel={t("dailyBrief")} />
          </View>
          <P>{t("briefTime")} (HH:MM)</P>
          <TextInput defaultValue={hhmm(p.brief_local_time)} onEndEditing={(e) => save({ ...p, brief_local_time: e.nativeEvent.text })}
            style={{ fontSize: 20, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff", width: 120 }} />
          <P>{t("quietHours")}: {hhmm(p.quiet_start)} – {hhmm(p.quiet_end)}</P>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
            {CHANNELS.map((c) => (
              <Chip key={c} label={t(`channel_${c}` as Key)} selected={p.channels.includes(c)}
                onPress={() => {
                  const next = p.channels.includes(c) ? p.channels.filter((x) => x !== c) : [...p.channels, c];
                  if (next.length) void save({ ...p, channels: next });
                }} />
            ))}
          </View>
          {Platform.OS !== "web" ? <BigButton kind="secondary" label={`🔔 ${t("channel_push")}`} onPress={enablePush} /> : null}
          {saved ? <Banner tone="info" text={`✓ ${t("saved")}`} /> : null}
        </Card>
      ) : null}
      {STATIC && meta.data ? (
        <Card>
          <P muted>{`${t("dataUpdated")}: ${dayMonth(meta.data.generated_at.slice(0, 10), lang)} ${meta.data.generated_at.slice(11, 16)} · ${t("latestPrices")}: ${dayMonth(meta.data.latest_price_date, lang)}`}</P>
        </Card>
      ) : null}
      {!DEMO && !SAME_ORIGIN && !STATIC ? (
        <Card>
          <H2>{t("serverAddress")}</H2>
          <P muted>{server}</P>
          <BigButton kind="secondary" label={t("change")} onPress={() => router.push("/server")} />
        </Card>
      ) : null}
      {guest ? (LOGIN_ENABLED ? <SignInCard /> : null) : (
        <Card>
          <BigButton kind="secondary" label={t("editProfile")} onPress={() => router.push("/profile")} />
          <BigButton kind="secondary" label={t("changePassword")} onPress={() => router.push("/password")} />
          <BigButton kind="secondary" label={t("exportData")} onPress={exportData} />
          <BigButton kind="secondary" label={t("logout")} onPress={async () => { await signOut(); router.replace({ pathname: "/login", params: { mode: "signin" } }); }} />
          <BigButton kind="danger" label={t("deleteAccount")} onPress={del} />
        </Card>
      )}
    </Screen>
  );
}
