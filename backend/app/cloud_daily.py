"""One daily run for the website without a server (GitHub Actions): the laptop's jobs in order, then the static export.

  python -m app.cloud_daily <site_data_dir>

Same jobs as app.jobs (prices, weather, scoring, features, weekly backtest on Sunday, forecasts, monthly trade), minus
alerts and the 7 AM message (they need accounts). A failed download doesn't stop the run: the site is still rebuilt
from what the database has, and the run summary lists what failed (shown in the GitHub run).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from app.jobs import IST, Job, crop_jobs, schedule

SKIP = {"alerts", "plan"}                    # need user accounts / SMS
FIRST = ["msamb-daily", "india-daily", "weather-forecast", "weather-archive", "comtrade", "comtrade-missing", "comtrade-extra", "world-production", "world-exporters", "fx", "geocode", "eway", "satellite", "exports", "score"]


def todays_jobs(now: datetime, crops: list[str]) -> list[Job]:
    """Every job due on this calendar day, in pipeline order: data first, then per crop features -> backtest -> forecast."""
    def today(j: Job) -> bool:
        if j.monthly_day and now.day != j.monthly_day:
            return False
        return j.weekday is None or now.weekday() == j.weekday
    base = {j.name: j for j in schedule(now) if j.name not in SKIP and today(j)}
    ordered = [base.pop(n) for n in FIRST if n in base] + list(base.values())
    per_crop = [j for j in crop_jobs(crops, now) if today(j)]
    rank = {"features": 0, "backtest": 1, "sarimax": 2, "forecast": 3}
    per_crop.sort(key=lambda j: (crops.index(j.name.split(":")[1]), rank[j.name.split(":")[0]]))
    return ordered + per_crop


def run(cmd: list[str], name: str) -> dict:
    t = time.time()
    print(f"::group::{name}", flush=True)
    rc = subprocess.call([sys.executable, "-m", *cmd])
    print("::endgroup::", flush=True)
    secs = round(time.time() - t)
    if rc != 0:
        print(f"::warning::{name} failed (exit {rc}) after {secs}s", flush=True)
    return {"job": name, "rc": rc, "seconds": secs}


def main(argv=None):
    out = Path((argv or sys.argv[1:] or ["site/data"])[0])
    from app.jobs import _active_crops
    now = datetime.now(IST)
    results = [run(["app.core.migrate"], "migrate")]
    results.append(run(["app.pipeline.policy_seed"], "seed"))          # curated events; rebuilds onion features if they changed
    root = Path(__file__).resolve().parents[2]
    for f in sorted((root / "data" / "bootstrap").glob("prices-*.csv*")):     # one-time history files; loaded once
        results.append(run(["app.pipeline.import_prices", str(f)], f"import:{f.name}"))
    results.append(run(["app.pipeline.flows", "forecast-markets"], "forecast-markets"))   # Tier 2 markets in every state
    crops = _active_crops()
    for j in todays_jobs(now, crops):
        results.append(run(list(j.cmd), j.name))
    exp = run(["app.static_site", str(out)], "static-export")
    results.append(exp)
    summary = {"date": now.date().isoformat(), "crops": crops, "results": results,
               "failed": [r["job"] for r in results if r["rc"] != 0]}
    Path("cloud-run-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    sys.exit(1 if exp["rc"] != 0 or results[0]["rc"] != 0 else 0)


if __name__ == "__main__":
    main()

