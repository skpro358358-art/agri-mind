"""Onion variety names -> types (data/seed/variety_types.csv)."""
import csv

from app.varieties import SEED, TYPES, grouped, note_of, type_of


def test_types_from_reported_variety_names():
    assert type_of("onion", "Nasik") == type_of("onion", "bellary") == type_of("onion", " Red ") == "red"
    assert type_of("onion", "White") == "white"
    assert type_of("onion", "Small") == type_of("onion", "Bangalore-Samall") == "small"
    assert type_of("onion", "Onion-Organic") == "organic"
    # no type given, or only a size / grade, or a name we have not seen: never counted as red
    assert {type_of("onion", v) for v in ("Other", "Onion", "Local", "Big", "1st Sort", None, "Brand-new name")} == {"unstated"}
    assert "summer" in note_of("onion", "Unhali")
    assert grouped("onion") and not grouped("tomato") and type_of("tomato", "Hybrid") is None


def test_seed_file_is_well_formed():
    rows = list(csv.DictReader(SEED.open(encoding="utf-8")))
    assert rows and all(r["type"] in TYPES for r in rows)
    assert len({(r["commodity"], r["variety"].lower()) for r in rows}) == len(rows)
