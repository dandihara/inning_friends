"""Google Identity Services ID-token verification.

Production verification delegates to ``google.oauth2.id_token.verify_oauth2_token``
which fetches Google's JWKS, enforces the signature, iss, aud and exp claims.
We layer additional checks (azp, sub non-empty, nonce if supplied) on top.

Tests inject a fake verifier via ``set_verifier`` so no network or real signing
key is required; the production path never accepts an unsigned decoded JWT.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from .config import google_web_client_id


class GoogleVerificationError(Exception):
    """Raised when the Google ID token is invalid or untrustworthy."""


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: Optional[str]
    email_verified: bool
    name: Optional[str]
    nonce: Optional[str]


# Verifier = fn(credential: str, expected_aud: str) -> dict (claims)
Verifier = Callable[[str, str], dict]

_VERIFIER: Optional[Verifier] = None


def set_verifier(fn: Optional[Verifier]) -> None:
    """Install a verifier. ``None`` restores the production (google-auth) path.

    Only used by tests. Production code never invokes this with a bypass that
    accepts unsigned tokens — the default path always checks signatures.
    """
    global _VERIFIER
    _VERIFIER = fn


_CACHED_REQUEST = None  # persistent transport; certificates are still fetched


def _default_verifier(credential: str, expected_aud: str) -> dict:
    # Imported lazily so the module is importable even if google-auth is missing
    # (e.g. provider disabled). verify_oauth2_token validates signature, iss,
    # aud and exp. See https://developers.google.com/identity/gsi/web/guides/verify-google-id-token
    global _CACHED_REQUEST
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token as g_id_token

    if _CACHED_REQUEST is None:
        # Reuse connections through a persistent requests.Session. This is not
        # an HTTP response cache; Google certificate fetches still occur.
        try:
            import requests as _requests  # noqa: F401
        except Exception as exc:  # pragma: no cover - transport missing
            raise GoogleVerificationError(
                "requests transport missing (install google-auth[requests])"
            ) from exc

        class _BoundedRequest(g_requests.Request):
            def __call__(self, url, method="GET", body=None, headers=None, timeout=10, **kwargs):  # type: ignore[override]
                return super().__call__(url, method=method, body=body, headers=headers,
                                        timeout=timeout, **kwargs)

        _CACHED_REQUEST = _BoundedRequest()

    return g_id_token.verify_oauth2_token(
        credential, _CACHED_REQUEST, expected_aud, clock_skew_in_seconds=10,
    )


_ALLOWED_ISS = {"accounts.google.com", "https://accounts.google.com"}
_MAX_CREDENTIAL_LEN = 8192


def verify_credential(credential: str, *, expected_nonce: Optional[str] = None) -> GoogleIdentity:
    """Verify a Google ID-token credential string and return the identity.

    Raises GoogleVerificationError on any failure. Never returns the raw token.
    """
    if not isinstance(credential, str) or not credential:
        raise GoogleVerificationError("missing credential")
    if len(credential) > _MAX_CREDENTIAL_LEN:
        raise GoogleVerificationError("credential too large")
    aud = google_web_client_id()
    if not aud:
        raise GoogleVerificationError("google provider not configured")

    verifier = _VERIFIER or _default_verifier
    try:
        claims = verifier(credential, aud)
    except GoogleVerificationError:
        raise
    except Exception as exc:  # google-auth raises ValueError on bad tokens
        raise GoogleVerificationError(f"token rejected: {type(exc).__name__}") from exc

    if not isinstance(claims, dict):
        raise GoogleVerificationError("verifier returned non-dict claims")

    iss = claims.get("iss")
    if iss not in _ALLOWED_ISS:
        raise GoogleVerificationError("invalid iss")
    claimed_aud = claims.get("aud")
    if claimed_aud != aud:
        raise GoogleVerificationError("invalid aud")
    azp = claims.get("azp")
    if azp is not None and azp != aud:
        # azp is optional; when present it must match our client_id too.
        raise GoogleVerificationError("invalid azp")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise GoogleVerificationError("missing sub")
    if expected_nonce is not None:
        got = claims.get("nonce")
        if not isinstance(got, str) or got != expected_nonce:
            raise GoogleVerificationError("nonce mismatch")

    email = claims.get("email")
    if email is not None and not isinstance(email, str):
        email = None
    name = claims.get("name")
    if name is not None and not isinstance(name, str):
        name = None
    return GoogleIdentity(
        subject=sub.strip(),
        email=email,
        email_verified=bool(claims.get("email_verified")),
        name=name,
        nonce=claims.get("nonce") if isinstance(claims.get("nonce"), str) else None,
    )
