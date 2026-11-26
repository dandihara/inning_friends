# AI 파트 분리 보고서

마지막 갱신: 2026-11-25 · 작성: Claude Opus 4.7 (1M) · 호스트: Python 3.11.9 (Windows 11)

## 1. 범위와 전제

- 사용자 지시: "AI 모델 파트는 따로 분리를 해줘 프로젝트 내에서."
- 별도 저장소가 아닌 **같은 저장소 내** 독립 서비스/패키지 구조로 분리한다.
- 실제 모델 학습/다운로드/API 호출/유료 크레딧 사용은 수행하지 않는다.
- UI/디자인(PNG/ZIP)/스크립트/디자인 토큰은 수정하지 않는다.
- 기존 검증 상태(루트 37 pytest, 브라우저 QA 18/22, PNG 12개, ZIP 17 엔트리)는 유지해야 한다.

## 2. 생성·수정된 구체 파일

### 2.1 신규 (services/ai/)
- `services/ai/pyproject.toml` — `inningmate-ai` 패키지, `[model]` extras 자리.
- `services/ai/requirements.txt` — lean 런타임(fastapi/uvicorn/pydantic).
- `services/ai/requirements-dev.txt` — pytest + httpx.
- `services/ai/.env.example` — provider/cache/token budget 샘플 (비밀 없음).
- `services/ai/Dockerfile` — 독립 이미지, 모델 가중치/캐시 미포함, 포트 8780.
- `services/ai/.dockerignore`, `services/ai/README.md`.
- `services/ai/src/inningmate_ai/__init__.py`
- `services/ai/src/inningmate_ai/api.py` — FastAPI `/health`, `/v1/similar-players`.
- `services/ai/src/inningmate_ai/config.py` — `Settings.load_settings()`.
- `services/ai/src/inningmate_ai/contracts.py` — v1 요청/응답 모델(`extra=forbid`).
- `services/ai/src/inningmate_ai/models/{__init__,base,unconfigured,registry}.py` — 인터페이스 + 어댑터 + 레지스트리.
- `services/ai/src/inningmate_ai/embeddings/__init__.py` — 임베딩 프로바이더 경계.
- `services/ai/src/inningmate_ai/pipeline/__init__.py` — 수집/스냅샷 경계 자리.
- `services/ai/tests/{conftest,test_health,test_similar_players}.py`

### 2.2 신규 (app/ 경계)
- `app/integrations/__init__.py`
- `app/integrations/ai_client.py` — HTTP 전용 경계. `AIUnavailable`, `AI_SERVICE_URL`, 타임아웃 2.5s, 주입 가능한 transport.

### 2.3 신규 (tests/)
- `tests/test_ai_client.py` — `httpx.MockTransport` 로 success/503/timeout/health, 그리고 **"app.main import 시 inningmate_ai/torch/sentence_transformers 가 로드되지 않음"** 보증 테스트 포함.

### 2.4 신규 (docs/)
- `docs/ai-architecture.md`, `docs/ai-separation-report.md`(본 문서).

### 2.5 수정 (shared root — UI 완료 플래그 확인 후)
- `.gitignore` — `services/ai/.venv/`, `modelcache/`, `artifacts/`, `.env`, `*.pt|bin|onnx|safetensors` 추가.
- `requirements.txt` — `httpx>=0.27` 를 런타임 의존성으로 승격(경계 클라이언트용). `pytest` 는 dev 표기.
- `pyproject.toml` — 메인 앱 의존성에 `httpx>=0.27` 추가, dev extras에서 중복 제거.
- `docker-compose.yml` — `ai` 서비스 추가, `profiles: ["ai"]`, 포트 `127.0.0.1:8780`, 모델 캐시/아티팩트 volume. 메인 `api` 에 `AI_SERVICE_URL`, `AI_SERVICE_TIMEOUT` env 추가.
- `README.md` — AI 서비스 섹션, 실행 커맨드, 테스트 개수 42 반영.
- `docs/implementation-status.md` — §1.7(Docker) 보완, §1.8(AI 분리) 신설, 테스트 개수 42 + AI 독립 3.
- `docs/development-plan.md` — M4 섹션 끝에 `services/ai/` 분리 언급 추가.

## 3. HTTP 계약 요약

- `GET /health` → `HealthResponse{service, version, configured, model_provider, contract_version}`.
- `GET /v1/similar-players?player_id=&season=&k=&alpha=`
  - 미설정 provider: HTTP **503** `{"error":"model_not_configured","detail":...}`.
  - 설정됨: HTTP 200 `SimilarPlayersResponse{query_player_id, season, k, alpha, results[], model_provider, model_name, contract_version}`.
  - 유효성 실패: HTTP 422.

