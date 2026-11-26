# Google 로그인 구현 (Milestone 1 — 보안 리뷰 반영 2차 랜딩)

작성: 2026-11-26 Asia/Seoul. 범위: Google Identity Services (GIS)
**JavaScript ID-token 콜백** + 서버측 로그인 시도(login attempt) + 브라우저
바인딩 + 실제 세션 시크릿. Codex 보안 리뷰(2026-11-26) 지적을 모두 반영한
2차 랜딩이다. Kakao / Apple / iOS 네이티브는 범위가 아니다.

## 결정 요약

- Google 플로우: GIS JS ID-token 콜백. authorization code / client secret
  사용 안 함. redirect URI 등록 불필요. "승인된 JavaScript 원본" 만
  `APP_ORIGIN` 과 **정확히 일치** 해야 한다.
- 모든 Google 콜백은 **서버에서 발급한 login-attempt** 를 소비해야만
  성공한다. 공격자가 콜백 경로에 임의의 ID 토큰을 주입해도 attempt /
  nonce / CSRF / 브라우저 바인딩 네 요소가 전부 맞지 않으면 거부.
- 세션 쿠키 `im_sess = <id>.<secret>`. 서버 DB 에는 `secret_hash` 만
  저장 → DB 유출 시에도 쿠키 재사용 불가. CSRF 는 별도 `csrf_hash` 컬럼.

## 플로우 (Google)

1. SPA: `GET /v1/auth/providers` → `client_id`, `origin`, `demo_mode`.
2. SPA: `POST /v1/auth/google/attempt` → `{attempt_id, nonce, csrf_token}`.
   서버는 HttpOnly `im_attempt` 바인딩 쿠키(short-lived)를 심는다. DB 에는
   `nonce`, `csrf_hash`, `binding_hash` 만 보관.
3. SPA: `google.accounts.id.initialize({ client_id, nonce, callback, ... })`
   → GIS 버튼 렌더. 사용자가 클릭하면 Google credential(JWT) 수신.
4. SPA: `POST /v1/auth/google/callback`
   - 헤더: `Content-Type: application/json`, `Origin: <APP_ORIGIN>`,
     `X-CSRF-Token: <csrf_token>`.
   - 쿠키: `im_attempt`.
   - 바디: `{credential, attempt_id}`.
   - 서버: Origin/JSON/CSRF/바인딩 검증 → attempt 원자적 소비
     (`UPDATE ... WHERE used_at IS NULL`, rowcount≡1) → `verify_credential`
     에 `expected_nonce` 전달 → 서명/aud/iss/exp/nonce 전부 확인.
5. 결과:
   - 기존 identity → 세션 쿠키 발급(`status:"ok"`).
   - 신규 identity → pending 레코드 생성 + HttpOnly `im_pending` 바인딩
     쿠키(새 브라우저로 전이 불가) + `{pending_id, csrf_token}` 반환.
6. SPA: `POST /v1/auth/pending/complete`
   - 헤더 `X-CSRF-Token`, 쿠키 `im_pending` 필수.
   - 닉네임/생년월일/팀 검증(14세 이상, 유효 팀 코드).
   - 닉네임/팀/연령 오류는 **pending 를 소비하지 않음** → 재시도 허용.
   - 성공 시 pending 원자적 소비 + 세션 쿠키 발급.

## 세션 쿠키 구조

| 측면 | 값 |
| --- | --- |
| 쿠키 이름 | `im_sess` |
| 쿠키 값 | `<lookup_id>.<secret>` (128bit 각각) |
| DB `sessions.token` | `lookup_id` (조회용 비밀값 아님) |
| DB `sessions.secret_hash` | `SHA-256(secret)` — 실제 인증자 |
| DB `sessions.csrf_hash`  | `SHA-256(csrf_token)` |
| 속성 | HttpOnly, SameSite=Lax, Secure(HTTPS 자동), TTL 14일 |
| 변경 확인 | `app/auth.py::_resolve_cookie_session` (hmac.compare_digest) |

- `SESSION_COOKIE_SECURE` 자동 결정: HTTPS 오리진이면 항상 true. 로컬
  localhost HTTP 는 명시적 false 허용, 그 외 non-local HTTP 는 명시적
  false 를 무시하고 강제 Secure.
- 과거 랜딩의 "cookie=plaintext token" 레코드는 시작 시 revoke
  (`_invalidate_legacy_cookie_sessions`). 데이터는 보존된다.

## DEMO_MODE 정책

- 기본값 **false**. `.env.example` 도 false.
- true 일 때만 `/v1/auth/demo`, `/v1/auth/signup`, 레거시 bearer 인증,
  `?screen=onboarding&demo=1` 직접 접근, 로그인 화면의 "데모 신규 가입"
  링크가 보인다.
- `require_user`: 쿠키 있고 CSRF 불일치 → 즉시 401 (bearer 폴백 금지).
- 레거시 bearer: demo_mode 꺼진 순간부터 모든 기존 토큰은 무효.

## Origin / CSRF

- `_verify_origin`: Origin 헤더가 명시되면 **정확히** `app_origin()` 와
  일치해야 함. 불일치 시 Referer 폴백 없음.
- Mutation 쿠키 요청: Origin + `X-CSRF-Token` 헤더 double-submit.
- 로그아웃: 쿠키 있을 때 Origin+CSRF 필수(로그아웃 CSRF 방지).
  쿠키 없으면 idempotent 200.

## 환경 변수

