"""모델 인터페이스. 구체 구현은 별도 어댑터에서 담당한다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ModelNotConfigured(RuntimeError):
    """모델 provider 가 미설정일 때 발생. API 레이어가 503으로 변환한다."""


@dataclass(frozen=True)
class SimilarityResult:
    player_id: str
    score: float
    reasons: tuple[str, ...] = ()


class Model(Protocol):
    provider: str
    name: str | None

    def similar_players(
        self,
        *,
        player_id: str,
        season: int,
        k: int,
        alpha: float,
    ) -> list[SimilarityResult]:
        """유사 선수 상위 k개 반환. 미설정 어댑터는 ModelNotConfigured 를 던진다."""
        ...
