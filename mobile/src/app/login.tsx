// Sign in or create an account with email ID + password. New accounts must tick consent (DPDP Act 2023).
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";

import { Banner, BigButton, C, Card, H1, P, Screen } from "@/components/ui";
import { api, type AuthResult, CONSENT_VERSION } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { useSession } from "@/lib/session";

const input = { fontSize: 20, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 14, backgroundColor: "#fff" };
const EMAIL = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;

function Tick({ on, label, onPress }: { on: boolean; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: on }}
      style={{ flexDirection: "row", gap: 12, alignItems: "flex-start", paddingVertical: 6 }}>
      <View style={{ width: 30, height: 30, borderRadius: 6, borderWidth: 2, borderColor: C.green,
                     backgroundColor: on ? C.green : "#fff", alignItems: "center", justifyContent: "center" }}>
        {on ? <Text style={{ color: "#fff", fontSize: 18, fontWeight: "800" }}>✓</Text> : null}
      </View>
      <Text style={{ flex: 1, fontSize: 16, lineHeight: 23, color: C.ink }}>{label}</Text>
    </Pressable>
  );
}

export default function Login() {
  const { t, lang, role, pendingMarkets, signIn, finishOnboarding } = useSession();
  const params = useLocalSearchParams<{ mode?: string }>();
  const [mode, setMode] = useState<"signin" | "signup">(params.mode === "signin" ? "signin" : "signup");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [show, setShow] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const signup = mode === "signup";

  const errorText = (e: unknown): string => {
    if (!(e instanceof HttpError)) return `${t("error")}. ${t("serverUnreachable")}`;
    const code = (e.body as { detail?: { error?: string } } | null)?.detail?.error;
    if (e.status === 401) return t("wrongLogin");
    if (e.status === 409 || code === "email_taken") return t("emailTaken");
    if (code === "weak_password") return t("weakPassword");
    if (e.status === 422) return t("invalidEmail");
    if (e.status === 429) return t("tooManyTries");
    if (e.status === 404) return `${t("error")} (404). ${t("serverNeedsUpdate")}`;   // old server without email login
    return `${t("error")} (${e.status})`;
  };

  const submit = async () => {
    const em = email.trim();
    if (!EMAIL.test(em)) return setMsg(t("invalidEmail"));
    if (signup) {
      if (pw.length < 8) return setMsg(t("weakPassword"));
      if (pw !== pw2) return setMsg(t("passwordsDontMatch"));
      if (!consent) return setMsg(t("needConsent"));
    }
    setBusy(true);
    setMsg(null);
    try {
      const r: AuthResult = signup
        ? await api.register({ email: em, password: pw, consent_version: CONSENT_VERSION, language: lang, role })
        : await api.login(em, pw);
      await signIn(r.token);
      const me = await api.patchMe(signup ? { language: lang, role } : {});
      if (pendingMarkets.length && (signup || !me.subscriptions?.length)) await api.setSubscriptions(pendingMarkets);
      await finishOnboarding();
      router.replace(r.new_user || !me.profile_complete ? "/profile" : "/(tabs)");   // name, village, taluka, district
    } catch (e) {
      if (e instanceof HttpError && e.status === 409) setMode("signin");
      setMsg(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const tab = (m: "signin" | "signup", label: string) => (
    <Pressable onPress={() => { setMode(m); setMsg(null); }} accessibilityRole="tab" accessibilityState={{ selected: mode === m }}
      style={{ flex: 1, paddingVertical: 12, borderRadius: 10, alignItems: "center",
               backgroundColor: mode === m ? C.green : "transparent" }}>
      <Text style={{ fontSize: 18, fontWeight: "700", color: mode === m ? "#fff" : C.green }}>{label}</Text>
    </Pressable>
  );

  return (
    <Screen>
      <H1>{t("appName")}</H1>
      <Card>
        <View style={{ flexDirection: "row", gap: 6, padding: 4, borderRadius: 12, backgroundColor: C.greenSoft }} accessibilityRole="tablist">
          {tab("signup", t("createAccount"))}
          {tab("signin", t("signInTab"))}
        </View>
        <P>{t("email")}</P>
        <TextInput value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false}
          autoComplete="email" textContentType="emailAddress" maxLength={254} style={input} placeholder="name@gmail.com" placeholderTextColor="#9AA59D"
          accessibilityLabel={t("email")} />
        <P>{t("password")}</P>
        <TextInput value={pw} onChangeText={setPw} secureTextEntry={!show} autoCapitalize="none" autoCorrect={false}
          autoComplete={signup ? "new-password" : "current-password"} textContentType={signup ? "newPassword" : "password"}
          maxLength={200} style={input} placeholder={signup ? t("passwordHint") : ""} placeholderTextColor="#9AA59D" accessibilityLabel={t("password")}
          onSubmitEditing={signup ? undefined : submit} />
        {signup ? (
          <>
            <P>{t("confirmPassword")}</P>
            <TextInput value={pw2} onChangeText={setPw2} secureTextEntry={!show} autoCapitalize="none" autoCorrect={false}
              autoComplete="new-password" maxLength={200} style={input} accessibilityLabel={t("confirmPassword")} />
          </>
        ) : null}
        <Tick on={show} label={t("showPassword")} onPress={() => setShow(!show)} />
        {signup ? <Tick on={consent} label={t("consent")} onPress={() => setConsent(!consent)} /> : null}
        <BigButton label={signup ? t("createAccount") : t("signInTab")} disabled={busy || !email || !pw} onPress={submit} />
        {msg ? <Banner text={msg} /> : null}
        {!signup ? <Text style={{ fontSize: 15, color: C.muted, lineHeight: 21 }}>{t("forgotPassword")}</Text> : null}
      </Card>
    </Screen>
  );
}
