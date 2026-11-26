"""미설정 어댑터. 가짜 유사도를 계산하지 않고 즉시 ModelNotConfigured 를 던진다."""

from __future__ import annotations

from .base import ModelNotConfigured, SimilarityResult


class UnconfiguredModel:
    provider: str = "unconfigured"
    name: str | None = None

    def similar_players(
        self,
        *,
        player_id: str,
        season: int,
        k: int,
        alpha: float,
    ) -> list[SimilarityResult]:
        raise ModelNotConfigured(
            "AI 모델 provider 가 설정되지 않았습니다. INNINGMATE_AI_MODEL_PROVIDER 를 설정하고 "
            "해당 provider 어댑터를 구현하세요."
        )
