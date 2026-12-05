// 가칭 이닝메이트 앱 아이콘 빌드: SVG 원본 생성 → PNG 세트 렌더.
// 컨셉: "직관 티켓 + 야구공 + 체크" = 경기장에 간 날을 기록한다.
//
// 사용 (sharp는 저장소 의존성이 아니므로 임시 설치 위치를 넘긴다):
//   SHARP_DIR=/path/to/dir-with-node_modules node design/app-icon/build-icons.mjs
// SHARP_DIR를 생략하면 저장소 node_modules에서 찾는다 (`npm i --no-save sharp`).
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "../..");
const req = createRequire(path.join(process.env.SHARP_DIR || ROOT, "noop.js"));
const sharp = req("sharp");

const C = {
  forest: "#153E35", forestDeep: "#0F3029", forestLine: "#21564A", forestTint: "#194639",
  ivory: "#F7F4EB", card: "#FFFEF8", line: "#D7D1BF", lime: "#D9F278", orange: "#EE8054",
};

// ---- 공용 지오메트리 (1024 캔버스, 티켓 중심 512,512) ------------------------
const notchMask = (id, extra = "") => `
  <mask id="${id}" maskUnits="userSpaceOnUse" x="0" y="0" width="1024" height="1024">
    <rect width="1024" height="1024" fill="#fff"/>
    <circle cx="632" cy="312" r="40" fill="#000"/>
    <circle cx="632" cy="712" r="40" fill="#000"/>${extra}
  </mask>`;

function ticketArt(scale, maskId) {
  return `<g transform="translate(512 512) scale(${scale}) translate(-512 -512)">
    <g mask="url(#${maskId})"><rect x="192" y="312" width="640" height="400" rx="56" fill="${C.ivory}"/></g>
    <line x1="632" y1="380" x2="632" y2="644" stroke="${C.line}" stroke-width="12" stroke-linecap="round" stroke-dasharray="2 30"/>
    <circle cx="412" cy="512" r="132" fill="${C.card}" stroke="${C.forest}" stroke-width="16"/>
    <path d="M330 412c46 52 46 148 0 200M494 412c-46 52-46 148 0 200" fill="none" stroke="${C.orange}" stroke-width="14" stroke-linecap="round"/>
    <path d="M322 446l26-10M334 486l28-4M334 538l28 4M322 578l26 10M502 446l-26-10M490 486l-28-4M490 538l-28 4M502 578l-26 10" stroke="${C.orange}" stroke-width="10" stroke-linecap="round"/>
    <circle cx="734" cy="512" r="60" fill="${C.lime}"/>
    <path d="M706 514l20 20 36-42" fill="none" stroke="${C.forest}" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
  </g>`;
}

const bgArt = `<rect width="1024" height="1024" fill="${C.forest}"/>
  <path d="M512 150 874 512 512 874 150 512z" fill="${C.forestTint}"/>
  <path d="M512 150 874 512 512 874 150 512z" fill="none" stroke="${C.forestLine}" stroke-width="6"/>`;

const svg = (body, defs = "") =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024"><defs>${defs}</defs>${body}</svg>\n`;

