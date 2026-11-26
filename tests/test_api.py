"""API 테스트: 인증, CRUD, 소유권(2 유저), 영속성(재시작), 통계 일치, 샘플 랭킹."""
from __future__ import annotations

import importlib

from fastapi.testclient import TestClient

from app import main as main_mod
from app.auth import issue_token
from app.seed import seed_all, demo_user_id


def _demo_client():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    r = c.post("/v1/auth/demo")
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    c.headers.update({"Authorization": f"Bearer {token}"})
    return c


def test_stats_match_seed():
    c = _demo_client()
    j = c.get("/v1/stats/me").json()
    assert j["total"] == 12
    assert (j["wins"], j["losses"], j["draws"]) == (8, 3, 1)
    assert j["winrate_pct"] == "72.7%" and j["winrate_n"] == 11
    assert j["level"] == 3
    assert j["stadium_count"] == 4
    assert set(j["stadium_ids"]) == {"GWJ", "ICM", "DGS", "GGC"}


def test_requires_bearer_token():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    assert c.get("/v1/stats/me").status_code == 401
    # X-User-ID 류 거부
    assert c.get("/v1/stats/me", headers={"X-User-ID": "1"}).status_code == 401
    # /v1/rankings도 토큰 필요
    assert c.get("/v1/rankings").status_code == 401


def test_duplicate_attendance_returns_409():
    c = _demo_client()
    r = c.post("/v1/attendances", json={
        "game_id": "KBO20260912KIALG0", "cheer_team": "KIA",
        "privacy": "friends",
    })
    assert r.status_code == 409


def test_invalid_cheer_team_422():
    c = _demo_client()
    r = c.post("/v1/attendances", json={
        "game_id": "KBO20260912KIALG0", "cheer_team": "롯데",
        "privacy": "friends",
    })
    assert r.status_code == 422


def test_cannot_forge_verification_on_create():
    """사용자가 verification=photo를 임의로 지정하면 Pydantic forbid로 422."""
    c = _demo_client()
    r = c.post("/v1/attendances", json={
        "game_id": "KBO20260920KIAKT0", "cheer_team": "KIA",
        "privacy": "friends", "verification": "onsite",
    })
    assert r.status_code == 422


def test_cannot_forge_verification_on_patch():
    c = _demo_client()
    rows = c.get("/v1/attendances").json()
    aid = rows[0]["id"]
    r = c.patch(f"/v1/attendances/{aid}", json={"verification": "onsite"})
    assert r.status_code == 422


def test_create_record_with_custom_memo_and_stats_update():
    c = _demo_client()
    before = c.get("/v1/stats/me").json()
    r = c.post("/v1/attendances", json={
        "game_id": "KBO20260711KIALG1", "cheer_team": "KIA",
        "seat": "1루 외야", "memo": "더블헤더 1차전 메모", "privacy": "private",
    })
    assert r.status_code == 201
    after = c.get("/v1/stats/me").json()
    assert after["total"] == before["total"] + 1
    assert after["wins"] == before["wins"] + 1  # KIA 3:2 LG 홈 승


def test_patch_memo_too_long():
    c = _demo_client()
    aid = c.get("/v1/attendances").json()[0]["id"]
    r = c.patch(f"/v1/attendances/{aid}", json={"memo": "x" * 501})
    assert r.status_code == 422


def test_calendar_invalid_month_422():
    c = _demo_client()
    for m in ["2026-99", "2026-00", "202609", "2026-9", "99-13"]:
        r = c.get("/v1/calendar", params={"month": m})
        assert r.status_code == 422, f"{m} should be 422"


def test_calendar_filters_correctly():
    c = _demo_client()
    rows = c.get("/v1/calendar", params={"month": "2026-09"}).json()
    assert len(rows) == 4
    assert all(row["game_date"].startswith("2026-09") for row in rows)


def test_two_user_cross_ownership_denied():
    """A가 소유한 attendance를 B가 PATCH/DELETE → 403."""
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    # 데모 유저 A
    tok_a = c.post("/v1/auth/demo").json()["token"]
    # 가입으로 유저 B 생성
    r = c.post("/v1/auth/signup", json={
        "nickname": "다른사람", "birthdate": "1995-05-05", "team_code": "LG",
    })
    assert r.status_code == 200
    tok_b = r.json()["token"]
    rows = c.get("/v1/attendances", headers={"Authorization": f"Bearer {tok_a}"}).json()
    aid = rows[0]["id"]
    # B가 수정 → 403
    r = c.patch(f"/v1/attendances/{aid}", json={"memo": "해킹"},
                headers={"Authorization": f"Bearer {tok_b}"})
    assert r.status_code == 403
    # B가 삭제 → 403
    r = c.delete(f"/v1/attendances/{aid}",
                 headers={"Authorization": f"Bearer {tok_b}"})
    assert r.status_code == 403
    # A가 수정 → 200
    r = c.patch(f"/v1/attendances/{aid}", json={"memo": "본인 수정"},
                headers={"Authorization": f"Bearer {tok_a}"})
    assert r.status_code == 200


