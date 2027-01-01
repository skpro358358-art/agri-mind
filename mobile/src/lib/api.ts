import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { Platform } from "react-native";

import { cachedGet, HttpError, type CachedResult } from "./cache";
import * as demo from "./demo";
import { type AdvisorBase, combineAdvisor, filterMarkets, staticPath } from "./static";
import type { AdvisorResult, AlertItem, Commodity, ExportCountry, ExportDestinations, Forecast, Market, Me, Prefs, Prices, Range, CropSupply, DubaiOutlook, WorldExporters, MarketCompare, Accuracy, ColdStorage, OnionBalance, WeatherReport, Competitors, WorldOnion, Costs, Eway, Satellite, GovBuffer, DistrictStats, OnionStorage, BestMarketSnapshot, DistrictMap, HsCodes, Varieties } from "./types";

export const DEMO = process.env.EXPO_PUBLIC_DEMO === "1";
// Build-time default. An empty EXPO_PUBLIC_API_URL (the "laptop" build) means: ask on first launch (src/app/server.tsx).
// "same-origin" (the website build): the API is served from the same address as the app (nginx proxies /v1).
const RAW_API_URL: string =
  process.env.EXPO_PUBLIC_API_URL ?? (Constants.expoConfig?.extra as { apiUrl?: string } | undefined)?.apiUrl ?? "http://localhost:8000";
export const SAME_ORIGIN = RAW_API_URL === "same-origin";
/** "static" (GitHub Pages): no server; the data are JSON files under <site>/data/, refreshed every morning. */
export const STATIC = RAW_API_URL === "static";
const BASE_PATH = process.env.EXPO_PUBLIC_BASE_PATH || "/";        // e.g. "/agri-mind/" for <user>.github.io/agri-mind
const dataUrl = (file: string) =>
  (typeof window !== "undefined" && window.location ? window.location.origin : "") + BASE_PATH + "data/" + file;
/** Accounts (email + password). Off for now: anyone can use the app without registering. Build with EXPO_PUBLIC_LOGIN=1 to turn on. */
export const LOGIN_ENABLED = process.env.EXPO_PUBLIC_LOGIN === "1";
export const BUILD_API_URL: string = SAME_ORIGIN
  ? (typeof window !== "undefined" && window.location ? window.location.origin : "")
  : RAW_API_URL;
let apiUrl = BUILD_API_URL;
export const getApiUrl = () => apiUrl;
export const setApiUrl = (url: string) => {
  apiUrl = url;
};

// Storage that never throws (offline cache is a convenience; the app works without it).
const safeStore = {
  getItem: (k: string) => AsyncStorage.getItem(k).catch(() => null),
  setItem: (k: string, v: string) => AsyncStorage.setItem(k, v).catch(() => undefined),
};

let token: string | null = null;
export const setToken = (t: string | null) => {
  token = t;
};

// With the token, the app version and platform: the owner's user list shows who is on which version (app.users).
const APP_VERSION = Constants.expoConfig?.version ?? "";
const auth = (): Record<string, string> =>
  token ? { Authorization: `Bearer ${token}`, "X-App-Version": APP_VERSION, "X-App-Platform": Platform.OS } : {};
const wrap = <T,>(data: T): CachedResult<T> => ({ data, fromCache: false, offline: false, savedAt: Date.now() });

function get<T>(path: string, withAuth = false): Promise<CachedResult<T>> {
  if (STATIC) return cachedGet<T>(dataUrl(staticPath(path)), {}, safeStore, fetch);
  return cachedGet<T>(apiUrl + path, withAuth ? auth() : {}, safeStore, fetch);
}

async function staticAdvisor(quantity: number, loss: number, transport: Record<number, number>, lang: string, crop: string) {
  const [markets, notes, ...bases] = await Promise.all([
    get<Market[]>("/v1/markets?state=MH"),
    get<Record<string, string>>("/v1/advisor_notes"),
    ...Object.keys(transport).slice(0, 15).map((id) =>
      get<AdvisorBase>(`/v1/advisor/${crop}/${id}`).then((r) => r.data).catch(() => null)),
  ]);
  const byId = new Map(markets.data.map((m) => [m.id, m]));
  const name = (id: number) => byId.get(id)?.names?.[lang] || byId.get(id)?.name || String(id);
  return combineAdvisor(bases, name, transport, loss, quantity, notes.data[lang] || notes.data.en || "");
}

