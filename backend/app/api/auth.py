"""Sign-up and sign-in with email + password. New accounts must accept the current privacy notice (DPDP Act 2023).

The old phone-number OTP login is kept behind PHONE_LOGIN=1 (off by default)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import LANGS, CurrentUser, client_ip, current_user, rate_limit, settings
from app.core.config import Settings
from app.core.db import get_conn
from app.core.lang import fill
from app.core.security import (
    PASSWORD_MIN,
    InvalidEmail,
    InvalidPhone,
    burn_password_check,
    check_password,
    email_hash,
    hash_password,
    issue_token,
    new_otp,
    normalize_email,
    normalize_phone,
    otp_hash,
    otp_matches,
    phone_hash,
)
from app.notify.channels import Message

router = APIRouter(prefix="/v1/auth", tags=["auth"])
OTP_TEXT = {"en": "Agri Mind login code: {code}. Valid 5 minutes. Do not share it with anyone.",
            "hi": "एग्री माइंड लॉगिन कोड: {code}. 5 मिनट तक मान्य। किसी से साझा न करें।",
            "mr": "ॲग्री माइंड लॉगिन कोड: {code}. 5 मिनिटे वैध. कोणालाही सांगू नका."}
fill(OTP_TEXT, "auth.OTP_TEXT")


def otp_sender():
    """Overridden in tests; in the app it's the configured SMS channel."""
    from app.notify.channels import build_senders
    return build_senders(settings())["sms"]


def console_otp_hint(sender, s: Settings, e164: str, code: str) -> None:
    """With no SMS provider (laptop/dev), the code would go nowhere: print it to the API log so the owner can sign in
    (show-login-code.cmd). Never in prod, and never when a real SMS channel is configured."""
    from app.notify.channels import ConsoleSender
    if isinstance(sender, ConsoleSender) and s.env != "prod":
        print(f"[agrimind] LOGIN CODE for {e164[:3]}…{e164[-3:]}: {code} (no SMS provider; dev only)", flush=True)


def phone_login_enabled(s: Settings = Depends(settings)) -> None:
    if not s.phone_login:
        raise HTTPException(404, "Phone login is turned off. Sign in with email and password.")


