"""이닝메이트 AI 서비스 FastAPI 엔트리.

- `GET /health` : 서비스/버전/설정 여부.
- `GET /v1/similar-players` : 미설정이면 503 model_not_configured.

메인 앱에서 직접 import 하지 않는다. HTTP 경계를 통해서만 호출된다.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings, load_settings
from .contracts import (
    CONTRACT_VERSION,
    ErrorResponse,
    HealthResponse,
    SimilarPlayer,
    SimilarPlayersRequest,
    SimilarPlayersResponse,
)
from .models import ModelNotConfigured, load_model


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    model = load_model(settings)

    app = FastAPI(
        title="inningmate-ai",
        version=__version__,
        docs_url="/docs",
        redoc_url=None,
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            version=__version__,
            configured=settings.configured,
            model_provider=settings.model_provider,
        )

    @app.get(
        "/v1/similar-players",
        response_model=SimilarPlayersResponse,
        responses={
            422: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    def similar_players(
        player_id: str = Query(..., min_length=1, max_length=64),
        season: int = Query(..., ge=1982, le=2100),
        k: int = Query(10, ge=1, le=50),
        alpha: float = Query(0.5, ge=0.0, le=1.0),
    ) -> SimilarPlayersResponse:
        req = SimilarPlayersRequest(player_id=player_id, season=season, k=k, alpha=alpha)
        try:
            results = model.similar_players(
                player_id=req.player_id, season=req.season, k=req.k, alpha=req.alpha
            )
        except ModelNotConfigured as exc:
            raise HTTPException(
                status_code=503,
                detail={"error": "model_not_configured", "detail": str(exc)},
            ) from exc
        return SimilarPlayersResponse(
            contract_version=CONTRACT_VERSION,
            query_player_id=req.player_id,
            season=req.season,
            k=req.k,
            alpha=req.alpha,
            results=[
                SimilarPlayer(player_id=r.player_id, score=r.score, reasons=list(r.reasons))
                for r in results
            ],
            model_provider=model.provider,
            model_name=model.name,
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request, exc: HTTPException):  # type: ignore[override]
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            return JSONResponse(status_code=exc.status_code, content=exc.detail)
        return JSONResponse(status_code=exc.status_code, content={"error": "http_error", "detail": str(exc.detail)})

    return app


app = create_app()
