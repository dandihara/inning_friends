# 구현 현황 — 가칭 이닝메이트 / INNINGMATE

최신 진행 요약: 2026-11-26 [current-progress.md](current-progress.md)를 우선한다. 아래에는 최초 프로토타입 마일스톤의 상세·당시 검증 이력이 포함되어 있다.

본 문서는 **첫 번째 구현 마일스톤**의 완료 범위와 남은 작업을 Codex가 추적할 수 있도록 요약한다.
원본 제안서(6주 플랜)의 모든 요구가 끝났다는 주장이 아니다. 수정 내역은 `docs/claude-revision-report.md` 참고.

## 1. 이번 마일스톤 완료

### 1.1 문서
- `docs/joint-decisions.md` — Claude 1차 사실 오류 정정.
- `docs/research-and-decisions.md`, `docs/claude-review.md`, `docs/codex-review-notes.md` 유지.
- `docs/claude-revision-report.md` — 이번 수정 패스의 번호별 대응.
- `design/README.md` — Figma 가져오기, 래스터 vs 편집 가능 요소.

### 1.2 백엔드 (FastAPI + SQLite + SQLAlchemy Core)
- `app/main.py`, `app/db.py`, `app/auth.py`, `app/schemas.py`, `app/seed.py`, `app/utils.py`.
- 영속 SQLite (`data/inningmate.sqlite3` 기본, `INNINGMATE_DB`로 분리 가능). 엔진은 lazy·env 변경 반영.
- 시드 센티넬 `meta_kv.inningmate_seed_version`: 최초 1회만 attendance 삽입, 사용자 삭제 보존.
- 엔드포인트:
  - `POST /v1/auth/demo` — DEMO_MODE 전용. X-User-ID 가장 거부.
  - `POST /v1/auth/signup` — DEMO_MODE 전용. 닉네임 중복 409, 생년월일 범위 422, 만 14세 서버 계산 422.
  - `GET /v1/me`, `PATCH /v1/me` — 본인 프로필 조회/팀·공개범위 수정.
  - `GET /v1/teams`, `GET /v1/stadiums`.
  - `GET /v1/games?date=&month=&source=sample|official|all&game_type=regular|postseason` — 기본 `source=sample` 로 기존 데모 화면 유지. 응답에 `source_type/is_sample/external_game_id/source_fetched_at/source_original_date` 포함. 포맷 오류 422. `game_type` 은 공식 세분화용 옵션.
  - KBO 공식 적재: 9월 파일럿(108) 이후 **2026 시즌 전체 807건**(정규 793 + 포스트시즌 14, final 734 + canceled 73) 적재 완료. 신규 구장 `PHG / 포항야구장 / 포항` 추가. DB 총합 825 = 샘플 18 + 공식 807. 기존 attendance 12건 변경 없음. 세부: `docs/kbo-annual-import-report.md`.
  - `GET /v1/attendances`, `POST /v1/attendances` (201/409/422/404), `PATCH` (403/404/422), `DELETE` (403/404/204).
  - `GET /v1/calendar?month=yyyy-mm` — 월 1-12 엄격 검증 422.
  - `GET /v1/stats/me` — attendance 한 행 기준 집계, verified_wins/losses 포함.
  - `GET /v1/rankings` — 토큰 필수, scope(all/friends/team)·metric(winrate/count/stadiums)·verified_only가 실제로 결과를 바꿈. `sample: true` 명시. 다른 실유저 비공개 통계 비노출.
  - `POST /v1/demo/reset` — DEMO_MODE+데모 사용자 전용. 이것만 삭제된 시드를 복원.
- 요청 스키마 `extra="forbid"`: `verification` 등 undeclared 필드는 422.

### 1.3 시드 데이터
- KBO 10개 팀 약칭·9개 실제 구장 (LG/두산 공유 잠실, 대전=**대전 한화생명 볼파크** 2025 신축).
- 공유 프로필 `문득야구`(KIA 팬) 직관 12경기 → **8승 3패 1무 (72.7%, 8/11)**. 6월 2건, 7월 3건, 8월 3건, 9월 4건.
- 2026-09-01 화요일 캘린더 요일 일치.
- 미직관 샘플: 취소 1건(9/2), 연기 1건(9/9), 더블헤더 쌍 1쌍(7/11 1·2차전), 미정 경기 2건(9/20 KIA-KT, 9/22 KT-KIA — 신규 기록 폼의 "미등록 경기 선택" 시나리오용).
- 구장 정복: GWJ·ICM·DGS·GGC **4곳**.

