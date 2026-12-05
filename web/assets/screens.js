// 12개 모바일 화면 렌더. 각 함수는 .screen 내부 HTML 문자열을 반환.
// 사용자 입력 텍스트는 반드시 escapeHTML을 사용한다.
import { icon, brandMark, wordmark } from "./icons.js";
import {
  profile, septRecords, recentTicket, friendsFeed, crews,
  rankings, players, chatMessages, officialClips, tabs,
  teamColor, stadiumsMap, stadiumFullName,
} from "./data.js";

const BRAND_IMG = "/assets/brand-illustration.png";

// 10개 구단 응원 캐릭터(가칭, 공식 마스코트와 무관). design/characters/README.md
const CHARACTER_SLUG = { KIA: "KIA", LG: "LG", "두산": "DOOSAN", SSG: "SSG", NC: "NC",
  "롯데": "LOTTE", "삼성": "SAMSUNG", KT: "KT", "한화": "HANWHA", "키움": "KIWOOM" };
const CHARACTER_NAME = { KIA: "범찬", LG: "쌍잎이", "두산": "뭉곰", SSG: "달탐", NC: "쿵쿵",
  "롯데": "끼룩", "삼성": "갈기", KT: "위찌", "한화": "날래", "키움": "람이" };
export function characterImg(team, mood = "default", size = 64, extra = "") {
  const slug = CHARACTER_SLUG[team];
  if (!slug) return `<img src="${BRAND_IMG}" alt="" width="${size}" height="${size}" class="char-img" style="object-fit:cover;object-position:left top;${extra}"/>`;
  const file = mood === "win" || mood === "lose" ? `${slug}-${mood}` : slug;
  const label = `${CHARACTER_NAME[team]}${mood === "win" ? " (이긴 날)" : mood === "lose" ? " (진 날)" : ""}`;
  return `<img src="/assets/characters/${file}.svg" alt="${escapeHTML(label)}" width="${size}" height="${size}" class="char-img" style="${extra}"/>`;
}

