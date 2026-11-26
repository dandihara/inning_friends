# 가칭 이닝메이트 / INNINGMATE

로컬에서 바로 돌아가는 야구 직관 기록 모바일 프로토타입과 작은 백엔드, 디자인 익스포트 번들.
브랜드/네이밍은 상표·도메인 검토 전 **가칭**이다.

- Google 로그인 구현: `docs/google-login-implementation.md` · 보안 리뷰 반영 리포트 `docs/codex-google-review.md`
- 결정 기록: `docs/joint-decisions.md`
- 1차 리서치: `docs/research-and-decisions.md`
- 1차 컨설팅: `docs/claude-review.md`
- 수정 보고서(이번 패스): `docs/claude-revision-report.md`
- 구현 현황: `docs/implementation-status.md`
- 디자인 가이드: `design/README.md`
- **AI 파트 분리 아키텍처**: `docs/ai-architecture.md` · `docs/ai-separation-report.md` · `services/ai/README.md`
- KBO 공식 적재: `data-import/kbo/README.md`, `docs/kbo-import-report.md`(9월 파일럿), `docs/kbo-annual-import-report.md`(2026 시즌 전체), 적재기 `app/importers/kbo_games.py`

## 요구 사항

- Python 3.11 이상 (프로덕션 타깃은 3.14이나 이번 마일스톤은 3.11.9에서 검증)
- Node 20 이상 (디자인 익스포트용)
- Chromium 실행 가능 환경. Playwright 번들 chromium이 없으면 `C:/Program Files/Google/Chrome/Application/chrome.exe` 로 폴백.
- Docker 엔진은 선택 (이번 마일스톤에서는 기동하지 않음)

## 설치 및 실행 (PowerShell 기준)

```powershell
# 1) Python venv + 백엔드 의존성 (재현성 lock 권장)
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt
# 필요 시: .venv\Scripts\python -m pip install -r requirements.txt

# 2) Node (디자인/QA 스크립트용)
npm ci

# 3) 루트 테스트. 격리된 임시 DB/스냅샷으로 돌아 실제 data/inningmate.sqlite3를 건드리지 않는다.
#    연간 적재 14 건은 로컬에 raw/normalized 스냅샷이 있을 때만 실행되고, 신규 clone에서는 자동 skip.
.venv\Scripts\python -m pytest tests       # 캡처 데이터가 없으면 해당 통합 테스트 30개만 skip
# AI 서비스 자체 테스트는 독립 실행:
#   cd services\ai; python -m pytest

# 4) 메인 앱 서버 (기본값: 실제 DB data\inningmate.sqlite3, 포트 8765). 로컬 전용 바인딩.
# Google 로그인: .env.example을 .env로 복사하고 공개 Client ID를 설정.
# 데모 체험이 필요할 때만 $env:DEMO_MODE = "true" 설정.
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8765

# (선택) 격리된 QA 세션은 별도 DB/포트로 분리:
#   $env:INNINGMATE_DB = "tmp\repaired.sqlite3"
#   .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8766
```

Bash/macOS/Linux 에서는 `source .venv/bin/activate` 후 동일한 명령을 Unix 스타일로 (`DEMO_MODE=true ...`, 경로 구분자 `/`) 실행한다.

`DEMO_MODE` 기본값은 **false** (운영 형상). 로컬 체험용으로만 `DEMO_MODE=true` 로
켠다. `.env` 는 서버 기동 시 1회 로드되며 (`python-dotenv`, override=False), 공개
`GOOGLE_WEB_CLIENT_ID` 가 유효하면 로그인 화면에 Google 버튼이 뜬다. 자세한
플로우/보안은 `docs/google-login-implementation.md` 참고.

브라우저 QA:

```powershell
# UI 회귀 (DEMO_MODE=true 로컬 서버가 떠 있어야 함)
node scripts\qa-ui-flows.mjs
# Google 로그인 격리 E2E (ephemeral 포트 + 전용 tmp DB, 실제 Google 네트워크 없음)
node scripts\qa-google-auth.mjs
```

브라우저에서:

