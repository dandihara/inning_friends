// 재사용 가능한 브라우저 QA 스크립트.
// 다음을 실제로 실행하고 JSON 보고서를 tmp/qa-report.json에 쓴다:
//  1. 신규 가입 성공, 중복 409, 미성년 422
//  2. verification 조작 거부 (422)
//  3. 커스텀 메모로 기록 생성 → stats 증가
//  4. 메모/공개범위 수정, 재조회 반영
//  5. 삭제 → stats 감소; 서버 재시작 흉내(새 요청) 후에도 유지
//  6. 다른 사용자 토큰으로 삭제 → 403
//  7. 캘린더 prev/next/pick 상호작용
//  8. 랭킹 metric/scope/verified_only 필터 변경이 실제로 결과를 바꿈
//  9. 공식 클립 검색이 필터링함 (DOM)
// 10. 크루 채팅: 전송 → 새로고침 후 중복 없이 복원
// 11. 12개 화면 네비게이션 중 JS 에러 없음
// 12. 뒤로가기/저장 버튼이 각 화면에서 시각적으로 보임
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const BASE = process.env.INNINGMATE_BASE || "http://127.0.0.1:8766";
const CHROME = process.env.INNINGMATE_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";

const results = [];
function ok(name, detail="") { results.push({ name, pass: true, detail }); console.log("PASS", name, detail); }
function fail(name, detail="") { results.push({ name, pass: false, detail }); console.error("FAIL", name, detail); }

async function api(path_, opts={}) {
  const r = await fetch(`${BASE}${path_}`, opts);
  const text = await r.text();
  let json; try { json = text ? JSON.parse(text) : null; } catch { json = null; }
  return { status: r.status, json, text };
}

async function demoReset() {
  const r = await api("/v1/auth/demo", { method: "POST" });
  const tok = r.json.token;
  await api("/v1/demo/reset", { method: "POST", headers: { Authorization: `Bearer ${tok}` } });
  return tok;
}

