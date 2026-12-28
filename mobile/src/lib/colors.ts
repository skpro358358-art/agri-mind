// Fixed colours for the dashboard (checked for colour-blind separation with the dataviz validator, light surface).
// Every coloured mark also carries a text label, so colour is never the only cue.

/** One colour per crop, used wherever crops are compared. */
export const CROP_COLOR: Record<string, string> = {
  onion: "#7B2D8E",    // purple
  tomato: "#D7263D",   // red
  potato: "#C77C02",   // amber
  garlic: "#00977F",   // teal
};
export const cropColor = (code: string) => CROP_COLOR[code] ?? "#1E6B3A";

/** Onion types in the colour of the onion. White onion is drawn pale with a dark outline; "not stated" is neutral gray. */
export const TYPE_COLOR: Record<string, { fill: string; stroke?: string }> = {
  red: { fill: "#C62828" },
  white: { fill: "#E9E0C9", stroke: "#8D7F5C" },
  small: { fill: "#8E24AA" },
  organic: { fill: "#00897B" },
  unstated: { fill: "#90A4AE" },
};

/** Rise green, fall red (always with ▲ / ▼ and a word). */
export const UP = "#0F7B3F";
export const DOWN = "#B3261E";
