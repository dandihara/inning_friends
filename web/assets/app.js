// 라우팅 + 상호작용. 단일 화면 모드 (`?screen=id`) 또는 기본 home.
// capture=1 모드에서는 API 호출을 건너뛰고 샘플 데이터로 즉시 렌더 (스냅샷용 결정성).
import { SCREENS, state, escapeHTML } from "./screens.js";

const BASE = ""; // same origin

// ---------- auth state ----------
// Public providers config from GET /v1/auth/providers; fetched once.
let providersCfg = null;
let authState = { kind: "unknown", user: null, pending: null };

// Monotonic counter bumped on EVERY authenticated identity change (login,
// pending→user completion, demo signup/login, logout). In-flight social/user
// fetches snapshot this value; if the counter has advanced by the time the
// response returns, they drop it on the floor instead of writing stale data
// into a new actor's client state. Frontend cache is NEVER server authorization,
// but it is the only thing standing between actor A's cached own private
// attendance and actor B's eyes after a SPA account swap.
let clientIdentityEpoch = 0;
export function getClientIdentityEpoch() { return clientIdentityEpoch; }

function resetPrivateClientState() {
  clientIdentityEpoch++;
  state.stats = null;
  state.attendances = null;
  state.myProfile = null;
  state.signupUser = null;
  state.gamesForDate = null;
  state.recordSaveMsg = "";
  state.recordForm = {
    date: state.recordForm ? state.recordForm.date : "2026-07-11",
    game_id: state.recordForm ? state.recordForm.game_id : "KBO20260711KIALG1",
    cheer_team: state.recordForm ? state.recordForm.cheer_team : "KIA",
    seat: "", seat_private: true, memo: "",
    privacy: "friends", editing_id: null,
  };
  state.clips = { mode: "mine", team: null, items: null, next_cursor: null, loading: false, error: null };
  state.standings = null;
  state.crewList = null;
  state.heroes = { kind: "win", data: null };
  state.rankingData = null;
  state.rankingFilters = { scope: "friends", metric: "winrate", verified_only: false, crew_id: null };
  state.splits = null;
  state.winningHitters = null;
  state.followingStats = { items: null, loading: false, error: null };
  state.social = {
    subtab: "feed",
    feedScope: "friends",
    feed: { items: null, next_cursor: null, loading: false, error: null },
    search: { q: "", items: [], loading: false, error: null, seq: 0 },
    connections: { kind: "friends", items: null, next_cursor: null, loading: false, error: null },
    blocks: { items: null, loading: false, error: null },
    pending: {},
    report: { open: null, reason: "spam", detail: "", msg: "", submitting: false },
  };
  try {
    const modal = document.querySelector(".sns-modal-backdrop");
    if (modal) modal.remove();
  } catch (_) {}
}
// Expose for QA harness (visible SPA button + route-intercept tests).
if (typeof window !== "undefined") window.__resetPrivateClientState = resetPrivateClientState;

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
      showLoginRetry("로그인 세션이 만료됐어요.");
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
      showLoginRetry("로그인을 마치지 못했어요.");
      return;
    }
    const body = await r.json();
    // Any prior demo bearer must go — real Google session is authoritative.
    try { localStorage.removeItem("inningmate.token"); } catch (_) {}
    if (body.status === "ok") {
      resetPrivateClientState();
      authState = { kind: "user", user: body.user, pending: null };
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
    showLoginRetry("Google 로그인을 불러오지 못했어요.");
    return;
  }
  let attempt;
  try {
    attempt = await createLoginAttempt();
  } catch (_) {
    showLoginRetry("로그인을 준비하지 못했어요.");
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
    showLoginRetry("Google 버튼을 불러오지 못했어요.");
  }
}

