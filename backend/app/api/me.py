"""The logged-in user's profile, subscriptions, alert rules, devices, notification settings, data export, deletion."""
from __future__ import annotations

from datetime import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import LANGS, CurrentUser, current_user, settings
from app.core.config import Settings, get_settings
from app.core.db import get_conn
from app.core.timeutil import today_ist
from app.notify.brief import gather, render

router = APIRouter(prefix="/v1/me", tags=["me"])


class ProfilePatch(BaseModel):
    display_name: str | None = Field(None, max_length=80)
    language: str | None = None
    role: str | None = None
    state_code: str | None = None
    district: str | None = None
    taluka: str | None = Field(None, max_length=60)
    village: str | None = Field(None, max_length=80)
    updates_opt_in: bool | None = None       # news / new-feature messages: separate, optional consent
    timezone: str | None = None


class Subscription(BaseModel):
    commodity: str = "onion"
    market_id: int


class Prefs(BaseModel):
    daily_brief: bool = True
    brief_local_time: time = time(7, 0)
    quiet_start: time | None = time(21, 0)
    quiet_end: time | None = time(6, 30)
    channels: list[str] = ["push"]


class AlertRule(BaseModel):
    commodity: str = "onion"
    market_id: int
    rule_type: str = Field(pattern="^(PRICE_ABOVE|PRICE_BELOW|PCT_CHANGE)$")
    threshold: float = Field(gt=0)


class Device(BaseModel):
    fcm_token: str = Field(min_length=20, max_length=4096)
    platform: str = Field(pattern="^(android|ios|web)$")