def test_deletion_survives_restart():
    """삭제한 attendance는 앱 재시작(startup 재진입)으로 복원되지 않는다."""
    c = _demo_client()
    rows = c.get("/v1/attendances").json()
    before_total = len(rows)
    aid = rows[0]["id"]
    assert c.delete(f"/v1/attendances/{aid}").status_code == 204
    # 재시작 시뮬레이션: startup 훅을 다시 호출
    seed_all(reset=False)  # 시작 훅과 동일 호출. sentinel로 재삽입 안 됨.
    c2 = TestClient(main_mod.app)
    tok = c2.post("/v1/auth/demo").json()["token"]
    c2.headers.update({"Authorization": f"Bearer {tok}"})
    rows2 = c2.get("/v1/attendances").json()
    assert len(rows2) == before_total - 1
    assert all(r["id"] != aid for r in rows2)


def test_reset_restores_seed():
    """명시적 reset만 삭제한 기록을 복원한다."""
    c = _demo_client()
    aid = c.get("/v1/attendances").json()[0]["id"]
    c.delete(f"/v1/attendances/{aid}")
    assert c.post("/v1/demo/reset").status_code == 200
    rows = c.get("/v1/attendances").json()
    assert len(rows) == 12


def test_ranking_requires_auth():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    assert c.get("/v1/rankings").status_code == 401


def test_ranking_winrate_qualifies_only_n10():
    c = _demo_client()
    j = c.get("/v1/rankings", params={"metric": "winrate"}).json()
    assert j["sample"] is True
    for e in j["entries"]:
        assert e["n"] >= 10
    assert "창원모임장" not in [e["nickname"] for e in j["entries"]]


def test_ranking_scope_filters_actually_change_results():
    c = _demo_client()
    all_e = c.get("/v1/rankings", params={"metric": "count", "scope": "all"}).json()["entries"]
    friends_e = c.get("/v1/rankings", params={"metric": "count", "scope": "friends"}).json()["entries"]
    team_e = c.get("/v1/rankings", params={"metric": "count", "scope": "team"}).json()["entries"]
    assert len(all_e) > len(friends_e)
    # team: KIA (본인만)
    assert all(e["team"] == "KIA" or e.get("me") for e in team_e)


def test_ranking_stadiums_metric():
    c = _demo_client()
    j = c.get("/v1/rankings", params={"metric": "stadiums"}).json()
    assert j["entries"]
    assert all("value" in e for e in j["entries"])


def test_ranking_verified_only_recomputes():
    c = _demo_client()
    base = c.get("/v1/rankings", params={"metric": "winrate", "verified_only": False}).json()["entries"]
    v = c.get("/v1/rankings", params={"metric": "winrate", "verified_only": True}).json()["entries"]
    # 미인증 유저는 사라져야 한다 (SSG마니아, 수원위즈 등)
    v_nicks = [e["nickname"] for e in v]
    assert "수원위즈" not in v_nicks
    assert "SSG마니아" not in v_nicks


def test_signup_min_age_boundary():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    r = c.post("/v1/auth/signup", json={
        "nickname": "junior1", "birthdate": "2013-01-01", "team_code": "KIA"})
    assert r.status_code == 422
    r = c.post("/v1/auth/signup", json={
        "nickname": "성인1", "birthdate": "2000-05-05", "team_code": "KIA"})
    assert r.status_code == 200


def test_signup_blocked_when_demo_mode_off(monkeypatch):
    seed_all(reset=False)
    monkeypatch.setenv("DEMO_MODE", "false")
    c = TestClient(main_mod.app)
    r = c.post("/v1/auth/signup", json={
        "nickname": "후발주자", "birthdate": "1990-01-01", "team_code": "KIA"})
    assert r.status_code == 403
    r = c.post("/v1/auth/demo")
    assert r.status_code == 403


def test_signup_invalid_team_422():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    r = c.post("/v1/auth/signup", json={
        "nickname": "nope", "birthdate": "1990-01-01", "team_code": "ZZZ"})
    assert r.status_code == 422


def test_games_invalid_date_422():
    seed_all(reset=False)
    c = TestClient(main_mod.app)
    r = c.get("/v1/games", params={"date": "2026/09/12"})
    assert r.status_code == 422


def test_me_profile_and_patch():
    c = _demo_client()
    r = c.get("/v1/me")
    assert r.status_code == 200
    assert r.json()["nickname"] == "문득야구"
    r = c.patch("/v1/me", json={"privacy": "private"})
    assert r.status_code == 200
    assert c.get("/v1/me").json()["privacy"] == "private"
    r = c.patch("/v1/me", json={"team_code": "ZZZ"})
    assert r.status_code == 422