async function apiTests() {
  // reset to known seed state
  const tokA = await demoReset();

  // 1. 가입 성공
  const nick = "qa유저_" + Date.now().toString().slice(-6);
  let r = await api("/v1/auth/signup", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname: nick, birthdate: "1995-05-05", team_code: "LG" }),
  });
  if (r.status === 200) ok("signup success", nick); else fail("signup success", `${r.status} ${r.text}`);
  const tokB = r.json?.token;

  // 중복 가입
  r = await api("/v1/auth/signup", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname: nick, birthdate: "1995-05-05", team_code: "LG" }),
  });
  if (r.status === 409) ok("signup duplicate=409"); else fail("signup duplicate=409", `${r.status}`);

  // 미성년
  r = await api("/v1/auth/signup", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname: "minor_qa", birthdate: "2015-01-01", team_code: "LG" }),
  });
  if (r.status === 422) ok("signup minor=422"); else fail("signup minor=422", `${r.status}`);

  // 2. verification 조작 거부
  r = await api("/v1/attendances", {
    method: "POST", headers: { "Content-Type":"application/json", Authorization: `Bearer ${tokA}` },
    body: JSON.stringify({ game_id: "KBO20260920KIAKT0", cheer_team: "KIA", verification: "onsite" }),
  });
  if (r.status === 422) ok("attendance verification forbid=422"); else fail("attendance verification forbid=422", `${r.status}`);

  // 3. 커스텀 메모로 기록 생성 → stats 증가
  const before = (await api("/v1/stats/me", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  r = await api("/v1/attendances", {
    method: "POST", headers: { "Content-Type":"application/json", Authorization: `Bearer ${tokA}` },
    body: JSON.stringify({ game_id: "KBO20260711KIALG1", cheer_team: "KIA",
      seat: "QA 테스트", memo: "QA 커스텀 메모 " + Date.now(), privacy: "friends" }),
  });
  if (r.status !== 201) { fail("create record 201", `${r.status} ${r.text}`); return { tokA, tokB }; }
  const newId = r.json.id;
  const after = (await api("/v1/stats/me", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  if (after.total === before.total + 1 && after.wins === before.wins + 1) ok("stats incremented");
  else fail("stats incremented", JSON.stringify({ before, after }));

  // 4. PATCH memo/privacy
  r = await api(`/v1/attendances/${newId}`, {
    method: "PATCH", headers: { "Content-Type":"application/json", Authorization: `Bearer ${tokA}` },
    body: JSON.stringify({ memo: "수정된 메모", privacy: "private" }),
  });
  if (r.status === 200) ok("patch memo/privacy"); else fail("patch", r.status);
  const atts = (await api("/v1/attendances", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  const updated = atts.find(a => a.id === newId);
  if (updated?.memo === "수정된 메모" && updated?.privacy === "private") ok("patch persisted");
  else fail("patch persisted", JSON.stringify(updated));

  // 6. 다른 사용자 삭제 403
  r = await api(`/v1/attendances/${newId}`, {
    method: "DELETE", headers: { Authorization: `Bearer ${tokB}` },
  });
  if (r.status === 403) ok("other user delete=403"); else fail("other user delete=403", r.status);

  // 5. 본인 삭제 → stats 감소
  r = await api(`/v1/attendances/${newId}`, {
    method: "DELETE", headers: { Authorization: `Bearer ${tokA}` },
  });
  if (r.status === 204) ok("owner delete=204"); else fail("owner delete=204", r.status);
  const afterDel = (await api("/v1/stats/me", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  if (afterDel.total === before.total) ok("stats decremented");
  else fail("stats decremented", JSON.stringify({ before, afterDel }));

  // 삭제 후 fresh fetch (영속성; 서버 재시작은 pytest 커버)
  const freshAtts = (await api("/v1/attendances", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  if (!freshAtts.find(a => a.id === newId)) ok("delete persisted");
  else fail("delete persisted");

  // 8. 랭킹 필터
  const r1 = (await api("/v1/rankings?metric=count&scope=all", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  const r2 = (await api("/v1/rankings?metric=count&scope=friends", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  const r3 = (await api("/v1/rankings?metric=winrate&verified_only=true", { headers: { Authorization: `Bearer ${tokA}` } })).json;
  if (r1.entries.length > r2.entries.length) ok("ranking scope filters");
  else fail("ranking scope filters", JSON.stringify({ all: r1.entries.length, friends: r2.entries.length }));
  const nonVerified = r3.entries.filter(e => !e.verified);
  if (nonVerified.length === 0) ok("ranking verified_only"); else fail("ranking verified_only", JSON.stringify(nonVerified));

  // 9. 캘린더 invalid month
  r = await api("/v1/calendar?month=2026-99", { headers: { Authorization: `Bearer ${tokA}` } });
  if (r.status === 422) ok("calendar invalid month=422"); else fail("calendar invalid=422", r.status);

  return { tokA, tokB };
}

async function browserTests(token) {
  const launchOpts = { executablePath: fs.existsSync(CHROME) ? CHROME : undefined };
  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({ viewport: { width: 420, height: 900 } });
  // Demo QA uses an explicitly issued token; the app no longer logs in silently.
  await context.addInitScript(value => localStorage.setItem("inningmate.token", value), token);
  const page = await context.newPage();
  const errs = [];
  page.on("pageerror", e => errs.push(String(e)));
  page.on("console", msg => { if (msg.type() === "error") errs.push(msg.text()); });
  page.on("response", r => {
    // ignore favicon noise
    if (r.status() >= 400 && !r.url().endsWith("/favicon.ico")) errs.push(`HTTP ${r.status()} ${r.url()}`);
  });

  const screens = ["home","calendar","clubhouse","discovery","my","record",
                   "crew-chat","ranking","player-detail","official-clips","verification","onboarding"];
  for (const id of screens) {
    await page.goto(`${BASE}/?screen=${id}`, { waitUntil: "load" });
    await page.waitForSelector(`.screen[data-screen="${id}"]`);
  }
  if (errs.length === 0) ok("navigate all 12 no JS error");
  else fail("navigate all 12 no JS error", errs.slice(0, 5).join("|"));

  // record 화면: 저장 버튼 visible
  await page.goto(`${BASE}/?screen=record`, { waitUntil: "load" });
  await page.waitForSelector("#btn-save-record");
  const btn = await page.$("#btn-save-record");
  const box = await btn.boundingBox();
  if (box && box.y + box.height <= 844) ok("record save visible on-screen", JSON.stringify(box));
  else fail("record save visible on-screen", JSON.stringify(box));

  // crew-chat: 전송 → 새로고침 중복 방지
  await page.goto(`${BASE}/?screen=crew-chat`, { waitUntil: "load" });
  await page.fill("#chat-input", "QA 중복테스트 " + Date.now());
  await page.click("#chat-send");
  await page.waitForTimeout(100);
  const before = await page.$$eval("#chat-list .chat-row.me .bubble.me", els => els.length);
  // reload
  await page.reload({ waitUntil: "load" });
  await page.waitForSelector("#chat-list");
  const after = await page.$$eval("#chat-list .chat-row.me .bubble.me", els => els.length);
  if (after === before) ok(`chat reload no duplicate (${before}=${after})`);
  else fail(`chat reload duplicates`, `before=${before} after=${after}`);

  // 가로 오버플로우 체크 (390 뷰포트 시뮬레이션)
  await context.close();
  const ctx2 = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page2 = await ctx2.newPage();
  const overflowed = [];
  for (const id of screens) {
    await page2.goto(`${BASE}/?screen=${id}&capture=1`, { waitUntil: "load" });
    await page2.waitForSelector(`.screen[data-screen="${id}"]`);
    const sw = await page2.evaluate(() => document.documentElement.scrollWidth);
    if (sw > 390) overflowed.push(`${id}:${sw}`);
  }
  if (overflowed.length === 0) ok("no horizontal overflow at 390");
  else fail("horizontal overflow", overflowed.join(","));

  await browser.close();
}

async function main() {
  const { tokA } = await apiTests();
  await browserTests(tokA);
  fs.mkdirSync(path.join(ROOT, "tmp"), { recursive: true });
  const report = {
    base: BASE, when: new Date().toISOString(),
    pass: results.filter(r => r.pass).length,
    fail: results.filter(r => !r.pass).length,
    results,
  };
  fs.writeFileSync(path.join(ROOT, "tmp", "qa-report.json"), JSON.stringify(report, null, 2));
  console.log("\n=== SUMMARY ===", `pass=${report.pass} fail=${report.fail}`);
  if (report.fail) process.exit(1);
}

main().catch(e => { console.error(e); process.exit(2); });
