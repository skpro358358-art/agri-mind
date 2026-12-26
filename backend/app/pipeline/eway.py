"""GST e-way bill statistics (GSTN): number of e-way bills and assessable value by state and month, for goods moving
within a state, out to other states and in from other states. All goods: the file has no crop breakdown, so the app
shows it as overall trade activity, never as onion movement.

Source: https://tutorial.gst.gov.in/offlineutilities/gst_statistics/ewb-data-<fy>.xlsx (one file per financial year,
updated monthly). Layout checked on ewb-data-2026-27.xlsx (Apr-Oct 2026): title row, blank row, two header rows, then
State Code, STATE NAME, Year, Month, and three blocks (WITHIN-STATE, OUTGOING TO OTHER STATES, INCOMING FROM OTHER
STATES) of NO.OF SUPPLIERS, NO.OF EWB, ASSESSABLE VALUE (Rs. In Crore).

  python -m app.pipeline.eway                # fetch this year's file (falls back to data/bootstrap copies)
  python -m app.pipeline.eway <file.xlsx>
"""
from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.timeutil import today_ist

URL = "https://tutorial.gst.gov.in/offlineutilities/gst_statistics/ewb-data-{fy}.xlsx"
FLOWS = ("WITHIN", "OUTGOING", "INCOMING")
NAME_FIXES = {"DAMAN AND DIU": "DD", "DADRA AND NAGAR HAVELI": "DN", "ANDAMAN AND NICOBAR": "AN",
              "OTHER TERRITORY": "OT", "LADAKH": "LA", "LAKSHADWEEP": "LD"}


@dataclass
class EwayRow:
    month: date
    state_code: str
    flow: str
    suppliers: int | None
    bills: int | None
    value_rs_cr: float | None


def _num(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def state_codes(seed_dir: Path) -> dict[str, str]:
    import csv
    out = dict(NAME_FIXES)
    with open(seed_dir / "states.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for n in [r["name"], *filter(None, r["aliases"].split("|"))]:
                out[" ".join(n.upper().replace("&", "AND").split())] = r["code"]
    return out


def parse_xlsx(content: bytes, codes: dict[str, str]) -> tuple[list[EwayRow], set[str]]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    out, unknown = [], set()
    for r in ws.iter_rows(values_only=True):
        if not r or not isinstance(r[0], (int, float)) or not r[1] or not isinstance(r[2], (int, float)):
            continue                                    # titles, headers, blank lines
        name = " ".join(str(r[1]).upper().replace("&", "AND").split())
        code = codes.get(name)
        if not code:
            unknown.add(name)
            continue
        month = date(int(r[2]), int(r[3]), 1)
        for i, flow in enumerate(FLOWS):
            sup, bills, val = (r[4 + 3 * i], r[5 + 3 * i], r[6 + 3 * i]) if len(r) >= 7 + 3 * i else (None, None, None)
            out.append(EwayRow(month, code, flow, int(sup) if _num(sup) is not None else None,
                               int(bills) if _num(bills) is not None else None, _num(val)))
    return out, unknown


def load(conn, rows: list[EwayRow], source_file: str) -> int:
    with conn.cursor() as cur:
        cur.executemany("""INSERT INTO ext.eway_monthly (month, state_code, flow, suppliers, bills, value_rs_cr, source_file)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (state_code, flow, month) DO UPDATE SET suppliers=EXCLUDED.suppliers,
                             bills=EXCLUDED.bills, value_rs_cr=EXCLUDED.value_rs_cr, source_file=EXCLUDED.source_file,
                             loaded_at=now()""",
                        [(r.month, r.state_code, r.flow, r.suppliers, r.bills, r.value_rs_cr, source_file) for r in rows])
    conn.commit()
    return len(rows)


def financial_years(today: date) -> list[str]:
    """This financial year and, in April-May (when the new file may still be empty), the previous one."""
    y = today.year if today.month >= 4 else today.year - 1
    fys = [f"{y}-{str(y + 1)[2:]}"]
    if today.month in (4, 5):
        fys.append(f"{y - 1}-{str(y)[2:]}")
    return fys


def main(argv=None):
    from app.core.config import get_settings
    from app.pipeline.load import SEED_DIR, connect
    argv = argv if argv is not None else sys.argv[1:]
    codes = state_codes(SEED_DIR)
    sources: list[tuple[str, bytes]] = []
    if argv:
        sources.append((Path(argv[0]).name, Path(argv[0]).read_bytes()))
    else:
        root = Path(__file__).resolve().parents[3]
        for f in sorted((root / "data" / "bootstrap").glob("ewb-data-*.xlsx")):   # copies supplied by hand
            sources.append((f.name, f.read_bytes()))
        from app.connectors.http import PoliteClient
        client = PoliteClient(per_minute=6, timeout=120.0)
        for fy in financial_years(today_ist()):            # newer data if GSTN's site lets us download it
            try:
                sources.append((f"ewb-data-{fy}.xlsx", client.get(URL.format(fy=fy)).content))
            except Exception as e:  # noqa: BLE001 - the hand-supplied copy stays in use
                print(f"e-way bill download for {fy} failed: {str(e)[:120]}", flush=True)
    out = {}
    with connect(get_settings().database_url) as conn:
        for name, content in sources:
            try:
                rows, unknown = parse_xlsx(content, codes)
            except Exception as e:  # noqa: BLE001 - e.g. an HTML error page instead of a workbook
                out[name] = {"error": str(e)[:120]}
                continue
            out[name] = {"rows": load(conn, rows, name), "months": sorted({r.month.isoformat() for r in rows})[-1:],
                         "unknown_states": sorted(unknown)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
