"""Crew (F1-09) backend tests — docs/crew-contract.md.

Isolated temp DB (tests/conftest.py). Never touches data/inningmate.sqlite3.
Helpers are borrowed from tests.test_social via module attribute access so
its test functions are not re-collected here.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, insert, select, update
import pytest

from app import main as main_mod
from app.auth import COOKIE_NAME, CSRF_COOKIE_NAME, issue_cookie_session
from app.crew import (
    MAX_CREWS_PER_USER, MAX_MEMBERS, crew_invites, crew_members, crews,
    normalize_crew_name,
)
from app.db import attendances, engine, games, init_db, users
from tests import test_social as ts

ORIGIN = ts.ORIGIN


@pytest.fixture(autouse=True)
def enable_parked_crew_router_in_isolated_tests():
    """Crew-specific tests opt in; production main leaves this router parked."""
    from app.crew_routes import router
    original = list(main_mod.app.router.routes)
    main_mod.app.include_router(router)
    yield
    main_mod.app.router.routes[:] = original


# ---------- fixtures ---------------------------------------------------------

def _world():
    ts._seed_minimal_world()
    # 12 extra finalised games so win-rate qualification (>=10) is testable.
    with engine().begin() as conn:
        for d in range(1, 13):
            conn.execute(insert(games).values(
                id=f"KBO202607{d:02d}KIALG0", season=2026,
                game_date=f"2026-07-{d:02d}", original_date=f"2026-07-{d:02d}",
                doubleheader_no=0, home_team="KIA", away_team="LG",
                stadium_id="GWJ", home_score=5 if d % 3 else 1, away_score=3,
                status="final", game_type="regular", source_type="sample",
                is_sample=1, original_date_inferred=0, doubleheader_inferred=0,
            ))


def _client():
    return ts._mk_client()


def _user(c, nick):
    return ts._signup(c, nick)


def _h(tok):
    return ts._bearer(tok)


def _mutual(c, a, b):
    (ua, ta), (ub, tb) = a, b
    assert c.put(f"/v1/social/follows/{ub}", headers=_h(ta)).status_code == 200
    assert c.put(f"/v1/social/follows/{ua}", headers=_h(tb)).status_code == 200


def _create(c, tok, name="잠실 원정대"):
    r = c.post("/v1/crews", json={"name": name}, headers=_h(tok))
    assert r.status_code == 201, r.text
    return r.json()


def _invite(c, tok, crew_id, target):
    return c.post(f"/v1/crews/{crew_id}/invites", json={"user_id": target},
                  headers=_h(tok))


def _join(c, owner, member, crew_id):
    """owner invites mutual friend member, member accepts."""
    _mutual(c, owner, member)
    r = _invite(c, owner[1], crew_id, member[0])
    assert r.status_code == 201, r.text
    r2 = c.post(f"/v1/crew-invites/{r.json()['id']}/accept", headers=_h(member[1]))
    assert r2.status_code == 200, r2.text
    return r2.json()


def _att(uid, game_id, privacy="public", verification="none"):
    aid = ts._mk_attendance(uid, game_id, privacy)
    if verification != "none":
        with engine().begin() as conn:
            conn.execute(update(attendances).where(attendances.c.id == aid)
                         .values(verification=verification))
    return aid


# ---------- schema / validation ---------------------------------------------

def test_tables_created_idempotently():
    init_db(); init_db()
    with engine().begin() as conn:
        for t in (crews, crew_members, crew_invites):
            conn.execute(select(t)).all()


def test_name_normalisation():
    assert normalize_crew_name("  잠실   원정대 ") == "잠실 원정대"
    assert normalize_crew_name("a") is None
    assert normalize_crew_name("x" * 21) is None
    assert normalize_crew_name("bad\u0000name") is None
    assert normalize_crew_name("zero​width") is None


def test_create_requires_auth_and_validates():
    _world(); c = _client()
    assert c.post("/v1/crews", json={"name": "크루크루"}).status_code == 401
    a = _user(c, "alice")
    assert c.post("/v1/crews", json={"name": "a"}, headers=_h(a[1])).status_code == 422
    # forged owner field rejected
    r = c.post("/v1/crews", json={"name": "크루크루", "owner_id": 999}, headers=_h(a[1]))
    assert r.status_code == 422
    crew = _create(c, a[1])
    assert crew["my_role"] == "owner" and crew["member_count"] == 1
    assert crew["status"] == "forming" and crew["max_members"] == MAX_MEMBERS
    assert [m["id"] for m in crew["members"]] == [a[0]]
    assert set(crew["members"][0]) == {"id", "nickname", "team_code", "role",
                                       "joined_at", "blocked"}


def test_per_user_crew_cap():
    _world(); c = _client()
    a = _user(c, "alice")
    for i in range(MAX_CREWS_PER_USER):
        _create(c, a[1], f"크루{i:02d}")
    r = c.post("/v1/crews", json={"name": "하나더요"}, headers=_h(a[1]))
    assert r.status_code == 409


# ---------- invites -------------------------------------------------------------

def test_invite_only_mutual_friends_and_idempotent():
    _world(); c = _client()
    a, b = _user(c, "alice"), _user(c, "bobby")
    crew = _create(c, a[1])
    # one-way follow is not enough
    c.put(f"/v1/social/follows/{b[0]}", headers=_h(a[1]))
    assert _invite(c, a[1], crew["id"], b[0]).status_code == 404
    c.put(f"/v1/social/follows/{a[0]}", headers=_h(b[1]))
    r1 = _invite(c, a[1], crew["id"], b[0]); r2 = _invite(c, a[1], crew["id"], b[0])
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert _invite(c, a[1], crew["id"], a[0]).status_code == 422
    assert _invite(c, a[1], crew["id"], 99999).status_code == 404
    inv = c.get("/v1/crew-invites", headers=_h(b[1])).json()["items"]
    assert len(inv) == 1 and inv[0]["crew"]["name"] == "잠실 원정대"
    assert "birthdate" not in inv[0]["inviter"]


def test_non_member_gets_404_everywhere():
    _world(); c = _client()
    a, b = _user(c, "alice"), _user(c, "bobby")
    crew = _create(c, a[1]); cid = crew["id"]
    for path in (f"/v1/crews/{cid}", f"/v1/crews/{cid}/invites",
                 f"/v1/crews/{cid}/rankings",
                 f"/v1/crews/{cid}/calendar?month=2026-07"):
        assert c.get(path, headers=_h(b[1])).status_code == 404, path
    assert c.patch(f"/v1/crews/{cid}", json={"name": "탈취시도"},
                   headers=_h(b[1])).status_code == 404
    assert c.delete(f"/v1/crews/{cid}", headers=_h(b[1])).status_code == 404
    assert c.delete(f"/v1/crews/{cid}/members/me", headers=_h(b[1])).status_code == 404
    assert c.get(f"/v1/crews/{cid}", headers=_h(a[1])).status_code == 200


def test_accept_join_and_active_status():
    _world(); c = _client()
    a, b, d = _user(c, "alice"), _user(c, "bobby"), _user(c, "danny")
    cid = _create(c, a[1])["id"]
    j = _join(c, a, b, cid)
    assert j["member_count"] == 2 and j["status"] == "forming" and j["my_role"] == "member"
    j = _join(c, a, d, cid)
    assert j["member_count"] == 3 and j["status"] == "active"
    mine = c.get("/v1/crews", headers=_h(d[1])).json()["items"]
    assert [x["id"] for x in mine] == [cid]


def test_member_can_invite_own_mutual_friend():
    _world(); c = _client()
    a, b, e = _user(c, "alice"), _user(c, "bobby"), _user(c, "erin1")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    _mutual(c, b, e)                      # e is NOT a's friend
    r = _invite(c, b[1], cid, e[0])
    assert r.status_code == 201
    acc = c.post(f"/v1/crew-invites/{r.json()['id']}/accept", headers=_h(e[1]))
    assert acc.status_code == 200 and acc.json()["member_count"] == 3


def test_decline_and_cannot_accept_someone_elses_invite():
    _world(); c = _client()
    a, b, x = _user(c, "alice"), _user(c, "bobby"), _user(c, "xavie")
    cid = _create(c, a[1])["id"]
    _mutual(c, a, b)
    inv = _invite(c, a[1], cid, b[0]).json()
    assert c.post(f"/v1/crew-invites/{inv['id']}/accept",
                  headers=_h(x[1])).status_code == 404
    assert c.post(f"/v1/crew-invites/{inv['id']}/decline",
                  headers=_h(b[1])).status_code == 204
    assert c.post(f"/v1/crew-invites/{inv['id']}/accept",
                  headers=_h(b[1])).status_code == 404
    # re-invite after decline is allowed (new pending row)
    again = _invite(c, a[1], cid, b[0])
    assert again.status_code == 201 and again.json()["id"] != inv["id"]


def test_block_with_any_member_prevents_invite_and_accept():
    _world(); c = _client()
    a, b, m = _user(c, "alice"), _user(c, "bobby"), _user(c, "mallo")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    _mutual(c, a, m)
    # m blocks existing member b → invite refused (generic 404)
    assert c.put(f"/v1/social/blocks/{b[0]}", headers=_h(m[1])).status_code == 200
    assert _invite(c, a[1], cid, m[0]).status_code == 404
    c.delete(f"/v1/social/blocks/{b[0]}", headers=_h(m[1]))
    inv = _invite(c, a[1], cid, m[0]).json()
    # block lands AFTER invite, before accept → accept refused, still not member
    c.put(f"/v1/social/blocks/{m[0]}", headers=_h(b[1]))
    r = c.post(f"/v1/crew-invites/{inv['id']}/accept", headers=_h(m[1]))
    assert r.status_code == 409
    assert c.get(f"/v1/crews/{cid}", headers=_h(m[1])).status_code == 404


def test_unfriended_or_departed_inviter_invalidates_accept():
    _world(); c = _client()
    a, b, e = _user(c, "alice"), _user(c, "bobby"), _user(c, "erin1")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    _mutual(c, b, e)
    inv = _invite(c, b[1], cid, e[0]).json()
    # inviter unfollows → no longer mutual
    c.delete(f"/v1/social/follows/{e[0]}", headers=_h(b[1]))
    assert c.post(f"/v1/crew-invites/{inv['id']}/accept",
                  headers=_h(e[1])).status_code == 409
    # refollow, then inviter leaves → their pending invite is canceled
    c.put(f"/v1/social/follows/{e[0]}", headers=_h(b[1]))
    assert c.delete(f"/v1/crews/{cid}/members/me", headers=_h(b[1])).status_code == 204
    assert c.post(f"/v1/crew-invites/{inv['id']}/accept",
                  headers=_h(e[1])).status_code == 404
    assert c.get("/v1/crew-invites", headers=_h(e[1])).json()["items"] == []


def test_capacity_twenty_enforced_on_invite_and_accept():
    _world(); c = _client()
    a, b = _user(c, "alice"), _user(c, "bobby")
    cid = _create(c, a[1])["id"]
    _mutual(c, a, b)
    inv = _invite(c, a[1], cid, b[0]).json()      # pending while 1/20
    # fill to 20 directly (synthetic members)
    with engine().begin() as conn:
        for i in range(MAX_MEMBERS - 1):
            uid = conn.execute(insert(users).values(
                nickname=f"filler{i:02d}", birthdate="1990-01-01",
                team_code="KIA", privacy="friends",
                created_at=datetime.utcnow())).inserted_primary_key[0]
            conn.execute(insert(crew_members).values(
                crew_id=cid, user_id=uid, role="member",
                joined_at=datetime.utcnow()))
    r = c.post(f"/v1/crew-invites/{inv['id']}/accept", headers=_h(b[1]))
    assert r.status_code == 409 and "정원" in r.json()["detail"]
    with engine().begin() as conn:
        n = conn.execute(select(func.count()).select_from(crew_members)
                         .where(crew_members.c.crew_id == cid)).scalar_one()
    assert n == MAX_MEMBERS
    x = _user(c, "xavie"); _mutual(c, a, x)
    assert _invite(c, a[1], cid, x[0]).status_code == 409


def test_cancel_invite_permissions():
    _world(); c = _client()
    a, b, e, f = (_user(c, n) for n in ("alice", "bobby", "erin1", "frank"))
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid); _join(c, a, f, cid)
    _mutual(c, b, e)
    inv = _invite(c, b[1], cid, e[0]).json()
    # another plain member cannot cancel
    assert c.delete(f"/v1/crews/{cid}/invites/{inv['id']}",
                    headers=_h(f[1])).status_code == 403
    # owner can
    assert c.delete(f"/v1/crews/{cid}/invites/{inv['id']}",
                    headers=_h(a[1])).status_code == 204
    assert c.get("/v1/crew-invites", headers=_h(e[1])).json()["items"] == []


# ---------- roles / leave / kick / dissolve --------------------------------------

def test_owner_leave_transfer_and_kick():
    _world(); c = _client()
    a, b, d = _user(c, "alice"), _user(c, "bobby"), _user(c, "danny")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid); _join(c, a, d, cid)
    assert c.delete(f"/v1/crews/{cid}/members/me", headers=_h(a[1])).status_code == 409
    # member cannot kick / rename / transfer
    assert c.delete(f"/v1/crews/{cid}/members/{d[0]}", headers=_h(b[1])).status_code == 403
    assert c.patch(f"/v1/crews/{cid}", json={"name": "새이름이요"},
                   headers=_h(b[1])).status_code == 403
    assert c.put(f"/v1/crews/{cid}/owner", json={"user_id": b[0]},
                 headers=_h(b[1])).status_code == 403
    # transfer to non-member → 404
    x = _user(c, "xavie")
    assert c.put(f"/v1/crews/{cid}/owner", json={"user_id": x[0]},
                 headers=_h(a[1])).status_code == 404
    t = c.put(f"/v1/crews/{cid}/owner", json={"user_id": b[0]}, headers=_h(a[1]))
    assert t.status_code == 200 and t.json()["owner_id"] == b[0] and t.json()["my_role"] == "member"
    assert c.delete(f"/v1/crews/{cid}/members/me", headers=_h(a[1])).status_code == 204
    # new owner kicks d
    assert c.delete(f"/v1/crews/{cid}/members/{d[0]}", headers=_h(b[1])).status_code == 204
    assert c.get(f"/v1/crews/{cid}", headers=_h(d[1])).status_code == 404
    assert c.delete(f"/v1/crews/{cid}/members/{d[0]}", headers=_h(b[1])).status_code == 404
    with engine().begin() as conn:
        owners = conn.execute(select(func.count()).select_from(crew_members).where(
            crew_members.c.crew_id == cid, crew_members.c.role == "owner")).scalar_one()
    assert owners == 1


def test_dissolve_and_sole_owner_leave():
    _world(); c = _client()
    a, b, e = _user(c, "alice"), _user(c, "bobby"), _user(c, "erin1")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    _mutual(c, a, e)
    inv = _invite(c, a[1], cid, e[0]).json()
    assert c.delete(f"/v1/crews/{cid}", headers=_h(b[1])).status_code == 403
    assert c.delete(f"/v1/crews/{cid}", headers=_h(a[1])).status_code == 204
    for tok in (a[1], b[1]):
        assert c.get(f"/v1/crews/{cid}", headers=_h(tok)).status_code == 404
        assert c.get("/v1/crews", headers=_h(tok)).json()["items"] == []
    assert c.post(f"/v1/crew-invites/{inv['id']}/accept",
                  headers=_h(e[1])).status_code == 404
    # sole owner leaving dissolves
    cid2 = _create(c, a[1], "혼자크루요")["id"]
    assert c.delete(f"/v1/crews/{cid2}/members/me", headers=_h(a[1])).status_code == 204
    with engine().begin() as conn:
        assert conn.execute(select(crews.c.dissolved_at)
                            .where(crews.c.id == cid2)).scalar_one() is not None


def test_block_does_not_eject_but_flags_member():
    _world(); c = _client()
    a, b = _user(c, "alice"), _user(c, "bobby")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    c.put(f"/v1/social/blocks/{b[0]}", headers=_h(a[1]))
    detail = c.get(f"/v1/crews/{cid}", headers=_h(a[1])).json()
    flags = {m["id"]: m["blocked"] for m in detail["members"]}
    assert flags == {a[0]: False, b[0]: True}
    assert c.get(f"/v1/crews/{cid}", headers=_h(b[1])).status_code == 200


# ---------- rankings / calendar --------------------------------------------------

def test_rankings_respect_record_visibility_and_qualification():
    _world(); c = _client()
    a, b, e = _user(c, "alice"), _user(c, "bobby"), _user(c, "erin1")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid)
    _mutual(c, b, e)
    r = _invite(c, b[1], cid, e[0]).json()
    c.post(f"/v1/crew-invites/{r['id']}/accept", headers=_h(e[1]))
    # b: 10 public games (qualified). e: 3 'friends' + 1 private.
    for d in range(1, 11):
        _att(b[0], f"KBO202607{d:02d}KIALG0", "public")
    for d in range(1, 4):
        _att(e[0], f"KBO202607{d:02d}KIALG0", "friends")
    _att(e[0], "KBO20260704KIALG0", "private")

    as_a = c.get(f"/v1/crews/{cid}/rankings?metric=count", headers=_h(a[1])).json()
    games_a = {x["user"]["id"]: x["games"] for x in as_a["items"]}
    # a is not e's mutual friend → e's 'friends' records invisible to a
    assert games_a == {a[0]: 0, b[0]: 10, e[0]: 0}
    as_b = c.get(f"/v1/crews/{cid}/rankings?metric=count", headers=_h(b[1])).json()
    games_b = {x["user"]["id"]: x["games"] for x in as_b["items"]}
    assert games_b[e[0]] == 3            # private one never counted
    wr = c.get(f"/v1/crews/{cid}/rankings?metric=winrate", headers=_h(a[1])).json()
    top = wr["items"][0]
    assert top["user"]["id"] == b[0] and top["rank"] == 1 and top["win_rate_qualified"]
    assert all(x["rank"] is None for x in wr["items"][1:])
    assert c.get(f"/v1/crews/{cid}/rankings?metric=hack",
                 headers=_h(a[1])).status_code == 422
    # blocked member excluded from viewer's ranking
    c.put(f"/v1/social/blocks/{b[0]}", headers=_h(a[1]))
    ids = {x["user"]["id"] for x in c.get(f"/v1/crews/{cid}/rankings",
                                          headers=_h(a[1])).json()["items"]}
    assert b[0] not in ids


def test_calendar_groups_and_crew_confirmed_without_private_fields():
    _world(); c = _client()
    a, b, d = _user(c, "alice"), _user(c, "bobby"), _user(c, "danny")
    cid = _create(c, a[1])["id"]
    _join(c, a, b, cid); _join(c, a, d, cid)
    gid = "KBO20260705KIALG0"
    _att(a[0], gid, "public", "onsite")
    _att(b[0], gid, "public", "photo")
    _att(d[0], gid, "public")
    _att(d[0], "KBO20260601KIALG0", "public")    # other month
    r = c.get(f"/v1/crews/{cid}/calendar?month=2026-07", headers=_h(a[1]))
    assert r.status_code == 200
    days = r.json()["days"]
    assert [x["date"] for x in days] == ["2026-07-05"]
    g = days[0]["games"][0]
    assert len(g["attendees"]) == 3 and g["verified_count"] == 2 and g["crew_confirmed"]
    flat = str(r.json())
    assert "memo-" not in flat and "3루" not in flat and "birthdate" not in flat
    assert c.get(f"/v1/crews/{cid}/calendar?month=2026-13",
                 headers=_h(a[1])).status_code == 422


# ---------- auth hardening -----------------------------------------------------

def test_cookie_csrf_required_on_crew_mutation():
    _world(); c = _client()
    a = _user(c, "alice")
    cookie_value, csrf = issue_cookie_session(a[0])
    cc = TestClient(main_mod.app, cookies={COOKIE_NAME: cookie_value,
                                           CSRF_COOKIE_NAME: csrf})
    assert cc.post("/v1/crews", json={"name": "쿠키크루"},
                   headers={"Origin": ORIGIN}).status_code == 401
    assert cc.post("/v1/crews", json={"name": "쿠키크루"}, headers={
        "Origin": "http://evil.example", "X-CSRF-Token": csrf}).status_code == 403
    assert cc.post("/v1/crews", json={"name": "쿠키크루"}, headers={
        "Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code == 201
