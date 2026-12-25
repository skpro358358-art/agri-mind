// Demo mode (EXPO_PUBLIC_DEMO=1): lets the app run with no server, e.g. for the web preview.
// Prices are REAL MSAMB reports for 14–19 Dec 2026 (main yard + sub-yards). Forecasts and alerts are SAMPLES
// and are flagged is_synthetic, so the app shows the "sample data" badge on them.
// Other crops: REAL MSAMB main-yard reports captured 21 Dec 2026 (one day each). Exports: REAL UN Comtrade, June 2025, onion.
import type { AdvisorResult, AlertItem, Commodity, ExportCountry, ExportDestinations, Forecast, ForecastItem, Market, Me, Prefs,
  Prices } from "./types";

export const DEMO_COMMODITIES: Commodity[] = [
  { code: "onion", name: "Onion", category: "VEGETABLE", storage_loss_pct_week: 1, max_hold_days: 28,
    names: { hi: "प्याज", mr: "कांदा", gu: "ડુંગળી", kn: "ಈರುಳ್ಳಿ", te: "ఉల్లిపాయ", ta: "வெங்காயம்" } },
  { code: "tomato", name: "Tomato", category: "VEGETABLE", storage_loss_pct_week: 15, max_hold_days: 7,
    names: { hi: "टमाटर", mr: "टोमॅटो", gu: "ટામેટા", kn: "ಟೊಮ್ಯಾಟೊ", te: "టమాటా", ta: "தக்காளி" } },
  { code: "potato", name: "Potato", category: "VEGETABLE", storage_loss_pct_week: 1, max_hold_days: 28,
    names: { hi: "आलू", mr: "बटाटा", gu: "બટાકા", kn: "ಆಲೂಗಡ್ಡೆ", te: "బంగాళాదుంప", ta: "உருளைக்கிழங்கு" } },
  { code: "garlic", name: "Garlic", category: "VEGETABLE", storage_loss_pct_week: 0.5, max_hold_days: 28,
    names: { hi: "लहसुन", mr: "लसूण", gu: "લસણ", kn: "ಬೆಳ್ಳುಳ್ಳಿ", te: "వెల్లుల్లి", ta: "பூண்டு" } },
];

// [date, arrival qtl, modal Rs/qtl] main yard only, from MSAMB DataGridBind on 21 Dec 2026
const OTHER: Record<string, Record<number, [string, number, number][]>> = {
  tomato: { 2: [["2026-12-19", 3740, 505]], 4: [["2026-12-20", 3151, 1400]] },
  potato: { 4: [["2026-12-20", 10989, 2250]] },
  garlic: { 4: [["2026-12-20", 1641, 13000]] },
};

const DAYS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19"];

export const DEMO_MARKETS: Market[] = [
  { id: 1, name: "Lasalgaon", names: { mr: "लासलगाव", hi: "लासलगाव" }, tier: 1, district: "Nashik", state: "MH", sub_yards: 2 },
  { id: 2, name: "Pimpalgaon Baswant", names: { mr: "पिंपळगाव बसवंत", hi: "पिंपलगांव बसवंत" }, tier: 1, district: "Nashik", state: "MH", sub_yards: 1 },
  { id: 3, name: "Satana", names: { mr: "सटाणा", hi: "सटाणा" }, tier: 1, district: "Nashik", state: "MH", sub_yards: 0 },
  { id: 4, name: "Pune", names: { mr: "पुणे", hi: "पुणे" }, tier: 1, district: "Pune", state: "MH", sub_yards: 4 },
  { id: 5, name: "Solapur", names: { mr: "सोलापूर", hi: "सोलापुर" }, tier: 1, district: "Solapur", state: "MH", sub_yards: 0 },
];

// [arrival qtl (main yard + sub-yards), modal Rs/qtl (MAIN YARD only, null if it didn't report), main yard reported]
// per day; null = no report. Same rule as the live API (backend/app/api/public.py), from the MSAMB snapshot.
const REAL: Record<number, ([number, number | null, boolean] | null)[]> = {
  1: [[28050, 2250, true], [23827, 2351, true], [29419, 2251, true], [37605, 2100, true], [38281, 2051, true], [24712, 1950, true]],
  2: [[21165, 2252, true], [17416, 2280, true], [18959, 2151, true], [23165, 2001, true], [23594, 1950, true], [21756, 1850, true]],
  3: [[6149, 2007, true], [6905, 2017, true], [7745, 2011, true], [9585, 1960, true], [8710, 1838, true], null],
  4: [[10154, 2250, true], [10451, 2250, true], [10301, 2350, true], [14448, 2250, true], [642, null, false], [1012, null, false]],
  5: [[40020, 1900, true], [43207, 1700, true], [38584, 1700, true], [41865, 1650, true], [39763, 1600, true], [41919, 1650, true]],
};

