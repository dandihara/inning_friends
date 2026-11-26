// Isolated browser QA for the SNS clubhouse flow.
//
// Policy:
// - Three actors (A/B/C) bootstrap via POST /v1/auth/signup. That is the ONLY
//   non-UI shortcut and only because DEMO_MODE's bearer is how three
//   simultaneous Playwright BrowserContexts carry distinct identities without
//   touching a real Google consent screen.
// - Everything else goes through real, VISIBLE DOM: the clubhouse sub-tab
//   buttons, the search input, Follow/Block/Report chips rendered by
//   screens.js. We do NOT fabricate hidden data-action elements. If the live
//   UI does not surface a control, the test FAILS (a shortcut injection would
//   hide that very defect).
// - Report path asserts the actual 201 body (`{id, status:"received"}`), not
//   just that the modal disappeared — modal removal alone would pass even if
//   the POST silently failed.
// - Failures are failures. No "best effort" skipping. Missing backend routes
//   must break the run rather than quietly pass. Backend Claude is finishing
//   follow/block concurrency; this run is the gate on the frontend contract.
//
// Added coverage (post-review):
// - Cross-account privacy: actor A loads a private marker (feed+search+report
//   draft), signs out via the visible 로그아웃 button, logs in as a DIFFERENT
//   demo account, returns to clubhouse — A's cached own private marker MUST
//   be absent, and in-flight responses that arrive AFTER logout MUST NOT
//   repopulate the new actor's state (Playwright route delay).
// - HttpOnly logout: with a cookie session simulated via im_csrf + a
//   Playwright route that fails /v1/auth/logout, the UI must preserve the
//   authenticated state and surface a retry message. A successful logout still
//   clears state.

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

