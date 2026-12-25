import { router } from "expo-router";
// Large, high-contrast building blocks. Minimum touch target 56 px, body text 18 px.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View, type ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { DEMO } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { useSession } from "@/lib/session";

export const C = {
  bg: "#F6F7F2", card: "#FFFFFF", ink: "#14261A", muted: "#4A5A4F", line: "#D9DED6",
  green: "#1E6B3A", greenSoft: "#E3F1E7", up: "#0F7B3F", down: "#B3261E", stable: "#5A5F66",
  warn: "#8A5300", warnSoft: "#FFF1DB", sample: "#6B3FA0", sampleSoft: "#F1E9FB",
};
export const DIR_COLOR: Record<string, string> = { UP: C.up, DOWN: C.down, STABLE: C.stable };

export function Screen({ children, scroll = true }: { children: ReactNode; scroll?: boolean }) {
  const { t } = useSession();
  const body = (
    <>
      {DEMO ? <Banner tone="sample" text={t("demoMode")} /> : null}
      {children}
    </>
  );
  return (
    <SafeAreaView style={s.screen} edges={["top", "left", "right"]}>
      {scroll ? <ScrollView contentContainerStyle={s.scroll}>{body}</ScrollView> : <View style={s.scroll}>{body}</View>}
    </SafeAreaView>
  );
}

export const H1 = ({ children }: { children: ReactNode }) => <Text style={s.h1} accessibilityRole="header">{children}</Text>;
export const H2 = ({ children }: { children: ReactNode }) => <Text style={s.h2} accessibilityRole="header">{children}</Text>;
export const P = ({ children, muted, style }: { children: ReactNode; muted?: boolean; style?: object }) => (
  <Text style={[s.p, muted && { color: C.muted }, style]}>{children}</Text>
);

export function Card({ children, style, onPress }: { children: ReactNode; style?: ViewStyle; onPress?: () => void }) {
  return onPress ? (
    <Pressable onPress={onPress} style={({ pressed }) => [s.card, style, pressed && { opacity: 0.85 }]} accessibilityRole="button">
      {children}
    </Pressable>
  ) : (
    <View style={[s.card, style]}>{children}</View>
  );
}

export function BigButton({ label, onPress, kind = "primary", disabled }: {
  label: string; onPress: () => void; kind?: "primary" | "secondary" | "danger"; disabled?: boolean;
}) {
  const bg = kind === "primary" ? C.green : kind === "danger" ? C.down : C.card;
  const fg = kind === "secondary" ? C.green : "#fff";
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityLabel={label}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, borderColor: kind === "secondary" ? C.green : bg },
        (pressed || disabled) && { opacity: 0.6 }]}>
      <Text style={[s.btnText, { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

export function Chip({ label, selected, onPress }: { label: string; selected?: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: !!selected }}
      style={[s.chip, selected && { backgroundColor: C.green, borderColor: C.green }]}>
      <Text style={[s.chipText, selected && { color: "#fff" }]}>{selected ? "✓ " : ""}{label}</Text>
    </Pressable>
  );
}

export function Banner({ text, tone = "warn" }: { text: string; tone?: "warn" | "sample" | "info" }) {
  const bg = tone === "sample" ? C.sampleSoft : tone === "warn" ? C.warnSoft : C.greenSoft;
  const fg = tone === "sample" ? C.sample : tone === "warn" ? C.warn : C.green;
  return <View style={[s.banner, { backgroundColor: bg }]}><Text style={[s.bannerText, { color: fg }]}>{text}</Text></View>;
}

export function Loading() {
  const { t } = useSession();
  return <View style={s.center}><ActivityIndicator size="large" color={C.green} /><P muted>{t("loading")}</P></View>;
}

/** "Something went wrong" + the reason, so a problem can be told apart: (502) = server down, no code = no connection. */
export function ErrorBox({ onRetry, error }: { onRetry: () => void; error?: unknown }) {
  const { t } = useSession();
  const why = error === undefined ? "" : error instanceof HttpError ? ` (${error.status})` : `. ${t("serverUnreachable")}`;
  return <Card><P>{t("error") + why}</P><BigButton kind="secondary" label={t("retry")} onPress={onRetry} /></Card>;
}

/** Shown to guests on screens that need an account (alerts, advisor, the 7 AM message). */
export function SignInCard() {
  const { t } = useSession();
  return (
    <Card>
      <P>{t("signInToUse")}</P>
      <BigButton label={t("signIn")} onPress={() => router.push("/login")} />
    </Card>
  );
}

/** Small async hook: { data, error, loading, reload }. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  const reload = useCallback(() => {
    set((p) => ({ ...p, loading: true }));
    run().then((data) => set({ data, loading: false })).catch((error) => set({ error, loading: false }));
  }, [run]);
  useEffect(reload, [reload]);
  return { ...state, reload };
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  scroll: { padding: 16, gap: 14, paddingBottom: 40 },
  h1: { fontSize: 28, fontWeight: "800", color: C.ink },
  h2: { fontSize: 21, fontWeight: "700", color: C.ink },
  p: { fontSize: 18, lineHeight: 26, color: C.ink },
  card: { backgroundColor: C.card, borderRadius: 16, padding: 16, gap: 10, borderWidth: 1, borderColor: C.line },
  btn: { minHeight: 56, borderRadius: 14, alignItems: "center", justifyContent: "center", paddingHorizontal: 18, borderWidth: 2 },
  btnText: { fontSize: 19, fontWeight: "700" },
  chip: { minHeight: 48, paddingHorizontal: 16, borderRadius: 24, borderWidth: 2, borderColor: C.line, justifyContent: "center", backgroundColor: C.card },
  chipText: { fontSize: 18, color: C.ink, fontWeight: "600" },
  banner: { borderRadius: 12, padding: 12 },
  bannerText: { fontSize: 16, fontWeight: "700" },
  center: { alignItems: "center", gap: 12, padding: 32 },
});
