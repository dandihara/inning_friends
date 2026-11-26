// 라우팅 + 상호작용. 단일 화면 모드 (`?screen=id`) 또는 기본 home.
// capture=1 모드에서는 API 호출을 건너뛰고 샘플 데이터로 즉시 렌더 (스냅샷용 결정성).
import { SCREENS, state, escapeHTML } from "./screens.js";

const BASE = ""; // same origin

// ---------- auth state ----------
// Public providers config from GET /v1/auth/providers; fetched once.
let providersCfg = null;
let authState = { kind: "unknown", user: null, pending: null };

function readCookie(name) {
  const m = document.cookie.match(new RegExp("(?:^|; )" + name.replace(/[.$?*|{}()[\]\\/+^]/g, "\\$&") + "=([^;]*)"));
  return m ? decodeURIComponent(m[1]) : null;
}

async function fetchProviders() {
  if (providersCfg) return providersCfg;
  try {
    const r = await fetch(`${BASE}/v1/auth/providers`);
    providersCfg = r.ok ? await r.json() : { providers: [], demo_mode: false };
  } catch {
    providersCfg = { providers: [], demo_mode: false };
  }
  return providersCfg;
}

// Authenticated fetch. Prefers HttpOnly cookie session (adds X-CSRF-Token for
// mutations). Only attaches legacy Bearer when a cookie is absent AND demo
// mode is on — a stale demo token must never silently re-authenticate against
// a production backend where cookies have been cleared.
async function authFetch(url, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  const headers = new Headers(opts.headers || {});
  const csrf = readCookie("im_csrf");
  const haveCookie = !!readCookie("im_sess") || !!csrf;
  if (csrf && !["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRF-Token", csrf);
  }
  if (!haveCookie && providersCfg && providersCfg.demo_mode) {
    const bearer = localStorage.getItem("inningmate.token");
    if (bearer && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${bearer}`);
    }
  }
  return fetch(url, { ...opts, headers, credentials: "same-origin" });
}

async function loadMe() {
  const r = await authFetch(`${BASE}/v1/me`);
  if (!r.ok) return null;
  return r.json();
}

async function ensureAuthState() {
  // Resolve demo opt-in before probing a legacy token after a page reload.
  await fetchProviders();
  // No session hint means there is nothing to probe. Normal anonymous entry
  // should not generate an expected 401/error in the browser console.
  const haveSessionHint = !!readCookie("im_csrf") ||
    (providersCfg.demo_mode && !!localStorage.getItem("inningmate.token"));
  if (!haveSessionHint) {
    authState = { kind: "anonymous", user: null, pending: null };
    return authState;
  }
  // Prefer cookie session; probe /v1/me. If 200 we're logged in. If 401 we
  // present the login UI (no silent demo fallback — honest unauthenticated).
  const me = await loadMe();
  if (me) {
    authState = { kind: "user", user: me, pending: null };
    return authState;
  }
  authState = { kind: "anonymous", user: null, pending: null };
  return authState;
}

function loadGisScript() {
  return new Promise((resolve, reject) => {
    if (window.google && window.google.accounts && window.google.accounts.id) {
      return resolve();
    }
    // Remove any previously failed script tag so we can actually retry fetch
    // rather than reattaching listeners to a dead cached element.
    const existing = document.querySelector('script[data-gis="1"]');
    if (existing && existing.dataset.failed === "1") existing.remove();
    const already = document.querySelector('script[data-gis="1"]');
    if (already) {
      already.addEventListener("load", () => resolve());
      already.addEventListener("error", (e) => { already.dataset.failed = "1"; reject(e); });
      return;
    }
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.defer = true;
    s.dataset.gis = "1";
    s.onload = () => resolve();
    s.onerror = (e) => { s.dataset.failed = "1"; reject(e); };
    document.head.appendChild(s);
  });
}

// Current in-flight attempt (nonce + csrf + id). Created afresh on every
// login screen render (and on every explicit retry).
let currentAttempt = null;
// Client id of the active login screen — remembered so that an explicit
// 다시 시도 click after any failure can reinitialize GIS with a fresh nonce
// without re-rendering the whole screen or opening an automatic consent.
let currentClientId = null;
// Guard to prevent concurrent/double submissions of the same (or stale) credential.
let authBusy = false;

async function createLoginAttempt() {
  const r = await fetch(`${BASE}/v1/auth/google/attempt`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
    credentials: "same-origin",
  });
  if (!r.ok) throw new Error(`attempt failed ${r.status}`);
  currentAttempt = await r.json();
  return currentAttempt;
}

function showLoginRetry(text) {
  const msg = document.getElementById("login-msg");
  if (!msg) return;
  msg.innerHTML = "";
  const t = document.createElement("span");
  t.textContent = (text || "") + " ";
  const retry = document.createElement("button");
  retry.type = "button";
  retry.className = "btn-link";
  retry.id = "btn-google-retry";
  retry.textContent = "다시 시도";
  retry.addEventListener("click", () => {
    if (!currentClientId) return;
    retry.disabled = true;
    initGoogleButton(currentClientId);
  });
  msg.append(t, retry);
}

async function onGoogleCredential(credential) {
  if (authBusy) return;
  authBusy = true;
  const msg = document.getElementById("login-msg");
  if (msg) msg.textContent = "Google 응답 확인 중...";
  try {
    if (!currentAttempt) {
      showLoginRetry("로그인 세션이 만료되었습니다.");
      return;
    }
    // Attempt is single-use regardless of outcome: consume BEFORE the network
    // call so a slow/duplicate callback can't reuse it.
    const consumedAttempt = currentAttempt;
    currentAttempt = null;
    let r;
    try {
      r = await fetch(`${BASE}/v1/auth/google/callback`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": consumedAttempt.csrf_token,
        },
        body: JSON.stringify({ credential, attempt_id: consumedAttempt.attempt_id }),
        credentials: "same-origin",
      });
    } catch (_) {
      showLoginRetry("네트워크 오류입니다.");
      return;
    }
    if (!r.ok) {
      showLoginRetry("로그인을 완료할 수 없습니다.");
      return;
    }
    const body = await r.json();
    // Any prior demo bearer must go — real Google session is authoritative.
    try { localStorage.removeItem("inningmate.token"); } catch (_) {}
    if (body.status === "ok") {
      authState = { kind: "user", user: body.user, pending: null };
      state.stats = null; state.attendances = null; state.myProfile = null;
      render();
    } else if (body.status === "pending") {
      authState = { kind: "pending", user: null,
        pending: { id: body.pending_id, csrf: body.csrf_token,
                   suggested: body.suggested_display_name } };
      render();
    } else {
      showLoginRetry("예상치 못한 응답입니다.");
    }
  } finally {
    authBusy = false;
  }
}

async function initGoogleButton(clientId) {
  currentClientId = clientId;
  // Clear any stale attempt so a failed init cannot re-use an old nonce.
  currentAttempt = null;
  const msg = document.getElementById("login-msg");
  if (msg) msg.textContent = "";
  try {
    await loadGisScript();
  } catch (_) {
    showLoginRetry("Google 로그인을 불러오지 못했습니다.");
    return;
  }
  let attempt;
  try {
    attempt = await createLoginAttempt();
  } catch (_) {
    showLoginRetry("로그인 준비에 실패했습니다.");
    return;
  }
  try {
    window.google.accounts.id.initialize({
      client_id: clientId,
      callback: (resp) => onGoogleCredential(resp && resp.credential),
      auto_select: false,
      cancel_on_tap_outside: true,
      ux_mode: "popup",
      nonce: attempt.nonce,
    });
    const btnEl = document.getElementById("gis-btn");
    if (!btnEl) return;
    btnEl.innerHTML = "";
    window.google.accounts.id.renderButton(
      btnEl,
      { theme: "outline", size: "large", width: 320 },
    );
  } catch (_) {
    showLoginRetry("Google 버튼 초기화에 실패했습니다.");
  }
}

async function renderLogin(root) {
  const cfg = await fetchProviders();
  const google = cfg.providers.find(p => p.id === "google");
  const demo = !!cfg.demo_mode;
  root.innerHTML = `
    <div class="screen" data-screen="login">
      <div class="login-wrap">
        <h2 class="login-title">이닝메이트 로그인</h2>
        <p class="login-desc">좌석·메모·직관 기록은 로그인한 뒤에만 저장됩니다.</p>
        <div id="gis-btn" class="login-gis"></div>
        <div id="login-msg" class="login-msg" role="status" aria-live="polite"></div>
        ${google ? "" : `<p class="login-unavail">Google 로그인이 아직 설정되지 않았습니다. 관리자에게 문의해 주세요.</p>`}
        ${demo ? `
          <hr class="login-sep"/>
          <section class="login-demo">
            <h3 class="login-demo-title">로컬 데모</h3>
            <p class="login-demo-desc">로컬 테스트용 체험 모드입니다.</p>
            <button id="btn-demo-login" class="btn-secondary" type="button">데모 사용자로 입장</button>
            <button id="btn-demo-signup" class="btn-link" type="button">데모 신규 가입</button>
          </section>` : ""}
      </div>
    </div>`;
  if (google) {
    await initGoogleButton(google.client_id);
  }
  const demoBtn = document.getElementById("btn-demo-login");
  if (demoBtn) {
    demoBtn.addEventListener("click", async () => {
      const r = await fetch(`${BASE}/v1/auth/demo`, { method: "POST" });
      if (!r.ok) {
        document.getElementById("login-msg").textContent = "데모 로그인에 실패했습니다.";
        return;
      }
      const j = await r.json();
      localStorage.setItem("inningmate.token", j.token);
      authState = { kind: "user", user: { id: j.user_id, nickname: j.nickname }, pending: null };
      render();
    });
  }
  const demoSignup = document.getElementById("btn-demo-signup");
  if (demoSignup) {
    demoSignup.addEventListener("click", () => {
      const url = new URL(location.href);
      url.searchParams.set("screen", "onboarding");
      url.searchParams.set("demo", "1");
      history.pushState({}, "", url);
      render();
    });
  }
}

async function renderPendingOnboarding(root) {
  let teams = [];
  try {
    const r = await fetch(`${BASE}/v1/teams`);
    if (r.ok) teams = await r.json();
  } catch (_) { /* fall through with empty list */ }
  const options = teams.map(t =>
    `<option value="${escapeHTML(t.code)}">${escapeHTML(t.name)}</option>`
  ).join("");
  root.innerHTML = `
    <div class="screen" data-screen="onboarding">
      <div class="login-wrap">
        <h2 class="login-title">가입 완료하기</h2>
        <p class="login-desc">Google 계정은 확인되었습니다.
          이닝메이트에서 쓸 닉네임·응원팀·생년월일을 입력하세요.
          (생년월일은 본인 자가 선언입니다.)</p>
        <label class="form-row">닉네임
          <input id="ob-nickname" maxlength="16" required/>
        </label>
        <label class="form-row">생년월일
          <input id="ob-birth" type="date" required/>
        </label>
        <label class="form-row">응원팀
          <select id="ob-team">${options}</select>
        </label>
        <div class="form-actions">
          <button id="btn-pending-complete" class="btn-primary" type="button">가입 완료</button>
          <button id="btn-pending-cancel" class="btn-link" type="button">취소</button>
        </div>
        <div id="ob-msg" class="login-msg" role="status" aria-live="polite"></div>
      </div>
    </div>`;
  const completeBtn = document.getElementById("btn-pending-complete");
  completeBtn.addEventListener("click", async () => {
    if (completeBtn.disabled) return;
    const msg = document.getElementById("ob-msg");
    const body = {
      pending_id: authState.pending.id,
      nickname: document.getElementById("ob-nickname").value.trim(),
      birthdate: document.getElementById("ob-birth").value,
      team_code: document.getElementById("ob-team").value,
    };
    if (!body.nickname || !body.birthdate) { msg.textContent = "모든 필드를 입력하세요."; return; }
    completeBtn.disabled = true;
    msg.textContent = "가입 처리 중...";
    try {
      const r = await fetch(`${BASE}/v1/auth/pending/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json",
                   "X-CSRF-Token": authState.pending.csrf },
        body: JSON.stringify(body),
        credentials: "same-origin",
      });
      if (r.ok) {
        const j = await r.json();
        authState = { kind: "user", user: j.user, pending: null };
        state.stats = null; state.attendances = null; state.myProfile = null;
        render();
      } else {
        let detail = ""; try { detail = (await r.json()).detail; } catch {}
        msg.textContent = `실패 (${r.status}): ${detail || ""}`;
      }
    } catch (e) {
      msg.textContent = `네트워크 오류: ${String(e).slice(0, 120)}`;
    } finally {
      completeBtn.disabled = false;
    }
  });
  document.getElementById("btn-pending-cancel").addEventListener("click", () => {
    authState = { kind: "anonymous", user: null, pending: null };
    render();
  });
}

