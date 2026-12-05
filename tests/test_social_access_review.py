"""Independent cross-endpoint permission sequences for the SNS contract."""
from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient

from app.auth import issue_cookie_session
from app.main import app


@pytest.fixture
def actors():
    with ExitStack() as stack:
        clients = [stack.enter_context(TestClient(app)) for _ in range(3)]
        users = []
        for index, client in enumerate(clients):
            response = client.post("/v1/auth/signup", json={
                "nickname": f"권한검수{index}", "birthdate": "1995-01-01", "team_code": "KIA",
            })
            assert response.status_code == 200
            user = response.json()
            client.headers["Authorization"] = f"Bearer {user['token']}"
            users.append(user)
        yield clients, users


def post_record(client, privacy="friends"):
    assert client.patch("/v1/me", json={"privacy": "public"}).status_code == 200
    response = client.post("/v1/attendances", json={
        "game_id": "KBO20260711KIALG1", "cheer_team": "KIA",
        "privacy": privacy, "seat": "PRIVATE-SEAT-REVIEW", "seat_private": True,
        "memo": "권한검수 전용 기록",
    })
    assert response.status_code == 201
    return response.json()["id"]


def ids(response):
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def test_default_friends_profile_is_discoverable_before_friendship(actors):
    (a, _, _), (_, user_b, _) = actors
    # friends controls record visibility; hiding minimal profiles here would
    # make it impossible for two newly registered users to find/follow each other.
    assert user_b["user_id"] in ids(a.get("/v1/social/users?q=권한검수"))
    assert a.put(f"/v1/social/follows/{user_b['user_id']}").status_code == 200


def test_visibility_rechecks_relationship_and_profile_across_endpoints(actors):
    (a, b, _), (_, user_b, _) = actors
    record_id = post_record(b)
    bid = user_b["user_id"]
    detail = f"/v1/social/attendances/{record_id}"
    timeline = f"/v1/social/users/{bid}/attendances"
    assert a.get(detail).status_code == 404
    assert record_id not in ids(a.get("/v1/social/feed?scope=following"))
    assert record_id not in ids(a.get(timeline))
    assert a.put(f"/v1/social/follows/{bid}").status_code == 200
    assert a.get(detail).status_code == 404  # unilateral follow is not friendship
    aid = a.get("/v1/me").json()["id"]
    assert b.put(f"/v1/social/follows/{aid}").status_code == 200
    assert a.get(detail).status_code == 200
    assert record_id in ids(a.get(timeline))
    assert b.patch("/v1/me", json={"privacy": "private"}).status_code == 200
    assert a.get(detail).status_code == 404
    assert a.get(timeline).status_code == 404
    assert record_id not in ids(a.get("/v1/social/feed?scope=following"))


def test_social_projections_mask_private_seat_but_owner_keeps_it(actors):
    (a, b, _), (_, user_b, _) = actors
    record_id = post_record(b, "public")
    assert a.put(f"/v1/social/follows/{user_b['user_id']}").status_code == 200
    assert record_id in ids(a.get("/v1/social/feed?scope=following"))
    paths = ["/v1/social/feed?scope=following",
             f"/v1/social/users/{user_b['user_id']}/attendances",
             f"/v1/social/attendances/{record_id}"]
    for path in paths:
        response = a.get(path)
        assert response.status_code == 200
        assert "PRIVATE-SEAT-REVIEW" not in response.text
        assert "birthdate" not in response.text
    assert "PRIVATE-SEAT-REVIEW" in b.get(paths[-1]).text


def test_block_is_bidirectional_and_unblock_never_restores_friendship(actors):
    (a, b, _), (user_a, user_b, _) = actors
    aid, bid = user_a["user_id"], user_b["user_id"]
    record_id = post_record(b)
    assert a.put(f"/v1/social/follows/{bid}").status_code == 200
    assert b.put(f"/v1/social/follows/{aid}").status_code == 200
    assert a.put(f"/v1/social/blocks/{bid}").status_code == 200
    assert a.get(f"/v1/social/attendances/{record_id}").status_code == 404
    assert b.get(f"/v1/social/users/{aid}").status_code == 404
    assert bid not in ids(a.get("/v1/social/connections?kind=friends"))
    assert bid not in ids(a.get("/v1/social/users?q=권한검수"))
    assert bid in ids(a.get("/v1/social/blocks"))
    assert a.delete(f"/v1/social/blocks/{bid}").status_code == 204
    relation = a.get(f"/v1/social/users/{bid}").json()["relation"]
    assert relation == {"following": False, "follows_you": False, "is_friend": False}
    assert a.get(f"/v1/social/attendances/{record_id}").status_code == 404


def test_social_cookie_write_needs_csrf_and_rejects_actor_forgery(actors, monkeypatch):
    _, (user_a, user_b, _) = actors
    cookie, csrf = issue_cookie_session(user_a["user_id"])
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("APP_ORIGIN", "http://localhost:8765")
    with TestClient(app) as client:
        client.cookies.set("im_sess", cookie)
        client.cookies.set("im_csrf", csrf)
        path = f"/v1/social/follows/{user_b['user_id']}"
        assert client.put(path, headers={"Origin": "http://localhost:8765"}).status_code in (401, 403)
        assert client.put(path, headers={
            "Origin": "https://attacker.example", "X-CSRF-Token": csrf,
        }).status_code == 403
        assert client.put(path, headers={
            "Origin": "http://localhost:8765", "X-CSRF-Token": csrf,
        }).status_code == 200
        report = client.post("/v1/social/reports", json={
            "target_type": "user", "target_id": user_b["user_id"],
            "reason": "spam", "reporter_id": user_b["user_id"],
        }, headers={"Origin": "http://localhost:8765", "X-CSRF-Token": csrf})
        assert report.status_code == 422


def test_concurrent_block_cannot_leave_a_follow_to_restore_on_unblock(actors, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from app import social_routes

    (a, b, _), (user_a, user_b, _) = actors
    aid, bid = user_a["user_id"], user_b["user_id"]
    read_target, block_finished = Event(), Event()
    original = social_routes._visible_user_or_404

    def slow_follow_check(conn, viewer, target):
        row = original(conn, viewer, target)
        if viewer == aid and target == bid:
            read_target.set()
            # Allow a competing block to finish between a read and write.
            # A correctly locked transaction is allowed to serialize instead.
            block_finished.wait(0.3)
        return row

    monkeypatch.setattr(social_routes, "_visible_user_or_404", slow_follow_check)

    def blocking():
        assert read_target.wait(5)
        try:
            return b.put(f"/v1/social/blocks/{aid}")
        finally:
            block_finished.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        follow = pool.submit(a.put, f"/v1/social/follows/{bid}")
        block = pool.submit(blocking)
        assert follow.result(timeout=10).status_code in (200, 404)
        assert block.result(timeout=10).status_code == 200
    assert b.delete(f"/v1/social/blocks/{aid}").status_code == 204
    relation = a.get(f"/v1/social/users/{bid}").json()["relation"]
    assert not relation["following"]
