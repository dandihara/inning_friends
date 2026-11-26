"""/v1/auth/* routes.

Flow (Google):
1. SPA fetches GET /v1/auth/providers → learns public client_id.
2. SPA POSTs /v1/auth/google/attempt → server mints a short-lived login-attempt
   row, sets an HttpOnly ``im_attempt`` binding cookie, and returns
   ``{nonce, csrf_token, attempt_id}``. SPA passes ``nonce`` into
   ``google.accounts.id.initialize({nonce, ...})``.
3. SPA POSTs the Google credential to /v1/auth/google/callback with the
   attempt_id, the CSRF header, and the binding cookie. Server:
   - requires strict Origin, application/json, CSRF header, binding cookie,
   - verifies credential signature + aud + iss + exp + nonce,
   - atomically consumes the attempt row (UPDATE ... WHERE used_at IS NULL)
     so the attempt cannot be replayed or used by another browser.
4. Known identity → cookie session issued immediately. New identity → a
   single-use pending_registration bound to the SAME browser (same binding
   cookie) is created; the SPA POSTs /v1/auth/pending/complete to finalise.
"""
from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import and_, insert, select, update
from sqlalchemy.exc import IntegrityError

from . import config
from .auth import (
    ATTEMPT_COOKIE_NAME, CSRF_COOKIE_NAME, COOKIE_NAME,
    PENDING_BINDING_COOKIE_NAME, clear_session_cookie, issue_cookie_session,
    require_origin, revoke_session_by_cookie, set_cookie_pair, sha256_hex,
)
from .config import session_cookie_secure
from .db import (
    engine, login_attempts, pending_registrations, sessions, teams,
    user_identities, users,
)
from .google_verifier import GoogleVerificationError, verify_credential
from .schemas import GoogleCredentialIn, PendingCompleteIn
from .utils import default_clock, is_min_age


router = APIRouter(prefix="/v1/auth", tags=["auth"])

ATTEMPT_TTL = timedelta(minutes=10)
PENDING_TTL = timedelta(minutes=10)
PROVIDER_GOOGLE = "google"

# Client-facing error. Deliberately generic — verifier exception class names are
# never echoed to the user; details go to server logs only.
GENERIC_LOGIN_ERROR = "로그인을 완료할 수 없습니다. 다시 시도하세요."


def _utcnow() -> datetime:
    return datetime.utcnow()


def _require_json(request: Request) -> None:
    ct = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if ct != "application/json":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            "application/json 요청만 허용됩니다.")


def _set_binding_cookie(response: Response, name: str, value: str, ttl: timedelta) -> None:
    response.set_cookie(
        name, value,
        httponly=True, samesite="lax",
        secure=session_cookie_secure(),
        max_age=int(ttl.total_seconds()), path="/",
    )


def _clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/")


# ---- providers -------------------------------------------------------------

@router.get("/providers")
def get_providers():
    return config.public_config()


# ---- attempt init ---------------------------------------------------------

@router.post("/google/attempt", dependencies=[Depends(require_origin)])
def google_attempt(request: Request, response: Response):
    _require_json(request)
    if not config.google_enabled():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Google 로그인이 구성되지 않았습니다.")
    attempt_id = secrets.token_urlsafe(18)
    nonce = secrets.token_urlsafe(24)
    csrf_token = secrets.token_urlsafe(24)
    binding_secret = secrets.token_urlsafe(24)
    now = _utcnow()
    with engine().begin() as conn:
        conn.execute(insert(login_attempts).values(
            id=attempt_id, nonce=nonce,
            csrf_hash=sha256_hex(csrf_token),
            binding_hash=sha256_hex(binding_secret),
            created_at=now, expires_at=now + ATTEMPT_TTL, used_at=None,
        ))
    _set_binding_cookie(response, ATTEMPT_COOKIE_NAME, binding_secret, ATTEMPT_TTL)
    return {
        "attempt_id": attempt_id,
        "nonce": nonce,
        "csrf_token": csrf_token,
        "expires_in": int(ATTEMPT_TTL.total_seconds()),
    }


# ---- Google callback -------------------------------------------------------

def _touch_identity(conn, identity_row_id: int) -> None:
    conn.execute(update(user_identities)
                 .where(user_identities.c.id == identity_row_id)
                 .values(last_login_at=_utcnow()))


