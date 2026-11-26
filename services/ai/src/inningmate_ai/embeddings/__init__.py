"""임베딩 프로바이더 경계.

현재 마일스톤에서는 실제 임베딩 백엔드를 포함하지 않는다.
provider 는 `models.registry` 와 동일한 방식으로 미래에 extras 설치 후 주입된다.
"""

from __future__ import annotations

from typing import Protocol


class EmbeddingProvider(Protocol):
    provider: str
    dim: int

    def encode(self, texts: list[str]) -> list[list[float]]:
        ...


class UnconfiguredEmbeddingProvider:
    provider: str = "unconfigured"
    dim: int = 0

    def encode(self, texts: list[str]) -> list[list[float]]:  # pragma: no cover - 호출 금지
        raise RuntimeError(
            "임베딩 프로바이더가 설정되지 않았습니다. models.registry 와 동일하게 "
            "provider 어댑터를 구현한 뒤 주입하세요."
        )
