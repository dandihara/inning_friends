# Claude 수정 보고서 (repair pass)

2026-11-25. Codex 검토 메모 docs/codex-review-notes.md의 번호별 결함을 코드로 수정했다.
docs와 수치가 아니라 `app/`·`web/`·`tests/`·`scripts/`의 실제 동작을 바꿨다.

## 검증 요약

- `pytest` 전체 통과: **37 passed** (`.venv/Scripts/python.exe -m pytest tests/`)
- 브라우저 QA 스크립트(`scripts/qa-browser.mjs`) 전체 통과: **18/18**
- 리포트: `tmp/qa-report.json` (API + Playwright 브라우저 통합)
- PNG 재생성: `design/screens/01..12-*.png` (780x1688 각), 보드 `design/inningmate-all-screens.png` (3360x5732)
- ZIP: `design/inningmate-figma-pack.zip` CRC 유효, 16 엔트리 (screens/12 + board + tokens + brand + README). 보드가 `screens/` 안에 중복되지 않음

## Codex 결함 → 수정 내역

1. **시드 승률/구장 불일치** — `app/seed.py`: 최종 SEEDED_GAMES 12건이 코드상 8W/3L/1D·4구장(GWJ/ICM/DGS/GGC)으로 계산되게 유지. `web/assets/data.js`도 하드코딩을 제거하고 서버 값으로 치환 가능하도록 `screens.js`가 `/v1/stats/me`를 hydration.
2. **default_clock 고정** — `app/utils.py`: Asia/Seoul 실제 시계로 전환. 테스트는 `INNINGMATE_FIXED_CLOCK` 환경변수로 2026-11-25 고정.
3. **삭제 기록 재시작 복원** — `app/seed.py`에 `meta_kv` 센티넬(`inningmate_seed_version`) 도입. 최초 1회만 시드 attendance를 삽입, 사용자 삭제 보존. `reset=True` 호출(= `POST /v1/demo/reset`)만 복원. 테스트 `test_deletion_survives_restart`로 검증.
4. **데모/소유권 혼동** — DEMO_MODE 가드와 `require_demo_mode()`를 signup/demo/reset에 적용, `docs/README` 업데이트: localhost 바인딩 권장.
5. **대전 신구 구장** — DJH를 `대전 한화생명 볼파크`로 명칭 갱신, 기존 DB도 `seed_all()` 호출 시 update. 패스포트도 그에 맞춤.
6. **verification 자가 부여 차단** — `app/schemas.py`에 `AttendanceIn`/`AttendancePatch`에서 `verification` 제거 + `ConfigDict(extra="forbid")`. 사용자가 보내면 422. 테스트 `test_cannot_forge_verification_*`.
7. **DEMO_MODE=false signup 허용** — `auth_signup`에 `require_demo_mode()` 추가. 테스트 `test_signup_blocked_when_demo_mode_off`.
8. **랭킹 인증/범위/metric** — `/v1/rankings`에 `Depends(require_user)` 추가(무인증 401). scope=friends/team이 실제로 pool을 변경, verified_only는 샘플 유저의 인증 승/패 하위 집계로 재계산. stadiums metric 신설. 응답에 `sample: true` 명시. 다른 실제 사용자 통계 미노출.
9. **calendar/월 검증** — `app/utils.valid_month()`: 연 2000-2100, 월 1-12. `/v1/calendar`·`/v1/games?month=`에서 422. PATCH seat 길이 제한·null 지우기 처리.
10. **frontend 4구장 slice 해킹 제거** — `web/assets/data.js`의 stadiums 하드코딩을 올바른 4구장으로 수정, screens.js가 서버 `stadium_ids`로 자동 반영.
11. **crew members 24** — `광주본진메이트` 멤버를 8명으로. home/clubhouse/chat 헤더 모두 8 동기화.
12. **홈 통계 하드코딩** — `screens.js`의 `state`가 서버 응답으로 hydration. POST/PATCH/DELETE 후 `stats/attendances` 캐시 무효화 → 재조회로 홈/마이/캘린더 자동 갱신. capture=1 모드만 샘플 결정적 렌더 유지.
13. **XSS/escape** — `screens.js`의 `escapeHTML()`을 모든 사용자 텍스트에 적용. 채팅 bubble은 `textContent`로 삽입.
14. **기록 저장 실제 바인딩** — `app/js`에서 date/game/participant/seat/memo/privacy를 폼에서 읽어 POST/PATCH. 캘린더 선택된 기록은 수정/삭제 액션. `KBO20260711KIALG1`(DH1 7/11 광주, 시드 미등록) 기본값으로 성공 시나리오 가능.
15. **채팅 중복 복제** — 복원은 `appendMessage()`만 호출(persist 없음), 전송 시만 localStorage append. Enter 전송, 300자 bound, safe JSON parse.
16. **미연결 컨트롤** — 캘린더 prev/next/date, 랭킹 scope/metric/verified_only, 클립 검색, 마이 팀/공개범위(`PATCH /v1/me`), 온보딩 가입 전체 연동. 실제 외부 연동 없는 버튼(사진 업로드, 공식 채널 열기)은 `disabled`로 명시 표시.
17. **CTA 3줄 깨짐** — `icons.js`의 모든 SVG에 width/height=20·viewBox 명시 → inline-flex 기본 300x150 폴백 제거. `styles.css` 전역 `svg { width:20; height:20; stroke:currentColor; fill:none; flex:none; display:inline-block }`. Primary CTA는 forest/ivory 48px (orange accent 옵션).
18. **기록 저장 오프스크린/아이콘 깨짐** — `.sticky-footer`로 하단 고정(home indicator 공간 확보), 뒤로/send 버튼 `min-width/min-height` 보장, 큰 shield 수정. Badge에 `white-space: nowrap`.
19. **패스포트 제주 제거** — 실제 KBO 9구장(잠실 공유) 3x3 그리드. 대전은 신구 이름 적용. 10번째 "제주" 슬롯 삭제.
20. **12개 샘플 marker** — 모든 화면에 `badge-sample` 또는 `badge-virtual`/`badge-preview` 표시.
21. **테스트 DB fixture 타이밍 + 2 유저 소유권** — `tests/conftest.py`에서 모듈 top-level에 `INNINGMATE_DB`/`DEMO_MODE`/`INNINGMATE_FIXED_CLOCK` 설정. app import 전에 활성화되므로 `db.DB_PATH` 유실 없음. `test_two_user_cross_ownership_denied`로 PATCH/DELETE 403 검증. 재시작 생존 테스트 추가. 안전 가드 `assert db_path() != production` 포함. 실제 `data/inningmate.sqlite3`는 절대 건드리지 않는다.

