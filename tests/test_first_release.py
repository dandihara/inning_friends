"""1차 배포 기능: 쇼츠 카드 피드, 팀 순위, 마이 세부 통계, 결승타 랭킹, 팔로우 승률."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import insert, update

from app import clips as clips_mod
from app.db import engine, game_player_stats, game_winning_hits, games, users
from app.insights_routes import compute_standings

from .test_social import (
    _bearer, _follow, _mk_attendance, _mk_client, _mutual, _seed_minimal_world,
    _set_user_privacy, _signup,
)

G1 = "KBO20260601KIALG0"  # KIA 5:3 LG
G2 = "KBO20260602KIALG0"  # KIA 2:7 LG


def _feed(entries):
    body = "".join(
        f"<entry><yt:videoId>{v}</yt:videoId><title>{t}</title>"
        f"<published>{p}</published></entry>" for v, t, p in entries)
    return (
        '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:yt="http://www.youtube.com/xml/schemas/2015">'
        f"<title>Short videos</title>{body}</feed>").encode()


# ---- clips ------------------------------------------------------------------

def test_parse_feed_validates_entries():
    xml = _feed([
        ("abcdefghijk", "좋은 클립", "2026-12-01T10:00:00+00:00"),
        ("bad id!", "x", "2026-12-01T10:00:00+00:00"),
        ("abcdefghij2", "", "2026-12-01T10:00:00+00:00"),
        ("abcdefghij3", "날짜없음", "nope"),
    ])
    got = clips_mod.parse_feed(xml)
    assert [c["video_id"] for c in got] == ["abcdefghijk"]
    assert got[0]["thumbnail_url"] == "https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg"
    assert clips_mod.parse_feed(b"<!DOCTYPE x [<!ENTITY a 'b'>]><feed/>") == []
    assert clips_mod.parse_feed(b"not xml") == []


def test_shorts_playlist_id():
    assert clips_mod.shorts_playlist_id("UCKp8knO8a6tSI1oaLjfd9XA") == "UUSHKp8knO8a6tSI1oaLjfd9XA"
    assert set(clips_mod.TEAM_CHANNELS) == {"KIA", "LG", "두산", "SSG", "NC", "롯데",
                                           "삼성", "KT", "한화", "키움"}


def test_refresh_ttl_and_failure_keeps_cache():
    _seed_minimal_world()
    calls = []

    def getter(url):
        calls.append(url)
        return _feed([("kiaclip0001", "KIA", "2026-12-01T10:00:00+00:00")])

    now = datetime(2026, 12, 6, 12, 0)
    assert clips_mod.refresh_team("KIA", force=True, getter=getter, now=now) == "refreshed"
    assert "UUSHKp8knO8a6tSI1oaLjfd9XA" in calls[0]
    assert clips_mod.refresh_team("KIA", getter=getter, now=now + timedelta(minutes=5)) == "fresh"

    def boom(url):
        raise OSError("offline")
    assert clips_mod.refresh_team("KIA", force=True, getter=boom, now=now) == "failed"
    assert len(clips_mod.list_clips("KIA", 10)) == 1


def _store_world():
    base = datetime(2026, 12, 1, 9, 0)
    clips_mod.store_clips("KIA", [
        {"video_id": f"kiaclip000{i}", "title": f"KIA {i}",
         "published_at": base + timedelta(hours=i),
         "thumbnail_url": f"https://i.ytimg.com/vi/kiaclip000{i}/hqdefault.jpg"}
        for i in range(3)])
    clips_mod.store_clips("LG", [
        {"video_id": "lgclip00001", "title": "LG 최신", "published_at": base + timedelta(hours=10),
         "thumbnail_url": "https://i.ytimg.com/vi/lgclip00001/hqdefault.jpg"}])


def test_clips_my_team_then_cold_case_all_newest_first():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alice", team="KIA")
    _store_world()
    j = c.get("/v1/clips", headers=_bearer(tok)).json()
    assert j["mode"] == "team" and j["team"] == "KIA"
    assert [i["video_id"] for i in j["items"]] == ["kiaclip0002", "kiaclip0001", "kiaclip0000"]
    assert j["items"][0]["url"] == "https://www.youtube.com/shorts/kiaclip0002"

    # cold case: no supported cheer team → every club, newest upload first
    with engine().begin() as conn:
        conn.execute(update(users).where(users.c.id == uid).values(team_code="NONE"))
    j = c.get("/v1/clips", headers=_bearer(tok)).json()
    assert j["mode"] == "all"
    ids = [i["video_id"] for i in j["items"]]
    assert ids[0] == "lgclip00001" and len(ids) == 4
    pubs = [i["published_at"] for i in j["items"]]
    assert pubs == sorted(pubs, reverse=True)
    assert c.get("/v1/clips", params={"team": "ALL"}, headers=_bearer(tok)).json()["mode"] == "all"


def test_clips_pagination_and_bad_cursor():
    _seed_minimal_world()
    c = _mk_client()
    _, tok = _signup(c, "alice")
    _store_world()
    seen, cur = [], None
    while True:
        p = {"team": "ALL", "limit": 1}
        if cur:
            p["cursor"] = cur
        j = c.get("/v1/clips", params=p, headers=_bearer(tok)).json()
        seen += [i["video_id"] for i in j["items"]]
        cur = j["next_cursor"]
        if not cur:
            break
    assert len(seen) == 4 and len(set(seen)) == 4
    assert c.get("/v1/clips", params={"cursor": "zzz"}, headers=_bearer(tok)).status_code == 422
    assert _mk_client().get("/v1/clips").status_code == 401


# ---- standings ----------------------------------------------------------------

def test_compute_standings_pct_excludes_draws_and_gb():
    t = compute_standings([("A", "B", 3, 1), ("A", "C", 2, 2), ("B", "C", 5, 0), ("C", "A", 1, 0)])
    by = {r["team_code"]: r for r in t}
    assert by["A"]["wins"] == 1 and by["A"]["losses"] == 1 and by["A"]["draws"] == 1
    assert by["A"]["pct"] == 0.5
    assert t[0]["games_behind"] == 0
    assert all(r["rank"] >= 1 for r in t)


def test_standings_prefers_official_over_sample():
    _seed_minimal_world()
    c = _mk_client()
    _, tok = _signup(c, "alice")
    j = c.get("/v1/standings", headers=_bearer(tok)).json()
    assert j["source"] == "sample" and j["sample"] is True
    assert {r["team_code"] for r in j["items"]} == {"KIA", "LG"}
    with engine().begin() as conn:
        conn.execute(insert(games).values(
            id="OFF1", season=2026, game_date="2026-07-01", original_date="2026-07-01",
            doubleheader_no=0, home_team="SSG", away_team="NC", stadium_id="GWJ",
            home_score=1, away_score=4, status="final", game_type="regular",
            source_type="kbo_official", is_sample=0, original_date_inferred=0,
            doubleheader_inferred=0))
    j = c.get("/v1/standings", headers=_bearer(tok)).json()
    assert j["source"] == "kbo_official" and j["as_of"] == "2026-07-01"
    assert [r["team_code"] for r in j["items"]] == ["NC", "SSG"]


# ---- my splits / winning hitters ------------------------------------------------

def test_my_splits_by_opponent_and_stadium():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alice")
    _mk_attendance(uid, G1, "private")
    _mk_attendance(uid, G2, "private")
    j = c.get("/v1/stats/me/splits", headers=_bearer(tok)).json()
    assert j["by_opponent"] == [{"key": "LG", "label": "LG 트윈스", "visits": 2, "wins": 1,
                                 "losses": 1, "draws": 0, "winrate_pct": "50.0%", "winrate_n": 2}]
    assert j["by_stadium"][0]["key"] == "GWJ" and j["by_stadium"][0]["visits"] == 2


def test_winning_hitters_only_my_wins_and_my_team():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alice")
    _mk_attendance(uid, G1, "private")  # KIA won
    _mk_attendance(uid, G2, "private")  # KIA lost
    with engine().begin() as conn:
        conn.execute(insert(game_winning_hits).values(
            game_id=G1, team_code="KIA", player_name="샘플타자A", source_type="sample"))
        conn.execute(insert(game_winning_hits).values(
            game_id=G2, team_code="LG", player_name="샘플타자B", source_type="sample"))
    j = c.get("/v1/stats/me/winning-hitters", headers=_bearer(tok)).json()
    assert j["wins"] == 1 and j["covered_wins"] == 1
    assert [(i["player_name"], i["count"]) for i in j["items"]] == [("샘플타자A", 1)]
    assert j["items"][0]["games"] == ["2026-06-01"]


def test_winning_hitters_reports_missing_coverage():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alice")
    _mk_attendance(uid, G1, "private")
    j = c.get("/v1/stats/me/winning-hitters", headers=_bearer(tok)).json()
    assert j["wins"] == 1 and j["covered_wins"] == 0 and j["items"] == []


# ---- following winrate ------------------------------------------------------------

def test_following_stats_uses_only_visible_records():
    _seed_minimal_world()
    c = _mk_client()
    a, ta = _signup(c, "alice")
    b, tb = _signup(c, "bobby")
    d, td = _signup(c, "carol")
    for u in (a, b, d):
        _set_user_privacy(u, "public")
    _mutual(c, ta, a, c, tb, b)
    _follow(c, ta, d)  # one-way
    _mk_attendance(b, G1, "friends")   # visible (mutual)
    _mk_attendance(b, G2, "private")   # hidden
    _mk_attendance(d, G1, "public")    # visible
    _mk_attendance(d, G2, "friends")   # hidden (not mutual)
    j = c.get("/v1/social/following/stats", headers=_bearer(ta)).json()
    by = {i["id"]: i for i in j["items"]}
    assert set(by) == {b, d}
    assert (by[b]["wins"], by[b]["losses"], by[b]["visible_games"]) == (1, 0, 1)
    assert (by[d]["wins"], by[d]["losses"], by[d]["visible_games"]) == (1, 0, 1)
    assert by[b]["relation"]["is_friend"] is True
    assert "birthdate" not in by[b]
    # blocking removes the follow and the row
    assert c.put(f"/v1/social/blocks/{d}", headers=_bearer(ta)).status_code == 200
    ids = [i["id"] for i in c.get("/v1/social/following/stats", headers=_bearer(ta)).json()["items"]]
    assert ids == [b]


# ---- friend ranking ----------------------------------------------------------------

def test_friend_ranking_is_me_plus_following_visible_only():
    _seed_minimal_world()
    c = _mk_client()
    a, ta = _signup(c, "alice")
    b, tb = _signup(c, "bobby")
    d, td = _signup(c, "carol")
    e, te = _signup(c, "stranger")
    for u in (a, b, d, e):
        _set_user_privacy(u, "public")
    _mutual(c, ta, a, c, tb, b)
    _follow(c, ta, d)
    _mk_attendance(a, G2, "private")   # alice lost (own private counts)
    _mk_attendance(b, G1, "friends")   # bobby won, visible
    _mk_attendance(d, G1, "friends")   # carol won but hidden (not mutual)
    _mk_attendance(e, G1, "public")    # stranger never ranked
    j = c.get("/v1/social/rankings/friends", headers=_bearer(ta)).json()
    ids = [i["id"] for i in j["items"]]
    assert set(ids) == {a, b, d} and e not in ids
    assert ids[0] == b and j["items"][0]["rank"] == 1 and j["items"][0]["value"] == "100.0%"
    me = next(i for i in j["items"] if i["me"])
    assert (me["wins"], me["losses"]) == (0, 1)
    carol = next(i for i in j["items"] if i["id"] == d)
    assert carol["visible_games"] == 0 and carol["winrate"] is None
    cnt = c.get("/v1/social/rankings/friends", params={"metric": "count"}, headers=_bearer(ta)).json()
    assert cnt["items"][0]["value"].endswith("경기")
    assert c.get("/v1/social/rankings/friends", params={"metric": "x"},
                 headers=_bearer(ta)).status_code == 422


# ---- 내 승리의 주역 ---------------------------------------------------------------------

def test_win_heroes_counts_only_my_wins_and_my_team():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alice")
    _mk_attendance(uid, G1, "private")  # KIA won
    _mk_attendance(uid, G2, "private")  # KIA lost → never counted
    with engine().begin() as conn:
        for gid, team, name, h, hr, wp, sv in [
            (G1, "KIA", "샘플투수A", 0, 0, 1, 0),
            (G1, "KIA", "샘플마무리A", 0, 0, 0, 1),
            (G1, "KIA", "샘플타자A", 3, 2, 0, 0),
            (G1, "LG", "상대타자", 4, 1, 0, 0),      # opponent: excluded
            (G2, "LG", "샘플투수B", 0, 0, 1, 0),     # my loss: excluded
        ]:
            conn.execute(insert(game_player_stats).values(
                game_id=gid, team_code=team, player_name=name, hits=h, home_runs=hr,
                win_pitcher=wp, save=sv, source_type="sample"))
    h = _bearer(tok)
    win = c.get("/v1/stats/me/win-heroes", params={"kind": "win"}, headers=h).json()
    assert [(i["player_name"], i["value"]) for i in win["items"]] == [("샘플투수A", "1회")]
    assert win["wins"] == 1 and win["covered_wins"] == 1
    sv = c.get("/v1/stats/me/win-heroes", params={"kind": "save"}, headers=h).json()
    assert [i["player_name"] for i in sv["items"]] == ["샘플마무리A"]
    hr = c.get("/v1/stats/me/win-heroes", params={"kind": "hr"}, headers=h).json()
    assert [(i["player_name"], i["value"]) for i in hr["items"]] == [("샘플타자A", "2개")]
    hit = c.get("/v1/stats/me/win-heroes", params={"kind": "hit"}, headers=h).json()
    assert hit["items"][0]["value"] == "3개" and hit["items"][0]["games"] == ["2026-06-01"]
    assert c.get("/v1/stats/me/win-heroes", params={"kind": "wpa"}, headers=h).status_code == 422
