// 12개 모바일 화면 렌더. 각 함수는 .screen 내부 HTML 문자열을 반환.
// 사용자 입력 텍스트는 반드시 escapeHTML을 사용한다.
import { icon, brandMark, wordmark } from "./icons.js";
import {
  profile, septRecords, recentTicket, friendsFeed, crews,
  rankings, players, chatMessages, officialClips, tabs,
  teamColor, stadiumsMap, stadiumFullName,
} from "./data.js";

const BRAND_IMG = "/assets/brand-illustration.png";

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
  rankingFilters: { scope: "all", metric: "winrate", verified_only: false },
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
  followingStats: { items: null, loading: false, error: null },
  myProfile: null,          // /v1/me (hydrated)
  // SNS. 실제 /v1/social 응답만 들어간다. 샘플 폴백은 두지 않는다.
  social: {
    subtab: "feed",                           // feed|friends|crew|rank
    feedScope: "friends",                     // friends|following|all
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
      ? `<div class="ticket caption" style="color:var(--warn)">쇼츠를 불러오지 못했어요: ${escapeHTML(c.error)}</div>`
      : `<div class="ticket caption">쇼츠 불러오는 중…</div>`;
  }
  if (!c.items.length) {
    return `<div class="ticket caption">아직 가져온 쇼츠가 없어요. 네트워크 연결 후 다시 시도해 주세요.</div>`;
  }
  const cards = c.items.map(it => `
    <a class="clip-card" href="${escapeHTML(it.url)}" target="_blank" rel="noopener noreferrer"
       data-clip-id="${escapeHTML(it.video_id)}">
      <div class="clip-thumb">
        <img src="${escapeHTML(it.thumbnail_url)}" alt="" loading="lazy" referrerpolicy="no-referrer"/>
        <span class="clip-team pill-k">${escapeHTML(it.team_code)}</span>
        <span class="clip-play">▶</span>
      </div>
      <div class="clip-meta">
        <div class="clip-title">${escapeHTML(it.title)}</div>
        <div class="caption">${escapeHTML(timeAgo(it.published_at))} · 구단 공식 채널</div>
      </div>
    </a>`).join("");
  const more = c.next_cursor
    ? `<div class="caption clip-more" data-clips-sentinel="1" style="text-align:center;padding:12px">${c.loading ? "불러오는 중…" : "아래로 내리면 더 보여요"}</div>`
    : `<div class="caption" style="text-align:center;padding:12px">마지막 쇼츠예요</div>`;
  return `<div class="clip-list">${cards}</div>${more}
    <div class="caption" style="margin-top:4px">YouTube 구단 공식 채널의 Shorts 목록을 링크합니다. 탭하면 YouTube에서 열려요.</div>`;
}

export function renderStandingsHtml() {
  const st = state.standings;
  if (!st) return `<div class="caption">순위 불러오는 중…</div>`;
  if (!st.items || !st.items.length) return `<div class="caption">표시할 순위가 없어요.</div>`;
  const myTeam = state.myProfile?.team_code;
  const rows = st.items.map(t => `
    <tr class="${t.team_code===myTeam?"mine":""}">
      <td>${t.rank}</td><td style="text-align:left">${escapeHTML(t.team_name)}</td>
      <td>${t.games}</td><td>${t.wins}</td><td>${t.losses}</td><td>${t.draws}</td>
      <td>${t.pct.toFixed(3)}</td><td>${t.games_behind === 0 ? "-" : t.games_behind.toFixed(1)}</td>
    </tr>`).join("");
  return `
    <table class="standings">
      <thead><tr><th>순위</th><th style="text-align:left">팀</th><th>경기</th><th>승</th><th>패</th><th>무</th><th>승률</th><th>차</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="caption" style="margin-top:8px">
      ${st.sample ? '<span class="badge-sample">샘플</span> ' : ""}${escapeHTML(st.note || "")}${st.as_of ? ` · ${escapeHTML(st.as_of)} 기준` : ""}
    </div>`;
}

