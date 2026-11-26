"""`app.integrations.ai_client` HTTP 경계 테스트.

실모델/실서버 없이 `httpx.MockTransport` 로만 검증한다.
메인 앱의 다른 테스트가 의존하는 데이터베이스/인증을 건드리지 않는다.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.integrations import ai_client
from app.integrations.ai_client import AIUnavailable


def _ok_similar(_request: httpx.Request) -> httpx.Response:
    body = {
        "contract_version": "v1",
        "query_player_id": "p1",
        "season": 2026,
        "k": 3,
        "alpha": 0.5,
        "results": [
            {"player_id": "p2", "score": 0.91, "reasons": ["타격 유형 유사"]},
            {"player_id": "p3", "score": 0.80, "reasons": []},
        ],
        "model_provider": "fake-test-provider",
        "model_name": None,
    }
    return httpx.Response(200, json=body)


def _unconfigured(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(503, json={"error": "model_not_configured", "detail": "provider unset"})


def _timeout(_request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("simulated timeout", request=_request)


def test_similar_players_success_parses_response() -> None:
    transport = httpx.MockTransport(_ok_similar)
    result = ai_client.similar_players(
        player_id="p1", season=2026, k=3, alpha=0.5, transport=transport
    )
    assert result.query_player_id == "p1"
    assert result.model_provider == "fake-test-provider"
    assert len(result.results) == 2
    assert result.results[0].player_id == "p2"
    assert result.results[0].score == pytest.approx(0.91)


def test_similar_players_503_raises_unavailable() -> None:
    transport = httpx.MockTransport(_unconfigured)
    with pytest.raises(AIUnavailable) as excinfo:
        ai_client.similar_players(player_id="p1", season=2026, transport=transport)
    assert excinfo.value.reason == "model_not_configured"
    assert excinfo.value.status == 503


def test_similar_players_timeout_raises_unavailable() -> None:
    transport = httpx.MockTransport(_timeout)
    with pytest.raises(AIUnavailable) as excinfo:
        ai_client.similar_players(player_id="p1", season=2026, transport=transport)
    assert excinfo.value.reason == "timeout"


def test_health_success() -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "service": "inningmate-ai",
            "version": "0.1.0",
            "configured": False,
            "model_provider": "unconfigured",
            "contract_version": "v1",
        })

    transport = httpx.MockTransport(handler)
    info = ai_client.health(transport=transport)
    assert info["service"] == "inningmate-ai"
    assert info["configured"] is False


def test_app_does_not_import_ai_service_internals() -> None:
    """메인 앱 코드가 inningmate_ai/torch/sentence_transformers 를 import 하지 않는지 보증."""
    import importlib
    import sys

    # 사전 캐시 제거 영향 방지
    for mod in ["inningmate_ai", "torch", "sentence_transformers"]:
        assert mod not in sys.modules, f"{mod} 가 테스트 시작 시 이미 로드되어 있다"

    importlib.import_module("app.main")

    for mod in ["inningmate_ai", "torch", "sentence_transformers"]:
        assert mod not in sys.modules, f"app.main import 가 {mod} 를 끌어들였다"