def _finalize_login(response: Response, user_id: int, nickname: str) -> dict:
    cookie_value, csrf = issue_cookie_session(user_id)
    set_cookie_pair(response, cookie_value, csrf)
    # Attempt/pending binding cookies are consumed; clear them.
    _clear_cookie(response, ATTEMPT_COOKIE_NAME)
    _clear_cookie(response, PENDING_BINDING_COOKIE_NAME)
    return {
        "status": "ok",
        "user": {"id": user_id, "nickname": nickname},
        "csrf_token": csrf,
    }


def _create_pending(conn, provider: str, subject: str, email: Optional[str],
                    email_verified: bool, display_name: Optional[str],
                    binding_hash: str) -> tuple[str, str]:
    pending_id = secrets.token_urlsafe(24)
    csrf_token = secrets.token_urlsafe(24)
    now = _utcnow()
    conn.execute(insert(pending_registrations).values(
        id=pending_id, provider=provider, subject=subject,
        email=email, email_verified=1 if email_verified else 0,
        display_name=display_name,
        csrf_hash=sha256_hex(csrf_token),
        binding_hash=binding_hash,
        created_at=now, expires_at=now + PENDING_TTL, used_at=None,
    ))
    return pending_id, csrf_token


def _consume_attempt_atomically(attempt_id: str, csrf_header: str,
                                binding_secret: str) -> str:
    """Return nonce iff attempt existed, unused, unexpired, csrf+binding match,
    and we were the thread that flipped used_at. Else raise 400 (generic)."""
    now = _utcnow()
    expected_csrf_h = sha256_hex(csrf_header)
    expected_bind_h = sha256_hex(binding_secret)
    with engine().begin() as conn:
        row = conn.execute(
            select(login_attempts).where(login_attempts.c.id == attempt_id)
        ).mappings().first()
        if (not row or row["used_at"] is not None or row["expires_at"] <= now
                or row["csrf_hash"] != expected_csrf_h
                or row["binding_hash"] != expected_bind_h):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, GENERIC_LOGIN_ERROR)
        # Atomic consume: UPDATE ... WHERE used_at IS NULL — rowcount must be 1.
        res = conn.execute(update(login_attempts).where(and_(
            login_attempts.c.id == attempt_id,
            login_attempts.c.used_at.is_(None),
        )).values(used_at=now))
        if (res.rowcount or 0) != 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, GENERIC_LOGIN_ERROR)
        return str(row["nonce"])


@router.post("/google/callback", dependencies=[Depends(require_origin)])
def google_callback(
    body: GoogleCredentialIn, request: Request, response: Response,
    im_attempt: Optional[str] = Cookie(default=None),
):
    _require_json(request)
    if not config.google_enabled():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Google 로그인이 구성되지 않았습니다.")

    attempt_id = (body.attempt_id or "").strip()
    csrf_header = request.headers.get("x-csrf-token", "").strip()
    if not attempt_id or not csrf_header or not im_attempt:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, GENERIC_LOGIN_ERROR)

    expected_nonce = _consume_attempt_atomically(attempt_id, csrf_header, im_attempt)

    try:
        identity = verify_credential(body.credential, expected_nonce=expected_nonce)
    except GoogleVerificationError:
        # Attempt already consumed (field-validation on the credential itself
        # is the user's responsibility to restart). Generic error — class name
        # not exposed.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, GENERIC_LOGIN_ERROR)

    with engine().begin() as conn:
        row = conn.execute(
            select(user_identities.c.id, user_identities.c.user_id)
            .where(and_(user_identities.c.provider == PROVIDER_GOOGLE,
                        user_identities.c.subject == identity.subject))
        ).first()
        if row:
            identity_row_id, uid = int(row[0]), int(row[1])
            urow = conn.execute(select(users.c.nickname).where(users.c.id == uid)).first()
            if not urow:
                row = None
            else:
                _touch_identity(conn, identity_row_id)
                nickname = urow[0]

        if row:
            # NB: finalize outside the conn would be nicer but set_cookie is
            # safe to call now; the transaction has nothing pending here.
            pass
        else:
            # Issue a fresh binding cookie for the pending-onboarding step and
            # create the pending row in the same transaction.
            pending_binding = secrets.token_urlsafe(24)
            pending_id, csrf_token = _create_pending(
                conn, PROVIDER_GOOGLE, identity.subject, identity.email,
                identity.email_verified, identity.name,
                binding_hash=sha256_hex(pending_binding),
            )

    if row:
        return _finalize_login(response, uid, nickname)

    _set_binding_cookie(response, PENDING_BINDING_COOKIE_NAME, pending_binding, PENDING_TTL)
    _clear_cookie(response, ATTEMPT_COOKIE_NAME)
    return {
        "status": "pending",
        "pending_id": pending_id,
        "csrf_token": csrf_token,
        "expires_in": int(PENDING_TTL.total_seconds()),
        "suggested_display_name": identity.name,
    }