export function escapeHTML(s) {
  if (s === null || s === undefined) return "";
  return String(s).replace(/[&<>"']/g, c => ({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  }[c]));
}

// state: 외부에서 setState()로 업데이트하는 공유 상태. 서버 데이터가 들어오면 반영.
export const state = {
  stats: null,          // /v1/stats/me
  attendances: null,    // /v1/attendances
  calendarMonth: "2026-09",
  calendarSelected: "2026-09-12",
  signupMessage: "",
  signupUser: null,
  rankingFilters: { scope: "friends", metric: "winrate", verified_only: false, crew_id: null },
  crewList: null,           // /v1/crews (null=미로드, "off"=기능 꺼짐)
  rankingData: null,
  recordForm: {
    date: "2026-07-11",
    game_id: "KBO20260711KIALG1",
    cheer_team: "KIA",
    seat: "",
    seat_private: true,
    memo: "",
    privacy: "friends",
    editing_id: null,
  },
  gamesForDate: null,
  recordSaveMsg: "",
  // 1차 배포: 홈 쇼츠 카드 / 순위 / 마이 세부 통계 / 팔로우 승률
  clips: { mode: "mine", team: null, items: null, next_cursor: null, loading: false, error: null },
  standings: null,          // /v1/standings
  splits: null,             // /v1/stats/me/splits
  winningHitters: null,     // /v1/stats/me/winning-hitters
  heroes: { kind: "win", data: null },  // /v1/stats/me/win-heroes
  followingStats: { items: null, loading: false, error: null },
  myProfile: null,          // /v1/me (hydrated)
  // SNS. 실제 /v1/social 응답만 들어간다. 샘플 폴백은 두지 않는다.
  social: {
    subtab: "feed",                           // feed|friends|crew|rank
    feedScope: "friends",                     // friends|following (전체 공개 피드 없음)
    feed: { items: null, next_cursor: null, loading: false, error: null },
    search: { q: "", items: [], loading: false, error: null, seq: 0 },
    connections: { kind: "friends", items: null, next_cursor: null, loading: false, error: null },
    blocks: { items: null, loading: false, error: null },
    pending: {},                              // key = action:target_id -> true
    report: { open: null, reason: "spam", detail: "", msg: "", submitting: false },
  },
};

function statusbar() {
  return `<div class="statusbar">
    <div>9:41</div>
    <div class="right">
      <span class="dot"></span><span class="dot"></span>
      <span style="font-size:11px">LTE</span>
      <span style="font-weight:800">100%</span>
    </div>
  </div>`;
}
function homeIndicator() { return `<div class="home-indicator"></div>`; }

function tabbar(activeId) {
  const items = [
    { id: "home",      label: "홈",       svg: icon.home },
    { id: "calendar",  label: "캘린더",   svg: icon.cal  },
    { id: "clubhouse", label: "클럽하우스", svg: icon.club },
    { id: "discovery", label: "선수탐색", svg: icon.disc },
    { id: "my",        label: "마이",     svg: icon.my   },
  ];
  return `<nav class="tabbar">${items.map(t => `
    <button class="tab ${t.id === activeId ? "active" : ""}" data-nav="${t.id}">
      ${t.svg}<span>${t.label}</span>
    </button>`).join("")}</nav>`;
}

function appbar({ title = "", withBrand = true, right = "" } = {}) {
  return `<div class="appbar">
    <div class="brand">
      ${withBrand ? brandMark() : ""}
      ${title ? `<span class="wordmark" style="letter-spacing:.2px">${escapeHTML(title)}</span>` : wordmark()}
    </div>
    <div class="row-tight">
      <span class="badge-sample">샘플 데이터</span>
      ${right}
    </div>
  </div>`;
}

function backbar(title, back = "home") {
  return `<div class="topbar-back">
    <button data-nav="${back}" aria-label="뒤로">${icon.back}</button>
    <h2>${escapeHTML(title)}</h2>
  </div>`;
}

// 섹션 머리: 기능 아이콘 + 제목(이미 escape된 HTML) + 우측 보조 요소.
function sectionHead(ic, titleHtml, right = "") {
  return `<h2 class="section">${ic && icon[ic] ? icon[ic] : ""}<span>${titleHtml}</span>${right ? `<span class="sec-right">${right}</span>` : ""}</h2>`;
}
// 빈/오류/안내 상태 블록. title/desc는 이미 escape된 HTML.
function stateBlock({ ic = "dot", title = "", desc = "", kind = "", compact = false } = {}) {
  return `<div class="state ${kind} ${compact ? "compact" : ""}" role="${kind === "error" ? "alert" : "status"}">
    <span class="state-ic">${icon[ic] || icon.dot}</span>
    <div>${title ? `<div class="state-title">${title}</div>` : ""}${desc ? `<div class="state-desc">${desc}</div>` : ""}</div>
  </div>`;
}
function skeletonRows(n = 3) {
  return `<div aria-busy="true" aria-label="불러오는 중">${Array.from({ length: n }, (_, i) =>
    `<div class="skel skel-line ${i % 2 ? "w60" : ""}"></div>`).join("")}</div>`;
}
function rankRow(r, i, valueStr, sub = "") {
  return `<div class="rank-row ${r.me ? "me" : ""}">
    <span class="rank-no ${i === 0 ? "" : i === 1 ? "r2" : i === 2 ? "r3" : "rn"}">${i + 1}</span>
    <div class="who"><span>${escapeHTML(r.nickname)}</span><span class="pill-k">${escapeHTML(r.team)}</span>
      ${r.verified ? `<span class="sns-badge sns-badge-friend">인증</span>` : ""}${r.me ? `<span class="sns-badge sns-badge-me">나</span>` : ""}</div>
    <div class="val">${valueStr}${sub ? `<small>${sub}</small>` : ""}</div>
  </div>`;
}
const PLAY_SVG = `<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor" stroke="none"/></svg>`;

// ---------------------------------------------------------------- 01 home
// ---------------------------------------------------------------- 1차 배포 위젯
function timeAgo(iso) {
  const t = Date.parse(iso);
  if (isNaN(t)) return "";
  const m = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (m < 60) return `${m}분 전`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}시간 전`;
  const d = Math.round(h / 24);
  return d < 30 ? `${d}일 전` : iso.slice(0, 10);
}

export function renderClipsHtml() {
  const c = state.clips;
  if (c.items === null) {
    return c.error
      ? `<div class="ticket">${stateBlock({ ic: "clip", kind: "error", title: "쇼츠를 불러오지 못했어요", desc: escapeHTML(c.error) })}</div>`
      : `<div class="clip-list" aria-busy="true" aria-label="쇼츠 불러오는 중">${[0, 1].map(() => `
          <div class="skel-card"><div class="skel skel-thumb"></div>
            <div class="skel-body"><div class="skel skel-line"></div><div class="skel skel-line w40"></div></div></div>`).join("")}</div>`;
  }
  if (!c.items.length) {
    return `<div class="ticket">${stateBlock({ ic: "clip", title: "아직 가져온 쇼츠가 없어요", desc: "네트워크에 연결한 뒤 다시 열어 주세요." })}</div>`;
  }
  const cards = c.items.map(it => `
    <a class="clip-card" href="${escapeHTML(it.url)}" target="_blank" rel="noopener noreferrer"
       data-clip-id="${escapeHTML(it.video_id)}" aria-label="${escapeHTML(it.title)} 재생">
      <div class="clip-thumb">
        <img src="${escapeHTML(it.thumbnail_url)}" alt="" loading="lazy" referrerpolicy="no-referrer"/>
        <span class="clip-play" aria-hidden="true">${PLAY_SVG}</span>
      </div>
      <div class="clip-meta">
        <div class="clip-title">${escapeHTML(it.title)}</div>
        <div class="caption clip-sub">${escapeHTML(timeAgo(it.published_at))} · 구단 공식 채널</div>
      </div>
    </a>`).join("");
  const more = c.next_cursor
    ? `<div class="caption clip-more" data-clips-sentinel="1" style="text-align:center;padding:12px">${c.loading ? "불러오는 중…" : "아래로 내리면 더 보여요"}</div>`
    : `<div class="caption" style="text-align:center;padding:12px">마지막 쇼츠예요</div>`;
  return `<div class="clip-list">${cards}</div>${more}
    <div class="caption" style="margin-top:4px;line-height:1.5">구단 공식 YouTube 채널의 쇼츠를 모았어요. 탭하면 앱 안에서 재생되고, 위아래로 넘겨 볼 수 있어요.</div>`;
}

export function renderStandingsHtml() {
  const st = state.standings;
  if (!st) return skeletonRows(5);
  if (!st.items || !st.items.length) return stateBlock({ ic: "rank", title: "표시할 순위가 없어요", desc: "시즌 경기가 집계되면 여기에 보여요." });
  const myTeam = state.myProfile?.team_code;
  const rows = st.items.map(t => `
    <tr class="${t.team_code===myTeam?"mine":""}">
      <td class="col-rank"><span class="rank-pill">${t.rank}</span></td><td class="col-name">${escapeHTML(t.team_name)}</td>
      <td>${t.games}</td><td>${t.wins}</td><td>${t.losses}</td><td>${t.draws}</td>
      <td class="col-pct">${t.pct.toFixed(3)}</td><td>${t.games_behind === 0 ? "-" : t.games_behind.toFixed(1)}</td>
    </tr>`).join("");
  return `
    <table class="standings">
      <thead><tr><th class="col-rank">순위</th><th class="col-name">팀</th><th>경기</th><th>승</th><th>패</th><th>무</th><th>승률</th><th>차</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="caption table-foot">
      ${st.sample ? '<span class="badge-sample">샘플</span>' : ""}<span>${escapeHTML(st.note || "")}${st.as_of ? ` · ${escapeHTML(st.as_of)} 기준` : ""}</span>
    </div>`;
}

function splitTable(rows, emptyText, label = "구분") {
  if (!rows || !rows.length) return stateBlock({ ic: "ticket", title: emptyText, desc: "직관을 기록하면 경기 종료 후 자동으로 집계돼요.", compact: true });
  return `<table class="standings">
    <thead><tr><th class="col-name">${escapeHTML(label)}</th><th>직관</th><th>승</th><th>패</th><th>무</th><th>승률</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td class="col-name">${escapeHTML(r.label)}</td><td>${r.visits}</td>
      <td>${r.wins}</td><td>${r.losses}</td><td>${r.draws}</td><td class="col-pct">${escapeHTML(r.winrate_pct)}</td></tr>`).join("")}</tbody>
  </table>`;
}

function renderMyInsights() {
  const sp = state.splits;
  const wh = state.winningHitters;
  const rankCls = r => r === 1 ? "" : r === 2 ? "r2" : r === 3 ? "r3" : "rn";
  const whHtml = !wh ? skeletonRows(3)
    : !wh.items.length
      ? stateBlock({ ic: "bat", title: wh.wins ? "이긴 경기의 결승타 기록이 아직 없어요" : "아직 직관 승리가 없어요",
                     desc: escapeHTML(wh.note || ""), compact: true })
      : `${wh.items.map(i => `
        <div class="list-row">
          <span class="rank-no ${rankCls(i.rank)}">${i.rank}</span>
          <div class="main">
            <div class="name">${escapeHTML(i.player_name)} <span class="pill-k">${escapeHTML(i.team_code)}</span></div>
            <div class="caption" style="margin-top:2px">${i.games.map(escapeHTML).join(" · ")}</div>
          </div>
          <div class="metric">${i.count}<small>회</small></div>
        </div>`).join("")}
        <div class="caption table-foot">${wh.sample ? '<span class="badge-sample">샘플</span>' : ""}<span>${escapeHTML(wh.note || "")}</span></div>`;
  return `
    ${sectionHead("versus", "상대 구단별 직관")}
    <div class="ticket flush-table">${sp ? splitTable(sp.by_opponent, "아직 종료된 직관 경기가 없어요", "상대") : skeletonRows(4)}</div>
    ${sectionHead("stadium", "구장별 직관")}
    <div class="ticket flush-table">${sp ? splitTable(sp.by_stadium, "아직 종료된 직관 경기가 없어요", "구장") : skeletonRows(3)}</div>
    ${sp ? `<div class="caption" style="margin-top:8px;line-height:1.5">${escapeHTML(sp.note)}</div>` : ""}
    ${sectionHead("bat", "내가 간 날 결승타 랭킹")}
    <div class="ticket flush-table">${whHtml}</div>`;
}

export function renderFollowingStatsHtml() {
  const f = state.followingStats;
  if (f.loading && !f.items) return skeletonRows(3);
  if (f.error) return stateBlock({ ic: "trend", kind: "error", title: "승률을 불러오지 못했어요", desc: escapeHTML(f.error), compact: true });
  if (!f.items || !f.items.length) return stateBlock({ ic: "follow", title: "아직 팔로우한 친구가 없어요", desc: "위에서 닉네임으로 찾아 팔로우해 보세요." });
  return f.items.map(u => {
    const dec = (u.wins || 0) + (u.losses || 0);
    const ratio = dec ? Math.round((u.wins / dec) * 100) : 0;
    return `
    <div class="list-row" data-user-row="${escapeHTML(String(u.id))}">
      <span class="avatar">${escapeHTML((u.nickname||"?")[0])}</span>
      <div class="main">
        <div class="name">${escapeHTML(u.nickname)} ${u.team_code?`<span class="pill-k">${escapeHTML(u.team_code)}</span>`:""} ${relationBadge(u.relation||{})}</div>
        <div class="caption" style="margin-top:2px">볼 수 있는 직관 ${u.visible_games}경기 · ${u.wins}승 ${u.losses}패 ${u.draws}무</div>
        ${dec ? `<div class="meter" aria-hidden="true"><i style="width:${ratio}%"></i></div>` : ""}
      </div>
      <div class="metric ${dec ? "" : "muted"}">${escapeHTML(u.winrate_pct)}${dec ? '<small class="sub">승률</small>' : '<small class="sub">기록 없음</small>'}</div>
    </div>`;
  }).join("") + `<div class="caption table-foot"><span>친구가 공개한 기록만으로 계산해요.</span></div>`;
}

export function screen_home() {
  const hasServer = state.stats !== null && state.stats !== undefined;
  const s = state.stats || profile;
  const user = state.signupUser || { nickname: profile.nickname, team_name: profile.team_name };
  const total = s.total ?? profile.total;
  const w = s.wins ?? profile.wins;
  const l = s.losses ?? profile.losses;
  const d = s.draws ?? profile.draws;
  const wrPct = hasServer ? (s.winrate_pct || "—") : profile.winrate_str;
  const wrN = s.winrate_n ?? profile.winrate_den;
  const level = s.level ?? profile.level;
  const levelLabel = `Lv.${level}`;

  // 최근 직관: attendances가 있으면 마지막 항목, 없으면 샘플 (서버 연결 전/캡처 모드)
  let recent = recentTicket;
  let hasRecent = true;
  if (hasServer && (!state.attendances || state.attendances.length === 0)) {
    hasRecent = false;
  } else if (state.attendances && state.attendances.length) {
    const last = [...state.attendances].sort((a,b)=>a.game_date.localeCompare(b.game_date)).at(-1);
    if (last) {
      recent = {
        date: last.game_date, home: last.home_team, away: last.away_team,
        home_score: last.home_score, away_score: last.away_score,
        stadium: stadiumFullName[last.stadium_id] || last.stadium_id,
        seat: last.seat_private ? "(비공개)" : (last.seat || ""),
        result: last.result || "", memo: last.memo || "",
      };
    }
  }
  const myTeam = state.myProfile?.team_code || profile.team;
  const mood = hasRecent && recent.result === "W" ? "win" : hasRecent && recent.result === "L" ? "lose" : "default";
  const recentDate = recent.date.replaceAll("-", "·");
  const recentScore = (recent.home_score == null)
    ? `${recent.home} vs ${recent.away}` : `${recent.home} ${recent.home_score} : ${recent.away_score} ${recent.away}`;

  return `${statusbar()}${appbar()}
  <div class="content">
    <div class="hero">
      <img src="${BRAND_IMG}" alt="이닝메이트 팬 일러스트"/>
      <div class="copy">
        <h2>우리의 야구는, 함께 쌓인다.</h2>
        <p>가칭 <b>이닝메이트</b> · 2026 시즌 돌아보기</p>
      </div>
    </div>

    ${sectionHead("ticket", "내 시즌 티켓")}
    <div class="ticket notch">
      <div class="head">
        <div style="display:flex;gap:12px;align-items:center">
          ${characterImg(myTeam, mood, 64, "flex:none")}
          <div>
            <div class="label">${escapeHTML(user.nickname)} · ${escapeHTML(user.team_name || profile.team_name)}</div>
            <div class="big">${total}<span style="font-size:14px;color:var(--mute);margin-left:4px">경기</span></div>
          </div>
        </div>
        <div style="text-align:right">
          <div class="label">승 · 패 · 무</div>
          <div style="font-weight:800;font-size:18px;color:var(--forest)">${w} · ${l} · ${d}</div>
        </div>
      </div>
      <div class="divider"></div>
      <div class="head">
        <div>
          <div class="label">직관 승률</div>
          <div class="num-big">${wrPct}<span style="font-size:13px;color:var(--mute);margin-left:4px">(${w}/${wrN})</span></div>
        </div>
        <div style="text-align:right">
          <div class="label">레벨</div>
          <div style="font-weight:800;font-size:16px;color:var(--forest)">${levelLabel}</div>
          <div class="caption">${total >= 10 ? "직관 10회 달성" : "직관을 쌓아 레벨업"}</div>
        </div>
      </div>
      <div class="caption" style="margin-top:10px">승률은 승÷(승+패)예요. 무승부·취소·연기 경기는 빼고 계산해요.</div>
    </div>

    <button class="cta-primary accent" data-nav="record" style="margin-top:16px;min-height:52px">
      ${icon.plus}<span>직관 기록하기</span>
    </button>

    ${sectionHead("stadium", "최근 직관")}
    ${hasRecent ? `
    <div class="ticket recent-card" data-nav="verification" style="cursor:pointer" aria-label="최근 직관 인증 상세 보기">
      <div class="head" style="align-items:center">
        <div style="min-width:0">
          <span class="pill-k">${escapeHTML(recentDate)}</span>
          <div style="font-weight:800;font-size:17px;margin-top:6px;letter-spacing:-0.3px">${escapeHTML(recentScore)}</div>
          <div class="caption" style="margin-top:2px">${escapeHTML(recent.stadium)}</div>
        </div>
        <div class="row-tight" style="gap:6px;flex:none">
          <span class="result-big result-${recent.result || "W"}">${recent.result === "L" ? "패" : recent.result === "D" ? "무" : "승"}</span>
          <span style="color:var(--mute)">${icon.chevron}</span>
        </div>
      </div>
    </div>` : `
    <div class="ticket">
      ${stateBlock({ ic: "ticket", title: "아직 등록된 직관이 없어요", desc: "첫 직관을 기록하면 여기에 티켓이 쌓여요." })}
    </div>`}

    ${sectionHead("rank", "팀 순위")}
    <div class="ticket flush-table" id="home-standings">${renderStandingsHtml()}</div>

    ${sectionHead("clip", state.clips.mode === "all" || !state.clips.team ? "KBO 최신 쇼츠" : `${escapeHTML(state.clips.team)} 쇼츠`,
      `<span class="segments seg-compact" role="group" aria-label="쇼츠 범위">
        <button class="${state.clips.mode==="mine"?"active":""}" data-action="clips-mode" data-value="mine" aria-pressed="${state.clips.mode==="mine"}">내 팀</button>
        <button class="${state.clips.mode==="all"?"active":""}" data-action="clips-mode" data-value="all" aria-pressed="${state.clips.mode==="all"}">전체</button>
      </span>`)}
    <div id="home-clips">${renderClipsHtml()}</div>
  </div>
  ${tabbar("home")}${homeIndicator()}`;
}

// ---------------------------------------------------------------- 02 calendar
export function screen_calendar() {
  const [yStr, mStr] = state.calendarMonth.split("-");
  const y = +yStr, m = +mStr;  // 1..12
  const first = new Date(y, m-1, 1);
  const firstWeekday = (first.getDay() + 6) % 7; // 월=0
  const daysInMonth = new Date(y, m, 0).getDate();
  const cells = [];
  for (let i = 0; i < firstWeekday; i++) cells.push({ out: true });
  // attendances 기반 자료 우선. 없으면 샘플(septRecords, 9월만)
  const myByDate = {};
  if (state.attendances) {
    state.attendances.forEach(a => {
      if (!a.game_date.startsWith(state.calendarMonth)) return;
      const r = a.result;
      let label = "직", result = r || "C";
      if (r === "W") label = "승"; else if (r === "L") label = "패";
      else if (r === "D") label = "무";
      else if (a.status === "canceled") { label = "취소"; result = "C"; }
      else if (a.status === "postponed") { label = "연기"; result = "P"; }
      myByDate[a.game_date] = { result, label,
        game: `${a.home_team} ${a.home_score ?? "-"} : ${a.away_score ?? "-"} ${a.away_team}`,
        place: stadiumsMap[a.stadium_id] || a.stadium_id,
        memo: a.memo, attendance_id: a.id,
      };
    });
  } else if (state.calendarMonth === "2026-09") {
    Object.assign(myByDate, septRecords);
  }

  for (let d = 1; d <= daysInMonth; d++) {
    const key = `${y}-${String(m).padStart(2,"0")}-${String(d).padStart(2,"0")}`;
    cells.push({ d, key, rec: myByDate[key] });
  }
  while (cells.length % 7 !== 0) cells.push({ out: true });

  const dayNames = ["월","화","수","목","금","토","일"];
  const sel = state.calendarSelected;
  const selRec = myByDate[sel];
  const monthLabel = `${y}년 ${m}월`;
  const prevKey = m === 1 ? `${y-1}-12` : `${y}-${String(m-1).padStart(2,"0")}`;
  const nextKey = m === 12 ? `${y+1}-01` : `${y}-${String(m+1).padStart(2,"0")}`;

  return `${statusbar()}${appbar()}
  <div class="content">
    <div class="row" style="padding:4px 0 0">
      <h1 class="page-title" style="margin:0">${monthLabel}</h1>
      <div class="row-tight" style="gap:6px">
        <button class="chip icon-chip" data-action="cal-prev" data-value="${prevKey}" aria-label="${+prevKey.split("-")[1]}월로 이동">${icon.back}<span>${+prevKey.split("-")[1]}월</span></button>
        <button class="chip icon-chip" data-action="cal-next" data-value="${nextKey}" aria-label="${+nextKey.split("-")[1]}월로 이동"><span>${+nextKey.split("-")[1]}월</span>${icon.chevron}</button>
      </div>
    </div>
    <div class="caption">2026 시즌 돌아보기 · 이번 달 기록 ${Object.keys(myByDate).length}건</div>

    <div class="calendar-grid" style="margin-top:12px">
      ${dayNames.map(n => `<div class="cal-head">${n}</div>`).join("")}
      ${cells.map(c => {
        if (c.out) return `<div class="cal-cell out"></div>`;
        const selected = c.key === sel ? "selected" : "";
        const tag = c.rec ? `<span class="result-tag result-${c.rec.result}">${c.rec.label}</span>` : "";
        return `<div class="cal-cell ${selected}" data-action="cal-pick" data-value="${c.key}"><span class="d">${c.d}</span>${tag}</div>`;
      }).join("")}
    </div>

    ${sectionHead("calendarDay", `선택한 날짜 · ${escapeHTML(sel)}`)}
    ${selRec ? `
      <div class="ticket notch">
        <div class="head">
          <div>
            <span class="pill-k">${sel.replaceAll("-","·")}</span>
            <div style="font-weight:800;font-size:16px;margin-top:4px">${escapeHTML(selRec.game || "")}</div>
            <div class="caption">${escapeHTML(selRec.place || "")}</div>
          </div>
          <span class="result-big result-${selRec.result}">${selRec.label}</span>
        </div>
        ${selRec.memo ? `<div class="divider"></div><div class="caption">${escapeHTML(selRec.memo)}</div>` : ""}
        ${selRec.attendance_id ? `
        <div style="display:flex;gap:8px;margin-top:10px">
          <button class="cta-ghost" data-action="record-edit" data-value="${selRec.attendance_id}" style="flex:1">${icon.edit}수정</button>
          <button class="cta-ghost danger" data-action="record-delete" data-value="${selRec.attendance_id}" style="flex:1">${icon.trash}삭제</button>
        </div>` : ""}
      </div>` : `
      <div class="ticket">${stateBlock({ ic: "ticket", title: "이 날짜에는 기록이 없어요", desc: "아래 버튼으로 이 날의 직관을 남겨 보세요.", compact: true })}</div>`}

    <button class="cta-primary accent" data-action="record-new-at" data-value="${sel}" style="margin-top:14px">
      ${icon.plus}<span>이 날짜로 기록하기</span>
    </button>

    <div class="note" style="margin-top:16px">
      결과는 색과 함께 <b>승·패·무·취소·연기</b> 글자로도 표시해요.
      취소·연기 경기는 승률 계산에서 빠져요.
    </div>
  </div>
  ${tabbar("calendar")}${homeIndicator()}`;
}

// ---------------------------------------------------------------- 03 clubhouse
const PRIVACY_LABEL = {
  public: "전체 공개",
  friends: "친구 공개 (맞팔)",
  private: "비공개",
};
const RESULT_LABEL = { W: "승", L: "패", D: "무" };
const FEED_SCOPES = [
  { id: "friends", label: "친구 (맞팔)" },
  { id: "following", label: "팔로잉" },
];
const CONN_KINDS = [
  { id: "friends", label: "맞팔 친구" },
  { id: "following", label: "내가 팔로우" },
  { id: "followers", label: "날 팔로우" },
];
const REPORT_REASONS = [
  { id: "spam", label: "스팸·광고" },
  { id: "harassment", label: "괴롭힘·혐오" },
  { id: "privacy", label: "개인정보 노출" },
  { id: "other", label: "기타" },
];

function relationBadge(rel) {
  if (!rel) return "";
  if (rel.is_friend) return `<span class="sns-badge sns-badge-friend">친구</span>`;
  if (rel.following && rel.follows_you) return `<span class="sns-badge sns-badge-friend">친구</span>`;
  if (rel.following) return `<span class="sns-badge">팔로잉</span>`;
  if (rel.follows_you) return `<span class="sns-badge sns-badge-mute">날 팔로우</span>`;
  return "";
}

function followButton(user) {
  const rel = user.relation || {};
  const pending = state.social.pending[`follow:${user.id}`];
  if (rel.following) {
    return `<button class="chip" data-action="social-unfollow" data-value="${escapeHTML(String(user.id))}" ${pending?"disabled":""} aria-label="${escapeHTML(user.nickname||"")} 팔로우 취소">${pending?"취소 중":`${icon.following}팔로잉`}</button>`;
  }
  return `<button class="chip on" data-action="social-follow" data-value="${escapeHTML(String(user.id))}" ${pending?"disabled":""} aria-label="${escapeHTML(user.nickname||"")} 팔로우">${pending?"요청 중":`${icon.follow}팔로우`}</button>`;
}

function blockButton(user) {
  const pending = state.social.pending[`block:${user.id}`];
  return `<button class="chip" data-action="social-block" data-value="${escapeHTML(String(user.id))}" data-label="${escapeHTML(user.nickname||"")}" ${pending?"disabled":""}>${pending?"차단 중":"차단"}</button>`;
}

function reportButton(targetType, targetId, label) {
  return `<button class="chip" data-action="social-report-open" data-target-type="${targetType}" data-value="${escapeHTML(String(targetId))}" data-label="${escapeHTML(label||"")}">신고</button>`;
}

function renderUserRow(user, opts = {}) {
  const rel = user.relation || {};
  const isSelf = state.myProfile && state.myProfile.id === user.id;
  if (isSelf) return "";
  return `
    <div class="list-row" data-user-row="${escapeHTML(String(user.id))}">
      <span class="avatar">${escapeHTML((user.nickname||"?")[0])}</span>
      <div class="main">
        <div class="name">
          <span>${escapeHTML(user.nickname||"")}</span>
          ${user.team_code ? `<span class="pill-k">${escapeHTML(user.team_code)}</span>` : ""}
          ${relationBadge(rel)}
        </div>
      </div>
      <div class="actions">
        ${opts.includeFollow !== false ? followButton(user) : ""}
        ${opts.includeBlock !== false ? blockButton(user) : ""}
      </div>
    </div>`;
}

function renderFeedItem(item) {
  const a = item.author || {};
  const g = item.game || {};
  const isOwn = state.myProfile && state.myProfile.id === a.id;
  const resultTag = item.result && RESULT_LABEL[item.result]
    ? `<span class="result-tag result-${item.result}">${RESULT_LABEL[item.result]}</span>`
    : "";
  const privacy = PRIVACY_LABEL[item.privacy] || item.privacy || "";
  const scoreStr = (g.home_score == null || g.away_score == null)
    ? `${escapeHTML(g.home_team||"")} vs ${escapeHTML(g.away_team||"")}`
    : `${escapeHTML(g.home_team||"")} ${g.home_score} : ${g.away_score} ${escapeHTML(g.away_team||"")}`;
  const seatStr = item.seat_private
    ? `좌석 비공개`
    : (item.seat ? `좌석 ${escapeHTML(item.seat)}` : "좌석 미입력");
  const memoBlock = item.memo
    ? `<div class="feed-memo">${escapeHTML(item.memo)}</div>`
    : "";
  const actions = isOwn ? "" : `
    <div class="row-tight feed-actions">
      ${reportButton("attendance", item.id, `${a.nickname||""}의 기록`)}
      ${blockButton(a)}
    </div>`;
  return `
    <div class="ticket feed-card" data-feed-item="${escapeHTML(String(item.id))}" data-author-id="${escapeHTML(String(a.id||""))}">
      <div class="row-tight" style="gap:12px;align-items:flex-start">
        <span class="avatar">${escapeHTML((a.nickname||"?")[0])}</span>
        <div style="flex:1;min-width:0">
          <div class="feed-name">
            <span>${escapeHTML(a.nickname||"")}</span>
            ${a.team_code ? `<span class="pill-k">${escapeHTML(a.team_code)}</span>` : ""}
            ${isOwn ? `<span class="sns-badge sns-badge-me">내 기록</span>` : relationBadge(a.relation)}
          </div>
          <div class="feed-game">${scoreStr}</div>
          <div class="caption">${escapeHTML(g.game_date||"")}${item.cheer_team ? ` · 응원 ${escapeHTML(item.cheer_team)}`:""} · ${escapeHTML(seatStr)} · ${escapeHTML(privacy)}</div>
        </div>
        ${resultTag ? `<span class="feed-result">${resultTag}</span>` : ""}
      </div>
      ${memoBlock}
      ${actions}
    </div>`;
}

function renderFeedPane() {
  const f = state.social.feed;
  const scope = state.social.feedScope;
  const segs = FEED_SCOPES.map(s =>
    `<button class="${scope===s.id?"active":""}" data-action="social-feed-scope" data-value="${s.id}">${escapeHTML(s.label)}</button>`
  ).join("");
  // capture=1 (스냅샷 전용)에서는 디자인 결정성을 위해 샘플 미리보기를 출력한다.
  // 라벨에 '샘플'을 명시하여 실제 피드로 오인하지 않게 한다.
  const isCapture = typeof document !== "undefined" && document.body && document.body.classList.contains("capture");
  let listHtml;
  if (isCapture && (!f.items || f.items.length === 0)) {
    const sampleHtml = friendsFeed.map(fs => `
      <div class="ticket feed-card">
        <div class="row-tight" style="gap:12px">
          <span class="avatar">${escapeHTML(fs.avatar)}</span>
          <div style="flex:1">
            <div class="feed-name">${escapeHTML(fs.who)} <span class="pill-k">${escapeHTML(fs.team)}</span> <span class="badge-sample">샘플</span></div>
            <div class="caption">${escapeHTML(fs.chip)}</div>
          </div>
        </div>
        <div class="feed-memo">${escapeHTML(fs.msg)}</div>
      </div>`).join("");
    listHtml = sampleHtml;
  }
  else if (f.loading && !f.items) listHtml = `<div class="ticket feed-card">${skeletonRows(3)}</div>`;
  else if (f.error) listHtml = `<div class="ticket feed-card">${stateBlock({ ic: "friend", kind: "error", title: "피드를 불러오지 못했어요", desc: escapeHTML(f.error) })}<button class="chip" data-action="social-feed-reload" style="margin-top:4px;width:100%">다시 시도</button></div>`;
  else if (!f.items || f.items.length === 0) listHtml = `<div class="ticket feed-card">${stateBlock({ ic: "friend", title: `아직 ${escapeHTML(scope==="friends"?"친구":scope==="following"?"팔로잉":"공개")} 피드가 비어 있어요`, desc: "친구 탭에서 팔로우하면 친구의 직관 기록이 여기에 보여요." })}</div>`;
  else listHtml = f.items.map(renderFeedItem).join("");
  const more = f.next_cursor ? `<button class="cta-ghost" data-action="social-feed-more" style="width:100%;margin-top:10px" ${f.loading?"disabled":""}>${f.loading?"불러오는 중…":"더 보기"}</button>` : "";
  return `
    <div class="segments sns-sub-segments" style="margin:8px 0" id="seg-feed-scope">${segs}</div>
    <div class="row" style="padding:2px 0;gap:8px">
      <span class="caption">새 기록은 새로고침으로 불러와요.</span>
      <button class="chip icon-chip" data-action="social-feed-reload">${icon.refresh}새로고침</button>
    </div>
    <div id="sns-feed-list">${listHtml}</div>
    ${more}`;
}

function renderFriendPane() {
  const s = state.social.search;
  const c = state.social.connections;
  const b = state.social.blocks;
  const kinds = CONN_KINDS.map(k =>
    `<button class="${c.kind===k.id?"active":""}" data-action="social-conn-kind" data-value="${k.id}">${escapeHTML(k.label)}</button>`
  ).join("");
  const searchListHtml = renderSearchListHtml();

  const connListHtml = renderConnListHtml();
  const connMore = c.next_cursor ? `<button class="chip" data-action="social-conn-more" style="margin-top:8px;width:100%" ${c.loading?"disabled":""}>${c.loading?"불러오는 중…":"더 보기"}</button>` : "";

  const blockListHtml = renderBlocksListHtml();

  return `
    ${sectionHead("search", "친구 찾기")}
    <div class="ticket flush-table">
      <div class="form-row" style="margin:0">
        <label for="sns-search">닉네임 검색</label>
        <div class="search-field">${icon.search}
          <input id="sns-search" type="search" enterkeyhint="search" placeholder="닉네임 2자 이상" autocomplete="off" value="${escapeHTML(s.q||"")}" />
        </div>
        <div class="hint">입력을 멈추면 바로 검색해요.</div>
      </div>
      <div id="sns-search-list" style="margin-top:8px">${searchListHtml}</div>
    </div>

    ${sectionHead("trend", "팔로우한 친구 직관 승률")}
    <div class="ticket flush-table"><div id="sns-following-stats">${renderFollowingStatsHtml()}</div></div>

    ${sectionHead("friend", "연결")}
    <div class="segments sns-sub-segments" id="seg-conn">${kinds}</div>
    <div class="ticket flush-table" style="margin-top:8px"><div id="sns-conn-list">${connListHtml}</div>${connMore}</div>

    ${sectionHead("block", "차단 목록")}
    <div class="ticket flush-table"><div id="sns-blocks-list">${blockListHtml}</div></div>
    <div class="caption" style="margin-top:8px;line-height:1.5">차단을 해제해도 이전 팔로우 관계는 자동으로 돌아오지 않아요.</div>`;
}

function renderReportModal() {
  const r = state.social.report;
  if (!r.open) return "";
  const options = REPORT_REASONS.map(x =>
    `<label class="radio-chip">
      <input type="radio" name="sns-report-reason" value="${x.id}" ${r.reason===x.id?"checked":""}/> ${escapeHTML(x.label)}
    </label>`
  ).join("");
  return `
    <div class="sns-modal-backdrop">
      <div class="sns-modal" role="dialog" aria-label="신고">
        <div style="font-weight:800;font-size:17px;margin-bottom:4px">신고하기</div>
        <div class="caption" style="margin-bottom:10px">${escapeHTML(r.open.target_type==="user"?"사용자":"기록")} · ${escapeHTML(r.open.label||"")}</div>
        <div class="form-row" style="margin:0">
          <label>사유</label>
          <div style="display:flex;flex-wrap:wrap;gap:6px" id="sns-report-reasons" role="radiogroup" aria-label="신고 사유">${options}</div>
        </div>
        <div class="form-row">
          <label for="sns-report-detail">자세한 내용 (선택, 최대 1000자)</label>
          <textarea id="sns-report-detail" maxlength="1000" placeholder="예: 같은 내용을 반복해서 올려요">${escapeHTML(r.detail||"")}</textarea>
        </div>
        <div class="caption" id="sns-report-msg" role="status" aria-live="polite">${escapeHTML(r.msg||"")}</div>
        <div class="form-actions">
          <button class="btn-primary" data-action="social-report-submit" ${r.submitting?"disabled":""}>${r.submitting?"보내는 중…":"신고 보내기"}</button>
          <button class="btn-link" data-action="social-report-cancel">취소</button>
        </div>
      </div>
    </div>`;
}

export function renderFeedPaneHtml() { return renderFeedPane(); }
export function renderReportModalHtml() { return renderReportModal(); }
export function renderSearchListHtml() {
  const s = state.social.search;
  if (s.loading) return skeletonRows(2);
  if (s.error) return stateBlock({ ic: "search", kind: "error", title: "검색하지 못했어요", desc: escapeHTML(s.error), compact: true });
  if (!s.q) return `<div class="caption" style="line-height:1.5">나, 차단한 사용자, 비공개 계정은 검색되지 않아요.</div>`;
  if (s.q.length < 2) return `<div class="caption">2자 이상 입력해 주세요.</div>`;
  if (!s.items || s.items.length === 0) return stateBlock({ ic: "search", title: `“${escapeHTML(s.q)}” 검색 결과가 없어요`, desc: "닉네임을 다시 확인해 주세요.", compact: true });
  return s.items.map(u => renderUserRow(u, { includeBlock: true })).join("");
}
export function renderConnListHtml() {
  const c = state.social.connections;
  if (c.loading && !c.items) return skeletonRows(2);
  if (c.error) return stateBlock({ ic: "friend", kind: "error", title: "목록을 불러오지 못했어요", desc: escapeHTML(c.error), compact: true });
  if (!c.items || c.items.length === 0) return stateBlock({ ic: "friend", title: `아직 ${escapeHTML(CONN_KINDS.find(k=>k.id===c.kind)?.label||"")} 목록이 비어 있어요`, compact: true });
  return c.items.map(u => renderUserRow(u, { includeBlock: true })).join("");
}
export function renderBlocksListHtml() {
  const b = state.social.blocks;
  if (b.loading && !b.items) return skeletonRows(2);
  if (b.error) return stateBlock({ ic: "block", kind: "error", title: "차단 목록을 불러오지 못했어요", desc: escapeHTML(b.error), compact: true });
  if (!b.items || b.items.length === 0) return stateBlock({ ic: "block", title: "차단한 사용자가 없어요", compact: true });
  return b.items.map(u => `
    <div class="list-row" data-user-row="${escapeHTML(String(u.id))}">
      <span class="avatar">${escapeHTML((u.nickname||"?")[0])}</span>
      <div class="main">
        <div class="name">${escapeHTML(u.nickname||"")} ${u.team_code?`<span class="pill-k">${escapeHTML(u.team_code)}</span>`:""}</div>
      </div>
      <button class="chip" data-action="social-unblock" data-value="${escapeHTML(String(u.id))}" ${state.social.pending[`unblock:${u.id}`]?"disabled":""}>${state.social.pending[`unblock:${u.id}`]?"해제 중":"차단 해제"}</button>
    </div>`).join("");
}

export function screen_clubhouse() {
  const sub = state.social.subtab || "feed";
  const paneHtml = {
    feed: renderFeedPane(),
    friend: renderFriendPane(),
    crew: renderCrewPreviewPane(),
    rank: renderRankPreviewPane(),
  };
  const segBtn = (id, label) =>
    `<button class="${sub===id?"active":""}" data-seg="${id}">${escapeHTML(label)}</button>`;

  return `${statusbar()}${appbar()}
  <div class="content">
    <h1 class="page-title">클럽하우스</h1>
    <div class="segments" id="seg-club" style="margin-top:8px">
      ${segBtn("feed","피드")}${segBtn("friend","친구")}${segBtn("crew","크루")}${segBtn("rank","랭킹")}
    </div>

    <div data-pane="feed" ${sub==="feed"?"":"hidden"}>${paneHtml.feed}</div>
    <div data-pane="friend" ${sub==="friend"?"":"hidden"}>${paneHtml.friend}</div>
    <div data-pane="crew" ${sub==="crew"?"":"hidden"}>${paneHtml.crew}</div>
    <div data-pane="rank" ${sub==="rank"?"":"hidden"}>${paneHtml.rank}</div>
  </div>
  ${renderReportModal()}
  ${tabbar("clubhouse")}${homeIndicator()}`;
}

// Original 12-screen clubhouse renderer, preserved verbatim from HEAD
// screens.js for the design/capture pipeline. It MUST NOT call any live SNS
// APIs or touch real-user state; it only reads fixtures (friendsFeed, crews,
// rankings) so PNG regeneration / board.html / design.html stay deterministic
// even if the live SNS layout changes. The live clubhouse is screen_clubhouse.
export function screen_clubhouse_capture() {
  const feed = friendsFeed.map(f => `
    <div class="ticket feed-card">
      <div class="row-tight" style="gap:12px">
        <span class="avatar">${escapeHTML(f.avatar)}</span>
        <div style="flex:1">
          <div class="feed-name">${escapeHTML(f.who)} <span class="pill-k">${escapeHTML(f.team)}</span></div>
          <div class="caption">${escapeHTML(f.chip)}</div>
        </div>
      </div>
      <div class="feed-memo">${escapeHTML(f.msg)}</div>
    </div>`).join("");

  const crewCards = crews.map(c => `
    <div class="ticket feed-card" data-nav="crew-chat" style="cursor:pointer">
      <div class="list-row" style="min-height:0;padding:0">
        <span class="avatar">${escapeHTML(c.name[0])}</span>
        <div class="main">
          <div class="name">${escapeHTML(c.name)}</div>
          <div class="caption">멤버 ${c.members}명 · ${escapeHTML(c.badge)}</div>
        </div>
        <span style="color:var(--mute)">${icon.chevron}</span>
      </div>
    </div>`).join("");

  const top5 = rankings.winrate.slice(0, 5).map((r, i) => rankRow(r, i, `${r.value.toFixed(1)}%`, `${r.n}경기`)).join("");

  return `${statusbar()}${appbar()}
  <div class="content">
    <h1 class="page-title">클럽하우스</h1>
    <div class="segments" id="seg-club" style="margin-top:8px">
      <button class="active" data-seg="feed">피드</button>
      <button data-seg="friend">친구</button>
      <button data-seg="crew">크루</button>
      <button data-seg="rank">랭킹</button>
    </div>

    <div data-pane="feed">
      ${sectionHead("friend", "같은 경기 본 친구", '<span class="badge-virtual">샘플</span>')}
      ${feed}
    </div>

    <div data-pane="friend" hidden>
      ${sectionHead("search", "친구 찾기")}
      <div class="ticket flush-table">
        <div class="form-row" style="margin:0">
          <label for="friend-search">닉네임</label>
          <div class="search-field">${icon.search}<input id="friend-search" type="search" placeholder="예: 문득야구" /></div>
          <div class="hint" id="friend-search-result">10대 보호를 위해 1:1 DM은 없고, 좌석은 기본으로 비공개예요.</div>
        </div>
      </div>
    </div>

    <div data-pane="crew" hidden>
      ${sectionHead("club", "내 크루")}
      ${crewCards}
    </div>

    <div data-pane="rank" hidden>
      ${sectionHead("rank", "랭킹 미리보기", '<span class="caption">승률 · 10경기 이상</span>')}
      <div class="ticket flush-table">${top5}</div>
      <button class="cta-ghost" data-nav="ranking" style="margin-top:12px;width:100%">전체 랭킹 보기${icon.chevron}</button>
    </div>

    <div class="note" style="margin-top:14px">
      피드·친구·크루는 <b>미리보기용 샘플</b>이에요.
    </div>
  </div>
  ${tabbar("clubhouse")}${homeIndicator()}`;
}

function renderCrewPreviewPane() {
  const crewCards = crews.map(c => `
    <div class="ticket feed-card">
      <div class="list-row" style="min-height:0;padding:0">
        <span class="avatar">${escapeHTML(c.name[0])}</span>
        <div class="main">
          <div class="name">${escapeHTML(c.name)}</div>
          <div class="caption">샘플 · 멤버 ${c.members}명 · ${escapeHTML(c.badge)}</div>
        </div>
      </div>
    </div>`).join("");
  return `
    ${sectionHead("club", "크루", '<span class="badge-preview">준비 중</span>')}
    <div class="note">크루(그룹 채팅·멤버십)는 이번 1차 버전에 들어 있지 않아요. 아래 카드는 디자인 미리보기용 샘플이고, 실제 멤버나 메시지가 아니에요.</div>
    ${crewCards}`;
}

function renderRankPreviewPane() {
  const fs = state.followingStats.items;
  return `
    ${sectionHead("rank", "랭킹")}
    <div class="note">친구 랭킹과 크루 랭킹을 따로 볼 수 있어요. 나와 연결된 사람만 나와요.</div>
    ${fs && fs.length ? `<div class="caption" style="margin-top:10px">팔로우한 친구 ${fs.length}명과 비교해요.</div>` : ""}
    <button class="cta-ghost" data-nav="ranking" style="margin-top:12px;width:100%">친구·크루 랭킹 보기${icon.chevron}</button>`;
}

// ---------------------------------------------------------------- 04 discovery
export function screen_discovery() {
  const H = state.heroes;
  const kinds = [["win","승리투수"],["save","세이브"],["hr","홈런"],["hit","안타"]];
  const seg = kinds.map(([k, label]) =>
    `<button class="${H.kind===k?"active":""}" data-action="hero-kind" data-value="${k}" aria-pressed="${H.kind===k}">${label}</button>`).join("");
  const d = H.data;
  let list;
  if (!d) list = stateBlock({ ic: "trend", title: "불러오는 중", compact: true });
  else if (!d.items.length) list = stateBlock({ ic: "trend",
    title: d.wins ? `이긴 경기의 ${escapeHTML(d.label)} 기록이 아직 없어요` : "아직 직관 승리가 없어요",
    desc: d.wins ? "공식 기록이 적재되면 채워져요." : "응원팀이 이긴 날을 기록하면 주역이 나와요.", compact: true });
  else list = d.items.map(i => `
    <div class="list-row">
      <span class="rank-no ${i.rank === 1 ? "" : i.rank === 2 ? "r2" : i.rank === 3 ? "r3" : "rn"}">${i.rank}</span>
      <div class="main">
        <div class="name">${escapeHTML(i.player_name)} <span class="pill-k">${escapeHTML(i.team_code)}</span></div>
        <div class="caption" style="margin-top:2px">${i.games.slice(0, 3).map(escapeHTML).join(" · ")}${i.games.length > 3 ? ` 외 ${i.games.length - 3}경기` : ""}</div>
      </div>
      <div style="font-weight:900;color:var(--forest);flex:none">${escapeHTML(i.value)}</div>
    </div>`).join("");
  return `${statusbar()}${appbar()}
  <div class="content">
    <h1 class="page-title">선수탐색</h1>
    <div class="caption page-sub"><span>내가 간 날 응원팀이 이긴 경기 기준</span>${d && d.sample ? '<span class="badge-sample">샘플</span>' : ""}</div>

    ${sectionHead("trend", "내 승리의 주역")}
    <div class="segments" id="seg-disc" style="margin-bottom:12px">${seg}</div>

    <div class="ticket flush-table">${list}</div>
    ${d ? `<div class="caption" style="margin-top:6px">${escapeHTML(d.note)}</div>` : ""}

    ${sectionHead("disc", "유사 선수 추천", '<span class="badge-preview">3차 미리보기</span>')}
    <div class="ticket">
      <div class="locked-row">
        <span class="locked-ic">${icon.lock}</span>
        <div>
          <div style="font-weight:800">유사 선수 추천</div>
          <div class="caption">데이터를 검증한 뒤 공개할 예정이에요.</div>
        </div>
      </div>
    </div>

    <div class="note" style="margin-top:16px">
      공식 박스스코어가 적재되기 전에는 데모 경기의 가명 선수(샘플)만 보여요.
    </div>
  </div>
  ${tabbar("discovery")}${homeIndicator()}`;
}

// ---------------------------------------------------------------- 05 my
export function screen_my() {
  const hasServer = state.stats !== null && state.stats !== undefined;
  const s = state.stats || profile;
  const stadiumCount = s.stadium_count ?? (hasServer ? 0 : profile.stadium_count);
  const stadiumIds = (s.stadium_ids ?? (hasServer ? [] : profile.stadiums));
  const stamps = ["GWJ","SJM","ICM","CWM","BSS","DGS","SWK","DJH","GGC"];
  const owned = new Set(stadiumIds);
  const total = s.total ?? profile.total;
  const w = s.wins ?? profile.wins;
  const wrN = s.winrate_n ?? profile.winrate_den;
  const wrPct = hasServer ? (s.winrate_pct || "—") : profile.winrate_str;
  const level = s.level ?? profile.level;
  const levelNames = { 1: "레벨 1 · 새싹 팬", 2: "레벨 2 · 활동 팬", 3: "레벨 3 · 열혈 팬", 4: "레벨 4 · 전설 팬" };
  const levelLabel = levelNames[level] || `레벨 ${level}`;
  const user = state.signupUser || { nickname: profile.nickname, team_name: profile.team_name };
  const selectedTeam = state.myProfile?.team_code || profile.team;
  const selectedPrivacy = state.myProfile?.privacy || "friends";

  return `${statusbar()}${appbar()}
  <div class="content">
    <h1 class="page-title">마이</h1>
    <div class="ticket notch">
      <div class="row" style="padding:0">
        <div class="row-tight" style="gap:12px">
          ${characterImg(selectedTeam, "default", 72, "border-radius:18px;background:var(--card);border:1px solid var(--line);flex:none")}
          <div>
            <div style="font-weight:900;font-size:17px">${escapeHTML(user.nickname)}</div>
            <div class="caption">${escapeHTML(user.team_name || profile.team_name)} · ${escapeHTML(levelLabel)}</div>
            <div class="caption">직관 ${total} · 승률 ${wrPct} (${w}/${wrN})</div>
          </div>
        </div>
      </div>
      <div class="caption" style="margin-top:8px">
        내 응원 캐릭터 <b>${escapeHTML(CHARACTER_NAME[selectedTeam] || "")}</b> · 응원팀을 바꾸면 캐릭터도 바뀌어요.
      </div>
    </div>

    ${renderMyInsights()}

    ${sectionHead("passport", "구장 정복 패스포트", '<span class="badge-sample">샘플</span>')}
    <div class="stamp-grid">
      ${stamps.map(sid => `<div class="stamp ${owned.has(sid) ? "on" : ""}" aria-label="${escapeHTML(stadiumsMap[sid] || sid)} ${owned.has(sid) ? "방문함" : "미방문"}">${owned.has(sid) ? `<span class="stamp-check">${icon.shield}</span>` : ""}${escapeHTML(stadiumsMap[sid] || sid)}</div>`).join("")}
    </div>
    <div class="caption" style="margin-top:8px">KBO 9개 홈구장 기준이에요 (LG·두산은 잠실 공유) · 방문 ${stadiumCount}곳</div>

    ${sectionHead("", "설정")}
    <div class="ticket">
      <div class="form-row">
        <label>응원팀</label>
        <select id="my-team">
          ${["KIA","LG","두산","SSG","NC","롯데","삼성","KT","한화","키움"]
            .map(t => `<option ${t===selectedTeam?"selected":""}>${t}</option>`).join("")}
        </select>
      </div>
      <div class="form-row">
        <label>기본 공개범위</label>
        <select id="my-privacy">
          <option value="friends" ${selectedPrivacy==="friends"?"selected":""}>친구 공개 (기본 · 10대 안전)</option>
          <option value="private" ${selectedPrivacy==="private"?"selected":""}>나만 보기</option>
          <option value="public" ${selectedPrivacy==="public"?"selected":""}>전체 공개</option>
        </select>
      </div>
      <div class="row">
        <div>데모 데이터 초기화</div>
        <button class="chip" id="btn-reset">초기화</button>
      </div>
      <div class="row">
        <div>로컬 토큰·채팅 지우기</div>
        <button class="chip" id="btn-local-clear">지우기</button>
      </div>
      <div class="row">
        <div>로그아웃</div>
        <button class="chip" id="btn-logout" type="button">로그아웃</button>
      </div>
      <div id="my-save-msg" class="caption"></div>
    </div>

    <div class="note" style="margin-top:14px">
      이 화면은 미리보기예요. 본인/연령 인증과 결제는 아직 포함되지 않아요.
    </div>
  </div>
  ${tabbar("my")}${homeIndicator()}`;
}

// ---------------------------------------------------------------- 06 record
export function screen_record() {
  const f = state.recordForm;
  const games = state.gamesForDate || [];
  const gameOpts = games.length ? games.map(g => {
    const label = `${g.home_team} vs ${g.away_team} · ${stadiumsMap[g.stadium_id] || g.stadium_id}` +
                  (g.doubleheader_no ? ` (DH${g.doubleheader_no})` : "") +
                  (g.status !== "scheduled" && g.status !== "final" ? ` [${g.status}]` : "");
    return `<option value="${escapeHTML(g.id)}" ${g.id===f.game_id?"selected":""}>${escapeHTML(label)}</option>`;
  }).join("") : `<option value="${escapeHTML(f.game_id)}">선택된 기본 경기</option>`;

  const selectedGame = games.find(g => g.id === f.game_id);
  const cheerOpts = selectedGame
    ? [selectedGame.home_team, selectedGame.away_team].map(t =>
        `<option value="${escapeHTML(t)}" ${t===f.cheer_team?"selected":""}>${escapeHTML(t)}</option>`).join("")
    : `<option value="KIA">KIA</option>`;

  return `${statusbar()}
  ${backbar(f.editing_id ? "기록 수정" : "직관 기록하기", "calendar")}
  <div class="content no-nav">
    <div class="caption form-intro"><span class="badge-sample">미리보기</span><span>2026 시즌 · 나의 직관 기록</span></div>

    <div class="form-card">
      <div class="form-row">
        <label for="rec-date">${icon.calendarDay}날짜</label>
        <input id="rec-date" type="date" value="${escapeHTML(f.date)}" min="2026-03-01" max="2026-11-30"/>
      </div>

      <div class="form-row">
        <label for="rec-game">${icon.stitch}경기</label>
        <select id="rec-game">${gameOpts}</select>
        <div class="hint">선택한 날짜의 KBO 경기만 보여요. 더블헤더는 DH1·DH2로 나눠 표시해요.</div>
      </div>

      <div class="form-row">
        <label for="rec-cheer">${icon.jersey}응원팀</label>
        <select id="rec-cheer">${cheerOpts}</select>
        <div class="hint">이 경기에 나선 두 팀 중에서 고를 수 있어요.</div>
      </div>
    </div>

    <div class="form-card">
      <div class="form-row">
        <label for="rec-seat">${icon.seat}좌석</label>
        <input id="rec-seat" placeholder="예: 3루 내야 305블록" value="${escapeHTML(f.seat)}"/>
        <label class="check-row">
          <input id="rec-seatprivate" type="checkbox" ${f.seat_private?"checked":""}/> 좌석 비공개 (기본)
        </label>
      </div>

      <div class="form-row">
        <label for="rec-memo">${icon.memo}메모</label>
        <textarea id="rec-memo" placeholder="오늘의 직관을 한 줄로 남겨 보세요">${escapeHTML(f.memo)}</textarea>
        <div class="hint">최대 500자</div>
      </div>

      <div class="form-row">
        <label for="rec-privacy">${icon.eye}공개범위</label>
        <select id="rec-privacy">
          <option value="friends" ${f.privacy==="friends"?"selected":""}>친구 공개 (권장)</option>
          <option value="private" ${f.privacy==="private"?"selected":""}>나만 보기</option>
          <option value="public" ${f.privacy==="public"?"selected":""}>전체 공개</option>
        </select>
      </div>
    </div>

    <div class="form-card">
      <div class="form-row">
        <label>${icon.camera}사진 첨부 <span class="badge-preview" style="margin-left:2px">준비 중</span></label>
        <button class="cta-ghost photo-slot" disabled aria-disabled="true">${icon.camera}<span>사진 선택은 다음 버전에서 열려요</span></button>
        <div class="hint">사진만으로 실제 방문을 보장하지는 않아요. 사진 없이도 저장돼요.</div>
      </div>
    </div>

    <div id="save-msg" class="caption">${escapeHTML(state.recordSaveMsg)}</div>
  </div>
  <div class="sticky-footer">
    <button class="cta-ghost" data-nav="calendar">취소</button>
    <button class="cta-primary accent" id="btn-save-record">${f.editing_id ? "수정 저장" : "저장"}</button>
  </div>`;
}

// ---------------------------------------------------------------- 07 crew-chat
export function screen_crew_chat() {
  const list = chatMessages.map(m => {
    if (m.kind === "ticket") {
      return `<div class="chat-row"><span class="avatar">${escapeHTML(m.who[0])}</span>
        <div class="bubble in" style="background:#F2F8E0;border-color:#C5DF60">
          <div style="font-weight:800;margin-bottom:2px">${escapeHTML(m.who)}</div>
          <div>${escapeHTML(m.text)}</div>
          <div class="caption" style="margin-top:4px">공유된 직관 티켓</div>
        </div></div>`;
    }
    if (m.side === "me") {
      return `<div class="chat-row me"><div class="bubble me">${escapeHTML(m.text)}</div></div>`;
    }
    return `<div class="chat-row"><span class="avatar">${escapeHTML(m.who[0])}</span>
      <div class="bubble in"><div style="font-weight:800;font-size:11px;color:var(--mute);margin-bottom:2px">${escapeHTML(m.who)}</div>${escapeHTML(m.text)}</div></div>`;
  }).join("");

  return `${statusbar()}
  ${backbar(`광주본진메이트 · ${crews[0].members}명`, "clubhouse")}
  <div class="content no-nav" id="chat-content">
    <div class="caption page-sub"><span class="badge-sample">샘플 데이터</span><span>이 기기에만 저장되는 대화 예시예요</span></div>
    <div class="chat-list" id="chat-list">${list}</div>
  </div>
  <div class="composer">
    <input id="chat-input" placeholder="메시지 입력" maxlength="300" aria-label="메시지"/>
    <button id="chat-send" aria-label="메시지 보내기">${icon.send}</button>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 08 ranking
export function screen_ranking() {
  const f = state.rankingFilters;
  const data = state.rankingData;
  const seg = (sc, label) => `<button class="${f.scope===sc?"active":""}" data-action="rank-scope" data-value="${sc}" aria-pressed="${f.scope===sc}">${label}</button>`;
  const chip = (m, label) => `<button class="chip ${f.metric===m?"on":""}" data-action="rank-metric" data-value="${m}">${label}</button>`;
  const valueOf = (e) => f.metric === "winrate"
    ? (e.winrate_n ? e.winrate_pct : "—")
    : f.metric === "count" ? `${e.games}경기` : `${e.stadiums}곳`;
  const subOf = (e) => f.metric === "winrate" ? `${e.wins}승 ${e.losses}패` : "";

  let body;
  if (f.scope === "crew") {
    const cl = state.crewList;
    if (cl === null) body = stateBlock({ ic: "rank", title: "크루 정보를 불러오는 중", compact: true });
    else if (cl === "off") body = stateBlock({ ic: "rank", title: "크루 랭킹은 크루 기능과 함께 열려요", desc: "1차 테스트본에는 크루 만들기·초대가 아직 포함되지 않았어요.", compact: true });
    else if (!cl.length) body = stateBlock({ ic: "rank", title: "아직 속한 크루가 없어요", desc: "크루에 들어가면 크루원끼리 순위를 볼 수 있어요.", compact: true });
    else {
      const crewChips = cl.map(c => `<button class="chip ${f.crew_id===c.id?"on":""}" data-action="rank-crew" data-value="${c.id}">${escapeHTML(c.name)}</button>`).join("");
      const rows = !data ? stateBlock({ ic: "rank", title: "불러오는 중", compact: true })
        : (data.items || []).map((e, i) => rankRow(
            { nickname: e.user.nickname, team: e.user.team_code, me: e.me },
            e.rank ? e.rank - 1 : i, valueOf(e), e.rank ? subOf(e) : "승률 순위 대상 아님")).join("")
          || stateBlock({ ic: "rank", title: "크루원 기록이 없어요", compact: true });
      body = `<div class="chips" style="margin-bottom:8px">${crewChips}</div><div class="ticket flush-table">${rows}</div>`;
    }
  } else {
    const rows = !data ? stateBlock({ ic: "rank", title: "불러오는 중", compact: true })
      : (data.items || []).map(e => rankRow(
          { nickname: e.nickname, team: e.team_code, me: e.me },
          e.rank - 1, f.metric === "winrate" && !e.winrate_n ? "—" : e.value,
          f.metric === "winrate" ? `${e.wins}승 ${e.losses}패` : "")).join("");
    const lonely = data && data.items && data.items.length <= 1;
    body = `<div class="ticket flush-table">${rows}</div>
      ${lonely ? `<div class="caption" style="margin-top:8px">친구 탭에서 친구를 팔로우하면 함께 순위가 매겨져요.</div>` : ""}`;
  }

  return `${statusbar()}
  ${backbar("랭킹", "clubhouse")}
  <div class="content no-nav flush">
    <div class="segments" style="margin:12px 0">${seg("friends","친구 랭킹")}${seg("crew","크루 랭킹")}</div>
    <div class="chips" style="margin-bottom:8px">
      ${chip("winrate","승률")}${chip("count","직관 횟수")}${chip("stadiums","구장정복")}
    </div>
    <div style="margin-top:4px">${body}</div>
    <div class="note" style="margin-top:16px">
      ${f.scope === "crew" ? "크루원 중 내가 볼 수 있는 기록만으로 계산해요." : "나와 내가 팔로우한 친구만, 내가 볼 수 있는 기록으로 계산해요."}
      무승부·취소·연기는 승률 분모에서 빼요.
    </div>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 09 player-detail
export function screen_player_detail() {
  const p = players[0];
  return `${statusbar()}
  ${backbar("선수 상세", "discovery")}
  <div class="content no-nav flush">
    <div class="caption"><span class="badge-virtual">샘플(가상 선수)</span></div>
    <div class="ticket" style="margin-top:12px">
      <div class="row-tight" style="gap:14px">
        <div class="jersey" style="background:${teamColor[p.team]}">${p.num}</div>
        <div>
          <div style="font-weight:900;font-size:18px">${escapeHTML(p.name)}</div>
          <div class="caption">${escapeHTML(p.team)} · ${escapeHTML(p.role)} · <span class="badge-virtual">가상</span></div>
        </div>
      </div>
    </div>

    ${sectionHead("bat", "시즌 기록 (가상)")}
    <div class="ticket flush-table">
      <div class="kv-row"><div>타율</div><div class="v">.302</div></div>
      <div class="kv-row"><div>홈런</div><div class="v">18</div></div>
      <div class="kv-row"><div>타점</div><div class="v">74</div></div>
    </div>

    ${sectionHead("stadium", "구장별 기록")}
    <div class="ticket flush-table">
      <div class="kv-row"><div>광주</div><div class="v">.318 <span class="caption">· N=42</span></div></div>
      <div class="kv-row"><div>잠실</div><div class="v">.277 <span class="caption">· N=18</span></div></div>
      <div class="kv-row"><div>고척</div><div class="caption">표본이 적어요 (N=6)</div></div>
    </div>

    ${sectionHead("ticket", `내가 본 ${p.seen}경기`)}
    <div class="ticket flush-table">
      <div class="kv-row"><div>안타</div><div class="v">${p.hits}</div></div>
      <div class="kv-row"><div>홈런</div><div class="v">${p.hr}</div></div>
      <div class="caption" style="margin-top:8px">내가 본 경기만 셌어요. 표본이 작으니 참고만 해 주세요.</div>
    </div>

    ${sectionHead("disc", "유사 선수", '<span class="badge-preview">3차 미리보기</span>')}
    <div class="ticket">
      <div class="locked-row">
        <span class="locked-ic">${icon.lock}</span>
        <div>
          <div style="font-weight:800">데이터를 검증한 뒤 공개해요</div>
          <div class="caption">유사도는 확률이 아니에요.</div>
        </div>
      </div>
    </div>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 10 official-clips
export function screen_official_clips() {
  const chips = ["전체","우리팀","광주","잠실","인천"].map((c,i) =>
    `<button class="chip ${i<2?"on":""}" data-action="clip-chip" data-value="${escapeHTML(c)}">${escapeHTML(c)}</button>`).join("");
  const list = officialClips.map(c => `
    <div class="ticket feed-card">
      <div class="row-tight" style="gap:14px;align-items:flex-start">
        <div class="clip-row-thumb">${icon.clip}</div>
        <div style="flex:1;min-width:0">
          <div style="font-weight:800;line-height:1.4">${escapeHTML(c.title)}</div>
          <div class="caption" style="margin-top:2px">${escapeHTML(c.source)} · ${escapeHTML(c.team)} · ${escapeHTML(c.duration)}</div>
          <div class="caption" style="margin-top:2px">${escapeHTML(c.note)}</div>
        </div>
      </div>
      <div style="margin-top:12px;display:flex;gap:8px">
        <button class="cta-ghost" style="flex:1" disabled>${icon.external}공식 채널 링크 준비 중</button>
      </div>
    </div>`).join("");
  return `${statusbar()}
  ${backbar("공식 클립", "home")}
  <div class="content no-nav flush">
    <div class="caption page-sub"><span class="badge-sample">샘플 영상</span><span>공식 채널의 야구 이야기</span></div>
    <div class="form-row" style="margin-top:12px">
      <label for="clip-search">검색</label>
      <div class="search-field">${icon.search}<input id="clip-search" type="search" placeholder="예: 끝내기, KIA"/></div>
      <div class="hint" id="clip-search-result"></div>
    </div>
    <div class="chips" style="margin-bottom:6px">${chips}</div>
    <div id="clip-list">${list}</div>
    <div class="note" style="margin-top:16px">
      공식 채널 주소를 확인하지 못한 항목은 링크를 열 수 없게 표시해요. 썸네일과 영상은 내려받지 않아요.
    </div>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 11 verification
export function screen_verification() {
  return `${statusbar()}
  ${backbar("인증 상세", "home")}
  <div class="content no-nav flush">
    <h1 class="page-title">인증 방법</h1>
    <div class="caption page-sub"><span class="badge-sample">샘플</span><span>인증하지 않아도 기록은 저장돼요.</span></div>

    <div class="ticket" style="margin-top:16px">
      <div class="method-card">
        <span class="mi">${icon.stadium}</span>
        <div style="min-width:0">
          <div class="mt">현장 인증</div>
          <div class="caption">경기 당일 구장 근처에서 체크인해요</div>
        </div>
        <span class="mbadge result-tag result-C">시즌 종료로 닫힘</span>
      </div>
    </div>

    <div class="ticket" style="margin-top:12px">
      <div class="method-card">
        <span class="mi">${icon.camera}</span>
        <div style="min-width:0">
          <div class="mt">사진 인증</div>
          <div class="caption">사진의 시간·위치 정보(EXIF)는 참고용이고 방문 증명은 아니에요</div>
        </div>
        <span class="mbadge result-tag result-W">샘플 배지</span>
      </div>
    </div>

    <div class="ticket" style="margin-top:12px">
      <div class="method-card">
        <span class="mi">${icon.shield}</span>
        <div style="min-width:0">
          <div class="mt">인증 없음</div>
          <div class="caption">인증이 없어도 기록은 똑같이 저장되고 보여요</div>
        </div>
      </div>
    </div>

    ${sectionHead("ticket", "이 기록의 인증 상태")}
    <div class="ticket">
      <div class="row" style="padding:0">
        <div style="font-weight:700">2026-09-26 · SSG 4 : 8 KIA</div>
        <span class="result-tag result-W">사진(샘플)</span>
      </div>
      <div class="caption" style="margin-top:8px;line-height:1.55">
        2026 시즌 돌아보기 모드라 지금은 현장 체크인을 열지 않았어요.
        사진 정보만으로는 실제 방문을 보장하지 않아요. 인증 없이도 기록은 저장돼요.
      </div>
    </div>

    <div class="note" style="margin-top:16px">
      EXIF는 항상 남아 있지 않고, 같은 사진이 여러 번 올라와도 부정으로 판정하지 않아요. 샘플 배지는 화면 예시예요.
    </div>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 12 onboarding
export function screen_onboarding() {
  const teamOpts = ["KIA","LG","두산","SSG","NC","롯데","삼성","KT","한화","키움"]
    .map(t => `<option>${t}</option>`).join("");
  return `${statusbar()}
  <div class="content no-nav" style="padding-top:8px">
    <div class="appbar" style="padding:0 0 4px">
      <div class="brand">${brandMark()}${wordmark()}</div>
      <span class="badge-preview">가칭</span>
    </div>

    <div class="hero" style="margin-top:4px">
      <img src="${BRAND_IMG}" alt="이닝메이트 팬 일러스트"/>
      <div class="copy">
        <h2>우리의 야구는, 함께 쌓인다.</h2>
        <p>한 번의 직관도, 한 시즌의 기억도. <b>이닝메이트</b>에서.</p>
      </div>
    </div>

    ${sectionHead("my", "가입", '<span class="badge-sample">샘플 데모</span>')}
    <div class="form-card">
    <div class="form-row">
      <label for="ob-nickname">닉네임</label>
      <input id="ob-nickname" placeholder="예: 광주직관러" value="새이닝메이트"/>
      <div class="hint">2~16자로 지어 주세요.</div>
    </div>
    <div class="form-row">
      <label for="ob-birth">생년월일</label>
      <input id="ob-birth" type="date" value="2000-04-10" min="1900-01-01" max="2026-11-25"/>
      <div class="hint">만 14세 이상만 가입할 수 있어요. 로컬 가입은 본인·연령 인증이 아니에요.</div>
    </div>
    <div class="form-row">
      <label for="ob-team">응원팀</label>
      <select id="ob-team">${teamOpts}</select>
    </div>
    </div>
    <div class="caption" style="line-height:1.55">
      10대 사용자는 공개범위가 <b>친구 공개</b>, 좌석이 <b>비공개</b>로 시작해요. 1:1 DM은 제공하지 않아요.
    </div>
    <div id="ob-msg" class="caption" style="margin-top:6px;color:var(--warn)">${escapeHTML(state.signupMessage)}</div>
  </div>
  <div class="sticky-footer">
    <button class="cta-ghost" data-nav="home">건너뛰기</button>
    <button class="cta-primary accent" id="btn-signup">가입하고 시작하기</button>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- registry
export const SCREENS = {
  home: { title: "홈", fn: screen_home },
  calendar: { title: "캘린더", fn: screen_calendar },
  clubhouse: { title: "클럽하우스", fn: screen_clubhouse },
  // Capture/design-only variant — used by app.js when capture=1 and by
  // board.html / design.html directly. Keeps PNG pack deterministic.
  "clubhouse-capture": { title: "클럽하우스", fn: screen_clubhouse_capture },
  discovery: { title: "선수탐색", fn: screen_discovery },
  my: { title: "마이", fn: screen_my },
  record: { title: "직관 기록하기", fn: screen_record },
  "crew-chat": { title: "크루 채팅", fn: screen_crew_chat },
  ranking: { title: "랭킹", fn: screen_ranking },
  "player-detail": { title: "선수 상세", fn: screen_player_detail },
  "official-clips": { title: "공식 클립", fn: screen_official_clips },
  verification: { title: "인증 상세", fn: screen_verification },
  onboarding: { title: "온보딩", fn: screen_onboarding },
};

export const SCREEN_ORDER = [
  "home","calendar","clubhouse","discovery","my",
  "record","crew-chat","ranking","player-detail",
  "official-clips","verification","onboarding",
];