async function renderLogin(root) {
  const cfg = await fetchProviders();
  const google = cfg.providers.find(p => p.id === "google");
  const demo = !!cfg.demo_mode;
  root.innerHTML = `
    <div class="screen" data-screen="login">
      <div class="login-wrap">
        <div class="login-brand"><img src="/assets/icons/pwa-192.png" alt=""/><span class="wordmark">INNINGMATE</span></div>
        <h2 class="login-title">이닝메이트 로그인</h2>
        <p class="login-desc">직관 기록·좌석·메모는 로그인해야 저장돼요.</p>
        <div id="gis-btn" class="login-gis"></div>
        <div id="login-msg" class="login-msg" role="status" aria-live="polite"></div>
        ${google ? "" : `<p class="login-unavail">Google 로그인이 아직 설정되지 않았어요. 관리자에게 문의해 주세요.</p>`}
        ${demo ? `
          <hr class="login-sep"/>
          <section class="login-demo">
            <h3 class="login-demo-title">로컬 데모</h3>
            <p class="login-demo-desc">로컬 테스트용 체험 모드예요.</p>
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
        document.getElementById("login-msg").textContent = "데모 로그인에 실패했어요.";
        return;
      }
      const j = await r.json();
      resetPrivateClientState();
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
        <p class="login-desc">Google 계정을 확인했어요.
          이닝메이트에서 쓸 닉네임·응원팀·생년월일을 입력해 주세요.
          (생년월일은 직접 입력한 값으로만 확인해요.)</p>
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
    if (!body.nickname || !body.birthdate) { msg.textContent = "모든 항목을 입력해 주세요."; return; }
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
        resetPrivateClientState();
        authState = { kind: "user", user: j.user, pending: null };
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
  const snapEpoch = clientIdentityEpoch;
  try {
    if (["home","my","calendar"].includes(screenId)) {
      const [stats, atts, me] = await Promise.all([
        authFetch(`${BASE}/v1/stats/me`).then(r => r.ok ? r.json() : null),
        authFetch(`${BASE}/v1/attendances`).then(r => r.ok ? r.json() : null),
        authFetch(`${BASE}/v1/me`).then(r => r.ok ? r.json() : null),
      ]);
      if (snapEpoch !== clientIdentityEpoch) return;  // actor swapped mid-flight
      if (stats) state.stats = stats;
      if (atts) state.attendances = atts;
      if (me) {
        state.myProfile = me;
        state.signupUser = { nickname: me.nickname, team_name: me.team_code };
      }
    }
    if (screenId === "home") {
      const tasks = [authFetch(`${BASE}/v1/standings`).then(r => r.ok ? r.json() : null)];
      if (state.clips.items === null) tasks.push(loadClips({ reset: true }));
      const [st] = await Promise.all(tasks);
      if (snapEpoch !== clientIdentityEpoch) return;
      if (st) state.standings = st;
    }
    if (screenId === "my") {
      const [sp, wh] = await Promise.all([
        authFetch(`${BASE}/v1/stats/me/splits`).then(r => r.ok ? r.json() : null),
        authFetch(`${BASE}/v1/stats/me/winning-hitters`).then(r => r.ok ? r.json() : null),
      ]);
      if (snapEpoch !== clientIdentityEpoch) return;
      if (sp) state.splits = sp;
      if (wh) state.winningHitters = wh;
    }
    if (screenId === "discovery") {
      const r = await authFetch(`${BASE}/v1/stats/me/win-heroes?kind=${encodeURIComponent(state.heroes.kind)}`);
      if (snapEpoch !== clientIdentityEpoch) return;
      state.heroes.data = r.ok ? await r.json() : { items: [], wins: 0, label: "", note: "불러오지 못했어요." };
    }
    if (screenId === "record") {
      const r = await authFetch(`${BASE}/v1/games?date=${state.recordForm.date}`);
      if (snapEpoch !== clientIdentityEpoch) return;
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
    if (screenId === "clubhouse") {
      // 피드·검색에서 '내 기록'을 구분(신고/차단 숨김)하려면 내 프로필 id가 필요하다.
      // 클럽하우스로 바로 진입하면 home/my를 거치지 않아 myProfile이 비어 있을 수 있다.
      if (!state.myProfile) {
        const me = await authFetch(`${BASE}/v1/me`).then(r => r.ok ? r.json() : null);
        if (snapEpoch !== clientIdentityEpoch) return;
        if (me) {
          state.myProfile = me;
          state.signupUser = { nickname: me.nickname, team_name: me.team_code };
        }
      }
      // 진입 시 현재 subtab의 비어있는 패널만 로드. 이미 로드된 데이터는 보존(새로고침은 수동).
      const sub = state.social.subtab || "feed";
      if (sub === "feed" && state.social.feed.items === null) {
        await loadFeed({ reset: true });
      } else if (sub === "friend") {
        const tasks = [];
        if (state.social.connections.items === null) tasks.push(loadConnections({ reset: true }));
        if (state.social.blocks.items === null) tasks.push(loadBlocks());
        if (state.followingStats.items === null) tasks.push(loadFollowingStats());
        await Promise.all(tasks);
      }
    }
    if (screenId === "ranking") {
      const f = state.rankingFilters;
      if (f.scope === "crew") {
        if (state.crewList === null || state.crewList === undefined) {
          const r = await authFetch(`${BASE}/v1/crews`);
          if (snapEpoch !== clientIdentityEpoch) return;
          state.crewList = r.status === 404 ? "off" : (r.ok ? ((await r.json()).items || []) : "off");
        }
        const cl = state.crewList;
        if (Array.isArray(cl) && cl.length) {
          if (!f.crew_id || !cl.some(c => c.id === f.crew_id)) f.crew_id = cl[0].id;
          const r = await authFetch(`${BASE}/v1/crews/${f.crew_id}/rankings?metric=${encodeURIComponent(f.metric)}`);
          if (snapEpoch !== clientIdentityEpoch) return;
          state.rankingData = r.ok ? await r.json() : { items: [] };
        }
      } else {
        const r = await authFetch(`${BASE}/v1/social/rankings/friends?metric=${encodeURIComponent(f.metric)}`);
        if (snapEpoch !== clientIdentityEpoch) return;
        state.rankingData = r.ok ? await r.json() : { items: [] };
      }
    }
    // my: /v1/me는 위에서 함께 로드 (home/calendar/my 공통).
  } catch (_) { /* 오프라인 폴백 */ }
}