# ---- pending onboarding completion ----------------------------------------

@router.post("/pending/complete", dependencies=[Depends(require_origin)])
def pending_complete(
    body: PendingCompleteIn, request: Request, response: Response,
    im_pending: Optional[str] = Cookie(default=None),
):
    _require_json(request)
    csrf_header = request.headers.get("x-csrf-token")
    if not csrf_header or not im_pending:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF 토큰이 필요합니다.")

    # Validate shape early so a user who mistyped nickname/team can retry
    # without losing the pending challenge. These do not consume the row.
    try:
        birth = date.fromisoformat(body.birthdate)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "생년월일 형식이 올바르지 않습니다.")
    if birth.year < 1900 or birth > default_clock().date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "생년월일 범위가 올바르지 않습니다.")
    if not is_min_age(body.birthdate):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "만 14세 미만은 가입할 수 없습니다.")

    csrf_h = sha256_hex(csrf_header)
    bind_h = sha256_hex(im_pending)
    now = _utcnow()

    with engine().begin() as conn:
        tcode = conn.execute(select(teams.c.code).where(teams.c.code == body.team_code)).first()
        if not tcode:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "응원팀 코드가 올바르지 않습니다.")

        prow = conn.execute(
            select(pending_registrations)
            .where(pending_registrations.c.id == body.pending_id)
        ).mappings().first()
        if (not prow or prow["used_at"] is not None or prow["expires_at"] <= now
                or prow["csrf_hash"] != csrf_h
                or prow["binding_hash"] != bind_h):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, GENERIC_LOGIN_ERROR)

        dup = conn.execute(select(users.c.id).where(users.c.nickname == body.nickname)).first()
        if dup:
            raise HTTPException(status.HTTP_409_CONFLICT, "이미 사용 중인 닉네임입니다.")

        # Insert user + identity + atomic single-use claim of pending row in the
        # same transaction. Rowcount 1 is the only accepted outcome.
        try:
            uid = conn.execute(insert(users).values(
                nickname=body.nickname, birthdate=body.birthdate,
                team_code=body.team_code, privacy="friends",
                created_at=now,
            )).inserted_primary_key[0]
        except IntegrityError:
            raise HTTPException(status.HTTP_409_CONFLICT, "이미 사용 중인 닉네임입니다.")

        try:
            conn.execute(insert(user_identities).values(
                user_id=uid, provider=prow["provider"], subject=prow["subject"],
                email=prow["email"], email_verified=prow["email_verified"],
                display_name=prow["display_name"],
                linked_at=now, last_login_at=now,
            ))
        except IntegrityError:
            conn.execute(update(pending_registrations)
                         .where(and_(
                             pending_registrations.c.id == body.pending_id,
                             pending_registrations.c.used_at.is_(None),
                         ))
                         .values(used_at=now))
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "동일 소셜 계정이 이미 연결되어 있습니다. 로그인 해 주세요.")

        res = conn.execute(update(pending_registrations)
                           .where(and_(
                               pending_registrations.c.id == body.pending_id,
                               pending_registrations.c.used_at.is_(None),
                           ))
                           .values(used_at=now))
        if (res.rowcount or 0) != 1:
            # Lost a race to another consumer: roll back by raising.
            raise HTTPException(status.HTTP_400_BAD_REQUEST, GENERIC_LOGIN_ERROR)

    return _finalize_login(response, int(uid), body.nickname)


# ---- logout ----------------------------------------------------------------

@router.post("/logout")
def logout(request: Request, response: Response,
           im_sess: Optional[str] = Cookie(default=None),
           x_csrf_token: Optional[str] = __import__("fastapi").Header(default=None)):
    # Idempotent for unauthenticated callers; strict for authenticated ones.
    if im_sess:
        # Authenticated session present: enforce strict Origin + CSRF before
        # revoking, so a cross-site logout CSRF cannot force sign-out.
        require_origin(request)
        from .auth import _resolve_cookie_session
        resolved = _resolve_cookie_session(im_sess)
        if not resolved:
            clear_session_cookie(response)
            return {"ok": True}
        _uid, csrf_hash = resolved
        import hmac as _hmac
        if not x_csrf_token or not _hmac.compare_digest(
                sha256_hex(x_csrf_token), csrf_hash):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF 토큰이 필요합니다.")
        revoke_session_by_cookie(im_sess)
    clear_session_cookie(response)
    return {"ok": True}
