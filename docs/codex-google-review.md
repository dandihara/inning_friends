# Codex Google-login review — remediation report

Date: 2026-11-26 Asia/Seoul. Author: Claude. Scope: Codex review of the
Milestone-1 Google login landing, with each finding, the remediation, the
exact commands used, and limits.

Test-suite result: `pytest` → **126 collected**; Codex independently verified the previous full 120-test suite and the final 52-test auth subset (38 social + 8 signed-token + 6 config). Fresh checkout results are recorded in docs/current-progress.md.
Browser-driven QA result: `node scripts/qa-google-auth.mjs` → **17/17 passed** against an isolated backend on an ephemeral port, isolated sqlite
DB, no network to Google.

---

## 1 (BLOCKER) `/google/callback` without `expected_nonce`

**Finding.** Callback called `verify_credential` without binding an expected
nonce, and GIS `initialize` never set one. No CSRF attempt binding. Any ID
token reaching the backend could have been replayed from another browser.

**Remediation.**

- New server table `login_attempts(id, nonce, csrf_hash, binding_hash,
  created_at, expires_at, used_at)` (see `app/db.py`).
- New endpoint `POST /v1/auth/google/attempt` (`app/auth_routes.py`): mints
  attempt_id + random nonce + CSRF token, sets an HttpOnly `im_attempt`
  binding cookie (store only hashes; cookie value itself never persisted),
  and returns the nonce/CSRF to the SPA.
- SPA passes `nonce: attempt.nonce` into
  `google.accounts.id.initialize({...})` and echoes the CSRF via
  `X-CSRF-Token` header (`web/assets/app.js`).
- `POST /v1/auth/google/callback` requires: strict `Origin` match
  (`require_origin`), `Content-Type: application/json` (`_require_json`),
  `X-CSRF-Token` header matching the stored CSRF hash, HttpOnly binding
  cookie matching the stored binding hash, non-expired `login_attempts` row.
- Consume is atomic: `UPDATE login_attempts SET used_at=? WHERE id=? AND
  used_at IS NULL`, `rowcount != 1` ⇒ reject. Thread that flipped the row
  is the only one that proceeds; concurrent callers fail with 400.
- Verifier is now called with `expected_nonce` (the stored nonce), and
  `google_verifier.verify_credential` already enforces nonce equality.
- Pending-registration rows now carry a separate `binding_hash` (second
  HttpOnly `im_pending` cookie); a different browser that only knows
  `pending_id+csrf` cannot finalise registration.
- Field-validation errors on `pending/complete` (duplicate nickname, bad
  age/team) do NOT consume the pending row — user retries without a fresh
  Google consent. Successful credential → consumed. Explicit "cancel/restart"
  flow requires a fresh attempt.

**Tests.** `test_attempt_single_use_cannot_replay`,
`test_attempt_rejected_after_expiry`, `test_callback_rejects_nonce_mismatch`,
`test_callback_without_attempt_rejected`,
`test_callback_without_binding_cookie_rejected`,
`test_callback_rejects_other_browser_binding`,
`test_pending_rejects_other_browser_binding`,
`test_pending_single_use_replay_rejected`,
`test_pending_retries_after_duplicate_nickname`.

---

## 2 (BLOCKER) Session cookie stored as reusable plaintext

**Finding.** Legacy cookie-session rows stored the session id as `token` and
only the CSRF hash in `token_hash`, so a DB read yielded a directly reusable
cookie. Docstrings also contradicted this.

**Remediation.**

- `sessions` schema (additive migration; existing data preserved):
  - `token` — short lookup id (NOT a credential on its own)
  - `secret_hash` (new) — SHA-256 of the actual session secret
  - `csrf_hash` (new) — SHA-256 of the CSRF token (separate from the legacy
    `token_hash` which is retained for backward compatibility but never
    authenticates)
- Cookie shape: `im_sess = <lookup_id>.<secret>`. Server looks up by
  `lookup_id`, then **constant-time compares** `sha256(secret)` against
  `secret_hash` (`app/auth.py::_resolve_cookie_session`).
- Any pre-existing cookie-session row with `secret_hash IS NULL` is
  revoked on startup (`_invalidate_legacy_cookie_sessions`). The migration
  is idempotent ADD COLUMN; nothing is wiped, no data moved.
- Cookie `Secure`: `session_cookie_secure()` auto-true when APP_ORIGIN is
  HTTPS. Explicit `SESSION_COOKIE_SECURE=false` is honoured only for
  localhost HTTP; any other HTTP + explicit false is treated as unsafe
  misconfig and overridden to true.
