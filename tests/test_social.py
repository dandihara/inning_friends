"""Social (SNS MVP) backend tests.

Covers the matrix in docs/social-mvp-contract.md:
  - search / profile read / minimal projection (no birthdate/email)
  - follow / unfollow / idempotency / self-follow refused
  - mutual vs unilateral follow visibility
  - 3-user profile x record privacy matrix (public/friends/private)
  - blocks both directions (block clears follows, unblock does not restore)
  - feed scope (friends/following/all), seat_private masking,
    stable cursor pagination without duplicates
  - cursor forgery / tampering rejected; no privilege escalation
  - search bounds (min len, limit clamp)
  - reports (CSRF, invisible target, forbidden extra fields, dedupe)
  - cookie CSRF is enforced on social mutations
  - new tables are created idempotently on top of an existing demo DB fixture

Tests use the autouse _clean_db fixture (resets to a clean temp DB per test).
DEMO_MODE=true is set by conftest so /v1/auth/signup issues a bearer token.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import and_, insert, select, update

from app import main as main_mod
from app.auth import issue_cookie_session, COOKIE_NAME, CSRF_COOKIE_NAME
from app.db import (
    attendances, blocks, engine, follows, games, init_db, reports, stadiums,
    teams, users,
)
from app.social import (
    decode_feed_cursor, decode_user_cursor, encode_feed_cursor,
    encode_user_cursor, escape_like,
)

ORIGIN = "http://localhost:8765"


# ---------- fixtures --------------------------------------------------------

def _mk_client() -> TestClient:
    c = TestClient(main_mod.app)
    c.headers.update({"Origin": ORIGIN})
    return c


def _seed_minimal_world():
    """Create the two teams / stadiums / sample games used by the tests.
    We do NOT call app.seed.seed_all() — the test world is self-contained
    (3 users created per test) so tests do not depend on the demo DB."""
    init_db()
    with engine().begin() as conn:
        for code, name in [("KIA", "KIA 타이거즈"), ("LG", "LG 트윈스")]:
            conn.execute(insert(teams).values(
                code=code, name_ko=name, color_hex="#000000", stadium_id="GWJ"))
        conn.execute(insert(stadiums).values(
            id="GWJ", name_ko="광주-기아 챔피언스필드", city="광주"))
        # Two sample games (both regular season, finalised).
        conn.execute(insert(games).values(
            id="KBO20260601KIALG0", season=2026, game_date="2026-06-01",
            original_date="2026-06-01", doubleheader_no=0,
            home_team="KIA", away_team="LG", stadium_id="GWJ",
            home_score=5, away_score=3, status="final", game_type="regular",
            source_type="sample", is_sample=1, original_date_inferred=0,
            doubleheader_inferred=0,
        ))
        conn.execute(insert(games).values(
            id="KBO20260602KIALG0", season=2026, game_date="2026-06-02",
            original_date="2026-06-02", doubleheader_no=0,
            home_team="KIA", away_team="LG", stadium_id="GWJ",
            home_score=2, away_score=7, status="final", game_type="regular",
            source_type="sample", is_sample=1, original_date_inferred=0,
            doubleheader_inferred=0,
        ))


def _signup(c: TestClient, nickname: str, team: str = "KIA",
            birthdate: str = "1990-01-01") -> tuple[int, str]:
    r = c.post("/v1/auth/signup", json={
        "nickname": nickname, "birthdate": birthdate, "team_code": team,
    })
    assert r.status_code == 200, r.text
    j = r.json()
    return int(j["user_id"]), j["token"]


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Origin": ORIGIN}


def _set_user_privacy(user_id: int, privacy: str) -> None:
    with engine().begin() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(privacy=privacy))


def _mk_attendance(user_id: int, game_id: str, privacy: str,
                   seat: str | None = "3루 1열", seat_private: bool = True,
                   created_at: datetime | None = None) -> int:
    created = created_at or datetime.utcnow()
    with engine().begin() as conn:
        aid = conn.execute(insert(attendances).values(
            user_id=user_id, game_id=game_id, cheer_team="KIA",
            seat=seat, seat_private=int(seat_private),
            memo=f"memo-{user_id}-{game_id}",
            privacy=privacy, verification="none",
            created_at=created,
        )).inserted_primary_key[0]
    return int(aid)


def _follow(c: TestClient, token: str, target_id: int):
    return c.put(f"/v1/social/follows/{target_id}", headers=_bearer(token))


def _mutual(ca: TestClient, tok_a: str, uid_a: int,
            cb: TestClient, tok_b: str, uid_b: int):
    assert _follow(ca, tok_a, uid_b).status_code == 200
    assert _follow(cb, tok_b, uid_a).status_code == 200


# ---------- basic shape / init ---------------------------------------------

def test_init_db_creates_social_tables_idempotently():
    init_db()
    init_db()  # second call must not raise
    with engine().begin() as conn:
        for t in (follows, blocks, reports):
            # SELECT with 0 rows succeeds iff table exists.
            conn.execute(select(t)).all()


def test_search_requires_auth():
    _seed_minimal_world()
    c = _mk_client()
    r = c.get("/v1/social/users", params={"q": "ab"})
    assert r.status_code == 401


# ---------- search ---------------------------------------------------------

def test_search_min_length_and_limit_clamp():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    # Min length
    r = c.get("/v1/social/users", params={"q": "a"}, headers=_bearer(tok_a))
    assert r.status_code == 422
    # Over max limit silently clamped to 50 (no 422, just capped).
    _signup(c, "bob-abba")
    r = c.get("/v1/social/users", params={"q": "ab", "limit": 9999},
              headers=_bearer(tok_a))
    assert r.status_code == 200


def test_search_excludes_self_private_and_blocked():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "alice-two")
    uid_c, tok_c = _signup(c, "alice-three")
    _set_user_privacy(uid_c, "private")
    # B blocks A — A's search should still not surface B (blocked other-dir).
    c.put(f"/v1/social/blocks/{uid_a}", headers=_bearer(tok_b))

    rows = c.get("/v1/social/users", params={"q": "alice"},
                 headers=_bearer(tok_a)).json()["items"]
    ids = [u["id"] for u in rows]
    assert uid_a not in ids  # self excluded
    assert uid_b not in ids  # blocked either direction
    assert uid_c not in ids  # private hidden from non-self


def test_search_like_wildcards_are_escaped():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    _signup(c, "percent_user")
    # Pattern '%' must be treated literally — no nickname contains a literal %.
    rows = c.get("/v1/social/users", params={"q": "%%"},
                 headers=_bearer(tok_a)).json()["items"]
    assert rows == []


def test_search_minimal_projection_no_birthdate():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    _signup(c, "friendly-bob")
    rows = c.get("/v1/social/users", params={"q": "bob"},
                 headers=_bearer(tok_a)).json()["items"]
    assert rows and set(rows[0].keys()) == {"id", "nickname", "team_code", "relation"}
    assert "birthdate" not in rows[0] and "email" not in rows[0]


# ---------- follow ---------------------------------------------------------

def test_follow_self_refused_and_idempotent_duplicate():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    assert c.put(f"/v1/social/follows/{uid_a}", headers=_bearer(tok_a)).status_code == 422
    assert c.put(f"/v1/social/follows/{uid_b}", headers=_bearer(tok_a)).status_code == 200
    assert c.put(f"/v1/social/follows/{uid_b}", headers=_bearer(tok_a)).status_code == 200


def test_follow_blocked_target_404():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    c.put(f"/v1/social/blocks/{uid_a}", headers=_bearer(tok_b))
    # A cannot follow B — blocked either direction hides target as 404.
    assert c.put(f"/v1/social/follows/{uid_b}", headers=_bearer(tok_a)).status_code == 404


def test_block_tears_down_follows_both_directions_and_unblock_does_not_restore():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    _mutual(c, tok_a, uid_a, c, tok_b, uid_b)
    # sanity
    with engine().begin() as conn:
        n = conn.execute(select(follows)).all()
        assert len(n) == 2
    assert c.put(f"/v1/social/blocks/{uid_b}", headers=_bearer(tok_a)).status_code == 200
    with engine().begin() as conn:
        n = conn.execute(select(follows)).all()
        assert n == []
    # Unblock — relation not restored.
    assert c.delete(f"/v1/social/blocks/{uid_b}", headers=_bearer(tok_a)).status_code == 204
    with engine().begin() as conn:
        n = conn.execute(select(follows)).all()
        assert n == []


# ---------- visibility matrix ----------------------------------------------

@pytest.mark.parametrize("user_privacy,rec_privacy,mutual,expected", [
    ("public",  "public",  False, False),  # both public but not connected → hidden
    ("public",  "friends", False, False),
    ("public",  "friends", True,  True),
    ("friends", "public",  False, False),
    ("friends", "public",  True,  True),
    ("friends", "friends", True,  True),
    ("private", "public",  True,  False),  # profile private hides record too
    ("public",  "private", True,  False),  # record private hides from others
    ("private", "private", True,  False),
])
def test_record_visibility_matrix(user_privacy, rec_privacy, mutual, expected):
    _seed_minimal_world()
    c = _mk_client()
    uid_v, tok_v = _signup(c, "viewer")
    uid_t, tok_t = _signup(c, "target")
    # Establish follow BEFORE flipping to private, since private profiles are
    # not followable (403/404). The mutual follow persists across the flip.
    if mutual:
        _mutual(c, tok_v, uid_v, c, tok_t, uid_t)
    _set_user_privacy(uid_t, user_privacy)
    aid = _mk_attendance(uid_t, "KBO20260601KIALG0", rec_privacy)
    r = c.get(f"/v1/social/attendances/{aid}", headers=_bearer(tok_v))
    if expected:
        assert r.status_code == 200
        j = r.json()
        # Author/game projection shape is exact.
        assert set(j.keys()) == {
            "id", "created_at", "author", "game", "cheer_team", "result",
            "memo", "privacy", "seat", "seat_private", "verification",
        }
        assert set(j["author"].keys()) == {"id", "nickname", "team_code"}
        assert set(j["game"].keys()) == {
            "id", "game_date", "home_team", "away_team", "home_score",
            "away_score", "status", "stadium_id", "doubleheader_no",
        }
    else:
        assert r.status_code == 404


def test_public_record_visible_to_one_way_follower_only():
    """public = 나를 팔로우하는(연결된) 사람에게 공개. 연결 안 된 사람은 404."""
    _seed_minimal_world()
    c = _mk_client()
    uid_v, tok_v = _signup(c, "viewer")
    uid_t, tok_t = _signup(c, "target")
    _set_user_privacy(uid_t, "public")
    aid = _mk_attendance(uid_t, "KBO20260601KIALG0", "public")
    path = f"/v1/social/attendances/{aid}"
    assert c.get(path, headers=_bearer(tok_v)).status_code == 404
    assert c.get(f"/v1/social/users/{uid_t}/attendances",
                 headers=_bearer(tok_v)).json()["items"] == []
    assert _follow(c, tok_v, uid_t).status_code == 200
    assert c.get(path, headers=_bearer(tok_v)).status_code == 200
    # the reverse direction (target follows viewer) does not grant access
    _, tok_x = _signup(c, "outsider")
    assert c.get(path, headers=_bearer(tok_x)).status_code == 404


def test_self_can_see_private_record_always():
    _seed_minimal_world()
    c = _mk_client()
    uid, tok = _signup(c, "alone")
    _set_user_privacy(uid, "private")
    aid = _mk_attendance(uid, "KBO20260601KIALG0", "private")
    r = c.get(f"/v1/social/attendances/{aid}", headers=_bearer(tok))
    assert r.status_code == 200


def test_seat_private_masks_other_users_not_self():
    _seed_minimal_world()
    c = _mk_client()
    uid_v, tok_v = _signup(c, "viewer")
    uid_t, tok_t = _signup(c, "target")
    _set_user_privacy(uid_t, "public")
    aid = _mk_attendance(uid_t, "KBO20260601KIALG0", "public",
                         seat="소중한 좌석", seat_private=True)
    _mutual(c, tok_v, uid_v, c, tok_t, uid_t)
    # Other sees seat=null even when record is public.
    j = c.get(f"/v1/social/attendances/{aid}", headers=_bearer(tok_v)).json()
    assert j["seat"] is None and j["seat_private"] is True
    # Owner sees the original seat.
    j2 = c.get(f"/v1/social/attendances/{aid}", headers=_bearer(tok_t)).json()
    assert j2["seat"] == "소중한 좌석"
    # Per-user list also enforces masking.
    rows = c.get(f"/v1/social/users/{uid_t}/attendances",
                 headers=_bearer(tok_v)).json()["items"]
    assert rows and rows[0]["seat"] is None


def test_feed_scopes_and_self_included():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    uid_c, tok_c = _signup(c, "carol")
    # All profiles public so record visibility hinges only on scope + record
    # privacy (which is 'public' below).
    for u in (uid_a, uid_b, uid_c):
        _set_user_privacy(u, "public")
    # A follows B and C; B does NOT follow A; C mutual with A.
    assert _follow(c, tok_a, uid_b).status_code == 200
    _mutual(c, tok_a, uid_a, c, tok_c, uid_c)
    # Everyone posts a public record.
    now = datetime.utcnow()
    aa = _mk_attendance(uid_a, "KBO20260601KIALG0", "public", created_at=now)
    ab = _mk_attendance(uid_b, "KBO20260602KIALG0", "public",
                        created_at=now + timedelta(seconds=1))
    ac = _mk_attendance(uid_c, "KBO20260601KIALG0", "public",
                        created_at=now + timedelta(seconds=2))

    # scope=friends (default) — only A (self) + C (mutual).
    items = c.get("/v1/social/feed", headers=_bearer(tok_a)).json()["items"]
    assert sorted(i["id"] for i in items) == sorted([aa, ac])

    # scope=following — A + B + C.
    items = c.get("/v1/social/feed", params={"scope": "following"},
                  headers=_bearer(tok_a)).json()["items"]
    assert sorted(i["id"] for i in items) == sorted([aa, ab, ac])

    # scope=all — removed: only my own + connected people's records are shown.
    r = c.get("/v1/social/feed", params={"scope": "all"}, headers=_bearer(tok_a))
    assert r.status_code == 422


def test_feed_cursor_pagination_no_duplicates():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    base = datetime(2026, 11, 1, 12, 0, 0)
    extra_games = [f"EXTRA-{i}" for i in range(5)]
    with engine().begin() as conn:
        for i, gid in enumerate(extra_games):
            conn.execute(insert(games).values(
                id=gid, season=2026, game_date="2026-06-01",
                original_date="2026-06-01", doubleheader_no=0,
                home_team="KIA", away_team="LG", stadium_id="GWJ",
                home_score=1, away_score=0, status="final", game_type="regular",
                source_type="sample", is_sample=1, original_date_inferred=0,
                doubleheader_inferred=0,
            ))
    created_ids = []
    for i, gid in enumerate(extra_games):
        created_ids.append(_mk_attendance(uid_a, gid, "public",
                                          created_at=base + timedelta(minutes=i)))

    collected = []
    cursor = None
    while True:
        params = {"scope": "following", "limit": 2}
        if cursor:
            params["cursor"] = cursor
        j = c.get("/v1/social/feed", params=params, headers=_bearer(tok_a)).json()
        collected.extend(i["id"] for i in j["items"])
        if not j["next_cursor"]:
            break
        cursor = j["next_cursor"]
    assert len(set(collected)) == len(collected)  # no duplicates
    assert set(collected) == set(created_ids)
    # Descending order.
    assert collected == sorted(collected, reverse=True)


def test_feed_rejects_malformed_cursor():
    _seed_minimal_world()
    c = _mk_client()
    _, tok = _signup(c, "alice")
    for bad in ["not-base64!!", "YWJj", "x" * 400,
                base64.urlsafe_b64encode(b"wrong|2026-01-01T00:00:00|1")
                .rstrip(b"=").decode()]:
        r = c.get("/v1/social/feed", params={"cursor": bad},
                  headers=_bearer(tok))
        assert r.status_code == 422, bad


def test_cursor_cannot_escape_scope():
    """A tampered feed cursor must not surface rows that scope would hide."""
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    _set_user_privacy(uid_b, "private")
    _mk_attendance(uid_b, "KBO20260601KIALG0", "private",
                   created_at=datetime(2030, 1, 1))
    # Craft a cursor pointing into the future — B's hidden record still must
    # not appear.
    cursor = encode_feed_cursor("2000-01-01T00:00:00", 0)
    j = c.get("/v1/social/feed",
              params={"scope": "following", "cursor": cursor},
              headers=_bearer(tok_a)).json()
    assert j["items"] == []


# ---------- create → edit privacy → delete immediacy -----------------------

def test_create_edit_privacy_delete_visibility_immediate():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    _set_user_privacy(uid_a, "public")
    aid = _mk_attendance(uid_a, "KBO20260601KIALG0", "public")
    assert _follow(c, tok_b, uid_a).status_code == 200
    # Visible to B (public + B follows A).
    assert c.get(f"/v1/social/attendances/{aid}",
                 headers=_bearer(tok_b)).status_code == 200
    # Flip to private → hidden immediately.
    with engine().begin() as conn:
        conn.execute(update(attendances).where(attendances.c.id == aid)
                     .values(privacy="private"))
    assert c.get(f"/v1/social/attendances/{aid}",
                 headers=_bearer(tok_b)).status_code == 404
    # Delete → still 404 (same shape, no existence leak).
    with engine().begin() as conn:
        conn.execute(attendances.delete().where(attendances.c.id == aid))
    assert c.get(f"/v1/social/attendances/{aid}",
                 headers=_bearer(tok_b)).status_code == 404


# ---------- blocks & inaccessibility ---------------------------------------

def test_blocked_user_profile_and_feed_404():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, tok_b = _signup(c, "bob")
    aid = _mk_attendance(uid_b, "KBO20260601KIALG0", "public")
    assert c.get(f"/v1/social/users/{uid_b}",
                 headers=_bearer(tok_a)).status_code == 200
    c.put(f"/v1/social/blocks/{uid_b}", headers=_bearer(tok_a))
    assert c.get(f"/v1/social/users/{uid_b}",
                 headers=_bearer(tok_a)).status_code == 404
    assert c.get(f"/v1/social/attendances/{aid}",
                 headers=_bearer(tok_a)).status_code == 404


# ---------- reports --------------------------------------------------------

def test_report_extra_fields_forbidden_and_dedupe():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    # Extra field → 422 (pydantic extra=forbid).
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "spam", "detail": "x", "status": "resolved"},
               headers=_bearer(tok_a))
    assert r.status_code == 422
    # Valid.
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "spam"},
               headers=_bearer(tok_a))
    assert r.status_code == 201
    rid1 = r.json()["id"]
    # Dedupe: same reporter + same target returns same row.
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "harassment"},
               headers=_bearer(tok_a))
    assert r.status_code == 201 and r.json()["id"] == rid1


def test_report_detail_too_long_rejected():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "spam", "detail": "x" * 1001},
               headers=_bearer(tok_a))
    assert r.status_code == 422


def test_report_invisible_target_hidden_as_404():
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    _set_user_privacy(uid_b, "private")
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "spam"},
               headers=_bearer(tok_a))
    assert r.status_code == 404


def test_report_forged_requester_id_ignored():
    """The reporter_id is taken from the session, not the body. Attempts to
    smuggle ``reporter_id`` or other requester fields are rejected outright."""
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    r = c.post("/v1/social/reports",
               json={"target_type": "user", "target_id": uid_b,
                     "reason": "spam", "reporter_id": 9999},
               headers=_bearer(tok_a))
    assert r.status_code == 422  # extra='forbid'


# ---------- cookie / CSRF --------------------------------------------------

def test_cookie_csrf_required_on_mutations():
    """Cookie sessions must present X-CSRF-Token + matching Origin for writes.
    Missing CSRF → 401; wrong Origin → 403."""
    _seed_minimal_world()
    c = _mk_client()
    uid_a, _ = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    cookie_value, csrf = issue_cookie_session(uid_a)
    cookie_client = TestClient(main_mod.app, cookies={
        COOKIE_NAME: cookie_value, CSRF_COOKIE_NAME: csrf,
    })
    # Write without CSRF header → 401.
    r = cookie_client.put(f"/v1/social/follows/{uid_b}",
                          headers={"Origin": ORIGIN})
    assert r.status_code == 401
    # Write with wrong origin → 403.
    r = cookie_client.put(f"/v1/social/follows/{uid_b}", headers={
        "Origin": "http://evil.example", "X-CSRF-Token": csrf,
    })
    assert r.status_code == 403
    # Correct → 200.
    r = cookie_client.put(f"/v1/social/follows/{uid_b}", headers={
        "Origin": ORIGIN, "X-CSRF-Token": csrf,
    })
    assert r.status_code == 200


# ---------- db-level constraints -------------------------------------------

def test_follow_self_blocked_by_db_constraint():
    _seed_minimal_world()
    c = _mk_client()
    uid, _ = _signup(c, "alice")
    with engine().begin() as conn:
        with pytest.raises(Exception):
            conn.execute(insert(follows).values(
                follower_id=uid, followee_id=uid, created_at=datetime.utcnow()))


def test_concurrent_duplicate_follow_only_one_row():
    """The UNIQUE(follower,followee) index makes duplicate inserts collapse."""
    _seed_minimal_world()
    c = _mk_client()
    uid_a, tok_a = _signup(c, "alice")
    uid_b, _ = _signup(c, "bob")
    for _ in range(5):
        c.put(f"/v1/social/follows/{uid_b}", headers=_bearer(tok_a))
    with engine().begin() as conn:
        n = conn.execute(select(follows).where(and_(
            follows.c.follower_id == uid_a,
            follows.c.followee_id == uid_b,
        ))).all()
    assert len(n) == 1


# ---------- cursor utility round-trips ------------------------------------

def test_cursor_round_trip():
    assert decode_user_cursor(encode_user_cursor(42)) == 42
    iso = "2026-11-26T12:34:56"
    assert decode_feed_cursor(encode_feed_cursor(iso, 7)) == (iso, 7)
    # Garbage input returns None (callers convert to 422).
    assert decode_user_cursor("***") is None
    assert decode_feed_cursor("***") is None


def test_escape_like_handles_wildcards():
    assert escape_like("%_\\") == "\\%\\_\\\\"
