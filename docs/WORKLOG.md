# WORKLOG — 이닝메이트 (INNINGMATE)

> 공개 저장소용 작업 로그. 사용자 이메일/PID/절대경로 등 환경 상세는 제외하고
> 기능 단위 변경/결정만 담는다. 내부 Codex↔Claude 런타임 상태(logs/prompts)는
> 로컬에만 보관한다.

## 역할 분담

- **Codex**: 제품/리서치 결정, 공식 KBO 데이터 수집·정규화, 독립 리뷰/QA.
- **Claude**: 애플리케이션/서비스 코드, DB 적재, 회귀 수정, 테스트 및 구현 리포트.

양측은 작업 결과를 변경 파일 목록·명령/결과·데이터 카운트 형태로 교환한다.

## 제품 결정 요약

- 가칭 **이닝메이트 / INNINGMATE**.
- 모바일 웹 중심 프로토타입 (780x1688 원본 PNG). 5 탭 + 7 상세 = 12 화면.
- AI 기능은 별도 서비스(`services/ai`) 로 분리, 앱은 HTTP 클라이언트만 보유.
  AI 모델 가중치는 저장소/이미지에 포함하지 않는다.

관련 문서: `docs/research-and-decisions.md`, `docs/development-plan.md`,
`docs/implementation-status.md`, `docs/final-visual-polish.md`,
`docs/ai-architecture.md`, `docs/ai-separation-report.md`.

## 데이터 적재 이력

### 9월 파일럿 (한 달)

- Codex 가 공식 페이지에서 108경기(104 final + 4 cancel) 1회 스냅샷 수집.
- Claude 가 `app/importers/kbo_games.py` 로 멱등 적재. 샘플 18경기/실측 12 attendance 보존.
- 리뷰 후 Codex 가 "dry-run 중에도 DB 가 백업 전 마이그레이션된다" 는 결함 지적.
  Claude 가 dry-run 경로를 분리해 파괴적 변경을 제거. 회귀 테스트
  `tests/test_kbo_dry_run_legacy.py` 추가.

보고서: `docs/kbo-import-report.md`, `docs/kbo-import-fix-report.md`,
`docs/kbo-import-review.md`.

### 연간 전체 (정규 + 포스트시즌)

- 월별 크롤이 아닌 `gameMonth` 빈 파라미터로 공식 페이지에서 **1회성** 연간 응답 2 개를 확보.
  - 정규 연간 raw: 793 rows (720 final + 73 canceled).
  - 포스트시즌 연간 raw: 25 rows (14 final + 11 travel-day non-game).
- 오프라인 정규화기 `scripts/normalize_kbo_snapshot.py --annual` 로
  통과/거부/비게임을 분리. 거부 0, travel-day 는 게임 아님.
- 73 canceled 는 공식 ID 가 없어 로컬 키 + `doubleheader_inferred` / `original_date_inferred` 플래그만 사용.
- 신 구장 **포항야구장 (PHG / 포항)** 을 안전하게 마스터에 추가 (기존 9 구장 변경 없음).
- 적재 결과 (로컬 DB, 공개 저장소에는 포함하지 않음):
  - total 825 = sample 18 + official 807.
  - official final 734 (regular 720 + postseason 14), canceled 73.
  - 10 구단 각 정규 final 144. attendances 12 보존.
- 적재 직전 SQLite backup API 로 두 차례 스냅샷.
- 리포트: `docs/kbo-annual-import-report.md`, `docs/reports/kbo-*-annual-{dryrun,import,reimport}.json`.

### 재사용/수집 정책

- KBO robots/약관상 자동 수집·상업적 재사용 권한은 확립되지 않았다. 연간 수집은
  사용자 요청에 따른 1회성 스냅샷이며 지속적인 백필 크롤은 수행하지 않는다.
- 이에 따라 **본 공개 저장소는 수집기/정규화기/리포트/통계**만 공유하고,
  수집된 raw/normalized 게임 데이터 원본은 포함하지 않는다
  (`.gitignore` 의 `data-import/kbo/raw/`, `data-import/kbo/normalized/`).
- 데이터 종속 통합 테스트는 로컬 파일이 존재할 때만 돌아가도록 `pytest.skipif` 로 보호되어 있어
  신규 clone 에서도 단위 테스트는 모두 통과한다.

## 공개 전 제외 대상

로컬에만 보관 (저장소에 올리지 않음):

- 실 DB / 백업 / legacy DB (`data/`, `*.sqlite3`).
- 원본 KBO 응답 및 정규화된 게임 CSV/JSON (`data-import/kbo/raw/`, `data-import/kbo/normalized/`).
- 환경 설정/비밀 (`.env*`), 모델 가중치 (`services/ai/**/*.pt|bin|onnx|safetensors`).
- AI 서비스 로컬 venv/캐시 (`services/ai/.venv/`, `services/ai/modelcache/`).
- Codex↔Claude 런타임 핸드오프 상태/프롬프트/타임스탬프 로그
  (`CLAUDE_HANDOFF.md`, `docs/claude-*.log`, `docs/claude-*.txt`,
  `docs/claude-return.md`, `docs/claude-task-state.json`,
  `docs/continuation-state.json`, 원본 PDF 추출본 등).
- 로컬 QA 산출물 (`tmp/`).

## 로컬에서 재현하려면

0. Python 3.11+ (프로젝트에서는 `.venv` 사용), Node 20+ (디자인/QA 스크립트 재생성 시).
1. PowerShell 예시:
   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.lock.txt
   npm ci
   ```
2. `.venv\Scripts\python -m pytest tests/` — 단위 테스트는 외부 데이터 없이도 모두 통과.
   로컬에 연간 KBO 스냅샷이 있으면 `tests/test_kbo_annual_import.py` 14 건이 자동 포함된다
   (fresh clone 에서는 `pytest.skipif` 로 자동 skip).
3. 연간 적재 재현 (KBO 공식 페이지에서 사용자 본인이 1회성으로 받은 응답을 전제):
   - `data-import/kbo/raw/schedule-2026-regular-annual.json`,
     `data-import/kbo/raw/schedule-2026-postseason-annual.json` 배치.
   - `python scripts/normalize_kbo_snapshot.py --annual`
     (하나의 boolean 플래그. regular + postseason 두 파일을 함께 정규화한다.)
   - `docs/kbo-annual-import-report.md` 하단의 두 import 커맨드 실행
     (dry-run → 실적재 → 재적재 멱등 확인).

## AI 서비스 메모

- 독립 패키지 `services/ai/`. 현재 모델 미구성 상태.
- `/health` 는 200 + `configured=false` 를 반환하고 `/v1/similar-players` 는 503.
- 상용화되지 않은 모의 결과 대신 명시적 503 을 선호한다.

## 공개 저장소 발행 체크리스트

1. `.gitignore` 로 로컬 데이터/비밀/런타임 상태 제외 확인.
2. `python scripts/check_github_account.py` 로 현재 자격 증명의
   `authenticated_login` 과 대상 저장소 `permissions.push` 가 의도한 계정/권한인지 확인.
3. per-repo `git config user.name` / `user.email` 이 noreply 형식인지
   (`git log -1 --format='%an <%ae>'`) 확인.
4. `git log --stat` 로 민감 파일/절대경로가 섞이지 않았는지 재점검.
5. 최초 push 전 `git ls-remote` 로 원격 갱신 유무 확인.