### 1.4 프론트엔드 (HTML/CSS/ES 모듈, 빌드 도구 없음)
- `web/index.html`, `web/design.html`, `web/board.html`.
- `web/assets/styles.css`, `icons.js`, `data.js`, `screens.js`, `app.js`.
- 12 화면 각 390×844 CSS px의 `.screen[data-screen=id]`. 샘플/미리보기 뱃지를 전 화면에 표시.
- 상호작용: 캘린더 prev/next/date, 랭킹 scope/metric/verified_only, 공식 클립 검색, 친구 검색, 마이 팀/공개범위(`PATCH /v1/me`), 온보딩 가입(`POST /v1/auth/signup` 후 토큰 저장), 채팅 전송·Enter·복제 없는 복원, 기록 생성/수정/삭제.
- 홈/마이/캘린더는 실제 API (`/v1/stats/me`, `/v1/attendances`, `/v1/me`)로 hydration. POST/PATCH/DELETE 후 캐시 무효화로 즉시 반영.
- `?capture=1` 모드만 샘플 결정적 렌더 (스냅샷 전용).
- 모든 사용자 텍스트는 `escapeHTML()` 또는 `textContent`로 삽입. 채팅 bubble은 `textContent`.
- SVG 아이콘 width/height=20·stroke=currentColor·fill=none 명시, Primary CTA는 forest/ivory 48px 한 줄.
- 기록 저장은 sticky footer로 항상 보임. 뒤로/send 아이콘도 최소 가시 치수 보장.

### 1.5 테스트
- `pytest tests` 74 건 전부 통과 (호스트 Python 3.11.9) = 기본 60 + KBO 연간 적재 14. **격리된 임시 DB/스냅샷**으로 실행하여 실제 data/inningmate.sqlite3 는 건드리지 않는다. 연간 적재 14 건은 `data-import/kbo/raw/schedule-2026-{regular,postseason}-annual.json` 과 정규화 산출물이 로컬에 있을 때만 실행되고, 신규 clone 에서는 `pytest.skipif` 로 자동 스킵된다 (단위 테스트는 모두 통과).
- AI 서비스 자체 테스트는 독립 디렉토리에서 실행: `cd services/ai && python -m pytest` → 3 passed (health, 유효성, 503 model_not_configured).
- 2 유저 교차 소유권 PATCH/DELETE 403, 재시작 후 삭제 영속, verification 자가부여 422, DEMO_MODE=false 가입/데모 403, 캘린더 1-12 월 강제, 랭킹 metric/scope/verified_only 재집계 등 커버.
- 브라우저 QA:
  - `scripts/qa-browser.mjs` — API + Playwright 18/18 통과. 리포트 `tmp/qa-report.json`.
  - `scripts/qa-ui-flows.mjs` — 순수 DOM 플로우 22/22 통과. 리포트 `tmp/qa-ui-flows.json`.
    가입→닉네임 영속, 0경기 빈 상태, MY NC/private 영속, DH2 선택 유지+API에서 DH2 저장 확인,
    저장 후 캘린더 7월·11일 포커스, UI 수정/삭제, 삭제 후 홈 0경기 복귀, 페이지 에러 없음.

### 1.6 디자인 익스포트
- `scripts/export-design.mjs` — Playwright, 번들 chromium 없으면 로컬 Chrome(`INNINGMATE_CHROME`) 폴백. `INNINGMATE_BASE`로 서버 URL 설정.
- 산출: `design/screens/01-home.png … 12-onboarding.png` (각 780×1688).
- 보드: `design/inningmate-all-screens.png` (3360×5732, 4×3 레이아웃).
- 토큰: `design/design-tokens.json`.
- Zip: `design/inningmate-figma-pack.zip` — screens 12 + 보드 1 + 브랜드 + 토큰 + README + 원본 생성 프롬프트 (17 entries). screens 폴더 안에 보드 중복 없음.

