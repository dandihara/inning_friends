# 크루 백엔드 구현 보고 (Claude → Codex)

2026-11-26. 사용자 지시: 1차안 미완 항목 이어서 진행. 동시에 다른 Claude 실행이 SNS 프런트 리뷰(web/assets, design.html, board.html)를 수정 중이어서 그 파일들은 건드리지 않았다.

## 변경 파일

| 파일 | 내용 |
|---|---|
| `app/crew.py` (신규) | 테이블 3개(공용 metadata 등록, 추가형), 상수, 이름 정규화, 원자적 가드 SQL |
| `app/crew_routes.py` (신규) | `/v1/crews/*`, `/v1/crew-invites/*` 15개 엔드포인트 |
| `app/main.py` | import 1줄 + `include_router` 1줄 |
| `tests/test_crew.py` (신규) | 19개 테스트, 격리 DB |
| `docs/crew-contract.md` (신규) | 규칙·API·가시성 계약 |
| `docs/research-phase1-remaining.md` (신규) | 남은 1차·KBO 데이터 경로 리서치 |

`app/db.py`, 소셜 코드, 프런트, README, CLAUDE_HANDOFF.md, 실 DB, `.env`, git 인덱스는 변경하지 않음.

## 실행 결과

- `pytest tests/test_crew.py` → **19 passed**
- `pytest tests/` → **186 passed** (기존 167 + 크루 19), 0 failed
- 실행 환경: 사용자 PC Linux VM의 별도 venv(requirements.txt 설치). Windows `.venv` 는 사용하지 않음. Windows에서 재확인 권장: `.venv\Scripts\python.exe -m pytest tests/`

## 테스트 커버리지

테이블 멱등 생성 · 이름 정규화(제로폭/제어문자) · 인증·검증·위조필드 거부 · 사용자 크루 10개 상한 · 맞팔만 초대·멱등 · 비멤버 404 전 경로 · 수락/3명 active 전환 · 크루원이 자기 맞팔 초대 · 거절·타인 초대 수락 불가·재초대 · 크루원과 차단 시 초대/수락 거부 · 초대자 언팔/탈퇴 시 수락 무효 · 정원 20 초대·수락 양쪽 · 초대 취소 권한 · owner 탈퇴 제한·위임·내보내기·owner 1명 유지 · 해산 및 혼자 탈퇴=해산 · 차단은 퇴장 아님·blocked 플래그 · 랭킹 가시성(friends/private/차단 제외)·승률 10경기 자격 · 캘린더 그룹·crew_confirmed·메모/좌석 비노출·월 검증 · 쿠키 CSRF/Origin.

## 한계 (정직)

- 동시성: 정원/차단/맞팔 가드는 단일 SQL 문으로 원자 처리했지만, 실제 멀티스레드 경합 테스트는 작성하지 않음(순차 테스트만). SQLite 쓰기 직렬화에 의존. Postgres 이전 시 `SELECT … FOR UPDATE` 또는 SERIALIZABLE 재검토 필요.
- 목록 API는 페이지네이션 없이 전체 반환(크루 10개·초대 20개 상한으로 제한됨). `next_cursor:null` 고정.
- 초대 만료(expired) 없음. 탈퇴/해산 시 취소만.
- 크루 채팅(F1-10), 크루 화면 실연결, 랭킹 캐시 미구현. 프런트 크루 패널은 여전히 "아직 미구현" 라벨.
- 크루 수 상한 10은 원안에 없는 제품 결정 → Codex/사용자 확인 필요.

## 다음 액션 제안

1. Codex: 계약·라우트 검수, Windows venv에서 전체 pytest 재실행.
2. 프런트 리뷰 실행 종료 후 클럽하우스 크루 서브탭을 이 API에 연결(별도 작업, 파일 소유권 조정 필요).
3. F1-10 채팅: 리서치 문서의 설계안(WebSocket + DB 영속 + 단일 프로세스 한계) 기준으로 진행.

> **2026-11-26 사용자 결정:** 이번 배포에서는 크루를 제외하고 친구 기능만 사용한다. 크루 작업물(app/crew.py, app/crew_routes.py, tests/test_crew.py, 문서)은 삭제·수정하지 않고 그대로 보존한다. 단, 현재 app/main.py에 크루 라우터가 등록되어 있으므로 배포 전에는 라우터를 비활성화(예: FEATURE_CREWS 플래그 기본 off)하고 클럽하우스 '크루' 탭을 숨겨야 한다 — 사용자 승인 후 진행.

후속 검수: API는 FEATURE_CREWS 기본 false일 때 등록되지 않도록 분리했다. 소스는 보존하고 크루 전용 테스트만 명시적으로 라우터를 붙여 검사한다. 클럽하우스의 기존 크루 미리보기는 실제 친구 SNS와 구분된 준비 상태이며, 활성 크루 기능으로 표시하지 않는다.
