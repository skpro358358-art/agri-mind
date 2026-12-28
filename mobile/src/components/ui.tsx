import { router, usePathname } from "expo-router";
// Large, high-contrast building blocks. Minimum touch target 56 px, body text 18 px.
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import { ActivityIndicator, Image, Pressable, ScrollView, StyleSheet, Text, View, type ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { DEMO } from "@/lib/api";
import { HttpError } from "@/lib/cache";
import { useSession } from "@/lib/session";
import { accentFor, tint } from "@/lib/theme";

export const C = {
  bg: "#F6F7F2", card: "#FFFFFF", ink: "#14261A", muted: "#4A5A4F", line: "#D9DED6",
  green: "#1E6B3A", greenSoft: "#E3F1E7", up: "#0F7B3F", down: "#B3261E", stable: "#5A5F66",
  warn: "#8A5300", warnSoft: "#FFF1DB", sample: "#6B3FA0", sampleSoft: "#F1E9FB",
};
export const DIR_COLOR: Record<string, string> = { UP: C.up, DOWN: C.down, STABLE: C.stable };

// eslint-disable-next-line @typescript-eslint/no-require-imports
const LOGO = require("../../assets/logo.png");

const Accent = createContext<string>(C.green);

/** The logo, at the right. Tapping it goes Home. */
export function Logo({ height = 48 }: { height?: number }) {
  const { t } = useSession();
  return (
    <Pressable onPress={() => router.navigate("/")} accessibilityRole="link" accessibilityLabel={`${t("appName")} – ${t("home")}`}>
      <Image source={LOGO} style={{ width: Math.round(height * 2.245), height }} resizeMode="contain" accessibilityIgnoresInvertColors />
    </Pressable>
  );
}

/** A row that shows the logo itself (the crop chips) tells the screen, so the screen does not show a second one. */
const LogoSlot = createContext<{ claim: () => () => void; inHeader: boolean }>({ claim: () => () => undefined, inHeader: false });
export function useLogoInRow(active = true) {
  const { claim } = useContext(LogoSlot);
  useLayoutEffect(() => (active ? claim() : undefined), [claim, active]);
}
const useHeaderLogo = () => useContext(LogoSlot).inHeader;
/** The colour of the current tab (see lib/theme.ts). */
export const useAccent = () => useContext(Accent);

export function Screen({ children, scroll = true }: { children: ReactNode; scroll?: boolean }) {
  const { t } = useSession();
  const accent = accentFor(usePathname() ?? "/");
  const [rows, setRows] = useState(0);
  const claim = useCallback(() => {
    setRows((n) => n + 1);
    return () => setRows((n) => n - 1);
  }, []);
  const inHeader = rows === 0;
  const body = (
    <>
      {inHeader ? <View style={s.headerLogo}><Logo /></View> : null}
      {DEMO ? <Banner tone="sample" text={t("demoMode")} /> : null}
      {children}
    </>
  );
  return (
    <LogoSlot.Provider value={{ claim, inHeader }}>
    <Accent.Provider value={accent}>
      <SafeAreaView style={[s.screen, { backgroundColor: tint(accent, 0.06) }]} edges={["top", "left", "right"]}>
        <View style={{ height: 6, backgroundColor: accent }} />
        {scroll ? <ScrollView contentContainerStyle={s.scroll}>{body}</ScrollView> : <View style={s.scroll}>{body}</View>}
      </SafeAreaView>
    </Accent.Provider>
    </LogoSlot.Provider>
  );
}

export function H1({ children }: { children: ReactNode }) {
  const a = useAccent();
  const logo = useHeaderLogo();     // the logo sits at the top right: keep the title clear of it
  return (
    <View style={{ gap: 6, paddingRight: logo ? 120 : 0, minHeight: logo ? 48 : undefined }}>
      <Text style={[s.h1, { color: a }]} accessibilityRole="header">{children}</Text>
      <View style={{ height: 4, width: 64, borderRadius: 2, backgroundColor: a }} />
    </View>
  );
}
export function H2({ children }: { children: ReactNode }) {
  const a = useAccent();
  return <Text style={[s.h2, { color: a }]} accessibilityRole="header">{children}</Text>;
}
export const P = ({ children, muted, style }: { children: ReactNode; muted?: boolean; style?: object }) => (
  <Text style={[s.p, muted && { color: C.muted }, style]}>{children}</Text>
);

export function Card({ children, style, onPress }: { children: ReactNode; style?: ViewStyle; onPress?: () => void }) {
  const a = useAccent();
  const edge = { borderTopWidth: 5, borderTopColor: a };
  return onPress ? (
    <Pressable onPress={onPress} style={({ pressed }) => [s.card, edge, style, pressed && { opacity: 0.85 }]} accessibilityRole="button">
      {children}
    </Pressable>
  ) : (
    <View style={[s.card, edge, style]}>{children}</View>
  );
}

export function BigButton({ label, onPress, kind = "primary", disabled }: {
  label: string; onPress: () => void; kind?: "primary" | "secondary" | "danger"; disabled?: boolean;
}) {
  const a = useAccent();
  const bg = kind === "primary" ? a : kind === "danger" ? C.down : C.card;
  const fg = kind === "secondary" ? a : "#fff";
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityLabel={label}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, borderColor: kind === "secondary" ? a : bg },
        (pressed || disabled) && { opacity: 0.6 }]}>
      <Text style={[s.btnText, { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

export function Chip({ label, selected, onPress, color }: { label: string; selected?: boolean; onPress: () => void; color?: string }) {
  const accent = useAccent();
  const a = color ?? accent;
  return (
    <Pressable onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: !!selected }}
      style={[s.chip, { borderColor: tint(a, 0.45) }, selected && { backgroundColor: a, borderColor: a }]}>
      <Text style={[s.chipText, selected && { color: "#fff" }]}>{selected ? "✓ " : ""}{label}</Text>
    </Pressable>
  );
}

export function Banner({ text, tone = "warn" }: { text: string; tone?: "warn" | "sample" | "info" }) {
  const a = useAccent();
  const bg = tone === "sample" ? C.sampleSoft : tone === "warn" ? C.warnSoft : tint(a, 0.12);
  const fg = tone === "sample" ? C.sample : tone === "warn" ? C.warn : a;
  return <View style={[s.banner, { backgroundColor: bg }]}><Text style={[s.bannerText, { color: fg }]}>{text}</Text></View>;
}

export function Loading() {
  const { t } = useSession();
  const a = useAccent();
  return <View style={s.center}><ActivityIndicator size="large" color={a} /><P muted>{t("loading")}</P></View>;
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
  headerLogo: { position: "absolute", top: 12, right: 16, zIndex: 2 },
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
