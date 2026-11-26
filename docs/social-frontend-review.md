# SNS Frontend Review — Claude Remediation

2026-11-26. Response to Codex independent review of docs/social-frontend-report.md.
File ownership: `web/assets/app.js`, `web/assets/screens.js`, `web/assets/styles.css`,
`scripts/qa-social.mjs`, `scripts/qa-social-server.py`, `docs/social-frontend-review.md`.
Backend / tests / README / shared handoff untouched. No git login / commit / push.

## Blocker fixes

### BLOCKER 1 — cross-account private cache leak

**Root cause.** `state.social` (plus `state.myProfile`, `state.attendances`,
`state.stats`, `state.signupUser`, `state.recordForm`) persisted across every
authentication transition — `onGoogleCredential` (ok and pending), demo login,
demo signup, pending-complete, and `doLogout` each cleared only a hand-picked
subset (typically `state.stats`, `state.attendances`, `state.myProfile`). After
actor A loaded their own private feed/search/connections/report draft and
signed out, actor B signing into the same SPA on the same BrowserContext would
find A's cached own-private attendance, A's relationship list, and A's draft
report state still in the DOM.

**Fix** (`web/assets/app.js`):

- Added `resetPrivateClientState()` which rebuilds `state.social` from scratch,
  nulls every owner-scoped field (`stats`, `attendances`, `myProfile`,
  `signupUser`, `gamesForDate`, `recordSaveMsg`, and resets `recordForm` to
  seat/memo/editing_id-empty + `seat_private=true`), removes any lingering
  `.sns-modal-backdrop`, and bumps a monotonic `clientIdentityEpoch`.
- Called on every successful auth identity change: `onGoogleCredential` →
  `status==='ok'`, `btn-pending-complete` success, demo login, demo signup, and
  `doLogout` success. Pending→user, Google→user, demo→user and logout→anonymous
  all go through the same reset.
- `loadFeed`, `loadConnections`, `loadBlocks`, `runSearch`, and `hydrateFor`
  snapshot `clientIdentityEpoch` before each `await` and drop the response if
  the epoch has advanced — stops stale A-responses that complete after an
  account swap from writing into B's state. Frontend cache is **not** used as
  authorization; backend is still the source of truth, this guard just
  prevents the bleed into the DOM.

**Tests.** `scripts/qa-social.mjs` adds a same-BrowserContext regression:
actor A primes feed/search state, a Playwright `page.route` on
`/v1/social/feed` is parked (not yet fulfilled). A logs out via the visible
`#btn-logout`, SPA switches to demo user D (different account), loads
clubhouse. The parked A-response is then released — the stale A-marker is
asserted **absent** from D's DOM; D's `#sns-search` is asserted empty; D's
`/v1/me` is asserted to return D's uid. Three distinct PASS lines
(`stale A-feed response did NOT leak into D's clubhouse`,
`D's clubhouse search is reset (no A-state bleed)`,
`D is the authenticated identity after swap`).

### BLOCKER 2 — HttpOnly logout decision was always false

**Root cause.** `doLogout()` used `readCookie('im_sess')` as the "we had an
active cookie session" hint. `im_sess` is `HttpOnly` — browsers do not expose
it to `document.cookie`, so the check always returned `null`/false. A failed
server revocation with a still-valid cookie therefore fell through to clearing
local state, faking a successful logout.

**Fix** (`web/assets/app.js`, `doLogout`):

- Use `im_csrf` (set alongside the session on login and intentionally
  JS-readable for the X-CSRF-Token flow) as the session hint. In demo mode,
  also treat the local bearer as a session hint.
- If `!ok && haveSession`, render a status message
  `로그아웃 실패 (status). 다시 시도해 주세요.` and **return without clearing
  state** — authenticated UI stays mounted so the user can retry.
- Successful logout still runs `resetPrivateClientState()` + clears the local
  bearer + flips `authState` to anonymous.

**Tests.** `scripts/qa-social.mjs` creates an isolated BrowserContext that
first authenticates via bearer (so `/v1/me` succeeds and `#btn-logout` is
visible), then plants `im_csrf=qa-fake-csrf` so `doLogout` treats this as a
cookie-session. A Playwright route forces `/v1/auth/logout` → 503. The test
asserts that `#my-save-msg` contains "로그아웃 실패" **and** `#btn-logout`
remains visible (UI not cleared). The route is then removed; the next logout
click clears the UI. Two PASS lines
(`logout 503 preserves authenticated UI + shows retry error`,
`successful logout clears authenticated UI`). No real Google consent used.

### BLOCKER 3 — capture body-class set after render + sample layout drift

**Root cause.**
1. `render()` ran `def.fn()` BEFORE `document.body.classList.toggle('capture',
   capture)`, so the clubhouse feed pane's `document.body.classList.contains('capture')`
   check never saw the capture flag on initial `?screen=clubhouse&capture=1`,
   and the sample fallback was skipped.
2. The live SNS redesign had replaced the original 12-screen sample clubhouse
   layout (feed+friend+crew+rank sample panes) even though the PNG pack is not
   being regenerated this session. `board.html` / `design.html` would therefore
   render the live-SNS clubhouse (empty state / login requirement / etc.) in
   the design gallery rather than the original sample tile.

