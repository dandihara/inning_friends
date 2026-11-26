# KBO 공식 응답 수집·검증 인계

수집/정규화: Codex. DB 적재 구현: Claude. **범위 갱신(2026-11-25)**: 월간 파일럿(9월) 이후 사용자가 2026 시즌 전체(정규+포스트)를 요청하여 Codex가 한 번에 한 번씩 연간 응답 2건(regular/postseason)을 추가 확보했다. 이 README 아래의 "2026-09 한 달" 서술은 초기 파일럿에 해당하며, **연간 스냅샷**을 함께 참조한다. 여전히 선수 기록/박스스코어/WPA/AI 모델은 수집 범위가 아니다. 추가 자동 백필 또는 상업적 재사용 허가는 받지 않았다.

## 2026 연간 스냅샷 (regular + postseason)

- 요청: `GetScheduleList` 공개 엔드포인트, `leId=1`, `srIdList=0,9,6`, `seasonId=2026`, **`gameMonth=""`** (월별 반복 요청이 아닌 1회성 연간 응답).
- `raw/schedule-2026-regular-annual.json` (SHA-256 `982740ac88aff0ea1fb7fb7c26b2de332ca66a6cb358e5cb1f65f65d752d0a55`): 793행 = 종료 720 + 우천/사정 취소 73.
- `raw/schedule-2026-postseason-annual.json` (SHA-256 `46d0a9c02d80a67fd236ca785ef1e6bf4b0aa5053bab6d8561fba49d268b7af6`): 25행 중 이동일(비경기) 11행 제외 → 14경기.
- 정규화: `scripts/normalize_kbo_snapshot.py --annual`. 거부 0, 추정 점수 생성 없음.
- 연간 완전성 체크 `normalized/annual-completeness.json`: 10구단 × 정규 144경기, 공식 unique 807 = 793 + 14. 9월 파일럿(108)은 연간의 부분집합이며 **같은 공식 ID로 UPSERT**된다(물리 경기 중복 없음).
- 신규 구장: `PHG / 포항야구장 / 포항`. 기존 9구장 마스터는 삭제·변경 없이 유지하고 1건만 추가했다(공식 시설 페이지로 확인: https://www.phsisul.org/sisul_6/main.do).
- 취소 73건은 공식 ID가 제공되지 않아 `official:` 접두사의 로컬 키를 쓰며, `external_game_id=null`, `doubleheader_inferred=true`, `original_date_inferred=1`로 명시된다.
- 원래 편성일·종료 시각은 이 응답에서 알 수 없어 null. API는 fallback 값을 확정 편성일로 노출하지 않는다.

적재 보고서: `docs/kbo-annual-import-report.md`, 실행 JSON: `docs/reports/kbo-*-annual-*.json`.

---

## 2026-09 월간 파일럿 (초기 수집 — 연간 스냅샷에 포함됨)

범위는 **2026년 9월 일정·결과 한 달**이다. 전체 시즌·선수 기록·박스스코어 데이터가 아니다.

## 확보 내용

- 공개 일정 페이지의 JavaScript에서 실제로 사용하는 `GetScheduleList` 요청과 파라미터를 확인하고 월간 응답 1개를 확보했다.
- 요청: `leId=1`, `srIdList=0,9,6`, `seasonId=2026`, `gameMonth=09`, `teamId=`.
- 108행: 종료104경기(이 중 무승부2), 우천취소4. 2026-09-01~09-30, 9개 구장.
- 원본 경기 ID104개는 날짜·원정팀코드·홈팀코드·DH차수와 대조했다. 응답에 식별된 더블헤더1/2차전은0건이다.
- 취소4건은 원본경기ID가 없어 `official:` 접두사의 로컬 키를 만들었다. 이 키를 공식발급 ID라고 표시하지 않는다. `external_game_id=null`, `doubleheader_inferred=true`를 보존한다.
- 원래 편성일과 실제 종료 시각은 이 응답에서 확인할 수 없으므로 null이다. 시작 시각은 공지된 예정 시작 시각이다.

## 파일

- `raw/schedule-page.html`: 요청 방법을 확인한 공개 페이지 원문.
- `raw/schedule-2026-09.json`: 월간 공식 응답 원문.
- `raw/robots.txt`: 수집 정책 확인 원문.
- `normalized/games-2026-09.json`: 스키마 `inningmate.kbo.games.v1`, 메타데이터+games108행.
- `normalized/games-2026-09.csv`: 같은 데이터, Excel에서 열 수 있는 UTF-8 BOM.
- `normalized/quality-2026-09.json`: 검증 결과.
- `normalized/rejected-2026-09.json`: 빈 목록(거부0행).

원본 SHA-256: `c42a5f1938bca307cfaed83134be7d9659ea81cf164bc0b53f22cec6d424be02`.
`fetched_at`은 응답 파일 저장 시각(UTC)이며, 제공자의 기록 확정 시각을 뜻하지 않는다.

## 검증 범위

108개의 고유 로컬키, 날짜/요일, 10구단 코드 매핑, 홈·원정과 원본경기ID의 일치, 정수 점수, 종료/취소 상태, 원본행 위치를 검사했다. 타 매체와 점수를 독립 교차검증하거나 2026 전체 시즌의720경기 완전성을 검사한 것은 아니다. 실데이터는 `is_sample=false`, 디자인·기존 데모 데이터는 `is_sample=true`로 구분해야 한다.

## 정책 확인과 후속 수집

확인한 robots.txt는 일반 에이전트에 `Disallow: /`이며, [공식 약관 제14조 차](https://m.koreabaseball.com/Member/Join/Accessterms.aspx?appCk=false)에는 자동 대량 반복 수집 제한이 있다. 이를 검토한 뒤 추가 자동 요청은 수행하지 않았다. 이번 확보분은 로컬 검증용 스냅샷이며, 재배포·상업적 활용·전체 시즌 반복 백필 허가가 확보됐다는 뜻이 아니다. 추가 범위는 제공자의 허용 범위와 공식 제공/내보내기 경로를 확인한 뒤 연결한다.

`scripts/normalize_kbo_snapshot.py`는 **이미 저장된 응답만 읽는 오프라인 정규화기**다. 네트워크 수집을 재실행하지 않는다. 응답 포맷을 알 수 없으면 추정 점수를 만들지 않고 거부 목록을 출력한다.

## DB 인계 조건

- 원본 파일/해시/수집 시각/요청 범위와 원본행 번호를 저장한다.
- 동일 파일을 두 번 적재해도 중복을 만들지 않는다.
- 기존 사용자 기록과 디자인 샘플을 지우거나 실제 공식 경기로 바꿔치기하지 않는다.
- 실데이터와 샘플을 명시적으로 조회할 수 있어야 한다. 기본 데모 화면/캡처 시안은 기존 샘플 기준을 유지한다.
- 적재 전 백업, 검증 실패 시 전체 롤백, 종료/취소/무승부 수와 원본ID 누락4건을 적재 보고서에 남긴다.