async function render() {
  closePlayer();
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
  // Set capture class BEFORE rendering so screens that branch on
  // document.body.classList.contains('capture') (e.g. clubhouse sample fallback)
  // see the correct mode on the very first paint. Previously this was toggled
  // AFTER def.fn() ran, causing ?screen=clubhouse&capture=1 to miss the sample.
  document.body.classList.toggle("capture", capture);
  // Capture snapshots preserve the original 12-screen sample clubhouse layout
  // (recovered intact from HEAD screens.js) so the design pack rendering stays
  // decoupled from live SNS DOM. Only capture mode gets the preview renderer;
  // live mode continues to render real-API SNS.
  let def = SCREENS[screen] || SCREENS.home;
  if (capture && screen === "clubhouse" && SCREENS["clubhouse-capture"]) {
    def = SCREENS["clubhouse-capture"];
  }
  root.innerHTML = `<div class="screen" data-screen="${screen}">${def.fn()}</div>`;
  document.title = `${def.title} · 가칭 이닝메이트`;
  wire(root);
  if (!capture) wireHome(root);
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

  // 세그먼트 전환 (클럽하우스). 현재 subtab을 state에 보존해 render()에서도 유지.
  const seg = root.querySelector("#seg-club");
  if (seg) {
    seg.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-seg]");
      if (!btn) return;
      const sub = btn.dataset.seg;
      state.social.subtab = sub;
      seg.querySelectorAll("button").forEach(b => b.classList.toggle("active", b === btn));
      root.querySelectorAll("[data-pane]").forEach(p => {
        p.hidden = p.dataset.pane !== sub;
      });
      // 각 서브탭 최초 진입 시 로드
      if (sub === "feed" && state.social.feed.items === null && !state.social.feed.loading) {
        loadFeed({ reset: true }).then(rerenderClubhousePanes);
      } else if (sub === "friend") {
        if (state.social.connections.items === null && !state.social.connections.loading) {
          loadConnections({ reset: true }).then(rerenderClubhousePanes);
        }
        if (state.followingStats.items === null && !state.followingStats.loading) {
          loadFollowingStats().then(rerenderClubhousePanes);
        }
        if (state.social.blocks.items === null && !state.social.blocks.loading) {
          loadBlocks().then(rerenderClubhousePanes);
        }
      }
    });
  }

  // 클럽하우스: 피드/친구/신고 등 소셜 상호작용
  wireSocial(root);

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
      if (!confirm("이 직관 기록을 삭제할까요?\n삭제하면 되돌릴 수 없어요.")) return;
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
    } else if (action === "hero-kind") {
      if (value && value !== state.heroes.kind) { state.heroes = { kind: value, data: null }; render(); }
    } else if (action === "rank-crew") {
      state.rankingFilters.crew_id = Number(value); state.rankingData = null; render();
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
      msg.textContent = f.editing_id ? "수정했어요." : "저장했어요.";
      state.attendances = null; state.stats = null;
      // 내 기록 변경 → 소셜 피드 캐시 무효화 (다음 진입 시 재조회).
      state.social.feed = { items: null, next_cursor: null, loading: false, error: null };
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
    if (msg) msg.textContent = r.ok ? "데모 데이터를 초기화했어요." : "초기화하지 못했어요.";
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
    if (mySave) mySave.textContent = r.ok ? "저장했어요." : `저장하지 못했어요 (${r.status})`;
    if (r.ok) {
      state.myProfile = { ...(state.myProfile || {}), [field]: val };
      if (field === "team_code") {
        state.signupUser = { ...(state.signupUser || {}), team_name: val };
      }
      // 프로필 공개범위 변경 → 다른 사람의 피드/목록이 달라질 수 있어 캐시 무효화.
      if (field === "privacy") {
        state.social.feed = { items: null, next_cursor: null, loading: false, error: null };
        state.social.connections = { ...state.social.connections, items: null, next_cursor: null };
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
    if (mySave) mySave.textContent = "로컬 토큰·채팅을 지웠어요.";
  });

  // 가입
  const signupBtn = root.querySelector("#btn-signup");
  if (signupBtn) signupBtn.addEventListener("click", async () => {
    const nick = root.querySelector("#ob-nickname").value.trim();
    const birth = root.querySelector("#ob-birth").value;
    const team = root.querySelector("#ob-team").value;
    const msg = root.querySelector("#ob-msg");
    if (!nick || !birth || !team) { msg.textContent = "모든 항목을 입력해 주세요."; return; }
    const r = await fetch(`${BASE}/v1/auth/signup`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nickname: nick, birthdate: birth, team_code: team }),
    });
    if (r.ok) {
      const j = await r.json();
      resetPrivateClientState();
      localStorage.setItem("inningmate.token", j.token);
      state.signupUser = { nickname: j.nickname, team_name: team };
      authState = { kind: "user", user: { id: j.user_id, nickname: j.nickname }, pending: null };
      state.myProfile = { nickname: j.nickname, team_code: team, privacy: "friends" };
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
  // im_sess is HttpOnly and cannot be read from JS — using readCookie on it
  // always returns null and would wrongly treat every failed revocation as a
  // no-op. The CSRF cookie (im_csrf) is set alongside the session on login and
  // IS JS-readable, so it is a correct hint for "we had an active server
  // session". Legacy demo bearer is also a session hint. If neither is
  // present there is nothing to revoke server-side.
  const haveSession = !!readCookie("im_csrf") ||
    (providersCfg && providersCfg.demo_mode && !!localStorage.getItem("inningmate.token"));
  let ok = true;
  let status = 0;
  try {
    const r = await fetch(`${BASE}/v1/auth/logout`, {
      method: "POST", credentials: "same-origin",
      headers: { "X-CSRF-Token": readCookie("im_csrf") || "" },
    });
    ok = r.ok;
    status = r.status;
  } catch (_) {
    ok = false;
  }
  // If the server failed AND we had an active session, we cannot assume the
  // session was revoked. Preserve the authenticated UI and surface an error so
  // the user can retry. A stale/HttpOnly cookie must never fake a local logout.
  if (!ok && haveSession) {
    const msg = document.getElementById("my-save-msg");
    if (msg) msg.textContent = `로그아웃 실패 (${status || "네트워크"}). 다시 시도해 주세요.`;
    return;
  }
  resetPrivateClientState();
  localStorage.removeItem("inningmate.token");
  authState = { kind: "anonymous", user: null, pending: null };
  render();
}
window.inningmateLogout = doLogout;

