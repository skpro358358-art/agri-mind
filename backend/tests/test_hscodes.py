"""Fruit and vegetable HS/HSN code list."""
import csv

from app.api.hscodes import SEED, _rows


def test_codes_are_eight_digit_tariff_items_under_real_hs6():
    rows = _rows()
    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)) == 218 and codes == sorted(codes)
    assert all(len(c) == 8 and c.isdigit() and c[:2] in ("07", "08") and r["hs6"] == c[:6] for c, r in zip(codes, rows))
    by = {r["code"]: r for r in rows}
    assert by["07031019"]["description"] == "Onions: Other" and by["07031011"]["description"] == "Onions: Rose onion"
    assert "07031010" not in by                              # replaced by 0703 10 11 / 0703 10 19
    assert by["07122000"]["hs6"] == "071220" and "kanda" in by["07031019"]["keywords"]
    assert by["08045021"]["description"].endswith("Alphonso (Hapus)")
    assert all(r["hs6_description"] and r["heading_description"] for r in rows)


def test_seed_is_plain_csv():
    with SEED.open(encoding="utf-8") as f:
        head = next(csv.reader(f))
    assert head[:5] == ["code", "hs6", "heading", "chapter", "description"]
