# 이닝메이트 AI 서비스 (`inningmate-ai`)

메인 앱(`app/`)과 완전히 분리된 **독립 패키지/서비스**다.
현재 마일스톤에서는 **경계(boundary)만** 실제로 동작하며, 실제 모델 추론은 "unconfigured" 상태로
정직하게 503을 반환한다. 선수명·임베딩·유사도 수치를 가짜로 지어내지 않는다.

- 위치: `services/ai/` (같은 저장소, 독립 라이프사이클)
- 포트: `127.0.0.1:8780` (로컬 전용)
- 메인 앱은 **HTTP만** 사용. `torch`/`sentence_transformers`/모델 내부를 import 하지 않는다.

## 폴더

```
services/ai/
├── pyproject.toml           # inningmate-ai 패키지 메타, model extras 분리
├── requirements.txt         # lean 런타임(fastapi/uvicorn/pydantic)
├── requirements-dev.txt     # pytest + httpx
├── .env.example             # provider/cache/token budget 예시
├── Dockerfile               # 독립 이미지 (--profile ai 전용)
├── .dockerignore
├── src/inningmate_ai/
│   ├── __init__.py
│   ├── api.py               # FastAPI 앱, /health, /v1/similar-players
│   ├── config.py            # 환경변수 → settings
│   ├── contracts.py         # 버전드 request/result 데이터
│   ├── models/              # 모델 인터페이스 + unconfigured 어댑터
│   ├── embeddings/          # 임베딩 프로바이더 경계(미설정)
│   └── pipeline/            # 오프라인 수집/전처리 경계(미연결)
└── tests/
    ├── test_health.py
    └── test_similar_players.py
```

## 설치 및 실행 (venv 분리)

```bash
# Python 3.11 (현 호스트 검증 기준, 프로덕션 타깃 3.14)
python -m venv services/ai/.venv
services/ai/.venv/Scripts/python -m pip install -r services/ai/requirements.txt
services/ai/.venv/Scripts/python -m pip install -r services/ai/requirements-dev.txt

# 패키지 설치 (editable)
services/ai/.venv/Scripts/python -m pip install -e services/ai

# 서버 기동
services/ai/.venv/Scripts/python -m uvicorn inningmate_ai.api:app --host 127.0.0.1 --port 8780

# 또는 설치 없이 직접
python -m uvicorn --app-dir services/ai/src inningmate_ai.api:app --port 8780
```

## 엔드포인트

- `GET /health` — `{service, version, configured}` 반환. 의존성 미설정 상태도 **정직하게** 노출.
- `GET /v1/similar-players?player_id=&season=&k=&alpha=` — 미설정 상태에서는 HTTP **503**
  `{"error": "model_not_configured", ...}` 를 반환한다. `player_id`/`season` 누락 또는 `k`/`alpha` 범위 외는 422.

## 모델 설정

실제 모델 백엔드가 결정되면:

1. `.env` 에서 `INNINGMATE_AI_MODEL_PROVIDER` 를 `unconfigured` 가 아닌 값으로 설정.
2. `pip install -e 'services/ai[model]'` 로 ML extras 설치 (별도 이미지/venv).
3. `src/inningmate_ai/models/` 아래 해당 provider 어댑터를 구현.

## Docker

`docker compose --profile ai up` 로만 기동된다. 기본 앱은 AI 없이도 동작한다.
모델 가중치/캐시는 이미지에 포함하지 않고 volume 으로 주입한다.
