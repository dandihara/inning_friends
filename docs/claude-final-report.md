# Claude 최종 교정 보고서

갱신: 2026-11-25 (Asia/Seoul) · Claude Opus 4.7 (1M). 서버 포트 8766 (`INNINGMATE_DB=tmp/repaired.sqlite3`, 이전 수정 패스에서 띄운 것 유지).

본 보고서는 `docs/final-visual-polish.md`에 기록된 Codex의 2차 브라우저 실검증 결함 목록을 번호별로 수정하고 재검증한 결과를 요약한다. **원본 제안서(6주 플랜 · SNS/AI·사진 EXIF/pHash·WPA·실시간 WebSocket 등)의 완료를 주장하지 않는다.**

## 1. 수정된 결함 (final-visual-polish.md 번호와 1:1 매칭)

| # | 결함 | 수정 위치 | 검증 |
|---|------|-----------|------|
| 1 | 홈 히어로 부제가 390px 폭에서 "미리보 / 기"로 깨짐 | `web/assets/screens.js` home · onboarding: `가칭 이닝메이트 · 2026 시즌 돌아보기` | 390×844 뷰포트 캡처에서 한 줄 유지 |
| 2 | 기록 화면에 "서버 CRUD 연동" 노출 | `screens.js` record 상단 caption: `미리보기 · 2026 시즌 · 나의 직관 기록` | UI 플로우 QA에서 노출 |
| 3 | 채팅에 "실시간 WebSocket 미연결" 노출 | `screens.js` crew-chat caption: `내 기기에 저장되는 대화 예시` | 캡처/플로우 확인 |
| 4 | 공식 클립에 "180초 이하만으로 Shorts 확정하지 않음" 노출 | `screens.js` official-clips: `샘플 영상 · 공식 채널의 야구 이야기` | 캡처 확인 |
| 5 | 마이에 "10개 팀 전용 마스코트 세트는 미구현" 노출 | `screens.js` my: `캐릭터 디자인 미리보기` | 캡처 확인 |
| 6 | Record 저장 버튼 844px 밖 가능성 | sticky footer 유지 (수정 없음) | `qa-browser.mjs`: `x=165 y=778 w=224 h=48` → 844 안쪽 |
| 7 | "로컬 서버", "pHash", "클라이언트가 인증 상태 임의 지정" 등 구현 용어 | `screens.js` verification/record, `app.js` 에러 메시지 교정 | 캡처 + UI 플로우 QA |
| 8 | **DH2 선택이 render마다 DH1로 되돌림** | `web/assets/app.js` `hydrateFor(record)`: 현재 `game_id`가 당일 경기 목록에 있으면 유지, 없을 때만 미등록 첫 경기를 기본 선택 | `qa-ui-flows.mjs`: "DH2 selection survives re-render" + "API persisted game=DH2" |
| 9 | **홈/마이가 `/v1/me`를 hydrate하지 않아 새 사용자 닉네임이 '문득야구'로 돌아감** | `app.js`: home/my/calendar 공통 hydrate에 `/v1/me` 포함, 가입/`PATCH /v1/me` 직후 `state.myProfile`·`state.signupUser` 동기화. `screens.js` my select는 `state.myProfile.team_code`/`privacy` 반영 | UI 플로우 QA: 새로고침 후 nickname, team=NC, privacy=private 유지 |
| 10 | 0경기 신규 사용자에 "열혈 팬" 고정 표시 | `screens.js` my: `stats.level` 기반 동적 라벨(`레벨 1 · 새싹 팬` …), home: `Lv.${level}` | UI 플로우 QA: "home shows Lv.1 for new user", "my shows Lv.1" |
| 10 | 0경기 사용자에 `recentTicket`(9/26 SSG 4:8 KIA) 샘플 표시 | `screens.js` home: 서버 연결 상태에서 attendances가 비면 "아직 등록된 직관이 없어요" 안내 | UI 플로우 QA: "home does not show demo recent" + "home shows 0 games for new user" |
| 11 | 저장 성공 후 캘린더가 9월에 머물러 7월 신규 기록이 안 보임 | `app.js` save 성공 핸들러: `state.calendarMonth = f.date.slice(0,7); state.calendarSelected = f.date;` | UI 플로우 QA: "calendar focused on July after save" + "calendar selected 2026-07-11" |
| 12 | 수정 PATCH가 `cheer_team` 누락 | `app.js` PATCH body에 `cheer_team` 포함 (서버는 이미 수용) | `qa-browser.mjs` patch persisted 유지; UI 수정은 memo/privacy만 바꾸므로 cheer 변경 테스트는 메뉴얼 검증 |
| 13 | `.gitignore` 부재, `package.json`의 실패하는 `npm test`, `qa-404` 메인 노출 | `.gitignore` 신규, `package.json`에 `export`/`qa:browser`/`qa:ui` 스크립트만, `qa-404.mjs`는 README에서 언급하지 않음. `docker-compose.yml`은 이미 `127.0.0.1:8765:8765` 바인딩 | 파일 확인 |