function qs() {
  const p = new URLSearchParams(location.search);
  return {
    screen: p.get("screen") || "home",
    capture: p.get("capture") === "1",
  };
}

async function hydrateFor(screenId, capture) {
  if (capture) return;  // 스냅샷은 샘플 데이터로 결정적 렌더.
  try {
    if (["home","my","calendar"].includes(screenId)) {
      const [stats, atts, me] = await Promise.all([
        authFetch(`${BASE}/v1/stats/me`).then(r => r.ok ? r.json() : null),
        authFetch(`${BASE}/v1/attendances`).then(r => r.ok ? r.json() : null),
        authFetch(`${BASE}/v1/me`).then(r => r.ok ? r.json() : null),
      ]);
      if (stats) state.stats = stats;
      if (atts) state.attendances = atts;
      if (me) {
        state.myProfile = me;
        state.signupUser = { nickname: me.nickname, team_name: me.team_code };
      }
    }
    if (screenId === "record") {
      const r = await authFetch(`${BASE}/v1/games?date=${state.recordForm.date}`);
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
      const r = await authFetch(url);
      if (r.ok) state.rankingData = await r.json();
    }
    // my: /v1/me는 위에서 함께 로드 (home/calendar/my 공통).
  } catch (_) { /* 오프라인 폴백 */ }
}

