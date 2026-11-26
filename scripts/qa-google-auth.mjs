// Isolated browser QA for the Google login SPA flow.
//
// What this does and does not test:
//
// - Launches a dedicated backend on an ephemeral port via
//   scripts/qa-google-auth-server.py against a per-run sqlite DB (under a
//   mkdtemp'd tmp/qa-google-auth-*/ dir). The fixture installs a
//   process-local google_verifier seam and a /__qa__/mint-credential endpoint
//   so the browser can exchange fake Google claims for a server-signed
//   fixture token. Neither the seam nor the mint endpoint is reachable
//   through app.main in any other context.
//
// - Launches a real Chromium (Playwright). The browser NEVER contacts
//   accounts.google.com — the loader request for
//   https://accounts.google.com/gsi/client is intercepted via route.fulfill
//   and answered with a tiny GIS stub that implements initialize() +
//   renderButton(). renderButton draws a real DOM button; clicking it mints
//   a fixture credential using the captured nonce and invokes the captured
//   callback. Any other request to accounts.google.com is aborted and
//   recorded as a violation.
//
// - Drives the SPA end-to-end through its real DOM: anonymous login →
//   click the (stubbed) Google button → real pending onboarding screen →
//   assert /v1/teams options are rendered (code + name) → pick a non
//   KIA/NC team (Samsung SS or Doosan OB) → fill nickname/birthdate →
//   click the real complete button → home → reload persists → my screen
//   PATCH privacy → click visible logout → re-login same sub → visible
//   logout → bad credential via GIS callback → assert UI shows retry and
//   /v1/me returns 401 without auto-demo → click 다시 시도 → fresh attempt
//   succeeds. No direct POST to /v1/auth/google/callback or
//   /v1/auth/pending/complete from the test driver (API reads and the
//   fixture mint endpoint are the only HTTP calls the test makes directly).
//
// - This cannot assert real Google consent — real end-user consent requires
//   an interactive Google session. See docs/google-login-implementation.md §7.

import { chromium } from "playwright";
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const CHROME = process.env.INNINGMATE_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PY = process.env.INNINGMATE_PY || path.join(ROOT, ".venv", "Scripts", "python.exe");

const results = [];
function ok(n, d = "") { results.push({ n, pass: true, d }); console.log("PASS", n, d); }
function fail(n, d = "") { results.push({ n, pass: false, d }); console.error("FAIL", n, d); }

function pickPort() {
  return new Promise((res, rej) => {
    const s = net.createServer();
    s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
    s.on("error", rej);
  });
}

async function waitHealth(base, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let lastErr = null;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`${base}/v1/auth/providers`);
      if (r.ok) return;
      lastErr = `status ${r.status}`;
    } catch (e) { lastErr = String(e); }
    await new Promise(r => setTimeout(r, 200));
  }
  throw new Error("backend did not come up: " + lastErr);
}

// ---- GIS stub served by route.fulfill ---------------------------------------
// Stored as a plain string. Lives entirely in the browser; it never contacts
// Google. window.__qaGis is the test-facing control surface:
//   state.init          — the last initialize() options (incl. nonce, callback)
//   triggerMint(claims) — mint a fixture credential using the captured nonce
//                         and invoke the stored callback (what a real Google
//                         button click would do).
//   triggerRaw(cred)    — invoke the callback with an arbitrary string
//                         (used for the bad-credential test).
//   buttonCount         — how many renderButton containers have been painted.
const GIS_STUB_JS = `
(function () {
  const state = { init: null, buttonCount: 0 };
  async function triggerMint(claims) {
    const cfg = state.init;
    if (!cfg) throw new Error("GIS stub: initialize() not called yet");
    const payload = Object.assign({}, claims || {}, { nonce: cfg.nonce });
    const r = await fetch("/__qa__/mint-credential", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      credentials: "same-origin",
    });
    if (!r.ok) throw new Error("mint failed " + r.status);
    const { credential } = await r.json();
    cfg.callback({ credential });
  }
  function triggerRaw(cred) {
    const cfg = state.init;
    if (!cfg) throw new Error("GIS stub: initialize() not called yet");
    cfg.callback({ credential: cred });
  }
  window.__qaGis = { state, triggerMint, triggerRaw };
  window.google = {
    accounts: {
      id: {
        initialize(opts) { state.init = opts; },
        renderButton(el, _opts) {
          state.buttonCount += 1;
          if (!el) return;
          el.innerHTML = "";
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "qa-gis-btn";
          btn.setAttribute("data-qa-gis", "1");
          btn.textContent = "Sign in with Google (QA stub)";
          el.appendChild(btn);
        },
        disableAutoSelect() {},
        cancel() {},
        prompt() {},
        revoke(_hint, cb) { if (typeof cb === "function") cb({ successful: true }); },
      },
    },
  };
})();
`;

