"""환경변수 → settings. 비밀 값을 포함하지 않는다."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    model_provider: str
    model_name: str | None
    model_cache_dir: str
    artifact_dir: str
    token_budget_per_request: int

    @property
    def configured(self) -> bool:
        return self.model_provider != "unconfigured"


def load_settings() -> Settings:
    return Settings(
        host=os.getenv("INNINGMATE_AI_HOST", "127.0.0.1"),
        port=int(os.getenv("INNINGMATE_AI_PORT", "8780")),
        model_provider=os.getenv("INNINGMATE_AI_MODEL_PROVIDER", "unconfigured"),
        model_name=os.getenv("INNINGMATE_AI_MODEL_NAME") or None,
        model_cache_dir=os.getenv("INNINGMATE_AI_MODEL_CACHE_DIR", "./modelcache"),
        artifact_dir=os.getenv("INNINGMATE_AI_ARTIFACT_DIR", "./artifacts"),
        token_budget_per_request=int(os.getenv("INNINGMATE_AI_TOKEN_BUDGET_PER_REQUEST", "1024")),
    )
