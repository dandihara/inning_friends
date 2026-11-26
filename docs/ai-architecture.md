# AI 파트 분리 아키텍처

마지막 갱신: 2026-11-25 · 대상 저장소: 가칭 이닝메이트 / INNINGMATE

## 1. 결정 요약

- 사용자 요청 "AI 모델 파트는 따로 분리해줘 **프로젝트 내에서**" 에 따라,
  AI 관련 코드는 **같은 저장소의 독립 서비스/패키지**(`services/ai/`)로 분리한다.
- 별도 저장소 분할은 하지 않는다. 메인 앱(`app/`)과 웹(`web/`)은 그대로 유지한다.
- 메인 앱은 AI 서비스의 내부 모듈/모델/의존성(`torch`, `sentence_transformers` 등)을
  **직접 import 하지 않는다**. 통신은 HTTP 경계(`app/integrations/ai_client.py`)로만 수행한다.

## 2. 폴더 경계

```
├── app/                          # FastAPI 백엔드 (기존, 그대로 유지)
│   └── integrations/
│       └── ai_client.py          # HTTP 전용 경계. AI 내부 import 금지.
├── web/                          # 프런트엔드 (기존, 그대로 유지)
├── services/
│   └── ai/                       # ★ 독립 AI 서비스 패키지
│       ├── pyproject.toml        # inningmate-ai, model extras
│       ├── requirements.txt      # lean: fastapi/uvicorn/pydantic
│       ├── requirements-dev.txt
│       ├── Dockerfile            # --profile ai 전용 이미지
│       ├── .env.example          # provider/cache/token budget
│       ├── README.md
│       └── src/inningmate_ai/
│           ├── api.py            # /health, /v1/similar-players
│           ├── config.py
│           ├── contracts.py      # v1 데이터 계약
│           ├── models/           # Model 인터페이스 + UnconfiguredModel + registry
│           ├── embeddings/       # 임베딩 프로바이더 경계(미설정)
│           └── pipeline/         # 오프라인 수집/스냅샷 경계(미연결)
└── tests/
    └── test_ai_client.py         # 메인 앱 경계 테스트(MockTransport)
```

## 3. HTTP 계약 (v1)

- `GET /health` → `{service, version, configured, model_provider, contract_version}`
- `GET /v1/similar-players?player_id=&season=&k=&alpha=`
  - 미설정: HTTP **503** `{"error":"model_not_configured","detail":...}`
  - 설정됨: HTTP 200 `SimilarPlayersResponse`
  - 유효성 실패: HTTP 422 (FastAPI 표준)

데이터 스키마는 `services/ai/src/inningmate_ai/contracts.py` 가 **원본**이며,
메인 앱의 `app/integrations/ai_client.py` 는 동일 필드를 **재선언**한다.
양쪽 모두 `contract_version: "v1"` 을 유지한다. 깨는 변경 시 `v2` 로 올리고 두 쪽을 동기화한다.

## 4. 운영 라이프사이클 분리

- **포트**: AI 서비스는 `127.0.0.1:8780`. 메인 앱은 `127.0.0.1:8766` (기존). 서로 다른 프로세스/venv.
- **의존성**: 메인 앱은 `httpx` 만 추가로 사용. `torch` 류는 AI 서비스 **extras(model)** 로만 설치.
- **이미지**: `docker compose --profile ai up` 로만 AI 컨테이너가 기동된다.
  기본 `docker compose up` 은 AI 없이 동작한다. AI 이미지는 모델 가중치/캐시를 포함하지 않으며 volume 으로 주입.
- **테스트**: AI 서비스 테스트는 `services/ai/tests/` 에서 독립 실행. 메인 앱 테스트는 `tests/` 에서
  `httpx.MockTransport` 로 경계만 검증(실모델/실네트워크 없음).

## 5. 미래 수집기 / 스냅샷 핸드오프 (미구현)

원본 F3(여론·AI) 섹션의 "별도 DB·큐·컨테이너·비용 상한·재시작 체크포인트·버전별 스냅샷 이관"
요구는 **본 서비스와 별도의 수집기 프로세스**로 분리한다. 본 분리 작업 범위에서는 설계 자리만 둔다.

- 수집기 → 아티팩트(`services/ai/artifacts/`) 스냅샷 핸드오프: `pipeline.SnapshotManifest` 스키마 자리.
- 수집기는 본 AI 서비스 런타임 안에서 실행되지 않는다. 별도 컨테이너/큐 배치가 결정되면 추가.

## 6. 구현 vs 미설정

- 구현됨
  - FastAPI 서비스, `/health`, `/v1/similar-players` (503 포함) 경로.
  - `Model` 인터페이스 + `UnconfiguredModel` 어댑터 + registry.
  - 메인 앱 측 `AIUnavailable` 통일 에러, timeout/오류 핸들링, MockTransport 테스트.
  - Docker 이미지 정의, compose profile `ai`.
- 미설정 (의도적으로 가짜 구현 금지)
  - 실제 모델 provider/임베딩/데이터. 샘플 유사도 수치를 반환하지 않는다.
  - 수집기, 큐, 비용 상한 실측, 토큰 예산 집계.
  - UI 측 "유사선수" 실데이터 연결. 샘플 선수 화면은 **기존 샘플 상태 그대로** 둔다.

## 7. 다음 Claude 세션이 AI만 담당해도 되는 조건

- `services/ai/` 와 `app/integrations/ai_client.py`, `tests/test_ai_client.py`, 본 문서,
  `docs/ai-separation-report.md` 만 보면 전체 경계가 설명된다.
- `services/ai/` 내부에서 의존성 추가/모델 어댑터 구현/테스트까지 자체 완결 가능.
- 메인 앱 코드/디자인/스크립트 수정 없이도 provider 추가가 가능한 구조다.
