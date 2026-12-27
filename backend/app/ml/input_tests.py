"""Load with/without input test results (reports/ablation_<crop>.json, app.ml.ablation) into ml.input_tests.

Re-loading the same file changes nothing; a new test date adds new rows, so older tests stay on record.

  python -m app.ml.input_tests
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def rows(d: dict, source: str) -> list[tuple]:
    out = []
    base = d.get("wape_all_inputs") or {}
    for g, r in d.get("groups", {}).items():
        if "wape_without" not in r:
            continue
        for h, w in r["wape_without"].items():
            with_ = (r.get("wape_with") or base or {}).get(h)
            out.append((d["date"], d["commodity"], g, r.get("columns", []), d.get("model", "lightgbm"), d.get("folds", ""),
                        d.get("max_tier"), int(h), with_, w, r.get("relative_gain_by_horizon", {}).get(h),
                        r.get("keep"), d.get("rule"), source))
    return out


def load(conn, reports: Path = ROOT / "reports") -> int:
    n = 0
    with conn.cursor() as cur:
        for p in sorted(reports.glob("ablation_*.json")):
            rs = rows(json.loads(p.read_text()), p.name)
            cur.executemany("""INSERT INTO ml.input_tests (test_date, commodity, input_group, columns, model, folds, max_tier,
                                   horizon, wape_with, wape_without, relative_gain, keep_overall, rule, source_file)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (test_date, commodity, input_group, model, horizon) DO NOTHING""", rs)
            n += len(rs)
    conn.commit()
    return n


if __name__ == "__main__":
    from app.core.config import get_settings
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as c:
        print(json.dumps({"input_tests_rows_seen": load(c)}))