class Register(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    consent_version: str | None = None
    language: str = "mr"
    role: str = "FARMER"


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    old_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


def _email(raw: str) -> str:
    try:
        return normalize_email(raw)
    except InvalidEmail as e:
        raise HTTPException(422, str(e)) from e


def _check_new_password(pw: str, email: str = "") -> None:
    if len(pw) < PASSWORD_MIN:
        raise HTTPException(422, {"error": "weak_password", "detail": f"Password must be at least {PASSWORD_MIN} characters"})
    if (pw.isdigit() and len(set(pw)) <= 2) or pw.lower() in ("password", "12345678", "agrimind", "password1") or \
            (email and pw.lower() == email.split("@")[0]):
        raise HTTPException(422, {"error": "weak_password", "detail": "Choose a less obvious password"})


def _token(user_id, role, s: Settings, new: bool) -> dict:
    return {"token": issue_token(str(user_id), role, s), "user_id": str(user_id), "role": role, "new_user": new}


@router.post("/register", status_code=201)
def register(body: Register, request: Request, conn=Depends(get_conn), s: Settings = Depends(settings)):
    email = _email(body.email)
    rate_limit(f"register-ip:{client_ip(request)}", 10, 3600)
    _check_new_password(body.password, email)
    if body.consent_version != s.consent_version:
        raise HTTPException(400, {"error": "consent_required", "consent_version": s.consent_version})
    role = body.role if body.role in ("FARMER", "TRADER", "EXPORTER", "FPO") else "FARMER"   # never ADMIN
    lang = body.language if body.language in LANGS else "mr"
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO app.users (email_hash, email_enc, password_hash, password_changed_at, role, language,
                                              consent_at, consent_version, last_login_at)
                       VALUES (%s, pgp_sym_encrypt(%s, %s), %s, now(), %s, %s, now(), %s, now())
                       ON CONFLICT (email_hash) DO NOTHING RETURNING id, role""",
                    (email_hash(email, s), email, s.phone_enc_key, hash_password(body.password), role, lang, s.consent_version))
        row = cur.fetchone()
    conn.commit()
    if row is None:
        raise HTTPException(409, {"error": "email_taken", "detail": "An account with this email already exists. Sign in instead."})
    return _token(row[0], row[1], s, True)


@router.post("/login")
def login(body: Login, request: Request, conn=Depends(get_conn), s: Settings = Depends(settings)):
    email = _email(body.email)
    rate_limit(f"login-ip:{client_ip(request)}", 30, 900)
    rate_limit(f"login-email:{email_hash(email, s)}", 10, 900)     # slows password guessing on one account
    with conn.cursor() as cur:
        cur.execute("""SELECT id, role, password_hash FROM app.users
                       WHERE email_hash=%s AND deletion_requested_at IS NULL""", (email_hash(email, s),))
        row = cur.fetchone()
        if row is None:
            burn_password_check(body.password)
            raise HTTPException(401, {"error": "bad_login", "detail": "Wrong email or password"})
        if not check_password(body.password, row[2]):
            raise HTTPException(401, {"error": "bad_login", "detail": "Wrong email or password"})
        cur.execute("UPDATE app.users SET last_login_at = now() WHERE id=%s", (row[0],))
    conn.commit()
    return _token(row[0], row[1], s, False)


@router.post("/password")
def change_password(body: PasswordChange, request: Request, u: CurrentUser = Depends(current_user),
                    conn=Depends(get_conn), s: Settings = Depends(settings)):
    rate_limit(f"pw-change:{u.id}", 10, 3600)
    with conn.cursor() as cur:
        cur.execute("SELECT password_hash, pgp_sym_decrypt(email_enc, %s) FROM app.users WHERE id=%s", (s.phone_enc_key, u.id))
        stored, email = cur.fetchone()
        if not check_password(body.old_password, stored):
            raise HTTPException(400, {"error": "bad_password", "detail": "Current password is wrong"})
        _check_new_password(body.new_password, email or "")
        cur.execute("UPDATE app.users SET password_hash=%s, password_changed_at=now() WHERE id=%s",
                    (hash_password(body.new_password), u.id))
    conn.commit()
    return {"changed": True}


class OtpRequest(BaseModel):
    phone: str
    language: str = "mr"


class OtpVerify(BaseModel):
    phone: str
    code: str = Field(min_length=6, max_length=6)
    consent_version: str | None = None      # required for new accounts
    language: str = "mr"
    role: str = "FARMER"


def _phone(raw: str) -> str:
    try:
        return normalize_phone(raw)
    except InvalidPhone as e:
        raise HTTPException(422, str(e)) from e


@router.post("/otp/request", status_code=202, dependencies=[Depends(phone_login_enabled)])
def request_otp(body: OtpRequest, request: Request, conn=Depends(get_conn), s: Settings = Depends(settings),
                sender=Depends(otp_sender)):
    e164 = _phone(body.phone)
    ph = phone_hash(e164, s)
    rate_limit(f"otp-ip:{client_ip(request)}", 10, 3600)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM app.otp_codes WHERE phone_hash=%s AND created_at > now() - interval '15 minutes'", (ph,))
        if cur.fetchone()[0] >= s.otp_max_per_phone_15min:
            raise HTTPException(429, "Too many codes requested. Try again in 15 minutes.")
        code = new_otp()
        cur.execute("INSERT INTO app.otp_codes (phone_hash, code_hash, expires_at, request_ip) VALUES (%s,%s,%s,%s)",
                    (ph, otp_hash(ph, code, s), datetime.now(UTC) + timedelta(seconds=s.otp_ttl_seconds),
                     client_ip(request)))
    conn.commit()
    lang = body.language if body.language in OTP_TEXT else "en"
    res = sender.send(e164, Message("Agri Mind", OTP_TEXT[lang].format(code=code), {"type": "OTP"}))
    console_otp_hint(sender, s, e164, code)
    if not res.ok:
        raise HTTPException(503, "Could not send the SMS right now. Please try again.")
    return {"sent": True, "expires_in": s.otp_ttl_seconds}


@router.post("/otp/verify", dependencies=[Depends(phone_login_enabled)])
def verify_otp(body: OtpVerify, request: Request, conn=Depends(get_conn), s: Settings = Depends(settings)):
    e164 = _phone(body.phone)
    ph = phone_hash(e164, s)
    rate_limit(f"verify-ip:{client_ip(request)}", 30, 3600)
    with conn.cursor() as cur:
        cur.execute("""SELECT id, code_hash, attempts FROM app.otp_codes
                       WHERE phone_hash=%s AND consumed_at IS NULL AND expires_at > now()
                       ORDER BY created_at DESC LIMIT 1 FOR UPDATE""", (ph,))
        row = cur.fetchone()
        if not row or row[2] >= s.otp_max_attempts:
            conn.commit()
            raise HTTPException(400, "Code expired or too many tries. Request a new code.")
        oid, chash, _ = row
        if not otp_matches(ph, body.code, chash, s):
            cur.execute("UPDATE app.otp_codes SET attempts = attempts + 1 WHERE id=%s", (oid,))
            conn.commit()
            raise HTTPException(400, "Wrong code")
        cur.execute("UPDATE app.otp_codes SET consumed_at = now() WHERE id=%s", (oid,))
        cur.execute("SELECT id, role FROM app.users WHERE phone_hash=%s", (ph,))
        user = cur.fetchone()
        new = user is None
        if new:
            if body.consent_version != s.consent_version:
                conn.commit()
                raise HTTPException(400, {"error": "consent_required", "consent_version": s.consent_version})
            role = body.role if body.role in ("FARMER", "TRADER", "EXPORTER", "FPO") else "FARMER"   # never ADMIN
            lang = body.language if body.language in LANGS else "mr"
            cur.execute("""INSERT INTO app.users (phone_hash, phone_enc, role, language, consent_at, consent_version, last_login_at)
                           VALUES (%s, pgp_sym_encrypt(%s, %s), %s, %s, now(), %s, now()) RETURNING id, role""",
                        (ph, e164, s.phone_enc_key, role, lang, s.consent_version))
            user = cur.fetchone()
        else:
            cur.execute("UPDATE app.users SET last_login_at = now() WHERE id=%s", (user[0],))
    conn.commit()
    return {"token": issue_token(str(user[0]), user[1], s), "user_id": str(user[0]), "role": user[1], "new_user": new}
