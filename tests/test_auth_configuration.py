"""Malformed deployment settings must disable auth instead of allowing fallback."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize("origin", [
    "http://deployment.example",
    "https://user:password@deployment.example",
    "https://deployment.example/callback",
    "https://deployment.example:invalid",
    "https://deployment.example:99999",
    "https://[invalid",
])
def test_invalid_origin_disables_google_without_localhost_fallback(monkeypatch, origin):
    monkeypatch.setenv("APP_ORIGIN", origin)
    monkeypatch.setenv("GOOGLE_WEB_CLIENT_ID", "123-test.apps.googleusercontent.com")
    with TestClient(app) as client:
        response = client.get("/v1/auth/providers")
        assert response.status_code == 200
        assert response.json()["providers"] == []
        assert response.json()["origin"] is None
        attempt = client.post(
            "/v1/auth/google/attempt", json={},
            headers={"Origin": "http://localhost:8765"},
        )
        assert attempt.status_code == 503