function splitTable(rows, emptyText) {
  if (!rows || !rows.length) return `<div class="caption">${emptyText}</div>`;
  return `<table class="standings">
    <thead><tr><th style="text-align:left">구분</th><th>직관</th><th>승</th><th>패</th><th>무</th><th>승률</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td style="text-align:left">${escapeHTML(r.label)}</td><td>${r.visits}</td>
      <td>${r.wins}</td><td>${r.losses}</td><td>${r.draws}</td><td>${escapeHTML(r.winrate_pct)}</td></tr>`).join("")}</tbody>
  </table>`;
}

function renderMyInsights() {
  const sp = state.splits;
  const wh = state.winningHitters;
  const whHtml = !wh ? `<div class="caption">불러오는 중…</div>`
    : !wh.items.length
      ? `<div class="caption">${wh.wins ? "이긴 경기의 결승타 기록이 아직 없어요." : "아직 직관 승리가 없어요."} ${escapeHTML(wh.note || "")}</div>`
      : `${wh.items.map(i => `
        <div class="row">
          <div class="row-tight" style="gap:10px">
            <span class="rank-no">${i.rank}</span>
            <div>
              <div style="font-weight:800">${escapeHTML(i.player_name)} <span class="pill-k">${escapeHTML(i.team_code)}</span></div>
              <div class="caption">${i.games.map(escapeHTML).join(" · ")}</div>
            </div>
          </div>
          <div style="font-weight:900;color:var(--forest)">${i.count}회</div>
        </div>`).join("")}
        <div class="caption" style="margin-top:6px">${wh.sample ? '<span class="badge-sample">샘플</span> ' : ""}${escapeHTML(wh.note || "")}</div>`;
  return `
    <h2 class="section">상대 구단별 직관</h2>
    <div class="ticket">${sp ? splitTable(sp.by_opponent, "아직 종료된 직관 경기가 없어요.") : '<div class="caption">불러오는 중…</div>'}</div>
    <h2 class="section">구장별 직관</h2>
    <div class="ticket">${sp ? splitTable(sp.by_stadium, "아직 종료된 직관 경기가 없어요.") : '<div class="caption">불러오는 중…</div>'}</div>
    ${sp ? `<div class="caption" style="margin-top:6px">${escapeHTML(sp.note)}</div>` : ""}
    <h2 class="section">내가 간 날 결승타 랭킹</h2>
    <div class="ticket">${whHtml}</div>`;
}

export function renderFollowingStatsHtml() {
  const f = state.followingStats;
  if (f.loading && !f.items) return `<div class="caption">불러오는 중…</div>`;
  if (f.error) return `<div class="caption" style="color:var(--warn)">로드 실패: ${escapeHTML(f.error)}</div>`;
  if (!f.items || !f.items.length) return `<div class="caption">아직 팔로우한 친구가 없어요. 위에서 닉네임으로 찾아 팔로우해 보세요.</div>`;
  return f.items.map(u => `
    <div class="row" data-user-row="${escapeHTML(String(u.id))}">
      <div class="row-tight" style="gap:8px;min-width:0">
        <span class="avatar">${escapeHTML((u.nickname||"?")[0])}</span>
        <div style="min-width:0">
          <div style="font-weight:800">${escapeHTML(u.nickname)} ${u.team_code?`<span class="pill-k">${escapeHTML(u.team_code)}</span>`:""} ${relationBadge(u.relation||{})}</div>
          <div class="caption">볼 수 있는 직관 ${u.visible_games}경기 · ${u.wins}승 ${u.losses}패 ${u.draws}무</div>
        </div>
      </div>
      <div style="font-weight:900;color:var(--forest);flex:none">${escapeHTML(u.winrate_pct)}</div>
    </div>`).join("") + `<div class="caption" style="margin-top:6px">친구가 공개한 범위의 기록만으로 계산해요.</div>`;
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

    <h2 class="section">내 시즌 티켓</h2>
    <div class="ticket notch">
      <div class="head">
        <div>
          <div class="label">${escapeHTML(user.nickname)} · ${escapeHTML(user.team_name || profile.team_name)}</div>
          <div class="big">${total}<span style="font-size:14px;color:var(--mute);margin-left:4px">경기</span></div>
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
      <div class="caption" style="margin-top:8px">무승부·취소·연기는 분모에서 제외합니다.</div>
    </div>

    <button class="cta-primary accent" data-nav="record" style="margin-top:14px">
      ${icon.plus}<span>직관 기록하기</span>
    </button>

    <h2 class="section">최근 직관</h2>
    ${hasRecent ? `
    <div class="ticket" data-nav="verification" style="cursor:pointer">
      <div class="head">
        <div>
          <span class="pill-k">${escapeHTML(recentDate)}</span>
          <div style="font-weight:800;font-size:16px;margin-top:4px">${escapeHTML(recentScore)}</div>
          <div class="caption">${escapeHTML(recent.stadium)}</div>
        </div>
        <span class="result-tag result-${recent.result || "W"}">${recent.result === "L" ? "패" : recent.result === "D" ? "무" : "승"}</span>
      </div>
    </div>` : `
    <div class="ticket">
      <div class="caption">아직 등록된 직관이 없어요. 첫 기록을 남겨볼까요?</div>
    </div>`}

    <h2 class="section">팀 순위</h2>
    <div class="ticket" id="home-standings">${renderStandingsHtml()}</div>

    <h2 class="section" style="display:flex;justify-content:space-between;align-items:center">
      <span>${state.clips.mode === "all" || !state.clips.team ? "KBO 최신 쇼츠" : `${escapeHTML(state.clips.team)} 쇼츠`}</span>
      <span class="segments" style="margin:0">
        <button class="${state.clips.mode==="mine"?"active":""}" data-action="clips-mode" data-value="mine">내 팀</button>
        <button class="${state.clips.mode==="all"?"active":""}" data-action="clips-mode" data-value="all">전체</button>
      </span>
    </h2>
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
      <div class="row-tight">
        <button class="chip" data-action="cal-prev" data-value="${prevKey}">‹ ${+prevKey.split("-")[1]}월</button>
        <button class="chip" data-action="cal-next" data-value="${nextKey}">${+nextKey.split("-")[1]}월 ›</button>
      </div>
    </div>
    <div class="caption">회고 모드 · 당월 기록 ${Object.keys(myByDate).length}건</div>

    <div class="calendar-grid" style="margin-top:12px">
      ${dayNames.map(n => `<div class="cal-head">${n}</div>`).join("")}
      ${cells.map(c => {
        if (c.out) return `<div class="cal-cell out"></div>`;
        const selected = c.key === sel ? "selected" : "";
        const tag = c.rec ? `<span class="result-tag result-${c.rec.result}">${c.rec.label}</span>` : "";
        return `<div class="cal-cell ${selected}" data-action="cal-pick" data-value="${c.key}"><span class="d">${c.d}</span>${tag}</div>`;
      }).join("")}
    </div>

    <h2 class="section">선택한 날짜 · ${sel}</h2>
    ${selRec ? `
      <div class="ticket notch">
        <div class="head">
          <div>
            <span class="pill-k">${sel.replaceAll("-","·")}</span>
            <div style="font-weight:800;font-size:16px;margin-top:4px">${escapeHTML(selRec.game || "")}</div>
            <div class="caption">${escapeHTML(selRec.place || "")}</div>
          </div>
          <span class="result-tag result-${selRec.result}">${selRec.label}</span>
        </div>
        ${selRec.memo ? `<div class="divider"></div><div class="caption">${escapeHTML(selRec.memo)}</div>` : ""}
        ${selRec.attendance_id ? `
        <div style="display:flex;gap:8px;margin-top:10px">
          <button class="cta-ghost" data-action="record-edit" data-value="${selRec.attendance_id}" style="flex:1">수정</button>
          <button class="cta-ghost" data-action="record-delete" data-value="${selRec.attendance_id}" style="flex:1;color:var(--warn);border-color:var(--warn)">삭제</button>
        </div>` : ""}
      </div>` : `
      <div class="ticket"><div class="caption">선택한 날짜에 기록이 없습니다.</div></div>`}

    <button class="cta-primary accent" data-action="record-new-at" data-value="${sel}" style="margin-top:14px">
      ${icon.plus}<span>이 날짜로 기록하기</span>
    </button>

    <div class="note" style="margin-top:14px">
      결과 라벨은 색상만으로 표시하지 않고 <b>승/패/무/취소/연기</b> 문자를 병기합니다.
      취소·연기는 승률 분모에서 제외됩니다.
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
  { id: "all", label: "전체 공개" },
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
    return `<button class="chip" data-action="social-unfollow" data-value="${escapeHTML(String(user.id))}" ${pending?"disabled":""}>${pending?"해제 중":"언팔로우"}</button>`;
  }
  return `<button class="chip on" data-action="social-follow" data-value="${escapeHTML(String(user.id))}" ${pending?"disabled":""}>${pending?"요청 중":"팔로우"}</button>`;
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
    <div class="row" data-user-row="${escapeHTML(String(user.id))}">
      <div class="row-tight" style="gap:8px;flex:1;min-width:0">
        <span class="avatar">${escapeHTML((user.nickname||"?")[0])}</span>
        <div style="min-width:0">
          <div style="font-weight:800;display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <span>${escapeHTML(user.nickname||"")}</span>
            ${user.team_code ? `<span class="pill-k">${escapeHTML(user.team_code)}</span>` : ""}
            ${relationBadge(rel)}
          </div>
        </div>
      </div>
      <div class="row-tight" style="gap:6px;flex:none">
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
    ? `<div style="margin-top:8px;font-size:13px;color:var(--ink-2);white-space:pre-wrap">${escapeHTML(item.memo)}</div>`
    : "";
  const actions = isOwn ? "" : `
    <div class="row-tight" style="gap:6px;margin-top:8px">
      ${reportButton("attendance", item.id, `${a.nickname||""}의 기록`)}
      ${blockButton(a)}
    </div>`;
  return `
    <div class="ticket" style="margin-top:10px" data-feed-item="${escapeHTML(String(item.id))}" data-author-id="${escapeHTML(String(a.id||""))}">
      <div class="row-tight" style="gap:10px;align-items:flex-start">
        <span class="avatar">${escapeHTML((a.nickname||"?")[0])}</span>
        <div style="flex:1;min-width:0">
          <div style="font-weight:800;display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <span>${escapeHTML(a.nickname||"")}</span>
            ${a.team_code ? `<span class="pill-k">${escapeHTML(a.team_code)}</span>` : ""}
            ${isOwn ? `<span class="sns-badge sns-badge-me">내 기록</span>` : relationBadge(a.relation)}
          </div>
          <div class="caption">${escapeHTML(g.game_date||"")} · ${scoreStr}${item.cheer_team ? ` · 응원 ${escapeHTML(item.cheer_team)}`:""}</div>
          <div class="caption">${escapeHTML(seatStr)} · ${escapeHTML(privacy)}${resultTag?" · ":""}</div>
          ${resultTag}
        </div>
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
      <div class="ticket" style="margin-top:10px">
        <div class="row-tight" style="gap:10px">
          <span class="avatar">${escapeHTML(fs.avatar)}</span>
          <div style="flex:1">
            <div style="font-weight:800">${escapeHTML(fs.who)} <span class="pill-k">${escapeHTML(fs.team)}</span> <span class="badge-sample">샘플</span></div>
            <div class="caption">${escapeHTML(fs.chip)}</div>
          </div>
        </div>
        <div style="margin-top:8px;font-size:13px;color:var(--ink-2)">${escapeHTML(fs.msg)}</div>
      </div>`).join("");
    listHtml = sampleHtml;
  }
  else if (f.loading && !f.items) listHtml = `<div class="ticket"><div class="caption">불러오는 중…</div></div>`;
  else if (f.error) listHtml = `<div class="ticket"><div class="caption" style="color:var(--warn)">피드 로드 실패: ${escapeHTML(f.error)}</div><button class="chip" data-action="social-feed-reload" style="margin-top:8px">다시 시도</button></div>`;
  else if (!f.items || f.items.length === 0) listHtml = `<div class="ticket"><div class="caption">아직 ${escapeHTML(scope==="friends"?"친구":scope==="following"?"팔로잉":"공개")} 피드가 비어 있습니다. 공개범위를 확인하거나 사용자를 팔로우해 보세요.</div></div>`;
  else listHtml = f.items.map(renderFeedItem).join("");
  const more = f.next_cursor ? `<button class="cta-ghost" data-action="social-feed-more" style="width:100%;margin-top:10px" ${f.loading?"disabled":""}>${f.loading?"불러오는 중…":"더 보기"}</button>` : "";
  return `
    <div class="segments sns-sub-segments" style="margin:8px 0" id="seg-feed-scope">${segs}</div>
    <div class="row" style="padding:4px 0;gap:6px">
      <button class="chip" data-action="social-feed-reload">새로고침</button>
      <span class="caption">위로 당겨 새로고침 대신 수동 버튼입니다.</span>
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
  let searchListHtml;
  if (s.loading) searchListHtml = `<div class="caption">검색 중…</div>`;
  else if (s.error) searchListHtml = `<div class="caption" style="color:var(--warn)">검색 실패: ${escapeHTML(s.error)}</div>`;
  else if (!s.q) searchListHtml = `<div class="caption">닉네임 2자 이상을 입력하세요. 자신·차단한 사용자·비공개 사용자는 결과에 나오지 않습니다.</div>`;
  else if (s.q.length < 2) searchListHtml = `<div class="caption">2자 이상 입력하세요.</div>`;
  else if (!s.items || s.items.length === 0) searchListHtml = `<div class="caption">"${escapeHTML(s.q)}" 검색 결과가 없습니다.</div>`;
  else searchListHtml = s.items.map(u => renderUserRow(u, { includeBlock: true })).join("");

  let connListHtml;
  if (c.loading && !c.items) connListHtml = `<div class="caption">불러오는 중…</div>`;
  else if (c.error) connListHtml = `<div class="caption" style="color:var(--warn)">로드 실패: ${escapeHTML(c.error)}</div>`;
  else if (!c.items || c.items.length === 0) connListHtml = `<div class="caption">아직 ${escapeHTML(CONN_KINDS.find(k=>k.id===c.kind)?.label||"")} 목록이 비어 있습니다.</div>`;
  else connListHtml = c.items.map(u => renderUserRow(u, { includeBlock: true })).join("");
  const connMore = c.next_cursor ? `<button class="chip" data-action="social-conn-more" style="margin-top:8px" ${c.loading?"disabled":""}>${c.loading?"…":"더 보기"}</button>` : "";

  let blockListHtml;
  if (b.loading && !b.items) blockListHtml = `<div class="caption">불러오는 중…</div>`;
  else if (b.error) blockListHtml = `<div class="caption" style="color:var(--warn)">로드 실패: ${escapeHTML(b.error)}</div>`;
  else if (!b.items || b.items.length === 0) blockListHtml = `<div class="caption">차단한 사용자가 없습니다.</div>`;
  else blockListHtml = b.items.map(u => `
    <div class="row" data-user-row="${escapeHTML(String(u.id))}">
      <div class="row-tight" style="gap:8px">
        <span class="avatar">${escapeHTML((u.nickname||"?")[0])}</span>
        <div>
          <div style="font-weight:800">${escapeHTML(u.nickname||"")} ${u.team_code?`<span class="pill-k">${escapeHTML(u.team_code)}</span>`:""}</div>
        </div>
      </div>
      <button class="chip" data-action="social-unblock" data-value="${escapeHTML(String(u.id))}" ${state.social.pending[`unblock:${u.id}`]?"disabled":""}>${state.social.pending[`unblock:${u.id}`]?"해제 중":"차단 해제"}</button>
    </div>`).join("");

  return `
    <h2 class="section">친구 찾기</h2>
    <div class="ticket">
      <div class="form-row" style="margin:0">
        <label for="sns-search">닉네임 검색</label>
        <input id="sns-search" placeholder="닉네임 (최소 2자)" autocomplete="off" value="${escapeHTML(s.q||"")}" />
        <div class="hint">입력을 멈추면 자동으로 검색합니다.</div>
      </div>
      <div id="sns-search-list" style="margin-top:8px">${searchListHtml}</div>
    </div>

    <h2 class="section">팔로우한 친구 직관 승률</h2>
    <div class="ticket"><div id="sns-following-stats">${renderFollowingStatsHtml()}</div></div>

    <h2 class="section">연결</h2>
    <div class="segments sns-sub-segments" id="seg-conn">${kinds}</div>
    <div class="ticket" style="margin-top:8px"><div id="sns-conn-list">${connListHtml}</div>${connMore}</div>

    <h2 class="section">차단 목록</h2>
    <div class="ticket"><div id="sns-blocks-list">${blockListHtml}</div></div>
    <div class="caption" style="margin-top:6px">차단을 해제해도 이전 팔로우 관계는 자동으로 복원되지 않습니다.</div>`;
}

