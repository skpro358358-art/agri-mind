// One colour per tab. A screen takes the colour of its tab (headings, card edges, chips, buttons, bars), so every
// page is colourful and you always see which part of the app you are in. All pass 4.4:1 or better on white for text.
export const TAB_COLOR = {
  index: "#1B5E20",      // Home: green
  dashboard: "#AD1457",  // Today: pink
  markets: "#1565C0",    // Markets: blue
  advisor: "#C43E00",    // Sell/Hold: orange
  global: "#00796B",     // Global: teal
  supply: "#6B7A00",     // Supply: olive
  exports: "#5E35B1",    // Exports: violet
  alerts: "#A15C00",     // Alerts: amber
  settings: "#455A64",   // Settings: slate
} as const;
export type TabName = keyof typeof TAB_COLOR;

/** The tab colour for a route path ("/market/12" belongs to Markets, "/exports/MYS" to Exports). */
export function accentFor(path: string): string {
  const seg = path.replace(/^\/+/, "").split("/")[0] ?? "";
  if (seg === "" ) return TAB_COLOR.index;
  if (seg === "market" || seg === "markets") return TAB_COLOR.markets;
  if (seg === "accuracy") return TAB_COLOR.dashboard;
  if (seg in TAB_COLOR) return TAB_COLOR[seg as TabName];
  return TAB_COLOR.index;
}

/** A pale tint of a colour for backgrounds ("#RRGGBB" + alpha). */
export const tint = (hex: string, alpha = 0.12) => hex + Math.round(alpha * 255).toString(16).padStart(2, "0");
