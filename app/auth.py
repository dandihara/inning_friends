"""Authentication primitives.

Cookie session shape (kind='cookie'):
- Cookie value: ``<lookup_id>.<secret>``
- DB row stores: ``token=lookup_id``, ``secret_hash=SHA-256(secret)``,
  ``csrf_hash=SHA-256(csrf_token)``. A DB read never yields a reusable cookie.
- CSRF: companion ``im_csrf`` cookie (non-HttpOnly) + ``X-CSRF-Token`` header.
  Mutations also enforce strict Origin match.

Legacy bearer (kind='bearer') is retained ONLY when DEMO_MODE is enabled.
When DEMO_MODE is off, legacy bearer tokens never authenticate — so a token
issued during a prior demo run cannot authenticate in production.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Cookie, Header, HTTPException, Request, Response, status
from sqlalchemy import and_, insert, select, update

from .config import ConfigError, app_origin, demo_mode_enabled, session_cookie_secure
from .db import engine, sessions, users


COOKIE_NAME = "im_sess"
CSRF_COOKIE_NAME = "im_csrf"
ATTEMPT_COOKIE_NAME = "im_attempt"
PENDING_BINDING_COOKIE_NAME = "im_pending"
CSRF_HEADER_NAME = "x-csrf-token"
SESSION_TTL = timedelta(days=14)


# ---- helpers ---------------------------------------------------------------

def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# backwards-compatible alias (used internally)
_sha256_hex = sha256_hex


def _now() -> datetime:
    return datetime.utcnow()


def require_demo_mode() -> None:
    if not demo_mode_enabled():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "DEMO_MODE가 꺼져 있습니다.")


# ---- legacy bearer token (demo only) ---------------------------------------

def issue_token(user_id: int) -> str:
    """Legacy bearer token. Only usable while DEMO_MODE is enabled."""
    token = secrets.token_hex(24)
    with engine().begin() as conn:
        conn.execute(insert(sessions).values(
            token=token, user_id=user_id, created_at=_now(),
            kind="bearer",
        ))
    return token


# ---- cookie session --------------------------------------------------------

def _fresh_triple() -> tuple[str, str, str]:
    # lookup id, session secret, csrf token
    return (secrets.token_urlsafe(16),
            secrets.token_urlsafe(32),
            secrets.token_urlsafe(24))


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


def issue_cookie_session(user_id: int) -> tuple[str, str]:
    """Return (cookie_value, csrf_token). cookie_value = ``id.secret``."""
    sid, secret, csrf_token = _fresh_triple()
    now = _now()
    with engine().begin() as conn:
        conn.execute(insert(sessions).values(
            token=sid,
            secret_hash=_sha256_hex(secret),
            csrf_hash=_sha256_hex(csrf_token),
            user_id=user_id,
            created_at=now,
            expires_at=now + SESSION_TTL,
            kind="cookie",
        ))
    return f"{sid}.{secret}", csrf_token


def set_cookie_pair(response: Response, cookie_value: str, csrf_token: str) -> None:
    secure = session_cookie_secure()
    response.set_cookie(
        COOKIE_NAME, cookie_value,
        httponly=True, samesite="lax", secure=secure,
        max_age=int(SESSION_TTL.total_seconds()), path="/",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME, csrf_token,
        httponly=False, samesite="lax", secure=secure,
        max_age=int(SESSION_TTL.total_seconds()), path="/",
    )


def _resolve_cookie_session(cookie_value: str) -> Optional[tuple[int, str]]:
    """Validate cookie value ``id.secret`` and return (user_id, csrf_hash)."""
    if not cookie_value or "." not in cookie_value:
        return None
    sid, _, secret = cookie_value.partition(".")
    if not sid or not secret:
        return None
    with engine().begin() as conn:
        row = conn.execute(
            select(sessions.c.user_id, sessions.c.secret_hash,
                   sessions.c.csrf_hash, sessions.c.expires_at,
                   sessions.c.revoked_at, sessions.c.kind)
            .where(sessions.c.token == sid)
        ).first()
    if not row:
        return None
    uid, secret_hash, csrf_hash, expires_at, revoked_at, kind = row
    if kind != "cookie" or not secret_hash or not csrf_hash:
        return None
    if revoked_at is not None:
        return None
    if expires_at is not None and _now() > expires_at:
        return None
    if not hmac.compare_digest(_sha256_hex(secret), str(secret_hash)):
        return None
    return int(uid), str(csrf_hash)


def revoke_session_by_cookie(cookie_value: Optional[str]) -> None:
    if not cookie_value or "." not in cookie_value:
        return
    sid = cookie_value.split(".", 1)[0]
    with engine().begin() as conn:
        conn.execute(update(sessions).where(and_(
            sessions.c.token == sid, sessions.c.kind == "cookie",
        )).values(revoked_at=_now()))


# backwards-compatible alias used by auth_routes.logout
def revoke_session_by_sid(cookie_value: Optional[str]) -> None:
    revoke_session_by_cookie(cookie_value)


# ---- request guards --------------------------------------------------------

def _verify_origin(request: Request) -> None:
    try:
        allowed = app_origin()
    except ConfigError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "로그인 설정을 확인할 수 없습니다.")
    origin = request.headers.get("origin")
    if origin is not None and origin != "":
        # Strict exact match. If Origin is explicitly provided and mismatches,
        # reject — do NOT fall back to Referer, which an attacker cannot forge
        # to a trusted value but also cannot suppress on same-origin forms.
        if origin.rstrip("/") == allowed:
            return
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin이 허용되지 않습니다.")
    referer = request.headers.get("referer")
    if referer and referer.startswith(allowed + "/"):
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin이 허용되지 않습니다.")


def require_origin(request: Request) -> None:
    """Public dependency: enforce strict Origin/Referer match for auth POSTs."""
    _verify_origin(request)


def _resolve_bearer(authorization: Optional[str]) -> Optional[int]:
    # Legacy bearer is honoured only while DEMO_MODE is enabled. Otherwise any
    # existing token (including ones minted during a prior demo run) is dead.
    if not demo_mode_enabled():
        return None
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    with engine().begin() as conn:
        row = conn.execute(select(sessions.c.user_id, sessions.c.revoked_at,
                                  sessions.c.kind).where(sessions.c.token == token)).first()
    if not row:
        return None
    uid, revoked_at, kind = row
    if kind != "bearer" or revoked_at is not None:
        return None
    with engine().begin() as conn:
        urow = conn.execute(select(users.c.id).where(users.c.id == int(uid))).first()
    if not urow:
        return None
    return int(uid)


def _resolve_cookie(cookie_value: Optional[str], csrf_header: Optional[str],
                    *, require_csrf: bool) -> Optional[int]:
    if not cookie_value:
        return None
    resolved = _resolve_cookie_session(cookie_value)
    if not resolved:
        return None
    uid, csrf_hash = resolved
    if require_csrf:
        if not csrf_header:
            return None
        if not hmac.compare_digest(_sha256_hex(csrf_header), csrf_hash):
            return None
    with engine().begin() as conn:
        urow = conn.execute(select(users.c.id).where(users.c.id == uid)).first()
    if not urow:
        return None
    return uid


def require_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    im_sess: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> int:
    """Resolve a user from either (a) HttpOnly cookie session + CSRF (preferred)
    or (b) legacy Bearer header (only while DEMO_MODE is on).

    When a cookie IS present but invalid/CSRF-missing we return 401 immediately
    rather than falling back to a bearer token — otherwise a stale legacy token
    in localStorage would silently re-authenticate a user whose cookie session
    was revoked.
    """
    method = request.method.upper()
    requires_csrf = method not in {"GET", "HEAD", "OPTIONS"}

    if im_sess:
        if requires_csrf:
            _verify_origin(request)
        uid = _resolve_cookie(im_sess, x_csrf_token, require_csrf=requires_csrf)
        if uid is not None:
            return uid
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "세션이 만료되었습니다.")

    uid = _resolve_bearer(authorization)
    if uid is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "토큰이 필요합니다.")
    return uid


__all__ = [
    "COOKIE_NAME", "CSRF_COOKIE_NAME", "CSRF_HEADER_NAME",
    "ATTEMPT_COOKIE_NAME", "PENDING_BINDING_COOKIE_NAME",
    "sha256_hex", "demo_mode_enabled", "issue_token", "issue_cookie_session",
    "set_cookie_pair", "clear_session_cookie", "revoke_session_by_cookie",
    "revoke_session_by_sid",
    "require_user", "require_demo_mode", "require_origin",
]