export function demoPrices(id: number, crop = "onion"): Prices {
  const m = DEMO_MARKETS.find((x) => x.id === id) ?? DEMO_MARKETS[0];
  if (crop !== "onion") {
    return { market: { id: m.id, name: m.name, names: m.names }, commodity: crop, range: "1M", bucket: "day", is_synthetic: false,
             points: (OTHER[crop]?.[m.id] ?? []).map(([date, arr, modal]) => ({
               date, modal, min: null, max: null, arrival_qtl: arr, main_yard_reported: true, days: 1 })) };
  }
  return {
    market: { id: m.id, name: m.name, names: m.names }, commodity: "onion", range: "1M", bucket: "day", is_synthetic: false,
    points: DAYS.map((date, i) => {
      const r = REAL[m.id]?.[i];
      return r
        ? { date, modal: r[1], min: null, max: null, arrival_qtl: r[0], main_yard_reported: r[2], days: 1 }
        : { date, modal: null, min: null, max: null, arrival_qtl: null, main_yard_reported: false, days: 0 };
    }).filter((p) => p.modal != null || p.arrival_qtl != null),   // sub-yard-only days keep their arrivals
  };
}

const fc = (h: number, p10: number, p50: number, p90: number, direction: ForecastItem["direction"], confidence: number,
  drivers: ForecastItem["drivers"]): ForecastItem => ({
  horizon_days: h, target_date: "", p10, p50, p90, direction, confidence, low_confidence: confidence < 0.5, drivers, model: "sample",
});

const SAMPLE_FC: Record<number, ForecastItem[]> = {
  1: [fc(7, 1780, 1950, 2150, "STABLE", 0.48, [{ key: "arrivals", impact_pct: -3 }, { key: "price_trend", impact_pct: -2 }]),
      fc(14, 1700, 1990, 2300, "STABLE", 0.41, [{ key: "season", impact_pct: 2 }]),
      fc(28, 1650, 2080, 2550, "UP", 0.58, [{ key: "season", impact_pct: 5 }, { key: "arrivals", impact_pct: 3 }])],
  5: [fc(7, 1480, 1620, 1780, "STABLE", 0.55, [{ key: "arrivals", impact_pct: -2 }]),
      fc(14, 1420, 1640, 1900, "STABLE", 0.47, [{ key: "season", impact_pct: 1 }]),
      fc(28, 1380, 1720, 2100, "UP", 0.52, [{ key: "season", impact_pct: 4 }])],
};

export function demoForecast(id: number, crop = "onion"): Forecast | null {
  const items = crop === "onion" ? SAMPLE_FC[id] : undefined;
  if (!items) return null;
  return { issue_date: "2026-12-19", market_id: id, is_synthetic: true,
           disclaimer: "Forecasts are probabilistic estimates, not guaranteed prices. Not financial advice.",
           price: items, arrival: [] };
}

export const DEMO_ME: Me = { id: "demo", role: "FARMER", language: "mr",
  subscriptions: [{ commodity: "onion", market_id: 1, market: "Lasalgaon", names: { mr: "लासलगाव", hi: "लासलगाव" } },
                  { commodity: "onion", market_id: 5, market: "Solapur", names: { mr: "सोलापूर", hi: "सोलापुर" } },
                  { commodity: "onion", market_id: 4, market: "Pune", names: { mr: "पुणे", hi: "पुणे" } }] };

const ALERT_TEXT: Record<string, string> = {
  en: "Price moved -4% since the last report (sample)",
  hi: "पिछली रिपोर्ट से भाव -4% बदला (नमूना)",
  mr: "मागील अहवालापासून दर -4% बदलला (नमुना)",
  gu: "છેલ્લા અહેવાલથી ભાવ -4% બદલાયો (નમૂનો)",
  kn: "ಕೊನೆಯ ವರದಿಯಿಂದ ಬೆಲೆ -4% ಬದಲಾಗಿದೆ (ಮಾದರಿ)",
  te: "గత నివేదిక నుంచి ధర -4% మారింది (నమూనా)",
  ta: "கடந்த அறிக்கையிலிருந்து விலை -4% மாறியது (மாதிரி)",
};
export const demoAlerts = (lang: string): AlertItem[] => [
  { date: "2026-12-20", market_id: 1, severity: "WARN", kind: "PCT_CHANGE", text: ALERT_TEXT[lang] ?? ALERT_TEXT.en, commodity: "onion" },
];

export const DEMO_PREFS: Prefs = { daily_brief: true, brief_local_time: "07:00:00", quiet_start: "21:00:00", quiet_end: "06:30:00", channels: ["push"] };

