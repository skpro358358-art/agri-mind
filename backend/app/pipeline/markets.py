"""Resolve a source's market name to a canonical ref.markets row.

Order: exact alias for this source → exact canonical name in the same state/district →
fuzzy match (same state, score ≥ AUTO_MATCH) → unresolved (goes to the admin review queue).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

AUTO_MATCH = 0.92      # auto-accept fuzzy matches at or above this score
SUGGEST = 0.75         # below this, a name with state+district may become a new Tier-3 market


# Sources keep history under a district's old name and use the new one only for recent rows.
# Map old -> current (the names used in data/seed) so markets don't split across two districts.
DISTRICT_RENAMES = {
    "ahmednagar": "Ahilyanagar",
    "sholapur": "Solapur",
    "aurangabad": "Chattrapati Sambhajinagar",
    "chhatrapati sambhajinagar": "Chattrapati Sambhajinagar",
    "bangalore": "Bengaluru",
    "bijapur": "Vijayapura",
}


def canonical_district(name: str | None) -> str:
    if not name:
        return ""
    return DISTRICT_RENAMES.get(" ".join(name.lower().split()), name.strip())


def normalize(name: str | None) -> str:
    if not name:
        return ""
    s = unicodedata.normalize("NFC", name).lower()
    s = re.sub(r"[()\[\]{}.,/_]", " ", s)
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\bapmc\b|\bmarket yard\b|\bmandi\b", "", s)
    s = " ".join(s.split())
    # data.gov.in's daily feed says "Aluva Market", its history "Aluva": the same market
    return re.sub(r"(?<=\S) market$", "", s)


@dataclass
class MarketRow:
    id: int
    name: str
    state: str          # state code
    district: str


@dataclass
class Resolution:
    market_id: int | None
    method: str | None      # EXACT | CODE | FUZZY | MANUAL | AUTO_NEW | None
    score: float = 1.0
    suggestion: str | None = None
    same_district: bool = True     # False when the best fuzzy candidate sits in another district


class MarketRegistry:
    def __init__(self, markets: list[MarketRow], aliases: dict[tuple, int]):
        """aliases: {(source_code, state_code, normalized_raw_name): market_id}; the older
        {(source_code, normalized_raw_name): market_id} form is still accepted. With all of India loaded the
        same name occurs in several states (Shahabad: Haryana, UP, Karnataka), so a state-keyed alias wins,
        and a name-only alias is used only where no state has its own alias for that name."""
        self.markets = markets
        self.aliases = aliases
        self._stated = {(k[0], k[2]) for k in aliases if len(k) == 3}
        self.by_state: dict[str, list[MarketRow]] = {}
        for m in markets:
            self.by_state.setdefault(m.state, []).append(m)

    def resolve(self, source: str, state_code: str | None, district: str | None, raw_name: str) -> Resolution:
        n = normalize(raw_name)
        if state_code and (source, state_code, n) in self.aliases:
            return Resolution(self.aliases[(source, state_code, n)], "MANUAL")
        if (source, n) in self.aliases and (source, n) not in self._stated:
            return Resolution(self.aliases[(source, n)], "MANUAL")
        candidates = self.by_state.get(state_code or "", self.markets)
        nd = normalize(district)
        for m in candidates:
            if normalize(m.name) == n and (not nd or normalize(m.district) == nd):
                return Resolution(m.id, "EXACT")
        best, score = None, 0.0
        for m in candidates:
            s = SequenceMatcher(None, n, normalize(m.name)).ratio()
            if nd and normalize(m.district) == nd:
                s = min(1.0, s + 0.05)
            if s > score:
                best, score = m, s
        if best and score >= AUTO_MATCH:
            return Resolution(best.id, "FUZZY", score)
        same = bool(best) and (not nd or normalize(best.district) == nd)
        return Resolution(None, None, score, best.name if best and score >= SUGGEST else None, same)

    def add_alias(self, source: str, state_code: str | None, raw_name: str, market_id: int) -> None:
        n = normalize(raw_name)
        if state_code:
            self.aliases[(source, state_code, n)] = market_id
            self._stated.add((source, n))
        else:
            self.aliases[(source, n)] = market_id
