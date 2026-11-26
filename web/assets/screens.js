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
  myProfile: null,          // /v1/me (hydrated)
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

    <h2 class="section">우리 크루</h2>
    <div class="ticket" data-nav="crew-chat" style="cursor:pointer">
      <div class="row" style="padding:0">
        <div class="row-tight">
          <span class="avatar">광</span>
          <div>
            <div style="font-weight:800">광주본진메이트</div>
            <div class="caption">멤버 ${crews[0].members}명 · 새 메시지 3</div>
          </div>
        </div>
        ${icon.chevron}
      </div>
    </div>

    <h2 class="section">공식 클립</h2>
    <div class="ticket" data-nav="official-clips" style="cursor:pointer">
      <div class="row-tight" style="gap:12px">
        <span style="width:48px;height:48px;border-radius:12px;background:var(--forest);color:#fff;display:inline-flex;align-items:center;justify-content:center;flex:none">${icon.clip}</span>
        <div style="flex:1">
          <div style="font-weight:800">공식 클립 바로가기</div>
          <div class="caption">수동 큐레이션 예시 · 외부 공식 채널로 이동</div>
        </div>
        ${icon.chevron}
      </div>
    </div>

    <div class="note" style="margin-top:14px">
      이 화면의 수치·크루·메시지는 <b>미리보기용 샘플</b>이에요.
    </div>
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
export function screen_clubhouse() {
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
