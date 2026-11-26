# 소셜 로그인 개발자 콘솔 작업 가이드 (한국어)

대상: 사용자 본인. 작성: 2026-11-26 (2026-11-26 Codex 피드백 반영 개정).
이번 마일스톤은 **Google 로그인만** 구현한다. Kakao / Apple 은 설계만 열어둔
상태이며 콘솔 작업은 미룬다 (별도 승인 뒤). 아키텍처 의도와 트레이드오프는
`docs/social-auth-review.md`, 실제 구현 결과는
`docs/google-login-implementation.md` 를 참고하자.

> **Codex 피드백 반영 (중요)**
> - Google 쪽은 **Client Secret 을 쓰지 않는다**. 이 구현은 Google Identity
>   Services(GIS) 의 **JavaScript ID-token 콜백** 플로우 (`ux_mode: "popup"`,
>   브라우저가 받은 ID 토큰을 서버가 검증) 를 사용한다. 서버가 authorization
>   code 를 Google 에 교환하지 않으므로 **client secret / redirect URI 둘 다
>   필요하지 않다.**
> - 따라서 `.env` 에 넣는 공개값은 **`GOOGLE_WEB_CLIENT_ID` 하나뿐**이다.
>   `GOOGLE_WEB_CLIENT_SECRET` 은 **발급받지도 말고 서버에 넣지도 말라.** 이미
>   발급된 비밀값이 유출됐다면 콘솔에서 **회전(rotate) / 삭제** 하자.
> - 콘솔의 **승인된 JavaScript 원본(Authorized JavaScript origins)** 은 반드시
>   실제 서버가 동작하는 오리진과 **정확히 일치**해야 한다. 이 레포는 기본
>   `APP_ORIGIN=http://localhost:8765` 에서 돈다. 콘솔에 `https://localhost` 만
>   등록돼 있으면 **동작하지 않는다** (HTTPS 서버가 로컬에 떠 있지 않기 때문).
>   `http://localhost` 와 `http://localhost:8765` 를 모두 등록하라.
> - 로컬 HTTPS/배포/클라우드 전환은 이번 마일스톤 범위가 **아니다**.

> 보안 원칙 (반드시 지킬 것)
> - **비밀값(Secret, Client Secret, Kakao REST Secret, Apple p8 파일)은 채팅/
>   Git/스크린샷 어디에도 붙여넣지 않는다.** 로컬 `.env` 파일(gitignore) 또는
>   서버 비밀 저장소에만 둔다.
> - 코드가 실제로 쓸 **콜백(redirect) URL 은 라우트가 구현된 뒤에 확정**된다.
>   지금 콘솔에 입력하는 값은 "임시 등록용" 이고, 구현 후 정식 경로로 반드시
>   교정한다. 아래 표의 "확정 전/후" 열 참고.
> - **사용자 액세스 토큰을 콘솔에서 수동 발급하지 않는다.** Kakao 콘솔에 "토큰
>   발급" 버튼이 있지만, 그 토큰은 테스트 디버깅용이고 서비스가 쓰는 토큰은 OAuth
>   플로우가 알아서 받아온다.
> - **Kakao Admin Key 는 요구하지 않는다.** 로그인에 필요하지 않고, 노출되면
>   피해가 매우 크다.

---

## 0. 가장 먼저 — Bundle ID(앱 식별자) 임시 결정

현재 iOS 네이티브 앱은 **아직 만들어지지 않았다.** 하지만 Kakao/Apple 콘솔은
Bundle ID 를 "등록" 해 둬야 나중에 iOS 가 붙는다. **임시(provisional) Bundle
ID** 라는 사실을 콘솔 등록 메모에 적어두고, 네이티브 프로젝트가 생길 때 바꿀지
확정할지 결정하자.

- 추천 임시 값: `ai.maihub.inningmate` (역도메인 표기, 사용자 이메일 `@maihub.ai`
  기반). iOS 프로젝트가 생길 때 변경 가능.
- **지금 앱스토어/프로비저닝에 등록된 값이 아니다.** Apple Developer 멤버십이
  있어야 App ID 로 승격된다.

---

## 1. Google — 웹 로그인용 자격증명 (지금 필요)

### 1.1 콘솔 경로

1. https://console.cloud.google.com/ 로그인.
2. 상단 프로젝트 선택 드롭다운 → "새 프로젝트" 또는 기존 프로젝트 선택.
   프로젝트 이름 예: `inningmate-prod` / `inningmate-dev` 두 개를 분리 권장.
