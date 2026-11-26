// 라우팅 + 상호작용. 단일 화면 모드 (`?screen=id`) 또는 기본 home.
// capture=1 모드에서는 API 호출을 건너뛰고 샘플 데이터로 즉시 렌더 (스냅샷용 결정성).
import { SCREENS, state, escapeHTML } from "./screens.js";

const BASE = ""; // same origin

function qs() {
  const p = new URLSearchParams(location.search);
  return {
    screen: p.get("screen") || "home",
    capture: p.get("capture") === "1",
  };
}

async function hydrateFor(screenId, capture) {
  if (capture) return;  // 스냅샷은 샘플 데이터로 결정적 렌더.
  const token = await ensureAuthToken();
  if (!token) return;
  const auth = { Authorization: `Bearer ${token}` };
  try {
    if (["home","my","calendar"].includes(screenId)) {
      const [stats, atts, me] = await Promise.all([
        fetch(`${BASE}/v1/stats/me`, { headers: auth }).then(r => r.ok ? r.json() : null),
        fetch(`${BASE}/v1/attendances`, { headers: auth }).then(r => r.ok ? r.json() : null),
        fetch(`${BASE}/v1/me`, { headers: auth }).then(r => r.ok ? r.json() : null),
      ]);
      if (stats) state.stats = stats;
      if (atts) state.attendances = atts;
      if (me) {
        state.myProfile = me;
        state.signupUser = { nickname: me.nickname, team_name: me.team_code };
      }
    }
    if (screenId === "record") {
      const r = await fetch(`${BASE}/v1/games?date=${state.recordForm.date}`, { headers: auth });
      if (r.ok) {
        const gs = await r.json();
        state.gamesForDate = gs;
        // 현재 선택된 game_id가 오늘 리스트에 있으면 유지한다 (DH2 선택 보존).
        // 없을 때만 미등록 첫 경기를 기본 선택한다.
        const currentId = state.recordForm.game_id;
        const stillValid = currentId && gs.some(g => g.id === currentId);
        if (gs.length && !state.recordForm.editing_id && !stillValid) {
          const existing = new Set((state.attendances || []).map(a => a.game_id));
          const unused = gs.find(g => !existing.has(g.id)) || gs[0];
          if (unused) {
            state.recordForm.game_id = unused.id;
            state.recordForm.cheer_team = unused.home_team;
          }
        }
      }
    }
    if (screenId === "ranking") {
      const f = state.rankingFilters;
      const url = `${BASE}/v1/rankings?scope=${f.scope}&metric=${f.metric}&verified_only=${f.verified_only}`;
      const r = await fetch(url, { headers: auth });
      if (r.ok) state.rankingData = await r.json();
    }
    // my: /v1/me는 위에서 함께 로드 (home/calendar/my 공통).
  } catch (_) { /* 오프라인 폴백 */ }
}

async function render() {
  const { screen, capture } = qs();
  await hydrateFor(screen, capture);
  const root = document.getElementById("app");
  const def = SCREENS[screen] || SCREENS.home;
  root.innerHTML = `<div class="screen" data-screen="${screen}">${def.fn()}</div>`;
  document.body.classList.toggle("capture", capture);
  document.title = `${def.title} · 가칭 이닝메이트`;
  wire(root);
  // My 화면: 선택된 privacy 반영
  const privacySel = root.querySelector("#my-privacy");
  if (privacySel && state.signupUser) {
    // noop; future fetch /v1/me could prime value
  }
}

function navTo(id) {
  const url = new URL(location.href);
  url.searchParams.set("screen", id);
  history.pushState({}, "", url);
  render();
}

