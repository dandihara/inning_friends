# 소셜 로그인 도입 아키텍처 리뷰 (Claude → Codex)

작성: 2026-11-26 (Asia/Seoul). 범위: Google / Kakao 로그인 추가, 그리고 iOS 네이티브
출시 및 Apple 로그인 도입 가능성에 대한 아키텍처 사전 검토. 이 문서는 Codex 리뷰
입력용이며 **어떤 코드 변경도 포함하지 않는다**. 동반 문서
`docs/social-auth-setup.md` 는 사용자가 개발자 콘솔에서 자격증명을 발급받을 때
따라갈 한국어 작업 가이드다.

> 전제: 사용자는 Google/Kakao 개발자 콘솔 접근 권한을 본인이 가지고 있고,
> 비밀값은 채팅/Git/공용 저장소에 노출하지 않는다. 지금 레포는 Windows 환경이며
> macOS/iOS 네이티브 빌드/검증은 **이 환경에서 수행할 수 없다** (정직한 분리
> 필요). 현재 인증 상태는 `DEMO_MODE` 가 켜진 로컬 토큰 발급(세션 랜덤 24바이트
> hex)이고, 외부 OAuth/OIDC 는 하나도 연결돼 있지 않다 (`app/auth.py:1`,
> `app/main.py:37`).

---

## 1. 현재 인증 스택 요약

- 백엔드: FastAPI + SQLAlchemy Core + SQLite. 유일한 세션 테이블 `sessions
  (token, user_id, created_at)` (`app/db.py:97`). 만료/회전/해지 없음, bearer
  토큰 평문 저장.
- 유저 스키마: `nickname` (unique, 2–16자), `birthdate` (ISO 문자열),
  `team_code`, `privacy` (`app/db.py:20`). 이메일/전화/외부ID 컬럼 없음. 가입시
  최소 만 14세 선언 검사 (`app/main.py:57`).
- 토큰 발급 경로 두 개:
  1. `POST /v1/auth/demo` – 데모 유저 1명을 로그인시킴 (`app/main.py:37`).
  2. `POST /v1/auth/signup` – 닉네임/생년월일/팀 입력 → 즉시 토큰 (`app/main.py:47`).
  둘 다 `DEMO_MODE=true` 가드 뒤에만 열림. 운영 인증 아님 (주석에 명시됨).
- 프론트: `web/assets/app.js` 가 `localStorage["inningmate.token"]` 로 bearer를
  보관하고 `ensureAuthToken()` 이 없으면 `/v1/auth/demo` 로 자동 발급
  (`web/assets/app.js:391`). HttpOnly 쿠키/CSRF/상태 플래그 사용 안 함, 순수
  정적 번들 + fetch.
- 네이티브 앱: **존재하지 않음.** PNG 목업과 디자인 토큰만 있음 (`design/`). iOS
  네이티브 바이너리, Xcode 프로젝트, 번들 ID 등 어떤 것도 구현되어 있지 않다.
  Apple 리뷰 가이드라인 4.8 조항은 **네이티브 앱이 생겼을 때** 관련된다.

이 상태는 프로토타입용이고, 소셜 로그인은 "데모 토큰 발급기" 를 교체하는 수준이
아니라 **ID/세션/권한의 신뢰 경계를 처음으로 외부 공급자에 위임하는 작업**이다.

---

## 2. 설계 쟁점에 대한 내 의견 (요청 받은 항목별)

### 2.1 Provider identity 모델: `unique(provider, subject)`

**찬성.** 소셜 ID 는 반드시 `(provider, subject)` 복합 유일키로 자체 user에
연결해야 한다. 이유:

- Google `sub` 는 RFC 가 보장하는 안정 식별자(아카운트 삭제·재생성 전제상 재사용
  없음). 이메일은 바뀔 수 있어 식별자로 쓰면 안 됨 (Google 공식 가이드
  https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).
- Kakao `id` (REST) 역시 앱별 숫자 식별자로 안정. 이메일은 사용자가 비공개
  동의할 수 있고 OIDC 모드에서만 `sub` 로 미러링됨.
