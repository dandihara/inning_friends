"""/v1/crews/* and /v1/crew-invites/* — crew MVP (F1-09).

Contract: docs/crew-contract.md. Auth: app.auth.require_user (cookie + CSRF +
strict Origin on writes, bearer only in DEMO_MODE). The acting user id comes
only from the session; bodies use ``extra='forbid'``.

Non-members get 404 for every crew-scoped read/write (existence is not
leaked). Chat (F1-10) is intentionally NOT part of this router.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, delete, func, insert, or_, select, update

from .auth import require_user
from .crew import (
    CREW_SEASON, INVITE_ACCEPTED, INVITE_CANCELED, INVITE_DECLINED,
    INVITE_PENDING, MAX_CREWS_PER_USER, MAX_MEMBERS,
    MAX_PENDING_INVITES_PER_CREW, MIN_ACTIVE_MEMBERS, ROLE_MEMBER, ROLE_OWNER,
    SQL_CREATE_INVITE, SQL_JOIN_VIA_INVITE, VALID_METRICS, WINRATE_MIN_GAMES,
    crew_invites, crew_members, crew_status, crews, normalize_crew_name,
)
from .db import attendances, blocks, engine, games, users
from .social import blocked_either_direction, record_visibility_where
from .utils import game_result_for, valid_month


router = APIRouter(tags=["crews"])

NOT_FOUND = "크루를 찾을 수 없습니다."
INVITE_NOT_FOUND = "초대를 찾을 수 없습니다."


def _now() -> datetime:
    return datetime.utcnow()


# ---- bodies -----------------------------------------------------------------

class CrewCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)


class CrewRenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)


class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(ge=1)


class OwnerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(ge=1)


# ---- helpers ------------------------------------------------------------------

def _membership(conn, crew_id: int, uid: int):
    """Return (crew_row, role) for a live crew the user belongs to, else 404."""
    row = conn.execute(
        select(crews.c.id, crews.c.name, crews.c.owner_id, crews.c.created_at,
               crew_members.c.role)
        .select_from(crews.join(crew_members, and_(
            crew_members.c.crew_id == crews.c.id,
            crew_members.c.user_id == uid)))
        .where(crews.c.id == crew_id, crews.c.dissolved_at.is_(None))
    ).mappings().first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return row


def _member_count(conn, crew_id: int) -> int:
    return int(conn.execute(
        select(func.count()).select_from(crew_members)
        .where(crew_members.c.crew_id == crew_id)
    ).scalar_one())


def _crew_summary(conn, crew_row, uid: int) -> dict:
    n = _member_count(conn, int(crew_row["id"]))
    return {
        "id": int(crew_row["id"]),
        "name": crew_row["name"],
        "owner_id": int(crew_row["owner_id"]),
        "my_role": crew_row["role"],
        "member_count": n,
        "max_members": MAX_MEMBERS,
        "min_active_members": MIN_ACTIVE_MEMBERS,
        "status": crew_status(n),
        "created_at": crew_row["created_at"].isoformat(),
    }


def _crew_detail(conn, crew_row, uid: int) -> dict:
    out = _crew_summary(conn, crew_row, uid)
    rows = conn.execute(
        select(users.c.id, users.c.nickname, users.c.team_code,
               crew_members.c.role, crew_members.c.joined_at,
               blocked_either_direction(uid, users.c.id).label("blocked"))
        .select_from(crew_members.join(users, users.c.id == crew_members.c.user_id))
        .where(crew_members.c.crew_id == crew_row["id"])
        .order_by(crew_members.c.joined_at.asc(), users.c.id.asc())
    ).mappings().all()
    out["members"] = [{
        "id": int(r["id"]),
        "nickname": r["nickname"],
        "team_code": r["team_code"],
        "role": r["role"],
        "joined_at": r["joined_at"].isoformat(),
        # Block does not eject (proposal F1-11 hides content instead); the
        # client uses this flag to hide that member's content for the viewer.
        "blocked": bool(r["blocked"]) and int(r["id"]) != uid,
    } for r in rows]
    return out


def _invite_projection(conn, inv) -> dict:
    crew = conn.execute(select(crews.c.id, crews.c.name)
                        .where(crews.c.id == inv["crew_id"])).mappings().first()
    inviter = conn.execute(select(users.c.id, users.c.nickname, users.c.team_code)
                           .where(users.c.id == inv["inviter_id"])).mappings().first()
    invitee = conn.execute(select(users.c.id, users.c.nickname, users.c.team_code)
                           .where(users.c.id == inv["invitee_id"])).mappings().first()
    return {
        "id": int(inv["id"]),
        "status": inv["status"],
        "created_at": inv["created_at"].isoformat(),
        "crew": {"id": int(crew["id"]), "name": crew["name"],
                 "member_count": _member_count(conn, int(crew["id"]))},
        "inviter": dict(inviter) if inviter else None,
        "invitee": dict(invitee) if invitee else None,
    }


def _dissolve(conn, crew_id: int) -> None:
    now = _now()
    conn.execute(update(crews).where(crews.c.id == crew_id,
                                     crews.c.dissolved_at.is_(None))
                 .values(dissolved_at=now))
    conn.execute(delete(crew_members).where(crew_members.c.crew_id == crew_id))
    conn.execute(update(crew_invites).where(
        crew_invites.c.crew_id == crew_id,
        crew_invites.c.status == INVITE_PENDING,
    ).values(status=INVITE_CANCELED, responded_at=now))


def _cancel_pending_from(conn, crew_id: int, inviter_id: int) -> None:
    """When a member leaves/is removed, their outstanding invites die too
    (the join guard would refuse them anyway; this keeps lists honest)."""
    conn.execute(update(crew_invites).where(
        crew_invites.c.crew_id == crew_id,
        crew_invites.c.inviter_id == inviter_id,
        crew_invites.c.status == INVITE_PENDING,
    ).values(status=INVITE_CANCELED, responded_at=_now()))


# ---- crews ----------------------------------------------------------------------

@router.post("/v1/crews", status_code=201)
def create_crew(body: CrewCreateIn, uid: int = Depends(require_user)):
    name = normalize_crew_name(body.name)
    if name is None:
        raise HTTPException(422, "크루 이름은 2~20자, 제어문자 없이 입력하세요.")
    with engine().begin() as conn:
        mine = int(conn.execute(select(func.count()).select_from(crew_members)
                                .where(crew_members.c.user_id == uid)).scalar_one())
        if mine >= MAX_CREWS_PER_USER:
            raise HTTPException(409, f"크루는 최대 {MAX_CREWS_PER_USER}개까지 참여할 수 있습니다.")
        now = _now()
        crew_id = conn.execute(insert(crews).values(
            name=name, owner_id=uid, created_at=now)).inserted_primary_key[0]
        conn.execute(insert(crew_members).values(
            crew_id=crew_id, user_id=uid, role=ROLE_OWNER, joined_at=now))
        row = _membership(conn, int(crew_id), uid)
        return _crew_detail(conn, row, uid)


@router.get("/v1/crews")
def list_my_crews(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        rows = conn.execute(
            select(crews.c.id, crews.c.name, crews.c.owner_id, crews.c.created_at,
                   crew_members.c.role)
            .select_from(crews.join(crew_members, crew_members.c.crew_id == crews.c.id))
            .where(crew_members.c.user_id == uid, crews.c.dissolved_at.is_(None))
            .order_by(crews.c.id.asc())
        ).mappings().all()
        return {"items": [_crew_summary(conn, r, uid) for r in rows],
                "next_cursor": None}


@router.get("/v1/crews/{crew_id}")
def get_crew(crew_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        return _crew_detail(conn, _membership(conn, crew_id, uid), uid)


@router.patch("/v1/crews/{crew_id}")
def rename_crew(crew_id: int, body: CrewRenameIn, uid: int = Depends(require_user)):
    name = normalize_crew_name(body.name)
    if name is None:
        raise HTTPException(422, "크루 이름은 2~20자, 제어문자 없이 입력하세요.")
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        if row["role"] != ROLE_OWNER:
            raise HTTPException(403, "크루장만 이름을 바꿀 수 있습니다.")
        conn.execute(update(crews).where(crews.c.id == crew_id).values(name=name))
        return _crew_detail(conn, _membership(conn, crew_id, uid), uid)


@router.delete("/v1/crews/{crew_id}", status_code=204)
def dissolve_crew(crew_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        if row["role"] != ROLE_OWNER:
            raise HTTPException(403, "크루장만 해산할 수 있습니다.")
        _dissolve(conn, crew_id)
    return None


@router.put("/v1/crews/{crew_id}/owner")
def transfer_owner(crew_id: int, body: OwnerIn, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        if row["role"] != ROLE_OWNER:
            raise HTTPException(403, "크루장만 위임할 수 있습니다.")
        if body.user_id == uid:
            raise HTTPException(422, "이미 크루장입니다.")
        target = conn.execute(select(crew_members.c.user_id).where(
            crew_members.c.crew_id == crew_id,
            crew_members.c.user_id == body.user_id)).first()
        if not target:
            raise HTTPException(404, "크루원이 아닙니다.")
        conn.execute(update(crew_members).where(
            crew_members.c.crew_id == crew_id, crew_members.c.user_id == uid
        ).values(role=ROLE_MEMBER))
        conn.execute(update(crew_members).where(
            crew_members.c.crew_id == crew_id, crew_members.c.user_id == body.user_id
        ).values(role=ROLE_OWNER))
        conn.execute(update(crews).where(crews.c.id == crew_id)
                     .values(owner_id=body.user_id))
        return _crew_detail(conn, _membership(conn, crew_id, uid), uid)


# ---- members ------------------------------------------------------------------

@router.delete("/v1/crews/{crew_id}/members/me", status_code=204)
def leave_crew(crew_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        n = _member_count(conn, crew_id)
        if row["role"] == ROLE_OWNER:
            if n > 1:
                raise HTTPException(409, "크루장은 위임 후 탈퇴하거나 크루를 해산하세요.")
            _dissolve(conn, crew_id)          # sole member leaving → dissolve
            return None
        conn.execute(delete(crew_members).where(
            crew_members.c.crew_id == crew_id, crew_members.c.user_id == uid))
        _cancel_pending_from(conn, crew_id, uid)
    return None


@router.delete("/v1/crews/{crew_id}/members/{user_id}", status_code=204)
def remove_member(crew_id: int, user_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        if row["role"] != ROLE_OWNER:
            raise HTTPException(403, "크루장만 내보낼 수 있습니다.")
        if user_id == uid:
            raise HTTPException(422, "본인은 탈퇴 경로를 사용하세요.")
        res = conn.execute(delete(crew_members).where(
            crew_members.c.crew_id == crew_id, crew_members.c.user_id == user_id))
        if res.rowcount != 1:
            raise HTTPException(404, "크루원이 아닙니다.")
        _cancel_pending_from(conn, crew_id, user_id)
    return None


# ---- invites ------------------------------------------------------------------

@router.post("/v1/crews/{crew_id}/invites", status_code=201)
def invite(crew_id: int, body: InviteIn, uid: int = Depends(require_user)):
    target = body.user_id
    if target == uid:
        raise HTTPException(422, "자기 자신은 초대할 수 없습니다.")
    with engine().begin() as conn:
        _membership(conn, crew_id, uid)
        if _member_count(conn, crew_id) >= MAX_MEMBERS:
            raise HTTPException(409, f"크루 정원({MAX_MEMBERS}명)이 찼습니다.")
        already = conn.execute(select(crew_members.c.id).where(
            crew_members.c.crew_id == crew_id,
            crew_members.c.user_id == target)).first()
        if already:
            raise HTTPException(409, "이미 크루원입니다.")
        existing = conn.execute(select(crew_invites).where(
            crew_invites.c.crew_id == crew_id,
            crew_invites.c.invitee_id == target,
            crew_invites.c.status == INVITE_PENDING)).mappings().first()
        if existing:                         # idempotent
            return _invite_projection(conn, existing)
        res = conn.execute(SQL_CREATE_INVITE, {
            "c": crew_id, "i": uid, "u": target, "t": _now(),
            "max_pending": MAX_PENDING_INVITES_PER_CREW,
        })
        if res.rowcount != 1:
            # Generic: not a mutual friend / blocked with a member / unknown user
            # / pending cap. Do not reveal which (avoids block-status probing).
            raise HTTPException(404, "초대할 수 없는 사용자입니다. 맞팔 친구만 초대할 수 있습니다.")
        inv = conn.execute(select(crew_invites).where(
            crew_invites.c.crew_id == crew_id,
            crew_invites.c.invitee_id == target,
            crew_invites.c.status == INVITE_PENDING)).mappings().first()
        return _invite_projection(conn, inv)


@router.get("/v1/crews/{crew_id}/invites")
def crew_pending_invites(crew_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        _membership(conn, crew_id, uid)
        rows = conn.execute(select(crew_invites).where(
            crew_invites.c.crew_id == crew_id,
            crew_invites.c.status == INVITE_PENDING,
        ).order_by(crew_invites.c.id.asc())).mappings().all()
        return {"items": [_invite_projection(conn, r) for r in rows],
                "next_cursor": None}


@router.delete("/v1/crews/{crew_id}/invites/{invite_id}", status_code=204)
def cancel_invite(crew_id: int, invite_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = _membership(conn, crew_id, uid)
        inv = conn.execute(select(crew_invites).where(
            crew_invites.c.id == invite_id,
            crew_invites.c.crew_id == crew_id)).mappings().first()
        if not inv:
            raise HTTPException(404, INVITE_NOT_FOUND)
        if inv["inviter_id"] != uid and row["role"] != ROLE_OWNER:
            raise HTTPException(403, "초대한 사람이나 크루장만 취소할 수 있습니다.")
        conn.execute(update(crew_invites).where(
            crew_invites.c.id == invite_id,
            crew_invites.c.status == INVITE_PENDING,
        ).values(status=INVITE_CANCELED, responded_at=_now()))
    return None


@router.get("/v1/crew-invites")
def my_received_invites(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        rows = conn.execute(
            select(crew_invites)
            .select_from(crew_invites.join(crews, crews.c.id == crew_invites.c.crew_id))
            .where(crew_invites.c.invitee_id == uid,
                   crew_invites.c.status == INVITE_PENDING,
                   crews.c.dissolved_at.is_(None),
                   # hide invites from someone the viewer now blocks / is blocked by
                   ~blocked_either_direction(uid, crew_invites.c.inviter_id))
            .order_by(crew_invites.c.id.desc())
        ).mappings().all()
        return {"items": [_invite_projection(conn, r) for r in rows],
                "next_cursor": None}


def _load_my_pending_invite(conn, invite_id: int, uid: int):
    inv = conn.execute(select(crew_invites).where(
        crew_invites.c.id == invite_id,
        crew_invites.c.invitee_id == uid,
        crew_invites.c.status == INVITE_PENDING,
    )).mappings().first()
    if not inv:
        raise HTTPException(404, INVITE_NOT_FOUND)
    return inv


@router.post("/v1/crew-invites/{invite_id}/accept")
def accept_invite(invite_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        inv = _load_my_pending_invite(conn, invite_id, uid)
        # Claim the invite first (single-use, takes the write lock) …
        claimed = conn.execute(update(crew_invites).where(
            crew_invites.c.id == invite_id,
            crew_invites.c.status == INVITE_PENDING,
        ).values(status=INVITE_ACCEPTED, responded_at=_now()))
        if claimed.rowcount != 1:
            raise HTTPException(404, INVITE_NOT_FOUND)
        # … then join under every guard in ONE statement.
        res = conn.execute(SQL_JOIN_VIA_INVITE, {
            "c": inv["crew_id"], "u": uid, "i": inv["inviter_id"], "t": _now(),
            "max_members": MAX_MEMBERS, "max_crews": MAX_CREWS_PER_USER,
        })
        if res.rowcount != 1:
            reason = _join_failure_reason(conn, inv, uid)
            # Raising rolls the claim back, so the invite stays pending (e.g.
            # a seat may free up, or the friendship may be restored).
            raise HTTPException(409, reason)
        row = _membership(conn, int(inv["crew_id"]), uid)
        return _crew_detail(conn, row, uid)


def _join_failure_reason(conn, inv, uid: int) -> str:
    crew_id = int(inv["crew_id"])
    alive = conn.execute(select(crews.c.id).where(
        crews.c.id == crew_id, crews.c.dissolved_at.is_(None))).first()
    if not alive:
        return "해산된 크루입니다."
    if _member_count(conn, crew_id) >= MAX_MEMBERS:
        return f"크루 정원({MAX_MEMBERS}명)이 찼습니다."
    mine = int(conn.execute(select(func.count()).select_from(crew_members)
                            .where(crew_members.c.user_id == uid)).scalar_one())
    if mine >= MAX_CREWS_PER_USER:
        return f"크루는 최대 {MAX_CREWS_PER_USER}개까지 참여할 수 있습니다."
    # Remaining causes (inviter left, no longer mutual friends, block with a
    # member) are reported generically.
    return "더 이상 유효하지 않은 초대입니다."


@router.post("/v1/crew-invites/{invite_id}/decline", status_code=204)
def decline_invite(invite_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        _load_my_pending_invite(conn, invite_id, uid)
        conn.execute(update(crew_invites).where(
            crew_invites.c.id == invite_id,
            crew_invites.c.status == INVITE_PENDING,
        ).values(status=INVITE_DECLINED, responded_at=_now()))
    return None


# ---- rankings & calendar --------------------------------------------------------

def _visible_member_records(conn, crew_id: int, uid: int, month: Optional[str] = None):
    """Attendance rows of current crew members that THIS viewer may see under
    the single social visibility policy. Members blocked either way are
    excluded entirely (record_visibility_where already denies them)."""
    member_ids = select(crew_members.c.user_id).where(crew_members.c.crew_id == crew_id)
    where = [
        attendances.c.user_id.in_(member_ids),
        games.c.season == CREW_SEASON,
        record_visibility_where(uid),
    ]
    if month:
        where.append(games.c.game_date.like(f"{month}-%"))
    return conn.execute(
        select(attendances.c.id.label("att_id"), attendances.c.cheer_team,
               attendances.c.verification,
               users.c.id.label("user_id"), users.c.nickname, users.c.team_code,
               games.c.id.label("game_id"), games.c.game_date,
               games.c.doubleheader_no, games.c.home_team, games.c.away_team,
               games.c.home_score, games.c.away_score, games.c.status,
               games.c.stadium_id)
        .select_from(attendances
                     .join(users, users.c.id == attendances.c.user_id)
                     .join(games, games.c.id == attendances.c.game_id))
        .where(and_(*where))
        .order_by(games.c.game_date.asc(), games.c.doubleheader_no.asc(),
                  attendances.c.id.asc())
    ).mappings().all()


@router.get("/v1/crews/{crew_id}/rankings")
def crew_rankings(crew_id: int, metric: str = Query(default="count"),
                  uid: int = Depends(require_user)):
    if metric not in VALID_METRICS:
        raise HTTPException(422, "지원하지 않는 metric입니다.")
    with engine().begin() as conn:
        _membership(conn, crew_id, uid)
        members = conn.execute(
            select(users.c.id, users.c.nickname, users.c.team_code)
            .select_from(crew_members.join(users, users.c.id == crew_members.c.user_id))
            .where(crew_members.c.crew_id == crew_id,
                   or_(users.c.id == uid, ~blocked_either_direction(uid, users.c.id)))
        ).mappings().all()
        recs = _visible_member_records(conn, crew_id, uid)

    agg = {int(m["id"]): {"user": {"id": int(m["id"]), "nickname": m["nickname"],
                                   "team_code": m["team_code"]},
                          "games": 0, "wins": 0, "losses": 0, "draws": 0,
                          "stadiums": set()} for m in members}
    for r in recs:
        a = agg.get(int(r["user_id"]))
        if a is None or r["status"] != "final":
            continue
        a["games"] += 1
        a["stadiums"].add(r["stadium_id"])
        res = game_result_for(r["cheer_team"], r["home_team"], r["away_team"],
                              r["home_score"], r["away_score"], r["status"])
        if res == "W": a["wins"] += 1
        elif res == "L": a["losses"] += 1
        elif res == "D": a["draws"] += 1

    entries = []
    for a in agg.values():
        decided = a["wins"] + a["losses"]
        wr = round(a["wins"] / decided, 4) if decided else None
        qualified = a["games"] >= WINRATE_MIN_GAMES
        entries.append({
            "user": a["user"], "me": a["user"]["id"] == uid,
            "games": a["games"], "wins": a["wins"], "losses": a["losses"],
            "draws": a["draws"], "stadiums": len(a["stadiums"]),
            "win_rate": wr, "win_rate_qualified": qualified,
        })

    def key(e):
        if metric == "count":
            return (-e["games"], e["user"]["id"])
        if metric == "stadiums":
            return (-e["stadiums"], -e["games"], e["user"]["id"])
        return (-(e["win_rate"] or 0), -e["games"], e["user"]["id"])

    if metric == "winrate":
        ranked = sorted([e for e in entries if e["win_rate_qualified"]], key=key)
        unranked = sorted([e for e in entries if not e["win_rate_qualified"]],
                          key=lambda e: (-e["games"], e["user"]["id"]))
    else:
        ranked, unranked = sorted(entries, key=key), []
    for i, e in enumerate(ranked, 1):
        e["rank"] = i
    for e in unranked:
        e["rank"] = None
    return {
        "crew_id": crew_id, "metric": metric, "season": CREW_SEASON,
        "winrate_min_games": WINRATE_MIN_GAMES,
        "basis": "viewer_visible_records",
        "items": ranked + unranked,
    }


@router.get("/v1/crews/{crew_id}/calendar")
def crew_calendar(crew_id: int, month: str = Query(...),
                  uid: int = Depends(require_user)):
    if not valid_month(month):
        raise HTTPException(422, "month는 YYYY-MM 형식입니다.")
    with engine().begin() as conn:
        _membership(conn, crew_id, uid)
        recs = _visible_member_records(conn, crew_id, uid, month)

    by_game: dict[str, dict] = {}
    for r in recs:
        g = by_game.setdefault(r["game_id"], {
            "game": {"id": r["game_id"], "game_date": r["game_date"],
                     "doubleheader_no": int(r["doubleheader_no"]),
                     "home_team": r["home_team"], "away_team": r["away_team"],
                     "home_score": r["home_score"], "away_score": r["away_score"],
                     "status": r["status"], "stadium_id": r["stadium_id"]},
            "attendees": [],
        })
        g["attendees"].append({
            "user": {"id": int(r["user_id"]), "nickname": r["nickname"],
                     "team_code": r["team_code"]},
            "cheer_team": r["cheer_team"],
            "result": game_result_for(r["cheer_team"], r["home_team"], r["away_team"],
                                      r["home_score"], r["away_score"], r["status"]),
            "verification": r["verification"],
        })
    days: dict[str, list] = {}
    for g in by_game.values():
        verified = sum(1 for a in g["attendees"]
                       if a["verification"] in ("photo", "onsite"))
        g["verified_count"] = verified
        # F1-18 보조 표시: 같은 경기를 인증한 크루원 2명 이상. Counted only over
        # records the viewer can see; it is a hint, not a verification grade.
        g["crew_confirmed"] = verified >= 2
        days.setdefault(g["game"]["game_date"], []).append(g)
    return {
        "crew_id": crew_id, "month": month,
        "basis": "viewer_visible_records",
        "days": [{"date": d, "games": days[d]} for d in sorted(days)],
    }