def _cid(cur, code: str) -> int:
    cur.execute("SELECT id FROM ref.commodities WHERE code=%s AND is_active", (code,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(404, f"Unknown commodity '{code}'")
    return r[0]


@router.get("")
def me(u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT u.role, u.display_name, u.language, u.timezone, s.code, d.name, u.consent_version, u.created_at,
                              u.taluka, u.village, u.updates_opt_in, pgp_sym_decrypt(u.email_enc, %s)
                       FROM app.users u LEFT JOIN ref.states s ON s.id=u.state_id LEFT JOIN ref.districts d ON d.id=u.district_id
                       WHERE u.id=%s""", (get_settings().phone_enc_key, u.id))
        role, name, lang, tz, st, dist, cv, created, taluka, village, opt_in, email = cur.fetchone()
        cur.execute("""SELECT c.code, s.market_id, m.name, m.names_i18n FROM app.subscriptions s
                       JOIN ref.commodities c ON c.id=s.commodity_id JOIN ref.markets m ON m.id=s.market_id
                       WHERE s.user_id=%s ORDER BY m.priority_tier, m.name""", (u.id,))
        subs = [{"commodity": c, "market_id": mid, "market": mn, "names": ni or {}} for c, mid, mn, ni in cur.fetchall()]
    return {"id": u.id, "email": email, "role": role, "display_name": name, "language": lang, "timezone": tz, "state": st,
            "district": dist, "taluka": taluka, "village": village, "updates_opt_in": opt_in,
            "profile_complete": bool(name and dist and taluka and village),
            "consent_version": cv, "created_at": created.isoformat(), "subscriptions": subs}


@router.patch("")
def patch_me(body: ProfilePatch, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    sets, args = [], []
    if body.display_name is not None:
        sets.append("display_name=%s")
        args.append(body.display_name)
    if body.language:
        if body.language not in LANGS:
            raise HTTPException(422, "Unsupported language")
        sets.append("language=%s")
        args.append(body.language)
    if body.role:
        if body.role not in ("FARMER", "TRADER", "EXPORTER", "FPO"):
            raise HTTPException(422, "Invalid role")
        sets.append("role=%s")
        args.append(body.role)
    for col in ("taluka", "village"):
        v = getattr(body, col)
        if v is not None:
            sets.append(f"{col}=%s")
            args.append(" ".join(v.split()) or None)
    if body.updates_opt_in is not None:
        sets.append("updates_opt_in=%s, updates_opt_in_at=CASE WHEN %s THEN now() ELSE NULL END")
        args += [body.updates_opt_in, body.updates_opt_in]
    if body.timezone:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(body.timezone)
        except ZoneInfoNotFoundError as e:
            raise HTTPException(422, "Unknown timezone") from e
        sets.append("timezone=%s")
        args.append(body.timezone)
    with conn.cursor() as cur:
        if body.state_code:
            cur.execute("SELECT id FROM ref.states WHERE code=%s", (body.state_code.upper(),))
            st = cur.fetchone()
            if not st:
                raise HTTPException(422, "Unknown state")
            sets.append("state_id=%s")
            args.append(st[0])
            if body.district:
                cur.execute("SELECT id FROM ref.districts WHERE state_id=%s AND lower(name)=lower(%s)", (st[0], body.district))
                d = cur.fetchone()
                if not d:
                    raise HTTPException(422, "Unknown district")
                sets.append("district_id=%s")
                args.append(d[0])
        if sets:
            cur.execute(f"UPDATE app.users SET {', '.join(sets)} WHERE id=%s", (*args, u.id))
    conn.commit()
    return me(u, conn)


@router.put("/subscriptions")
def set_subscriptions(body: list[Subscription], u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    if len(body) > 20:
        raise HTTPException(422, "At most 20 markets")
    with conn.cursor() as cur:
        rows = []
        for sub in body:
            cur.execute("SELECT 1 FROM ref.markets WHERE id=%s AND parent_market_id IS NULL AND is_active", (sub.market_id,))
            if not cur.fetchone():
                raise HTTPException(422, f"Market {sub.market_id} not found (use main APMC ids)")
            rows.append((u.id, _cid(cur, sub.commodity), sub.market_id))
        cur.execute("DELETE FROM app.subscriptions WHERE user_id=%s", (u.id,))
        cur.executemany("INSERT INTO app.subscriptions (user_id, commodity_id, market_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", rows)
    conn.commit()
    return me(u, conn)["subscriptions"]


@router.get("/notification-prefs")
def get_prefs(u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT daily_brief, brief_local_time, quiet_start, quiet_end, channels FROM app.notification_prefs WHERE user_id=%s", (u.id,))
        r = cur.fetchone()
    return Prefs(**dict(zip(["daily_brief", "brief_local_time", "quiet_start", "quiet_end", "channels"], r))) if r else Prefs()


@router.put("/notification-prefs")
def put_prefs(body: Prefs, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    if not set(body.channels) <= {"push", "sms", "whatsapp"} or not body.channels:
        raise HTTPException(422, "channels must be from push, sms, whatsapp")
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.notification_prefs (user_id, daily_brief, brief_local_time, quiet_start, quiet_end, channels)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (user_id) DO UPDATE SET daily_brief=EXCLUDED.daily_brief,
                       brief_local_time=EXCLUDED.brief_local_time, quiet_start=EXCLUDED.quiet_start,
                       quiet_end=EXCLUDED.quiet_end, channels=EXCLUDED.channels""",
                    (u.id, body.daily_brief, body.brief_local_time, body.quiet_start, body.quiet_end, body.channels))
    conn.commit()
    return body


@router.post("/alert-rules", status_code=201)
def add_rule(body: AlertRule, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM app.alert_rules WHERE user_id=%s", (u.id,))
        if cur.fetchone()[0] >= 30:
            raise HTTPException(422, "At most 30 alert rules")
        cur.execute("""INSERT INTO app.alert_rules (user_id, commodity_id, market_id, rule_type, threshold)
                       VALUES (%s,%s,%s,%s,%s) RETURNING id""", (u.id, _cid(cur, body.commodity), body.market_id,
                                                                 body.rule_type, body.threshold))
        rid = cur.fetchone()[0]
    conn.commit()
    return {"id": str(rid), **body.model_dump()}


@router.delete("/alert-rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM app.alert_rules WHERE id=%s AND user_id=%s", (rule_id, u.id))
    conn.commit()


@router.post("/devices", status_code=201)
def add_device(body: Device, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.devices (user_id, fcm_token, platform) VALUES (%s,%s,%s)
                       ON CONFLICT (fcm_token) DO UPDATE SET user_id=EXCLUDED.user_id, last_seen_at=now()""",
                    (u.id, body.fcm_token, body.platform))
    conn.commit()
    return {"ok": True}


@router.get("/brief")
def brief_preview(lang: str | None = None, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    """Today's brief for each subscribed market, as it would be sent at 7 AM."""
    lang = lang or u.language
    with conn.cursor() as cur:
        cur.execute("SELECT market_id, commodity_id FROM app.subscriptions WHERE user_id=%s", (u.id,))
        subs = cur.fetchall()
    d = today_ist()
    return [{"market_id": m, **render(gather(conn, m, c, d, u.id), lang)} for m, c in subs]


@router.get("/alerts")
def my_alerts(days: int = 7, u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT a.event_date, a.market_id, a.severity, a.payload, c.code FROM app.alert_events a
                       LEFT JOIN ref.commodities c ON c.id = a.commodity_id
                       WHERE a.user_id=%s AND a.event_date > current_date - %s ORDER BY a.event_date DESC, a.id DESC""", (u.id, days))
        return [{"date": d.isoformat(), "market_id": m, "severity": s, "text": (p["text"].get(u.language) or p["text"]["en"]),
                 "kind": p["kind"], "commodity": code} for d, m, s, p, code in cur.fetchall()]


@router.get("/export")
def export(u: CurrentUser = Depends(current_user), conn=Depends(get_conn), s: Settings = Depends(settings)):
    """Everything we hold about the user (DPDP Act: right to access)."""
    data = me(u, conn)
    with conn.cursor() as cur:
        cur.execute("SELECT pgp_sym_decrypt(phone_enc, %s), pgp_sym_decrypt(email_enc, %s) FROM app.users WHERE id=%s",
                    (s.phone_enc_key, s.phone_enc_key, u.id))
        data["phone"], data["email"] = cur.fetchone()
        cur.execute("SELECT rule_type, threshold::float, market_id FROM app.alert_rules WHERE user_id=%s", (u.id,))
        data["alert_rules"] = [{"rule_type": a, "threshold": b, "market_id": c} for a, b, c in cur.fetchall()]
        cur.execute("SELECT platform, last_seen_at FROM app.devices WHERE user_id=%s", (u.id,))
        data["devices"] = [{"platform": a, "last_seen_at": b.isoformat()} for a, b in cur.fetchall()]
        cur.execute("SELECT kind, channel, scheduled_for, status FROM app.notifications WHERE user_id=%s ORDER BY scheduled_for DESC LIMIT 200", (u.id,))
        data["notifications"] = [{"kind": a, "channel": b, "scheduled_for": c.isoformat(), "status": d} for a, b, c, d in cur.fetchall()]
    data["notification_prefs"] = get_prefs(u, conn).model_dump(mode="json")
    return data


@router.delete("", status_code=204)
def delete_me(u: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    """Erase the account and all personal data now (cascades to subscriptions, devices, alerts, notifications)."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM app.users WHERE id=%s", (u.id,))
    conn.commit()