- Apple `sub` 는 team-scoped이며 이메일은 private relay 로 올 수 있음.

따라서 `user_identities` 테이블 신규 도입을 권장한다:

```
user_identities(
  id INTEGER PK,
  user_id INTEGER NOT NULL REFERENCES users(id),
  provider TEXT NOT NULL,            -- 'google' | 'kakao' | 'apple' | 'demo'
  subject TEXT NOT NULL,             -- provider sub / id
  email TEXT NULL,                   -- 공급자가 준 이메일 (검증여부 별도)
  email_verified INTEGER NOT NULL DEFAULT 0,
  display_name TEXT NULL,
  linked_at DATETIME NOT NULL,
  last_login_at DATETIME NULL,
  UNIQUE(provider, subject)
)
```

- 기존 `users` 는 그대로 보존(닉네임/팀/생일 등 프로필 필드 유지). 외부 ID 는
  `users.email` 같은 새 PII 컬럼을 추가하지 않고 `user_identities` 에만 둔다 →
  유저 테이블은 "표시 가능한 프로필" 로 역할 분리, PII 노출면 축소.
- `demo` 도 provider 로 적어 호환(demo 유저는 `provider='demo', subject='local-<uid>'`).

### 2.2 자동 이메일 병합: **하지 않는다**

같은 Gmail이 Google/Kakao 두 쪽에서 모두 보인다고 자동 병합하면 계정 탈취
위험(공격자가 미검증 Kakao 이메일로 피해자 Google 계정 흡수). 따라서 규칙:

- 신규 소셜 인증 → `user_identities` 에 매칭되는 subject 없으면 **신규 유저 생성
  경로(온보딩)** 로 보냄. 이메일은 참고용으로만 저장.
- 두 계정을 묶고 싶은 유저는 "링크" 플로우 제공. 반드시 **현재 세션이 신선한
  재인증을 통과한 뒤**에만 링크 허용(예: 마지막 인증 < 5분).
- Apple relay 이메일은 ID 로 삼지 않음. Kakao 이메일 미동의는 null 허용.

### 2.3 온보딩과 만 14세 선언

현재 `app/main.py:57` 가 `is_min_age` 로 선언만 받는다. 소셜 로그인 뒤에도 동일
모델 유지:

- 소셜 인증 성공 → 새 유저라면 "닉네임/팀/생년월일(자발적 선언)" 을 수집하는
  온보딩 폼으로 라우팅.
- Google/Kakao 가 주는 `birthday` 는 신뢰할 수 있는 DOB 가 아니다. 서버는
  여전히 사용자가 입력한 값을 저장하고, 응답/UI 에서 **"검증된 DOB" 라고 주장
  하지 않는다**(기존 `original_date_inferred` 마스킹 정책과 같은 원칙).
- 14세 미만은 가입 차단(지금과 동일 422), 공급자 응답으로는 생일 판단 안 함.

### 2.4 기존 레코드 보존

- `demo` 유저(문득야구) 및 attendances 12건 보존. 소셜 전환시 기존 데모 유저를
  삭제하거나 소셜 user 로 자동 병합하지 **않는다**.
- `sessions` 테이블은 유지하되 토큰을 "해시로만" 저장하는 것으로 마이그레이션
  고려(§3 참조). 기존 평문 토큰은 1회 로그아웃 뒤 소멸.

### 2.5 개발/운영 인증 엄격 분리

- `DEMO_MODE` 플래그 유지하되 의미를 좁힌다: "로컬 데모 유저 1명 로그인만
  허용". `signup` 엔드포인트는 그대로 DEMO_MODE 뒤로. 운영 배포에서
  `DEMO_MODE=false` 일 때 소셜 로그인만 열림.
- 운영 설정에서 **공급자 중 자격증명이 설정된 것만** 응답 `/v1/auth/providers`
  에 노출. 설정 누락 시 그 공급자 엔드포인트는 503 반환 (fail closed). 사용자가
  "미구현 버튼" 을 보지 않도록 프론트가 이 목록을 조회해 렌더.