// Adaptive foreground: 108dp 캔버스. 0.82배 → 티켓 대각 반경 ≈309px < 안전원 313px(66dp).
const SRC = {
  "adaptive-foreground": svg(ticketArt(0.82, "n"), notchMask("n")),
  "adaptive-background": svg(bgArt),
  // Android 13+ themed icon: 단색 실루엣. 공·체크는 뚫고 공 안쪽만 채워 링 형태로 읽히게.
  "adaptive-monochrome": svg(`<g transform="translate(512 512) scale(0.82) translate(-512 -512)" fill="#000">
      <rect x="192" y="312" width="640" height="400" rx="56" mask="url(#m)"/>
      <circle cx="412" cy="512" r="104"/>
      <path d="M706 514l20 20 36-42" fill="none" stroke="#000" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
    </g>`, notchMask("m", `
    <circle cx="412" cy="512" r="132" fill="#000"/>
    <circle cx="734" cy="512" r="60" fill="#000"/>`)),
  // 마스터: 풀블리드 정사각 (Play 스토어 512, 마케팅용). 런처가 마스크를 씌운다.
  "icon-master": svg(bgArt + ticketArt(1.08, "n"), notchMask("n")),
  // 레거시 런처 / 파비콘: 둥근 사각.
  "icon-rounded": svg(`<clipPath id="r"><rect width="1024" height="1024" rx="228"/></clipPath>
    <g clip-path="url(#r)">${bgArt}${ticketArt(1.04, "n")}</g>`, notchMask("n")),
  "icon-round": svg(`<clipPath id="r"><circle cx="512" cy="512" r="512"/></clipPath>
    <g clip-path="url(#r)">${bgArt}${ticketArt(0.94, "n")}</g>`, notchMask("n")),
  // 16~32px 전용 단순화: 다이아·점선·실밥 제거, 선 굵게.
  "favicon": `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="7" fill="${C.forest}"/>
  <path d="M3 9.5a2 2 0 0 1 2-2h14.4a1.9 1.9 0 0 0 3.8 0H27a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2h-3.8a1.9 1.9 0 0 0-3.8 0H5a2 2 0 0 1-2-2z" fill="${C.ivory}"/>
  <circle cx="11.4" cy="16" r="5.6" fill="${C.card}" stroke="${C.forest}" stroke-width="1.6"/>
  <path d="M8.6 12.3c1.5 1.9 1.5 5.5 0 7.4M14.2 12.3c-1.5 1.9-1.5 5.5 0 7.4" fill="none" stroke="${C.orange}" stroke-width="1.4" stroke-linecap="round"/>
  <circle cx="24.6" cy="16" r="3" fill="${C.lime}"/>
</svg>\n`,
};

const OUT = HERE;
const srcDir = path.join(OUT, "src");
fs.mkdirSync(srcDir, { recursive: true });
for (const [name, s] of Object.entries(SRC)) fs.writeFileSync(path.join(srcDir, `${name}.svg`), s);

const png = async (name, size, file) => {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  await sharp(Buffer.from(SRC[name]), { density: Math.max(72, (72 * size) / 1024 * 4) })
    .resize(size, size).png({ compressionLevel: 9 }).toFile(file);
};

// 1) 마스터 / 분리본
await png("icon-master", 1024, path.join(OUT, "icon-master-1024.png"));
await png("icon-master", 512, path.join(OUT, "play-store-512.png"));
await png("adaptive-foreground", 1024, path.join(OUT, "adaptive-foreground-1024.png"));
await png("adaptive-background", 1024, path.join(OUT, "adaptive-background-1024.png"));
await png("adaptive-monochrome", 1024, path.join(OUT, "adaptive-monochrome-1024.png"));

// 2) Android res/ 구조 (APK 프로젝트에 그대로 복사)
const DENS = { mdpi: 1, hdpi: 1.5, xhdpi: 2, xxhdpi: 3, xxxhdpi: 4 };
for (const [d, k] of Object.entries(DENS)) {
  const dir = path.join(OUT, "android/res", `mipmap-${d}`);
  await png("icon-rounded", 48 * k, path.join(dir, "ic_launcher.png"));
  await png("icon-round", 48 * k, path.join(dir, "ic_launcher_round.png"));
  await png("adaptive-foreground", 108 * k, path.join(dir, "ic_launcher_foreground.png"));
  await png("adaptive-background", 108 * k, path.join(dir, "ic_launcher_background.png"));
  await png("adaptive-monochrome", 108 * k, path.join(dir, "ic_launcher_monochrome.png"));
}
const adaptiveXml = `<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@mipmap/ic_launcher_background"/>
    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>
    <monochrome android:drawable="@mipmap/ic_launcher_monochrome"/>
</adaptive-icon>
`;
const anyDir = path.join(OUT, "android/res/mipmap-anydpi-v26");
fs.mkdirSync(anyDir, { recursive: true });
fs.writeFileSync(path.join(anyDir, "ic_launcher.xml"), adaptiveXml);
fs.writeFileSync(path.join(anyDir, "ic_launcher_round.xml"), adaptiveXml);
fs.mkdirSync(path.join(OUT, "android/res/values"), { recursive: true });
fs.writeFileSync(path.join(OUT, "android/res/values/ic_launcher_colors.xml"),
  `<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">${C.forest}</color>\n    <color name="splash_background">${C.forest}</color>\n</resources>\n`);

