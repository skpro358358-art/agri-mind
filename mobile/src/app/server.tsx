// Server address: shown on first launch of a build without a fixed server (the "laptop" build), and from Settings.
// The address is tested (GET /health must answer {"status": "ok"}) before it is saved.
import { router } from "expo-router";
import { useState } from "react";
import { TextInput } from "react-native";

import { Banner, BigButton, C, Card, H1, H2, P, Screen } from "@/components/ui";
import { checkServer, normalizeServerUrl } from "@/lib/server";
import { useSession } from "@/lib/session";

export default function Server() {
  const { t, server, setServer } = useSession();
  const [text, setText] = useState(server);
  const [state, setState] = useState<"idle" | "checking" | "ok" | "fail">("idle");

  const connect = async () => {
    const url = normalizeServerUrl(text);
    if (!url) {
      setState("fail");
      return;
    }
    setState("checking");
    if (!(await checkServer(url))) {
      setState("fail");
      return;
    }
    await setServer(url);
    setText(url);
    setState("ok");
    if (router.canGoBack()) router.back();
    else router.replace("/");
  };

  return (
    <Screen>
      <H1>{t("appName")}</H1>
      <Card>
        <H2>{t("serverTitle")}</H2>
        <P muted>{t("serverHelp")}</P>
        <TextInput value={text} onChangeText={(v) => { setText(v); setState("idle"); }} autoCapitalize="none" autoCorrect={false}
          keyboardType="url" placeholder="https://….trycloudflare.com" accessibilityLabel={t("serverAddress")}
          style={{ fontSize: 18, borderWidth: 2, borderColor: C.line, borderRadius: 12, padding: 12, backgroundColor: "#fff" }} />
        <BigButton label={state === "checking" ? t("loading") : t("serverConnect")} onPress={connect}
          disabled={state === "checking" || !text.trim()} />
        {state === "ok" ? <Banner tone="info" text={`✓ ${t("serverOk")}`} /> : null}
        {state === "fail" ? <Banner text={t("serverFail")} /> : null}
      </Card>
    </Screen>
  );
}
