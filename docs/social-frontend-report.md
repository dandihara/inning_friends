# SNS Frontend Report (Claude)

2026-11-26. 사용자 승인 하에 SNS 프런트엔드 실제 구현. 백엔드(`app/social_routes.py`,
docs/social-mvp-contract.md) 는 이미 Codex 세션에서 구현된 상태로 발견되어 그 계약에 바인딩.

## 소유 파일 변경 내역

| 파일 | 변경 요약 |
| --- | --- |
| `web/assets/screens.js` | 클럽하우스 화면 전면 재작성(피드/친구/크루/랭킹 서브탭, 신고 모달, 피드 아이템 렌더). `state.social` 하위 상태 트리 추가. capture=1 전용 샘플 폴백 분리. |
| `web/assets/app.js` | `authFetch` 기반 소셜 fetch 래퍼, 피드/검색/연결/차단/신고 로직. 서브탭 상태 보존(`state.social.subtab`). render() 루프 없이 패널 부분만 DOM 재갱신. 검색 디바운스(280ms) + `seq` 스테일 응답 폐기. 기록 저장/프로필 공개범위 변경 시 피드 캐시 무효화. |
| `web/assets/styles.css` | `sns-badge`, `sns-sub-segments`, `sns-modal*` 토큰 사용 스타일. 기존 forest/ivory 팔레트 재사용. |
| `scripts/qa-social.mjs` | 3명(A/B/C)을 격리 DB 위 `/v1/auth/signup` 으로 부트스트랩, 이후는 실 DOM 으로만 조작. 검색→팔로우→맞팔→피드→차단→해제→신고를 교차 검증. |
| `scripts/qa-social-server.py` | `DEMO_MODE=true` + `GOOGLE_WEB_CLIENT_ID=''`, 전용 포트/DB로 `app.main`을 띄우는 얇은 러너. 테스트 전용 엔드포인트 없음. |

## 계약 반영 상태 vs docs/social-mvp-contract.md

- 검색: `GET /v1/social/users?q=` 2자 이상 자동 debounce. 자기/비공개/차단 사용자는 백엔드가 필터링.
- 팔로우/언팔로우: `PUT/DELETE /v1/social/follows/{id}`. 응답의 `relation` 즉시 반영, 맞팔 시 "친구" 배지 표시. 멱등.
- 연결: `GET /v1/social/connections?kind=friends|following|followers` 서브 세그로 전환. 커서 페이지네이션 지원.
- 피드: `GET /v1/social/feed?scope=friends|following|all`. scope 세그 전환 + 수동 새로고침 + "더 보기" 커서. 로딩/오류/빈 상태를 구분 표시. 실패 시 샘플 폴백 없음.
- 기록 가시성: 타인의 `seat_private=true` 좌석은 null 로 와도 "좌석 비공개" 라벨로 표시. 본인 기록에는 "내 기록" 배지.
- 차단/해제: `PUT/DELETE /v1/social/blocks/{id}`. 성공 시 로컬 피드/검색/연결 목록에서 해당 사용자 아이템을 즉시 제거하고, 연결·차단 목록을 재조회. 해제 후 팔로우가 자동 복원되지 않음을 UI 문구로 명시.
- 신고: `POST /v1/social/reports` 모달. 사유(spam|harassment|privacy|other)+상세(최대 1000자). 실제 POST 결과(id)를 그대로 보여주고, 모더레이션은 수동 단계임을 설명.

## 보안·UX 체크

- 사용자 입력/서버 응답(닉네임·메모·검색어·오류 메시지)은 모두 `escapeHTML` 거침.
- 모든 변이 요청은 `authFetch` 가 쿠키 세션의 `X-CSRF-Token` 을 자동 부착. DEMO 모드 로컬 bearer 는 쿠키가 없을 때만 fallback.
- `confirm()`/`alert()` 사용하지 않음. 모든 위험 조작은 명시적 버튼 + 모달.
- 검색 input 은 render() 재진입 시 DOM 재사용하여 포커스/커서 유지. 디바운스된 응답이 stale 하면 `seq` 비교로 폐기.
- 클럽하우스 서브탭(`subtab`)/피드 스코프/연결 종류가 `state.social` 에 보존되어 navigation 후에도 유지.
- 크루/샘플 랭킹 패널은 "아직 미구현"/"샘플" 뱃지로 명시적 라벨링, 실제 기능으로 오인 금지.
- capture=1 스냅샷 모드에서는 기존 `friendsFeed` 샘플을 라벨과 함께 보여 디자인 결정성 유지.

## 실행 결과

- Node 문법 검사: `node --check web/assets/screens.js && node --check web/assets/app.js && node --check scripts/qa-social.mjs` — 모두 통과.
- SNS QA: `node scripts/qa-social.mjs` 2연속 실행 **15/15 pass** (타이밍 보강 후 안정).
  - 리포트: `tmp/qa-social.json`.
  - 커버리지: 3명 bootstrap · /v1/me 재인증 · A→B 검색/팔로우 · B→A 맞팔 · 친구 배지 · B 공개 기록 UI 생성 · A 피드 노출 · C 비공개 기록 미노출 · A→B 차단 후 피드 제거 · 해제 후 팔로우 미복원 · 신고 모달 접수.
- Google Auth 회귀: `node scripts/qa-google-auth.mjs` **17/17 pass** (위의 변경이 기존 Google 로그인 플로우에 영향 없음을 재확인).
- `scripts/qa-ui-flows.mjs` 는 외부 서버(`127.0.0.1:8766`)가 떠 있지 않아 실행 환경 자체가 사용 불가. 이번 변경과 무관(사전 상태).

## 백엔드 계약과의 간극(알게 된 것)

- 피드 아이템에 `verification` 필드가 계약에 있고 프런트는 raw 로 바인딩만 하지 표시하지 않음. 향후 뱃지 추가 시 샘플 뱃지와 혼동되지 않도록 별도 톤 필요.
- `GET /v1/social/attendances/{id}` 단건 조회는 이번 UI 범위에서 사용하지 않음(피드가 모든 필요 데이터를 포함). 추후 공유/딥링크 도입 시 연결.
- cursor 스펙은 서버가 발급한 문자열을 그대로 반환 — 프런트는 길이 검증 없이 전달만 하며 백엔드 검증에 의존.
- 신고 상태는 백엔드가 `{id, status:"received"}` 를 돌려주고 모더레이션 조치는 없음을 UI 문구로 그대로 전달.

## 사용자 범위 밖(이번 커밋 포함 안 됨)

- 크루(그룹 채팅·멤버십), 사진, 좋아요/댓글, 알림, 랭킹의 실데이터 API — 모두 샘플/준비중 라벨 유지.
- 실 Google 계정 소비자 플로우 — Codex 가 보유한 Google 로그인 회귀로만 검증 가능.
- 커밋/푸시/스테이지 — 하지 않음. `CLAUDE_HANDOFF.md` 지침대로 Codex 가 publication 담당.

FRONTEND_READY_FOR_CODEX.
