import AsyncStorage from "@react-native-async-storage/async-storage";
import { getLocales } from "expo-localization";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { BUILD_API_URL, DEMO, setApiUrl, setToken } from "./api";
import { unitRupees, UNITS, type Unit } from "./format";
import { startLang, translate, type Key, type Lang } from "./i18n";

interface Session {
  ready: boolean;
  lang: Lang;
  token: string | null;
  onboarded: boolean;
  /** Browsing without an account: markets live on this device; personal features ask to sign in. */
  guest: boolean;
  role: string;
  pendingMarkets: number[];
  crop: string;
  server: string;
  setServer: (url: string) => Promise<void>;
  setCrop: (c: string) => void;
  setLang: (l: Lang) => void;
  setRole: (r: string) => void;
  setPendingMarkets: (ids: number[]) => void;
  signIn: (token: string) => Promise<void>;
  finishOnboarding: () => Promise<void>;
  continueAsGuest: () => Promise<void>;
  signOut: () => Promise<void>;
  t: (key: Key, vars?: Record<string, string | number>) => string;
  /** Price unit chosen in Settings (₹ per quintal, tonne or kg). */
  unit: Unit;
  setUnit: (u: Unit) => void;
  /** A ₹-per-quintal price in the chosen unit, with the unit: "₹16,500/t". unitless=true leaves the unit off. */
  price: (vQtl: number | null | undefined, unitless?: boolean) => string;
  /** "/qtl", "/t" or "/kg" in the app language. */
  per: string;
}

const Ctx = createContext<Session | null>(null);
const K = { lang: "s:lang", token: "s:token", onboarded: "s:onboarded", role: "s:role", crop: "s:crop", server: "s:server",
            markets: "s:markets", unit: "s:unit" };

const deviceLang = (): Lang => startLang(getLocales()[0]?.languageCode ?? "", process.env.EXPO_PUBLIC_DEFAULT_LANG);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>("mr");
  const [token, setTok] = useState<string | null>(null);
  const [onboarded, setOnboarded] = useState(false);
  const [role, setRoleState] = useState("FARMER");
  const [pendingMarkets, setPendingState] = useState<number[]>([]);
  const [crop, setCropState] = useState("onion");
  const [server, setServerState] = useState(BUILD_API_URL);
  const [unit, setUnitState] = useState<Unit>("qtl");

  useEffect(() => {
    (async () => {
      // Storage can be unavailable (private browsing, sandboxed web views): fall back to defaults instead of hanging.
      const read = (k: string) => AsyncStorage.getItem(k).catch(() => null);
      const [l, tk, ob, r, cr, sv, mk, un] = await Promise.all(
        [K.lang, K.token, K.onboarded, K.role, K.crop, K.server, K.markets, K.unit].map(read));
      if (cr) setCropState(cr);
      if (un && (UNITS as string[]).includes(un)) setUnitState(un as Unit);
      try {
        const ids = mk ? (JSON.parse(mk) as unknown) : [];
        if (Array.isArray(ids)) setPendingState(ids.filter((x): x is number => Number.isInteger(x)).slice(0, 20));
      } catch {
        /* ignore a damaged value */
      }
      if (sv) {
        setServerState(sv);
        setApiUrl(sv);
      }
      setLangState((l as Lang) ?? deviceLang());
      const tok = tk ?? (DEMO ? "demo" : null);
      setTok(tok);
      setToken(tok);
      setOnboarded(ob === "1" || DEMO);
      if (r) setRoleState(r);
      setReady(true);
    })();
  }, []);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    void AsyncStorage.setItem(K.lang, l).catch(() => undefined);
  }, []);
  const setPendingMarkets = useCallback((ids: number[]) => {
    setPendingState(ids);
    void AsyncStorage.setItem(K.markets, JSON.stringify(ids)).catch(() => undefined);
  }, []);
  const setRole = useCallback((r: string) => {
    setRoleState(r);
    void AsyncStorage.setItem(K.role, r).catch(() => undefined);
  }, []);
  const setServer = useCallback(async (url: string) => {
    setServerState(url);
    setApiUrl(url);
    await AsyncStorage.setItem(K.server, url).catch(() => undefined);
  }, []);
  const setCrop = useCallback((c: string) => {
    setCropState(c);
    void AsyncStorage.setItem(K.crop, c).catch(() => undefined);
  }, []);
  const signIn = useCallback(async (tk: string) => {
    setTok(tk);
    setToken(tk);
    await AsyncStorage.setItem(K.token, tk).catch(() => undefined);
  }, []);
  const finishOnboarding = useCallback(async () => {
    setOnboarded(true);
    await AsyncStorage.setItem(K.onboarded, "1").catch(() => undefined);
  }, []);
  const continueAsGuest = useCallback(async () => {
    setOnboarded(true);
    await AsyncStorage.setItem(K.onboarded, "1").catch(() => undefined);
  }, []);
  const signOut = useCallback(async () => {
    setTok(null);
    setToken(null);
    setOnboarded(false);
    await AsyncStorage.multiRemove([K.token, K.onboarded]).catch(() => undefined);
  }, []);
  const t = useCallback((key: Key, vars?: Record<string, string | number>) => translate(lang, key, vars), [lang]);
  const setUnit = useCallback((u: Unit) => {
    setUnitState(u);
    void AsyncStorage.setItem(K.unit, u).catch(() => undefined);
  }, []);
  const per = translate(lang, unit === "t" ? "perT" : unit === "kg" ? "perKg" : "perQtl");
  const price = useCallback((v: number | null | undefined, unitless = false) =>
    unitRupees(v, unit) + (unitless || v == null ? "" : per), [unit, per]);

  const value = useMemo(
    () => ({ ready, lang, token, onboarded, guest: !token, role, pendingMarkets, crop, server, setServer, setCrop,
             setLang, setRole, setPendingMarkets, signIn, finishOnboarding, continueAsGuest, signOut, t, unit, setUnit, price, per }),
    [ready, lang, token, onboarded, role, pendingMarkets, crop, server, setServer, setCrop, setLang, setRole, setPendingMarkets, signIn,
     finishOnboarding, continueAsGuest, signOut, t, unit, setUnit, price, per],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession outside SessionProvider");
  return s;
}

/** Name in the user's language from a names map (crops, markets). Hindi falls back to Marathi (same script), then English. */
export function marketName(m: { name: string; names?: Record<string, string> }, lang: Lang): string {
  return m.names?.[lang] ?? (lang === "hi" ? m.names?.mr : undefined) ?? m.name;
}
