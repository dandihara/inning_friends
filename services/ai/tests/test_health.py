from __future__ import annotations

from fastapi.testclient import TestClient

from inningmate_ai.api import create_app
from inningmate_ai.config import Settings


def _client(provider: str = "unconfigured") -> TestClient:
    settings = Settings(
        host="127.0.0.1",
        port=8780,
        model_provider=provider,
        model_name=None,
        model_cache_dir="./modelcache",
        artifact_dir="./artifacts",
        token_budget_per_request=1024,
    )
    return TestClient(create_app(settings))


def test_health_reports_unconfigured_honestly() -> None:
    resp = _client().get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "inningmate-ai"
    assert body["configured"] is False
    assert body["model_provider"] == "unconfigured"
    assert body["contract_version"] == "v1"
    assert body["version"]
