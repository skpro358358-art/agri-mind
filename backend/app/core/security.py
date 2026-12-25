"""Emails, passwords, phone numbers, OTP codes and JWTs.

* Emails are lower-cased, looked up by an HMAC hash and stored encrypted (pgcrypto), like phone numbers.
* Passwords are hashed with scrypt and a random salt; only the hash is stored.

* Phone numbers are normalised to E.164 (+91XXXXXXXXXX), looked up by an HMAC hash, and stored encrypted
  (pgcrypto). The plain number is only decrypted to send an SMS/WhatsApp message.
* OTP codes are 6 random digits, stored only as an HMAC, valid for 5 minutes, with at most 5 tries.
* JWTs are HS256, signed with JWT_SECRET, and carry the user id and role.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

IN_MOBILE = re.compile(r"^[6-9]\d{9}$")


class InvalidPhone(ValueError):
    pass


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not IN_MOBILE.match(digits):
        raise InvalidPhone("Enter a 10-digit Indian mobile number")
    return "+91" + digits


EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[a-z]{2,}$")
PASSWORD_MIN = 8


class InvalidEmail(ValueError):
    pass


def normalize_email(raw: str) -> str:
    e = (raw or "").strip().lower()
    if len(e) > 254 or not EMAIL.match(e) or ".." in e:
        raise InvalidEmail("Enter a valid email address")
    return e


def email_hash(email: str, s: Settings) -> str:
    return _hmac(s.phone_pepper, "email:" + email)


_SCRYPT = (2 ** 14, 8, 1)


def hash_password(pw: str) -> str:
    n, r, p = _SCRYPT
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, n, r, p, salt, h = stored.split("$")
        assert algo == "scrypt"
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(h) // 2)
    except (ValueError, AssertionError):
        return False
    return hmac.compare_digest(got.hex(), h)


_DUMMY = hash_password("not-a-real-password")


def burn_password_check(pw: str) -> None:
    """Same work as a real check, so a wrong email takes as long as a wrong password."""
    check_password(pw, _DUMMY)


def _hmac(key: str, msg: str) -> str:
    return hmac.new(key.encode(), msg.encode(), hashlib.sha256).hexdigest()


def phone_hash(e164: str, s: Settings) -> str:
    return _hmac(s.phone_pepper, e164)


def new_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def otp_hash(p_hash: str, code: str, s: Settings) -> str:
    return _hmac(s.phone_pepper, f"otp:{p_hash}:{code}")


def otp_matches(p_hash: str, code: str, stored: str, s: Settings) -> bool:
    return hmac.compare_digest(otp_hash(p_hash, code, s), stored)


def issue_token(user_id: str, role: str, s: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode({"sub": user_id, "role": role, "iat": now, "exp": now + timedelta(days=s.jwt_days)},
                      s.jwt_secret, algorithm="HS256")


def decode_token(token: str, s: Settings) -> dict:
    return jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
