# Google login browser QA — review notes (2026-11-26)

This note explains the rewrite of `scripts/qa-google-auth.mjs` +
`scripts/qa-google-auth-server.py` and documents the exact assertions, the
run results, and what this QA still cannot prove.

## What Codex's review said was wrong (and now fixed)

Codex's previous review correctly pointed out that the old browser QA
was not exercising the new SPA flow at all:

1. It manually `fetch`ed `/v1/auth/google/callback` and `/v1/auth/pending/complete`
   from the Node driver, skipping the real SPA DOM. The pending onboarding
   form was never rendered, so nothing proved the user could actually sign up.
2. It never proved the Google Identity Services `initialize()` call received
   the server nonce, because the GIS script was never loaded in the browser.
3. The "returning identity" test re-logged in by fetching `/v1/auth/google/callback`
   directly, then waited for `#btn-logout` on the `login` screen which does
   not have a logout button — a latent false-pass if the flow regressed.
4. Both runs shared `tmp/qa-google-auth.sqlite3` and deleted it at start,
   so concurrent runs would race.

The rewrite below drives the SPA through its real DOM and intercepts GIS
with a Playwright `route.fulfill` stub. No production code accepts fake
tokens — the verifier seam and `/__qa__/mint-credential` endpoint live
only inside the `scripts/qa-google-auth-server.py` fixture process.

## How GIS is stubbed

- Playwright `context.route(/^https:\/\/accounts\.google\.com\/.*/)` intercepts
  every request to `accounts.google.com`.
- Only `https://accounts.google.com/gsi/client` is fulfilled; it is served a
  tiny inline stub that installs `window.google.accounts.id` with real
  `initialize()` / `renderButton()` / `disableAutoSelect()` / `cancel()` /
  `prompt()` methods.
- `initialize(opts)` captures `{client_id, callback, nonce, ...}` into
  `window.__qaGis.state.init`.
- `renderButton(el, _)` paints a real `<button data-qa-gis="1">` into `el`.
- `window.__qaGis.triggerMint(claims)` mints a fixture credential from the
  server using the captured nonce, then invokes the captured callback with
  `{credential}` — exactly what a real Google button click would do.
- `window.__qaGis.triggerRaw(cred)` invokes the callback with any string
  (used to feed the bad-credential test).
- Every other request to `accounts.google.com` is `route.abort()`ed and
  recorded as a violation. The test asserts the violation list is empty.

The fixture token is minted ONLY inside the Node-driven browser session;
the credential string never leaves that process.

## The driven DOM flow

| # | Step | Assertion |
| - | ---- | --------- |
| 1 | `GET /` anonymous | `.screen[data-screen="login"]` + `[data-qa-gis="1"]` button rendered |
| 2 | Inspect GIS stub state | `initialize()` was called with a non-empty `nonce` and `renderButton()` painted ≥ 1 button |
| 3 | `triggerMint({sub: qa-sub-1, …})` | SPA transitions to `.screen[data-screen="onboarding"]` (real pending form) |
| 4 | `fetch /v1/teams` + read `#ob-team option`s | DOM options match the API response code+name verbatim |
| 5 | Select 삼성 (non-KIA/NC), fill nickname + birthdate | — |
| 6 | Click real `#btn-pending-complete` | Land on `.screen[data-screen="home"]`; body text includes the chosen nickname |
| 7 | `page.reload()` | `/v1/me` still returns the same uid (cookie persisted) |
| 8 | Navigate to `my`, `selectOption('#my-privacy', 'private')` | `/v1/me` eventually returns `privacy: "private"` (poll ≤5s) |
| 9 | Click visible `#btn-logout` | Back on login screen; `/v1/me` returns 401 |
| 10 | `triggerMint` same sub | `/v1/me` returns the same uid again (returning user, no onboarding) |
| 11 | Logout again, then `triggerRaw("not-a-real-jwt")` | `#btn-google-retry` ("다시 시도") visible, `/v1/me` 401, still on login screen (no auto-demo) |
| 12 | Click `#btn-google-retry` | GIS stub's captured nonce changes — proves `initGoogleButton` reinitialized with a fresh attempt |
| 13 | `triggerMint` same sub | `/v1/me` returns same uid |
| 14 | Final tally | No `accounts.google.com` violations; no uncaught page errors |

The Node driver only calls `/v1/teams`, `/v1/me`, and the fixture
`/__qa__/mint-credential`. It never calls `/v1/auth/google/callback` or
`/v1/auth/pending/complete` — those are exercised through the SPA.

## Application changes in `web/assets/app.js`

Codex also flagged that after a failed credential or network error,
`currentAttempt` becomes `null` but the GIS button remains bound to the
old nonce forever. Fixes:

