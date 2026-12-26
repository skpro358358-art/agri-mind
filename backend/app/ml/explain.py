"""Turn SHAP contributions into a few human drivers and a plain-language summary (7 languages).

Contributions are in log-ratio units and add up (with the bias) to the P50 prediction, so a driver's
impact is reported as (exp(sum of its features' contributions) - 1) * 100 %.
Wording is fixed templates, not free LLM text, so it can't invent reasons the model didn't use.
"""
from __future__ import annotations

import math

import pandas as pd

from app.core.lang import fill, pick

DRIVER_GROUPS: list[tuple[str, tuple[str, ...]]] = [
    ("export_policy", ("export_ban", "export_duty_pct", "mep_usd", "days_since_policy_change")),
    ("govt_buffer", ("buffer_release_active", "buffer_release_lmt", "buffer_procured_lmt", "procurement_price")),
    ("weather", ("rain_", "heavy_rain", "tmax_", "tmin_", "rh_", "heat_days", "cold_days", "fc_")),
    ("arrivals", ("arrival_",)),
    ("price_trend", ("modal_", "spread_ratio")),
    ("festivals", ("days_to_festival", "days_since_festival", "festival_within_7d", "is_public_holiday")),
    ("season", ("doy_", "woy_", "month", "season_", "dow")),
    ("export_demand", ("export_qty", "export_unit")),
    ("data_coverage", ("n_obs_28", "days_since_report", "main_reported")),
    ("market", ("group_id",)),
]

LABELS = {
    "export_policy": {"en": "Export policy", "hi": "निर्यात नीति", "mr": "निर्यात धोरण"},
    "govt_buffer": {"en": "Govt buffer stock", "hi": "सरकारी बफर स्टॉक", "mr": "सरकारी बफर साठा"},
    "weather": {"en": "Rain & weather in growing areas", "hi": "उत्पादन क्षेत्र में बारिश व मौसम",
                "mr": "उत्पादन भागातील पाऊस व हवामान"},
    "arrivals": {"en": "Arrivals", "hi": "आवक", "mr": "आवक"},
    "price_trend": {"en": "Recent price trend", "hi": "हाल का भाव रुझान", "mr": "अलीकडील दरांचा कल"},
    "festivals": {"en": "Festivals", "hi": "त्योहार", "mr": "सण-उत्सव"},
    "season": {"en": "Seasonal cycle", "hi": "मौसमी चक्र", "mr": "हंगामी चक्र"},
    "export_demand": {"en": "Export demand", "hi": "निर्यात मांग", "mr": "निर्यात मागणी"},
    "data_coverage": {"en": "Market reporting", "hi": "मंडी रिपोर्टिंग", "mr": "बाजार अहवाल"},
    "market": {"en": "Market-specific pattern", "hi": "मंडी का अपना पैटर्न", "mr": "बाजार समितीचा स्वतःचा कल"},
}
DIRECTION_WORDS = {"UP": {"en": "Up", "hi": "तेजी", "mr": "वाढ"},
                   "DOWN": {"en": "Down", "hi": "मंदी", "mr": "घट"},
                   "STABLE": {"en": "Stable", "hi": "स्थिर", "mr": "स्थिर"}}
LOW_CONF = {"en": "Low confidence – use with care.", "hi": "भरोसा कम – सावधानी से उपयोग करें।",
            "mr": "खात्री कमी – काळजीपूर्वक वापरा."}
DISCLAIMER = {"en": "Estimate, not a guaranteed price.", "hi": "यह अनुमान है, गारंटीड भाव नहीं।",
              "mr": "हा अंदाज आहे, हमीभाव नाही."}


def group_of(feature: str) -> str:
    for g, prefixes in DRIVER_GROUPS:
        if feature == g or any(feature == p or feature.startswith(p) for p in prefixes):
            return g
    return "market"


def drivers(contrib_row: pd.Series, top: int = 3, min_abs_pct: float = 0.5) -> list[dict]:
    sums: dict[str, float] = {}
    for f, v in contrib_row.items():
        if f == "_bias" or math.isnan(v):
            continue
        g = group_of(f)
        sums[g] = sums.get(g, 0.0) + float(v)
    items = [{"key": g, "impact_pct": round((math.exp(s) - 1) * 100, 1)} for g, s in sums.items()]
    items = [i for i in items if abs(i["impact_pct"]) >= min_abs_pct and i["key"] != "market"]
    return sorted(items, key=lambda i: -abs(i["impact_pct"]))[:top]


def _rs(x: float) -> str:
    return f"₹{x:,.0f}"


SUMMARY = {
    "en": "{name} {crop}: modal price expected around {p50}/qtl in {h} days (range {p10}–{p90}). "
          "Trend: {word}, confidence {conf}%. Main drivers: {reasons}.",
    "mr": "{name} {crop}: {h} दिवसांत सर्वसाधारण दर सुमारे {p50}/क्विंटल अपेक्षित ({p10}–{p90}). "
          "कल: {word}, खात्री {conf}%. मुख्य कारणे: {reasons}.",
    "hi": "{name} {crop}: {h} दिनों में मॉडल भाव लगभग {p50}/क्विंटल रहने का अनुमान ({p10}–{p90})। "
          "रुझान: {word}, भरोसा {conf}%। मुख्य कारण: {reasons}।",
}
ONION = {"en": "Onion", "hi": "प्याज", "mr": "कांदा", "gu": "ડુંગળી", "kn": "ಈರುಳ್ಳಿ", "te": "ఉల్లిపాయ", "ta": "வெங்காயம்"}
for _n, _t in (("LABELS", LABELS), ("DIRECTION_WORDS", DIRECTION_WORDS), ("LOW_CONF", LOW_CONF),
               ("DISCLAIMER", DISCLAIMER), ("SUMMARY", SUMMARY)):
    fill(_t, "explain." + _n)


def summary(market: dict, horizon: int, p10: float, p50: float, p90: float, dir_info: dict,
            drv: list[dict], lang: str = "en", crop: dict | None = None) -> str:
    lang = lang if lang in SUMMARY else "en"
    name = market.get(lang) or market["en"]
    crop_name = pick(crop or ONION, lang)
    if lang == "en":
        crop_name = crop_name.lower()
    reasons = ", ".join(f"{LABELS[d['key']][lang]} ({d['impact_pct']:+.0f}%)" for d in drv)
    tpl = SUMMARY[lang]
    if not reasons:
        # e.g. "no change" models: drop the "Main drivers" sentence instead of ending on a dash. In every language
        # it is the last sentence, right after "{conf}%" and its full stop (. or ।).
        end = tpl.index("{conf}%") + len("{conf}%") + 1
        tpl = tpl[:end]
    s = tpl.format(name=name, crop=crop_name, h=horizon, p50=_rs(p50), p10=_rs(p10), p90=_rs(p90),
                             word=DIRECTION_WORDS[dir_info["direction"]][lang],
                             conf=round(dir_info["confidence"] * 100), reasons=reasons)
    if dir_info.get("low_confidence"):
        s += " " + LOW_CONF[lang]
    return s + " " + DISCLAIMER[lang]
