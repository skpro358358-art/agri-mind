// Step 1 language · Step 2 role · Step 3 markets. Then straight to the app (or to sign-in when login is on).
import { router } from "expo-router";
import { useState } from "react";
import { TextInput, View } from "react-native";

import { BigButton, C, Card, Chip, ErrorBox, H1, H2, Loading, P, Screen, useAsync } from "@/components/ui";
import { api, LOGIN_ENABLED } from "@/lib/api";
import { LANGS, type Key } from "@/lib/i18n";
import { marketName, useSession } from "@/lib/session";

const ROLES = ["FARMER", "TRADER", "EXPORTER", "FPO"] as const;

export default function Onboarding() {
  const { t, lang, setLang, role, setRole, pendingMarkets, setPendingMarkets, finishOnboarding } = useSession();
  const done = async () => {
    if (LOGIN_ENABLED) return router.push("/login");
    await finishOnboarding();          // no account: choices stay on this device
    router.replace("/(tabs)");
  };
  const [step, setStep] = useState(0);
  const [q, setQ] = useState("");
  const markets = useAsync(() => api.markets(q).then((r) => r.data), [q]);
  const toggle = (id: number) =>
    setPendingMarkets(pendingMarkets.includes(id) ? pendingMarkets.filter((x) => x !== id) : [...pendingMarkets, id].slice(0, 20));

  return (
    <Screen>
      <H1>{t("appName")}</H1>
      {step === 0 && (
        <Card>
          <H2>{t("chooseLanguage")}</H2>
          <View style={{ gap: 10 }}>
            {LANGS.map((l) => <BigButton key={l.code} kind={lang === l.code ? "primary" : "secondary"} label={l.label}
                                         onPress={() => setLang(l.code)} />)}
          </View>
          <BigButton label={t("next")} onPress={() => setStep(1)} />
          {LOGIN_ENABLED ? <BigButton kind="secondary" label={t("signInTab")} onPress={() => router.push({ pathname: "/login", params: { mode: "signin" } })} /> : null}
        </Card>
      )}
      {step === 1 && (
        <Card>
          <H2>{t("whoAreYou")}</H2>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
            {ROLES.map((r) => <Chip key={r} label={t(`role_${r}` as Key)} selected={role === r} onPress={() => setRole(r)} />)}
          </View>
          <BigButton label={t("next")} onPress={() => setStep(2)} />
          <BigButton kind="secondary" label={t("back")} onPress={() => setStep(0)} />
        </Card>
      )}
      {step === 2 && (
        <Card>
          <H2>{t("chooseMarkets")}</H2>
          <TextInput value={q} onChangeText={setQ} placeholder={t("searchMarket")} accessibilityLabel={t("searchMarket")}
            style={{ fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 14, backgroundColor: "#fff" }} />
          {markets.loading && !markets.data ? <Loading /> : markets.error ? <ErrorBox onRetry={markets.reload} error={markets.error} /> : (
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
              {(markets.data ?? []).map((m) => (
                <Chip key={m.id} label={marketName(m, lang)} selected={pendingMarkets.includes(m.id)} onPress={() => toggle(m.id)} />
              ))}
            </View>
          )}
          <P muted>{t("selectedN", { n: pendingMarkets.length })}</P>
          <BigButton label={t("continue")} disabled={!pendingMarkets.length} onPress={done} />
          <BigButton kind="secondary" label={t("back")} onPress={() => setStep(1)} />
        </Card>
      )}
    </Screen>
  );
}