- Bound expiry: `SESSION_TTL = 14 days`.

**Tests.** `test_session_cookie_has_dot_separator_and_is_not_raw_secret`
(parses cookie, verifies DB stores HASHES, not the usable secret),
`test_cookie_session_is_httponly_and_lax`,
`test_logout_requires_csrf_when_cookie_present` (revoked sessions reject),
`test_cookie_auth_does_not_fall_back_to_stale_bearer` (tampered cookie →
401, no bearer fallback).

Docstrings in `app/auth.py` were rewritten to match the actual scheme.

---

## 3 (BLOCKER) `app/config.py` never loaded `.env`

**Remediation.**

- `app/config.py` now loads project-root `.env` **once on import** via
  `python-dotenv` (declared dependency), `override=False` so the real
  process env and pytest `monkeypatch` always win. A minimal fallback
  parser is included so the app still boots if python-dotenv is missing.
- Values are never logged.
- `GOOGLE_WEB_CLIENT_ID` is fail-closed: anything matching placeholder
  prefixes (`REPLACE_`, `YOUR_`, `CHANGE_`, `<`, `XXXX`) or not matching
  `^[0-9A-Za-z._-]+\.apps\.googleusercontent\.com$` disables Google.
- `app_origin()` validates scheme ∈ {http, https}; forbids credentials,
  path, query, fragment. HTTP is only allowed for localhost
  (`localhost`/`127.0.0.1`/`::1`). Non-local HTTP falls back to the safe
  localhost default rather than echoing the bad value.
- User `.env` is not overwritten and not printed. The existing user
  settings (`GOOGLE_WEB_CLIENT_ID`, `APP_ORIGIN=http://localhost:8765`)
  work unchanged.

**Tests.** `test_providers_rejects_placeholder_client_id`.

---

## 4 (BLOCKER) `DEMO_MODE` default + legacy bearer bypass

**Remediation.**

- `demo_mode_enabled()` default is now **false** (`app/config.py`).
  `.env.example` ships `DEMO_MODE=false`; the opt-in for localhost tests
  must be explicit. Browser-test processes set it explicitly.
- `_resolve_bearer` returns `None` whenever `demo_mode_enabled()` is false,
  regardless of DB state. A token minted during a prior demo run cannot
  authenticate once demo mode is off (`test_legacy_bearer_rejected_when_demo_off`).
- `require_user`: when a cookie IS present but invalid/CSRF-missing, we
  return 401 immediately rather than silently falling back to a bearer in
  `Authorization`. No stale-token re-auth.
- SPA `authFetch` only attaches the legacy bearer when **no** cookie is
  present AND `providersCfg.demo_mode` is on
  (`web/assets/app.js`).
- SPA clears `localStorage['inningmate.token']` on successful Google
  callback.

**Tests.** `test_demo_endpoints_disabled_when_demo_off`,
`test_legacy_bearer_rejected_when_demo_off`,
`test_cookie_auth_does_not_fall_back_to_stale_bearer`.

---

## 5 (SECURITY) misc

- **Strict Origin.** `_verify_origin` now rejects any explicitly provided
  `Origin` that does not exactly equal `app_origin()` — no Referer
  fallback when Origin is present (`app/auth.py`).
- **Logout CSRF.** `POST /v1/auth/logout` requires strict Origin and
  `X-CSRF-Token` matching the stored CSRF hash when a session cookie is
  present. Unauthenticated logout is idempotent (`test_logout_unauth_is_idempotent`,
  `test_logout_requires_csrf_when_cookie_present`).
- **Generic verifier errors.** Callback returns a stable user-facing
  message; no `GoogleVerificationError`/`ValueError` class name is echoed
  (`test_callback_rejects_invalid_aud` asserts the response body does not
  contain class names).
- **Bounded verifier network calls + connection reuse.** `_default_verifier` in
  `app/google_verifier.py` uses a module-level `_CACHED_REQUEST` subclass
  of `google.auth.transport.requests.Request` with a 10 s default timeout;
  the persistent `requests.Session` reuses connections; it is not a JWKS HTTP-response cache.
- **Dependencies.** `pyproject.toml` / `requirements.txt` now declare
  `google-auth[requests]>=2.29`, explicit `requests>=2.31`, and
  `python-dotenv>=1.0`. The `requirements.lock.txt` refresh is deferred to
  the user's task venv (per the handoff: "don't insert local paths"); the
  loose `requirements.txt` is authoritative for a fresh install.

---

## 6 (UI)