**Fix.**

- `render()` now sets `document.body.classList.toggle('capture', capture)`
  BEFORE picking the screen definition and BEFORE `def.fn()`, so the sample
  fallback branch in `renderFeedPane` activates on first paint.
- `screens.js` adds `screen_clubhouse_capture()`, recovered verbatim from
  `HEAD:web/assets/screens.js` (feed sample uses `friendsFeed`, friend pane
  uses the old `#friend-search` fixture, crew/rank panes use the original
  `crews`/`rankings.winrate` layouts, note text `"피드·친구·크루는 미리보기용 샘플이에요."`).
  Registered as `SCREENS["clubhouse-capture"]` but NOT appended to
  `SCREEN_ORDER`, so the live-mode routing is unchanged.
- `render()` now swaps `SCREENS.clubhouse` for `SCREENS["clubhouse-capture"]`
  only when `capture && screen === "clubhouse"`.
- `web/board.html` and `web/design.html` substitute the capture variant in
  their 12-tile loop. Live SNS mode is unaffected.
- PNG pack regeneration and deletion were **not** performed.

**Tests.** `scripts/qa-social.mjs` adds:
- `?screen=clubhouse&capture=1` first-paint assertion for the original sample
  label `같은 경기 본 친구` present in `document.content()` and a
  `performance.getEntriesByType('resource')` scan asserting zero
  `/v1/social`, `/v1/me`, `/v1/stats`, `/v1/attendances` requests in capture
  mode (no real API calls, no real user records in the captured view).
- `board.html` and `design.html` loaded headless, each asserted to contain
  the original sample label.
Four PASS lines total.

## QA integrity changes

`scripts/qa-social.mjs` rewritten to:

- Drop every `page.evaluate` click on hidden / fabricated elements. The
  previous version injected a `document.createElement('button')` with
  `data-action='social-report-open'` and dispatched a click, which would have
  passed even if the live UI never rendered the visible Report chip. The new
  version uses Playwright `locator().click()` against the chip emitted by
  `screens.js` (`#sns-feed-list [data-feed-item] [data-action='social-report-open']`)
  and asserts `state: "visible"` before clicking.
- Assert the actual report POST response: a `page.waitForResponse` is
  installed BEFORE the submit click; the test fails unless
  `status === 201 && body.id typeof 'number' && body.status === "received"`.
  Modal removal is no longer an acceptance signal.
- Follow / unfollow / block / unblock / connections / search all driven via
  visible `#seg-club`, `#sns-search`, `[data-user-row]` locators. The three-
  actor real-DOM coverage (search → follow → mutual badge → B public → A
  feed → C private hidden → block → unblock-no-restore) is retained.
- Removed the "best effort" language. Failures are failures. The run exits
  non-zero on any FAIL. Missing backend routes will cause the corresponding
  assertion to fail with the real HTTP status, not be skipped.

### Isolation guarantees retained

- Fresh ephemeral TCP port per run via `net.createServer().listen(0)`.
- Fresh tmp sqlite DB per run under `tmp/qa-social-<rand>/db.sqlite3`.
- Dedicated backend process via `scripts/qa-social-server.py`
  (`DEMO_MODE=true`, `GOOGLE_WEB_CLIENT_ID=""`, `INNINGMATE_DB=<tmp>`).
  Real DB `data/inningmate.sqlite3` and the main app on port 8765 are
  **untouched**.
- Playwright `BrowserContext` per actor (4 actors: A/B/C for the SNS graph
  and D for the cross-account swap). Separate contexts for the HttpOnly logout
  and capture assertions. No real Google consent, no real user records.

## Run results

```
node --check web/assets/app.js         OK
node --check web/assets/screens.js     OK
node --check scripts/qa-social.mjs     OK

node scripts/qa-social.mjs             24/24 passed → tmp/qa-social.json
node scripts/qa-google-auth.mjs        17/17 passed → tmp/qa-google-auth.json
```

Pytest / `scripts/qa-ui-flows.mjs` not re-run in this iteration (backend files
and test suite are owned by Codex's backend Claude pass and were not modified
here; `qa-ui-flows.mjs` additionally requires an externally running
`127.0.0.1:8766`).

## Honest limitations

- No real Google consumer consent exercised; that path remains Codex-owned.
- The cross-account swap test uses two different DEMO_MODE bearers in the same
  BrowserContext (A → D) because real Google auth cannot be scripted. The
  state-reset code path tested is the same one Google ok/pending uses
  (`resetPrivateClientState()` called before `authState` reassignment).
- The HttpOnly logout test seeds a plausible `im_csrf` cookie post-login
  rather than performing a full cookie-session login. The branch under test
  (`doLogout` haveSession detection via `im_csrf`) is exactly the branch a
  real cookie session exercises.
- `resetPrivateClientState` clears `signupUser` on identity change; this
  means a Google-pending actor who abandons onboarding and returns will not
  see their suggested name on a subsequent screen. Deemed acceptable given
  the alternative is a potential cross-account leak.
- PNG pack in `design/` not regenerated — only the live DOM renderer
  (`screen_clubhouse_capture` + board.html / design.html routing) was
  restored to the original layout per instructions.

FRONTEND_REVIEW_READY_FOR_CODEX.