// ---------------- Social (clubhouse) ----------------------------------------

async function socialFetch(path, opts = {}) {
  const r = await authFetch(`${BASE}${path}`, opts);
  let body = null;
  try { body = await r.json(); } catch (_) {}
  if (!r.ok) {
    const detail = body && body.detail ? body.detail : `HTTP ${r.status}`;
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = r.status;
    throw err;
  }
  return body;
}

async function loadFeed({ reset = false } = {}) {
  const f = state.social.feed;
  const scope = state.social.feedScope;
  if (f.loading) return;
  const snapEpoch = clientIdentityEpoch;
  f.loading = true; f.error = null;
  try {
    const cursor = reset ? "" : (f.next_cursor || "");
    const url = `/v1/social/feed?scope=${encodeURIComponent(scope)}&limit=20${cursor?`&cursor=${encodeURIComponent(cursor)}`:""}`;
    const body = await socialFetch(url);
    if (snapEpoch !== clientIdentityEpoch) return;  // actor swapped mid-flight
    const items = Array.isArray(body && body.items) ? body.items : [];
    if (reset) f.items = items; else f.items = (f.items || []).concat(items);
    f.next_cursor = body && body.next_cursor ? body.next_cursor : null;
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    f.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch) f.loading = false;
  }
}

async function loadConnections({ reset = false } = {}) {
  const c = state.social.connections;
  if (c.loading) return;
  const snapEpoch = clientIdentityEpoch;
  c.loading = true; c.error = null;
  try {
    const cursor = reset ? "" : (c.next_cursor || "");
    const url = `/v1/social/connections?kind=${encodeURIComponent(c.kind)}&limit=20${cursor?`&cursor=${encodeURIComponent(cursor)}`:""}`;
    const body = await socialFetch(url);
    if (snapEpoch !== clientIdentityEpoch) return;
    const items = Array.isArray(body && body.items) ? body.items : [];
    if (reset) c.items = items; else c.items = (c.items || []).concat(items);
    c.next_cursor = body && body.next_cursor ? body.next_cursor : null;
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    c.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch) c.loading = false;
  }
}

async function loadBlocks() {
  const b = state.social.blocks;
  if (b.loading) return;
  const snapEpoch = clientIdentityEpoch;
  b.loading = true; b.error = null;
  try {
    const body = await socialFetch(`/v1/social/blocks`);
    if (snapEpoch !== clientIdentityEpoch) return;
    b.items = Array.isArray(body && body.items) ? body.items : [];
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    b.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch) b.loading = false;
  }
}

async function loadFollowingStats() {
  const f = state.followingStats;
  if (f.loading) return;
  const snapEpoch = clientIdentityEpoch;
  f.loading = true; f.error = null;
  try {
    const body = await socialFetch(`/v1/social/following/stats`);
    if (snapEpoch !== clientIdentityEpoch) return;
    f.items = Array.isArray(body && body.items) ? body.items : [];
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    f.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch) f.loading = false;
  }
}

function refreshFollowingStats() {
  loadFollowingStats().then(rerenderClubhousePanes);
}

// ---------- 홈 쇼츠 카드 피드 (무한 스크롤) ----------
async function loadClips({ reset = false } = {}) {
  const c = state.clips;
  if (c.loading) return;
  if (!reset && !c.next_cursor) return;
  const snapEpoch = clientIdentityEpoch;
  c.loading = true; c.error = null;
  try {
    const params = new URLSearchParams({ limit: "8" });
    if (c.mode === "all") params.set("team", "ALL");
    if (!reset && c.next_cursor) params.set("cursor", c.next_cursor);
    const r = await authFetch(`${BASE}/v1/clips?${params}`);
    const body = await r.json().catch(() => null);
    if (snapEpoch !== clientIdentityEpoch) return;
    if (!r.ok) throw new Error((body && body.detail) || `HTTP ${r.status}`);
    const items = Array.isArray(body && body.items) ? body.items : [];
    c.items = reset ? items : (c.items || []).concat(items);
    c.next_cursor = body.next_cursor || null;
    c.team = body.team || null;
    if (body.mode === "all" && c.mode === "mine" && !body.team) c.team = null;
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    c.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch) c.loading = false;
  }
}

