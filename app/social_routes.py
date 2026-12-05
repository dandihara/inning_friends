"""/v1/social/* routes implementing docs/social-mvp-contract.md.

All routes reuse app.auth.require_user — cookie session + CSRF (Origin strict)
or legacy bearer (only while DEMO_MODE is enabled). The requester id is taken
ONLY from the authenticated session; any ``user_id`` echoed in a request body
is ignored (and ``extra='forbid'`` on bodies rejects it outright).

Visibility, cursor validation and search escaping live in app.social.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, delete, exists, func, insert, literal, or_, select, text
from sqlalchemy.exc import IntegrityError

from .auth import require_user
from .db import (
    attendances, blocks, engine, follows, games, reports, users,
)
from .social import (
    DEFAULT_LIMIT, MAX_LIMIT, MAX_SEARCH_Q, MIN_SEARCH_Q,
    REPORT_DETAIL_MAX, VALID_REPORT_REASONS, VALID_REPORT_TARGETS,
    blocked_either_direction, clamp_limit, compute_relation,
    decode_feed_cursor, decode_user_cursor, encode_feed_cursor,
    encode_user_cursor, escape_like, follows_exists, mutual_follow,
    project_feed_item, project_user_minimal, record_visibility_where,
    user_visibility_where,
)


router = APIRouter(prefix="/v1/social", tags=["social"])


NOT_FOUND = "대상을 찾을 수 없습니다."


# ---- small helpers ---------------------------------------------------------

def _load_user_row(conn, user_id: int):
    return conn.execute(
        select(users.c.id, users.c.nickname, users.c.team_code, users.c.privacy)
        .where(users.c.id == user_id)
    ).mappings().first()


def _visible_user_or_404(conn, viewer_id: int, target_id: int):
    """Enforce single visibility policy for user-profile reads."""
    row = _load_user_row(conn, target_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if row["id"] == viewer_id:
        return row
    # Block (either direction) → 404 (do not leak existence).
    blocked = conn.execute(
        select(literal(1)).where(or_(
            and_(blocks.c.blocker_id == viewer_id, blocks.c.blocked_id == target_id),
            and_(blocks.c.blocker_id == target_id, blocks.c.blocked_id == viewer_id),
        ))
    ).first()
    if blocked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if row["privacy"] == "private":
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return row


# ---- request bodies --------------------------------------------------------

class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: str
    target_id: int = Field(ge=1)
    reason: str
    detail: Optional[str] = None


# ---- search / profile ------------------------------------------------------

@router.get("/users")
def search_users(
    q: str = Query(..., min_length=1, max_length=MAX_SEARCH_Q),
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    q = q.strip()
    if len(q) < MIN_SEARCH_Q:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"검색어는 최소 {MIN_SEARCH_Q}자 이상입니다.")
    if len(q) > MAX_SEARCH_Q:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"검색어가 너무 깁니다.")
    limit = clamp_limit(limit)
    pattern = f"%{escape_like(q)}%"

    after_id = decode_user_cursor(cursor) if cursor else None
    if cursor and after_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")

    where = [
        users.c.id != uid,
        users.c.nickname.like(pattern, escape="\\"),
        user_visibility_where(uid),
    ]
    if after_id is not None:
        where.append(users.c.id > after_id)

    stmt = (
        select(users.c.id, users.c.nickname, users.c.team_code, users.c.privacy)
        .where(and_(*where))
        .order_by(users.c.id.asc())
        .limit(limit + 1)
    )
    with engine().begin() as conn:
        rows = conn.execute(stmt).mappings().all()
        items = []
        next_cursor = None
        if len(rows) > limit:
            rows = list(rows[:limit])
            next_cursor = encode_user_cursor(int(rows[-1]["id"]))
        for r in rows:
            rel = compute_relation(conn, uid, int(r["id"]))
            items.append(project_user_minimal(r, rel))
    return {"items": items, "next_cursor": next_cursor}


@router.get("/users/{user_id}")
def get_user(user_id: int, uid: int = Depends(require_user)):
    if user_id < 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    with engine().begin() as conn:
        row = _visible_user_or_404(conn, uid, user_id)
        rel = compute_relation(conn, uid, int(row["id"]))
    return project_user_minimal(row, rel)


# ---- follows ---------------------------------------------------------------

@router.put("/follows/{user_id}")
def follow_user(user_id: int, uid: int = Depends(require_user)):
    if user_id == uid:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "자기 자신을 팔로우할 수 없습니다.")
    with engine().begin() as conn:
        # Target must be visible under the single policy (also hides blocked).
        row = _visible_user_or_404(conn, uid, user_id)
        # Atomic conditional insert: refuse if a block exists in either
        # direction AT THE MOMENT THE WRITE LOCK IS HELD. This closes the
        # read-then-write race against a concurrent /blocks write — a
        # non-conditional INSERT after a SELECT would leave a dangling follow
        # that unblock would silently revive. INSERT OR IGNORE collapses the
        # duplicate-follow idempotency case onto the same path.
        conn.execute(text(
            "INSERT OR IGNORE INTO follows "
            "(follower_id, followee_id, created_at) "
            "SELECT :a, :b, :t WHERE NOT EXISTS ("
            "  SELECT 1 FROM blocks WHERE "
            "    (blocker_id = :a AND blocked_id = :b) OR "
            "    (blocker_id = :b AND blocked_id = :a))"
        ), {"a": uid, "b": user_id, "t": datetime.utcnow()})
        # If a block landed concurrently, surface a 404 instead of claiming a
        # successful follow (the row we SELECTed earlier is no longer visible).
        blocked = conn.execute(select(literal(1)).where(or_(
            and_(blocks.c.blocker_id == uid, blocks.c.blocked_id == user_id),
            and_(blocks.c.blocker_id == user_id, blocks.c.blocked_id == uid),
        ))).first()
        if blocked:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
        rel = compute_relation(conn, uid, int(row["id"]))
    return project_user_minimal(row, rel)


@router.delete("/follows/{user_id}", status_code=204)
def unfollow_user(user_id: int, uid: int = Depends(require_user)):
    if user_id == uid:
        return None
    with engine().begin() as conn:
        conn.execute(delete(follows).where(and_(
            follows.c.follower_id == uid,
            follows.c.followee_id == user_id,
        )))
    return None


# ---- connections (my friends / following / followers) ---------------------

@router.get("/connections")
def list_connections(
    kind: str = Query(...),
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    if kind not in {"friends", "following", "followers"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "kind는 friends|following|followers")
    limit = clamp_limit(limit)
    after_id = decode_user_cursor(cursor) if cursor else None
    if cursor and after_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")

    other = users.c.id
    if kind == "followers":
        base = follows_exists(other, literal(uid))
    elif kind == "following":
        base = follows_exists(literal(uid), other)
    else:  # friends = mutual
        base = and_(
            follows_exists(literal(uid), other),
            follows_exists(other, literal(uid)),
        )

    where = [
        users.c.id != uid,
        base,
        ~blocked_either_direction(uid, other),
    ]
    if after_id is not None:
        where.append(users.c.id > after_id)

    stmt = (
        select(users.c.id, users.c.nickname, users.c.team_code, users.c.privacy)
        .where(and_(*where))
        .order_by(users.c.id.asc())
        .limit(limit + 1)
    )
    with engine().begin() as conn:
        rows = conn.execute(stmt).mappings().all()
        next_cursor = None
        if len(rows) > limit:
            rows = list(rows[:limit])
            next_cursor = encode_user_cursor(int(rows[-1]["id"]))
        items = [project_user_minimal(r, compute_relation(conn, uid, int(r["id"])))
                 for r in rows]
    return {"items": items, "next_cursor": next_cursor}


# ---- feed ------------------------------------------------------------------

def _feed_base_select():
    return (
        select(
            attendances.c.id.label("att_id"),
            attendances.c.created_at.label("att_created_at"),
            attendances.c.user_id.label("author_id"),
            attendances.c.cheer_team,
            attendances.c.seat,
            attendances.c.seat_private,
            attendances.c.memo,
            attendances.c.privacy,
            attendances.c.verification,
            users.c.nickname.label("author_nickname"),
            users.c.team_code.label("author_team_code"),
            users.c.privacy.label("author_privacy"),
            games.c.id.label("game_id"),
            games.c.game_date,
            games.c.home_team,
            games.c.away_team,
            games.c.home_score,
            games.c.away_score,
            games.c.status,
            games.c.stadium_id,
            games.c.doubleheader_no,
        )
        .select_from(
            attendances
            .join(users, users.c.id == attendances.c.user_id)
            .join(games, games.c.id == attendances.c.game_id)
        )
    )


@router.get("/feed")
def feed(
    scope: str = Query(default="friends"),
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    # 1차 배포 정책: 나와 연결된 사람(맞팔/팔로잉)의 기록만 본다. 전체 공개 피드 없음.
    if scope not in {"friends", "following"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "scope는 friends|following")
    limit = clamp_limit(limit)
    decoded = decode_feed_cursor(cursor) if cursor else None
    if cursor and decoded is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")

    author = users.c.id
    is_self = author == uid
    # scope filter — always include self per contract.
    if scope == "friends":
        scope_where = or_(is_self, mutual_follow(uid, author))
    else:
        scope_where = or_(is_self, follows_exists(literal(uid), author))

    where = [
        scope_where,
        record_visibility_where(uid),
    ]
    if decoded is not None:
        cur_iso, cur_id = decoded
        try:
            cur_dt = datetime.fromisoformat(cur_iso)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "cursor가 올바르지 않습니다.")
        where.append(or_(
            attendances.c.created_at < cur_dt,
            and_(attendances.c.created_at == cur_dt,
                 attendances.c.id < cur_id),
        ))

    stmt = (
        _feed_base_select()
        .where(and_(*where))
        .order_by(attendances.c.created_at.desc(), attendances.c.id.desc())
        .limit(limit + 1)
    )
    with engine().begin() as conn:
        rows = conn.execute(stmt).mappings().all()
    next_cursor = None
    if len(rows) > limit:
        rows = list(rows[:limit])
        last = rows[-1]
        next_cursor = encode_feed_cursor(
            last["att_created_at"].isoformat(), int(last["att_id"]))
    items = [project_feed_item(r, uid, int(r["author_id"])) for r in rows]
    return {"items": items, "next_cursor": next_cursor}


@router.get("/users/{user_id}/attendances")
def user_attendances(
    user_id: int,
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    if user_id < 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    limit = clamp_limit(limit)
    decoded = decode_feed_cursor(cursor) if cursor else None
    if cursor and decoded is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")
    with engine().begin() as conn:
        # If the user itself is not visible, 404 (do not leak via empty list).
        _visible_user_or_404(conn, uid, user_id)
        where = [
            attendances.c.user_id == user_id,
            record_visibility_where(uid),
        ]
        if decoded is not None:
            cur_iso, cur_id = decoded
            try:
                cur_dt = datetime.fromisoformat(cur_iso)
            except ValueError:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                    "cursor가 올바르지 않습니다.")
            where.append(or_(
                attendances.c.created_at < cur_dt,
                and_(attendances.c.created_at == cur_dt,
                     attendances.c.id < cur_id),
            ))
        stmt = (
            _feed_base_select()
            .where(and_(*where))
            .order_by(attendances.c.created_at.desc(), attendances.c.id.desc())
            .limit(limit + 1)
        )
        rows = conn.execute(stmt).mappings().all()
    next_cursor = None
    if len(rows) > limit:
        rows = list(rows[:limit])
        last = rows[-1]
        next_cursor = encode_feed_cursor(
            last["att_created_at"].isoformat(), int(last["att_id"]))
    items = [project_feed_item(r, uid, int(r["author_id"])) for r in rows]
    return {"items": items, "next_cursor": next_cursor}


@router.get("/attendances/{attendance_id}")
def attendance_detail(attendance_id: int, uid: int = Depends(require_user)):
    if attendance_id < 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    with engine().begin() as conn:
        stmt = (
            _feed_base_select()
            .where(and_(
                attendances.c.id == attendance_id,
                record_visibility_where(uid),
            ))
            .limit(1)
        )
        row = conn.execute(stmt).mappings().first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return project_feed_item(row, uid, int(row["author_id"]))


# ---- following winrate ---------------------------------------------------------

FOLLOWING_STATS_MAX = 200


def _visible_stats(conn, uid: int, ids: list[int]) -> dict[int, dict]:
    """Per-author final-game aggregates using ONLY records ``uid`` may see."""
    from .utils import game_result_for

    agg = {i: {"w": 0, "l": 0, "d": 0, "v": 0, "stadiums": set()} for i in ids}
    if not ids:
        return agg
    rows = conn.execute(
        select(attendances.c.user_id, attendances.c.cheer_team,
               games.c.home_team, games.c.away_team, games.c.home_score,
               games.c.away_score, games.c.status, games.c.stadium_id)
        .select_from(
            attendances
            .join(users, users.c.id == attendances.c.user_id)
            .join(games, games.c.id == attendances.c.game_id))
        .where(and_(
            attendances.c.user_id.in_(ids),
            games.c.status == "final",
            record_visibility_where(uid),
        ))
    ).all()
    for author, cheer, home, away, hs, as_, stt, sid in rows:
        a = agg[int(author)]
        a["v"] += 1
        a["stadiums"].add(sid)
        r = game_result_for(cheer, home, away, hs, as_, stt)
        if r == "W": a["w"] += 1
        elif r == "L": a["l"] += 1
        elif r == "D": a["d"] += 1
    return agg


def _stats_fields(a: dict) -> dict:
    from .utils import winrate

    pct, n = winrate(a["w"], a["l"])
    return {"visible_games": a["v"], "wins": a["w"], "losses": a["l"],
            "draws": a["d"], "winrate_pct": pct, "winrate_n": n,
            "winrate": (a["w"] / n) if n else None,
            "stadiums": len(a["stadiums"])}


def _following_people(conn, uid: int):
    return conn.execute(
        select(users.c.id, users.c.nickname, users.c.team_code, users.c.privacy)
        .where(and_(
            follows_exists(literal(uid), users.c.id),
            users.c.id != uid,
            user_visibility_where(uid),
        ))
        .order_by(users.c.id.asc())
        .limit(FOLLOWING_STATS_MAX)
    ).mappings().all()


def _winrate_key(i: dict):
    return (i["winrate"] is None, -(i["winrate"] or 0), -i["winrate_n"], i["id"])


@router.get("/following/stats")
def following_stats(uid: int = Depends(require_user)):
    """직관 승률 of people I follow, computed ONLY from records I may see.

    A friend's private records (or friends-only records when we are not mutual)
    never contribute, so the number cannot leak hidden attendance.
    """
    with engine().begin() as conn:
        people = _following_people(conn, uid)
        agg = _visible_stats(conn, uid, [int(p["id"]) for p in people])
        items = [{**project_user_minimal(p, compute_relation(conn, uid, int(p["id"]))),
                  **_stats_fields(agg[int(p["id"])])} for p in people]
    items.sort(key=_winrate_key)
    return {"items": items,
            "note": "내가 볼 수 있는 공개범위의 종료 경기 기록만으로 계산합니다."}


_RANK_METRICS = {"winrate", "count", "stadiums"}


@router.get("/rankings/friends")
def friend_rankings(metric: str = Query(default="winrate"),
                    uid: int = Depends(require_user)):
    """친구 랭킹: 나 + 내가 팔로우한 사람. 실제 기록(보이는 범위)만 사용, 샘플 없음."""
    if metric not in _RANK_METRICS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "metric은 winrate|count|stadiums")
    with engine().begin() as conn:
        me = _load_user_row(conn, uid)
        people = [me] + list(_following_people(conn, uid))
        agg = _visible_stats(conn, uid, [int(p["id"]) for p in people])
        items = []
        for p in people:
            pid = int(p["id"])
            rel = compute_relation(conn, uid, pid)
            items.append({**project_user_minimal(p, rel), **_stats_fields(agg[pid]),
                          "me": pid == uid})
    if metric == "winrate":
        items.sort(key=_winrate_key)
        value = lambda i: i["winrate_pct"]  # noqa: E731
    elif metric == "count":
        items.sort(key=lambda i: (-i["visible_games"], i["id"]))
        value = lambda i: f"{i['visible_games']}경기"  # noqa: E731
    else:
        items.sort(key=lambda i: (-i["stadiums"], -i["visible_games"], i["id"]))
        value = lambda i: f"{i['stadiums']}곳"  # noqa: E731
    prev, rank = None, 0
    for idx, i in enumerate(items):
        key = (i["winrate"], i["winrate_n"]) if metric == "winrate" else (
            i["visible_games"] if metric == "count" else i["stadiums"])
        if key != prev:
            rank = idx + 1
            prev = key
        i["rank"] = rank
        i["value"] = value(i)
    return {"metric": metric, "items": items,
            "note": "나와 내가 팔로우한 친구만, 내가 볼 수 있는 종료 경기 기록으로 계산합니다."}


# ---- record search -----------------------------------------------------------

_SEARCH_SCOPES = {"me", "friends", "following"}
_SEARCH_RESULTS = {"W", "L", "D"}
_CODE_MAX = 16
_GAME_ID_MAX = 48


def _valid_iso_date(raw: Optional[str], field: str) -> Optional[str]:
    if raw is None or raw == "":
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"{field}는 YYYY-MM-DD 형식이어야 합니다.")


def _valid_code(raw: Optional[str], field: str, max_len: int = _CODE_MAX) -> Optional[str]:
    if raw is None:
        return None
    raw = raw.strip()
    if raw == "":
        return None
    if len(raw) > max_len:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"{field} 값이 너무 깁니다.")
    return raw


def _result_where(result: str):
    """SQL mirror of utils.game_result_for for the cheer team."""
    hs, as_ = games.c.home_score, games.c.away_score
    cheer = attendances.c.cheer_team
    decided = and_(
        games.c.status == "final",
        hs.isnot(None), as_.isnot(None),
        or_(cheer == games.c.home_team, cheer == games.c.away_team),
    )
    if result == "D":
        return and_(decided, hs == as_)
    cheer_home = cheer == games.c.home_team
    cheer_away = cheer == games.c.away_team
    win = or_(and_(cheer_home, hs > as_), and_(cheer_away, as_ > hs))
    lose = or_(and_(cheer_home, hs < as_), and_(cheer_away, as_ < hs))
    return and_(decided, win if result == "W" else lose)


@router.get("/records/search")
def search_records(
    scope: str = Query(default="following"),
    author_id: Optional[int] = Query(default=None),
    team: Optional[str] = Query(default=None),
    cheer_team: Optional[str] = Query(default=None),
    stadium_id: Optional[str] = Query(default=None),
    game_id: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    result: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    """Search my records and other people's records I am allowed to see.

    The single visibility policy (record_visibility_where) is applied in SQL
    before LIMIT, so filters can only narrow what the feed already exposes.
    """
    if scope not in _SEARCH_SCOPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "scope는 me|friends|following")
    team = _valid_code(team, "team")
    cheer_team = _valid_code(cheer_team, "cheer_team")
    stadium_id = _valid_code(stadium_id, "stadium_id")
    game_id = _valid_code(game_id, "game_id", _GAME_ID_MAX)
    d_from = _valid_iso_date(date_from, "date_from")
    d_to = _valid_iso_date(date_to, "date_to")
    if d_from and d_to and d_from > d_to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "date_from이 date_to보다 늦습니다.")
    if result is not None and result != "":
        result = result.upper()
        if result not in _SEARCH_RESULTS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "result는 W|L|D")
    else:
        result = None
    if q is not None:
        q = q.strip()
        if q == "":
            q = None
        elif len(q) < MIN_SEARCH_Q:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"검색어는 최소 {MIN_SEARCH_Q}자 이상입니다.")
        elif len(q) > MAX_SEARCH_Q:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "검색어가 너무 깁니다.")
    limit = clamp_limit(limit)
    decoded = decode_feed_cursor(cursor) if cursor else None
    if cursor and decoded is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")

    author = users.c.id
    is_self = author == uid
    if scope == "me":
        scope_where = is_self
    elif scope == "friends":
        scope_where = or_(is_self, mutual_follow(uid, author))
    else:  # following: 내가 팔로우한 사람 + 나
        scope_where = or_(is_self, follows_exists(literal(uid), author))

    where = [scope_where, record_visibility_where(uid)]
    if team:
        where.append(or_(games.c.home_team == team, games.c.away_team == team))
    if cheer_team:
        where.append(attendances.c.cheer_team == cheer_team)
    if stadium_id:
        where.append(games.c.stadium_id == stadium_id)
    if game_id:
        where.append(games.c.id == game_id)
    if d_from:
        where.append(games.c.game_date >= d_from)
    if d_to:
        where.append(games.c.game_date <= d_to)
    if result:
        where.append(_result_where(result))
    if q:
        where.append(attendances.c.memo.like(f"%{escape_like(q)}%", escape="\\"))
    if decoded is not None:
        cur_iso, cur_id = decoded
        try:
            cur_dt = datetime.fromisoformat(cur_iso)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "cursor가 올바르지 않습니다.")
        where.append(or_(
            attendances.c.created_at < cur_dt,
            and_(attendances.c.created_at == cur_dt,
                 attendances.c.id < cur_id),
        ))

    with engine().begin() as conn:
        if author_id is not None:
            if author_id < 1:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
            # Hidden/blocked/private authors → 404, never an empty-list oracle.
            _visible_user_or_404(conn, uid, author_id)
            where.append(attendances.c.user_id == author_id)
        stmt = (
            _feed_base_select()
            .where(and_(*where))
            .order_by(attendances.c.created_at.desc(), attendances.c.id.desc())
            .limit(limit + 1)
        )
        rows = conn.execute(stmt).mappings().all()
    next_cursor = None
    if len(rows) > limit:
        rows = list(rows[:limit])
        last = rows[-1]
        next_cursor = encode_feed_cursor(
            last["att_created_at"].isoformat(), int(last["att_id"]))
    items = [project_feed_item(r, uid, int(r["author_id"])) for r in rows]
    return {"items": items, "next_cursor": next_cursor}


# ---- blocks ---------------------------------------------------------------

@router.get("/blocks")
def list_blocks(
    limit: int = Query(default=DEFAULT_LIMIT),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    limit = clamp_limit(limit)
    after_id = decode_user_cursor(cursor) if cursor else None
    if cursor and after_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "cursor가 올바르지 않습니다.")
    where = [
        blocks.c.blocker_id == uid,
        blocks.c.blocked_id == users.c.id,
    ]
    if after_id is not None:
        where.append(users.c.id > after_id)
    stmt = (
        select(users.c.id, users.c.nickname, users.c.team_code)
        .select_from(blocks.join(users, users.c.id == blocks.c.blocked_id))
        .where(and_(*where))
        .order_by(users.c.id.asc())
        .limit(limit + 1)
    )
    with engine().begin() as conn:
        rows = conn.execute(stmt).mappings().all()
    next_cursor = None
    if len(rows) > limit:
        rows = list(rows[:limit])
        next_cursor = encode_user_cursor(int(rows[-1]["id"]))
    items = [{"id": int(r["id"]), "nickname": r["nickname"],
              "team_code": r["team_code"]} for r in rows]
    return {"items": items, "next_cursor": next_cursor}


@router.put("/blocks/{user_id}")
def block_user(user_id: int, uid: int = Depends(require_user)):
    if user_id == uid:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "자기 자신을 차단할 수 없습니다.")
    with engine().begin() as conn:
        target = _load_user_row(conn, user_id)
        if not target:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
        # Remove any existing follow in either direction (both relationships
        # are torn down atomically with the block insert).
        conn.execute(delete(follows).where(or_(
            and_(follows.c.follower_id == uid, follows.c.followee_id == user_id),
            and_(follows.c.follower_id == user_id, follows.c.followee_id == uid),
        )))
        try:
            conn.execute(insert(blocks).values(
                blocker_id=uid, blocked_id=user_id, created_at=datetime.utcnow(),
            ))
        except IntegrityError:
            pass  # already blocked — idempotent
    return {"ok": True}


@router.delete("/blocks/{user_id}", status_code=204)
def unblock_user(user_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        conn.execute(delete(blocks).where(and_(
            blocks.c.blocker_id == uid,
            blocks.c.blocked_id == user_id,
        )))
    return None


# ---- reports --------------------------------------------------------------

@router.post("/reports", status_code=201)
def create_report(body: ReportIn, uid: int = Depends(require_user)):
    if body.target_type not in VALID_REPORT_TARGETS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "target_type은 user|attendance")
    if body.reason not in VALID_REPORT_REASONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "reason이 올바르지 않습니다.")
    if body.detail is not None and len(body.detail) > REPORT_DETAIL_MAX:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"detail은 {REPORT_DETAIL_MAX}자 이하")

    with engine().begin() as conn:
        # Target must exist AND be visible to the reporter under the single
        # visibility policy. We do NOT allow reporting invisible targets so a
        # reporter cannot confirm existence of a blocked/private user or
        # record. (A blocked user cannot still submit a report via this path.)
        if body.target_type == "user":
            if body.target_id == uid:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                    "자기 자신을 신고할 수 없습니다.")
            _visible_user_or_404(conn, uid, body.target_id)
        else:
            row = conn.execute(
                _feed_base_select()
                .where(and_(
                    attendances.c.id == body.target_id,
                    record_visibility_where(uid),
                ))
                .limit(1)
            ).first()
            if not row:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)

        # Simple dedupe: same reporter + same target returns the existing row
        # (status remains 'received'). The admin pipeline does not exist yet,
        # so repeated submits would otherwise accumulate noise.
        existing = conn.execute(select(reports.c.id).where(and_(
            reports.c.reporter_id == uid,
            reports.c.target_type == body.target_type,
            reports.c.target_id == body.target_id,
        ))).first()
        if existing:
            rid = int(existing[0])
        else:
            rid = conn.execute(insert(reports).values(
                reporter_id=uid, target_type=body.target_type,
                target_id=body.target_id, reason=body.reason,
                detail=body.detail, status="received",
                created_at=datetime.utcnow(),
            )).inserted_primary_key[0]
    return {"id": int(rid), "status": "received"}


__all__ = ["router"]