### 1.7 Docker
- `Dockerfile`, `docker-compose.yml` 는 `127.0.0.1` 바인딩. 이번 마일스톤에서 빌드/기동 미수행.
- `docker compose --profile ai up` 로만 AI 서비스(`services/ai/Dockerfile`, 포트 8780) 가 추가 기동된다. 기본 `docker compose up` 은 AI 없이 동작한다. 모델 가중치/캐시는 이미지 미포함, 볼륨 주입.

### 1.8 AI 파트 분리 (`services/ai/`)
- 같은 저장소 내 독립 패키지/서비스로 분리. 메인 앱은 `services/ai/` 내부를 import 하지 않는다.
- `services/ai/src/inningmate_ai/`: `api.py`(FastAPI), `config.py`, `contracts.py`(v1), `models/`(인터페이스 + `UnconfiguredModel` + registry), `embeddings/`, `pipeline/`.
- `GET /health` 는 `configured=false`/`model_provider=unconfigured` 를 정직하게 노출. `GET /v1/similar-players` 는 현재 503 `model_not_configured`.
- 메인 앱 경계: `app/integrations/ai_client.py` (`AI_SERVICE_URL` 기본 `http://127.0.0.1:8780`, 타임아웃 2.5s, `AIUnavailable` 통일). UI는 샘플 선수 화면을 **실 AI 결과로 꾸미지 않는다**.
- 상세: `docs/ai-architecture.md`, `docs/ai-separation-report.md`, `services/ai/README.md`.

## 2. 명시적 미구현

- KBO 정기 갱신·선수 전원·다년 백필은 미구현. 2026 일정·결과 807행과 2명 선수 기록 가용성 표본은 로컬 확보.
- YouTube Shorts 분류·수집·임베드.
- 친구/크루 실시간 WebSocket, 사진 업로드/EXIF/pHash, WPA, 유사선수, 여론 AI.
- 본인/연령 인증, 결제, 신고/운영 도구, 다팀 마스코트 세트, 접근성 감사, 다국어, 다크모드, CI/배포.

## 3. 다음 마일스톤 (Codex 검토 요망)

1. 데이터 소싱 결정: 허가된 공식 데이터 공급 확보.
2. 백엔드: 이메일 인증, 친구 관계, 크루 멤버십·초대·탈퇴.
3. 미디어 파이프라인: 사진 업로드/재인코딩/보관 정책.
4. 공식 클립: 공식 채널 수동 큐레이션 DB + 외부 임베드.
5. 접근성/다국어 1차 감사.

## 4. 실행 검증 환경

- OS: Windows 11 Pro 10.0.26300
- Python: 3.11.9 (3.14 타깃은 README 명시, 미검증)
- Node: 20.19.5
- Chromium: Playwright 번들 chromium-headless-shell 또는 로컬 Chrome 폴백
- Docker CLI 존재, 엔진 OFF

## 5. 재현 명령 (PowerShell 기준, 로컬 전용)

```powershell
# 1) Python venv
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt

# 2) 루트 테스트. 연간 적재 14 건은 raw/normalized 파일이 로컬에 있을 때만 실행,
#    없으면 skip 되고 단위 60 건만 돌아간다.
.venv\Scripts\python -m pytest tests       # 74 passed (로컬) / 60 passed (fresh clone)

# 3) AI 서비스 자체 테스트는 독립 디렉토리/venv
#    (services/ai/.venv 는 .gitignore)
# cd services/ai; python -m pytest          # 3 passed

# 4) Node 자산 & QA
npm ci

# 5) 메인 앱 서버 (기본: 실제 DB data/inningmate.sqlite3, 포트 8765)
#    QA/격리 세션에서만 INNINGMATE_DB=tmp\repaired.sqlite3 로 분리한다.
$env:DEMO_MODE = "true"
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8765

# 6) 다른 터미널에서 (원할 때만)
node scripts/export-design.mjs     # 12 PNG + 보드 + zip (17 entries)
node scripts/qa-browser.mjs        # 18/18, tmp/qa-report.json
node scripts/qa-ui-flows.mjs       # 22/22, tmp/qa-ui-flows.json
```

UI 는 기본적으로 샘플 데이터를 표시한다. 적재된 KBO 공식 807 건을 보려면
`GET /v1/games?source=official` 로 명시 질의한다 (`source=sample` 가 기본,
`source=all` 는 샘플+공식 혼합).
