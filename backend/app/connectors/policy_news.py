"""Turn policy/news headlines into candidate structured events.

Rule-based first pass (no paid API needed). Every candidate is stored with is_reviewed = false and
must be confirmed in admin before models use it; curated, reviewed events live in data/seed/policy_events.csv.
An LLM classifier can replace `classify` later (LLM_PROVIDER), with the same output and the same review step.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CROPS: list[tuple[str, re.Pattern]] = [   # first match wins; onion first because most policy news is about it
    ("onion", re.compile(r"\bonions?\b|प्याज|कांदा|कांद्या|ડુંગળી", re.IGNORECASE)),
    ("tomato", re.compile(r"\btomato(es)?\b|टमाटर|टोमॅटो", re.IGNORECASE)),
    ("potato", re.compile(r"\bpotato(es)?\b|आलू|बटाटा", re.IGNORECASE)),
    ("garlic", re.compile(r"\bgarlic\b|लहसुन|लसूण", re.IGNORECASE)),
    ("green_chilli", re.compile(r"\b(green )?chill?i(es)?\b|हरी मिर्च", re.IGNORECASE)),
    ("ginger", re.compile(r"\bginger\b|अदरक", re.IGNORECASE)),
    ("pomegranate", re.compile(r"\bpomegranates?\b|अनार|डाळिंब", re.IGNORECASE)),
    ("grapes", re.compile(r"\bgrapes?\b|अंगूर|द्राक्ष", re.IGNORECASE)),
    ("banana", re.compile(r"\bbananas?\b|केला|केळी", re.IGNORECASE)),
]
ONION = CROPS[0][1]
RULES: list[tuple[str, re.Pattern]] = [
    ("EXPORT_BAN_LIFTED", re.compile(r"(lift|remov|scrap|end)\w*\s.*\b(ban|prohibition)|ban\b.*\blift", re.IGNORECASE)),
    ("EXPORT_BAN", re.compile(r"\b(ban|prohibit)\w*\b.*\bexport|export\w*\b.*\b(ban|prohibit)", re.IGNORECASE)),
    ("MEP", re.compile(r"\bminimum export price\b|\bMEP\b", re.IGNORECASE)),
    ("EXPORT_DUTY", re.compile(r"\bexport (duty|tax)\b|\bduty on (onion )?export", re.IGNORECASE)),
    ("BUFFER_RELEASE", re.compile(r"\bbuffer\b.*\b(release|offload|sale|sell)|\b(release|offload|sale|sell)\w*\b.*\bbuffer", re.IGNORECASE)),
    ("BUFFER_PROCUREMENT", re.compile(r"\b(procure|procurement)\b", re.IGNORECASE)),
    ("STOCK_LIMIT", re.compile(r"\bstock limit", re.IGNORECASE)),
    ("IMPORTER_BAN", re.compile(r"\b(bangladesh|sri lanka|nepal|malaysia|uae)\b.*\b(ban|restrict|halt)\w*\b.*\bimport", re.IGNORECASE)),
]
PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|per ?cent)", re.IGNORECASE)
USD_T = re.compile(r"(?:\$|usd|us\$)\s?(\d{2,5})\s*(?:/|per)?\s*(?:tonne|ton|mt|t)\b", re.IGNORECASE)
WITHDRAW = re.compile(r"\b(withdraw|remov|scrap|abolish|nil)\w*", re.IGNORECASE)


@dataclass
class Candidate:
    event_type: str
    confidence: float
    value: float | None
    unit: str | None
    commodity: str = "onion"


def classify(headline: str) -> Candidate | None:
    crop = next((code for code, pat in CROPS if pat.search(headline)), None)
    if crop is None:
        return None
    for etype, pat in RULES:
        if pat.search(headline):
            value, unit = None, None
            if etype == "EXPORT_DUTY":
                pct = PERCENT.search(headline)
                value = 0.0 if WITHDRAW.search(headline) else (float(pct.group(1)) if pct else None)
                unit = "PERCENT"
            elif etype == "MEP":
                m = USD_T.search(headline)
                value, unit = (float(m.group(1)) if m else None), "USD_PER_TONNE"
                if WITHDRAW.search(headline):
                    value = 0.0
            conf = 0.8 if value is not None or etype.startswith("EXPORT_BAN") else 0.6
            return Candidate(etype, conf, value, unit, crop)
    return None