function rerenderClips() {
  const host = document.getElementById("home-clips");
  if (!host) return;
  import("./screens.js").then(mod => { host.innerHTML = mod.renderClipsHtml(); });
}

function wireHome(root) {
  const content = root.querySelector('.screen[data-screen="home"] .content');
  if (!content) return;
  content.addEventListener("scroll", () => {
    const c = state.clips;
    if (c.loading || !c.next_cursor) return;
    if (content.scrollTop + content.clientHeight >= content.scrollHeight - 400) {
      const p = loadClips({ reset: false });
      rerenderClips();
      p.then(rerenderClips);
    }
  }, { passive: true });
  // 카드 탭 → 앱 안에서 재생 (링크는 JS가 없을 때의 대체 경로)
  const clipsHost = root.querySelector("#home-clips");
  if (clipsHost) {
    clipsHost.addEventListener("click", (e) => {
      const card = e.target.closest(".clip-card");
      if (!card || e.metaKey || e.ctrlKey || e.shiftKey) return;
      const id = card.dataset.clipId;
      const idx = (state.clips.items || []).findIndex(i => i.video_id === id);
      if (idx < 0) return;
      e.preventDefault();
      openPlayer(idx, card);
    });
  }
  root.querySelectorAll('[data-action="clips-mode"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.value;
      if (!mode || mode === state.clips.mode || state.clips.loading) return;
      state.clips = { mode, team: null, items: null, next_cursor: null, loading: false, error: null };
      loadClips({ reset: true }).then(render);
      render();
    });
  });
}

// ---------- 앱 내 쇼츠 플레이어 ----------
// YouTube 공식 임베드 플레이어(youtube-nocookie)로 재생한다. 영상 파일을
// 내려받거나 저장하지 않는다. 임베드가 막힌 영상은 'YouTube에서 열기'로 대체.
const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
let player = null;  // { index, el, touchY }

function embedUrl(id) {
  const q = new URLSearchParams({ autoplay: "1", playsinline: "1", rel: "0",
    modestbranding: "1", loop: "1", playlist: id });
  return `https://www.youtube-nocookie.com/embed/${id}?${q}`;
}

function playerItem() {
  const items = state.clips.items || [];
  return player ? items[player.index] : null;
}

function renderPlayer() {
  if (!player) return;
  const it = playerItem();
  if (!it || !VIDEO_ID_RE.test(it.video_id)) { closePlayer(); return; }
  const items = state.clips.items || [];
  const el = player.el;
  el.querySelector(".sp-frame").innerHTML =
    `<iframe src="${embedUrl(it.video_id)}" title="${escapeHTML(it.title)}"
       allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
       allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`;
  el.querySelector(".sp-title").textContent = it.title;
  el.querySelector(".sp-open").href = it.url;
  el.querySelector('[data-sp="prev"]').disabled = player.index <= 0;
  el.querySelector('[data-sp="next"]').disabled =
    player.index >= items.length - 1 && !state.clips.next_cursor;
  // 끝에 가까워지면 다음 페이지를 미리 불러온다.
  if (player.index >= items.length - 2 && state.clips.next_cursor && !state.clips.loading) {
    loadClips({ reset: false }).then(() => { rerenderClips(); renderPlayer(); });
  }
}

async function stepPlayer(delta) {
  if (!player) return;
  const items = state.clips.items || [];
  const next = player.index + delta;
  if (next < 0) return;
  if (next >= items.length) {
    if (!state.clips.next_cursor) return;
    await loadClips({ reset: false });
    rerenderClips();
    if (!player || next >= (state.clips.items || []).length) return;
  }
  player.index = next;
  renderPlayer();
}

function closePlayer() {
  if (!player) return;
  player.el.remove();
  document.removeEventListener("keydown", playerKeys);
  const back = player.returnFocus;
  player = null;
  if (back && back.focus) back.focus();
}

function playerKeys(e) {
  if (!player) return;
  if (e.key === "Escape") closePlayer();
  else if (e.key === "ArrowDown" || e.key === "PageDown") { e.preventDefault(); stepPlayer(1); }
  else if (e.key === "ArrowUp" || e.key === "PageUp") { e.preventDefault(); stepPlayer(-1); }
}

