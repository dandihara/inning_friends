"""이닝메이트 AI 서비스 HTTP 클라이언트.

- `services/ai/` 또는 `inningmate_ai` 를 **import 하지 않는다**.
- 환경변수 `AI_SERVICE_URL` (기본 `http://127.0.0.1:8780`) 로만 통신한다.
- 모델 미설정/타임아웃/네트워크 오류는 `AIUnavailable` 로 통일하여 상위에 노출.
- 테스트 가능하도록 `transport` 를 주입 가능하게 한다 (`httpx.MockTransport`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


DEFAULT_TIMEOUT_SECONDS = 2.5
DEFAULT_URL = "http://127.0.0.1:8780"


class AIUnavailable(RuntimeError):
    """AI 서비스가 미설정/미응답/오류 상태. UI는 '아직 사용 불가' 로 표기해야 한다."""

    def __init__(self, reason: str, *, status: int | None = None, detail: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class SimilarPlayer:
    player_id: str
    score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class SimilarPlayersResult:
    query_player_id: str
    season: int
    k: int
    alpha: float
    results: tuple[SimilarPlayer, ...]
    model_provider: str
    model_name: str | None


def _base_url() -> str:
    return os.getenv("AI_SERVICE_URL", DEFAULT_URL).rstrip("/")


def _timeout() -> float:
    try:
        return float(os.getenv("AI_SERVICE_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _client(transport: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(
        base_url=_base_url(),
        timeout=_timeout(),
        transport=transport,
    )


def health(*, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    try:
        with _client(transport) as c:
            resp = c.get("/health")
    except httpx.TimeoutException as exc:
        raise AIUnavailable("timeout", detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise AIUnavailable("network_error", detail=str(exc)) from exc
    if resp.status_code != 200:
        raise AIUnavailable("bad_status", status=resp.status_code)
    return resp.json()


def similar_players(
    *,
    player_id: str,
    season: int,
    k: int = 10,
    alpha: float = 0.5,
    transport: httpx.BaseTransport | None = None,
) -> SimilarPlayersResult:
    params = {"player_id": player_id, "season": season, "k": k, "alpha": alpha}
    try:
        with _client(transport) as c:
            resp = c.get("/v1/similar-players", params=params)
    except httpx.TimeoutException as exc:
        raise AIUnavailable("timeout", detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise AIUnavailable("network_error", detail=str(exc)) from exc

    if resp.status_code == 503:
        body = _safe_json(resp)
        raise AIUnavailable(
            body.get("error", "model_not_configured") if isinstance(body, dict) else "model_not_configured",
            status=503,
            detail=body.get("detail") if isinstance(body, dict) else None,
        )
    if resp.status_code != 200:
        raise AIUnavailable("bad_status", status=resp.status_code, detail=resp.text[:200])

    body = resp.json()
    return SimilarPlayersResult(
        query_player_id=body["query_player_id"],
        season=body["season"],
        k=body["k"],
        alpha=body["alpha"],
        results=tuple(
            SimilarPlayer(
                player_id=r["player_id"],
                score=float(r["score"]),
                reasons=tuple(r.get("reasons", []) or ()),
            )
            for r in body.get("results", [])
        ),
        model_provider=body["model_provider"],
        model_name=body.get("model_name"),
    )


def _safe_json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return None