### 2.6 세션 모델: 웹 vs 네이티브

내 권장은 **채널별로 다르게** 간다.

- 웹: 서버 발급 **HttpOnly, Secure, SameSite=Lax** 세션 쿠키(토큰은 랜덤
  32바이트, 서버 테이블에 `hash(token)` 저장). 쿠키 이름 `im_sess`. CSRF 는
  state-changing POST/PATCH/DELETE 에 double-submit 토큰(쿠키 + 헤더) 또는
  `SameSite=Lax` + `Origin` 체크. OAuth state/PKCE/nonce 는 **쿠키 또는 서버 측
  단기 저장소** 에 바인딩(현재는 서버 사이드 메모리/테이블로, Redis 불필요).
- 네이티브(iOS): 서버가 **단기 access 토큰 + 장기 rotating refresh 토큰** 발급.
  네이티브는 Keychain 에 저장. refresh 회전 + reuse detection(이전 refresh 재
  제시 시 패밀리 전체 revoke).
- 두 모델 모두 `user_identities.last_login_at` 갱신, 서버 세션 테이블
  `(token_hash, user_id, kind, created_at, expires_at, revoked_at)` 로
  확장(테이블 이름 유지, 컬럼만 추가하는 idempotent 마이그레이션 추천).

Bearer를 localStorage에 넣는 지금 방식(`web/assets/app.js:391`)은 XSS 하나로
토큰이 유출된다. 소셜 로그인 도입을 핑계로 이것부터 바로잡는 것이 좋다.

### 2.7 로그아웃 · 해지 · 계정 삭제

- `POST /v1/auth/logout` 현재 세션만 revoke. `POST /v1/auth/logout/all` 은 해당
  user의 모든 세션 revoke.
- 계정 삭제: `DELETE /v1/me` → users / attendances / sessions / identities 삭제
  + **Apple 의 경우 Apple token revocation 엔드포인트 서버사이드 호출**(App
  Store 심사 조건). Google/Kakao 는 액세스 토큰 revoke를 best-effort 로.
- 사용자가 공급자 쪽에서 앱 연결을 끊은 경우: 다음 로그인 실패 시 조용히
  identity 삭제(우리 user 는 그대로 두되 다른 identity 로만 로그인 가능).

### 2.8 Firebase/Supabase 채택 여부: **반대**

이 시점에 추가할 이유가 약하다.

- 백엔드가 이미 FastAPI + SQLAlchemy 이고, DB 하나(SQLite→이후 Postgres)로
  움직임. OAuth/OIDC 는 `authlib` 또는 가벼운 수작업 + 공급자 JWKS 검증으로
  충분.
- Firebase/Supabase 를 끼면 유저 테이블의 **ground truth** 가 외부로 넘어가
  attendance/스타디움/팀 데이터와의 참조 무결성 책임이 분산된다. KBO 데이터
  이미 로컬 Provenance 를 엄격히 유지하고 있는 코드 베이스에 역행.
- 비용/벤더락인/프라이버시(한국 사용자 PII 가 외부 BaaS 로 흐름)도 부담.
- 단, 운영 Postgres 로 이동할 때 OIDC 공급자별 JWKS 캐시만 깔끔히 설계하면 됨
  (하단 §5 참조).

### 2.9 Apple Sign-In: 지금은 **설계만**, 구현은 iOS 네이티브 생성 후

