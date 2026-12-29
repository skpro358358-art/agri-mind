"""Daily job schedule (Asia/Kolkata) for a single-server install, no Prefect needed.

  python -m app.jobs            # run forever: start each job once a day at its time
  python -m app.jobs --list     # show the schedule
  python -m app.jobs --run msamb-daily   # run one job now

Order matters: evening prices -> morning weather -> features -> forecasts -> alerts + briefs.
Each job is a CLI command already used by hand; a failed job is logged and retried next day (sources keep
~8 days, so a missed MSAMB day is filled on the next run). Comtrade + export summaries run monthly (day 5).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MODEL_MAX_TIER = 2      # pooled model over Tier 1-2 market groups (docs/PHASE3_REPORT.md)
PY = [sys.executable, "-m"]


@dataclass(frozen=True)
class Job:
    name: str
    at: str                      # HH:MM IST
    cmd: tuple[str, ...]
    monthly_day: int | None = None
    weekday: int | None = None   # 0 = Monday ... 6 = Sunday


def _months_back(now: datetime, n: int) -> str:
    d = now.replace(day=1)
    for _ in range(n):
        d = (d - timedelta(days=1)).replace(day=1)
    return f"{d:%Y-%m}"


def schedule(now: datetime) -> list[Job]:
    yday = (now - timedelta(days=1)).date().isoformat()
    back10 = (now - timedelta(days=10)).date().isoformat()   # the reanalysis is published days late: re-fetch
    jobs = [
        Job("msamb-daily", "21:15", ("app.pipeline.flows", "msamb-daily")),                  # MSAMB posts by ~21:00
        Job("india-daily", "21:25", ("app.pipeline.flows", "datagovin-daily")),               # every state, data.gov.in
        Job("weather-forecast", "05:15", ("app.pipeline.flows", "weather-forecast")),
        Job("weather-archive", "05:25", ("app.pipeline.flows", "weather-archive", "--start", back10, "--end", yday)),
        Job("score", "05:50", ("app.ml.score", "run")),        # yesterday's prices are in by 21:15; score before re-forecasting
        Job("alerts", "06:30", ("app.notify.cli", "alerts")),
        Job("plan", "06:35", ("app.notify.cli", "plan")),
        Job("comtrade", "03:00", ("app.pipeline.flows", "comtrade", "--start", _months_back(now, 6),
                                  "--end", _months_back(now, 1)), monthly_day=5),
        Job("fx", "05:10", ("app.pipeline.world", "fx")),                             # USD/INR, ECB reference
        Job("geocode", "05:12", ("app.pipeline.world", "geocode")),                   # coordinates for new markets
        Job("world-production", "03:10", ("app.pipeline.world", "production")),   # FAOSTAT; skips if fetched this week
        Job("world-exporters", "03:15", ("app.pipeline.world", "exporters")),     # Comtrade yearly; skips if fetched this week
        Job("comtrade-extra", "03:20", ("app.pipeline.flows", "comtrade-extra")),     # competitors, imports: a few months a day
        Job("satellite", "03:35", ("app.pipeline.satellite",)),       # Sentinel-2 NDVI; skips without CDSE keys
        Job("eway", "03:30", ("app.pipeline.eway",)),        # small file; GSTN adds a month around the 10th
        # missing Comtrade history (e.g. a crop added later), a few months a day; then the destination tables,
        # rebuilt daily (one query) so a new month or crop shows the next morning, not on the 5th of next month
        Job("comtrade-missing", "03:05", ("app.pipeline.flows", "comtrade-missing")),
        Job("exports", "03:45", ("app.pipeline.flows", "exports")),
    ]
    # features + forecasts for each active crop are added at run time (see crop_jobs)
    return jobs


def crop_jobs(crops: list[str], now: datetime | None = None) -> list[Job]:
    now = now or datetime.now(IST)
    start, end = (now - timedelta(days=400)).date().isoformat(), now.date().isoformat()
    out = []
    for i, c in enumerate(crops):
        out.append(Job(f"features:{c}", "05:40", ("app.pipeline.flows", "features", "--commodity", c, "--start", start, "--end", end)))
        # The rolling backtest with every challenger (~1.5 h per crop for Tier 1-2 on 2 cores) runs weekly, one crop
        # a day from Sunday (onion Sun, the next crop Mon, ...), so no single run gets long; the daily job retrains on
        # the latest data with the saved champions and confidence calibration (minutes).
        day = (6 + i) % 7
        out.append(Job(f"backtest:{c}", "01:30", ("app.ml.cli", "backtest", "--commodity", c, "--max-tier", str(MODEL_MAX_TIER)),
                       weekday=day))
        out.append(Job(f"sarimax:{c}", "03:30", ("app.ml.sarimax", "--commodity", c, "--max-tier", str(MODEL_MAX_TIER)),
                       weekday=day))
        out.append(Job(f"forecast:{c}", "06:00", ("app.ml.cli", "train-forecast", "--commodity", c,
                                                  "--max-tier", str(MODEL_MAX_TIER), "--reuse-backtest", "--to-db")))
    return out


def due(jobs: list[Job], now: datetime, done: dict[str, str]) -> list[Job]:
    """Jobs whose time has passed today and that haven't run today (done: name -> ISO date last started)."""
    today = now.date().isoformat()
    out = []
    for j in jobs:
        if j.monthly_day and now.day != j.monthly_day:
            continue
        if j.weekday is not None and now.weekday() != j.weekday:
            continue
        if done.get(j.name) != today and now.strftime("%H:%M") >= j.at:
            out.append(j)
    return sorted(out, key=lambda j: j.at)


