"""provider 이름 → Model 인스턴스. 미지원 provider는 명시적으로 거부한다."""

from __future__ import annotations

from ..config import Settings
from .base import Model
from .unconfigured import UnconfiguredModel


def load_model(settings: Settings) -> Model:
    provider = settings.model_provider
    if provider == "unconfigured":
        return UnconfiguredModel()
    # 실제 provider 는 extras 설치 후 아래에 추가한다.
    # 예:
    # if provider == "sentence-transformers":
    #     from .sentence_transformers_adapter import SentenceTransformersModel
    #     return SentenceTransformersModel(name=settings.model_name, cache_dir=settings.model_cache_dir)
    raise RuntimeError(
        f"알 수 없는 AI provider: {provider!r}. unconfigured 로 두거나 어댑터를 구현하세요."
    )