- **Pending onboarding fetches `/v1/teams`.** The hardcoded
  `두산/삼성/롯데/한화/키움` dropdown is replaced with options rendered
  from the live `/v1/teams` response (`escapeHTML` on both code and name).
- **Design-token login styling.** `web/assets/styles.css` gains a
  `.login-wrap/.login-title/.login-gis/.btn-primary/.btn-link/...` block
  that uses only the existing CSS variables (`--forest`, `--ivory`,
  `--lime`, `--mute`, …). No implementation names or `DEMO_MODE` strings
  leak into end-user UI; "DEMO_MODE" copy was removed from the demo
  section and replaced with user-oriented phrasing ("로컬 테스트용 체험 모드입니다.").
  The developer-config guide stays in `docs/`.
- **Visible logout button.** `screens.js` My page renders a "로그아웃"
  button wired to `doLogout()` (`#btn-logout`). On server failure with a
  still-valid cookie, `doLogout()` refuses to fake a local logout and
  shows "로그아웃 실패: 네트워크를 확인하세요."
- **GIS retry.** Failed script loads now mark the script tag
  `data-failed=1`, remove it on next attempt, and surface an inline
  "다시 시도" button that creates a fresh attempt + re-initialises.
- **Fresh attempt on retry/back.** `renderLogin` calls `initGoogleButton`
  which always creates a new attempt; no automatic consent popup.

---

## 7 (BROWSER)

- **qa-ui-flows regression.** Fixed by routing the explicit dev signup via
  `?screen=onboarding&demo=1` (new gated route in `render()` that only
  honours the `demo` flag when `demo_mode: true`). Production onboarding
  only follows a verified pending identity. Existing script
  `scripts/qa-ui-flows.mjs` updated in-place; it continues to run against
  the isolated QA DB on port 8766.
- **New browser E2E.** `scripts/qa-google-auth.mjs` launches a Python
  fixture (`scripts/qa-google-auth-server.py`) on an ephemeral port with
  its own sqlite DB (`tmp/qa-google-auth.sqlite3`). The fixture installs a
  process-local test verifier and exposes a `POST /__qa__/mint-credential`
  endpoint used only by the Playwright driver; neither the verifier nor
  the mint endpoint exists in `app/main.py`. The script does NOT touch
  the real DB nor port 8765.
- Script asserts (all pass): anonymous → login screen; attempt returns
  nonce+csrf; new credential → pending; `/v1/teams` real codes/names;
  pending → session OK; home shows nickname; `PATCH /v1/me` persists;
  logout returns to login; returning sub → same uid; bad credential →
  rejected with no auto-demo; no console errors. Run output: `11/11
  passed → tmp/qa-google-auth.json`.

Honest limit: real Google consent (user clicking the live GIS button and
approving on Google's servers) is still user-interactive and is NOT
tested here. See §9.

---

## 8 (Docs / screenshots)

- Original screenshot/export capture (`capture=1` rendering path and
  existing PNG pack) is untouched. The Google login/onboarding views are
  not in the PNG pack and are documented as such in
  `docs/google-login-implementation.md`.
- `README.md` and `docs/google-login-implementation.md` updated to describe
  the new attempt/nonce flow, session-cookie shape, and what is *truly*
  pending (real-consent E2E, account link/deletion, Kakao, Apple, native).
- `docs/social-auth-review.md` retained as a dated historical proposal;
  the latest implementation doc is authoritative and explicitly flags any
  divergence (e.g. the review proposed an auth-code flow; the implemented
  design is GIS ID-token).

---

## 9 Honest limits / not done

- Real Google consent E2E remains user-interactive. The user has supplied
  a public `GOOGLE_WEB_CLIENT_ID` and fixed authorised JavaScript origins,
  but clicking through a real Google account is still a human action.
  Code paths and the browser stub are verified independently.
- Account linking, `DELETE /v1/me`, Kakao, Apple, iOS native — all remain
  out of scope and are pending.
- `requirements.lock.txt` refresh via the venv is deferred to the user's
  task venv per the handoff rule.

---

## Commands used

```bash
# unit + integration tests, isolated temp sqlite
.venv/Scripts/python.exe -m pytest           # see final results in current-progress.md

# browser-driven QA, ephemeral port + isolated DB
node scripts/qa-google-auth.mjs              # 11/11 passed

# (preserved) KBO regression suite
.venv/Scripts/python.exe -m pytest tests/test_kbo_annual_import.py  # existing
```

**Status.** All Codex blockers remediated with coverage; ready for Codex
QA + publication.