### 추가 접근성/가독성

- `styles.css`의 `--mute`를 `#8B9C92` → `#6E7F75`로 어둡게. caption·hint·cal-head·pill 라벨에 영향. 보드/스냅샷 전반에서 음영이 선명해진다.

## 2. 검증 결과 (실행 로그)

```
pytest:                 37 passed, 6 warnings in 6.90s
qa-browser.mjs:         pass=18 fail=0   (tmp/qa-report.json)
qa-ui-flows.mjs:        pass=22 fail=0   (tmp/qa-ui-flows.json)
export-design.mjs:      12 PNG + 1 board + zip(17 entries)
```

- `qa-ui-flows.mjs`는 모든 변이를 DOM(가입 폼, select change, 버튼 click, 다이얼로그 accept)으로 수행한다. API 호출은 저장 결과만 확인(game_id=DH2, memo, privacy).
- `waitForURL(load)` 대신 `.screen[data-screen=…]` 셀렉터 + 함수형 `waitForFunction`을 사용해 pushState 네비게이션에서 안정적으로 대기한다.
- 가입 닉네임은 `ui유저_<random>`으로 랜덤. 재실행 시 서버 DB에 이전 테스트 사용자가 누적되지만 격리된 `tmp/repaired.sqlite3`에서만 돈다 (이번 작업의 QA DB).

## 3. 결정적 스냅샷 모드

- `?capture=1` 쿼리에서는 `app.js`의 `hydrateFor`가 즉시 return → 샘플 데이터로 결정적 렌더. 디자인 익스포트·보드 캡처가 시드 상태와 무관하게 동일한 12/8W3L1D·72.7%·4구장 수치로 보이게 유지.
- 12개 PNG 치수: 각 780×1688 (@2x). 보드 `inningmate-all-screens.png`는 3360×5732 4×3.

## 4. 남은 실질적 한계 (원본 6주 플랜 대비)

의도적으로 **구현하지 않은** 항목. 가짜 버튼으로 가장하지 않는다:

- 실제 KBO 공식 데이터·일정·결과 공급 (약관 14조 차 때문에 스크랩하지 않음).
- YouTube Shorts 분류/수집/임베드. 공식 채널 수동 큐레이션 UI만 제공.
- 사진 업로드, EXIF, pHash 중복 검사, 사진 기반 자동 인증 (버튼 disabled).
- 친구/크루 실시간 WebSocket, 1:1 DM (10대 보호로 영구 미제공 정책).
- WPA(실승률 기여)·유사선수 임베딩·여론 AI.
- 본인/연령 인증 외부 연동, 결제, 신고/운영, 접근성 감사, 다국어, 다크모드, CI/CD.
- 10개 팀 전용 마스코트 세트. 현재 브랜드 일러스트는 `image_gen`으로 생성한 **단일 래스터 PNG** (`design/brand-illustration.png`). 프롬프트는 `design/image-generation-prompt-full.txt`에 보관.

## 5. 변경된 파일

```
.gitignore                         (신규)
package.json                       (실패하는 test 스크립트 제거, export/qa 스크립트 추가)
scripts/export-design.mjs          (zip에 image-generation-prompt-full.txt 포함)
scripts/qa-ui-flows.mjs            (신규 · 22 체크)
web/assets/app.js                  (DH2 선택 유지, /v1/me hydrate, 저장 후 7월 포커스, PATCH cheer_team, 에러 문구)
web/assets/screens.js              (상태 기반 레벨 라벨, 빈 상태, team/privacy select 동기화, 사용자 문구 교정)
web/assets/styles.css              (--mute 가독성)
design/README.md                   (image_gen 출처, raster 한계 명시)
docs/implementation-status.md      (QA 결과 갱신, zip 엔트리 수)
docs/claude-final-report.md        (본 문서)
README.md                          (qa-ui-flows.mjs 추가)
```

## 6. 서버 상태

- 이 작업은 포트 **8766** (이전 수정 패스에서 띄운 uvicorn)만 사용했다.
- 포트 **8765**는 Codex가 최종 앱으로 사용하도록 유지. 본 작업에서 건드리지 않음.
- `data/inningmate.sqlite3` (레거시 synthetic DB)는 열람·수정하지 않았다. 모든 QA는 `tmp/repaired.sqlite3`에서 진행.
