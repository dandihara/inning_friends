# Codex 독립 검토 메모 (초기 구현 중)

2026-11-25. 구현 중 파일을 읽어 확인한 후보 문제이며, 최종 상태에서 재검증할 것.

1. 초기 app/seed.py의 SEEDED_GAMES는 실제 계산상 9승2패1무였고 방문 구장은 GWJ/ICM/DGS/SWK/GGC 5곳이었다. 합의한 8승3패1무와 4구장, 72.7%(8/11)로 경기 결과/구장과 프론트 전체를 함께 맞춰야 한다. UI 수치를 하드코딩해서 맞추지 말 것.
2. 초기 utils.default_clock()이 2026-11-25 고정이었다. 시안/테스트는 고정 시계가 적절하지만 실제 가입 검증 기본값은 Asia/Seoul 현재 시계를 사용해야 한다. 테스트는 clock injection으로 고정한다.
3. DB 시드가 서버 재시작마다 누락된 기본 attendance를 다시 삽입하면 사용자가 삭제한 기록이 부활한다. 최초 시드 sentinel/version으로 제어하고, 명시적 reset 외에는 삭제를 보존해야 한다. 서버 재시작을 포함한 영속성 검증 필요.
4. 로컬 데모와 실제 권한 보장을 혼동하지 않는다. 다른 사용자의 세션 발급을 임의 nickname으로 허용하면 소유권 검사만으로는 계정 보호가 되지 않는다. DEMO_MODE 제한과 localhost 바인딩/안내 필요.
5. 실제 구장명은 2026 기준으로 확인해야 한다. 신·구 대전 구장은 서로 다른 장소이므로 구장 ID를 함께 취급하지 않는다. PNG 패스포트도 같은 정책을 적용한다.
6. 초기 AttendanceIn/AttendancePatch에 verification을 클라이언트가 입력할 수 있게 되어 있다. 실제 검증기 미구현 단계에서 사용자가 photo/onsite 인증을 자가 부여할 수 없어야 한다. 요청에서는 필드를 제거/거부하고 서버 발급 상태로만 유지한다. 가상 fixture의 예시 뱃지는 샘플로만 표시한다.
7. 초기 /v1/auth/signup은 DEMO_MODE=false에서도 열린다. 로컬 가입도 demo mode가 꺼지면 거부되어야 한다. 세션 경로 localhost 제한도 확인한다.
8. 초기 /v1/rankings는 private/friends 데모 실제 통계를 인증 없이 읽고, scope를 무시하며, verified_only는 사용자 전체 bool만 필터링했다. 가상 고정 예시로 명시해 실제 개인 데이터에서 분리하거나, 요청 사용자 토큰/허용 범위/인증 경기만 분모로 재집계하는 등 실제 필터 동작을 맞춰야 한다. 같은 결과에 필터 라벨만 바꾸는 구현은 완료로 간주하지 않는다. stadiums metric도 명세대로 필요하다.
9. calendar month는 길이/하이픈 외에 실제 1~12월/숫자 검사 필요. PATCH seat 길이 제한, null 지우기 처리, 중복 동시요청의 UniqueConstraint IntegrityError→409도 확인한다.
10. 초기 web/assets/data.js에서 5개 구장을 .slice(0,4)로 잘라 표시하고 있다. 실제 4개를 방문하는 경기 fixture로 수정하고 두 데이터 소스를 동기화해야 한다. 9월 취소/연기 마커도 '내 기록'과 '경기 일정'을 구분한다. 현재 서버는 취소/연기 attendance를 시드하지 않는다.
11. 초기 crews 가상 데이터의 광주본진메이트 members24는 원본 3~20명 제한 위반. 8명 등 제한 안으로 맞추고 채팅 화면과 동일하게 표시한다.
12. 초기 screens.js는 홈통계를 직접 하드코딩한다. 실제 모드에서 POST/PATCH/DELETE 후 홈/캘린더/마이가 API 응답으로 갱신되어야 한다. PNG용 snapshot fixture 모드는 명시적으로 분리 가능하다. 생성/수정/삭제 UI도 직접 검증할 것.
13. 사용자 nickname/memo/chat을 innerHTML 템플릿에 넣을 경우 HTML escape 또는 textContent를 사용해야 한다. 스크립트/속성 삽입이 실행되지 않게 실제 입력 테스트 필요.
14. 초기 app.js 저장 핸들러가 폼 값을 읽지 않고 기존 경기 KBO20260912KIALG0로 하드코딩하여 항상409를 낸다. 이것은 실제 기록 저장 구현이 아니다. 날짜→해당 경기 API 조회→참가팀 선택→실제 입력값 POST→화면 갱신, 선택 기록 수정/삭제까지 연결한다. 폼 성공 시나리오와 새로고침 후 영속성까지 브라우저에서 통과해야 한다.
15. 초기 app.js 채팅 복원 arr.forEach(push)가 push 내부 localStorage 저장을 다시 수행하여 방문할 때마다 메시지를 복제한다. 렌더 함수와 append/persist를 분리하고 복원은 쓰기 없이 수행한다. send Enter, 본인 삭제도 필요 여부를 명시한다.
16. 초기 캘린더 월 전환/날짜 선택, 랭킹 범위/지표/인증 필터, 선수 지표/구장, 공식클립 검색, 마이 팀/공개범위, 온보딩 시작이 미연결 버튼/입력이다. 화면의 주된 상호작용은 실제 로컬 상태/API에 연결하고 불가능한 기능만 준비중으로 명시해야 한다. 온보딩 시작은 입력 서버 검증과 발급 세션을 사용해야 한다.
17. 실제 home-review.png 시각 검사: primary CTA가 '직관 / 기록하 / 기' 3줄로 깨져 높이가88px로 커졌다. inline SVG 기본크기(300x150)가 inline flex에서 텍스트 영역을 밀어내는 것이 원인 후보. 모든 icon SVG에 width/height와 flex-shrink:0을 명시하고 CTA는 48~52px 높이에서 한 줄 '+ 직관 기록하기'가 나오게 수정한다. primary CTA는 forest 배경 + ivory 텍스트로 대비를 높일 것을 권장. 모바일 viewport390에서 좌우 패딩24가 바깥에도 적용되는지도 확인한다.
18. tmp/board-review.png 12개 화면 실렌더 검사: 기록 저장 버튼이 화면 아래 잘리고, back 아이콘과 채팅 send가 보이지 않으며, 인증 없음 카드의 검은 shield 아이콘이 비정상적으로 크다. 아이콘 사이즈/선색/fill을 공통 정규화하고 저장 버튼은 항상 보이는 sticky footer로 둔다. badge nowrap도 적용해 '샘플 뱃지' 등이 2~3줄로 깨지지 않게 한다.
19. 패스포트의 '제주'는 2026 KBO 주 홈구장9곳 그리드에 임의로 추가된 슬롯이다. 10구단=10구장 아님(잠실공유). 정확한9개 홈구장이나 명시적인 구장 컬렉션을 사용하고, 제주를 가상 실제구장처럼 표시하지 않는다. 대전은 대전 한화생명 볼파크(2025신축)로 바꾼다. 근거: https://www.daejeon.go.kr/drh/board/boardNormalView.do?boardId=normal_0189&menuSeq=1632&ntatcSeq=1473324750&pageIndex=1
20. 모든12개 화면에 샘플 표시가 보이는지 확인한다. 초기 선수상세/온보딩은 '가상 데이터/가칭'이 있으나 통일된 샘플 데이터 marker도 필요하다.
21. tests/conftest.py의 autouse fixture가 실행될 때는 test_api.py의 import app.main이 이미 실행된 뒤라 db.DB_PATH가 기본 data/inningmate.sqlite3로 고정된다. 테스트 환경변수를 conftest 모듈 import 시점에 설정하거나 앱 factory+테스트별 engine 주입으로 수정해서 실제 데모 DB를 절대 건드리지 않게 한다. 초기 test_ownership_delete_other_fails는 다른 유저가 아니라 본인 삭제만 검사한다. 실제 두 세션의 타인 PATCH/DELETE403, 잘못된 시즌422, startup 재진입 후 삭제 보존, 인증 자가부여 거부, calendar invalid month422, signup DEMO_MODE=false403 테스트가 필요하다.
22. compose ports '8765:8765'는 모든 호스트 인터페이스 공개다. 로컬 데모는 '127.0.0.1:8765:8765'로 바꾼다. .gitignore에 .venv/,node_modules/,data/,*.sqlite3,tmp/,캐시,.env 포함. package.json은 name inningmate, 실제 export/test브라우저 script를 정의하고 npm init 기본 실패test는 제거한다.

