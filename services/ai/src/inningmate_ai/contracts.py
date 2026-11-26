"""AI 서비스 HTTP 경계의 버전드 데이터 계약.

메인 앱은 이 모듈을 import 하지 않는다. 동일한 스키마를
`app/integrations/ai_client.py` 에 별도로 복제/유지한다.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


CONTRACT_VERSION: Literal["v1"] = "v1"


class SimilarPlayersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: str = Field(min_length=1, max_length=64)
    season: int = Field(ge=1982, le=2100)
    k: int = Field(default=10, ge=1, le=50)
    alpha: float = Field(default=0.5, ge=0.0, le=1.0)


class SimilarPlayer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: str
    score: float
    reasons: list[str] = Field(default_factory=list)


class SimilarPlayersResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: Literal["v1"] = CONTRACT_VERSION
    query_player_id: str
    season: int
    k: int
    alpha: float
    results: list[SimilarPlayer]
    model_provider: str
    model_name: str | None = None


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: Literal["inningmate-ai"] = "inningmate-ai"
    version: str
    configured: bool
    model_provider: str
    contract_version: Literal["v1"] = CONTRACT_VERSION


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str
    detail: str | None = None
