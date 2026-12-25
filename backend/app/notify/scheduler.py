"""Plan notifications (who gets what, when) and send the ones that are due.

Daily brief: one message per (user, subscribed market), at the user's brief time (default 07:00) in the
user's own timezone, on each chosen channel. At most MAX_BRIEFS_PER_USER markets get a push. The rest
stay in the app.
Alerts: sent right away, unless the user is in quiet hours; then they wait until quiet hours end.
Sending: due rows are claimed with FOR UPDATE SKIP LOCKED (safe with several workers). Failures are retried
with backoff (5, 10, 20 min), up to MAX_ATTEMPTS. Dead device tokens are not retried.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import psycopg
from psycopg.types.json import Jsonb

from app.core.config import Settings
from app.notify.brief import gather, render
from app.notify.channels import Message

MAX_BRIEFS_PER_USER = 3
MAX_ATTEMPTS = 3

USERS_SQL = """
SELECT u.id, u.language, u.timezone, coalesce(np.daily_brief, TRUE), coalesce(np.brief_local_time, '07:00'::time),
       np.quiet_start, np.quiet_end, coalesce(np.channels, '{push}')
FROM app.users u LEFT JOIN app.notification_prefs np ON np.user_id = u.id
WHERE u.deletion_requested_at IS NULL
"""


def local_to_utc(d: date, t: time, tz: str) -> datetime:
    return datetime.combine(d, t, tzinfo=ZoneInfo(tz)).astimezone(UTC)


def in_quiet_hours(now_local: time, start: time | None, end: time | None) -> bool:
    if not start or not end:
        return False
    return start <= now_local < end if start < end else (now_local >= start or now_local < end)


def defer_out_of_quiet(now_utc: datetime, tz: str, start: time | None, end: time | None) -> datetime:
    local = now_utc.astimezone(ZoneInfo(tz))
    if not in_quiet_hours(local.time(), start, end):
        return now_utc
    target = datetime.combine(local.date(), end, tzinfo=ZoneInfo(tz))
    if target <= local:
        target += timedelta(days=1)
    return target.astimezone(UTC)


def _queue(cur, uid, kind, channel, when, payload, key) -> bool:
    cur.execute("""INSERT INTO app.notifications (user_id, kind, channel, scheduled_for, payload, dedup_key)
                   VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (dedup_key) DO NOTHING RETURNING id""",
                (uid, kind, channel, when, Jsonb(payload), key))
    return cur.fetchone() is not None


def plan_briefs(conn: psycopg.Connection, issue_date: date) -> int:
    n = 0
    with conn.cursor() as cur:
        cur.execute(USERS_SQL)
        users = cur.fetchall()
        for uid, lang, tz, daily, btime, _qs, _qe, channels in users:
            if not daily:
                continue
            cur.execute("""SELECT s.market_id, s.commodity_id FROM app.subscriptions s JOIN ref.markets m ON m.id=s.market_id
                           WHERE s.user_id=%s ORDER BY m.priority_tier, m.name LIMIT %s""", (uid, MAX_BRIEFS_PER_USER))
            subs = cur.fetchall()
            when = local_to_utc(issue_date, btime, tz)
            for mid, cid in subs:
                txt = render(gather(conn, mid, cid, issue_date, str(uid)), lang)
                for ch in channels:
                    payload = {"title": txt["title"], "body": txt["body"] if ch == "push" else txt["sms"],
                               "data": {"type": "DAILY_BRIEF", "market_id": mid, "date": issue_date.isoformat()}}
                    n += _queue(cur, uid, "DAILY_BRIEF", ch, when, payload, f"brief:{uid}:{mid}:{issue_date}:{ch}")
    conn.commit()
    return n


def plan_alerts(conn: psycopg.Connection, d: date, now_utc: datetime) -> int:
    n = 0
    with conn.cursor() as cur:
        cur.execute(USERS_SQL)
        prefs = {r[0]: r for r in cur.fetchall()}
        cur.execute("""SELECT a.id, a.user_id, a.market_id, a.payload FROM app.alert_events a WHERE a.event_date=%s""", (d,))
        for aid, uid, mid, payload in cur.fetchall():
            p = prefs.get(uid)
            if not p:
                continue
            _, lang, tz, _daily, _bt, qs, qe, channels = p
            when = defer_out_of_quiet(now_utc, tz, qs, qe)
            text = payload["text"].get(lang) or payload["text"]["en"]
            for ch in channels:
                n += _queue(cur, uid, "ALERT", ch, when,
                            {"title": "Agri Mind", "body": text, "data": {"type": "ALERT", "market_id": mid}},
                            f"alert:{aid}:{ch}")
    conn.commit()
    return n


def dispatch_due(conn: psycopg.Connection, senders: dict, s: Settings, now_utc: datetime, batch: int = 500) -> dict:
    out = {"sent": 0, "failed": 0, "retry": 0, "skipped": 0}
    with conn.cursor() as cur:
        cur.execute("""SELECT id, user_id, channel, payload, attempts FROM app.notifications
                       WHERE status='QUEUED' AND scheduled_for <= %s ORDER BY scheduled_for
                       LIMIT %s FOR UPDATE SKIP LOCKED""", (now_utc, batch))
        for nid, uid, ch, payload, attempts in cur.fetchall():
            if ch == "push":
                cur.execute("SELECT fcm_token FROM app.devices WHERE user_id=%s", (uid,))
                targets = [r[0] for r in cur.fetchall()]
            else:
                cur.execute("SELECT pgp_sym_decrypt(phone_enc, %s) FROM app.users WHERE id=%s", (s.phone_enc_key, uid))
                row = cur.fetchone()
                targets = [row[0]] if row and row[0] else []   # email-only accounts have no number
            if not targets:
                cur.execute("UPDATE app.notifications SET status='SKIPPED', error='no device/number' WHERE id=%s", (nid,))
                out["skipped"] += 1
                continue
            msg = Message(payload["title"], payload["body"], payload.get("data", {}))
            results = [senders[ch].send(t, msg) for t in targets]
            if any(r.ok for r in results):
                cur.execute("UPDATE app.notifications SET status='SENT', sent_at=%s, attempts=attempts+1 WHERE id=%s",
                            (now_utc, nid))
                out["sent"] += 1
                for t, r in zip(targets, results):
                    if ch == "push" and not r.ok and not r.retryable:
                        cur.execute("DELETE FROM app.devices WHERE fcm_token=%s", (t,))   # dead token
                continue
            err = "; ".join(r.error or "" for r in results)[:500]
            if attempts + 1 < MAX_ATTEMPTS and any(r.retryable for r in results):
                cur.execute("""UPDATE app.notifications SET attempts=attempts+1, error=%s, scheduled_for=%s WHERE id=%s""",
                            (err, now_utc + timedelta(minutes=5 * 2 ** attempts), nid))
                out["retry"] += 1
            else:
                cur.execute("UPDATE app.notifications SET status='FAILED', attempts=attempts+1, error=%s WHERE id=%s",
                            (err, nid))
                out["failed"] += 1
    conn.commit()
    return out
