"""Onion types from the variety names that markets report.

Agmarknet / data.gov.in and MSAMB give a free-text "variety" per price row ("Nasik", "Bellary", "White", "Small",
"Other", "1st Sort", ...). data/seed/variety_types.csv groups the names we have seen into a few types a trader uses:

    red       red onion named as such (Red, Nasik, Puna, Bellary, Telagi, Unhali = Maharashtra summer crop, ...)
    white     white onion
    small     small onion / shallot (Sambar onion, Bangalore rose onion): a different product, much dearer per kg
    organic   certified organic
    unstated  the market gave no type: "Other", "Onion", "Local", or only a size or grade ("Big", "1st Sort")

Most Indian onion trade is red onion, but an "unstated" row does not say so, so it is never counted as red.
A name not in the file (a new spelling) is "unstated" until it is added.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

SEED = Path(__file__).resolve().parents[2] / "data" / "seed" / "variety_types.csv"
TYPES = ("red", "white", "small", "organic", "unstated")


@lru_cache(maxsize=1)
def _table() -> dict[tuple[str, str], tuple[str, str]]:
    with SEED.open(encoding="utf-8") as f:
        return {(r["commodity"], r["variety"].strip().lower()): (r["type"], r["note"]) for r in csv.DictReader(f)}


def grouped(commodity: str) -> bool:
    """True when this crop's varieties are grouped into types (onion for now)."""
    return any(c == commodity for c, _ in _table())


def type_of(commodity: str, variety: str | None) -> str | None:
    """The type for a reported variety name; None for crops that are not grouped."""
    if not grouped(commodity):
        return None
    return _table().get((commodity, (variety or "").strip().lower()), ("unstated", ""))[0]


def note_of(commodity: str, variety: str | None) -> str:
    return _table().get((commodity, (variety or "").strip().lower()), ("", ""))[1]
