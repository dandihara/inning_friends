// 가칭 이닝메이트 — 10개 구단 응원 캐릭터 패밀리 생성기.
// 공통 골격(머리·몸·응원 타월·표정)에 구단별 상징 파츠만 얹는다. 외곽선 없는 플랫 + 한 단계 음영,
// 잉크 #20382E, 오렌지 볼터치 — 브랜드 일러스트 톤과 맞춤. 공식 마스코트·로고는 참고하지 않는다.
//
// 사용: SHARP_DIR=<sharp 설치 폴더> node design/characters/build-characters.mjs
// 산출: design/characters/<SLUG>/{default,win,lose}.svg + -512.png/-1024.png
//       web/assets/characters/<SLUG>.svg(기본) · <SLUG>-win.svg · <SLUG>-lose.svg · index.json
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "../..");
const sharp = createRequire(path.join(process.env.SHARP_DIR || ROOT, "noop.js"))("sharp");

const INK = "#20382E", FOREST = "#2E5E4A", IVORY = "#FBF8EF", BLUSH = "#EE8054",
      LIME = "#C9E46A", MOUTH = "#7E3426", TONGUE = "#EE8054", TEAR = "#A9CFE0";

// ---------------------------------------------------------------- 공통 파츠
const ell = (cx, cy, rx, ry, fill, extra = "") => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="${fill}" ${extra}/>`;
const circ = (cx, cy, r, fill, extra = "") => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}" ${extra}/>`;
const rot = (deg, cx, cy) => `transform="rotate(${deg} ${cx} ${cy})"`;
const sparkle = (x, y, s, fill) =>
  `<path d="M${x} ${y - s}C${x + s * .18} ${y - s * .18} ${x + s * .18} ${y - s * .18} ${x + s} ${y}C${x + s * .18} ${y + s * .18} ${x + s * .18} ${y + s * .18} ${x} ${y + s}C${x - s * .18} ${y + s * .18} ${x - s * .18} ${y + s * .18} ${x - s} ${y}C${x - s * .18} ${y - s * .18} ${x - s * .18} ${y - s * .18} ${x} ${y - s}z" fill="${fill}"/>`;

// 리터칭 공용 defs: 실루엣 외곽선(필터) · 하이라이트 · 가장자리 음영 · 볼터치 그라데이션
const DEFS = `<defs>
  <filter id="ol" x="-12%" y="-12%" width="124%" height="124%" color-interpolation-filters="sRGB">
    <feMorphology in="SourceAlpha" operator="dilate" radius="4.5" result="d"/>
    <feFlood flood-color="#2B3A31"/><feComposite in2="d" operator="in" result="o"/>
    <feMerge><feMergeNode in="o"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <radialGradient id="hl" cx=".34" cy=".26" r=".62"><stop offset="0" stop-color="#fff" stop-opacity=".42"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
  <radialGradient id="rim" cx=".44" cy=".38" r=".66"><stop offset=".68" stop-color="#1E2A22" stop-opacity="0"/><stop offset="1" stop-color="#1E2A22" stop-opacity=".2"/></radialGradient>
  <radialGradient id="bl"><stop offset="0" stop-color="${BLUSH}" stop-opacity=".75"/><stop offset=".6" stop-color="${BLUSH}" stop-opacity=".35"/><stop offset="1" stop-color="${BLUSH}" stop-opacity="0"/></radialGradient>
  <linearGradient id="twS" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".12"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
</defs>`;

