// Change password (Settings). Forgotten passwords are reset by the owner: python -m app.users reset-password <email>.
import { router } from "expo-router";
import { useState } from "react";
import { TextInput } from "react-native";

import { Banner, BigButton, C, Card, H1, P, Screen } from "@/components/ui";
import { api } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { useSession } from "@/lib/session";

const input = { fontSize: 20, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 14, backgroundColor: "#fff" };

export default function Password() {
  const { t } = useSession();
  const [oldPw, setOld] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok?: boolean } | null>(null);

  const save = async () => {
    if (pw.length < 8) return setMsg({ text: t("weakPassword") });
    if (pw !== pw2) return setMsg({ text: t("passwordsDontMatch") });
    setBusy(true);
    setMsg(null);
    try {
      await api.changePassword(oldPw, pw);
      setOld(""); setPw(""); setPw2("");
      setMsg({ text: `✓ ${t("passwordChanged")}`, ok: true });
    } catch (e) {
      const code = e instanceof HttpError ? (e.body as { detail?: { error?: string } } | null)?.detail?.error : undefined;
      setMsg({ text: code === "bad_password" ? t("wrongLogin") : code === "weak_password" ? t("weakPassword")
        : e instanceof HttpError && e.status === 429 ? t("tooManyTries") : t("error") });
    } finally {
      setBusy(false);
    }
  };

  const field = (label: string, v: string, set: (s: string) => void, kind: "current-password" | "new-password") => (
    <>
      <P>{label}</P>
      <TextInput value={v} onChangeText={set} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete={kind}
        maxLength={200} style={input} accessibilityLabel={label} />
    </>
  );

  return (
    <Screen>
      <H1>{t("changePassword")}</H1>
      <Card>
        {field(t("currentPassword"), oldPw, setOld, "current-password")}
        {field(t("newPassword"), pw, setPw, "new-password")}
        {field(t("confirmPassword"), pw2, setPw2, "new-password")}
        <BigButton label={t("save")} disabled={busy || !oldPw || !pw} onPress={save} />
        {msg ? <Banner tone={msg.ok ? "info" : "warn"} text={msg.text} /> : null}
        <BigButton kind="secondary" label={t("back")} onPress={() => router.back()} />
      </Card>
    </Screen>
  );
}
