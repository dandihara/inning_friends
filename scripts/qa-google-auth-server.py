"""Isolated backend fixture for scripts/qa-google-auth.mjs.

Runs the real app on an ephemeral port (``QA_PORT``) against an isolated sqlite
database (``INNINGMATE_DB`` set by the Node runner), with two differences from
production:

1. ``app.google_verifier`` has its verifier replaced by a process-local function
   that accepts ONLY credentials this process minted, and returns the claims
   they encode. The replacement is installed in-process and is not reachable
   over HTTP.
2. A fixture-only endpoint ``POST /__qa__/mint-credential`` returns a signed
   token (process-random HMAC) encoding the requested claims. This is the only
   way the browser driver can produce a "Google" token inside the fixture.

There is NO production bypass: the mint endpoint and verifier replacement live
in this fixture module, never in app.main. Running the app via ``uvicorn app.main:app``
in any other context exposes neither.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hmac
import hashlib
import json
import os
import secrets
import time
import base64

from fastapi import HTTPException

from app import google_verifier
from app.main import app


_FIXTURE_KEY = secrets.token_bytes(32)
_CLIENT_ID = os.environ["GOOGLE_WEB_CLIENT_ID"]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sign(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64(hmac.new(_FIXTURE_KEY, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def _verify(credential: str, expected_aud: str) -> dict:
    try:
        body, sig = credential.split(".", 1)
    except ValueError:
        raise ValueError("malformed fixture credential")
    want = _b64(hmac.new(_FIXTURE_KEY, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, want):
        raise ValueError("bad fixture signature")
    pad = "=" * (-len(body) % 4)
    claims = json.loads(base64.urlsafe_b64decode(body + pad))
    if claims.get("aud") != expected_aud:
        raise ValueError("aud mismatch")
    if claims.get("exp", 0) < int(time.time()):
        raise ValueError("expired")
    return claims


google_verifier.set_verifier(_verify)


@app.post("/__qa__/mint-credential")
def _mint(body: dict):
    if os.environ.get("QA_PORT") is None:
        raise HTTPException(404, "fixture only")
    sub = str(body.get("sub") or "")
    if not sub:
        raise HTTPException(400, "sub required")
    nonce = body.get("nonce")
    payload = {
        "iss": "https://accounts.google.com",
        "aud": _CLIENT_ID,
        "sub": sub,
        "email": body.get("email"),
        "email_verified": True,
        "name": body.get("name"),
        "exp": int(time.time()) + 300,
    }
    if nonce is not None:
        payload["nonce"] = nonce
    return {"credential": _sign(payload)}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ["QA_PORT"])
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