- `http://127.0.0.1:8765/` — 단일 화면 모드. `?screen=home|calendar|...|onboarding`.
- `http://127.0.0.1:8765/design.html` — 12 화면 동시 갤러리.
- `http://127.0.0.1:8765/board.html` — 익스포트용 전체 보드.

`?capture=1`을 붙이면 API 호출을 건너뛰고 샘플 데이터로 결정적 렌더(스냅샷 전용). 일반 접근은 실제 API 통계/기록을 읽어 홈/캘린더/마이 수치가 CRUD 변경에 따라 즉시 갱신된다.

UI 와 `GET /v1/games` 는 기본적으로 **샘플 18 경기**(문득야구 데모 데이터)를 노출한다.
적재된 KBO 공식 2026 시즌 **807 경기**(정규 793 + 포스트 14; final 734 + 취소 73) 를
보려면 `source=official` 을 명시해야 한다 (`/v1/games?source=official`,
`&game_type=regular|postseason` 옵션 필터). `source=all` 은 샘플+공식 혼합.

## 디자인 익스포트

서버가 떠 있는 상태에서:

```bash
# 번들된 chromium이 설치되지 않은 환경이면 로컬 Chrome 경로로 자동 폴백.
# 다른 chromium을 쓰려면 INNINGMATE_CHROME=... 로 덮어쓰기.
node scripts/export-design.mjs
```

산출:

- `design/screens/01-home.png … 12-onboarding.png` (각 780×1688, @2x)
- `design/inningmate-all-screens.png` (전체 보드, 3360×5732)
- `design/design-tokens.json`, `design/README.md`
- `design/inningmate-figma-pack.zip` — screens 12 + board + brand-illustration + design-tokens + README (중복 없음)

## 브라우저 QA 리러너

```bash
node scripts/qa-browser.mjs     # API+DOM 혼합 18 체크. 리포트: tmp/qa-report.json
node scripts/qa-ui-flows.mjs    # 순수 DOM 플로우 22 체크. 리포트: tmp/qa-ui-flows.json
```

`qa-browser.mjs`: 가입/중복/미성년/verification 조작 거부/CRUD/수치 반영/다른 사용자 삭제 403/삭제 영속/
랭킹 필터/캘린더 오류/12화면 JS 에러 없음/저장 버튼 가시성/채팅 재로드 비복제/가로 오버플로우 없음.

`qa-ui-flows.mjs`: 신규 가입 랜덤 닉네임 → 홈 새로고침 닉네임 유지, 0경기/승률—/Lv1/데모 티켓 비노출,
MY NC/private 저장 후 새로고침 선택 유지, 더블헤더 DH2 선택 재렌더 유지, UI로 메모 저장 후 캘린더가
2026년 7월·11일로 포커스 이동 + API로 game_id=DH2 확인, UI로 수정·삭제까지 전부 DOM을 통해 수행.

## 데이터 출처와 한계

- 기본 UI/스냅샷에 노출되는 **선수명·친구·크루·메시지·사진 배지는 가상(샘플) 데이터**다.
  로컬 DB 는 샘플 18 경기 + 공식 적재 807 경기 = 825 경기로 운용하며, 공식 경기는
  `/v1/games?source=official` 로 질의해야 노출된다. 샘플은 명확히 뱃지로 표시한다.
- KBO 10개 팀 **텍스트 약칭**만 사용하며, 로고/실제 유니폼/실존 선수 사진은 쓰지 않는다.
- 2026 시즌 공식 경기는 사용자 요청에 따른 **1회성 스냅샷**으로 확보했다 (월별 크롤 아님,
  공식 페이지의 `gameMonth` 빈 파라미터 1회 호출). KBO 이용약관상 상업적 재사용/
  지속적 백필 권한은 확립되지 않았으므로 **원본 raw/normalized 데이터는 본 공개 저장소에
  포함하지 않는다** (`data-import/kbo/raw/`, `data-import/kbo/normalized/` 는 .gitignore).
  수집기/정규화기/적재기/리포트/통계만 공개한다.