export function demoAdvisor(quantity: number, lossPctWeek: number, transport: Record<number, number>, lang = "en",
  crop = "onion"): AdvisorResult {
  const rows = DEMO_ME.subscriptions.flatMap(({ market_id, market: en, names }) => {
    const market = names?.[lang] ?? en;
    const t = transport[market_id] ?? 0;
    const last = [...demoPrices(market_id, crop).points].reverse().find((p) => p.modal != null);
    // like the server: the main yard's last report (within the demo's week), with its date
    const now = last?.modal != null ? [{ market_id, market, horizon_days: 0, price_date: last.date, p10: last.modal - t, p50: last.modal - t, p90: last.modal - t, confidence: null }] : [];
    const fut = (crop === "onion" ? SAMPLE_FC[market_id] ?? [] : []).map((f) => {
      const keep = 1 - (lossPctWeek / 100) * (f.horizon_days / 7);
      return { market_id, market, horizon_days: f.horizon_days, p10: f.p10 * keep - t, p50: f.p50 * keep - t, p90: f.p90 * keep - t, confidence: f.confidence };
    });
    return [...now, ...fut].map((r) => ({ ...r, p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90),
                                          total_rs_p50: Math.round(r.p50) * quantity }));
  });
  const options = rows.sort((a, b) => b.p50 - a.p50);
  const today = rows.filter((r) => r.horizon_days === 0).sort((a, b) => b.p50 - a.p50)[0] ?? null;
  return { best: options[0], best_today: today, extra_vs_selling_today_rs: today ? (options[0].p50 - today.p50) * quantity : null,
           options, is_synthetic: true, note: "Decision support only." };
}

// REAL: UN Comtrade public preview, reporter India (699), HS 070310, June 2025 (the 12 partners in that response).
const JUNE_2025: [string, string, number, number, number][] = [
  ["LKA", "Sri Lanka", 21678.0, 6762772, 21.6], ["MYS", "Malaysia", 21374.1, 6376867, 21.3],
  ["ARE", "United Arab Emirates", 19301.5, 4618361, 19.3], ["NPL", "Nepal", 10068.7, 1781529, 10.0],
  ["KWT", "Kuwait", 5016.5, 1463339, 5.0], ["QAT", "Qatar", 5053.5, 1424288, 5.0], ["OMN", "Oman", 3391.5, 1004215, 3.4],
  ["SGP", "Singapore", 3182.6, 810396, 3.2], ["VNM", "Viet Nam", 3623.2, 710361, 3.6], ["BHR", "Bahrain", 2073.5, 560115, 2.1],
  ["GBR", "United Kingdom", 1056.2, 427840, 1.1], ["MUS", "Mauritius", 1064.0, 401965, 1.1],
];
const TOTAL_V = JUNE_2025.reduce((a, r) => a + r[3], 0);

export function demoExports(crop: string): ExportDestinations {
  const base = { commodity: crop, names: DEMO_COMMODITIES.find((c) => c.code === crop)?.names ?? {},
                 source: "UN Comtrade (India's reported exports)", fx: null, is_sample: false };
  if (crop !== "onion") return { ...base, period: null, india_policy: [], domestic_7d: null, destinations: [] };
  return {
    ...base, period: { from: "2025-06-01", to: "2025-06-01", months: 1 },
    totals: { qty_t: Math.round(10 * JUNE_2025.reduce((a, r) => a + r[2], 0)) / 10, value_usd: TOTAL_V, n_countries: JUNE_2025.length },
    india_policy: [{ type: "EXPORT_DUTY", from: "2025-04-01", to: null, value: 0, unit: "PERCENT" }],
    domestic_7d: { modal_rs_qtl: 1950, to: "2026-12-19", markets: 5, is_synthetic: false },   // arrival-weighted REAL table above
    destinations: JUNE_2025.map(([iso3, name, q, v, sh]) => ({
      iso3, name, qty_t: q, value_usd: v, unit_value_usd_t: Math.round((v / q) * 10) / 10, share_qty_pct: sh,
      share_value_pct: Math.round((1000 * v) / TOTAL_V) / 10, change_qty_pct: null, months_with_trade: 1,
      last_month: "2025-06-01", rules: [] })),
  };
}

export function demoExportCountry(crop: string, iso3: string): ExportCountry {
  const r = crop === "onion" ? JUNE_2025.find((x) => x[0] === iso3) : undefined;
  return { commodity: crop, iso3, country: r?.[1] ?? iso3, rules: [], forecast: [],
           monthly: r ? [{ month: "2025-06-01", qty_t: r[2], value_usd: r[3], unit_value_usd_t: Math.round((r[3] / r[2]) * 10) / 10,
                           share_pct: r[4] }] : [] };
}
