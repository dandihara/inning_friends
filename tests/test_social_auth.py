"""Social (Google) login integration tests.

The Google verifier is stubbed via ``google_verifier.set_verifier``; no network
and no real signing key are required. The production code path still requires
google-auth to perform signature verification — this test seam does NOT bypass
signature checks in production.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import main as main_mod
from app import google_verifier
from app.db import engine, login_attempts, pending_registrations, sessions
from app.seed import seed_all


CLIENT_ID = "test-client.apps.googleusercontent.com"
ORIGIN = "http://localhost:8765"


@pytest.fixture(autouse=True)
def _configure(monkeypatch):
    monkeypatch.setenv("GOOGLE_WEB_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("APP_ORIGIN", ORIGIN)
    monkeypatch.setenv("DEMO_MODE", "true")
    google_verifier.set_verifier(None)
    yield
    google_verifier.set_verifier(None)


def _install_verifier(**claims):
    base = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": claims.pop("sub", "google-sub-123"),
        "email": claims.pop("email", "player@example.com"),
        "email_verified": claims.pop("email_verified", True),
        "name": claims.pop("name", "Player"),
        "exp": int(time.time()) + 3600,
    }
    base.update(claims)
    if "nonce" not in base:
        base["nonce"] = None  # will be overwritten per-attempt by helper

    nonce_box = {"expected": None}

    def _fake(cred: str, expected_aud: str):
        assert cred, "credential required"
        assert expected_aud == CLIENT_ID
        out = dict(base)
        if nonce_box["expected"] is not None:
            out["nonce"] = nonce_box["expected"]
        return out

    google_verifier.set_verifier(_fake)
    return nonce_box


def _client():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    c.headers.update({"Origin": ORIGIN})
    return c


def _signed_post(c, path, json=None, headers=None, cookies=None):
    h = {"Origin": ORIGIN, "Content-Type": "application/json"}
    if headers:
        h.update(headers)
    return c.post(path, json=json, headers=h, cookies=cookies)


def _start_attempt(c):
    r = _signed_post(c, "/v1/auth/google/attempt", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    attempt_cookie = r.cookies.get("im_attempt")
    assert attempt_cookie, "attempt binding cookie required"
    return body, attempt_cookie


def _do_callback(c, nonce_box=None):
    body, attempt_cookie = _start_attempt(c)
    if nonce_box is not None:
        nonce_box["expected"] = body["nonce"]
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": attempt_cookie},
    )
    return r


# ---- providers -------------------------------------------------------------

def test_providers_lists_google_when_configured():
    c = _client()
    j = c.get("/v1/auth/providers").json()
    assert j["origin"] == ORIGIN
    assert [p["id"] for p in j["providers"]] == ["google"]
    assert j["providers"][0]["client_id"] == CLIENT_ID


def test_providers_empty_when_unconfigured(monkeypatch):
    monkeypatch.delenv("GOOGLE_WEB_CLIENT_ID", raising=False)
    c = _client()
    assert c.get("/v1/auth/providers").json()["providers"] == []


def test_providers_rejects_placeholder_client_id(monkeypatch):
    monkeypatch.setenv("GOOGLE_WEB_CLIENT_ID",
                       "REPLACE_WITH_YOUR_PUBLIC_CLIENT_ID.apps.googleusercontent.com")
    c = _client()
    assert c.get("/v1/auth/providers").json()["providers"] == []


def test_callback_fails_closed_without_config(monkeypatch):
    monkeypatch.delenv("GOOGLE_WEB_CLIENT_ID", raising=False)
    c = _client()
    # Attempt init itself must 503 when provider disabled.
    r = _signed_post(c, "/v1/auth/google/attempt", json={})
    assert r.status_code == 503


# ---- attempt / nonce / binding guards -------------------------------------

def test_callback_without_attempt_rejected():
    _install_verifier()
    c = _client()
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": "does-not-exist-123"},
        headers={"X-CSRF-Token": "irrelevant"},
    )
    assert r.status_code == 400


def test_callback_without_binding_cookie_rejected():
    nonce_box = _install_verifier()
    c = _client()
    body, _ = _start_attempt(c)
    nonce_box["expected"] = body["nonce"]
    c.cookies.clear()  # another browser has no binding cookie
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
    )
    assert r.status_code == 400


def test_callback_rejects_other_browser_binding():
    nonce_box = _install_verifier()
    c = _client()
    body, _ = _start_attempt(c)
    nonce_box["expected"] = body["nonce"]
    c.cookies.clear()
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": "attacker-guessed-binding"},
    )
    assert r.status_code == 400


def test_callback_rejects_nonce_mismatch():
    _install_verifier(nonce="wrong-nonce")  # verifier returns fixed nonce
    c = _client()
    body, binding = _start_attempt(c)
    # Do NOT update nonce_box: verifier will return its hard-coded wrong nonce.
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code == 401


def test_attempt_single_use_cannot_replay():
    nonce_box = _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    nonce_box["expected"] = body["nonce"]
    hdrs = {"X-CSRF-Token": body["csrf_token"]}
    cks = {"im_attempt": binding}
    payload = {"credential": "fake-token-value", "attempt_id": body["attempt_id"]}
    r1 = _signed_post(c, "/v1/auth/google/callback", json=payload, headers=hdrs, cookies=cks)
    assert r1.status_code == 200
    r2 = _signed_post(c, "/v1/auth/google/callback", json=payload, headers=hdrs, cookies=cks)
    assert r2.status_code == 400  # attempt consumed


def test_attempt_rejected_after_expiry():
    nonce_box = _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    nonce_box["expected"] = body["nonce"]
    # Hand-expire the attempt row.
    with engine().begin() as conn:
        conn.execute(update(login_attempts).where(
            login_attempts.c.id == body["attempt_id"]
        ).values(expires_at=datetime.utcnow() - timedelta(seconds=1)))
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code == 400


def test_callback_requires_json_content_type():
    _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    r = c.post(
        "/v1/auth/google/callback",
        data='{"credential":"x","attempt_id":"y"}',
        headers={"Origin": ORIGIN, "Content-Type": "text/plain",
                 "X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    # 415 (our explicit guard) or 422 (FastAPI body parser) both reject.
    assert r.status_code in (415, 422)


# ---- verifier guards -------------------------------------------------------

def test_callback_rejects_invalid_aud():
    _install_verifier(aud="other-client.apps.googleusercontent.com")
    c = _client()
    r = _do_callback(c)
    assert r.status_code == 401
    # Generic user-facing error; no verifier class names leaked.
    assert "GoogleVerificationError" not in r.text
    assert "ValueError" not in r.text


def test_callback_rejects_bad_issuer():
    _install_verifier(iss="https://evil.example.com")
    c = _client()
    assert _do_callback(c).status_code == 401


def test_callback_rejects_missing_sub():
    _install_verifier(sub="")
    c = _client()
    assert _do_callback(c).status_code == 401


def test_callback_rejects_verifier_exception():
    def _boom(cred, aud):
        raise ValueError("expired token")
    c = _client()
    _start_attempt(c)  # create attempt+cookie first
    google_verifier.set_verifier(_boom)
    # Build a fresh attempt because above call isn't going to the callback.
    nonce_box = _install_verifier()  # install default then overwrite below
    google_verifier.set_verifier(_boom)
    body, binding = _start_attempt(c)
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code == 401
    assert "ValueError" not in r.text


def test_callback_rejects_oversized_credential():
    _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    r = _signed_post(
        c, "/v1/auth/google/callback",
        json={"credential": "x" * 9000, "attempt_id": body["attempt_id"]},
        headers={"X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code in (401, 422)


# ---- origin / CSRF ---------------------------------------------------------

def test_callback_rejects_forged_origin():
    _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    r = c.post(
        "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"Origin": "http://evil.example", "Content-Type": "application/json",
                 "X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code == 403


def test_callback_no_origin_rejected():
    _install_verifier()
    c = _client()
    body, binding = _start_attempt(c)
    r = c.post(
        "/v1/auth/google/callback",
        json={"credential": "fake-token-value", "attempt_id": body["attempt_id"]},
        headers={"Origin": "", "Content-Type": "application/json",
                 "X-CSRF-Token": body["csrf_token"]},
        cookies={"im_attempt": binding},
    )
    assert r.status_code == 403


# ---- new identity → pending → complete -------------------------------------

def test_new_identity_requires_pending_onboarding():
    nonce_box = _install_verifier(sub="g-new-1", email="new@example.com", name="New User")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "pending"
    assert body["pending_id"] and body["csrf_token"]
    assert "im_sess" not in r.cookies
    # Pending binding cookie must be set.
    assert "im_pending" in r.cookies


def _do_pending_complete(c, c_resp, pending, extra_body=None, headers=None, cookies=None):
    body = {"pending_id": pending["pending_id"], "nickname": "새내기",
            "birthdate": "1995-04-10", "team_code": "KIA"}
    if extra_body:
        body.update(extra_body)
    h = {"X-CSRF-Token": pending["csrf_token"]}
    if headers:
        h.update(headers)
    cks = {"im_pending": c_resp.cookies.get("im_pending")}
    if cookies:
        cks.update(cookies)
    return _signed_post(c, "/v1/auth/pending/complete", json=body, headers=h, cookies=cks)


def test_pending_complete_creates_user_and_session():
    nonce_box = _install_verifier(sub="g-new-2", email="new2@example.com", name="New Two")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending)
    assert r2.status_code == 200, r2.text
    body = r2.json()
    assert body["status"] == "ok"
    assert "im_sess" in r2.cookies
    assert "im_csrf" in r2.cookies


def test_pending_rejects_missing_csrf():
    nonce_box = _install_verifier(sub="g-new-3")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _signed_post(c, "/v1/auth/pending/complete",
                      json={"pending_id": pending["pending_id"],
                            "nickname": "nocsrf", "birthdate": "1990-01-01",
                            "team_code": "KIA"},
                      cookies={"im_pending": r.cookies.get("im_pending")})
    assert r2.status_code == 403


def test_pending_rejects_wrong_csrf():
    nonce_box = _install_verifier(sub="g-new-4")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending,
                              headers={"X-CSRF-Token": "attacker-guess"})
    assert r2.status_code == 400


def test_pending_rejects_other_browser_binding():
    nonce_box = _install_verifier(sub="g-new-bind")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    c.cookies.clear()
    r2 = _signed_post(c, "/v1/auth/pending/complete",
                      json={"pending_id": pending["pending_id"],
                            "nickname": "wrongbind", "birthdate": "1995-04-10",
                            "team_code": "KIA"},
                      headers={"X-CSRF-Token": pending["csrf_token"]},
                      cookies={"im_pending": "attacker-guess"})
    assert r2.status_code == 400


def test_pending_rejects_underage():
    nonce_box = _install_verifier(sub="g-kid")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending,
                              extra_body={"birthdate": "2015-01-01"})
    assert r2.status_code == 422


def test_pending_single_use_replay_rejected():
    nonce_box = _install_verifier(sub="g-replay")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    first = _do_pending_complete(c, r, pending, extra_body={"nickname": "오리진"})
    assert first.status_code == 200
    second = _do_pending_complete(c, r, pending, extra_body={"nickname": "오리진2"})
    assert second.status_code == 400


def test_pending_retries_after_duplicate_nickname():
    """Field-validation errors (duplicate nickname) must NOT consume the
    pending row — the user can retry with a different nickname."""
    nonce_box = _install_verifier(sub="g-retry")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    bad = _do_pending_complete(c, r, pending, extra_body={"nickname": "문득야구"})
    assert bad.status_code == 409
    ok = _do_pending_complete(c, r, pending, extra_body={"nickname": "새별명"})
    assert ok.status_code == 200, ok.text


def test_pending_rejects_invalid_team():
    nonce_box = _install_verifier(sub="g-badteam")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending, extra_body={"team_code": "ZZZ"})
    assert r2.status_code == 422


# ---- returning identity → direct login -------------------------------------

def test_returning_identity_logs_in_same_user():
    nonce_box = _install_verifier(sub="g-return")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    done = _do_pending_complete(c, r, pending, extra_body={"nickname": "재방문"}).json()
    uid1 = done["user"]["id"]

    c2 = TestClient(main_mod.app)
    c2.headers.update({"Origin": ORIGIN})
    r2 = _do_callback(c2, nonce_box=nonce_box)
    body = r2.json()
    assert body["status"] == "ok"
    assert body["user"]["id"] == uid1
    assert body["user"]["nickname"] == "재방문"
    assert "im_sess" in r2.cookies


def test_identity_is_not_auto_merged_with_demo_user():
    nonce_box = _install_verifier(sub="g-nomerge", email="demo@local")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    assert r.json()["status"] == "pending"


# ---- session cookie / CSRF on authenticated mutations ---------------------

def test_cookie_session_is_httponly_and_lax():
    nonce_box = _install_verifier(sub="g-cook")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending, extra_body={"nickname": "쿠키"})
    set_cookies = [v for k, v in r2.headers.multi_items() if k.lower() == "set-cookie"]
    joined = "\n".join(set_cookies)
    assert "im_sess=" in joined
    assert "HttpOnly" in joined
    assert "samesite=lax" in joined.lower()
    im_sess_line = [l for l in joined.splitlines() if l.startswith("im_sess=")][0]
    assert "Secure" not in im_sess_line  # localhost dev


def test_session_cookie_has_dot_separator_and_is_not_raw_secret():
    """Issued cookie is ``id.secret`` and the DB column cannot be used as a
    raw credential — secret_hash is a hash, token is just a lookup id."""
    nonce_box = _install_verifier(sub="g-shape")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    r2 = _do_pending_complete(c, r, pending, extra_body={"nickname": "쉐이프"})
    cookie_val = r2.cookies.get("im_sess")
    assert cookie_val and "." in cookie_val
    sid, _, secret = cookie_val.partition(".")
    assert sid and secret and sid != secret
    with engine().begin() as conn:
        row = conn.execute(select(sessions.c.token, sessions.c.secret_hash,
                                  sessions.c.csrf_hash)
                           .where(sessions.c.token == sid)).first()
    assert row is not None
    db_token, secret_hash, csrf_hash = row
    assert db_token == sid
    # DB stores HASHES, not the usable secret itself.
    assert secret_hash and secret_hash != secret
    assert csrf_hash  # separate column populated


def test_authenticated_cookie_mutation_requires_csrf():
    nonce_box = _install_verifier(sub="g-mut")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    done = _do_pending_complete(c, r, pending, extra_body={"nickname": "변경자"})
    sid = done.cookies.get("im_sess")
    csrf = done.cookies.get("im_csrf")

    r = c.patch("/v1/me", json={"privacy": "private"},
                cookies={"im_sess": sid, "im_csrf": csrf},
                headers={"Origin": ORIGIN})
    assert r.status_code == 401

    r = c.patch("/v1/me", json={"privacy": "private"},
                cookies={"im_sess": sid, "im_csrf": csrf},
                headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})
    assert r.status_code == 200


def test_cookie_auth_does_not_fall_back_to_stale_bearer(monkeypatch):
    """A present-but-invalid cookie must 401, not silently accept a stale
    bearer in Authorization."""
    from app.auth import issue_token
    _install_verifier(sub="g-ignored")
    c = _client()
    # Mint a legacy bearer while demo mode is on.
    monkeypatch.setenv("DEMO_MODE", "true")
    bearer = issue_token(1)  # 문득야구 uid=1
    r = c.get("/v1/me",
              cookies={"im_sess": "garbage.cookie"},
              headers={"Origin": ORIGIN, "Authorization": f"Bearer {bearer}"})
    assert r.status_code == 401


def test_legacy_bearer_rejected_when_demo_off(monkeypatch):
    """A bearer issued during a demo run cannot authenticate once DEMO_MODE
    is off — no production bypass via stale tokens."""
    from app.auth import issue_token
    monkeypatch.setenv("DEMO_MODE", "true")
    c = _client()
    token = issue_token(1)
    assert c.get("/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    monkeypatch.setenv("DEMO_MODE", "false")
    assert c.get("/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_requires_csrf_when_cookie_present():
    nonce_box = _install_verifier(sub="g-logout")
    c = _client()
    r = _do_callback(c, nonce_box=nonce_box)
    pending = r.json()
    done = _do_pending_complete(c, r, pending, extra_body={"nickname": "로그아웃"})
    sid = done.cookies.get("im_sess")
    csrf = done.cookies.get("im_csrf")
    # No CSRF → 403, session must NOT be revoked.
    r_nocsrf = c.post("/v1/auth/logout", cookies={"im_sess": sid},
                      headers={"Origin": ORIGIN})
    assert r_nocsrf.status_code == 403
    assert c.get("/v1/me", cookies={"im_sess": sid, "im_csrf": csrf},
                 headers={"Origin": ORIGIN}).status_code == 200
    # With CSRF → ok.
    r_ok = c.post("/v1/auth/logout", cookies={"im_sess": sid},
                  headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})
    assert r_ok.status_code == 200
    assert c.get("/v1/me", cookies={"im_sess": sid, "im_csrf": csrf},
                 headers={"Origin": ORIGIN}).status_code == 401


def test_logout_unauth_is_idempotent():
    c = _client()
    r = c.post("/v1/auth/logout", headers={"Origin": ORIGIN})
    assert r.status_code == 200


# ---- DEMO_MODE off -> no bypass -------------------------------------------

def test_demo_endpoints_disabled_when_demo_off(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    c = _client()
    assert c.post("/v1/auth/demo").status_code == 403
    r = c.post("/v1/auth/signup",
               json={"nickname": "nope", "birthdate": "1990-01-01", "team_code": "KIA"})
    assert r.status_code == 403
    assert c.get("/v1/auth/providers").status_code == 200


# ---- verifier unit: default path never accepts unsigned tokens ------------

def test_default_verifier_rejects_unsigned_payload(monkeypatch):
    from app.google_verifier import verify_credential, GoogleVerificationError
    monkeypatch.setenv("GOOGLE_WEB_CLIENT_ID", CLIENT_ID)
    google_verifier.set_verifier(None)
    unsigned = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJoYWNrZXIifQ."
    # Patch out network fetch so CI has no internet dependency; google-auth
    # tries jwt.decode first (signature fail) before any cert fetch.
    try:
        from google.auth.transport import requests as g_requests  # noqa: F401
    except Exception:
        pytest.skip("google-auth not installed")

    def _no_net(*a, **k):
        raise RuntimeError("no network in tests")
    monkeypatch.setattr("google.auth.transport.requests.Request.__call__",
                        _no_net, raising=False)
    with pytest.raises(GoogleVerificationError):
        verify_credential(unsigned)
