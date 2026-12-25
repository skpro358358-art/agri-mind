/// <reference types="jest" />
import { LANGS, STRINGS, translate } from "../src/lib/i18n";

describe("translations", () => {
  const en = Object.keys(STRINGS.en);
  it.each(["hi", "mr", "gu", "kn", "te", "ta"] as const)("%s has every English key, none empty, same {placeholders}", (lang) => {
    for (const k of en) {
      const v = STRINGS[lang][k as keyof typeof STRINGS.en];
      expect(v).toBeTruthy();
      const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
      expect(ph(v)).toBe(ph(STRINGS.en[k as keyof typeof STRINGS.en]));
    }
  });
  it("fills placeholders", () => {
    expect(translate("mr", "inDays", { n: 7 })).toBe("7 दिवसांत");
    expect(translate("en", "confidence", { n: 72 })).toBe("confidence 72%");
  });
  it("offers Marathi first and all 7 languages", () => {
    expect(LANGS[0].code).toBe("mr");
    expect(LANGS.map((l) => l.code).sort()).toEqual(["en", "gu", "hi", "kn", "mr", "ta", "te"]);
  });
  it("new languages use their own script, not English", () => {
    const script: Record<string, RegExp> = { gu: /[\u0A80-\u0AFF]/, kn: /[\u0C80-\u0CFF]/, te: /[\u0C00-\u0C7F]/, ta: /[\u0B80-\u0BFF]/ };
    for (const [lang, re] of Object.entries(script)) {
      for (const k of ["today", "forecast", "listen", "exportMarkets", "noOutlook"] as const) {
        expect(STRINGS[lang as keyof typeof STRINGS][k]).toMatch(re);
      }
    }
    expect(translate("ta", "policy_MEP", { v: 550 })).toBe("குறைந்தபட்ச ஏற்றுமதி விலை $550/டன்");
  });
  it("driver labels exist for every backend driver key", () => {
    for (const k of ["export_policy", "govt_buffer", "weather", "arrivals", "price_trend", "festivals", "season", "export_demand", "data_coverage"]) {
      expect(STRINGS.mr[`driver_${k}` as keyof typeof STRINGS.en]).toBeTruthy();
    }
  });
});


test("starting language: phone's Indian language, Marathi otherwise, or what the build fixes", () => {
  const { startLang } = require("../src/lib/i18n");
  expect(startLang("hi")).toBe("hi");
  expect(startLang("en")).toBe("mr");          // farmer builds don't start in English
  expect(startLang("fr")).toBe("mr");
  expect(startLang("hi", "en")).toBe("en");    // web demo
  expect(startLang("hi", "xx")).toBe("hi");    // unknown build value ignored
});
