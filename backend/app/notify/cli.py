"""Notification jobs.

  python -m app.notify.cli alerts            # evaluate today's alerts (after forecasts are built, ~06:30 IST)
  python -m app.notify.cli plan              # queue today's briefs + alerts
  python -m app.notify.cli dispatch          # send everything due (run every 5 minutes)
  python -m app.notify.cli morning           # alerts + plan + dispatch in one go

Production schedule (Asia/Kolkata), see prefect_flows below:
  06:30 alerts + plan  ·  every 5 min dispatch (briefs fire at each user's local 07:00)
"""
from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime

from app.core.config import get_settings
from app.core.timeutil import today_ist
from app.notify.alerts import evaluate
from app.notify.channels import build_senders
from app.notify.scheduler import dispatch_due, plan_alerts, plan_briefs
from app.pipeline.load import connect


def morning(conn, d: date, senders, s, now=None) -> dict:
    now = now or datetime.now(UTC)
    return {"new_alerts": evaluate(conn, d), "briefs_queued": plan_briefs(conn, d),
            "alerts_queued": plan_alerts(conn, d, now), "dispatch": dispatch_due(conn, senders, s, now)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["alerts", "plan", "dispatch", "morning"])
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    s = get_settings()
    d = date.fromisoformat(a.date) if a.date else today_ist()
    now = datetime.now(UTC)
    with connect(s.database_url) as conn:
        if a.cmd == "alerts":
            out = {"new_alerts": evaluate(conn, d)}
        elif a.cmd == "plan":
            out = {"briefs_queued": plan_briefs(conn, d), "alerts_queued": plan_alerts(conn, d, now)}
        elif a.cmd == "dispatch":
            out = dispatch_due(conn, build_senders(s), s, now)
        else:
            out = morning(conn, d, build_senders(s), s, now)
    print(json.dumps(out, indent=2))


try:  # Prefect deployments (optional dependency)
    from prefect import flow

    @flow(name="morning-alerts-and-plan", retries=1)
    def morning_plan_flow():
        s = get_settings()
        with connect(s.database_url) as conn:
            d = today_ist()
            return {"alerts": evaluate(conn, d), "briefs": plan_briefs(conn, d),
                    "alerts_q": plan_alerts(conn, d, datetime.now(UTC))}

    @flow(name="dispatch-notifications")
    def dispatch_flow():
        s = get_settings()
        with connect(s.database_url) as conn:
            return dispatch_due(conn, build_senders(s), s, datetime.now(UTC))

    SCHEDULES = {"morning-alerts-and-plan": "30 6 * * *", "dispatch-notifications": "*/5 * * * *"}   # Asia/Kolkata
except ImportError:  # pragma: no cover
    pass


if __name__ == "__main__":
    main()