- 9개 홈구장 기준(LG/두산 잠실 공유)에 2026년 포스트시즌용 **포항야구장 (PHG / 포항)** 을
  안전하게 추가 (기존 9 구장 변경 없음). 대전은 2025년 신축 **대전 한화생명 볼파크**.
- YouTube Shorts 분류는 180초 기준만으로 확정하지 않으며, 제품 명칭은 "공식 클립"으로 통일.
- 만 14세 미만 가입은 서버 기준 생년월일 경계 검사로 차단. **로컬 가입 흐름은 본인/연령 인증이 아니다.**

## AI 서비스 (독립 분리)

AI 모델/임베딩/파이프라인 코드는 같은 저장소 내에서 **`services/ai/`** 로 분리되어 있다.
메인 앱은 `services/ai/` 내부를 import 하지 않고, `app/integrations/ai_client.py` 를 통해 HTTP로만 호출한다.

```powershell
# 독립 실행 (venv 분리 권장)
python -m venv services\ai\.venv
services\ai\.venv\Scripts\python -m pip install -r services\ai\requirements.txt
services\ai\.venv\Scripts\python -m pip install -r services\ai\requirements-dev.txt
services\ai\.venv\Scripts\python -m pip install -e services\ai

# 서비스 기동 (로컬 전용)
services\ai\.venv\Scripts\python -m uvicorn inningmate_ai.api:app --host 127.0.0.1 --port 8780

# 또는 설치 없이
python -m uvicorn --app-dir services\ai\src inningmate_ai.api:app --port 8780

# Docker 프로파일
docker compose --profile ai up      # 메인 앱 + AI 함께
docker compose up                   # 메인 앱만(AI 없음, 기본)
```

현재 provider 는 `unconfigured` 가 기본값이다 (**모델 미구성 상태로 공개**). `GET /v1/similar-players` 는
정직하게 **503 `model_not_configured`** 를 반환하며, 가짜 유사도 수치를 반환하지 않는다. `GET /health` 는
200 + `configured=false` 를 노출한다. 모델 어댑터 구현/추가 상세는 `docs/ai-architecture.md`.

## 기능 상태 요약

구현된 기능 (이번 마일스톤):
- 12개 모바일 화면, 5탭 네비, 서브탭/캘린더/티켓/랭킹/온보딩/기록 폼 — 전부 실제 API 또는 로컬 상태에 연결.
- 로컬 FastAPI + SQLite + SQLAlchemy Core: 데모 로그인, 가입 검증, 기록 CRUD, 캘린더, 통계, 샘플 랭킹.
- 테스트: 도메인 규칙, 소유권/영속성, KBO 적재, Google 서명·nonce·CSRF·세션·가입 검증. 최신 수량은 Google 검증 보고서 참고.
- Playwright 익스포트: 12 PNG + 보드 + 재현 ZIP + 토큰 JSON. 로컬 Chrome fallback.
- 재사용 가능한 브라우저 QA 스크립트 + JSON 리포트.

미구현 (의도적으로 가짜 구현하지 않음, 라벨 표기):
- YouTube 수집·실시간 WebSocket·사진 업로드/EXIF/pHash·WPA·유사선수·여론 AI. KBO 2026 일정·결과는 로컬에 확보했으며 실제 자료는 공개 저장소에서 제외한다.
- 본인 인증·결제·배포·CI.

## 다음 마일스톤

`docs/implementation-status.md` §3 참고.

## 보안 참고

- 현재 검증 범위는 로컬 프로토타입이다. `DEMO_MODE=false`가 기본값이며, 명시적으로 true인 개발 실행에서만 데모 로그인/가입을 허용한다.
- Google 로그인은 만료·해지 가능한 HttpOnly 세션 쿠키를 사용하고 변경 요청에 CSRF를 검사한다. 기존 Bearer는 데모 모드에서만 인정한다. `X-User-ID` 같은 헤더로 가장할 수 없다.
- 클라이언트는 attendance의 `verification`을 임의로 설정/수정할 수 없다 (Pydantic `extra=forbid` + 요청 모델에서 필드 제거). 서버 발급만 가능.
- `/v1/internal/*` 는 이번 마일스톤에서 노출하지 않는다.