function openPlayer(index, returnFocus) {
  closePlayer();
  const el = document.createElement("div");
  el.className = "shorts-player";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");
  el.setAttribute("aria-label", "쇼츠 플레이어");
  el.innerHTML = `
    <div class="sp-top">
      <button class="sp-btn" data-sp="close" aria-label="닫기">✕</button>
      <a class="sp-open" target="_blank" rel="noopener noreferrer">YouTube에서 열기</a>
    </div>
    <div class="sp-frame"></div>
    <div class="sp-bottom">
      <div class="sp-title"></div>
      <div class="sp-nav">
        <button class="sp-btn" data-sp="prev" aria-label="이전 쇼츠">▲</button>
        <button class="sp-btn" data-sp="next" aria-label="다음 쇼츠">▼</button>
      </div>
    </div>`;
  (document.querySelector(".screen") || document.body).appendChild(el);
  player = { index, el, touchY: null, returnFocus };
  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-sp]");
    if (!b) return;
    const k = b.dataset.sp;
    if (k === "close") closePlayer();
    else if (k === "prev") stepPlayer(-1);
    else if (k === "next") stepPlayer(1);
  });
  // 위/아래 스와이프로 넘기기 (iframe 바깥 영역에서 인식)
  el.addEventListener("touchstart", (e) => { if (player) player.touchY = e.touches[0].clientY; }, { passive: true });
  el.addEventListener("touchend", (e) => {
    if (!player || player.touchY == null) return;
    const dy = e.changedTouches[0].clientY - player.touchY;
    player.touchY = null;
    if (Math.abs(dy) > 60) stepPlayer(dy < 0 ? 1 : -1);
  }, { passive: true });
  el.addEventListener("wheel", (() => {
    let lock = 0;
    return (e) => {
      const now = Date.now();
      if (now - lock < 600 || Math.abs(e.deltaY) < 30) return;
      lock = now;
      stepPlayer(e.deltaY > 0 ? 1 : -1);
    };
  })(), { passive: true });
  document.addEventListener("keydown", playerKeys);
  renderPlayer();
  el.querySelector('[data-sp="close"]').focus();
}

async function runSearch(q) {
  const s = state.social.search;
  s.q = q;
  if (!q || q.length < 2) {
    s.items = []; s.loading = false; s.error = null;
    return;
  }
  const mySeq = ++s.seq;
  const snapEpoch = clientIdentityEpoch;
  s.loading = true; s.error = null;
  try {
    const body = await socialFetch(`/v1/social/users?q=${encodeURIComponent(q)}&limit=20`);
    if (snapEpoch !== clientIdentityEpoch) return;  // actor swapped mid-flight
    if (mySeq !== s.seq) return;  // stale typing
    s.items = Array.isArray(body && body.items) ? body.items : [];
  } catch (e) {
    if (snapEpoch !== clientIdentityEpoch) return;
    if (mySeq !== s.seq) return;
    s.error = String(e.message || e).slice(0, 160);
  } finally {
    if (snapEpoch === clientIdentityEpoch && mySeq === s.seq) s.loading = false;
  }
}

function updateUserRelation(userId, patch) {
  const apply = (u) => { if (u && u.id === userId) u.relation = { ...(u.relation||{}), ...patch }; };
  (state.social.search.items || []).forEach(apply);
  (state.social.connections.items || []).forEach(apply);
  (state.social.feed.items || []).forEach(item => { if (item && item.author) apply(item.author); });
}

function purgeAuthor(userId) {
  // 차단 후: 피드/검색/연결 목록에서 해당 사용자 제거.
  if (state.social.feed.items) {
    state.social.feed.items = state.social.feed.items.filter(it => !(it.author && it.author.id === userId));
  }
  if (state.social.search.items) {
    state.social.search.items = state.social.search.items.filter(u => u.id !== userId);
  }
  if (state.social.connections.items) {
    state.social.connections.items = state.social.connections.items.filter(u => u.id !== userId);
  }
}

async function doFollow(userId) {
  const key = `follow:${userId}`;
  if (state.social.pending[key]) return;
  state.social.pending[key] = true;
  rerenderClubhousePanes();
  try {
    const u = await socialFetch(`/v1/social/follows/${userId}`, { method: "PUT" });
    if (u && u.id) updateUserRelation(u.id, u.relation || { following: true });
    refreshFollowingStats();
    // 친구 피드 캐시 무효화 (관계 변화 반영).
    state.social.feed = { items: null, next_cursor: null, loading: false, error: null };
    state.social.connections = { ...state.social.connections, items: null, next_cursor: null };
  } catch (e) {
    updateUserRelation(userId, { _error: String(e.message || e).slice(0, 80) });
  } finally {
    delete state.social.pending[key];
    rerenderClubhousePanes();
  }
}

async function doUnfollow(userId) {
  const key = `follow:${userId}`;
  if (state.social.pending[key]) return;
  state.social.pending[key] = true;
  rerenderClubhousePanes();
  try {
    await socialFetch(`/v1/social/follows/${userId}`, { method: "DELETE" });
    updateUserRelation(userId, { following: false, is_friend: false });
    refreshFollowingStats();
    state.social.feed = { items: null, next_cursor: null, loading: false, error: null };
    state.social.connections = { ...state.social.connections, items: null, next_cursor: null };
  } catch (_) { /* noop */ }
  finally {
    delete state.social.pending[key];
    rerenderClubhousePanes();
  }
}