## 보충 리서치 (선택 적용)

Codex가 공식 KIA 유튜브 채널을 확인했다: https://www.youtube.com/channel/UCKp8knO8a6tSI1oaLjfd9XA (https://www.youtube.com/@kiatigerstv). 채널 스스로 공식 채널임을 명시하고 구단 공식 보도자료도 갸티비를 구단 공식유튜브로 명시한다: https://tigers.co.kr/contents/press/1035510 . 원하면 클립 화면 상단의 'KIA 공식 채널 열기'만 이 검증된 링크로 연결할 수 있다. 가상 영상카드를 실제 영상으로 연결한 척하지 않는다. 타구단은 미확인 유지. API호출/다운로드 불필요.

## 16:23 독립 실행 결과 (임시 DB, 앱 DB와 격리)

FastAPI TestClient, .venv Python3.11.9 사용. 아래는 **수정 전 결함 재현** 결과다.

- stats: total12, wins9, losses2, draws1, winrate81.8%, stadium_count5 → 합의된 수치 불일치 확정.
- calendar?month=2026-99 → 200 → 잘못된 월 허용 확정.
- PATCH 내 attendance verification=onsite → 200 → 검증 없는 인증 자가부여 확정.
- GET /v1/rankings 무인증 → 200 → 실제 비공개 데모 통계 혼합 공개 확정.
- DELETE 내 attendance → 204 후 앱 수명주기 재시작 → total12 → 삭제 기록 부활 확정.

이 항목은 Claude 수정 후 같은 검증을 재실행한다. 테스트용 tmp/review-*.sqlite3는 제품 데이터가 아니다.
