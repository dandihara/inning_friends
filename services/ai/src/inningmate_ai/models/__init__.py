"""모델 인터페이스 및 어댑터 레지스트리.

실제 모델 다운로드/호출은 수행하지 않는다. provider 가 "unconfigured" 인 동안에는
`UnconfiguredModel` 만 사용 가능하며, 유사도 요청에 대해 `ModelNotConfigured` 를 던진다.
"""

from .base import Model, ModelNotConfigured, SimilarityResult
from .unconfigured import UnconfiguredModel
from .registry import load_model

__all__ = [
    "Model",
    "ModelNotConfigured",
    "SimilarityResult",
    "UnconfiguredModel",
    "load_model",
]