3. 좌측 햄버거 메뉴 → **API 및 서비스 → OAuth 동의 화면**
   - User Type: **외부(External)** 선택, 생성.
   - 앱 이름: `이닝메이트 (INNINGMATE)`.
   - 사용자 지원 이메일: `developer@example.com`.
   - 앱 로고: 생략 가능(선택).
   - 승인된 도메인: 운영 도메인이 아직 없으면 **비워두고 "테스트 모드" 유지**.
   - 범위(Scope): `openid`, `email`, `profile` 만 추가.
   - 테스트 사용자: 본인 Google 계정 등록. 테스트 모드에서는 이 계정만 로그인
     가능.
4. 좌측 **API 및 서비스 → 사용자 인증 정보(Credentials)** → "사용자 인증 정보
   만들기" → **OAuth 클라이언트 ID**.
   - 애플리케이션 유형: **웹 애플리케이션**.
   - 이름: `inningmate-web-dev`.
   - **승인된 JavaScript 원본**: 지금 서버가 도는 오리진을 전부 등록.
     - `http://localhost`
     - `http://localhost:8765`  ← 실제 서버 포트
     - `https://localhost` 은 로컬 HTTPS 리버스 프록시가 없는 한 **등록해도
       동작하지 않는다.** 이번 마일스톤은 HTTPS 를 셋업하지 않는다.
   - **승인된 리다이렉션 URI**: 이번 플로우는 서버 리다이렉트를 쓰지 않으므로
     **입력하지 않아도 된다.** 콘솔은 리다이렉트 URI 가 비어 있어도 Web client
     를 만들어 준다 (GIS JS 콜백 전용).
5. "만들기" → **클라이언트 ID** 가 표시된다.
   - **클라이언트 ID만** 로컬 `.env` 파일(gitignore) 에 `GOOGLE_WEB_CLIENT_ID=...`
     로 넣는다. 공개해도 되는 값이지만, `.env` 는 어떤 경우에도 커밋하지 않는다.
   - **클라이언트 보안 비밀번호(Client Secret) 는 이 플로우에서 사용하지 않는다.**
     이미 받았다면 콘솔에서 **회전/삭제** 하고, 서버/채팅/스크린샷/깃 어디에도
     붙여넣지 말자.

### 1.2 iOS 네이티브용 Client ID (지금은 발급만 해 둘 수도, 뒤로 미뤄도 됨)

iOS 네이티브 앱이 생기면 **별도의** OAuth 클라이언트 ID(유형: iOS)를 만들어야
한다.

- Credentials → 만들기 → **OAuth 클라이언트 ID → iOS**.
- Bundle ID: §0 에서 정한 임시값(예: `ai.maihub.inningmate`).
- **iOS 네이티브는 Client Secret 이 없다.** Reversed Client ID 를 URL scheme 으로
  Info.plist 에 넣는 방식. 아직 네이티브 앱이 없으므로 발급을 **뒤로 미뤄도
  된다.**

출처:
- https://developers.google.com/identity/sign-in/ios/start-integrating
- https://developers.google.com/identity/gsi/web/guides/verify-google-id-token

---

## 2. Kakao — 로그인용 자격증명 (지금 필요)

### 2.1 콘솔 경로

1. https://developers.kakao.com/ 로그인 (카카오 계정). "내 애플리케이션" → "애
   플리케이션 추가하기".
2. 앱 이름: `이닝메이트`, 회사명: `MaiHub` (또는 본인 명의).
3. 생성 후 좌측 메뉴 트리:
   - **앱 설정 → 요약 정보**: 앱 ID / REST API 키 / JavaScript 키 / Admin 키가
     한 페이지에 보인다. **Admin 키는 이번에 안 쓴다.**
   - **앱 설정 → 플랫폼 → Web 플랫폼 등록**: 사이트 도메인에 `http://localhost:8765`
     를 추가. 운영 도메인이 정해지면 추가 등록.
   - (뒤로 미뤄도 되는 항목) **플랫폼 → iOS 플랫폼 등록**: 번들 ID 에 §0 의 임시
     값. 네이티브 앱이 생길 때까지 등록하지 않아도 무방.
4. **제품 설정 → 카카오 로그인**
   - 상단에 "**활성화 설정**" 토글을 **ON**.
   - "Redirect URI 등록":
     - 확정 전: `http://localhost:8765/v1/auth/kakao/callback`
     - 확정 후: 구현 시 Claude 가 알려주는 경로로 교정.
   - OpenID Connect 사용: **활성화 권장** (서버 ID 토큰 검증 가능, 선택).