// 3) 웹 / PWA
const WEB = path.join(OUT, "web");
await png("icon-rounded", 192, path.join(WEB, "pwa-192.png"));
await png("icon-rounded", 512, path.join(WEB, "pwa-512.png"));
// maskable: 풀블리드 + 안전영역(80%) 안에 티켓
await png("icon-master", 512, path.join(WEB, "pwa-maskable-512.png"));
await png("icon-rounded", 180, path.join(WEB, "apple-touch-icon-180.png"));
await png("favicon", 32, path.join(WEB, "favicon-32.png"));
await png("favicon", 16, path.join(WEB, "favicon-16.png"));
fs.copyFileSync(path.join(srcDir, "favicon.svg"), path.join(WEB, "favicon.svg"));

// favicon.ico (PNG 임베드 ICO, 16+32)
const imgs = [16, 32].map(s => fs.readFileSync(path.join(WEB, `favicon-${s}.png`)));
const head = Buffer.alloc(6 + 16 * imgs.length);
head.writeUInt16LE(0, 0); head.writeUInt16LE(1, 2); head.writeUInt16LE(imgs.length, 4);
let off = head.length;
imgs.forEach((b, i) => {
  const s = [16, 32][i], o = 6 + 16 * i;
  head.writeUInt8(s, o); head.writeUInt8(s, o + 1); head.writeUInt8(0, o + 2); head.writeUInt8(0, o + 3);
  head.writeUInt16LE(1, o + 4); head.writeUInt16LE(32, o + 6);
  head.writeUInt32LE(b.length, o + 8); head.writeUInt32LE(off, o + 12); off += b.length;
});
fs.writeFileSync(path.join(WEB, "favicon.ico"), Buffer.concat([head, ...imgs]));

// 4) 앱에서 서빙하는 사본 (web/assets/icons)
const SERVE = path.join(ROOT, "web/assets/icons");
fs.mkdirSync(SERVE, { recursive: true });
for (const f of ["pwa-192.png", "pwa-512.png", "pwa-maskable-512.png", "apple-touch-icon-180.png", "favicon-32.png", "favicon.svg", "favicon.ico"])
  fs.copyFileSync(path.join(WEB, f), path.join(SERVE, f));

// 5) 미리보기 시트 (검수용)
const prevItems = [
  ["icon-master", 220], ["icon-rounded", 220], ["icon-round", 220], ["adaptive-foreground", 220],
];
const sheet = sharp({ create: { width: 1040, height: 380, channels: 4, background: "#ECE7D5" } });
const comps = [];
let x = 30;
for (const [n, s] of prevItems) {
  comps.push({ input: await sharp(Buffer.from(SRC[n])).resize(s, s).png().toBuffer(), left: x, top: 30 });
  x += s + 30;
}
for (const [i, s] of [48, 32, 24, 16].entries())
  comps.push({ input: await sharp(Buffer.from(i < 2 ? SRC["icon-rounded"] : SRC.favicon)).resize(s, s).png().toBuffer(), left: 30 + i * 90, top: 290 });
comps.push({ input: await sharp(Buffer.from(SRC["adaptive-monochrome"])).resize(120, 120).png().toBuffer(), left: 420, top: 255 });
await sheet.composite(comps).png().toFile(path.join(OUT, "preview-sheet.png"));
console.log("icons built →", path.relative(ROOT, OUT));