- 가이드라인 4.8 은 "iOS 네이티브 앱에서 서드파티 소셜 로그인을 제공하면 동급
  대안을 추가하라" 는 조건부 요구다. 아직 네이티브 앱 자체가 없다. Apple 공식
  문서(https://developer.apple.com/app-store/review/guidelines/#login-services)
  참고.
- 웹에서 Apple 로그인을 지금 올리는 건 개발자 멤버십($99/yr)과 Services ID,
  return URL, p8 키 운용이 전부 필요해 비용/복잡도 대비 가치가 낮다. 현재
  스코프는 Google + Kakao 로 한정 권장.
- 다만 DB/도메인 모델은 Apple 을 **사전에 수용**하도록 짠다(provider 값
  'apple', relay 이메일 null 허용). 이렇게 두면 iOS 네이티브가 생기는 시점에
  Services ID / Team ID / Key ID / p8 만 서버에 꽂으면 된다.

---

## 3. 권장 1차 구현 범위 (web, Google + Kakao)

> 목표: 실제 키 없이 로컬에서 테스트 가능한 수준까지. 실공급자 E2E 는 사용자가
> 콘솔에서 자격증명을 발급해 `.env` 에 넣은 뒤 수동 실행.

### 3.1 포함

1. 마이그레이션: `user_identities` 테이블 신설, `sessions` 에
   `token_hash/kind/expires_at/revoked_at` 컬럼 idempotent 추가. 기존 데이터
   보존(기존 token → token_hash 는 **하지 않고** 만료 처리 후 재로그인 유도).
2. 공급자 레지스트리: `app/auth/providers/` 에 `google.py`, `kakao.py`. 각
   모듈은 `authorize_url(state, nonce, pkce_verifier)` 와
   `exchange_and_verify(code, pkce_verifier) → ProviderIdentity` 를 노출.
3. OIDC 검증: Google 은 ID 토큰 서명/`aud`/`iss`/`exp`/`nonce` 검증
   (JWKS 캐시, httpx + python-jose 또는 authlib).
4. Kakao: REST authorize/token 교환 후 `/v2/user/me`(또는 OIDC 모드일 때 ID
   토큰) 로 사용자 조회. 공식 문서
   https://developers.kakao.com/docs/ko/kakaologin/prerequisite 기준.
5. 라우트 (전부 신규):
   - `GET  /v1/auth/providers` – 설정된 공급자만 리스트.
   - `GET  /v1/auth/{provider}/login` – state+nonce+PKCE 세팅 후 공급자로 redirect.
   - `GET  /v1/auth/{provider}/callback` – 토큰 교환, identity upsert, 신규면
     온보딩 화면으로, 기존이면 세션 쿠키 심고 홈으로.
   - `POST /v1/auth/link/start` / `POST /v1/auth/link/finish` – 로그인된 상태
     에서 다른 공급자 링크. 신선한 재인증 요구.
   - `POST /v1/auth/logout`, `POST /v1/auth/logout/all`.
6. 세션 쿠키 전환: 발급은 `Set-Cookie: im_sess=...; HttpOnly; Secure;
   SameSite=Lax; Path=/`. 토큰은 서버에 해시만 저장. `require_user` 는 쿠키 →
   fallback Authorization 헤더(네이티브 대비) 두 경로.
7. 설정: `app/config.py` 신설(옵션). `.env` 에서 공급자별
   `GOOGLE_WEB_CLIENT_ID/SECRET/REDIRECT_URI`, `KAKAO_REST_KEY/SECRET/REDIRECT_URI`,
   공통 `SESSION_COOKIE_SECURE`, `ALLOWED_ORIGINS` 읽기.
8. 프론트: 기존 `web/index.html` 에 로그인 섹션 추가(버튼 두 개 + 공급자 미설정
   시 안내). `app.js` 에서 `localStorage` 토큰 로직을 걷어내고 쿠키 기반으로
   전환, 데모 신규가입 폼은 `DEMO_MODE` 가 켜졌을 때만 렌더.
9. 테스트:
   - 단위: ID 토큰 검증(서명 유효/만료/`aud` 불일치/`nonce` 불일치), identity
     upsert, 신규 유저 vs 기존 로그인 분기, 링크 플로우(신선한 세션 필요),
     `/v1/auth/providers` 가 미설정 공급자를 숨기는지.
   - API: FastAPI TestClient 로 공급자 모듈을 몽키패치(네트워크 호출 없이
     verified claims 주입), callback 가짜 시나리오로 세션 쿠키 발급 확인, CSRF
     double-submit 반영 여부.
   - 리그레션: 기존 `tests/test_api.py` 의 demo signup 경로가 깨지지 않는지.

### 3.2 제외 (이번 라운드에서 하지 말 것)

- Apple Sign-In. 네이티브 앱이 생긴 뒤 별도 PR.
- 네이티브 iOS 클라이언트 자체. macOS/Xcode 없이 이 레포에서 빌드/검증 못함.
- "검증된 생년월일", 전화번호, 공급자 프로필 사진 수입. 새 PII 를 최소화.
- Postgres 로의 DB 교체. SQLite 그대로. 다만 Boolean 컬럼은 INTEGER(0/1)로 유지.

### 3.3 "실제 키 없이" 로컬 테스트하는 전략

- 공급자 모듈이 환경변수 누락 시 import 되지 않도록 lazy 초기화. 테스트는
  `provider.exchange_and_verify` 를 몽키패치해서 결정적 ID 를 주입.
- `TESTING=true` 일 때 `authorize_url` 이 공급자 대신 로컬 `/v1/auth/_fake/{provider}`
  로 돌아가는 mock endpoint 를 열 수 있으나, **운영 빌드에서 반드시 off**.
  (fail-closed 를 강조하기 위해 ENV allowlist 로만 켜지게.)
- 실공급자 E2E(사용자가 실제 Google 계정으로 클릭)는 Windows 로컬에서
  `localhost:8765` 가 아닌 **loopback redirect** 또는 개인 도메인이 필요.
  Google 은 http://localhost 를 web client type 에서 리다이렉트로 허용하므로
  `http://localhost:8765/v1/auth/google/callback` 등록으로 가능. Kakao 는
  http://localhost 도 등록해야 하고 포트/경로가 정확히 일치해야 함.

---

## 4. 변경되어야 할 구체 파일/경로/테스트

> **이번 작업에서는 쓰지 않는다.** 아래는 이후 코딩 태스크 승인 시 손댈 지점
> 목록이다.

- 신규
  - `app/auth/__init__.py` (현 `app/auth.py` 를 패키지로 리팩터, 하위 호환
    유지)
  - `app/auth/session.py` – `issue_session`, `revoke_session`,
    `require_user`(쿠키+Bearer 양쪽).
  - `app/auth/providers/__init__.py`, `google.py`, `kakao.py`,
    `base.py`(ProviderIdentity dataclass, verify contract).
  - `app/auth/routes.py` – /v1/auth/* FastAPI router, `app/main.py` 에서
    `include_router`.
  - `app/config.py` – 환경변수 로딩 + enabled providers 집합.
  - `tests/test_auth_providers.py` – 공급자 검증 유닛.
  - `tests/test_auth_flow.py` – /v1/auth/{p}/login, /callback, /logout,
    providers 리스트, link flow.
  - `web/assets/auth.js` 또는 `app.js` 섹션 – 로그인 버튼 + /v1/auth/providers
    조회.
- 변경
  - `app/db.py` – `user_identities` 테이블 추가, `sessions` 컬럼 확장,
    `_migrate_*_columns` 같은 idempotent 마이그레이터 추가(현 패턴 그대로).
  - `app/auth.py` – 쿠키 기반 require_user, DEMO_MODE 가드 축소.
  - `app/main.py` – /v1/auth/demo 유지하되 DEMO_MODE 외 비활성, /v1/auth
    router mount, startup 에서 enabled providers 로깅.
  - `app/schemas.py` – `ProvidersOut`, `LoginStartOut`, `OnboardingIn`
    (닉네임/팀/생일 수집) 등.
  - `web/index.html` – 초기 진입 시 로그인 섹션. `app.js` – 토큰 로직을 쿠키
    기반으로 전환, 데모 가입 분기.
- 테스트
  - 기존 `tests/test_api.py` 중 토큰 자동발급 전제 경로를 현 데모 플래그 분기로
    유지. 신규 소셜 테스트는 모두 공급자 몽키패치로 돌림(네트워크 호출 없음).
  - 실공급자 통합 테스트는 **별도 디렉토리 `tests/integration_live/`** 로 분리,
    `pytest -m live` 로만 실행. CI 기본 수트에 포함 금지.

---

## 5. 데이터 모델 마이그레이션 노트

- SQLite 이므로 FK enforcement 는 PRAGMA 로 켜져있지 않을 가능성. 가능하면
  엔진 생성 시 `PRAGMA foreign_keys=ON` 이벤트 리스너 추가(별건).
- `user_identities` 는 `user_id` 로 users 참조. ON DELETE CASCADE 는 DELETE
  /v1/me 경로에서 명시적 삭제로 처리(현 코드 스타일 유지).
- `sessions` 변경: 평문 `token` 컬럼 유지 + 신규 `token_hash`. 신 세션은
  `token_hash` 만 채우고 서버가 쿠키/헤더로 받은 값을 SHA-256 해시해서 매칭.
  기존 평문 토큰은 1주일 내 만료 처리(revoked_at 일괄 세팅).
- 컬럼 추가는 전부 `ALTER TABLE ... ADD COLUMN ... DEFAULT ...` 로 idempotent
  (`app/db.py:133` 패턴 재사용).

---

## 6. 실패/오설정 시 폐쇄(fail-closed) 규칙

- 환경변수 하나라도 누락된 공급자는 라우트가 **503 Service Unavailable** 반환,
  `/v1/auth/providers` 응답에서도 제외.
- Google/Kakao 디스커버리/ JWKS 조회 실패시 재시도 1회 뒤 503. 캐시만료 시 이전
  키로 fallback 하지 **않음**.
- OAuth state 미스매치, PKCE 검증 실패, nonce 불일치 → 400 + 세션 즉시 폐기.
- 공급자 이메일이 unverified 로 오고 기존 identity 가 없으면 → 기존 유저와
  병합하지 않는다(§2.2).

---

## 7. iOS 네이티브로 넘어갈 때 체크리스트 (요약)

- Google: 네이티브 iOS **Client ID 별도 생성**(URL scheme = reversed client
  ID). 네이티브는 **client secret 없음**. 서버는 네이티브가 넘겨준 ID 토큰을
  동일 JWKS 로 검증하되 `aud` 는 네이티브 Client ID. 공식 문서
  https://developers.google.com/identity/sign-in/ios/start-integrating.
- Kakao: iOS 용 **Native App Key** 별도, 플랫폼 탭에서 Bundle ID 등록. 서버
  검증은 REST 로 받은 access_token 으로 `/v1/user/me` 호출 또는 OIDC 토큰 검증.
  REST Secret 은 백엔드가 wire 로 받는 값에만 사용.
- Apple: Services ID(웹) vs App ID(iOS) 는 **다른 식별자**. 서버는 Team ID,
  Key ID, p8 비밀키로 client_secret JWT 를 만들어 Apple 토큰 교환/해지. 처음
  부터 서버 전용(p8은 절대 클라이언트 번들에 포함 금지).

---

## 8. 한 줄 결론

> 이번 라운드는 **웹 Google + Kakao 두 공급자 추가 + 세션 쿠키 전환 + identity
> 테이블 도입** 범위로 가는 것이 과하지도 부족하지도 않다. Apple 과 iOS 네이티브
> 는 "지금 결정하지 않는" 것이 안전하지만, 데이터 모델은 미리 열어둔다.

**REVIEW_READY_FOR_CODEX**

변경된 경로:
- `docs/social-auth-review.md` (신규, 본 문서)
- `docs/social-auth-setup.md` (신규, 사용자용 한국어 콘솔 가이드)

권장 다음 코딩 태스크 (사용자 승인 후):
1. `user_identities` 테이블 + `sessions` 컬럼 확장 마이그레이션 + 기존 테스트
   호환 유지.
2. `app/auth/providers/{base,google,kakao}.py` + `/v1/auth/providers`,
   `/v1/auth/{p}/{login,callback}`, 쿠키 세션 + CSRF 가드.
3. 프론트 `web/assets/app.js` 토큰 저장소를 쿠키로 전환, 로그인 UI 추가.
4. 공급자 몽키패치 기반 단위/통합 테스트. 실 E2E 는 live 마크로 분리.
5. (향후 별도 PR) Apple + iOS 네이티브.