## 실행 환경과 명령

`.venv/Scripts/python.exe -m pytest tests/`

로컬 실행(QA DB를 별도로 분리):

```
INNINGMATE_DB=tmp/repaired.sqlite3 INNINGMATE_FIXED_CLOCK=2026-11-25 DEMO_MODE=true \
  .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8766
```

- Export: `node scripts/export-design.mjs` (서버 8766 가정, 환경변수 `INNINGMATE_BASE`/`INNINGMATE_CHROME`로 덮어쓰기 가능). 로컬 Chrome fallback 기본값: `C:/Program Files/Google/Chrome/Application/chrome.exe`.
- 브라우저 QA: `node scripts/qa-browser.mjs` → `tmp/qa-report.json`.
- 의존성 락: `requirements.lock.txt` (Python 3.11.9 기준, Playwright npm 번들 + 로컬 Chrome 실행).

## 남은 TODO / 비범위

- 실제 KBO 스크레이핑/공식 영상 ID 미연결(의도 — 레거시 금지).
- 사진 업로드/EXIF/pHash 분석 미구현. UI는 "준비중"으로 명시.
- WebSocket 채팅/소셜 실시간 미구현. 로컬 샘플만.
- 선수 유사도/WPA/AI 분석은 "2차/3차 미리보기" 라벨 유지.
- Python 3.14 호환성은 테스트되지 않음 (3.11.9 통과).
- 운영 인증/비밀번호/OAuth 없음. DEMO_MODE 전용.
