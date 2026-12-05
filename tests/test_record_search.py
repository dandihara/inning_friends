"""GET /v1/social/records/search — my records + others' visible records.

Reuses the isolated-DB helpers from test_social. Verifies that every filter
only narrows the single visibility policy and never widens it.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import insert

from app.db import engine, games
from app.social import encode_feed_cursor

from .test_social import (
    _bearer, _follow, _mk_attendance, _mk_client, _mutual, _seed_minimal_world,
    _set_user_privacy, _signup,
)

URL = "/v1/social/records/search"
G1 = "KBO20260601KIALG0"  # 2026-06-01 KIA 5:3 LG  (KIA win)
G2 = "KBO20260602KIALG0"  # 2026-06-02 KIA 2:7 LG  (KIA lose)


def _ids(resp):
    assert resp.status_code == 200, resp.text
    return sorted(i["id"] for i in resp.json()["items"])


def _world():
    _seed_minimal_world()
    c = _mk_client()
    a, ta = _signup(c, "alice")
    b, tb = _signup(c, "bobby")
    d, td = _signup(c, "carol")
    for u in (a, b, d):
        _set_user_privacy(u, "public")
    _mutual(c, ta, a, c, tb, b)  # alice <-> bobby friends
    _follow(c, ta, d)             # alice -> carol one-way (connected, not friend)
    now = datetime.utcnow()
    recs = {
        "a1": _mk_attendance(a, G1, "private", created_at=now),
        "a2": _mk_attendance(a, G2, "public", created_at=now + timedelta(seconds=1)),
        "b1": _mk_attendance(b, G1, "friends", created_at=now + timedelta(seconds=2)),
        "c1": _mk_attendance(d, G1, "public", created_at=now + timedelta(seconds=3)),
        "c2": _mk_attendance(d, G2, "friends", created_at=now + timedelta(seconds=4)),
    }
    return c, (a, ta), (b, tb), (d, td), recs


def test_requires_auth():
    _seed_minimal_world()
    assert _mk_client().get(URL).status_code == 401


def test_scopes_apply_visibility():
    c, (a, ta), _, _, r = _world()
    h = _bearer(ta)
    # default = following: own (incl. private) + friend's friends-record +
    # followed (non-mutual) person's public record only
    assert _ids(c.get(URL, headers=h)) == sorted([r["a1"], r["a2"], r["b1"], r["c1"]])
    assert _ids(c.get(URL, params={"scope": "me"}, headers=h)) == sorted([r["a1"], r["a2"]])
    assert _ids(c.get(URL, params={"scope": "friends"}, headers=h)) == sorted(
        [r["a1"], r["a2"], r["b1"]])
    # no global/public scope: strangers' public records are never listed
    assert c.get(URL, params={"scope": "all"}, headers=h).status_code == 422
    assert c.delete(f"/v1/social/follows/{3}", headers=h).status_code == 204
    assert r["c1"] not in _ids(c.get(URL, headers=h))


def test_game_filter_shows_who_watched_same_game():
    c, (a, ta), _, _, r = _world()
    got = _ids(c.get(URL, params={"game_id": G1}, headers=_bearer(ta)))
    assert got == sorted([r["a1"], r["b1"], r["c1"]])


def test_date_team_stadium_filters():
    c, (a, ta), _, _, r = _world()
    h = _bearer(ta)
    assert _ids(c.get(URL, params={"date_from": "2026-06-02"}, headers=h)) == [r["a2"]]
    assert _ids(c.get(URL, params={"date_to": "2026-06-01"}, headers=h)) == sorted(
        [r["a1"], r["b1"], r["c1"]])
    assert len(_ids(c.get(URL, params={"team": "LG"}, headers=h))) == 4
    assert _ids(c.get(URL, params={"team": "SSG"}, headers=h)) == []
    assert _ids(c.get(URL, params={"stadium_id": "NOPE"}, headers=h)) == []
    assert len(_ids(c.get(URL, params={"cheer_team": "KIA"}, headers=h))) == 4


def test_result_filter_matches_game_result_for():
    c, (a, ta), _, _, r = _world()
    h = _bearer(ta)
    win = c.get(URL, params={"result": "W"}, headers=h)
    assert _ids(win) == sorted([r["a1"], r["b1"], r["c1"]])
    assert all(i["result"] == "W" for i in win.json()["items"])
    assert _ids(c.get(URL, params={"result": "l"}, headers=h)) == [r["a2"]]
    assert _ids(c.get(URL, params={"result": "D"}, headers=h)) == []
    with engine().begin() as conn:
        conn.execute(insert(games).values(
            id="DRAW1", season=2026, game_date="2026-06-03",
            original_date="2026-06-03", doubleheader_no=0, home_team="KIA",
            away_team="LG", stadium_id="GWJ", home_score=4, away_score=4,
            status="final", game_type="regular", source_type="sample",
            is_sample=1, original_date_inferred=0, doubleheader_inferred=0))
    draw = _mk_attendance(a, "DRAW1", "public")
    assert _ids(c.get(URL, params={"result": "D"}, headers=h)) == [draw]


def test_memo_keyword_is_escaped_and_scoped():
    c, (a, ta), (b, tb), _, r = _world()
    h = _bearer(ta)
    # memos look like memo-<uid>-<game>
    assert _ids(c.get(URL, params={"q": f"memo-{b}-"}, headers=h)) == [r["b1"]]
    assert _ids(c.get(URL, params={"q": "%_"}, headers=h)) == []
    assert c.get(URL, params={"q": "m"}, headers=h).status_code == 422
    assert c.get(URL, params={"q": "x" * 40}, headers=h).status_code == 422


def test_author_filter_and_hidden_author_404():
    c, (a, ta), (b, tb), (d, td), r = _world()
    h = _bearer(ta)
    assert _ids(c.get(URL, params={"author_id": b}, headers=h)) == [r["b1"]]
    # stranger: only their public record, friends-record hidden
    assert _ids(c.get(URL, params={"author_id": d}, headers=h)) == [r["c1"]]
    _set_user_privacy(d, "private")
    assert c.get(URL, params={"author_id": d}, headers=h).status_code == 404
    assert c.get(URL, params={"author_id": 9999}, headers=h).status_code == 404
    assert c.put(f"/v1/social/blocks/{b}", headers=h).status_code == 200
    assert c.get(URL, params={"author_id": b}, headers=h).status_code == 404
    assert r["b1"] not in _ids(c.get(URL, headers=h))


def test_other_viewer_never_sees_private_records_via_any_filter():
    c, (a, ta), _, (d, td), r = _world()
    h = _bearer(td)
    for params in ({}, {"game_id": G1}, {"author_id": a}, {"result": "W"},
                   {"q": f"memo-{a}-"}, {"scope": "following"}):
        got = _ids(c.get(URL, params=params, headers=h))
        assert r["a1"] not in got and r["b1"] not in got, params


def test_seat_masked_for_others():
    c, (a, ta), (b, tb), _, r = _world()
    items = c.get(URL, params={"game_id": G1}, headers=_bearer(ta)).json()["items"]
    by_id = {i["id"]: i for i in items}
    assert by_id[r["a1"]]["seat"] is not None
    assert by_id[r["b1"]]["seat"] is None


def test_validation_errors():
    c, (a, ta), _, _, _ = _world()
    h = _bearer(ta)
    for params in ({"scope": "x"}, {"result": "X"}, {"date_from": "2026-13-01"},
                   {"date_from": "2026-06-05", "date_to": "2026-06-01"},
                   {"team": "x" * 30}, {"cursor": "bad!!"}):
        assert c.get(URL, params=params, headers=h).status_code == 422, params


def test_pagination_and_cursor_cannot_widen():
    c, (a, ta), _, (d, td), r = _world()
    h = _bearer(ta)
    seen, cursor = [], None
    while True:
        params = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        j = c.get(URL, params=params, headers=h).json()
        seen += [i["id"] for i in j["items"]]
        cursor = j["next_cursor"]
        if not cursor:
            break
    assert seen == sorted([r["a1"], r["a2"], r["b1"], r["c1"]], reverse=True)
    forged = encode_feed_cursor("2999-01-01T00:00:00", 10**9)
    got = _ids(c.get(URL, params={"cursor": forged}, headers=_bearer(td)))
    assert r["a1"] not in got and r["b1"] not in got
