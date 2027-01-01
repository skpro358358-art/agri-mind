// HS / HSN code search (pure, tested): matches a code prefix ("0703", "0703 10") or all words of a name
// in the description, the six-digit heading or the local names ("kanda", "कांदा", "alphonso mango").
import type { HsCode } from "./types";

const fold = (s: string) => s.toLowerCase().normalize("NFC");

export function formatCode(c: string): string {
  return c.length === 8 ? `${c.slice(0, 4)} ${c.slice(4, 6)} ${c.slice(6)}` : c;
}

export function searchCodes(items: HsCode[], query: string, limit = 60): HsCode[] {
  const q = fold(query.trim());
  if (!q) return items.slice(0, limit);
  const digits = q.replace(/[\s.]/g, "");
  if (/^\d+$/.test(digits)) return items.filter((i) => i.code.startsWith(digits)).slice(0, limit);
  const words = q.split(/\s+/).filter(Boolean);
  const scored = items.map((i) => {
    const kw = i.keywords.map(fold);
    const hay = [fold(i.description), fold(i.hs6_description), fold(i.heading_description), ...kw].join(" | ");
    if (!words.every((w) => hay.includes(w))) return null;
    // a local-name or start-of-description hit ranks first, fresh produce before processed forms
    const score = (kw.some((k) => words.every((w) => k.includes(w))) ? 0 : 2)
      + (fold(i.description).startsWith(words[0]) ? 0 : 1);
    return { i, score };
  }).filter((x): x is { i: HsCode; score: number } => x != null);
  return scored.sort((a, b) => a.score - b.score || a.i.code.localeCompare(b.i.code)).slice(0, limit).map((x) => x.i);
}