5. **제품 설정 → 카카오 로그인 → 동의 항목**
   - 닉네임: 필수 동의로 변경.
   - 이메일: **선택 동의** (사용자가 거부할 수 있음을 전제).
   - 생년월일/연령대 등 추가 항목은 **요청하지 않음** (우리는 자가 선언 생년을
     받는다).
6. **보안(Client Secret)**: 좌측 "카카오 로그인 → 보안" 메뉴.
   - "Client Secret 코드" 가 자동 생성되어 있을 수 있다(최근 콘솔 기본). 없으면
     "코드 생성".
   - "Client Secret 사용 설정" 을 **사용함(ON)** 으로 바꾼다.
   - 공식 문서(https://developers.kakao.com/docs/ko/kakaologin/prerequisite)
     기준으로 REST 키는 Secret 이 ON 이어야 운영에 안전하다.

### 2.2 `.env` 에 넣을 값

| 콘솔 위치 | 환경변수 | 민감도 |
| --- | --- | --- |
| 앱 설정 → 요약 정보 → REST API 키 | `KAKAO_REST_KEY` | 공개 가능 (키이지만 Secret 없으면 무의미) |
| 카카오 로그인 → 보안 → Client Secret | `KAKAO_REST_CLIENT_SECRET` | **민감 비밀** |
| 카카오 로그인 → Redirect URI | `KAKAO_REDIRECT_URI` | 공개 가능 |
| (뒤로) 요약 정보 → Native App Key | `KAKAO_NATIVE_APP_KEY` | 공개(네이티브 번들 내재), iOS 생길 때 |

Admin 키는 **발급받지도 말고**, 콘솔에서 복사하지도 말자.

출처: https://developers.kakao.com/docs/ko/kakaologin/prerequisite

---

## 3. Apple — 현재는 **설계 수용만**, 콘솔 작업은 미룸

이유:
- iOS 네이티브 앱 자체가 아직 없다. Apple 리뷰 가이드라인 4.8 조항은 네이티브 앱
  이 다른 소셜 로그인을 "제공" 할 때 발동한다 (출처:
  https://developer.apple.com/app-store/review/guidelines/#login-services). 모든
  iOS 앱에 Apple 로그인이 보편적으로 강제되는 것은 아니다.
- Apple Developer Program 멤버십($99/년) 가입이 필요.
- Services ID / p8 키 / Team ID / Key ID 발급은 서버 구현이 가능해진 뒤로 미뤄도
  이 프로토타입의 어떤 것도 지연시키지 않는다.

**iOS 네이티브 작업이 승인되는 시점에 아래를 한다:**

1. https://developer.apple.com/account → Certificates, Identifiers & Profiles
   - **Identifiers → App IDs**: 새 App ID 생성, Bundle ID = §0 값. "Sign in with
     Apple" capability 체크.
   - **Identifiers → Services IDs** (웹 Sign-in 쓸 때만): 별도 Services ID 생성,
     primary App ID 로 위 App ID 지정. Return URLs 에 웹 콜백 등록.
   - **Keys**: 새 Key 생성, Sign in with Apple 체크. 생성되는 `.p8` 파일은
     **한 번만 다운로드 가능**, 안전하게 서버 비밀 저장소에 보관. Key ID 를 기록.
   - **Membership** 페이지에서 **Team ID** 복사.
2. 서버에 넣을 값 (환경변수, `.env`):
   - `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY_PATH` (p8 파일 경로),
     `APPLE_CLIENT_ID` (Services ID 또는 App ID), `APPLE_REDIRECT_URI`.
   - p8 파일 내용은 **환경변수에 통째로 넣지 말고** 별도 비밀 파일로. gitignore
     필수.

출처:
- https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/
- https://developer.apple.com/help/account/capabilities/create-a-sign-in-with-apple-private-key/

---

## 4. 자격증명 요약 표

| 공급자 | 콘솔 항목 | 환경변수 이름 (제안) | 민감도 | 지금 필요? | 비고 |
| --- | --- | --- | --- | --- | --- |
| Google | OAuth Client ID (Web) | `GOOGLE_WEB_CLIENT_ID` | 공개 가능 | **예** | 라우트 구현 후 콜백 URL 확정 교체 |
| Google | OAuth Client Secret (Web) | — | — | **아니오 (쓰지 않음)** | GIS JS ID-token 플로우는 secret 불필요 |
| Google | OAuth Client ID (iOS) | `GOOGLE_IOS_CLIENT_ID` | 공개 (번들 내재) | 아니오 | 네이티브 앱 생성 후 |
| Kakao | REST API 키 | `KAKAO_REST_KEY` | 공개 가능 | **예** | Secret 필수 사용 |
| Kakao | REST Client Secret | `KAKAO_REST_CLIENT_SECRET` | **비밀** | **예** | 콘솔 "카카오 로그인 → 보안" |
| Kakao | Redirect URI | `KAKAO_REDIRECT_URI` | 공개 가능 | **예** | 라우트 구현 후 교정 |
| Kakao | Native App Key | `KAKAO_NATIVE_APP_KEY` | 공개 (번들 내재) | 아니오 | 네이티브 앱 생성 후 |
| Kakao | Admin Key | — | **발급/사용 금지** | 아니오 | 로그인에 불필요 |
| Apple | Services ID / App ID | `APPLE_CLIENT_ID` | 공개 가능 | 아니오 | iOS 네이티브 때 |
| Apple | Team ID | `APPLE_TEAM_ID` | 공개 가능 | 아니오 | iOS 네이티브 때 |
| Apple | Key ID | `APPLE_KEY_ID` | 공개 가능 | 아니오 | iOS 네이티브 때 |
| Apple | .p8 Private Key | `APPLE_PRIVATE_KEY_PATH` → 파일 | **비밀** | 아니오 | 다운로드 1회, 서버 비밀 저장소 |

---

## 5. 사용자 액세스 토큰에 대하여

- Kakao/Google 콘솔에는 "토큰 발급" 또는 "테스트 로그인" 버튼이 있다. 이것은
  **디버깅용**이고, 운영 로그인은 OAuth 플로우가 자동으로 받아오므로 **콘솔에서
  수동 발급해서 전달할 필요가 없다.**
- 운영 로그인은 다음 흐름으로 동작한다 (구현 후):
  1. 사용자가 브라우저에서 "Google 로 로그인" 클릭 →
  2. 서버 `/v1/auth/google/login` 이 state/PKCE/nonce 를 심은 URL 로 리다이렉트 →
  3. Google 인증 화면에서 사용자 승인 →
  4. 콜백 `/v1/auth/google/callback` 에서 서버가 code 를 토큰으로 교환, ID 토큰을
     검증, 세션 쿠키 발급.
- 사용자는 비밀번호/코드를 서버에 직접 넣지 않는다.

---

## 6. 사용자가 지금 할 일 요약

1. §1.1 Google 콘솔에서 **Web 애플리케이션 OAuth 클라이언트** 를 만든다.
   - 승인된 리다이렉션 URI 는 "임시"로 `http://localhost:8765/v1/auth/google/callback`
     등록. (구현 후 Claude 가 최종 경로를 확인해 교정 요청)
2. §2.1 Kakao 콘솔에서 앱을 만들고 **카카오 로그인 활성화 + Web 플랫폼 등록 +
   Redirect URI 등록 + Client Secret 사용 설정 + OIDC 사용 설정(권장)** 을
   끝낸다.
3. 발급된 값을 사용자 로컬 `.env` 파일(저장 위치 예: `D:/moon_claude/.env`,
   `.gitignore` 에 포함 확인)에 §4 표의 환경변수 이름으로 넣는다.
4. **비밀값(Client Secret, Kakao REST Client Secret)을 Claude/Codex 에게 채팅으로
   보내지 않는다.** 서버 코드가 `os.environ` 으로 읽는 구조로 짜놓고, 코드만
   확인하면 된다.
5. Apple 과 iOS 네이티브 단계는 별도 승인 후.

---

## 7. 사용자 설정 중 아직 비어 있는 것 (Claude 가 코드에서 가정하지 못함)

- 운영 도메인(https 도메인) 확정 — 지금은 `localhost:8765`.
- Apple Developer 멤버십 가입 여부.
- iOS 네이티브 번들 ID 확정(§0 임시값을 그대로 쓸지 변경할지).
- 운영 DB 교체 계획(현재 SQLite). OIDC JWKS 캐시는 DB 와 독립이지만, 만료 세션
  정리 작업자는 Postgres 이후 고려.

---

## 8. 참고 공식 문서

- Google iOS 통합: https://developers.google.com/identity/sign-in/ios/start-integrating
- Google ID 토큰 검증: https://developers.google.com/identity/gsi/web/guides/verify-google-id-token
- Kakao 로그인 사전 준비: https://developers.kakao.com/docs/ko/kakaologin/prerequisite
- Apple App Review 4.8: https://developer.apple.com/app-store/review/guidelines/#login-services
- Apple Sign in with Apple (웹 설정): https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/
- Apple p8 키 생성: https://developer.apple.com/help/account/capabilities/create-a-sign-in-with-apple-private-key/