function wire(root) {
  // 탭/이동
  root.querySelectorAll("[data-nav]").forEach(el => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      const id = el.getAttribute("data-nav");
      if (!id) return;
      navTo(id);
    });
  });

  // 세그먼트 전환 (클럽하우스)
  const seg = root.querySelector("#seg-club");
  if (seg) {
    seg.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-seg]");
      if (!btn) return;
      seg.querySelectorAll("button").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      const map = { feed: "feed", friend: "friend", crew: "crew", rank: "rank" };
      root.querySelectorAll("[data-pane]").forEach(p => {
        p.hidden = p.dataset.pane !== map[btn.dataset.seg];
      });
    });
  }

  // data-action 라우팅
  root.addEventListener("click", async (e) => {
    const t = e.target.closest("[data-action]");
    if (!t) return;
    const action = t.dataset.action;
    const value = t.dataset.value;
    if (action === "cal-prev" || action === "cal-next") {
      state.calendarMonth = value;
      state.calendarSelected = `${value}-01`;
      render();
    } else if (action === "cal-pick") {
      state.calendarSelected = value;
      render();
    } else if (action === "record-new-at") {
      state.recordForm.editing_id = null;
      state.recordForm.date = value;
      state.recordForm.memo = "";
      state.recordForm.seat = "";
      state.recordSaveMsg = "";
      navTo("record");
    } else if (action === "record-edit") {
      const att = (state.attendances || []).find(a => a.id === +value);
      if (att) {
        state.recordForm = {
          date: att.game_date, game_id: att.game_id,
          cheer_team: att.cheer_team, seat: att.seat || "",
          seat_private: !!att.seat_private, memo: att.memo || "",
          privacy: att.privacy, editing_id: att.id,
        };
        navTo("record");
      }
    } else if (action === "record-delete") {
      if (!confirm("정말 삭제할까요?")) return;
      const token = await ensureAuthToken();
      const r = await fetch(`${BASE}/v1/attendances/${value}`, {
        method: "DELETE", headers: { Authorization: `Bearer ${token}` },
      });
      if (r.status === 204) {
        state.attendances = (state.attendances || []).filter(a => a.id !== +value);
        state.stats = null; // 재조회
        render();
      } else {
        alert(`삭제 실패: ${r.status}`);
      }
    } else if (action === "rank-scope") {
      state.rankingFilters.scope = value; state.rankingData = null; render();
    } else if (action === "rank-metric") {
      state.rankingFilters.metric = value; state.rankingData = null; render();
    } else if (action === "rank-verified") {
      state.rankingFilters.verified_only = !state.rankingFilters.verified_only;
      state.rankingData = null; render();
    }
  });

  // 기록 폼 필드
  const recDate = root.querySelector("#rec-date");
  if (recDate) {
    recDate.addEventListener("change", async () => {
      state.recordForm.date = recDate.value;
      state.gamesForDate = null;
      await render();
    });
  }
  const recGame = root.querySelector("#rec-game");
  if (recGame) {
    recGame.addEventListener("change", () => {
      state.recordForm.game_id = recGame.value;
      const g = (state.gamesForDate || []).find(x => x.id === recGame.value);
      if (g) state.recordForm.cheer_team = g.home_team;
      render();
    });
  }
  ["rec-cheer","rec-seat","rec-memo","rec-privacy"].forEach(id => {
    const el = root.querySelector(`#${id}`);
    if (!el) return;
    el.addEventListener("input", () => {
      const f = state.recordForm;
      if (id === "rec-cheer") f.cheer_team = el.value;
      else if (id === "rec-seat") f.seat = el.value;
      else if (id === "rec-memo") f.memo = el.value;
      else if (id === "rec-privacy") f.privacy = el.value;
    });
  });
  const seatPriv = root.querySelector("#rec-seatprivate");
  if (seatPriv) seatPriv.addEventListener("change", () => {
    state.recordForm.seat_private = seatPriv.checked;
  });

  // 기록 저장 (생성/수정)
  const saveBtn = root.querySelector("#btn-save-record");
  if (saveBtn) saveBtn.addEventListener("click", async () => {
    const token = await ensureAuthToken();
    const msg = root.querySelector("#save-msg");
    if (!token) { msg.textContent = "저장에 필요한 로그인 정보가 없어요."; return; }
    const f = state.recordForm;
    const body = {
      game_id: f.game_id, cheer_team: f.cheer_team,
      seat: f.seat || null, seat_private: !!f.seat_private,
      memo: f.memo || null, privacy: f.privacy || "friends",
    };
    let r;
    if (f.editing_id) {
      r = await fetch(`${BASE}/v1/attendances/${f.editing_id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          seat: body.seat, seat_private: body.seat_private,
          memo: body.memo, privacy: body.privacy,
          cheer_team: body.cheer_team,
        }),
      });
    } else {
      r = await fetch(`${BASE}/v1/attendances`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify(body),
      });
    }
    if (r.status === 201 || r.status === 200) {
      msg.textContent = f.editing_id ? "수정했습니다." : "저장했습니다.";
      state.attendances = null; state.stats = null;
      state.recordForm.editing_id = null;
      state.recordSaveMsg = msg.textContent;
      // 저장한 월/일로 캘린더 포커스 이동 (방금 쓴 기록이 보이도록)
      if (f.date && /^\d{4}-\d{2}-\d{2}$/.test(f.date)) {
        state.calendarMonth = f.date.slice(0, 7);
        state.calendarSelected = f.date;
      }
      setTimeout(() => navTo("calendar"), 400);
    } else if (r.status === 409) {
      msg.textContent = "이미 등록된 경기입니다. (409)";
    } else {
      let detail = "";
      try { detail = (await r.json()).detail || ""; } catch {}
      msg.textContent = `저장 실패: ${r.status} ${detail}`;
    }
  });

  // 데모 초기화
  const resetBtn = root.querySelector("#btn-reset");
  if (resetBtn) resetBtn.addEventListener("click", async () => {
    const token = await ensureAuthToken();
    if (!token) return alert("로그인 정보가 없어요.");
    const r = await fetch(`${BASE}/v1/demo/reset`, {
      method: "POST", headers: { Authorization: `Bearer ${token}` },
    });
    const msg = root.querySelector("#my-save-msg");
    if (msg) msg.textContent = r.ok ? "데모 데이터를 초기화했습니다." : "초기화 실패";
    state.attendances = null; state.stats = null;
    if (r.ok) setTimeout(render, 400);
  });

  // 마이: 응원팀/공개범위 저장
  const myTeam = root.querySelector("#my-team");
  const myPriv = root.querySelector("#my-privacy");
  const mySave = root.querySelector("#my-save-msg");
  async function saveMy(field, val) {
    const token = await ensureAuthToken();
    if (!token) return;
    const r = await fetch(`${BASE}/v1/me`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ [field]: val }),
    });
    if (mySave) mySave.textContent = r.ok ? "저장했습니다." : `실패: ${r.status}`;
    if (r.ok) {
      state.myProfile = { ...(state.myProfile || {}), [field]: val };
      if (field === "team_code") {
        state.signupUser = { ...(state.signupUser || {}), team_name: val };
      }
    }
  }
  if (myTeam) myTeam.addEventListener("change", () => saveMy("team_code", myTeam.value));
  if (myPriv) myPriv.addEventListener("change", () => saveMy("privacy", myPriv.value));

  // 로컬 토큰 지우기
  const localClear = root.querySelector("#btn-local-clear");
  if (localClear) localClear.addEventListener("click", () => {
    localStorage.removeItem("inningmate.token");
    localStorage.removeItem("inningmate.chat");
    if (mySave) mySave.textContent = "로컬 토큰·채팅을 지웠습니다.";
  });

  // 가입
  const signupBtn = root.querySelector("#btn-signup");
  if (signupBtn) signupBtn.addEventListener("click", async () => {
    const nick = root.querySelector("#ob-nickname").value.trim();
    const birth = root.querySelector("#ob-birth").value;
    const team = root.querySelector("#ob-team").value;
    const msg = root.querySelector("#ob-msg");
    if (!nick || !birth || !team) { msg.textContent = "모든 필드를 입력하세요."; return; }
    const r = await fetch(`${BASE}/v1/auth/signup`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nickname: nick, birthdate: birth, team_code: team }),
    });
    if (r.ok) {
      const j = await r.json();
      localStorage.setItem("inningmate.token", j.token);
      state.signupUser = { nickname: j.nickname, team_name: team };
      state.myProfile = { nickname: j.nickname, team_code: team, privacy: "friends" };
      state.stats = null; state.attendances = null;
      navTo("home");
    } else {
      let detail = ""; try { detail = (await r.json()).detail; } catch {}
      msg.textContent = `가입 실패 (${r.status}): ${detail || ""}`;
    }
  });

  // 크루 채팅
  const sendBtn = root.querySelector("#chat-send");
  if (sendBtn) {
    const input = root.querySelector("#chat-input");
    const list = root.querySelector("#chat-list");
    // 복원 (persist 없음)
    const saved = safeParse(localStorage.getItem("inningmate.chat")) || [];
    for (const m of saved) appendMessage(list, m.text);
    const send = () => {
      const v = (input.value || "").trim();
      if (!v) return;
      const text = v.slice(0, 300);
      appendMessage(list, text);
      // persist 한 번만
      const arr = safeParse(localStorage.getItem("inningmate.chat")) || [];
      arr.push({ text, at: Date.now() });
      if (arr.length > 200) arr.splice(0, arr.length - 200);
      localStorage.setItem("inningmate.chat", JSON.stringify(arr));
      input.value = "";
    };
    sendBtn.addEventListener("click", send);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); send(); }
    });
  }

  // 공식 클립 검색 (로컬 필터)
  const clipSearch = root.querySelector("#clip-search");
  if (clipSearch) {
    clipSearch.addEventListener("input", () => {
      const q = clipSearch.value.trim();
      const items = root.querySelectorAll("#clip-list .ticket");
      let shown = 0;
      items.forEach(el => {
        const vis = !q || el.textContent.includes(q);
        el.style.display = vis ? "" : "none";
        if (vis) shown++;
      });
      const r = root.querySelector("#clip-search-result");
      if (r) r.textContent = q ? `${shown}개 결과` : "";
    });
  }

  // 친구 검색 (샘플 로컬)
  const friendSearch = root.querySelector("#friend-search");
  if (friendSearch) {
    friendSearch.addEventListener("input", () => {
      const q = friendSearch.value.trim();
      const r = root.querySelector("#friend-search-result");
      if (!r) return;
      r.textContent = q ? `"${q}" 샘플 검색 결과 없음 (로컬 데모)` : "10대 보호: 1:1 DM 없음, 좌석은 기본 비공개입니다.";
    });
  }
}

function appendMessage(list, text) {
  const row = document.createElement("div");
  row.className = "chat-row me";
  const bubble = document.createElement("div");
  bubble.className = "bubble me";
  bubble.textContent = text;
  row.appendChild(bubble);
  list.appendChild(row);
  list.scrollTop = list.scrollHeight;
}

function safeParse(s) {
  try { return s ? JSON.parse(s) : null; } catch { return null; }
}

async function ensureAuthToken() {
  let t = localStorage.getItem("inningmate.token");
  if (t) return t;
  try {
    const r = await fetch(`${BASE}/v1/auth/demo`, { method: "POST" });
    if (!r.ok) return null;
    const j = await r.json();
    localStorage.setItem("inningmate.token", j.token);
    return j.token;
  } catch (_) { return null; }
}

window.addEventListener("popstate", render);
document.addEventListener("DOMContentLoaded", render);