function renderReportModal() {
  const r = state.social.report;
  if (!r.open) return "";
  const options = REPORT_REASONS.map(x =>
    `<label style="display:flex;gap:6px;align-items:center;margin-right:10px">
      <input type="radio" name="sns-report-reason" value="${x.id}" ${r.reason===x.id?"checked":""}/> ${escapeHTML(x.label)}
    </label>`
  ).join("");
  return `
    <div class="sns-modal-backdrop">
      <div class="sns-modal" role="dialog" aria-label="신고">
        <div style="font-weight:800;margin-bottom:6px">신고 대상</div>
        <div class="caption" style="margin-bottom:10px">${escapeHTML(r.open.target_type==="user"?"사용자":"기록")} · ${escapeHTML(r.open.label||"")}</div>
        <div class="form-row" style="margin:0">
          <label>사유</label>
          <div style="display:flex;flex-wrap:wrap;gap:4px" id="sns-report-reasons">${options}</div>
        </div>
        <div class="form-row">
          <label>상세 (선택, 최대 1000자)</label>
          <textarea id="sns-report-detail" maxlength="1000" placeholder="보조 설명을 적어 주세요">${escapeHTML(r.detail||"")}</textarea>
        </div>
        <div class="caption" id="sns-report-msg" role="status" aria-live="polite">${escapeHTML(r.msg||"")}</div>
        <div class="form-actions">
          <button class="btn-primary" data-action="social-report-submit" ${r.submitting?"disabled":""}>${r.submitting?"전송 중…":"신고 접수"}</button>
          <button class="btn-link" data-action="social-report-cancel">취소</button>
        </div>
      </div>
    </div>`;
}