def _active_crops() -> list[str]:
    from app.core.config import get_settings
    from app.pipeline.flows import active_commodities
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as conn:
        return active_commodities(conn, "code")


def _safe_crops() -> list[str]:
    try:
        return _active_crops()
    except Exception:  # noqa: BLE001
        return []


def run(job: Job) -> int:
    print(f"[jobs] {datetime.now(IST):%Y-%m-%d %H:%M} start {job.name}", flush=True)
    rc = subprocess.call([*PY, *job.cmd])
    print(f"[jobs] {datetime.now(IST):%Y-%m-%d %H:%M} end {job.name} rc={rc}", flush=True)
    return rc


def initial_done(jobs: list[Job], now: datetime, catch_up: bool) -> dict[str, str]:
    """On a server, jobs already past today are not replayed at start. On a laptop that was off or asleep
    (catch_up), they run now, in schedule order, so the morning's scores and forecasts aren't skipped."""
    if catch_up:
        return {}
    return {j.name: now.date().isoformat() for j in jobs if now.strftime("%H:%M") >= j.at}


def loop(poll_s: int = 60, catch_up: bool = False):
    now = datetime.now(IST)
    done = initial_done(schedule(now) + crop_jobs(_safe_crops(), now), now, catch_up)
    while True:
        now = datetime.now(IST)
        try:
            jobs = schedule(now) + crop_jobs(_active_crops(), now)
        except Exception as e:  # noqa: BLE001 - database briefly down: try again next minute
            print(f"[jobs] cannot read crops: {e}", flush=True)
            jobs = schedule(now)
        for j in due(jobs, now, done):
            done[j.name] = now.date().isoformat()
            run(j)
        time.sleep(poll_s)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run")
    ap.add_argument("--catch-up", action="store_true",
                    help="run jobs already past today at start (laptop that was off); also env JOBS_CATCH_UP=1")
    a = ap.parse_args(argv)
    now = datetime.now(IST)
    if a.list:
        for j in schedule(now):
            print(f"{j.at}  {j.name:18} {'monthly day ' + str(j.monthly_day) if j.monthly_day else 'daily'}  {' '.join(j.cmd)}")
        for j in crop_jobs(["<crop>"], now):
            when = "Sundays" if j.weekday == 6 else "daily"
            print(f"{j.at}  {j.name:18} {when}  {' '.join(j.cmd)}  (each active crop)")
        return
    if a.run:
        job = next((j for j in schedule(now) + crop_jobs([a.run.split(":", 1)[-1]], now) if j.name == a.run), None)
        sys.exit(run(job) if job else f"unknown job {a.run}")
    import os
    loop(catch_up=a.catch_up or os.getenv("JOBS_CATCH_UP") == "1")


if __name__ == "__main__":
    main()