async function doBlock(userId, label) {
  const key = `block:${userId}`;
  if (state.social.pending[key]) return;
  state.social.pending[key] = true;
  rerenderClubhousePanes();
  try {
    await socialFetch(`/v1/social/blocks/${userId}`, { method: "PUT" });
    purgeAuthor(userId);
    refreshFollowingStats();
    // 차단 → 양방향 팔로우 끊김. 연결/차단 목록 다시 로드.
    state.social.connections = { ...state.social.connections, items: null, next_cursor: null };
    state.social.blocks = { items: null, loading: false, error: null };
    await Promise.all([loadConnections({ reset: true }), loadBlocks()]);
  } catch (e) {
    // 실패 알림 — 주 화면 상단 영역에 가볍게 노출
    console.warn("block failed", e);
  } finally {
    delete state.social.pending[key];
    rerenderClubhousePanes();
  }
}

async function doUnblock(userId) {
  const key = `unblock:${userId}`;
  if (state.social.pending[key]) return;
  state.social.pending[key] = true;
  rerenderClubhousePanes();
  try {
    await socialFetch(`/v1/social/blocks/${userId}`, { method: "DELETE" });
    if (state.social.blocks.items) {
      state.social.blocks.items = state.social.blocks.items.filter(u => u.id !== userId);
    }
  } catch (_) { /* noop */ }
  finally {
    delete state.social.pending[key];
    rerenderClubhousePanes();
  }
}