export function renderFeedPaneHtml() { return renderFeedPane(); }
export function renderReportModalHtml() { return renderReportModal(); }
export function renderSearchListHtml() {
  const s = state.social.search;
  if (s.loading) return `<div class="caption">검색 중…</div>`;
  if (s.error) return `<div class="caption" style="color:var(--warn)">검색 실패: ${escapeHTML(s.error)}</div>`;
  if (!s.q) return `<div class="caption">닉네임 2자 이상을 입력하세요. 자신·차단한 사용자·비공개 사용자는 결과에 나오지 않습니다.</div>`;
  if (s.q.length < 2) return `<div class="caption">2자 이상 입력하세요.</div>`;
  if (!s.items || s.items.length === 0) return `<div class="caption">"${escapeHTML(s.q)}" 검색 결과가 없습니다.</div>`;
  return s.items.map(u => renderUserRow(u, { includeBlock: true })).join("");
}
export function renderConnListHtml() {
  const c = state.social.connections;
  if (c.loading && !c.items) return `<div class="caption">불러오는 중…</div>`;
  if (c.error) return `<div class="caption" style="color:var(--warn)">로드 실패: ${escapeHTML(c.error)}</div>`;
  if (!c.items || c.items.length === 0) return `<div class="caption">아직 ${escapeHTML(CONN_KINDS.find(k=>k.id===c.kind)?.label||"")} 목록이 비어 있습니다.</div>`;
  return c.items.map(u => renderUserRow(u, { includeBlock: true })).join("");
}
export function renderBlocksListHtml() {
  const b = state.social.blocks;
  if (b.loading && !b.items) return `<div class="caption">불러오는 중…</div>`;
  if (b.error) return `<div class="caption" style="color:var(--warn)">로드 실패: ${escapeHTML(b.error)}</div>`;
  if (!b.items || b.items.length === 0) return `<div class="caption">차단한 사용자가 없습니다.</div>`;
  return b.items.map(u => `
    <div class="row" data-user-row="${escapeHTML(String(u.id))}">
      <div class="row-tight" style="gap:8px">
        <span class="avatar">${escapeHTML((u.nickname||"?")[0])}</span>
        <div>
          <div style="font-weight:800">${escapeHTML(u.nickname||"")} ${u.team_code?`<span class="pill-k">${escapeHTML(u.team_code)}</span>`:""}</div>
        </div>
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
    <div class="ticket" style="margin-top:10px">
      <div class="row-tight" style="gap:10px">
        <span class="avatar">${escapeHTML(f.avatar)}</span>
        <div style="flex:1">
          <div style="font-weight:800">${escapeHTML(f.who)} <span class="pill-k">${escapeHTML(f.team)}</span></div>
          <div class="caption">${escapeHTML(f.chip)}</div>
        </div>
      </div>
      <div style="margin-top:8px;font-size:13px;color:var(--ink-2)">${escapeHTML(f.msg)}</div>
    </div>`).join("");

  const crewCards = crews.map(c => `
    <div class="ticket" data-nav="crew-chat" style="margin-top:10px;cursor:pointer">
      <div class="row" style="padding:0">
        <div class="row-tight">
          <span class="avatar">${escapeHTML(c.name[0])}</span>
          <div>
            <div style="font-weight:800">${escapeHTML(c.name)}</div>
            <div class="caption">멤버 ${c.members}명 · ${escapeHTML(c.badge)}</div>
          </div>
        </div>
        ${icon.chevron}
      </div>
    </div>`).join("");

  const top5 = rankings.winrate.slice(0, 5).map((r, i) => `
    <div class="row">
      <div class="row-tight">
        <span style="width:22px;text-align:center;font-weight:800;color:var(--forest)">${i+1}</span>
        <span class="pill-k">${escapeHTML(r.team)}</span>
        <span style="font-weight:700">${escapeHTML(r.nickname)}</span>
        ${r.me ? `<span class="badge-preview">나</span>` : ""}
      </div>
      <div style="font-weight:800;color:var(--forest)">${r.value.toFixed(1)}%
        <span class="caption">N=${r.n}</span></div>
    </div>`).join("");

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
      <h2 class="section">같은 경기 본 친구 <span class="badge-virtual">샘플</span></h2>
      ${feed}
    </div>

    <div data-pane="friend" hidden>
      <h2 class="section">친구 찾기</h2>
      <div class="ticket">
        <div class="form-row" style="margin:0">
          <label>닉네임</label>
          <input id="friend-search" placeholder="닉네임으로 검색" />
          <div class="hint" id="friend-search-result">10대 보호: 1:1 DM 없음, 좌석은 기본 비공개입니다.</div>
        </div>
      </div>
    </div>

    <div data-pane="crew" hidden>
      <h2 class="section">내 크루</h2>
      ${crewCards}
    </div>

    <div data-pane="rank" hidden>
      <h2 class="section">랭킹 미리보기 <span class="caption">승률 · N≥10</span></h2>
      <div class="ticket">${top5}</div>
      <button class="cta-ghost" data-nav="ranking" style="margin-top:10px;width:100%">전체 랭킹 보기</button>
    </div>

    <div class="note" style="margin-top:14px">
      피드·친구·크루는 <b>미리보기용 샘플</b>이에요.
    </div>
  </div>
  ${tabbar("clubhouse")}${homeIndicator()}`;
}

function renderCrewPreviewPane() {
  const crewCards = crews.map(c => `
    <div class="ticket" style="margin-top:10px">
      <div class="row" style="padding:0">
        <div class="row-tight">
          <span class="avatar">${escapeHTML(c.name[0])}</span>
          <div>
            <div style="font-weight:800">${escapeHTML(c.name)}</div>
            <div class="caption">샘플 · 멤버 ${c.members}명 · ${escapeHTML(c.badge)}</div>
          </div>
        </div>
      </div>
    </div>`).join("");
  return `
    <h2 class="section">크루 <span class="badge-preview">아직 미구현</span></h2>
    <div class="note">크루(그룹 채팅/멤버십)는 이번 SNS 1차 범위에 포함되지 않았습니다. 아래 카드는 디자인 미리보기용 샘플이며 실제 멤버·메시지가 아닙니다.</div>
    ${crewCards}`;
}

function renderRankPreviewPane() {
  const top5 = rankings.winrate.slice(0, 5).map((r, i) => `
    <div class="row">
      <div class="row-tight">
        <span style="width:22px;text-align:center;font-weight:800;color:var(--forest)">${i+1}</span>
        <span class="pill-k">${escapeHTML(r.team)}</span>
        <span style="font-weight:700">${escapeHTML(r.nickname)}</span>
        ${r.me ? `<span class="badge-preview">나</span>` : ""}
      </div>
      <div style="font-weight:800;color:var(--forest)">${r.value.toFixed(1)}%
        <span class="caption">N=${r.n}</span></div>
    </div>`).join("");
  return `
    <h2 class="section">랭킹 미리보기 <span class="badge-preview">샘플</span></h2>
    <div class="note">아래 수치는 서버 샘플이며, 다른 사용자의 비공개 통계는 포함되지 않습니다.</div>
    <div class="ticket" style="margin-top:8px">${top5}</div>
    <button class="cta-ghost" data-nav="ranking" style="margin-top:10px;width:100%">전체 랭킹 보기</button>`;
}

// ---------------------------------------------------------------- 04 discovery
export function screen_discovery() {
  const chips = ["전체","광주","잠실","인천","수원","고척"].map((s,i) =>
    `<button class="chip ${i===0?"on":""}" data-action="disc-chip" data-value="${s}">${escapeHTML(s)}</button>`).join("");
  const top = players.slice(0, 4).map(p => `
    <div class="row">
      <div class="row-tight" style="gap:10px">
        <div class="jersey" style="background:${teamColor[p.team] || "#153E35"}">${p.num}</div>
        <div>
          <div style="font-weight:800">${escapeHTML(p.name)} <span class="pill-k">${escapeHTML(p.team)}</span></div>
          <div class="caption">${escapeHTML(p.role)} · 내가 본 ${p.seen}경기</div>
        </div>
      </div>
      <button class="chip" data-nav="player-detail">상세</button>
    </div>`).join("");
  return `${statusbar()}${appbar()}
  <div class="content">
    <h1 class="page-title">선수탐색</h1>
    <div class="caption">내가 본 경기 기준 · <span class="badge-preview">2차 미리보기</span> · <span class="badge-sample">샘플</span></div>

    <h2 class="section">내 승리의 주역</h2>
    <div class="segments" id="seg-disc" style="margin-bottom:10px">
      <button class="active" data-seg="hr">홈런</button>
      <button data-seg="active">간이 활약</button>
    </div>

    <div class="chips" style="margin-bottom:10px">${chips}</div>

    <div class="ticket">${top}</div>

    <h2 class="section">유사 선수 추천 <span class="badge-preview">3차 미리보기</span></h2>
    <div class="ticket" style="opacity:.82">
      <div class="row" style="padding:0">
        <div class="row-tight">
          <span style="width:36px;height:36px;border-radius:12px;background:#E9E3CD;display:inline-flex;align-items:center;justify-content:center;color:var(--mute);flex:none">${icon.lock}</span>
          <div>
            <div style="font-weight:800">유사 선수 추천</div>
            <div class="caption">데이터 검증 후 공개 예정</div>
          </div>
        </div>
      </div>
    </div>

    <div class="note" style="margin-top:14px">
      표기된 활약 수치는 가상의 간이 지표이며 <b>WPA가 아닙니다</b>.
      선수 얼굴·실제 유니폼은 사용하지 않으며 등번호+가상 이름으로 식별합니다.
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
          <img src="${BRAND_IMG}" alt="마스코트 컨셉"
               style="width:64px;height:64px;border-radius:16px;object-fit:cover;object-position:left top;border:1px solid var(--line);flex:none"/>
          <div>
            <div style="font-weight:900;font-size:17px">${escapeHTML(user.nickname)}</div>
            <div class="caption">${escapeHTML(user.team_name || profile.team_name)} · ${escapeHTML(levelLabel)}</div>
            <div class="caption">직관 ${total} · 승률 ${wrPct} (${w}/${wrN})</div>
          </div>
        </div>
      </div>
      <div class="caption" style="margin-top:8px">
        위 이미지는 <b>캐릭터 디자인 미리보기</b>예요.
      </div>
    </div>

    ${renderMyInsights()}

    <h2 class="section">구장 정복 패스포트 <span class="badge-sample">샘플</span></h2>
    <div class="stamp-grid">
      ${stamps.map(sid => `<div class="stamp ${owned.has(sid) ? "on" : ""}">${escapeHTML(stadiumsMap[sid] || sid)}</div>`).join("")}
    </div>
    <div class="caption" style="margin-top:6px">실제 KBO 사용 9개 홈구장 기준 (LG/두산 잠실 공유) · 방문 ${stadiumCount}곳</div>

    <h2 class="section">설정</h2>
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
          <option value="friends" ${selectedPrivacy==="friends"?"selected":""}>friends (기본 · 10대 안전)</option>
          <option value="private" ${selectedPrivacy==="private"?"selected":""}>private</option>
          <option value="public" ${selectedPrivacy==="public"?"selected":""}>public</option>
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
    <div class="caption"><span class="badge-sample">미리보기</span> · 2026 시즌 · 나의 직관 기록</div>

    <div class="form-row">
      <label>날짜</label>
      <input id="rec-date" type="date" value="${escapeHTML(f.date)}" min="2026-03-01" max="2026-11-30"/>
    </div>

    <div class="form-row">
      <label>경기</label>
      <select id="rec-game">${gameOpts}</select>
      <div class="hint">날짜 선택 후 해당 일자의 KBO 경기만 노출됩니다. 더블헤더는 DH1/DH2로 분리.</div>
    </div>

    <div class="form-row">
      <label>응원팀</label>
      <select id="rec-cheer">${cheerOpts}</select>
      <div class="hint">참가팀 중에서만 선택 가능합니다.</div>
    </div>

    <div class="form-row">
      <label>좌석</label>
      <input id="rec-seat" placeholder="예: 3루 내야 305블록" value="${escapeHTML(f.seat)}"/>
      <label style="display:flex;gap:6px;align-items:center;font-weight:600;color:var(--ink-2)">
        <input id="rec-seatprivate" type="checkbox" ${f.seat_private?"checked":""}/> 좌석 비공개 (기본)
      </label>
    </div>

    <div class="form-row">
      <label>메모</label>
      <textarea id="rec-memo" placeholder="오늘의 직관을 한 줄로 남겨보세요">${escapeHTML(f.memo)}</textarea>
      <div class="hint">최대 500자</div>
    </div>

    <div class="form-row">
      <label>공개범위</label>
      <select id="rec-privacy">
        <option value="friends" ${f.privacy==="friends"?"selected":""}>friends (권장)</option>
        <option value="private" ${f.privacy==="private"?"selected":""}>private</option>
        <option value="public" ${f.privacy==="public"?"selected":""}>public</option>
      </select>
    </div>

    <div class="form-row">
      <label>사진 첨부 (준비중)</label>
      <button class="cta-ghost" disabled style="opacity:.7">사진 선택 — 준비중</button>
      <div class="hint">사진 정보만으로 실제 방문을 보장하지 않아요. 사진 없이도 저장돼요.</div>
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
    <div class="caption"><span class="badge-sample">샘플 데이터</span> · 내 기기에 저장되는 대화 예시</div>
    <div class="chat-list" id="chat-list">${list}</div>
  </div>
  <div class="composer">
    <input id="chat-input" placeholder="메시지 보내기" maxlength="300"/>
    <button id="chat-send">${icon.send}</button>
  </div>
  ${homeIndicator()}`;
}

// ---------------------------------------------------------------- 08 ranking
export function screen_ranking() {
  const f = state.rankingFilters;
  const data = state.rankingData || { entries: rankings[f.metric] || rankings.winrate, sample: true };
  const list = data.entries.map((r, i) => {
    const valueStr = f.metric === "winrate" ? `${(+r.value).toFixed(1)}%` : `${r.value}${f.metric==="stadiums" ? "곳" : ""}`;
    return `<div class="row">
      <div class="row-tight">
        <span style="width:22px;text-align:center;font-weight:800;color:var(--forest)">${i+1}</span>
        <span class="pill-k">${escapeHTML(r.team)}</span>
        <span style="font-weight:700">${escapeHTML(r.nickname)}</span>
        ${r.verified ? `<span class="badge-sample" style="background:#CFE7CE;border-color:#A6D0A3">인증</span>` : ""}
        ${r.me ? `<span class="badge-preview">나</span>` : ""}
      </div>
      <div style="font-weight:800;color:var(--forest)">${valueStr}
        ${f.metric === "winrate" ? `<span class="caption">N=${r.n}</span>` : ""}</div>
    </div>`;
  }).join("");

  const seg = (s, label) => `<button class="${f.scope===s?"active":""}" data-action="rank-scope" data-value="${s}">${label}</button>`;
  const chip = (m, label) => `<button class="chip ${f.metric===m?"on":""}" data-action="rank-metric" data-value="${m}">${label}</button>`;

  return `${statusbar()}
  ${backbar("랭킹", "clubhouse")}
  <div class="content no-nav flush">
    <div class="caption"><span class="badge-sample">샘플 데이터</span> · 본인만 실제 통계가 표시됩니다</div>
    <div class="segments" style="margin:8px 0">
      ${seg("friends","친구")}${seg("team","팀")}${seg("all","전체")}
    </div>
    <div class="chips" style="margin-bottom:10px">
      ${chip("winrate","승률")}${chip("count","횟수")}${chip("stadiums","구장정복")}
      <button class="chip ${f.verified_only?"on":""}" data-action="rank-verified">인증만 보기</button>
    </div>
    <div class="caption">${f.metric==="winrate"?"승률 랭킹 자격: 결정경기(승+패) 10회 이상 · 무/취소/연기 제외":""}</div>

    <div class="ticket" style="margin-top:8px">${list || `<div class="caption">조건에 맞는 항목이 없습니다.</div>`}</div>

    <div class="note" style="margin-top:14px">
      엔트리는 서버 측 가상 샘플입니다. 실제 다른 사용자의 비공개 통계는 포함되지 않습니다.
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
    <div class="ticket">
      <div class="row-tight" style="gap:12px">
        <div class="jersey" style="background:${teamColor[p.team]}">${p.num}</div>
        <div>
          <div style="font-weight:900;font-size:18px">${escapeHTML(p.name)}</div>
          <div class="caption">${escapeHTML(p.team)} · ${escapeHTML(p.role)} · <span class="badge-virtual">가상</span></div>
        </div>
      </div>
    </div>

    <h2 class="section">시즌 기록 (가상)</h2>
    <div class="ticket">
      <div class="row"><div>타율</div><div style="font-weight:800">.302</div></div>
      <div class="row"><div>홈런</div><div style="font-weight:800">18</div></div>
      <div class="row"><div>타점</div><div style="font-weight:800">74</div></div>
    </div>

    <h2 class="section">구장별 기록</h2>
    <div class="ticket">
      <div class="row"><div>광주</div><div style="font-weight:800">.318 (N=42)</div></div>
      <div class="row"><div>잠실</div><div style="font-weight:800">.277 (N=18)</div></div>
      <div class="row"><div>고척</div><div class="caption">표본 부족 (N=6)</div></div>
    </div>

    <h2 class="section">내가 본 ${p.seen}경기</h2>
    <div class="ticket">
      <div class="row"><div>안타</div><div style="font-weight:800">${p.hits}</div></div>
      <div class="row"><div>홈런</div><div style="font-weight:800">${p.hr}</div></div>
      <div class="caption" style="margin-top:6px">내가 본 경기만 집계. 소표본 주의.</div>
    </div>

    <h2 class="section">유사 선수 <span class="badge-preview">3차 미리보기</span></h2>
    <div class="ticket" style="opacity:.82">
      <div class="row-tight" style="gap:10px">
        <span style="width:36px;height:36px;border-radius:12px;background:#E9E3CD;display:inline-flex;align-items:center;justify-content:center;color:var(--mute);flex:none">${icon.lock}</span>
        <div>
          <div style="font-weight:800">데이터 검증 후 공개</div>
          <div class="caption">유사도는 확률이 아닙니다.</div>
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
    <div class="ticket" style="margin-top:10px">
      <div class="row-tight" style="gap:12px">
        <div style="width:72px;height:72px;border-radius:12px;background:var(--forest);color:#fff;display:inline-flex;align-items:center;justify-content:center;flex:none">
          ${icon.clip}
        </div>
        <div style="flex:1">
          <div style="font-weight:800">${escapeHTML(c.title)}</div>
          <div class="caption">${escapeHTML(c.source)} · ${escapeHTML(c.team)} · ${escapeHTML(c.duration)}</div>
          <div class="caption" style="margin-top:2px">${escapeHTML(c.note)}</div>
        </div>
      </div>
      <div style="margin-top:8px;display:flex;gap:8px">
        <button class="cta-ghost" style="flex:1" disabled>외부 공식 채널 열기 — 미연결</button>
      </div>
    </div>`).join("");
  return `${statusbar()}
  ${backbar("공식 클립", "home")}
  <div class="content no-nav flush">
    <div class="caption"><span class="badge-sample">샘플 영상</span> · 공식 채널의 야구 이야기</div>
    <div class="form-row" style="margin-top:8px">
      <label>검색</label>
      <input id="clip-search" placeholder="제목·선수·팀"/>
      <div class="hint" id="clip-search-result"></div>
    </div>
    <div class="chips" style="margin-bottom:6px">${chips}</div>
    <div id="clip-list">${list}</div>
    <div class="note" style="margin-top:14px">
      공식 채널 URL이 확인되지 않은 항목은 "미연결"로 표기합니다. 섬네일·영상 다운로드는 하지 않습니다.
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
    <div class="caption"><span class="badge-sample">샘플</span> · 인증은 기록 저장의 필수 조건이 아닙니다.</div>

    <div class="ticket" style="margin-top:12px">
      <div class="row" style="padding:0">
        <div>
          <div style="font-weight:800">현장 인증 (onsite)</div>
          <div class="caption">경기 당일 구장 근처에서 체크인</div>
        </div>
        <span class="result-tag result-C">2026 회고 비활성</span>
      </div>
    </div>

    <div class="ticket" style="margin-top:10px">
      <div class="row" style="padding:0">
        <div>
          <div style="font-weight:800">사진 인증 (photo)</div>
          <div class="caption">EXIF 시간·위치는 보조 신호이며 보장된 증명이 아닙니다</div>
        </div>
        <span class="result-tag result-W">샘플 뱃지</span>
      </div>
    </div>

    <div class="ticket" style="margin-top:10px">
      <div class="row" style="padding:0">
        <div>
          <div style="font-weight:800">인증 없음 (none)</div>
          <div class="caption">인증이 없어도 기록은 정상 저장·조회됩니다</div>
        </div>
        <span style="color:var(--mute)">${icon.shield}</span>
      </div>
    </div>

    <h2 class="section">현재 기록의 인증 상태</h2>
    <div class="ticket">
      <div class="row" style="padding:0">
        <div>2026-09-26 · SSG 4 : 8 KIA</div>
        <span class="result-tag result-W">사진(샘플)</span>
      </div>
      <div class="caption" style="margin-top:6px">
        2026 시즌 돌아보기 모드라 현장 체크인은 지금은 열려있지 않아요.
        사진 정보만으로 실제 방문을 보장하지 않아요. 인증 없이도 기록은 저장돼요.
      </div>
    </div>

    <div class="note" style="margin-top:14px">
      EXIF 미보장·중복 사진 유죄 판정 없음. 샘플 뱃지는 UI 예시용입니다.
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

    <h2 class="section">가입 <span class="badge-sample">샘플 데모</span></h2>
    <div class="form-row">
      <label>닉네임</label>
      <input id="ob-nickname" placeholder="2~16자" value="새이닝메이트"/>
    </div>
    <div class="form-row">
      <label>생년월일 (연·월·일)</label>
      <input id="ob-birth" type="date" value="2000-04-10" min="1900-01-01" max="2026-11-25"/>
      <div class="hint">만 14세 이상만 가입 가능. 로컬 가입은 본인·연령 인증이 아닙니다.</div>
    </div>
    <div class="form-row">
      <label>응원팀</label>
      <select id="ob-team">${teamOpts}</select>
    </div>
    <div class="caption">
      10대 사용자는 기본 공개범위가 <b>friends</b>로, 좌석이 비공개로 설정됩니다. 1:1 DM은 제공되지 않습니다.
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
