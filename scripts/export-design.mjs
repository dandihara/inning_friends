// Playwright 기반 디자인 익스포트. 12 PNG + 보드 + zip.
// 사용: node scripts/export-design.mjs
// 환경: INNINGMATE_BASE (기본 http://127.0.0.1:8766)
//      INNINGMATE_CHROME (기본 로컬 설치된 크로미움/크롬)
// capture=1 모드로 접근하면 샘플 데이터로 결정적 렌더된다 (API 불일치에 비의존).

import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "design", "screens");
const BASE = process.env.INNINGMATE_BASE || "http://127.0.0.1:8766";
const CHROME = process.env.INNINGMATE_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
fs.mkdirSync(OUT, { recursive: true });

const SCREENS = [
  "home","calendar","clubhouse","discovery","my",
  "record","crew-chat","ranking","player-detail",
  "official-clips","verification","onboarding",
];
const FILE_NAMES = {
  home: "01-home", calendar: "02-calendar", clubhouse: "03-clubhouse",
  discovery: "04-discovery", my: "05-my", record: "06-record",
  "crew-chat": "07-crew-chat", ranking: "08-ranking",
  "player-detail": "09-player-detail",
  "official-clips": "10-official-clips",
  verification: "11-verification", onboarding: "12-onboarding",
};

async function launch() {
  // 번들된 chromium이 없으면 로컬 Chrome 실행으로 폴백.
  const launchOpts = { executablePath: fs.existsSync(CHROME) ? CHROME : undefined };
  return await chromium.launch(launchOpts);
}

async function captureAll() {
  const browser = await launch();
  const context = await browser.newContext({
    viewport: { width: 420, height: 900 },
    deviceScaleFactor: 2,
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  const written = [];

  for (const id of SCREENS) {
    const url = `${BASE}/?screen=${id}&capture=1`;
    await page.goto(url, { waitUntil: "load" });
    await page.waitForSelector(`.screen[data-screen="${id}"]`);
    // 폰트/이미지 안정화를 위해 짧게 대기.
    await page.waitForLoadState("networkidle").catch(() => {});
    const el = await page.$(`.screen[data-screen="${id}"]`);
    const file = path.join(OUT, `${FILE_NAMES[id]}.png`);
    await el.screenshot({ path: file });
    console.log("captured", file);
    written.push(file);
  }

  // 보드
  await page.setViewportSize({ width: 1720, height: 2200 });
  await page.goto(`${BASE}/board.html`, { waitUntil: "load" });
  await page.waitForSelector(".board");
  await page.waitForLoadState("networkidle").catch(() => {});
  const board = await page.$("#board");
  const boardFile = path.join(ROOT, "design", "inningmate-all-screens.png");
  await board.screenshot({ path: boardFile });
  console.log("board →", boardFile);

  await browser.close();
  return { screens: written, board: boardFile };
}

// --- ZIP writer (store only)
function crc32(buf) {
  let c;
  const table = (crc32._t ||= (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      c = n;
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
      t[n] = c >>> 0;
    }
    return t;
  })());
  let crc = 0xFFFFFFFF;
  for (const b of buf) crc = (table[(crc ^ b) & 0xFF] ^ (crc >>> 8)) >>> 0;
  return (crc ^ 0xFFFFFFFF) >>> 0;
}
function u32(n) { const b = Buffer.alloc(4); b.writeUInt32LE(n >>> 0, 0); return b; }
function u16(n) { const b = Buffer.alloc(2); b.writeUInt16LE(n & 0xFFFF, 0); return b; }

function makeZip(entries, outPath) {
  const parts = [];
  const central = [];
  let offset = 0;
  for (const { name, data } of entries) {
    const nameBuf = Buffer.from(name, "utf8");
    const crc = crc32(data);
    const localHeader = Buffer.concat([
      Buffer.from([0x50,0x4b,0x03,0x04]),
      u16(20), u16(0), u16(0), u16(0), u16(0),
      u32(crc), u32(data.length), u32(data.length),
      u16(nameBuf.length), u16(0), nameBuf,
    ]);
    parts.push(localHeader, data);
    central.push({ name: nameBuf, crc, size: data.length, offset });
    offset += localHeader.length + data.length;
  }
  const centralStart = offset;
  const centralBufs = [];
  for (const c of central) {
    centralBufs.push(Buffer.concat([
      Buffer.from([0x50,0x4b,0x01,0x02]),
      u16(20), u16(20), u16(0), u16(0), u16(0), u16(0),
      u32(c.crc), u32(c.size), u32(c.size),
      u16(c.name.length), u16(0), u16(0), u16(0), u16(0),
      u32(0), u32(c.offset), c.name,
    ]));
  }
  const centralBuf = Buffer.concat(centralBufs);
  const end = Buffer.concat([
    Buffer.from([0x50,0x4b,0x05,0x06]),
    u16(0), u16(0), u16(central.length), u16(central.length),
    u32(centralBuf.length), u32(centralStart), u16(0),
  ]);
  fs.writeFileSync(outPath, Buffer.concat([...parts, centralBuf, end]));
}

async function main() {
  const { screens, board } = await captureAll();
  const designDir = path.join(ROOT, "design");
  const entries = [];
  // 중복 방지: screens/ 하위 12개 + 루트 1개 보드
  for (const f of screens) {
    entries.push({ name: path.posix.join("screens", path.basename(f)), data: fs.readFileSync(f) });
  }
  if (fs.existsSync(board)) {
    entries.push({ name: path.basename(board), data: fs.readFileSync(board) });
  }
  for (const n of ["design-tokens.json","README.md","brand-illustration.png","image-generation-prompt-full.txt"]) {
    const p = path.join(designDir, n);
    if (fs.existsSync(p)) entries.push({ name: n, data: fs.readFileSync(p) });
  }
  const zipPath = path.join(designDir, "inningmate-figma-pack.zip");
  makeZip(entries, zipPath);
  console.log("zip →", zipPath, `(${entries.length} entries)`);
}

main().catch(e => { console.error(e); process.exit(1); });