데이터 모델은 `services/ai/src/inningmate_ai/contracts.py` 가 원본이며, 메인 앱은 동일 필드를
`app/integrations/ai_client.py` 에서 독립적으로 파싱한다.

## 4. 경계 보증

- `app/` 아래 어디에서도 `inningmate_ai`/`torch`/`sentence_transformers` 를 import 하지 않는다.
  - 자동 검증: `tests/test_ai_client.py::test_app_does_not_import_ai_service_internals`.
  - 수동 grep: `grep -rE "inningmate_ai|sentence_transformers|^import torch|from torch" app/` → `ai_client.py` 의 **docstring** 안 문자열만 매치 (실제 import 없음).
- 메인 앱 UI(샘플 선수 화면)는 AI 결과를 가짜로 꾸미지 않는다. 기존 샘플 상태를 유지한다.

## 5. 설정/시크릿 분리

- 메인 앱 쪽: `AI_SERVICE_URL`(기본 `http://127.0.0.1:8780`), `AI_SERVICE_TIMEOUT`(기본 2.5s).
- AI 서비스 쪽: `INNINGMATE_AI_HOST/PORT/MODEL_PROVIDER/MODEL_NAME/MODEL_CACHE_DIR/ARTIFACT_DIR/TOKEN_BUDGET_PER_REQUEST`.
- `.env` 및 모델 가중치/캐시는 모두 `.gitignore` 대상. 어떤 실제 비밀도 포함하지 않는다.

## 6. Docker

- Docker 엔진 **OFF** 상태(검증 환경). 이미지 빌드/컨테이너 기동은 수행하지 않았다.
- `docker compose config` : OK (api 단독).
- `docker compose --profile ai config` : OK (api + ai, 포트 `127.0.0.1:8765` / `127.0.0.1:8780`).
- 메인 앱 `Dockerfile` 은 변경하지 않았다. 메인 이미지는 AI 의존성/모델을 포함하지 않는다.

## 7. 테스트 결과 (실행 확인)

### 7.1 메인 앱 (루트)
```
python -m pytest tests
```
결과: **42 passed, 6 warnings** (호스트 Python 3.11.9).
- 기존 37건 전부 유지.
- 추가 5건:
  - `test_similar_players_success_parses_response`
  - `test_similar_players_503_raises_unavailable`
  - `test_similar_players_timeout_raises_unavailable`
  - `test_health_success`
  - `test_app_does_not_import_ai_service_internals`

### 7.2 AI 서비스 (독립)
```
cd services/ai && python -m pytest
```
결과: **3 passed, 1 warning**.
- `test_health_reports_unconfigured_honestly`
- `test_similar_players_unconfigured_returns_503`
- `test_similar_players_validates_query`

### 7.3 브라우저 QA / PNG
- UI/디자인 변경 없음 → 재실행 **불필요**. UI 완료 플래그가 기존 체크(37/18/22/12/17) 통과를 보증.

## 8. 미설정·미수행 (정직한 한계)

- 실제 모델 provider, 임베딩 모델, 유사도 데이터, 수집기, 큐, 비용 상한 실측, 토큰 예산 집계.
- 실제 Docker 이미지 빌드/기동 (엔진 OFF).
- UI 측 유사선수 실데이터 연결.
- Python 3.14 타깃 검증 (호스트 3.11.9 로만 검증, 문서화).

## 9. 다음 Claude 세션이 AI 만 담당해도 되는 조건

- `services/ai/` 내부에서 provider 어댑터 구현 → `models/registry.py` 분기 추가 → `pyproject.toml` extras 확장만으로 완결.
- 메인 앱(`app/`, `web/`, `scripts/`, `design/`) 수정 없이 provider 추가/교체/삭제 가능.
- HTTP 계약을 깨지 않으면 메인 앱 테스트 42건은 그대로 유지된다. 계약 변경 시 `contract_version` 을 올리고 `app/integrations/ai_client.py` 와 동기화한다.

## 10. 명령 재현

```bash
# 메인 앱 테스트
python -m pytest tests                                    # 42 passed

# AI 서비스 테스트
cd services/ai && python -m pytest                        # 3 passed

# AI 서비스 로컬 기동 (설치 없이)
python -m uvicorn --app-dir services/ai/src inningmate_ai.api:app --port 8780

# 503 수동 확인
curl "http://127.0.0.1:8780/v1/similar-players?player_id=p1&season=2026"
# → {"error":"model_not_configured", ...}

# Compose 설정 검증 (엔진 OFF 상태)
docker compose config
docker compose --profile ai config
```