async function render() {
  const { screen, capture } = qs();
  const root = document.getElementById("app");
  if (!capture) {
    if (authState.kind === "unknown") await ensureAuthState();
    if (authState.kind === "pending") { await renderPendingOnboarding(root); return; }
    if (authState.kind === "anonymous") {
      // Explicit dev signup route only available while demo_mode is on.
      const p = new URLSearchParams(location.search);
      const demoSignup = p.get("screen") === "onboarding" && p.get("demo") === "1";
      const cfg = await fetchProviders();
      if (demoSignup && cfg.demo_mode) {
        const def = SCREENS.onboarding;
        if (def) {
          root.innerHTML = `<div class="screen" data-screen="onboarding">${def.fn()}</div>`;
          wire(root);
          return;
        }
      }
      await renderLogin(root);
      return;
    }
  }
  await hydrateFor(screen, capture);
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
      const r = await authFetch(`${BASE}/v1/attendances/${value}`, { method: "DELETE" });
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
    const msg = root.querySelector("#save-msg");
    const f = state.recordForm;
    const body = {
      game_id: f.game_id, cheer_team: f.cheer_team,
      seat: f.seat || null, seat_private: !!f.seat_private,
      memo: f.memo || null, privacy: f.privacy || "friends",
    };
    const jsonHeaders = { "Content-Type": "application/json" };
    let r;
    if (f.editing_id) {
      r = await authFetch(`${BASE}/v1/attendances/${f.editing_id}`, {
        method: "PATCH", headers: jsonHeaders,
        body: JSON.stringify({
          seat: body.seat, seat_private: body.seat_private,
          memo: body.memo, privacy: body.privacy,
          cheer_team: body.cheer_team,
        }),
      });
    } else {
      r = await authFetch(`${BASE}/v1/attendances`, {
        method: "POST", headers: jsonHeaders, body: JSON.stringify(body),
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
    const r = await authFetch(`${BASE}/v1/demo/reset`, { method: "POST" });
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
    const r = await authFetch(`${BASE}/v1/me`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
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

  // 로그아웃 버튼 (가시 UI)
  const logoutBtn = root.querySelector("#btn-logout");
  if (logoutBtn) logoutBtn.addEventListener("click", () => doLogout());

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
      authState = { kind: "user", user: { id: j.user_id, nickname: j.nickname }, pending: null };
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

// Legacy shim: never auto-provisions a demo token. Returns the existing
// localStorage bearer if any (demo mode fallback for older browsers that have
// disabled cookies). Social login uses HttpOnly cookies + CSRF — see
// authFetch/onGoogleCredential above.
async function ensureAuthToken() {
  return localStorage.getItem("inningmate.token") || null;
}

async function doLogout() {
  const haveCookie = !!readCookie("im_sess");
  let ok = true;
  try {
    const r = await fetch(`${BASE}/v1/auth/logout`, {
      method: "POST", credentials: "same-origin",
      headers: { "X-CSRF-Token": readCookie("im_csrf") || "" },
    });
    ok = r.ok;
  } catch (_) {
    ok = false;
  }
  // Only clear local state when the server confirmed revocation, or we had no
  // active cookie to begin with. A failed server call with a still-valid cookie
  // must not fake a local logout.
  if (!ok && haveCookie) {
    const msg = document.getElementById("my-save-msg");
    if (msg) msg.textContent = "로그아웃 실패: 네트워크를 확인하세요.";
    return;
  }
  localStorage.removeItem("inningmate.token");
  authState = { kind: "anonymous", user: null, pending: null };
  state.stats = null; state.attendances = null; state.myProfile = null;
  render();
}
window.inningmateLogout = doLogout;

window.addEventListener("popstate", render);
document.addEventListener("DOMContentLoaded", render);
