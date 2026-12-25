import type { Lang } from "./i18n";

const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
  mr: ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट", "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"],
  gu: ["જાન્યુ", "ફેબ્રુ", "માર્ચ", "એપ્રિલ", "મે", "જૂન", "જુલાઈ", "ઑગસ્ટ", "સપ્ટે", "ઑક્ટો", "નવે", "ડિસે"],
  kn: ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"],
  te: ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబరు", "అక్టోబరు", "నవంబరు", "డిసెంబరు"],
  ta: ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
};

/** "2025-06-01" -> "Jun 2025" in the user's language. */
export function monthYear(iso: string, lang: Lang): string {
  const [y, m] = iso.slice(0, 7).split("-").map(Number);
  return `${MONTHS[lang][m - 1]} ${y}`;
}

/** Large quantities in Indian style: 21678 -> "21,678". */
export const qty = (n: number | null | undefined): string => (n == null ? "–" : indianGroup(n));

/** US dollars, whole: 6762772 -> "$6.76 M", 810396 -> "$810 K". */
export function usd(n: number | null | undefined): string {
  if (n == null) return "–";
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(2)} M`;
  if (Math.abs(n) >= 1e3) return `$${Math.round(n / 1e3)} K`;
  return `$${Math.round(n)}`;
}

/** Indian digit grouping without relying on Intl (not complete on every Android engine): 123456 -> "1,23,456". */
export function indianGroup(n: number): string {
  const neg = n < 0;
  const s = Math.round(Math.abs(n)).toString();
  if (s.length <= 3) return (neg ? "-" : "") + s;
  const last3 = s.slice(-3);
  const rest = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return (neg ? "-" : "") + rest + "," + last3;
}

export const rupees = (n: number | null | undefined): string => (n == null ? "–" : "₹" + indianGroup(n));

export const pct = (n: number | null | undefined, digits = 1): string =>
  n == null ? "" : `${n > 0 ? "+" : ""}${n.toFixed(digits)}%`;

/** "2026-12-19" -> "19 Dec" / "19 डिसेंबर". Parsed as a calendar date (no timezone shift). */
export function dayMonth(iso: string, lang: Lang): string {
  const [, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[lang][m - 1]}`;
}

export function changePct(latest: number | null | undefined, prev: number | null | undefined): number | null {
  if (latest == null || prev == null || prev === 0) return null;
  return (latest / prev - 1) * 100;
}

export const DIRECTION_ARROW: Record<string, string> = { UP: "▲", DOWN: "▼", STABLE: "▶" };

/** A market can be subscribed for several crops: show each market once, for the crop picked above. */
export function uniqueMarkets<T extends { market_id: number }>(subs: T[]): T[] {
  const seen = new Set<number>();
  return subs.filter((s) => (seen.has(s.market_id) ? false : (seen.add(s.market_id), true)));
}

/** Subscriptions after following / unfollowing one market for one crop; other crops and markets are kept. Max 20. */
export function toggleSubscription(subs: { market_id: number; commodity: string }[], marketId: number, crop: string) {
  const keep = subs.map((s) => ({ market_id: s.market_id, commodity: s.commodity }));
  const has = keep.some((s) => s.market_id === marketId && s.commodity === crop);
  return has ? keep.filter((s) => !(s.market_id === marketId && s.commodity === crop))
             : [...keep, { market_id: marketId, commodity: crop }].slice(0, 20);
}