async function submitReport() {
  const r = state.social.report;
  if (!r.open || r.submitting) return;
  r.submitting = true; r.msg = "전송 중…";
  rerenderClubhousePanes();
  try {
    const body = {
      target_type: r.open.target_type,
      target_id: r.open.target_id,
      reason: r.reason,
    };
    if (r.detail && r.detail.trim()) body.detail = r.detail.trim().slice(0, 1000);
    const resp = await socialFetch(`/v1/social/reports`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    r.msg = `신고 접수 완료 (수신 ID ${resp && resp.id != null ? resp.id : "?"}). 모더레이션은 아직 수동 단계입니다.`;
    r.open = null; r.detail = ""; r.reason = "spam";
  } catch (e) {
    r.msg = `신고 실패: ${String(e.message || e).slice(0, 160)}`;
  } finally {
    r.submitting = false;
    rerenderClubhousePanes();
  }
}

// 현재 clubhouse 화면의 서브 패널만 DOM에서 갱신한다. 전체 render()를 피하면
// 검색 입력 포커스/커서가 깨지지 않는다. 다른 화면에서 호출되면 조용히 패스.
function rerenderClubhousePanes() {
  // screens.js의 헬퍼를 늦게 import. 순환참조 피하려고 동적 가져오기.
  const screenEl = document.querySelector('.screen[data-screen="clubhouse"]');
  if (!screenEl) return;
  import("./screens.js").then(mod => {
    const sub = state.social.subtab || "feed";
    const seg = screenEl.querySelector("#seg-club");
    if (seg) seg.querySelectorAll("button[data-seg]").forEach(b => {
      b.classList.toggle("active", b.dataset.seg === sub);
    });
    // 피드 패널
    const feedPane = screenEl.querySelector('[data-pane="feed"]');
    if (feedPane) {
      const activeEl = document.activeElement;
      const keepFocus = activeEl && feedPane.contains(activeEl) ? activeEl.id : null;
      feedPane.innerHTML = mod.renderFeedPaneHtml ? mod.renderFeedPaneHtml() : feedPane.innerHTML;
      feedPane.hidden = sub !== "feed";
      if (keepFocus) { const re = feedPane.querySelector("#" + keepFocus); if (re) re.focus(); }
    }
    const friendPane = screenEl.querySelector('[data-pane="friend"]');
    if (friendPane) {
      // 포커스 보존: 검색 input
      const searchEl = friendPane.querySelector("#sns-search");
      const hadFocus = searchEl && document.activeElement === searchEl;
      const selStart = hadFocus ? searchEl.selectionStart : null;
      const selEnd = hadFocus ? searchEl.selectionEnd : null;
      const scrollY = friendPane.scrollTop;
      // 결과 섹션만 교체해 input DOM을 재사용 → 포커스/커서 보존.
      const listEl = friendPane.querySelector("#sns-search-list");
      const connEl = friendPane.querySelector("#sns-conn-list");
      const blocksEl = friendPane.querySelector("#sns-blocks-list");
      if (listEl) listEl.innerHTML = mod.renderSearchListHtml();
      if (connEl) connEl.innerHTML = mod.renderConnListHtml();
      if (blocksEl) blocksEl.innerHTML = mod.renderBlocksListHtml();
      const fsEl = friendPane.querySelector("#sns-following-stats");
      if (fsEl) fsEl.innerHTML = mod.renderFollowingStatsHtml();
      // 서브 세그 하이라이트
      const connSeg = friendPane.querySelector("#seg-conn");
      if (connSeg) connSeg.querySelectorAll("button[data-action='social-conn-kind']").forEach(b => {
        b.classList.toggle("active", b.dataset.value === state.social.connections.kind);
      });
      friendPane.hidden = sub !== "friend";
      if (hadFocus && searchEl) {
        searchEl.focus();
        try { searchEl.setSelectionRange(selStart, selEnd); } catch (_) {}
      }
      friendPane.scrollTop = scrollY;
    }
    const crewPane = screenEl.querySelector('[data-pane="crew"]');
    if (crewPane) crewPane.hidden = sub !== "crew";
    const rankPane = screenEl.querySelector('[data-pane="rank"]');
    if (rankPane) rankPane.hidden = sub !== "rank";
    // 신고 모달
    const existingModal = document.querySelector(".sns-modal-backdrop");
    const want = state.social.report.open;
    if (existingModal && !want) existingModal.remove();
    if (!existingModal && want) {
      const host = document.createElement("div");
      host.innerHTML = mod.renderReportModalHtml();
      const node = host.firstElementChild;
      if (node) document.body.appendChild(node);
    } else if (existingModal && want) {
      const msgEl = existingModal.querySelector("#sns-report-msg");
      if (msgEl) msgEl.textContent = state.social.report.msg || "";
      const btn = existingModal.querySelector("[data-action='social-report-submit']");
      if (btn) btn.disabled = !!state.social.report.submitting;
    }
  });
}

let searchDebounceTimer = null;

function wireSocial(root) {
  const screenEl = root.querySelector('.screen[data-screen="clubhouse"]') || root;
  const isClub = !!document.querySelector('.screen[data-screen="clubhouse"]');
  if (!isClub && !root.querySelector("#seg-club")) return;

  // 검색 input (디바운스, 스테일 응답 보호는 runSearch에서 seq로 처리)
  const bindSearch = () => {
    const el = document.getElementById("sns-search");
    if (!el || el.dataset.snsBound === "1") return;
    el.dataset.snsBound = "1";
    el.addEventListener("input", () => {
      const q = el.value;
      state.social.search.q = q;
      if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
      searchDebounceTimer = setTimeout(async () => {
        await runSearch(q);
        rerenderClubhousePanes();
      }, 280);
    });
  };
  bindSearch();

  // 소셜 전용 전역 리스너는 1회만 바인드.
  if (!window.__snsBound) {
    window.__snsBound = true;
    document.addEventListener("click", socialClickHandler);
    document.addEventListener("input", socialInputHandler);
    document.addEventListener("change", socialChangeHandler);
  }
}

// 중복 등록 방지: 함수 참조 고정
function socialClickHandler(e) {
  const t = e.target.closest("[data-action]");
  if (!t) return;
  const action = t.dataset.action;
  const value = t.dataset.value;
  switch (action) {
    case "social-feed-scope": {
      if (!value || value === state.social.feedScope) return;
      state.social.feedScope = value;
      state.social.feed = { items: null, next_cursor: null, loading: false, error: null };
      loadFeed({ reset: true }).then(rerenderClubhousePanes);
      rerenderClubhousePanes();
      break;
    }
    case "social-feed-reload": {
      loadFeed({ reset: true }).then(rerenderClubhousePanes);
      rerenderClubhousePanes();
      break;
    }
    case "social-feed-more": {
      loadFeed({ reset: false }).then(rerenderClubhousePanes);
      rerenderClubhousePanes();
      break;
    }
    case "social-conn-kind": {
      if (!value || value === state.social.connections.kind) return;
      state.social.connections.kind = value;
      state.social.connections.items = null;
      state.social.connections.next_cursor = null;
      loadConnections({ reset: true }).then(rerenderClubhousePanes);
      rerenderClubhousePanes();
      break;
    }
    case "social-conn-more": {
      loadConnections({ reset: false }).then(rerenderClubhousePanes);
      break;
    }
    case "social-follow": {
      const id = Number(value); if (id) doFollow(id);
      break;
    }
    case "social-unfollow": {
      const id = Number(value); if (id) doUnfollow(id);
      break;
    }
    case "social-block": {
      const id = Number(value); if (id) doBlock(id, t.dataset.label || "");
      break;
    }
    case "social-unblock": {
      const id = Number(value); if (id) doUnblock(id);
      break;
    }
    case "social-report-open": {
      const id = isNaN(Number(value)) ? value : Number(value);
      state.social.report = {
        open: { target_type: t.dataset.targetType, target_id: id, label: t.dataset.label || "" },
        reason: "spam", detail: "", msg: "", submitting: false,
      };
      rerenderClubhousePanes();
      break;
    }
    case "social-report-cancel": {
      state.social.report.open = null;
      state.social.report.msg = "";
      rerenderClubhousePanes();
      break;
    }
    case "social-report-submit": {
      submitReport();
      break;
    }
  }
}

function socialInputHandler(e) {
  if (e.target && e.target.id === "sns-report-detail") {
    state.social.report.detail = e.target.value || "";
  }
}

function socialChangeHandler(e) {
  if (e.target && e.target.name === "sns-report-reason") {
    state.social.report.reason = e.target.value || "spam";
  }
}

window.addEventListener("popstate", render);
document.addEventListener("DOMContentLoaded", render);