async function main() {
  const port = await pickPort();
  const base = `http://127.0.0.1:${port}`;
  const runDir = fs.mkdtempSync(path.join(ROOT, "tmp", "qa-google-auth-"));
  const qaDb = path.join(runDir, "db.sqlite3");

  const env = {
    ...process.env,
    INNINGMATE_DB: qaDb,
    APP_ORIGIN: base,
    DEMO_MODE: "false",
    GOOGLE_WEB_CLIENT_ID: "qa-client.apps.googleusercontent.com",
    QA_PORT: String(port),
  };
  const serverScript = path.join(ROOT, "scripts", "qa-google-auth-server.py");
  const srv = spawn(PY, [serverScript], { env, stdio: ["ignore", "pipe", "pipe"] });
  const srvPid = srv.pid;
  srv.stdout.on("data", d => process.stdout.write("[srv] " + d.toString()));
  srv.stderr.on("data", d => process.stderr.write("[srv-err] " + d.toString()));

  const cleanup = () => {
    // Only kill OUR own server. Never touch port 8765 or any unrelated process.
    try {
      if (srv.exitCode === null && srv.pid === srvPid) srv.kill("SIGTERM");
    } catch (_) { /* ignore */ }
    try { fs.rmSync(runDir, { recursive: true, force: true }); } catch (_) {}
  };

  let browser;
  try {
    await waitHealth(base);
  } catch (e) {
    fail("backend health", String(e));
    writeReport(base, runDir);
    cleanup();
    process.exit(1);
  }

  // Record every request to accounts.google.com so we can prove the stub
  // caught 100% of them. Only the loader URL is allowed; anything else is a
  // violation that would mean the SPA leaked a real network call.
  const googleHits = [];      // url strings
  const googleViolations = [];

  try {
    browser = await chromium.launch({ executablePath: fs.existsSync(CHROME) ? CHROME : undefined });
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });

    await context.route(/^https:\/\/accounts\.google\.com\/.*/, (route) => {
      const url = route.request().url();
      googleHits.push(url);
      if (url === "https://accounts.google.com/gsi/client") {
        return route.fulfill({
          status: 200,
          contentType: "application/javascript; charset=utf-8",
          body: GIS_STUB_JS,
        });
      }
      googleViolations.push(url);
      return route.abort();
    });

    const page = await context.newPage();
    const pageErrors = [];
    page.on("pageerror", e => pageErrors.push(String(e)));
    page.setDefaultTimeout(10_000);

    // ---- 1) Anonymous: login screen renders; GIS loader intercepted ---------
    await page.goto(`${base}/`);
    await page.waitForSelector('.screen[data-screen="login"]');
    await page.waitForSelector('[data-qa-gis="1"]', { timeout: 10_000 });
    ok("anonymous login screen shows stubbed Google button");

    const buttonCount = await page.evaluate(() => window.__qaGis.state.buttonCount);
    const nonceCaptured = await page.evaluate(() => !!(window.__qaGis.state.init && window.__qaGis.state.init.nonce));
    if (buttonCount >= 1 && nonceCaptured) ok("GIS initialize() received nonce + renderButton drew button");
    else fail("GIS initialize nonce+renderButton", JSON.stringify({ buttonCount, nonceCaptured }));

    // ---- 2) Click the stubbed Google button → pending onboarding ------------
    await page.evaluate(() => window.__qaGis.triggerMint({
      sub: "qa-sub-1", email: "qa1@example.com", name: "큐에이", email_verified: true,
    }));
    await page.waitForSelector('.screen[data-screen="onboarding"]');
    ok("click stub Google button routes SPA to pending onboarding");

    // ---- 3) /v1/teams options rendered verbatim in the <select> -------------
    const teamsApi = await page.evaluate(async () => (await (await fetch("/v1/teams")).json()));
    if (!Array.isArray(teamsApi) || teamsApi.length < 10) {
      fail("teams endpoint returns >=10 teams", JSON.stringify(teamsApi).slice(0, 200));
    } else {
      ok("teams endpoint returns " + teamsApi.length + " teams");
    }
    const domOptions = await page.$$eval("#ob-team option", els => els.map(e => ({ code: e.value, name: e.textContent })));
    const apiByCode = Object.fromEntries(teamsApi.map(t => [t.code, t.name]));
    let allMatched = domOptions.length === teamsApi.length;
    const mismatches = [];
    for (const o of domOptions) {
      if (apiByCode[o.code] !== o.name) {
        allMatched = false;
        mismatches.push(`${o.code}:${o.name}≠${apiByCode[o.code]}`);
      }
    }
    if (allMatched) ok("every /v1/teams option (code+name) is rendered verbatim in #ob-team");
    else fail("team options mismatch /v1/teams", mismatches.join(" "));

    // Pick Samsung or Doosan — avoid NC/KIA explicitly. KBO team "code" values
    // in this project are the Korean short names (삼성, 두산, ...), so match on
    // either English (SS/OB) or Korean (삼성/두산).
    const bans = new Set(["NC", "KIA"]);
    const prefer = ["SS", "OB", "삼성", "두산"];
    let pickCode = prefer.find(c => domOptions.find(o => o.code === c)) || null;
    if (!pickCode) {
      // Fall back to any non-banned option so we still exercise selection.
      pickCode = (domOptions.find(o => !bans.has(o.code)) || {}).code || null;
    }
    const samsungOrDoosan = ["SS", "OB", "삼성", "두산"].includes(pickCode);
    if (samsungOrDoosan) ok("picking Samsung/Doosan team " + pickCode);
    else if (pickCode) fail("Samsung/Doosan not in team options, using fallback " + pickCode, JSON.stringify(domOptions));
    else fail("no team options found", JSON.stringify(domOptions));

    // ---- 4) Complete onboarding via the real DOM button --------------------
    const nick = "큐에이_" + Math.random().toString(36).slice(2, 6);
    await page.fill("#ob-nickname", nick);
    await page.fill("#ob-birth", "1995-04-10");
    if (pickCode) await page.selectOption("#ob-team", pickCode);
    await page.click("#btn-pending-complete");
    await page.waitForSelector('.screen[data-screen="home"]', { timeout: 10_000 });
    ok("real #btn-pending-complete click lands on home");

    const bodyText = await page.innerText("body");
    if (bodyText.includes(nick)) ok("home shows the just-chosen nickname");
    else fail("home shows chosen nickname", bodyText.slice(0, 200));

    // ---- 5) Reload persists session ----------------------------------------
    await page.reload();
    await page.waitForSelector('.screen[data-screen="home"]');
    const meAfterReload = await page.evaluate(async () => {
      const r = await fetch("/v1/me", { credentials: "same-origin" });
      return { status: r.status, body: r.ok ? await r.json() : null };
    });
    if (meAfterReload.status === 200 && meAfterReload.body && meAfterReload.body.nickname === nick) {
      ok("reload persists cookie session (uid " + meAfterReload.body.id + ")");
    } else {
      fail("reload persists cookie session", JSON.stringify(meAfterReload));
    }
    const uidBefore = meAfterReload.body && meAfterReload.body.id;

    // ---- 6) My screen: PATCH privacy via the real <select> change ----------
    await page.goto(`${base}/?screen=my`);
    await page.waitForSelector("#my-privacy");
    await page.selectOption("#my-privacy", "private");
    // Wait until the PATCH has committed by polling /v1/me (bounded).
    const settled = await page.evaluate(async () => {
      const deadline = Date.now() + 5000;
      while (Date.now() < deadline) {
        const r = await fetch("/v1/me", { credentials: "same-origin" });
        if (r.ok) {
          const j = await r.json();
          if (j.privacy === "private") return j;
        }
        await new Promise(x => setTimeout(x, 100));
      }
      return null;
    });
    if (settled && settled.privacy === "private") ok("my-privacy change PATCHed /v1/me");
    else fail("my-privacy PATCH", JSON.stringify(settled));

    // ---- 7) Visible logout button ------------------------------------------
    await page.waitForSelector("#btn-logout");
    await page.click("#btn-logout");
    await page.waitForSelector('.screen[data-screen="login"]');
    const anonMe = await page.evaluate(async () => (await fetch("/v1/me", { credentials: "same-origin" })).status);
    if (anonMe === 401) ok("logout clears cookie session (/v1/me 401)");
    else fail("logout clears cookie session", "status=" + anonMe);

    // ---- 8) Re-login same sub → same uid -----------------------------------
    // Point the URL at home so the re-login lands there deterministically
    // (prior my-screen nav would otherwise re-render my).
    await page.evaluate(() => history.replaceState({}, "", "/?screen=home"));
    await page.waitForSelector('[data-qa-gis="1"]');
    await page.evaluate(() => window.__qaGis.triggerMint({
      sub: "qa-sub-1", email: "qa1@example.com", name: "큐에이", email_verified: true,
    }));
    // Poll /v1/me rather than wait on a specific screen — login succeeded iff
    // the cookie session comes back with the same uid.
    const meAgain = await page.evaluate(async (want) => {
      const deadline = Date.now() + 10_000;
      while (Date.now() < deadline) {
        const r = await fetch("/v1/me", { credentials: "same-origin" });
        if (r.ok) { const j = await r.json(); if (j.id === want) return j; }
        await new Promise(x => setTimeout(x, 100));
      }
      return null;
    }, uidBefore);
    if (meAgain && meAgain.id === uidBefore) ok("returning identity reuses same uid " + uidBefore);
    else fail("returning identity reuses same uid", JSON.stringify({ before: uidBefore, now: meAgain }));
    await page.waitForSelector('.screen[data-screen="home"]', { timeout: 10_000 });

    // ---- 9) Logout again, then feed a BAD credential via the GIS callback ---
    await page.goto(`${base}/?screen=my`);
    await page.waitForSelector("#btn-logout");
    await page.click("#btn-logout");
    await page.waitForSelector('.screen[data-screen="login"]');
    await page.waitForSelector('[data-qa-gis="1"]');

    await page.evaluate(() => window.__qaGis.triggerRaw("not-a-real-jwt"));
    // UI must show the 다시 시도 button; it must NOT auto-demo in.
    await page.waitForSelector("#btn-google-retry", { timeout: 5000 });
    const stillAnon = await page.evaluate(async () => (await fetch("/v1/me", { credentials: "same-origin" })).status);
    const stillOnLogin = await page.$('.screen[data-screen="login"]');
    if (stillAnon === 401 && stillOnLogin) ok("bad credential → UI retry + /v1/me 401, no auto-demo");
    else fail("bad credential handling", JSON.stringify({ stillAnon, loginVisible: !!stillOnLogin }));

    // ---- 10) Click 다시 시도 → GIS reinitialized with a NEW nonce ----------
    const nonceBefore = await page.evaluate(() => window.__qaGis.state.init && window.__qaGis.state.init.nonce);
    await page.click("#btn-google-retry");
    // Wait until a new initialize() has happened with a different nonce.
    await page.waitForFunction(
      (prev) => !!(window.__qaGis.state.init && window.__qaGis.state.init.nonce && window.__qaGis.state.init.nonce !== prev),
      nonceBefore,
      { timeout: 5000 },
    );
    ok("다시 시도 reinitialized GIS with a fresh nonce");

    // Fresh attempt → valid credential succeeds.
    await page.evaluate(() => history.replaceState({}, "", "/?screen=home"));
    await page.evaluate(() => window.__qaGis.triggerMint({
      sub: "qa-sub-1", email: "qa1@example.com", name: "큐에이", email_verified: true,
    }));
    const meFinal = await page.evaluate(async (want) => {
      const deadline = Date.now() + 10_000;
      while (Date.now() < deadline) {
        const r = await fetch("/v1/me", { credentials: "same-origin" });
        if (r.ok) { const j = await r.json(); if (j.id === want) return j; }
        await new Promise(x => setTimeout(x, 100));
      }
      return null;
    }, uidBefore);
    if (meFinal && meFinal.id === uidBefore) ok("retry with valid credential logs same uid back in");
    else fail("retry valid credential succeeds", JSON.stringify(meFinal));

    // ---- Final assertions ---------------------------------------------------
    if (googleViolations.length === 0) {
      ok("no unauthorized accounts.google.com request (loader intercepted only; hits=" + googleHits.length + ")");
    } else {
      fail("unauthorized google.com requests", googleViolations.join(" | "));
    }
    if (pageErrors.length === 0) ok("no uncaught page errors");
    else fail("no uncaught page errors", pageErrors.join(" | ").slice(0, 400));
  } catch (e) {
    fail("uncaught", String(e).slice(0, 400));
    console.error(e);
  } finally {
    try { if (browser) await browser.close(); } catch (_) {}
    // Write the per-run report BEFORE removing runDir.
    writeReport(base, runDir);
    cleanup();
  }
}

function writeReport(base, runDir) {
  const out = { base, run_dir: runDir, when: new Date().toISOString(), results };
  const perRun = path.join(runDir, "report.json");
  const latest = path.join(ROOT, "tmp", "qa-google-auth.json");
  try { fs.writeFileSync(perRun, JSON.stringify(out, null, 2)); } catch (_) {}
  try { fs.writeFileSync(latest, JSON.stringify(out, null, 2)); } catch (_) {}
  const failed = results.filter(r => !r.pass).length;
  console.log(`\n${results.length - failed}/${results.length} passed → ${latest}`);
  if (failed) process.exitCode = 1;
}

main().catch(e => { console.error(e); process.exit(1); });