async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(apiUrl + path, {
    method,
    headers: { "Content-Type": "application/json", ...auth() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = await res.json();
    } catch {
      /* empty */
    }
    throw new HttpError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** When the website's data were last refreshed (static site only). */
export const siteMeta = () => get<{ generated_at: string; latest_price_date: string; latest_forecast_date: string | null }>("/v1/meta");

export const api = {
  markets: (q = "", state = "MH", limit = 200): Promise<CachedResult<Market[]>> =>
    DEMO
      ? Promise.resolve(wrap(demo.DEMO_MARKETS.filter((m) => !q || m.name.toLowerCase().includes(q.toLowerCase()) || (m.names.mr ?? "").includes(q))))
      : STATIC ? get<Market[]>(`/v1/markets?state=${state}`).then((r) => ({ ...r, data: filterMarkets(r.data, q, limit) }))
      : get(`/v1/markets?state=${state}&limit=${limit}&with_data=${state === "MH" ? "false" : "true"}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  commodities: (): Promise<CachedResult<Commodity[]>> =>
    DEMO ? Promise.resolve(wrap(demo.DEMO_COMMODITIES)) : get("/v1/commodities"),
  prices: (id: number, range: Range, crop = "onion"): Promise<CachedResult<Prices>> =>
    DEMO ? Promise.resolve(wrap(demo.demoPrices(id, crop))) : get(`/v1/markets/${id}/prices?range=${range}&commodity=${crop}`),
  /** Price by type and variety; null when the market reported nothing in 30 days (404). */
  varieties: async (id: number, crop = "onion"): Promise<CachedResult<Varieties> | null> => {
    if (DEMO) return null;
    try {
      return await get<Varieties>(`/v1/markets/${id}/varieties?commodity=${crop}`);
    } catch {
      return null;
    }
  },
  forecast: async (id: number, lang: string, crop = "onion"): Promise<CachedResult<Forecast | null>> => {
    if (DEMO) return wrap(demo.demoForecast(id, crop));
    try {
      return await get<Forecast>(`/v1/markets/${id}/forecast?lang=${lang}&commodity=${crop}`);
    } catch (e) {
      if (e instanceof HttpError && e.status === 404) return wrap(null);
      throw e;
    }
  },
  register: (body: { email: string; password: string; consent_version: string; language: string; role: string }) =>
    DEMO ? Promise.resolve({ token: "demo", new_user: true, role: "FARMER", user_id: "demo" })
      : send<AuthResult>("POST", "/v1/auth/register", body),
  login: (email: string, password: string) =>
    DEMO ? Promise.resolve({ token: "demo", new_user: false, role: "FARMER", user_id: "demo" })
      : send<AuthResult>("POST", "/v1/auth/login", { email, password }),
  changePassword: (old_password: string, new_password: string) =>
    DEMO ? Promise.resolve({ changed: true }) : send<{ changed: boolean }>("POST", "/v1/auth/password", { old_password, new_password }),
  me: (): Promise<CachedResult<Me>> => (DEMO ? Promise.resolve(wrap(demo.DEMO_ME)) : get("/v1/me", true)),
  patchMe: (body: Record<string, unknown>) => (DEMO ? Promise.resolve(demo.DEMO_ME) : send<Me>("PATCH", "/v1/me", body)),
  setSubscriptions: (marketIds: number[], crop = "onion") =>
    DEMO ? Promise.resolve([]) : send("PUT", "/v1/me/subscriptions", marketIds.map((market_id) => ({ market_id, commodity: crop }))),
  districts: (state: string): Promise<CachedResult<{ state: string; districts: string[] }>> =>
    DEMO ? Promise.resolve(wrap({ state, districts: ["Ahilyanagar", "Nashik", "Pune", "Solapur"] })) : get(`/v1/districts?state=${state}`),
  states: (): Promise<CachedResult<{ code: string; name: string; markets?: number }[]>> =>
    DEMO ? Promise.resolve(wrap([{ code: "MH", name: "Maharashtra" }])) : get("/v1/states"),
  /** Replaces the whole list (all crops), so callers pass every subscription they want to keep. */
  putSubscriptions: (subs: { market_id: number; commodity: string }[]) =>
    DEMO ? Promise.resolve([]) : send("PUT", "/v1/me/subscriptions", subs),
  prefs: (): Promise<CachedResult<Prefs>> => (DEMO ? Promise.resolve(wrap(demo.DEMO_PREFS)) : get("/v1/me/notification-prefs", true)),
  putPrefs: (p: Prefs) => (DEMO ? Promise.resolve(p) : send<Prefs>("PUT", "/v1/me/notification-prefs", p)),
  alerts: (lang: string): Promise<CachedResult<AlertItem[]>> => (DEMO ? Promise.resolve(wrap(demo.demoAlerts(lang))) : get("/v1/me/alerts", true)),
  advisor: (quantity: number, lossPctWeek: number, transport: Record<number, number>, lang: string, crop = "onion"): Promise<AdvisorResult> =>
    DEMO ? Promise.resolve(demo.demoAdvisor(quantity, lossPctWeek, transport, lang, crop))
      : STATIC ? staticAdvisor(quantity, lossPctWeek, transport, lang, crop)
      : send<AdvisorResult>("POST", "/v1/advisor", {
          commodity: crop, quantity_qtl: quantity, storage_loss_pct_per_week: lossPctWeek, lang,
          options: Object.entries(transport).map(([id, t]) => ({ market_id: Number(id), transport_rs_per_qtl: t })),
        }),
  compare: (crop: string, state = "MH"): Promise<CachedResult<MarketCompare>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/compare/${crop}?state=${state}`),
  accuracy: (crop: string): Promise<CachedResult<Accuracy>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/accuracy/${crop}`),
  dubai: (): Promise<CachedResult<DubaiOutlook>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/exports/onion/dubai"),
  onionDistricts: (state = "MH"): Promise<CachedResult<DistrictStats>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/supply/onion/districts?state=${state}`),
  govBuffer: (): Promise<CachedResult<GovBuffer>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/gov/onion/buffer`),
  hscodes: (): Promise<CachedResult<HsCodes>> => (DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/hscodes")),
  districtMap: (state: string): Promise<CachedResult<DistrictMap>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/geo/districts/${state}`),
  satellite: (state = "MH"): Promise<CachedResult<Satellite>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/satellite?state=${state}`),
  eway: (state = "MH"): Promise<CachedResult<Eway>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/eway?state=${state}`),
  competitors: (): Promise<CachedResult<Competitors>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/exports/onion/competitors"),
  worldExporters: (year?: number): Promise<CachedResult<WorldExporters>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(year ? `/v1/world/onion/exporters?year=${year}` : "/v1/world/onion/exporters"),
  worldOnion: (): Promise<CachedResult<WorldOnion>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/world/onion"),
  bestMarket: (crop: string): Promise<CachedResult<BestMarketSnapshot>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/bestmarket/${crop}`),
  costs: (): Promise<CachedResult<Costs>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/costs"),
  weather: (state = "MH"): Promise<CachedResult<WeatherReport>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/weather?state=${state}`),
  onionBalance: (): Promise<CachedResult<OnionBalance>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/supply/onion/balance"),
  onionStorage: (): Promise<CachedResult<OnionStorage>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/supply/onion/storage"),
  coldStorage: (): Promise<CachedResult<ColdStorage>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get("/v1/supply/storage/cold"),
  supply: (crop: string): Promise<CachedResult<CropSupply>> =>
    DEMO ? Promise.reject(new HttpError(404, null)) : get(`/v1/supply/${crop}`),
  exports: (crop: string): Promise<CachedResult<ExportDestinations>> =>
    DEMO ? Promise.resolve(wrap(demo.demoExports(crop))) : get(`/v1/exports/${crop}/destinations`),
  exportCountry: (crop: string, iso3: string): Promise<CachedResult<ExportCountry>> =>
    DEMO ? Promise.resolve(wrap(demo.demoExportCountry(crop, iso3))) : get(`/v1/exports/${crop}/countries/${iso3}`),
  registerDevice: (fcm_token: string, platform: string) =>
    DEMO ? Promise.resolve() : send("POST", "/v1/me/devices", { fcm_token, platform }),
  exportData: () => (DEMO ? Promise.resolve({ demo: true }) : send<Record<string, unknown>>("GET", "/v1/me/export")),
  deleteMe: () => (DEMO ? Promise.resolve() : send("DELETE", "/v1/me")),
};

export type AuthResult = { token: string; new_user: boolean; role: string; user_id: string };

export const CONSENT_VERSION = "2026-12-v3";
