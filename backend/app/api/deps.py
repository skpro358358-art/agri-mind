"""Shared API dependencies: DB connection, settings, current user, role checks, rate limits."""
from __future__ import annotations

from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, Request

from app.core.config import Settings, get_settings
from app.core.db import get_conn
from app.core.ratelimit import limiter
from app.core.security import decode_token

LANGS = ("en", "hi", "mr", "gu", "kn", "te", "ta")


@dataclass
class CurrentUser:
    id: str
    role: str
    language: str


def settings() -> Settings:
    return get_settings()


def current_user(authorization: str | None = Header(None), conn=Depends(get_conn),
                 s: Settings = Depends(settings), x_app_version: str | None = Header(None),
                 x_app_platform: str | None = Header(None)) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Login required")
    try:
        claims = decode_token(authorization.split(" ", 1)[1], s)
    except jwt.PyJWTError as e:
        raise HTTPException(401, "Session expired, please log in again") from e
    with conn.cursor() as cur:
        cur.execute("SELECT id, role, language FROM app.users WHERE id=%s AND deletion_requested_at IS NULL",
                    (claims["sub"],))
        row = cur.fetchone()
    if not row:
        raise HTTPException(401, "Account not found")
    touch_last_seen(conn, str(row[0]), x_app_version, x_app_platform)
    return CurrentUser(str(row[0]), row[1], row[2])


def optional_user(request: Request, authorization: str | None = Header(None), conn=Depends(get_conn),
                  s: Settings = Depends(settings), x_app_version: str | None = Header(None),
                  x_app_platform: str | None = Header(None)) -> CurrentUser | None:
    """The signed-in user, or None for the public website (no login). A bad or expired token still gets 401."""
    if not authorization:
        return None
    return current_user(authorization, conn, s, x_app_version, x_app_platform)


def touch_last_seen(conn, user_id: str, version: str | None, platform: str | None) -> None:
    """Activity for follow-up (who is still using the app, on which version). At most one write per user per hour."""
    plat = platform if platform in ("android", "ios", "web") else None
    with conn.cursor() as cur:
        cur.execute("""UPDATE app.users SET last_seen_at=now(),
                              app_version=COALESCE(%s, app_version), app_platform=COALESCE(%s, app_platform)
                       WHERE id=%s AND (last_seen_at IS NULL OR last_seen_at < now() - interval '1 hour'
                                        OR app_version IS DISTINCT FROM COALESCE(%s, app_version))""",
                    ((version or "")[:20] or None, plat, user_id, (version or "")[:20] or None))
    conn.commit()


def require_admin(u: CurrentUser = Depends(current_user)) -> CurrentUser:
    if u.role != "ADMIN":
        raise HTTPException(403, "Admins only")
    return u


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def rate_limit(key: str, limit: int, window_s: int):
    if not limiter.allow(key, limit, window_s):
        raise HTTPException(429, "Too many requests, please wait a little and try again")