| 이름 | 기본 | 설명 |
| --- | --- | --- |
| `GOOGLE_WEB_CLIENT_ID` | 없음 | 공개 Web Client ID. placeholder (`REPLACE_`, `YOUR_`, …) 또는 형식 불일치 시 비활성. |
| `APP_ORIGIN` | `http://localhost:8765` | scheme ∈ {http,https}, 경로/쿼리/credentials 금지. http 는 `localhost`/`127.0.0.1`/`::1` 만 허용. |
| `SESSION_COOKIE_SECURE` | 자동 | HTTPS 오리진 → true. non-local http + false → 강제 true. |
| `DEMO_MODE` | `false` | localhost 테스트 전용 opt-in. |
| `INNINGMATE_DB` | `data/inningmate.sqlite3` | 테스트는 자동으로 임시 DB. |

`.env` 는 `app/config.py` 가 **서버 import 시 1회** 로드한다
(`override=False` → 실제 환경변수와 pytest monkeypatch 가 우선). 값은 어디에도
로깅하지 않는다.

## 실행 (PowerShell)

```powershell
. .\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env   # 이미 .env 가 있으면 스킵
notepad .env                   # 공개 GOOGLE_WEB_CLIENT_ID 입력
python -m pytest              # 126 passed
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

브라우저에서 `http://localhost:8765/` 접속. Google Client ID 가 유효하면
GIS 버튼이 뜬다 → 승인 → 콜백 → 신규면 온보딩 화면으로.

## 테스트

- `tests/test_social_auth.py` — attempt/nonce/바인딩/CSRF/만료/replay/race,
  pending 재시도 보존, 세션 쿠키 형상 검증(DB 가 raw credential 보관하지
  않음), demo-off 레거시 bearer 거부, 로그아웃 CSRF. **38 tests**.
- 전체 `pytest` → **126 passed** (기존 74 + 소셜 로그인 38 + 서명 검증 8 + 설정 검증 6).
- 브라우저 QA `node scripts/qa-google-auth.mjs` → **17/17 passed**:
  익명 → 로그인, attempt 발급, 신규 pending, `/v1/teams` 실제 코드/이름,
  pending→세션, 홈/닉네임/PATCH, 로그아웃, 재방문 같은 uid, 잘못된
  credential 거부(auto-demo 없음), 콘솔 에러 0. 격리 백엔드(ephemeral
  port, `tmp/qa-google-auth-<run>/database.sqlite3`).
- `scripts/qa-google-auth-server.py` 가 설치하는 테스트 verifier 와
  `/__qa__/mint-credential` 는 그 프로세스 전용이며 `app/main.py` 에는
  존재하지 않는다 (운영 번들 바이패스 없음).

## UI 변경 요약

- 로그인/온보딩 화면은 `web/assets/styles.css` 의 기존 디자인 토큰
  (`--forest`, `--ivory`, `--lime`, `--mute`, …)만 사용하는 class
  (`.login-wrap`, `.btn-primary`, `.btn-link`, …)로 스타일링.
- 사용자에게 보이는 copy 에는 구현/설정 변수명이나 `DEMO_MODE` 라는
  문자열이 노출되지 않는다. 개발자 설정 가이드는 `docs/` 에 둔다.
- 온보딩 팀 드롭다운은 하드코딩 리스트가 아니라 `GET /v1/teams` 응답을
  `escapeHTML` 로 렌더.
- 마이 페이지에 가시 **로그아웃** 버튼. 서버 실패 시 로컬 상태를 가짜로
  초기화하지 않는다.
- GIS 스크립트 로드 실패 시 캐시된 실패 태그를 제거하고 "다시 시도"
  버튼을 노출. 재시도 시 새 attempt 를 생성.

## 스냅샷 / 디자인 PNG

- 기존 `capture=1` 결정성 경로는 변경 없음. 기존 PNG 팩은 재생성하지
  않는다. Google 로그인/온보딩 신규 화면은 PNG 팩에 포함되지 않았다
  (문서로만 안내).

## 보안 체크 (요약)

- `verify_credential(credential, expected_nonce=...)` 에서 서명 / aud /
  iss / exp / azp / sub / nonce 전부 검증.
- `_default_verifier`: `google.auth.transport.requests.Request` 하위 클래스를
  모듈 수준에 재사용해 연결을 유지하고 `timeout=10s` 상한을 둔다. HTTP 응답/JWKS 캐시는 아직 구현하지 않았다.
- 세션 쿠키: HttpOnly, SameSite=Lax, Secure(HTTPS 자동), 14일 TTL,
  명시적 revoke.
- CSRF: double-submit + 서버 저장 해시. Pending/attempt 는 별도 CSRF.
- Origin: 명시된 Origin 이 불일치면 즉시 403 (Referer 폴백 없음).
- 에러 메시지 일반화: verifier 예외 클래스명 노출 안 함.
- 레거시 bearer: DEMO_MODE off 면 모든 기존 토큰 무효.

## 알려진 제한 / 아직 아님

- **실제 Google consent E2E 는 사용자가 직접 브라우저로 클릭해야 한다.**
  이 코드/테스트는 "operational Google 로그인이 사용자 consent 를 받고
  성공했다" 라고 주장하지 않는다. 사용자가 공개 Client ID 를 설정하고
  콘솔에서 승인 원본을 바로잡았지만 실제 동의 창은 사용자-대화형이다.
- 계정 링크(`/v1/auth/link/*`), 계정 삭제(`DELETE /v1/me`), Kakao, Apple,
  iOS 네이티브 어댑터 — 전부 다음 PR 범위.
- `requirements.lock.txt` 재생성은 사용자 task venv 에서 사용자가
  수행한다 (핸드오프 규칙).

## 다음 단계 제안

1. 사용자가 실 Google 계정으로 consent → 콘솔 origin 설정 확인 후 리포트.
2. `DELETE /v1/me` + 명시적 계정 링크(fresh-reauth 필요).
3. Kakao → Apple → iOS 네이티브 순차.