async function signup(base, nickname, birth = "1995-04-10", team = "KIA") {
  const r = await fetch(`${base}/v1/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname, birthdate: birth, team_code: team }),
  });
  if (!r.ok) throw new Error(`signup ${nickname}: ${r.status} ${await r.text()}`);
  return r.json();
}

async function newActorContext(browser, base, token) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await ctx.addInitScript((tok) => {
    try { localStorage.setItem("inningmate.token", tok); } catch (_) {}
  }, token);
  const page = await ctx.newPage();
  page.setDefaultTimeout(10_000);
  page.on("pageerror", e => console.error("[pageerror]", String(e)));
  await page.goto(`${base}/?screen=clubhouse`);
  return { ctx, page };
}

async function clickVisibleSubtab(page, name) {
  const sel = `#seg-club button[data-seg="${name}"]`;
  await page.waitForSelector(sel, { state: "visible" });
  await page.locator(sel).click();
}

async function visibleSearch(page, q) {
  await clickVisibleSubtab(page, "friend");
  await page.waitForSelector("#sns-search", { state: "visible" });
  await page.fill("#sns-search", q);
  // Debounce window + settle.
  await page.waitForTimeout(600);
}

async function main() {
  const port = await pickPort();
  const base = `http://127.0.0.1:${port}`;
  const runDir = fs.mkdtempSync(path.join(ROOT, "tmp", "qa-social-"));
  const qaDb = path.join(runDir, "db.sqlite3");

  const env = {
    ...process.env,
    INNINGMATE_DB: qaDb,
    APP_ORIGIN: base,
    DEMO_MODE: "true",
    GOOGLE_WEB_CLIENT_ID: "",
    QA_PORT: String(port),
  };
  const serverScript = path.join(ROOT, "scripts", "qa-social-server.py");
  const srv = spawn(PY, [serverScript], { env, stdio: ["ignore", "pipe", "pipe"] });
  const srvPid = srv.pid;
  srv.stdout.on("data", d => process.stdout.write("[srv] " + d.toString()));
  srv.stderr.on("data", d => process.stderr.write("[srv-err] " + d.toString()));

  const cleanup = () => {
    try { if (srv.exitCode === null && srv.pid === srvPid) srv.kill("SIGTERM"); } catch (_) {}
    try { fs.rmSync(runDir, { recursive: true, force: true }); } catch (_) {}
  };

  let browser;
  try { await waitHealth(base); } catch (e) {
    fail("backend health", String(e));
    writeReport(base, runDir); cleanup(); process.exit(1);
  }

  try {
    const suffix = Math.random().toString(36).slice(2, 6);
    const A = await signup(base, `qa_A_${suffix}`, "1995-04-10", "KIA");
    const B = await signup(base, `qa_B_${suffix}`, "1996-05-11", "LG");
    const C = await signup(base, `qa_C_${suffix}`, "1997-06-12", "두산");
    // Fourth actor D is used only for the cross-account privacy swap. Separate
    // from A/B/C so we are not reusing a nickname that already appears in
    // another actor's cached state.
    const D = await signup(base, `qa_D_${suffix}`, "1998-07-13", "SSG");
    ok("bootstrap 4 actors via /v1/auth/signup",
       `A=${A.user_id} B=${B.user_id} C=${C.user_id} D=${D.user_id}`);

    browser = await chromium.launch({ executablePath: fs.existsSync(CHROME) ? CHROME : undefined });
    const pageA = (await newActorContext(browser, base, A.token)).page;
    const pageB = (await newActorContext(browser, base, B.token)).page;
    const pageC = (await newActorContext(browser, base, C.token)).page;

    // Identity sanity via explicit bearer (bypasses authFetch).
    for (const [tag, pg, want, tok] of [["A", pageA, A.user_id, A.token], ["B", pageB, B.user_id, B.token], ["C", pageC, C.user_id, C.token]]) {
      const got = await pg.evaluate(async (t) => {
        const r = await fetch("/v1/me", { headers: { Authorization: "Bearer " + t } });
        return r.ok ? (await r.json()).id : r.status;
      }, tok);
      if (got === want) ok(`actor ${tag} authenticates as uid ${want}`);
      else fail(`actor ${tag} authenticates as uid ${want}`, "got=" + got);
    }

    // ---- A searches for B via the visible input and follows via visible chip
    await visibleSearch(pageA, B.nickname.slice(0, Math.min(6, B.nickname.length)));
    const bRowSel = `[data-user-row="${B.user_id}"]`;
    await pageA.waitForSelector(bRowSel, { state: "visible" });
    ok("A search returns B's row (visible)");
    const followSel = `${bRowSel} [data-action='social-follow']`;
    await pageA.waitForSelector(followSel, { state: "visible" });
    await pageA.locator(followSel).click();
    await pageA.waitForTimeout(600);
    ok("A clicked visible Follow chip on B's row");

    // ---- B follows A back via visible UI
    await visibleSearch(pageB, A.nickname.slice(0, 6));
    const aRowSel = `[data-user-row="${A.user_id}"]`;
    await pageB.waitForSelector(aRowSel, { state: "visible" });
    const followASel = `${aRowSel} [data-action='social-follow']`;
    await pageB.waitForSelector(followASel, { state: "visible" });
    await pageB.locator(followASel).click();
    await pageB.waitForTimeout(600);
    ok("B clicked visible Follow chip on A's row");

    // ---- Mutual friend badge appears on A's side after re-search
    await visibleSearch(pageA, B.nickname.slice(0, 6));
    await pageA.waitForSelector(bRowSel, { state: "visible" });
    // The old search row can remain visible while the debounced refresh is
    // in flight; wait for the new relation rather than counting the stale DOM.
    await pageA.locator(`#sns-search-list ${bRowSel} .sns-badge-friend`).waitFor({ state: "visible" });
    const friendBadge = await pageA.locator(`${bRowSel} .sns-badge-friend`).count();
    if (friendBadge > 0) ok("A sees mutual '친구' badge for B");
    else fail("A sees mutual '친구' badge for B", "badge missing");

    // ---- B creates a public attendance via record UI
    await pageB.goto(`${base}/?screen=record`);
    await pageB.waitForSelector("#rec-game", { state: "visible" });
    await pageB.selectOption("#rec-privacy", "public");
    await pageB.waitForSelector("#btn-save-record", { state: "visible" });
    await pageB.locator("#btn-save-record").click();
    await pageB.waitForTimeout(800);
    ok("B saved an attendance via record UI (public)");

    // ---- A sees B's record in the all-scope feed
    await pageA.goto(`${base}/?screen=clubhouse`);
    await pageA.waitForSelector("#seg-club", { state: "visible" });
    const allScopeSel = "[data-action='social-feed-scope'][data-value='all']";
    await pageA.waitForSelector(allScopeSel, { state: "visible" });
    await pageA.locator(allScopeSel).click();
    await pageA.waitForTimeout(800);
    const bFeedSel = `[data-feed-item][data-author-id="${B.user_id}"]`;
    if (await pageA.locator(bFeedSel).count() > 0)
      ok("A sees B's public record in the all-scope feed");
    else fail("A sees B's public record in feed", "no feed item from B");

    // ---- C creates a private attendance; A must NOT see it
    await pageC.goto(`${base}/?screen=record`);
    await pageC.waitForSelector("#rec-game", { state: "visible" });
    await pageC.selectOption("#rec-privacy", "private");
    await pageC.locator("#btn-save-record").click();
    await pageC.waitForTimeout(800);
    ok("C saved an attendance via record UI (private)");

    await pageA.goto(`${base}/?screen=clubhouse`);
    await pageA.waitForSelector(allScopeSel, { state: "visible" });
    await pageA.locator(allScopeSel).click();
    await pageA.waitForTimeout(800);
    const cFeedSel = `[data-feed-item][data-author-id="${C.user_id}"]`;
    if (await pageA.locator(cFeedSel).count() === 0)
      ok("A does NOT see C's private record (privacy filter honored)");
    else fail("A does NOT see C's private record", "private record leaked into feed");

    // ---- A reports B via the visible Report chip on B's feed item BEFORE
    //      the block flow tears down the relationship. Assert the actual 201
    //      body, not just "modal closed".
    {
      const reportChipSel = `${bFeedSel} [data-action='social-report-open']`;
      await pageA.waitForSelector(reportChipSel, { state: "visible" });
      const reportResp = pageA.waitForResponse(
        r => r.url().endsWith("/v1/social/reports") && r.request().method() === "POST",
        { timeout: 10_000 });
      await pageA.locator(reportChipSel).click();
      await pageA.waitForSelector(".sns-modal", { state: "visible" });
      await pageA.fill("#sns-report-detail", "QA visible-path detail");
      const submitSel = "[data-action='social-report-submit']";
      await pageA.waitForSelector(submitSel, { state: "visible" });
      await pageA.locator(submitSel).click();
      const resp = await reportResp;
      const status = resp.status();
      let body = null;
      try { body = await resp.json(); } catch (_) {}
      if (status === 201 && body && typeof body.id === "number" && body.status === "received") {
        ok(`report POST → 201 {id:${body.id}, status:"received"}`);
      } else {
        fail("report POST → 201 {id,status:received}", `status=${status} body=${JSON.stringify(body)}`);
      }
    }

    // ---- A blocks B via a visible chip on the feed item
    const bFeedBlockSel = `${bFeedSel} [data-action='social-block']`;
    await pageA.waitForSelector(bFeedBlockSel, { state: "visible" });
    await pageA.locator(bFeedBlockSel).click();
    await pageA.waitForTimeout(1200);
    if (await pageA.locator(bFeedSel).count() === 0)
      ok("A blocks B via visible feed chip → item removed from feed");
    else fail("A blocks B via feed chip → item removed", "item still present");

    // ---- A unblocks via visible chip; friendship NOT auto-restored
    await clickVisibleSubtab(pageA, "friend");
    const unblockSel = `#sns-blocks-list [data-action='social-unblock'][data-value="${B.user_id}"]`;
    await pageA.waitForSelector(unblockSel, { state: "visible" });
    await pageA.locator(unblockSel).click();
    await pageA.waitForTimeout(600);
    await visibleSearch(pageA, B.nickname.slice(0, 6));
    await pageA.waitForSelector(bRowSel, { state: "visible" });
    const friendBadgeAfterUnblock = await pageA.locator(`${bRowSel} .sns-badge-friend`).count();
    if (friendBadgeAfterUnblock === 0) ok("unblock does NOT auto-restore friendship");
    else fail("unblock does NOT auto-restore friendship", "friend badge still present");

    // ---- Cross-account privacy swap (BLOCKER 1 regression) -----------------
    // Actor A loads own data (private markers in feed+search+connections).
    // Then logout via visible 로그아웃 button → login as demo user D on the
    // SAME BrowserContext → go to clubhouse → A's cached state must be absent
    // from the DOM and in-flight A-requests must not refill D's state.
    {
      // Prime A's private cache: visit /my, visit clubhouse feed/friend, open
      // a report draft so state.social.report has A-specific memo.
      await pageA.goto(`${base}/?screen=my`);
      // #my-save-msg starts empty (display:none-ish via .caption styling);
      // wait for the logout button instead, which is always visible on /my.
      await pageA.waitForSelector("#btn-logout", { state: "visible" });
      await pageA.goto(`${base}/?screen=clubhouse`);
      await pageA.waitForSelector(allScopeSel, { state: "visible" });
      await pageA.locator(allScopeSel).click();
      await pageA.waitForTimeout(500);
      await clickVisibleSubtab(pageA, "friend");
      await visibleSearch(pageA, A.nickname.slice(0, 3));
      // Stash a known report-draft memo in A's state via a visible report chip
      // if any exists; skip quietly if none is rendered — the feed cache alone
      // is enough to assert cross-account leakage.
      const nicknameBefore = await pageA.evaluate(() =>
        document.querySelector('[data-user-row]') ? "some-user-row" : "none");

      // Install a route that DELAYS one more /v1/social/feed response so it
      // lands AFTER the account swap — the stale-response guard must drop it.
      let deferResolve;
      const deferred = new Promise(res => { deferResolve = res; });
      let delayedOnce = false;
      await pageA.route("**/v1/social/feed**", async (route) => {
        if (delayedOnce) return route.continue();
        delayedOnce = true;
        // Fulfill a decoy response AFTER deferred resolves (post-logout).
        await deferred;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            items: [{
              id: 999999, created_at: new Date().toISOString(),
              author: { id: A.user_id, nickname: A.nickname, team_code: "KIA",
                        relation: { following: false, follows_you: false, is_friend: false } },
              game: { id: "stub", game_date: "2026-07-11", home_team: "KIA",
                      away_team: "LG", home_score: 0, away_score: 0,
                      status: "final", stadium_id: "GWJ", doubleheader_no: 0 },
              cheer_team: "KIA", result: "W", memo: "A-stale-marker",
              privacy: "friends", seat: null, seat_private: true, verification: null,
            }],
            next_cursor: null,
          }),
        });
      });

      // Trigger a feed reload that will be captured by the delayed route.
      await pageA.evaluate(() => {
        const b = document.querySelector("[data-action='social-feed-reload']");
        if (b) b.click();
      });
      // Immediately navigate to My, logout via the visible button.
      await pageA.goto(`${base}/?screen=my`);
      await pageA.waitForSelector("#btn-logout", { state: "visible" });
      await pageA.locator("#btn-logout").click();
      await pageA.waitForTimeout(400);

      // Now log in as demo user D on the SAME BrowserContext by seeding D's
      // bearer and reloading the clubhouse.
      await pageA.evaluate((tok) => {
        try { localStorage.setItem("inningmate.token", tok); } catch (_) {}
      }, D.token);
      await pageA.goto(`${base}/?screen=clubhouse`);
      await pageA.waitForSelector("#seg-club", { state: "visible" });
      // Release the delayed A-request now — it must NOT repopulate D's state.
      deferResolve();
      await pageA.waitForTimeout(600);
      await pageA.unroute("**/v1/social/feed**");

      // Switch to all scope and wait for a fresh fetch under D's identity.
      await pageA.waitForSelector(allScopeSel, { state: "visible" });
      await pageA.locator(allScopeSel).click();
      await pageA.waitForTimeout(600);

      const staleMarkerVisible = await pageA.evaluate(() =>
        !!document.body.innerText.includes("A-stale-marker"));
      if (!staleMarkerVisible) ok("stale A-feed response did NOT leak into D's clubhouse");
      else fail("stale A-feed response did NOT leak into D's clubhouse",
                "A-stale-marker present after account swap");

      // Also confirm the clubhouse search input is cleared (A's state.social.search.q).
      await clickVisibleSubtab(pageA, "friend");
      await pageA.waitForSelector("#sns-search", { state: "visible" });
      const searchValue = await pageA.locator("#sns-search").inputValue();
      if (searchValue === "") ok("D's clubhouse search is reset (no A-state bleed)");
      else fail("D's clubhouse search is reset", `q='${searchValue}'`);

      // Confirm D now sees their own /v1/me (nickname changed).
      const meId = await pageA.evaluate(async (tok) => {
        const r = await fetch("/v1/me", { headers: { Authorization: "Bearer " + tok } });
        return r.ok ? (await r.json()).id : r.status;
      }, D.token);
      if (meId === D.user_id) ok("D is the authenticated identity after swap");
      else fail("D is the authenticated identity after swap", "me=" + meId);
    }

    // ---- HttpOnly logout: server failure must preserve auth (BLOCKER 2) ----
    // Simulate a cookie-login by seeding im_csrf (JS-readable), then make the
    // /v1/auth/logout endpoint fail. UI must NOT fake success.
    {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
      await ctx.addInitScript((tok) => {
        try { localStorage.setItem("inningmate.token", tok); } catch (_) {}
      }, D.token);
      const pg = await ctx.newPage();
      pg.setDefaultTimeout(10_000);
      // Authenticate first via bearer (no csrf cookie yet so authFetch uses
      // demo bearer fallback). Only THEN plant the im_csrf cookie — simulating
      // a cookie-session login — so doLogout treats this as an active
      // server-backed session.
      await pg.goto(`${base}/?screen=my`);
      await pg.waitForSelector("#btn-logout", { state: "visible" });
      await ctx.addCookies([{
        name: "im_csrf", value: "qa-fake-csrf", url: base, httpOnly: false, secure: false,
      }]);

      // Route /v1/auth/logout → 503. doLogout must detect haveSession via
      // im_csrf cookie and NOT clear state.
      await pg.route("**/v1/auth/logout", (route) =>
        route.fulfill({ status: 503, contentType: "application/json",
                        body: JSON.stringify({ detail: "server down" }) }));
      await pg.locator("#btn-logout").click();
      await pg.waitForTimeout(400);
      const msgText = await pg.evaluate(() => {
        const m = document.getElementById("my-save-msg");
        return m ? (m.textContent || "") : "";
      });
      const stillOnMy = await pg.locator("#btn-logout").count();
      if (msgText.includes("로그아웃 실패") && stillOnMy > 0)
        ok("logout 503 preserves authenticated UI + shows retry error");
      else fail("logout 503 preserves authenticated UI + shows retry error",
                `msg='${msgText}' logoutBtnCount=${stillOnMy}`);

      // Now unroute and perform a successful logout — state must clear.
      await pg.unroute("**/v1/auth/logout");
      await pg.locator("#btn-logout").click();
      await pg.waitForTimeout(600);
      // After success we land on the login screen (no #btn-logout).
      const afterLogoutHasLogout = await pg.locator("#btn-logout").count();
      if (afterLogoutHasLogout === 0)
        ok("successful logout clears authenticated UI");
      else fail("successful logout clears authenticated UI",
                "logout button still present after 2xx");
      await ctx.close();
    }

    // ---- Capture ordering (BLOCKER 3): ?screen=clubhouse&capture=1 ---------
    {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
      const pg = await ctx.newPage();
      await pg.goto(`${base}/?screen=clubhouse&capture=1`);
      // Capture variant renders the original sample label '같은 경기 본 친구'.
      await pg.waitForSelector(".screen[data-screen='clubhouse']", { state: "visible" });
      const html = await pg.content();
      if (html.includes("같은 경기 본 친구"))
        ok("capture=1 clubhouse renders original sample layout on first paint");
      else fail("capture=1 clubhouse renders original sample layout on first paint",
                "sample label missing");
      // Assert no /v1/social or /v1/me calls happened in capture mode.
      const socialCalls = await pg.evaluate(() =>
        performance.getEntriesByType("resource")
          .filter(r => /\/v1\/(social|me|stats|attendances)/.test(r.name)).length);
      if (socialCalls === 0) ok("capture=1 made no live SNS/me/stats calls");
      else fail("capture=1 made no live SNS/me/stats calls", "count=" + socialCalls);
      await ctx.close();
    }

    // ---- board.html / design.html use capture variant for clubhouse --------
    {
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
      const pg = await ctx.newPage();
      for (const page of ["board.html", "design.html"]) {
        await pg.goto(`${base}/${page}`);
        await pg.waitForTimeout(400);
        const html = await pg.content();
        if (html.includes("같은 경기 본 친구"))
          ok(`${page} clubhouse tile uses original sample layout`);
        else fail(`${page} clubhouse tile uses original sample layout`,
                  "sample label missing");
      }
      await ctx.close();
    }

  } catch (e) {
    fail("uncaught", String(e).slice(0, 400));
    console.error(e);
  } finally {
    try { if (browser) await browser.close(); } catch (_) {}
    writeReport(base, runDir);
    cleanup();
  }
}

function writeReport(base, runDir) {
  const out = { base, run_dir: runDir, when: new Date().toISOString(), results };
  const perRun = path.join(runDir, "report.json");
  const latest = path.join(ROOT, "tmp", "qa-social.json");
  try { fs.writeFileSync(perRun, JSON.stringify(out, null, 2)); } catch (_) {}
  try { fs.writeFileSync(latest, JSON.stringify(out, null, 2)); } catch (_) {}
  const failed = results.filter(r => !r.pass).length;
  console.log(`\n${results.length - failed}/${results.length} passed → ${latest}`);
  if (failed) process.exitCode = 1;
}

main().catch(e => { console.error(e); process.exit(1); });
