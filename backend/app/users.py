"""Who uses Agri Mind: the owner's user list (admin only).

  python -m app.users export /srv/reports/users.csv     # CSV with emails: keep it private
  python -m app.users make-admin you@example.com         # give an existing account admin rights (email or old phone)
  python -m app.users reset-password them@example.com    # forgotten password: prints a new temporary one
  python -m app.users summary                            # counts by district, role, last active

Emails and phone numbers are stored encrypted; they are decrypted only here, for the owner. Deleted accounts are left out.
`updates_opt_in` says who agreed to receive news / new-feature messages: only message those (DPDP Act, TRAI).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
COLUMNS = ["user_id", "email", "phone", "name", "role", "language", "state", "district", "taluka", "village", "markets",
           "updates_opt_in", "updates_opt_in_at", "created_at", "last_login_at", "last_seen_at", "app_version", "app_platform"]


def rows(conn, phone_key: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT u.id, pgp_sym_decrypt(u.email_enc, %s), pgp_sym_decrypt(u.phone_enc, %s), u.display_name, u.role, u.language, s.code, d.name, u.taluka,
                   u.village,
                   (SELECT string_agg(DISTINCT m.name, '; ' ORDER BY m.name) FROM app.subscriptions x
                     JOIN ref.markets m ON m.id=x.market_id WHERE x.user_id=u.id),
                   u.updates_opt_in, u.updates_opt_in_at, u.created_at, u.last_login_at, u.last_seen_at, u.app_version, u.app_platform
            FROM app.users u LEFT JOIN ref.states s ON s.id=u.state_id LEFT JOIN ref.districts d ON d.id=u.district_id
            WHERE u.deletion_requested_at IS NULL
            ORDER BY u.created_at""", (phone_key, phone_key))
        out = []
        for r in cur.fetchall():
            d = dict(zip(COLUMNS, r))
            d["user_id"] = str(d["user_id"])
            for k in ("updates_opt_in_at", "created_at", "last_login_at", "last_seen_at"):   # India time, for the owner
                d[k] = d[k].astimezone(IST).strftime("%Y-%m-%d %H:%M") if d[k] else None
            out.append(d)
        return out


def to_csv(data: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS)
    w.writeheader()
    w.writerows(data)
    return "\ufeff" + buf.getvalue()      # BOM so Excel shows Marathi/Hindi names correctly


def summary(conn) -> dict:
    with conn.cursor() as cur:
        cur.execute("""SELECT count(*), count(*) FILTER (WHERE last_seen_at > now() - interval '7 days'),
                              count(*) FILTER (WHERE last_seen_at > now() - interval '30 days'),
                              count(*) FILTER (WHERE updates_opt_in),
                              count(*) FILTER (WHERE display_name IS NOT NULL AND district_id IS NOT NULL
                                               AND taluka IS NOT NULL AND village IS NOT NULL)
                       FROM app.users WHERE deletion_requested_at IS NULL""")
        total, wk, mo, opt, complete = cur.fetchone()
        cur.execute("""SELECT coalesce(d.name, '(not given)'), count(*) FROM app.users u LEFT JOIN ref.districts d ON d.id=u.district_id
                       WHERE u.deletion_requested_at IS NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 20""")
        by_district = dict(cur.fetchall())
        cur.execute("SELECT role, count(*) FROM app.users WHERE deletion_requested_at IS NULL GROUP BY 1 ORDER BY 2 DESC")
        by_role = dict(cur.fetchall())
    return {"users": total, "active_7d": wk, "active_30d": mo, "updates_opt_in": opt, "profile_complete": complete,
            "by_district": by_district, "by_role": by_role}


def _where(who: str, s) -> tuple[str, str]:
    """An account by email, or by phone for old OTP accounts."""
    from app.core.security import email_hash, normalize_email, normalize_phone, phone_hash
    if "@" in who:
        return "email_hash=%s", email_hash(normalize_email(who), s)
    return "phone_hash=%s", phone_hash(normalize_phone(who), s)


def make_admin(conn, who: str, s) -> bool:
    col, val = _where(who, s)
    with conn.cursor() as cur:
        cur.execute(f"UPDATE app.users SET role='ADMIN' WHERE {col} AND deletion_requested_at IS NULL RETURNING id", (val,))
        ok = cur.fetchone() is not None
    conn.commit()
    return ok


def reset_password(conn, who: str, s) -> str | None:
    """For a user who forgot their password: sets a random temporary one and returns it (give it to them in person or
    by phone; they can change it in Settings)."""
    import secrets

    from app.core.security import hash_password
    col, val = _where(who, s)
    temp = "-".join(secrets.choice(["kanda", "bajra", "jowar", "tomato", "ganna", "kapus", "tur", "moong"]) + str(secrets.randbelow(90) + 10)
                    for _ in range(2))
    with conn.cursor() as cur:
        cur.execute(f"""UPDATE app.users SET password_hash=%s, password_changed_at=now()
                        WHERE {col} AND deletion_requested_at IS NULL RETURNING id""", (hash_password(temp), val))
        ok = cur.fetchone() is not None
    conn.commit()
    return temp if ok else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["export", "summary", "make-admin", "reset-password"])
    ap.add_argument("arg", nargs="?")
    a = ap.parse_args(argv)
    from app.core.config import get_settings
    from app.pipeline.load import connect
    s = get_settings()
    with connect(s.database_url) as conn:
        if a.cmd == "export":
            text = to_csv(rows(conn, s.phone_enc_key))
            if a.arg:
                with open(a.arg, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                print(f"wrote {text.count(chr(10)) - 1} users to {a.arg}")
            else:
                sys.stdout.write(text)
        elif a.cmd == "summary":
            print(json.dumps(summary(conn), ensure_ascii=False, indent=2))
        elif a.cmd == "make-admin":
            if not a.arg:
                ap.error("make-admin needs an email")
            print("done" if make_admin(conn, a.arg, s) else "no account with that email: sign up once in the app first")
        else:
            if not a.arg:
                ap.error("reset-password needs an email")
            temp = reset_password(conn, a.arg, s)
            print(f"New temporary password: {temp}\nGive it to the user; they can change it in Settings." if temp
                  else "no account with that email")


if __name__ == "__main__":
    main()