- New `showLoginRetry(text)` renders the error line **plus** a `#btn-google-retry`
  button. Clicking it calls `initGoogleButton(currentClientId)` which (a)
  clears `currentAttempt` first (so a stale click can't reuse an old nonce),
  (b) creates a fresh attempt via `POST /v1/auth/google/attempt`, and (c)
  calls `google.accounts.id.initialize(...)` with the new nonce and
  `renderButton` again. This does NOT trigger any automatic consent (no
  `prompt()` call) — a click on the Google button is still required.
- `onGoogleCredential` now:
  - Guards against concurrent/duplicate submissions via an `authBusy` flag
    cleared in `finally`.
  - Consumes `currentAttempt` **before** the network call so a slow/duplicate
    callback cannot reuse it.
  - Routes every failure path (no attempt / network error / non-2xx /
    unexpected status) through `showLoginRetry(...)` so the user always has
    a visible way forward.
- `initGoogleButton` remembers `currentClientId`, defensively wraps the
  `initialize/renderButton` calls in try/catch, and clears any prior
  attempt before loading GIS — so a failed loader cannot be retried
  against a half-set state.
- The pending onboarding `#btn-pending-complete` handler now disables the
  button during the async POST, restores it in `finally`, and shows a
  network error if the fetch itself throws. Prevents accidental double
  submissions.

Styling: all new UI uses the existing `.btn-link` + `#login-msg`
containers — no new CSS classes.

## Application changes in `scripts/qa-google-auth-server.py`

Unchanged: the server already reads `INNINGMATE_DB` from the environment,
so the per-run DB isolation is driven entirely from the Node side.

## Fixture isolation in `scripts/qa-google-auth.mjs`

- The run uses `fs.mkdtempSync(tmp/qa-google-auth-*)` for both the
  per-run sqlite DB (`<runDir>/db.sqlite3`) and the per-run JSON report
  (`<runDir>/report.json`). The shared `tmp/qa-google-auth.sqlite3` path
  is no longer touched; concurrent runs cannot race.
- `tmp/qa-google-auth.json` is still written as a "latest" summary for
  developer convenience.
- `cleanup()` only kills the child server process it spawned (by PID
  match) and only removes its own `runDir`. It does not touch port 8765,
  the real DB at `data/inningmate.sqlite3`, or any other process.
- The backend is launched on an OS-assigned ephemeral port (`pickPort`),
  with `DEMO_MODE=false` and `GOOGLE_WEB_CLIENT_ID=qa-client.*` set in the
  spawn env.
- `waitHealth` polls `/v1/auth/providers` for up to 20s with 200ms sleeps.
- `page.setDefaultTimeout(10_000)`; every `waitForSelector`/`waitForFunction`
  has an explicit bound.

## Separation from the signed-token unit tests

The real RSA signature / expiry / issuer / audience / nonce checks are
covered by `tests/test_google_token_signatures.py` (eight tests, owned by
Codex). This browser QA deliberately does NOT re-verify cryptographic
properties of the token; it installs a verifier seam that accepts
fixture-minted HMAC tokens so the test can focus on the SPA attempt /
pending / onboarding / session / CSRF / retry flows end-to-end.

## Run results

```
PASS anonymous login screen shows stubbed Google button
PASS GIS initialize() received nonce + renderButton drew button
PASS click stub Google button routes SPA to pending onboarding
PASS teams endpoint returns 10 teams
PASS every /v1/teams option (code+name) is rendered verbatim in #ob-team
PASS picking Samsung/Doosan team 삼성
PASS real #btn-pending-complete click lands on home
PASS home shows the just-chosen nickname
PASS reload persists cookie session (uid 2)
PASS my-privacy change PATCHed /v1/me
PASS logout clears cookie session (/v1/me 401)
PASS returning identity reuses same uid 2
PASS bad credential → UI retry + /v1/me 401, no auto-demo
PASS 다시 시도 reinitialized GIS with a fresh nonce
PASS retry with valid credential logs same uid back in
PASS no unauthorized accounts.google.com request (loader intercepted only; hits=3)
PASS no uncaught page errors

17/17 passed → D:\moon_claude\tmp\qa-google-auth.json
```

Captured at `2026-11-26T04:14:17Z` (Asia/Seoul), backend on an ephemeral
port, run directory `tmp/qa-google-auth-OGmDXI/` (removed on exit).

Node syntax check: `node --check scripts/qa-google-auth.mjs` → OK.
`web/assets/app.js` parses as an ES module (confirmed via Node dynamic
import; only runtime failure is the expected `window is not defined`).

The real root `pytest` suite was NOT re-run — Codex reported 120 passed
+ 3 AI tests on its side and this change does not touch Python unless
you re-run it.

## Still NOT asserted (honest limits)

- Real Google consent E2E remains user-interactive. The stub proves the
  SPA wiring + backend attempt/session/CSRF/retry contract; it does not
  prove any particular Google OAuth UI works.
- The stub can be clicked without an actual consent sheet — this is by
  design to keep the test hermetic. Any test that purports to assert
  consent would be lying.
- Kakao / Apple / native-app flows, account link, and account delete are
  out of scope here and remain unimplemented.

## File inventory

- `web/assets/app.js` — retry/busy/finally refactor in login + pending.
- `scripts/qa-google-auth.mjs` — rewritten; GIS stub via `route.fulfill`,
  DOM-driven flow, per-run `mkdtemp` DB + report, violation tracking.
- `scripts/qa-google-auth-server.py` — unchanged (already env-driven).
- `tmp/qa-google-auth.json` — latest summary (overwritten each run).
- `tmp/qa-google-auth-<rand>/` — per-run DB + report; removed on exit.
