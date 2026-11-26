"""Exercise the real Google verifier with locally signed tokens, without network."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import crypt, jwt

from app import google_verifier

CLIENT_ID = "123456789-local-signature-test.apps.googleusercontent.com"
NONCE = "browser-bound-test-nonce"


@pytest.fixture(scope="module")
def signing_material():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return crypt.RSASigner.from_string(private_pem, key_id="local-test-key"), public_pem


@pytest.fixture
def signed_google_token(monkeypatch, signing_material):
    signer, public_pem = signing_material
    monkeypatch.setenv("GOOGLE_WEB_CLIENT_ID", CLIENT_ID)
    google_verifier.set_verifier(None)

    def certificates(url, **kwargs):
        # Google-auth's actual signature/audience/expiry verifier still runs.
        return SimpleNamespace(
            status=200,
            data=json.dumps({"local-test-key": public_pem}).encode(),
            headers={"cache-control": "max-age=3600"},
        )

    monkeypatch.setattr(google_verifier, "_CACHED_REQUEST", certificates)

    def make(**overrides):
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "azp": CLIENT_ID,
            "sub": "local-verified-subject",
            "iat": now - 60,
            "exp": now + 300,
            "nonce": NONCE,
        }
        claims.update(overrides)
        return jwt.encode(signer, claims).decode()

    yield make
    google_verifier.set_verifier(None)


def test_valid_signature_and_claims(signed_google_token):
    identity = google_verifier.verify_credential(
        signed_google_token(), expected_nonce=NONCE,
    )
    assert identity.subject == "local-verified-subject"


@pytest.mark.parametrize("overrides", [
    {"exp": int(time.time()) - 120, "iat": int(time.time()) - 300},
    {"aud": "123-another-app.apps.googleusercontent.com"},
    {"iss": "https://attacker.example"},
    {"azp": "123-another-app.apps.googleusercontent.com"},
    {"nonce": "another-browser-nonce"},
    {"sub": ""},
])
def test_signed_but_unacceptable_claims(signed_google_token, overrides):
    with pytest.raises(google_verifier.GoogleVerificationError):
        google_verifier.verify_credential(
            signed_google_token(**overrides), expected_nonce=NONCE,
        )


def test_modified_signature_rejected(signed_google_token):
    header, payload, signature = signed_google_token().split(".")
    changed = ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(google_verifier.GoogleVerificationError):
        google_verifier.verify_credential(
            f"{header}.{payload}.{changed}", expected_nonce=NONCE,
        )
