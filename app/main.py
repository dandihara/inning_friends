"""FastAPI 앱 엔트리. 정적 웹 + /v1 API 제공."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import os

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import and_, delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from .auth import demo_mode_enabled, issue_token, require_demo_mode, require_user
from .auth_routes import router as auth_router
from .social_routes import router as social_router
from .insights_routes import router as insights_router
from .crew_routes import router as crew_router
from .db import attendances, engine, games, init_db, stadiums, teams, users
from .schemas import AttendanceIn, AttendancePatch, SignupIn, TokenOut
from .seed import demo_user_id, seed_all
from .utils import (
    ALLOWED_SEASONS, MEMO_MAX, SEAT_MAX, VALID_PRIVACY, VALID_VERIFICATION,
    default_clock, game_result_for, is_min_age, valid_month, winrate,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"

app = FastAPI(title="가칭 이닝메이트 / INNINGMATE")
app.include_router(auth_router)
app.include_router(social_router)
app.include_router(insights_router)
# Preserve the separately prepared crew backend, but keep this friends-SNS
# milestone's deployed API surface limited until crew UI/review is complete.
if os.environ.get("FEATURE_CREWS", "false").lower() in {"1", "true", "yes"}:
    app.include_router(crew_router)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    # sentinel로 최초 1회만 attendance를 삽입한다. 사용자 삭제는 보존.
    seed_all(reset=False)


# ---- /v1 라우트 -------------------------------------------------------------

@app.post("/v1/auth/demo", response_model=TokenOut)
def auth_demo():
    require_demo_mode()
    uid = demo_user_id()
    if not uid:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "데모 사용자가 없습니다.")
    token = issue_token(uid)
    return TokenOut(token=token, user_id=uid, nickname="문득야구")


@app.post("/v1/auth/signup", response_model=TokenOut)
def auth_signup(body: SignupIn):
    """로컬 전용 가입. DEMO_MODE가 꺼지면 403. 운영 인증이 아니다."""
    require_demo_mode()
    try:
        birth = date.fromisoformat(body.birthdate)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "생년월일 형식이 올바르지 않습니다.")
    if birth.year < 1900 or birth > default_clock().date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "생년월일 범위가 올바르지 않습니다.")
    if not is_min_age(body.birthdate):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "만 14세 미만은 가입할 수 없습니다.")
    try:
        with engine().begin() as conn:
            tcode = conn.execute(select(teams.c.code).where(teams.c.code == body.team_code)).first()
            if not tcode:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "응원팀 코드가 올바르지 않습니다.")
            dup = conn.execute(select(users.c.id).where(users.c.nickname == body.nickname)).first()
            if dup:
                raise HTTPException(status.HTTP_409_CONFLICT, "이미 사용 중인 닉네임입니다.")
            uid = conn.execute(insert(users).values(
                nickname=body.nickname, birthdate=body.birthdate,
                team_code=body.team_code, privacy="friends",
                created_at=datetime.utcnow(),
            )).inserted_primary_key[0]
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 사용 중인 닉네임입니다.")
    token = issue_token(uid)
    return TokenOut(token=token, user_id=uid, nickname=body.nickname)


@app.get("/v1/me")
def my_profile(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = conn.execute(select(users).where(users.c.id == uid)).mappings().first()
    if not row:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    return {"id": row["id"], "nickname": row["nickname"],
            "team_code": row["team_code"], "privacy": row["privacy"],
            "birthdate": row["birthdate"]}


@app.patch("/v1/me")
def patch_profile(body: dict, uid: int = Depends(require_user)):
    allowed = {"privacy", "team_code"}
    bad = set(body.keys()) - allowed
    if bad:
        raise HTTPException(422, f"허용되지 않은 필드: {sorted(bad)}")
    values: dict = {}
    if "privacy" in body:
        if body["privacy"] not in VALID_PRIVACY:
            raise HTTPException(422, "공개범위 값이 올바르지 않습니다.")
        values["privacy"] = body["privacy"]
    if "team_code" in body:
        with engine().begin() as conn:
            t = conn.execute(select(teams.c.code).where(teams.c.code == body["team_code"])).first()
            if not t:
                raise HTTPException(422, "응원팀 코드가 올바르지 않습니다.")
        values["team_code"] = body["team_code"]
    if values:
        with engine().begin() as conn:
            conn.execute(update(users).where(users.c.id == uid).values(**values))
    return {"ok": True}


@app.get("/v1/teams")
def list_teams():
    with engine().begin() as conn:
        rows = conn.execute(select(teams.c.code, teams.c.name_ko, teams.c.color_hex)).all()
    return [{"code": r[0], "name": r[1], "color": r[2]} for r in rows]


@app.get("/v1/stadiums")
def list_stadiums():
    with engine().begin() as conn:
        rows = conn.execute(select(stadiums.c.id, stadiums.c.name_ko, stadiums.c.city)).all()
    return [{"id": r[0], "name": r[1], "city": r[2]} for r in rows]


@app.get("/v1/games")
def list_games(date_: str | None = Query(default=None, alias="date"),
               month: str | None = Query(default=None),
               source: str = Query(default="sample",
                                   description="sample(기본, 디자인/데모) | official | all"),
               game_type: str | None = Query(default=None,
                                             description="regular|postseason (옵션, 공식 데이터 세분화)")):
    """경기 목록.

    기본 `source=sample` 은 기존 데모 화면/캡처 기준을 보존한다. 공식 수집분은
    `source=official` 을 명시해야 보인다. `all` 은 둘을 섞되 응답에
    `source_type` 과 `is_sample` 이 포함되므로 조용한 혼합이 아니다.
    """
    if source not in {"sample", "official", "all"}:
        raise HTTPException(422, "source 는 sample|official|all 중 하나")
    where = []
    if date_:
        if len(date_) != 10 or date_[4] != "-" or date_[7] != "-":
            raise HTTPException(422, "date 포맷은 yyyy-mm-dd")
        where.append(games.c.game_date == date_)
    if month:
        if not valid_month(month):
            raise HTTPException(422, "month 포맷은 yyyy-mm")
        where.append(games.c.game_date.like(f"{month}-%"))
    if source == "sample":
        where.append(games.c.source_type == "sample")
    elif source == "official":
        where.append(games.c.source_type != "sample")
    if game_type is not None:
        if game_type not in {"regular", "postseason"}:
            raise HTTPException(422, "game_type 은 regular|postseason")
        where.append(games.c.game_type == game_type)
    stmt = select(games).order_by(games.c.game_date, games.c.doubleheader_no)
    if where:
        stmt = stmt.where(and_(*where))
    with engine().begin() as conn:
        rows = conn.execute(stmt).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        # 공식 데이터에서 원본 편성일을 알 수 없을 때 fallback(game_date)을
        # 확정 편성일로 노출하지 않는다. is_sample=0 이고 inferred=1 이면
        # source_original_date뿐 아니라 레거시 original_date 도 null 로 가린다.
        if not d.get("is_sample") and d.get("original_date_inferred"):
            d["source_original_date"] = None
            d["original_date"] = None
        else:
            d["source_original_date"] = d.get("original_date")
        # 더블헤더 번호가 원본응답이 아니라 위치/순번에서 추정됐는지 플래그.
        d["doubleheader_inferred"] = bool(d.get("doubleheader_inferred"))
        out.append(d)
    return out


def _assert_cheer_is_participant(conn, game_id: str, cheer_team: str):
    row = conn.execute(select(games).where(games.c.id == game_id)).mappings().first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "경기를 찾을 수 없습니다.")
    if row["season"] not in ALLOWED_SEASONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "허용된 시즌이 아닙니다.")
    if cheer_team not in (row["home_team"], row["away_team"]):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "응원팀이 참가팀이 아닙니다.")
    return row


@app.get("/v1/attendances")
def list_my_attendances(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        rows = conn.execute(
            select(attendances, games).select_from(
                attendances.join(games, attendances.c.game_id == games.c.id)
            ).where(attendances.c.user_id == uid).order_by(games.c.game_date)
        ).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        d["result"] = game_result_for(
            d["cheer_team"], d["home_team"], d["away_team"],
            d["home_score"], d["away_score"], d["status"],
        )
        out.append(d)
    return out


@app.post("/v1/attendances", status_code=201)
def create_attendance(body: AttendanceIn, uid: int = Depends(require_user)):
    if body.privacy not in VALID_PRIVACY:
        raise HTTPException(422, "공개범위 값이 올바르지 않습니다.")
    if body.memo and len(body.memo) > MEMO_MAX:
        raise HTTPException(422, f"메모는 {MEMO_MAX}자 이하여야 합니다.")
    if body.seat and len(body.seat) > SEAT_MAX:
        raise HTTPException(422, f"좌석은 {SEAT_MAX}자 이하여야 합니다.")
    try:
        with engine().begin() as conn:
            _assert_cheer_is_participant(conn, body.game_id, body.cheer_team)
            dup = conn.execute(select(attendances.c.id).where(and_(
                attendances.c.user_id == uid, attendances.c.game_id == body.game_id))
            ).first()
            if dup:
                raise HTTPException(409, "이미 등록된 경기입니다.")
            new_id = conn.execute(insert(attendances).values(
                user_id=uid, game_id=body.game_id, cheer_team=body.cheer_team,
                seat=body.seat, seat_private=int(body.seat_private),
                memo=body.memo, privacy=body.privacy, verification="none",
                created_at=datetime.utcnow(),
            )).inserted_primary_key[0]
    except IntegrityError:
        raise HTTPException(409, "이미 등록된 경기입니다.")
    return {"id": int(new_id)}


@app.patch("/v1/attendances/{att_id}")
def patch_attendance(att_id: int, body: AttendancePatch, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = conn.execute(select(attendances).where(attendances.c.id == att_id)).mappings().first()
        if not row:
            raise HTTPException(404, "기록을 찾을 수 없습니다.")
        if row["user_id"] != uid:
            raise HTTPException(403, "본인 기록만 수정할 수 있습니다.")
        values: dict = {}
        if body.privacy is not None:
            if body.privacy not in VALID_PRIVACY:
                raise HTTPException(422, "공개범위 값이 올바르지 않습니다.")
            values["privacy"] = body.privacy
        if body.memo is not None:
            if len(body.memo) > MEMO_MAX:
                raise HTTPException(422, f"메모는 {MEMO_MAX}자 이하여야 합니다.")
            values["memo"] = body.memo or None  # 빈 문자열은 지움
        if body.seat is not None:
            if len(body.seat) > SEAT_MAX:
                raise HTTPException(422, f"좌석은 {SEAT_MAX}자 이하여야 합니다.")
            values["seat"] = body.seat or None
        if body.seat_private is not None:
            values["seat_private"] = int(body.seat_private)
        if body.cheer_team is not None:
            _assert_cheer_is_participant(conn, row["game_id"], body.cheer_team)
            values["cheer_team"] = body.cheer_team
        if values:
            conn.execute(update(attendances).where(attendances.c.id == att_id).values(**values))
    return {"ok": True}


@app.delete("/v1/attendances/{att_id}", status_code=204)
def delete_attendance(att_id: int, uid: int = Depends(require_user)):
    with engine().begin() as conn:
        row = conn.execute(select(attendances.c.user_id).where(attendances.c.id == att_id)).first()
        if not row:
            raise HTTPException(404, "기록을 찾을 수 없습니다.")
        if int(row[0]) != uid:
            raise HTTPException(403, "본인 기록만 삭제할 수 있습니다.")
        conn.execute(delete(attendances).where(attendances.c.id == att_id))
    return None


@app.get("/v1/calendar")
def my_calendar(month: str = Query(..., description="yyyy-mm"),
                uid: int = Depends(require_user)):
    if not valid_month(month):
        raise HTTPException(422, "month 포맷은 yyyy-mm (연 2000-2100, 월 1-12)")
    with engine().begin() as conn:
        rows = conn.execute(
            select(attendances, games).select_from(
                attendances.join(games, attendances.c.game_id == games.c.id)
            ).where(and_(
                attendances.c.user_id == uid,
                games.c.game_date.like(f"{month}-%"),
            ))
        ).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        d["result"] = game_result_for(
            d["cheer_team"], d["home_team"], d["away_team"],
            d["home_score"], d["away_score"], d["status"],
        )
        out.append(d)
    return out


def _compute_stats(uid: int) -> dict:
    with engine().begin() as conn:
        rows = conn.execute(
            select(attendances.c.cheer_team, attendances.c.verification,
                   games.c.home_team, games.c.away_team,
                   games.c.home_score, games.c.away_score, games.c.status,
                   games.c.stadium_id).select_from(
                attendances.join(games, attendances.c.game_id == games.c.id)
            ).where(attendances.c.user_id == uid)
        ).all()
    w = l = d = total = 0
    verified_w = verified_l = 0
    stadium_ids: set[str] = set()
    for cheer, verif, home, away, hs, as_, stt, sid in rows:
        if stt != "final":
            continue
        total += 1
        stadium_ids.add(sid)
        r = game_result_for(cheer, home, away, hs, as_, stt)
        if r == "W":
            w += 1
            if verif in ("photo", "onsite"):
                verified_w += 1
        elif r == "L":
            l += 1
            if verif in ("photo", "onsite"):
                verified_l += 1
        elif r == "D": d += 1
    pct, n = winrate(w, l)
    level = 1
    for threshold, lvl in [(5, 2), (10, 3), (20, 4)]:
        if total >= threshold:
            level = lvl
    return {
        "total": total, "wins": w, "losses": l, "draws": d,
        "winrate_pct": pct, "winrate_n": n,
        "verified_wins": verified_w, "verified_losses": verified_l,
        "level": level, "stadium_count": len(stadium_ids),
        "stadium_ids": sorted(stadium_ids),
    }


@app.get("/v1/stats/me")
def my_stats(uid: int = Depends(require_user)):
    return _compute_stats(uid)


# 샘플 랭킹: 고정 가상 유저 데이터. 'sample': true로 명시.
# verified 하위 집계는 미리 계산된 샘플 값으로 제공 (실유저 비공개 통계 노출 금지).
_SAMPLE_USERS = [
    {"nickname": "덕아웃조교", "team": "LG", "wins": 11, "losses": 4, "draws": 0,
     "visits": 15, "stadiums": 6, "verified": True,
     "v_wins": 9, "v_losses": 4},
    {"nickname": "잠실러너",   "team": "두산", "wins": 9, "losses": 6, "draws": 1,
     "visits": 16, "stadiums": 5, "verified": True,
     "v_wins": 7, "v_losses": 5},
    {"nickname": "SSG마니아",  "team": "SSG", "wins": 7, "losses": 7, "draws": 0,
     "visits": 14, "stadiums": 4, "verified": False,
     "v_wins": 0, "v_losses": 0},
    {"nickname": "창원모임장", "team": "NC", "wins": 6, "losses": 3, "draws": 0,
     "visits": 9,  "stadiums": 3, "verified": True,
     "v_wins": 4, "v_losses": 2},   # 9경기 → 승률 자격 미달
    {"nickname": "사직응원단", "team": "롯데", "wins": 10, "losses": 5, "draws": 2,
     "visits": 17, "stadiums": 7, "verified": True,
     "v_wins": 8, "v_losses": 4},
    {"nickname": "라팍지기",   "team": "삼성", "wins": 8, "losses": 8, "draws": 1,
     "visits": 17, "stadiums": 6, "verified": True,
     "v_wins": 6, "v_losses": 6},
    {"nickname": "수원위즈",   "team": "KT", "wins": 12, "losses": 10, "draws": 0,
     "visits": 22, "stadiums": 8, "verified": False,
     "v_wins": 0, "v_losses": 0},
    {"nickname": "대전독수리", "team": "한화", "wins": 5, "losses": 7, "draws": 0,
     "visits": 12, "stadiums": 4, "verified": True,
     "v_wins": 4, "v_losses": 5},
    {"nickname": "고척팬",    "team": "키움", "wins": 9, "losses": 10, "draws": 1,
     "visits": 20, "stadiums": 5, "verified": True,
     "v_wins": 6, "v_losses": 7},
]

# 샘플 '친구' 관계: 문득야구가 친구 추가한 가상 유저 목록.
_SAMPLE_FRIENDS = {"덕아웃조교", "SSG마니아", "사직응원단"}


@app.get("/v1/rankings")
def rankings(scope: str = "all", metric: str = "winrate",
             verified_only: bool = False,
             uid: int = Depends(require_user)):
    """샘플(가상) 랭킹. 토큰 필요. 실제 다른 사용자의 비공개 통계는 포함되지 않는다.
    scope: all|friends|team, metric: winrate|count|stadiums."""
    if scope not in {"all", "friends", "team"}:
        raise HTTPException(422, "지원하지 않는 scope입니다.")
    if metric not in {"winrate", "count", "stadiums"}:
        raise HTTPException(422, "지원하지 않는 metric입니다.")

    # 요청 사용자의 실제 통계 (본인만 노출).
    mine_stats = _compute_stats(uid)
    with engine().begin() as conn:
        urow = conn.execute(select(users.c.nickname, users.c.team_code)
                            .where(users.c.id == uid)).first()
    my_nick = urow[0] if urow else "나"
    my_team = urow[1] if urow else "KIA"
    me = {
        "nickname": my_nick, "team": my_team,
        "wins": mine_stats["wins"], "losses": mine_stats["losses"],
        "draws": mine_stats["draws"], "visits": mine_stats["total"],
        "stadiums": mine_stats["stadium_count"], "verified": True,
        "v_wins": mine_stats["verified_wins"], "v_losses": mine_stats["verified_losses"],
        "me": True,
    }

    sample = [dict(e) for e in _SAMPLE_USERS]
    for e in sample:
        e["me"] = False

    # scope 필터
    if scope == "friends":
        pool = [e for e in sample if e["nickname"] in _SAMPLE_FRIENDS] + [me]
    elif scope == "team":
        pool = [e for e in sample if e["team"] == my_team] + [me]
    else:
        pool = sample + [me]

    # verified_only: 인증 승/패 하위 집계로 재계산 (fake bool 필터 아님)
    if verified_only:
        work = []
        for e in pool:
            if not e.get("verified"):
                continue
            vw = e.get("v_wins", 0); vl = e.get("v_losses", 0)
            if vw + vl == 0 and not e.get("me"):
                continue
            w2 = vw if not e.get("me") else e["wins"]  # 본인은 실제 인증 집계
            l2 = vl if not e.get("me") else e["losses"]
            vis2 = w2 + l2 + e.get("draws", 0)
            work.append({**e, "wins": w2, "losses": l2, "visits": vis2})
        pool = work

    def _decided(e): return e["wins"] + e["losses"]
    def _winrate(e):
        n = _decided(e)
        return 0.0 if n == 0 else e["wins"] / n

    if metric == "winrate":
        qualified = [e for e in pool if _decided(e) >= 10]
        qualified.sort(key=_winrate, reverse=True)
        out = [{**e, "value": round(_winrate(e) * 100, 1), "n": _decided(e)} for e in qualified]
    elif metric == "count":
        pool.sort(key=lambda e: e["visits"], reverse=True)
        out = [{**e, "value": e["visits"], "n": e["visits"]} for e in pool]
    else:  # stadiums
        pool.sort(key=lambda e: e.get("stadiums", 0), reverse=True)
        out = [{**e, "value": e.get("stadiums", 0), "n": e["visits"]} for e in pool]

    return {
        "scope": scope, "metric": metric, "verified_only": verified_only,
        "sample": True,
        "note": "엔트리는 샘플(가상) 유저이며 본인은 실제 통계로 표시됩니다.",
        "entries": out[:20],
    }


@app.post("/v1/demo/reset")
def demo_reset(uid: int = Depends(require_user)):
    require_demo_mode()
    if uid != demo_user_id():
        raise HTTPException(403, "데모 사용자만 사용 가능합니다.")
    n = seed_all(reset=True)
    return {"reset": True, "seeded": n}


# ---- 정적 웹 ---------------------------------------------------------------

if WEB_DIR.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/design.html")
    def design_gallery():
        return FileResponse(WEB_DIR / "design.html")

    @app.get("/board.html")
    def design_board():
        return FileResponse(WEB_DIR / "board.html")

    @app.get("/favicon.ico")
    def favicon():
        # 1x1 투명 PNG를 ico로 반환할 수도 있으나, 404 대신 204로 조용히.
        from fastapi import Response
        return Response(status_code=204)
