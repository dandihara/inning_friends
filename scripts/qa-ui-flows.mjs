// 브라우저 UI 플로우 회귀 스크립트. 모든 변이는 DOM을 통해 수행하며
// API 호출은 결과 확인에만 쓴다. pushState 네비게이션에서 waitForURL(load)은
// 타임아웃 위험이 있으므로 .screen[data-screen=id] 셀렉터와 명시적 상태 변화를
// 기다리는 방식으로 대기한다.
//
// 결과: tmp/qa-ui-flows.json (pass/fail 상세).
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const BASE = process.env.INNINGMATE_BASE || "http://127.0.0.1:8766";
const CHROME = process.env.INNINGMATE_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";

const results = [];
function ok(name, detail = "") { results.push({ name, pass: true, detail }); console.log("PASS", name, detail); }
function fail(name, detail = "") { results.push({ name, pass: false, detail }); console.error("FAIL", name, detail); }

async function apiGet(path_, token) {
  const r = await fetch(`${BASE}${path_}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  const text = await r.text();
  try { return { status: r.status, json: text ? JSON.parse(text) : null }; }
  catch { return { status: r.status, json: null, text }; }
}

async function waitScreen(page, id) {
  await page.waitForSelector(`.screen[data-screen="${id}"]`, { timeout: 5000 });
  // 화면이 render()될 때까지 미세하게 기다린다 (hydrateFor 포함).
  await page.waitForFunction(
    (sid) => document.querySelector(`.screen[data-screen="${sid}"]`) !== null,
    id, { timeout: 5000 }
  );
}

async function goto(page, screen) {
  await page.goto(`${BASE}/?screen=${screen}`);
  await waitScreen(page, screen);
}

function randNick() {
  return "ui유저_" + Math.random().toString(36).slice(2, 8);
}

async function main() {
  const launchOpts = { executablePath: fs.existsSync(CHROME) ? CHROME : undefined };
  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", e => pageErrors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") pageErrors.push(m.text()); });

  // 토큰 초기화를 위해 localStorage를 origin 로드 후 지운다.
  await page.goto(`${BASE}/?screen=onboarding&demo=1`);
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await waitScreen(page, "onboarding");

  // 1. 가입
  const nick = randNick();
  await page.fill("#ob-nickname", nick);
  await page.fill("#ob-birth", "1998-03-14");
  await page.selectOption("#ob-team", "NC");
  await page.click("#btn-signup");
  // 가입 성공 시 home으로 네비. 홈 화면 대기.
  await page.waitForSelector(`.screen[data-screen="home"]`, { timeout: 5000 }).catch(() => {});
  const onHome = await page.$(`.screen[data-screen="home"]`);
  if (!onHome) {
    const errMsg = await page.$eval("#ob-msg", el => el.textContent).catch(() => "");
    fail("signup → home navigation", errMsg);
    await browser.close();
    fs.writeFileSync(path.join(ROOT, "tmp", "qa-ui-flows.json"),
      JSON.stringify({ base: BASE, when: new Date().toISOString(), results }, null, 2));
    process.exit(1);
  }
  ok("signup → home navigation", nick);

  // 토큰을 꺼내서 API 확인용으로 보관.
  const token = await page.evaluate(() => localStorage.getItem("inningmate.token"));

  // 2. 홈 새로고침 → 가입 닉네임 유지
  await page.reload();
  await waitScreen(page, "home");
  // /v1/me hydrate 완료 대기
  await page.waitForFunction((n) => (document.body.innerText || "").includes(n), nick, { timeout: 5000 }).catch(() => {});
  const homeText = await page.innerText("body");
  if (homeText.includes(nick)) ok("home shows signup nickname after reload");
  else fail("home shows signup nickname after reload", homeText.slice(0, 200));

  // 3. 0경기/승률—/Lv1/0구장/데모 최근기록 없음
  if (homeText.includes("0") && homeText.includes("경기")) ok("home shows 0 games for new user");
  else fail("home shows 0 games", homeText.slice(0, 200));
  if (homeText.includes("Lv.1")) ok("home shows Lv.1 for new user");
  else fail("home shows Lv.1", "");
  if (!homeText.includes("SSG 4 : 8 KIA") && !homeText.includes("SSG랜더스필드")) ok("home does not show demo recent");
  else fail("home does not show demo recent", "데모 인천 티켓 노출");

  // 4. MY: team NC/private 저장 후 새로고침 지속
  await goto(page, "my");
  // team select는 가입값(NC)으로 이미 선택됐어야 함
  const initTeam = await page.$eval("#my-team", el => el.value);
  if (initTeam === "NC") ok("my initial team=NC from signup");
  else fail("my initial team=NC", initTeam);

  await page.selectOption("#my-privacy", "private");
  // Wait a tick for saveMy to complete
  await page.waitForFunction(
    () => (document.querySelector("#my-save-msg")?.textContent || "").includes("저장"),
    null, { timeout: 5000 }
  ).catch(() => {});

  await page.reload();
  await waitScreen(page, "my");
  const teamAfter = await page.$eval("#my-team", el => el.value);
  const privAfter = await page.$eval("#my-privacy", el => el.value);
  if (teamAfter === "NC") ok("my team persisted after reload (NC)");
  else fail("my team persisted (NC)", teamAfter);
  if (privAfter === "private") ok("my privacy persisted after reload (private)");
  else fail("my privacy persisted (private)", privAfter);

  // Lv.1 label present in my
  const myText = await page.innerText("body");
  if (myText.includes("레벨 1") || myText.includes("Lv.1")) ok("my shows Lv.1 for new user");
  else fail("my shows Lv.1", myText.slice(0, 200));

  // 5. 기록 화면에서 DH2 선택 유지
  await goto(page, "record");
  // 더블헤더가 있는 날짜(2026-07-11)로 설정
  await page.fill("#rec-date", "2026-07-11");
  // input change 이벤트가 render를 유발, select 재조회
  await page.dispatchEvent("#rec-date", "change");
  await waitScreen(page, "record");
  // select 옵션 안정화 대기
  await page.waitForFunction(
    () => {
      const sel = document.querySelector("#rec-game");
      return sel && sel.options.length >= 2 && Array.from(sel.options).some(o => o.text.includes("DH2"));
    }, null, { timeout: 5000 }
  );
  // DH2 옵션 찾기
  const dh2Id = await page.$$eval("#rec-game option", opts => {
    const found = opts.find(o => o.text.includes("DH2"));
    return found ? found.value : null;
  });
  if (!dh2Id) {
    fail("DH2 option exists", "DH2 옵션 없음");
  } else {
    ok("DH2 option exists", dh2Id);
    await page.selectOption("#rec-game", dh2Id);
    // change 이벤트는 render() 재호출 → hydrateFor(record) 재실행됨
    await page.waitForFunction(
      (val) => document.querySelector("#rec-game")?.value === val,
      dh2Id, { timeout: 5000 }
    );
    const afterRenderId = await page.$eval("#rec-game", el => el.value);
    if (afterRenderId === dh2Id) ok("DH2 selection survives re-render");
    else fail("DH2 selection survives re-render", `expected=${dh2Id} got=${afterRenderId}`);

    // 6. 고유 메모 작성 후 저장 버튼으로 저장
    const memo = "UI플로우_" + Date.now();
    await page.fill("#rec-memo", memo);
    // 공개범위 변경 (private)
    await page.selectOption("#rec-privacy", "private");
    await page.click("#btn-save-record");
    // 저장 → 캘린더 이동. .screen[data-screen=calendar] 대기.
    await page.waitForSelector(`.screen[data-screen="calendar"]`, { timeout: 5000 });
    ok("record save navigates to calendar");

    // 캘린더가 7월/11일로 포커스 이동했는지 확인
    const calText = await page.innerText("body");
    if (calText.includes("2026년 7월")) ok("calendar focused on July after save");
    else fail("calendar focused on July", calText.slice(0, 200));
    if (calText.includes("2026-07-11")) ok("calendar selected 2026-07-11");
    else fail("calendar selected 2026-07-11", calText.slice(0, 200));

    // API로 game_id 확인: DH2가 저장되었는가?
    const atts = (await apiGet("/v1/attendances", token)).json || [];
    const saved = atts.find(a => a.memo === memo);
    if (saved && saved.game_id === dh2Id) ok("API persisted game=DH2", saved.game_id);
    else fail("API persisted game=DH2", JSON.stringify(saved));
    if (saved && saved.privacy === "private") ok("API persisted privacy=private");
    else fail("API persisted privacy=private", JSON.stringify(saved));

    // 7. UI로 수정: 캘린더에서 7-11 셀 선택 → 수정 버튼
    // 캘린더가 이미 7월/11일을 선택한 상태여야 함
    const editBtn = await page.$('[data-action="record-edit"]');
    if (!editBtn) fail("calendar shows edit button for saved date", "");
    else {
      await editBtn.click();
      await waitScreen(page, "record");
      ok("UI edit opens record form");
      const memo2 = "UI수정_" + Date.now();
      await page.fill("#rec-memo", memo2);
      await page.selectOption("#rec-privacy", "friends");
      await page.click("#btn-save-record");
      await page.waitForSelector(`.screen[data-screen="calendar"]`, { timeout: 5000 });
      await page.reload();
      await waitScreen(page, "calendar");
      const atts2 = (await apiGet("/v1/attendances", token)).json || [];
      const updated = atts2.find(a => a.id === saved.id);
      if (updated && updated.memo === memo2 && updated.privacy === "friends")
        ok("UI edit persists memo+privacy");
      else fail("UI edit persists memo+privacy", JSON.stringify(updated));

      // 8. UI 삭제 (confirm handler 자동 수락)
      // 다시 7월로 가서 11일 선택 (reload 후 캘린더 상태 초기화됨)
      await goto(page, "calendar");
      // 네비게이션: 9월 기본이므로 7월로 가야 한다. prev 버튼 눌러 7월로.
      // 더 확실한 방법: 직접 state를 세팅하기 위해 record 폼으로 갔다가 돌아오는 대신
      // 월 이동 chip을 두 번 누른다.
      for (let i = 0; i < 4; i++) {
        const label = await page.$eval(".page-title", el => el.textContent).catch(() => "");
        if (label.includes("7월")) break;
        await page.click('[data-action="cal-prev"]');
        await page.waitForFunction(
          () => (document.querySelector(".page-title")?.textContent || "").includes("월"),
          null, { timeout: 5000 }
        );
        // 전/다음달로 실제 바뀔 때까지 대기
        await page.waitForFunction(
          (prev) => (document.querySelector(".page-title")?.textContent || "") !== prev,
          label, { timeout: 5000 }
        ).catch(() => {});
      }
      // 11일 cell이 나타날 때까지 대기 후 클릭
      await page.waitForSelector('[data-action="cal-pick"][data-value="2026-07-11"]', { timeout: 5000 });
      await page.click('[data-action="cal-pick"][data-value="2026-07-11"]');
      // selRec가 렌더되어 삭제 버튼이 나타날 때까지 대기
      await page.waitForSelector('[data-action="record-delete"]', { timeout: 5000 }).catch(() => {});
      const delBtn = await page.$('[data-action="record-delete"]');
      if (!delBtn) fail("calendar shows delete button", "");
      else {
        ok("calendar shows delete button");
        page.once("dialog", async d => { await d.accept(); });
        await page.click('[data-action="record-delete"]');
        // 삭제 fetch → render. 다시 리로드해 확인.
        await page.waitForTimeout(400);
        await page.reload();
        await waitScreen(page, "calendar");
        const atts3 = (await apiGet("/v1/attendances", token)).json || [];
        const stillThere = atts3.find(a => a.id === saved.id);
        if (!stillThere) ok("UI delete removes record (API confirms)");
        else fail("UI delete removes record", JSON.stringify(stillThere));
      }
    }
  }

  // 9. 홈으로 돌아가 다시 0경기 상태 확인
  await goto(page, "home");
  await page.waitForFunction(() => {
    const t = document.body.innerText || "";
    return t.includes("경기");
  }, null, { timeout: 5000 });
  const homeText2 = await page.innerText("body");
  if (homeText2.includes("0") && homeText2.includes("경기") && !homeText2.includes("SSG랜더스필드"))
    ok("home returns to empty state after delete");
  else fail("home returns to empty state after delete", homeText2.slice(0, 200));

  // page errors
  if (pageErrors.length === 0) ok("no page errors during UI flows");
  else fail("no page errors during UI flows", pageErrors.slice(0, 5).join(" | "));

  await browser.close();

  fs.mkdirSync(path.join(ROOT, "tmp"), { recursive: true });
  const report = {
    base: BASE, when: new Date().toISOString(),
    pass: results.filter(r => r.pass).length,
    fail: results.filter(r => !r.pass).length,
    results, pageErrors,
  };
  fs.writeFileSync(path.join(ROOT, "tmp", "qa-ui-flows.json"), JSON.stringify(report, null, 2));
  console.log("\n=== UI FLOWS ===", `pass=${report.pass} fail=${report.fail}`);
  if (report.fail) process.exit(1);
}

main().catch(e => { console.error(e); process.exit(2); });
