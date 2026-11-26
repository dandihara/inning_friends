from __future__ import annotations

from fastapi.testclient import TestClient

from inningmate_ai.api import create_app
from inningmate_ai.config import Settings


def _client() -> TestClient:
    return TestClient(create_app(Settings(
        host="127.0.0.1",
        port=8780,
        model_provider="unconfigured",
        model_name=None,
        model_cache_dir="./modelcache",
        artifact_dir="./artifacts",
        token_budget_per_request=1024,
    )))


def test_similar_players_unconfigured_returns_503() -> None:
    c = _client()
    resp = c.get("/v1/similar-players", params={"player_id": "p1", "season": 2026, "k": 5, "alpha": 0.4})
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"] == "model_not_configured"
    assert "detail" in body


def test_similar_players_validates_query() -> None:
    c = _client()
    # season 범위 밖
    resp = c.get("/v1/similar-players", params={"player_id": "p1", "season": 1900})
    assert resp.status_code == 422
    # k 범위 밖
    resp = c.get("/v1/similar-players", params={"player_id": "p1", "season": 2026, "k": 0})
    assert resp.status_code == 422
    # alpha 범위 밖
    resp = c.get("/v1/similar-players", params={"player_id": "p1", "season": 2026, "alpha": 1.5})
    assert resp.status_code == 422
    # player_id 누락
    resp = c.get("/v1/similar-players", params={"season": 2026})
    assert resp.status_code == 422