function arms(pose, c) {
  const arm = (x, y, deg) => { const a = ell(x, y, 26, 50, c.arm || c.body, rot(deg, x, y)); return a + a.replace(/fill="[^"]*"/, 'fill="url(#rim)"'); };
  if (pose === "win") return arm(142, 250, -28) + arm(370, 250, 28);
  if (pose === "lose") return arm(150, 384, 14) + arm(362, 384, -14);
  return arm(150, 380, 18) + arm(372, 292, -38); // 기본: 오른손 흔들기
}
function paws(pose, c) {
  const p = (x, y) => circ(x, y, 18, c.paw || c.belly) + circ(x - 5, y - 6, 6, "#fff", 'opacity=".35"');
  if (pose === "win") return p(122, 210) + p(390, 210);
  if (pose === "lose") return p(140, 424) + p(372, 424);
  return p(138, 418) + p(394, 254);
}

// 응원 타월: 팀 대표색 바탕 + ivory·보조색 줄 + 술 장식. 로고·글자 없음.
function towel(base, line) {
  const end = `<g ${rot(-6, 318, 340)}>
      <rect x="296" y="296" width="44" height="88" rx="12" fill="${base}"/>
      <rect x="296" y="296" width="44" height="88" rx="12" fill="url(#twS)"/>
      <rect x="296" y="346" width="44" height="7" fill="${IVORY}"/><rect x="296" y="358" width="44" height="4" fill="${line}"/>
      <path d="M302 384v10M310 384v12M318 384v10M326 384v12M334 384v10" stroke="${base}" stroke-width="4" stroke-linecap="round"/>
    </g>`;
  return `<g>
    <rect x="152" y="282" width="208" height="36" rx="18" fill="${base}"/>
    <rect x="152" y="282" width="208" height="36" rx="18" fill="url(#twS)"/>
    <rect x="174" y="282" width="7" height="36" fill="${IVORY}"/><rect x="186" y="282" width="4" height="36" fill="${line}"/>
    <path d="M166 290h180" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".28"/>
    ${end}
  </g>`;
}

const EYE = { L: [212, 198], R: [300, 198] };
function eyes(expr) {
  const [lx, ly] = EYE.L, [rx, ry] = EYE.R;
  if (expr === "win")
    return [lx, rx].map(x => `<path d="M${x - 15} ${ly + 4}q15 -20 30 0" fill="none" stroke="${INK}" stroke-width="7" stroke-linecap="round"/>`).join("");
  if (expr === "lose")
    return ell(lx, ly + 4, 9, 11, INK) + ell(rx, ry + 4, 9, 11, INK) +
      `<path d="M${lx - 18} ${ly - 18}l26 -8M${rx + 18} ${ry - 18}l-26 -8" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>`;
  return ell(lx, ly, 11, 14, INK) + ell(rx, ry, 11, 14, INK) +
    circ(lx + 4, ly - 5, 4.5, "#fff") + circ(rx + 4, ry - 5, 4.5, "#fff") +
    circ(lx - 4, ly + 6, 2, "#fff", 'opacity=".8"') + circ(rx - 4, ry + 6, 2, "#fff", 'opacity=".8"');
}
function cheeks(expr) {
  const o = expr === "lose" ? 0.45 : 0.9;
  return ell(180, 236, 26, 16, "url(#bl)", `opacity="${o}"`) + ell(332, 236, 26, 16, "url(#bl)", `opacity="${o}"`);
}
function mouth(expr) {
  if (expr === "win")
    return `<path d="M226 246h60c0 30-13 40-30 40s-30-10-30-40z" fill="${MOUTH}"/>` + ell(256, 274, 15, 8, TONGUE);
  if (expr === "lose")
    return `<path d="M240 262q16 -12 32 0" fill="none" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>`;
  return `<path d="M238 248q9 11 18 0q9 11 18 0" fill="none" stroke="${INK}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>`;
}
function beak(expr, color, dark) {
  if (expr === "win")
    return `<path d="M232 236h48l-24 20z" fill="${color}"/><path d="M236 260h40l-20 18z" fill="${dark}"/>` + ell(256, 258, 10, 4, TONGUE);
  if (expr === "lose") return `<path d="M234 240h44l-22 24z" fill="${color}" ${rot(0, 256, 248)}/><path d="M240 270q16 -8 32 0" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
  return `<path d="M234 236h44l-22 22z" fill="${color}"/>`;
}
function fx(expr) {
  if (expr === "win") return sparkle(96, 120, 20, LIME) + sparkle(420, 96, 16, LIME) + sparkle(438, 196, 10, BLUSH) + sparkle(78, 232, 9, BLUSH);
  if (expr === "lose") return `<path d="M330 214c0 0-12 16-12 24a12 12 0 0 0 24 0c0-8-12-24-12-24z" fill="${TEAR}"/>` +
    `<path d="M398 120q10 -14 20 0M414 92q8 -10 16 0" fill="none" stroke="#9AA8A0" stroke-width="5" stroke-linecap="round"/>`;
  return "";
}

// ---------------------------------------------------------------- 구단별 해석
// back: 몸 뒤(꼬리·망토) / ears: 머리 뒤 / headTop: 머리 위 / face: 주둥이·코 / over: 최상단 소품
const TEAMS = [
  { code: "KIA", slug: "KIA", name: "범찬", motif: "호랑이",
    c: { body: "#E8904A", shade: "#D47A38", belly: "#FBF1E2" }, towel: ["#C8323A", "#2B2B2E"], accent: "#C24A3E",
    back: c => `<path d="M360 420c60 10 92-30 80-78" fill="none" stroke="${c.body}" stroke-width="26" stroke-linecap="round"/>
      <path d="M430 372l18 6M438 350l18 -2" stroke="${FOREST}" stroke-width="9" stroke-linecap="round"/>`,
    ears: c => circ(166, 100, 36, c.body) + circ(346, 100, 36, c.body) + circ(166, 100, 18, c.belly) + circ(346, 100, 18, c.belly),
    headTop: () => `<path d="M256 74v30M232 80l8 22M280 80l-8 22" stroke="${FOREST}" stroke-width="11" stroke-linecap="round"/>
      <path d="M140 178l26 8M138 204l24 2M372 178l-26 8M374 204l-24 2" stroke="${FOREST}" stroke-width="10" stroke-linecap="round"/>`,
    face: c => ell(256, 238, 54, 38, c.belly) + `<path d="M244 222h24l-12 12z" fill="${MOUTH}" stroke="${MOUTH}" stroke-width="4" stroke-linejoin="round"/>`,
    bodyMarks: () => `<path d="M156 352l22 6M152 382l20 2M356 352l-22 6M360 382l-20 2" stroke="${FOREST}" stroke-width="9" stroke-linecap="round"/>`,
    concept: "줄무늬를 숲색으로 바꾼 동네 호랑이. 직관 가는 날 제일 먼저 일어나는 분위기 메이커.",
    symbol: "호랑이 — 이마 '王'자 대신 세 갈래 숲색 줄무늬, 둥근 귀.",
    diff: "주황+숲색 줄무늬, 사람 같은 의상·유니폼 없음, 머리 큰 2등신 콩 체형. 공식 캐릭터의 빨강/검정 배색과 얼굴형을 쓰지 않음." },
  { code: "LG", slug: "LG", name: "쌍잎이", motif: "쌍둥이",
    c: { body: "#D47F90", shade: "#BE6A7C", belly: "#FBEFEF" }, towel: ["#A8244E", "#2B2B2E"], accent: "#A8446A",
    headTop: () => `<path d="M256 84v-26" stroke="#5E9A50" stroke-width="10" stroke-linecap="round"/>
      ${ell(226, 50, 32, 18, "#8CC25E", rot(-28, 226, 50))}${ell(286, 50, 32, 18, "#A9D46E", rot(28, 286, 50))}
      <path d="M206 58l38 -14M306 58l-38 -14" stroke="#5E9A50" stroke-width="4" stroke-linecap="round" opacity=".6"/>`,
    face: c => ell(256, 240, 46, 32, c.belly),
    concept: "머리에 똑같이 생긴 떡잎 두 장이 난 씨앗 요정. 둘이 늘 함께 자라는 '쌍둥이 잎'.",
    symbol: "쌍둥이 — 사람 쌍둥이 대신 한 줄기에서 난 쌍떡잎(Lv.1 새싹과도 연결).",
    diff: "사람 형상·유니폼·별 모양 얼굴 없음. 식물 요정으로 재해석." },
  { code: "두산", slug: "DOOSAN", name: "뭉곰", motif: "곰",
    c: { body: "#9C6B4E", shade: "#86583D", belly: "#F3E6D2" }, towel: ["#1F2A55", "#C8323A"], accent: "#2E3A6B",
    ears: c => circ(162, 104, 38, c.body) + circ(350, 104, 38, c.body) + circ(162, 104, 20, c.belly) + circ(350, 104, 20, c.belly),
    face: c => ell(256, 240, 58, 40, c.belly) + ell(256, 222, 15, 10, INK),
    concept: "뭉툭한 손으로 응원 타월을 꼭 쥐는 느긋한 갈색 곰. 지고 있어도 9회까지 자리를 지킨다.",
    symbol: "곰 — 둥근 귀, 큰 코, 아이보리 주둥이.",
    diff: "갈색 털+아이보리 배, 네이비 유니폼·모자·근육질 체형 없음." },
  { code: "SSG", slug: "SSG", name: "달탐", motif: "상륙자·탐험가",
    c: { body: "#9A8371", shade: "#846E5E", belly: "#F1E7D8" }, towel: ["#C8323A", "#F2C230"], accent: "#C64B4B",
    ears: c => circ(170, 120, 22, c.shade) + circ(342, 120, 22, c.shade),
    headTop: () => `<path d="M138 140q118 -40 236 0" fill="none" stroke="${FOREST}" stroke-width="14"/>
      ${circ(222, 128, 26, FOREST)}${circ(290, 128, 26, FOREST)}${circ(222, 128, 18, "#D9F278")}${circ(290, 128, 18, "#D9F278")}
      ${circ(216, 122, 5, "#fff")}${circ(284, 122, 5, "#fff")}`,
    face: c => ell(256, 238, 50, 34, c.belly) + ell(256, 222, 13, 9, INK) +
      `<path d="M196 236l-34 -6M196 248l-34 4M316 236l34 -6M316 248l34 4" stroke="${INK}" stroke-width="3" stroke-linecap="round" opacity=".5"/>`,
    over: () => `${circ(214, 404, 20, IVORY)}<path d="M214 390v28M200 404h28" stroke="${FOREST}" stroke-width="4"/><path d="M214 392l5 12-5 0z" fill="${BLUSH}"/>`,
    concept: "바다를 건너 새 구장을 찾아다니는 해달 탐험가. 이마의 고글과 배의 나침반이 트레이드마크.",
    symbol: "상륙자·탐험가 — 바다에서 뭍으로 올라온 해달 + 탐험 고글·나침반.",
    diff: "외계인·우주복·로봇 형상 없음. 해양 동물+탐험 소품으로 독자 해석." },
  { code: "NC", slug: "NC", name: "쿵쿵", motif: "공룡",
    c: { body: "#5F94B5", shade: "#4F82A3", belly: "#F4EBD6" }, towel: ["#2C4E86", "#C9A45A"], accent: "#3E6A9A",
    back: c => `<path d="M160 420c-60 8-90-24-84-62" fill="none" stroke="${c.body}" stroke-width="30" stroke-linecap="round"/>
      <path d="M78 352l-14 -12 18 -2zM92 392l-16 -6 14 -10z" fill="${LIME}"/>`,
    headTop: () => `<path d="M206 92l16 -34 18 28zM238 80l18 -36 18 36zM272 86l18 -28 16 34z" fill="${LIME}"/>`,
    face: c => ell(256, 240, 60, 36, c.belly) + circ(242, 222, 4, INK) + circ(270, 222, 4, INK),
    concept: "구장 뒤편 화석에서 깨어난 꼬마 공룡. 홈런이 나오면 꼬리로 바닥을 쿵쿵 친다.",
    symbol: "공룡 — 머리 위 라임 골판 세 장, 짧은 꼬리.",
    diff: "하늘·청회색 몸, 둥근 아기 체형. 공식 캐릭터의 색 조합·뿔·유니폼 없음." },
  { code: "롯데", slug: "LOTTE", name: "끼룩", motif: "갈매기·거인",
    c: { body: "#ECE6D8", shade: "#D6CFBE", belly: "#FFFDF7", arm: "#AEB6BA", paw: "#AEB6BA", head: "#F3EFE4" }, towel: ["#2B4572", "#C8323A"], accent: "#2B4572",
    headTop: () => `<path d="M236 82q4 -30 22 -36q-6 16 2 30q10 -24 30 -22q-16 12 -14 30z" fill="#AEB6BA"/>`,
    ears: () => `<path d="M140 200q-10 -50 30 -86" fill="none" stroke="#AEB6BA" stroke-width="10" stroke-linecap="round"/><path d="M372 200q10 -50 -30 -86" fill="none" stroke="#AEB6BA" stroke-width="10" stroke-linecap="round"/>`,
    feet: () => `<path d="M188 446h40l-20 20zM284 446h40l-20 20z" fill="#F0A040"/>`,
    mouthFn: e => beak(e, "#F0A040", "#D9822A"),
    towelOverride: () => `<path d="M168 280h176l-32 44h-112z" fill="#2B4572"/><path d="M180 286h152" stroke="${IVORY}" stroke-width="5"/>
      <path d="M236 318l20 26 20 -26" fill="#C64B4B"/>`,
    concept: "항구 방파제에서 경기를 보는 갈매기 선원. 세일러 칼라를 휘날리며 거인처럼 크게 응원한다.",
    symbol: "갈매기 — 회색 날개·주황 부리·볏 깃털 / 거인 — 큰 목소리의 '선원' 세일러 칼라로 은유.",
    diff: "실제 갈매기 비율 대신 둥근 공 체형, 모자·유니폼·로고 없음, 세일러 칼라로 차별화." },
  { code: "삼성", slug: "SAMSUNG", name: "갈기", motif: "사자",
    c: { body: "#E3AE52", shade: "#C9933A", belly: "#FBF0DA" }, towel: ["#1F5FB0", "#C9D3E0"], accent: "#2F5FA8",
    mane: () => Array.from({ length: 14 }, (_, i) => {
      const a = (i / 14) * Math.PI * 2, x = 256 + Math.cos(a) * 130, y = 184 + Math.sin(a) * 124;
      return circ(x.toFixed(1), y.toFixed(1), 40, "#B9762E");
    }).join("") + circ(256, 184, 132, "#B9762E"),
    ears: c => circ(184, 84, 22, c.body) + circ(328, 84, 22, c.body),
    face: c => ell(256, 240, 54, 36, c.belly) + `<path d="M242 220h28l-14 13z" fill="${INK}" stroke="${INK}" stroke-width="4" stroke-linejoin="round"/>`,
    concept: "황금 갈기를 꽃잎처럼 두른 아기 사자. 큰 소리보다 묵직한 박수로 응원한다.",
    symbol: "사자 — 꽃잎형 갈색 갈기, 작은 귀.",
    diff: "파란 몸·근육질·영웅 의상 없음. 황금빛 아기 사자와 둥근 갈기." },
  { code: "KT", slug: "KT", name: "위찌", motif: "마법사",
    c: { body: "#6B6F7A", shade: "#585C66", belly: "#EDE6D6" }, towel: ["#D5313A", "#2A2A2E"], accent: "#3B3F46",
    face: c => circ(212, 198, 38, c.belly) + circ(300, 198, 38, c.belly),
    mouthFn: e => beak(e, "#E0A43A", "#B9822A"),
    bodyMarks: c => `<path d="M236 372l10 10 10 -10M256 372l10 10 10 -10M246 396l10 10 10 -10" fill="none" stroke="${c.shade}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`,
    over: () => `<ellipse cx="256" cy="96" rx="112" ry="22" fill="${FOREST}"/>
      <path d="M176 92c26-8 30-62 80-86c-10 34 30 60 80 86z" fill="${FOREST}"/>
      <path d="M190 88q66 14 132 0" stroke="#D9F278" stroke-width="10" fill="none"/>
      ${sparkle(262, 52, 14, "#D9F278")}`,
    concept: "별 모양 지팡이 대신 응원 타월을 흔드는 부엉이 마법사. 9회 역전을 '주문'으로 부른다.",
    symbol: "마법사 — 뾰족 모자+별, 밤의 현자 부엉이(얼굴 원반·깃털 V무늬).",
    diff: "로봇·사람 형상·검정 유니폼 없음. 부엉이 동물 캐릭터로 독자 해석." },
  { code: "한화", slug: "HANWHA", name: "날래", motif: "독수리",
    c: { body: "#6E4428", shade: "#563319", belly: "#8F5E38", head: "#FAF6EC" }, towel: ["#E8722E", "#2B2B2E"], accent: "#E58A3A",
    // 노란 발 + 갈고리 발톱
    feet: () => [206, 306].map(x => `<path d="M${x - 30} 462q30 -22 60 0v6h-60z" fill="#F2B33D"/>
      ${[-24, 0, 24].map(d => `<path d="M${x + d - 9} 464q9 20 18 0z" fill="#F2B33D"/><path d="M${x + d - 2} 478q3 12 -7 14" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`).join("")}`).join(""),
    // 배 깃털 비늘 무늬
    bodyMarks: c => [[232, 376], [280, 376], [256, 404], [218, 418], [294, 418]].map(([x, y]) =>
      `<path d="M${x - 12} ${y}q12 12 24 0" fill="none" stroke="${c.shade}" stroke-width="5" stroke-linecap="round"/>`).join(""),
    // 뒤로 젖혀진 흰 머리깃
    ears: c => `<path d="M152 150l-50 -28 24 32 -34 4 58 28z" fill="${c.head}"/><path d="M360 150l50 -28 -24 32 34 4 -58 28z" fill="${c.head}"/>`,
    headTop: c => `<path d="M228 76l-6 -30 24 20 14 -26 8 36z" fill="${c.head}"/>`,
    // 금빛 홍채 + 맹금 눈썹 능선
    preEyes: (c, e) => (e === "win" ? "" : circ(212, e === "lose" ? 202 : 198, 19, "#E8B53A") + circ(300, e === "lose" ? 202 : 198, 19, "#E8B53A")) +
      (e === "lose" ? ""
        : `<path d="M176 166l60 16 -8 10 -52 -12z" fill="#4A2E1A"/><path d="M336 166l-60 16 8 10 52 -12z" fill="#4A2E1A"/>`),
    mouthFn: e => {
      const up = e === "win"
        ? `<path d="M222 218q34 -18 68 0q6 26 -20 38q-8 4 -14 14q-6 -10 -14 -14q-26 -12 -20 -38z" fill="#F2B33D"/>`
        : `<path d="M222 222q34 -18 68 0q6 30 -22 46q-8 6 -12 20q-4 -14 -12 -20q-28 -16 -22 -46z" fill="#F2B33D"/>`;
      const cere = `<path d="M224 222q32 -14 64 0" fill="none" stroke="#D9952A" stroke-width="7" stroke-linecap="round"/>` + ell(244, 230, 4, 3, "#B9782A") + ell(268, 230, 4, 3, "#B9782A");
      if (e === "win") return up + cere + `<path d="M236 262q20 34 40 0q-20 10 -40 0z" fill="${MOUTH}"/>` + ell(256, 270, 9, 4, TONGUE);
      return up + cere + `<path d="M238 256q18 10 36 0" fill="none" stroke="#D9952A" stroke-width="4" stroke-linecap="round"/>`;
    },
    // 팔 대신 칼깃 날개
    wings: (pose, c) => {
      const w = (x, y, deg, flip) => `<g transform="translate(${x} ${y}) rotate(${deg}) scale(${flip ? -1 : 1} 1)">
        <path d="M-6 -6c44 2 58 58 46 112l-12 -12 -4 22 -14 -16 -6 22 -14 -18 -10 16c-14 -50 -18 -100 14 -126z" fill="${c.body}"/>
        <path d="M-2 0c28 4 40 34 38 62c-18 -6 -34 -20 -46 -40z" fill="${c.belly}"/>
        <path d="M34 92l-6 -26M16 100l-2 -28M0 100l2 -26" stroke="${c.shade}" stroke-width="5" stroke-linecap="round"/></g>`;
      if (pose === "win") return w(150, 296, 150, true) + w(362, 296, -150, false);
      if (pose === "lose") return w(162, 326, 10, true) + w(350, 326, -10, false);
      return w(160, 320, 20, true) + w(354, 314, -128, false);
    },
    concept: "흰 머리깃과 노란 갈고리 부리를 가진 꼬마 독수리. 칼깃 날개를 활짝 펴는 순간이 곧 득점 신호.",
    symbol: "독수리 — 흰 머리·뒤로 젖힌 머리깃+짙은 갈색 몸, 갈고리 부리, 금빛 눈과 매서운 눈썹 능선, 칼깃 날개, 노란 발톱.",
    diff: "둥근 2등신 콩 체형, 주황 유니폼·모자·로고 없음. 공식 캐릭터의 배색·얼굴형을 쓰지 않고 이름도 다름." },
  { code: "키움", slug: "KIWOOM", name: "람이", motif: "히어로",
    c: { body: "#C08752", shade: "#A97343", belly: "#F8EBD6" }, towel: ["#7A1E36", "#C9A45A"], accent: "#8A3646",
    back: c => `<path d="M170 300q-60 140 -40 176h252q20 -36 -40 -176z" fill="#8A3646"/>
      <path d="M352 440c90 -10 110 -110 60 -150c-30 -24 -70 0 -56 30c20 -10 40 4 34 24" fill="none" stroke="${c.body}" stroke-width="40" stroke-linecap="round"/>`,
    ears: c => `<path d="M150 116l12 -68 46 46z" fill="${c.body}"/><path d="M362 116l-12 -68 -46 46z" fill="${c.body}"/>
      <path d="M160 58l-4 -16 12 8z" fill="${c.shade}"/><path d="M352 58l4 -16 -12 8z" fill="${c.shade}"/>`,
    face: c => ell(256, 240, 46, 32, c.belly) + ell(256, 224, 11, 8, INK),
    preEyes: () => `<path d="M150 180q106 -30 212 0v34q-106 -18 -212 0z" fill="#8A3646"/>${circ(212, 200, 20, "#F8EBD6")}${circ(300, 200, 20, "#F8EBD6")}<path d="M150 196l-22 -10M362 196l22 -10" stroke="#8A3646" stroke-width="10" stroke-linecap="round"/>`,
    concept: "망토와 눈가면을 두른 다람쥐 히어로. 위기 상황마다 도토리처럼 단단한 응원을 꺼낸다.",
    symbol: "히어로 — 망토·눈가면, 크고 말린 다람쥐 꼬리.",
    diff: "사람 형상·가면 쓴 사람 마스코트 아님. 동물(다람쥐)+히어로 소품." },
];

// ---------------------------------------------------------------- 조립
function build(t, expr) {
  const c = t.c;
  const pose = expr;
  const parts = [
    `<g filter="url(#ol)">`,
    t.back ? t.back(c) : "",
    t.feet ? t.feet(c) : ell(206, 452, 36, 22, c.shade) + ell(306, 452, 36, 22, c.shade),
    ell(256, 372, 120, 100, c.body),
    ell(256, 392, 72, 62, c.belly),
    ell(256, 380, 120, 100, "url(#rim)"), ell(256, 372, 120, 100, "url(#hl)"),
    t.bodyMarks ? t.bodyMarks(c) : "",
    pose === "win" ? (t.wings ? t.wings(pose, c) : arms(pose, c) + paws(pose, c)) : "",
    t.mane ? t.mane(c) : "",
    t.ears ? t.ears(c) : "",
    circ(256, 184, 120, c.head || c.body),
    circ(256, 184, 120, "url(#rim)"), circ(256, 184, 120, "url(#hl)"),
    t.headTop ? t.headTop(c) : "",
    t.face ? t.face(c) : "",
    t.preEyes ? t.preEyes(c, expr) : "",
    cheeks(expr), eyes(expr), (t.mouthFn ? t.mouthFn(expr) : mouth(expr)),
    t.towelOverride ? t.towelOverride() : towel(t.towel[0], t.towel[1]),
    pose !== "win" ? (t.wings ? t.wings(pose, c) : arms(pose, c) + paws(pose, c)) : "",
    t.over ? t.over(c) : "",
    `</g>`,
    fx(expr),
  ];
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" aria-label="${t.name} (${t.code} 응원 캐릭터, ${expr === "win" ? "승리" : expr === "lose" ? "패배" : "기본"})">${DEFS}${ell(256, 484, 128, 14, INK, 'opacity=".12"')}${parts.join("")}</svg>\n`;
}

const EXPRS = ["default", "win", "lose"];
const WEB = path.join(ROOT, "web/assets/characters");
fs.mkdirSync(WEB, { recursive: true });
const index = {};
for (const t of TEAMS) {
  const dir = path.join(HERE, t.slug);
  fs.mkdirSync(dir, { recursive: true });
  index[t.code] = { slug: t.slug, name: t.name, motif: t.motif };
  for (const e of EXPRS) {
    const svg = build(t, e);
    fs.writeFileSync(path.join(dir, `${e}.svg`), svg);
    for (const s of [512, 1024])
      await sharp(Buffer.from(svg), { density: 72 * s / 512 }).resize(s, s).png({ compressionLevel: 9 }).toFile(path.join(dir, `${e}-${s}.png`));
    const min = svg.replace(/\n\s*/g, "").replace(/\s{2,}/g, " ");
    fs.writeFileSync(path.join(WEB, e === "default" ? `${t.slug}.svg` : `${t.slug}-${e}.svg`), min);
  }
}
fs.writeFileSync(path.join(WEB, "index.json"), JSON.stringify(index, null, 2) + "\n");
fs.writeFileSync(path.join(HERE, "teams.json"), JSON.stringify(TEAMS.map(({ code, slug, name, motif, concept, symbol, diff }) =>
  ({ code, slug, name, motif, concept, symbol, diff })), null, 2) + "\n");
console.log("characters built:", TEAMS.length, "teams ×", EXPRS.length);
