"""1차 배포 기능 API.

- GET /v1/clips                      응원팀(또는 전 구단) 공식 쇼츠 카드 피드
- GET /v1/standings                  팀 순위 (공식 적재분 우선, 없으면 샘플)
- GET /v1/stats/me/splits            상대 구단별 / 구장별 직관 횟수·승률
- GET /v1/stats/me/winning-hitters   내가 간 날 이긴 경기의 결승타 선수 랭킹
"""
from __future__ import annotations

import base64
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select

from .auth import require_user
from .clips import TEAM_CHANNELS, list_clips, refresh_team
from .db import (
    attendances, engine, game_player_stats, game_winning_hits, games, stadiums,
    teams, users,
)
from .social import clamp_limit
from .utils import game_result_for, winrate

router = APIRouter(tags=["insights"])



# ---- clips -------------------------------------------------------------------

_CLIP_CURSOR_RE = re.compile(r"^c1\|(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)\|([A-Za-z0-9_-]{11})$")


def _enc_clip_cursor(pub: datetime, vid: str) -> str:
    raw = f"c1|{pub.isoformat()}|{vid}"
    return base64.urlsafe_b64encode(raw.encode()).rstrip(b"=").decode()


def _dec_clip_cursor(cursor: str) -> Optional[tuple[datetime, str]]:
    if not cursor or len(cursor) > 128:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except Exception:
        return None
    m = _CLIP_CURSOR_RE.match(raw)
    if not m:
        return None
    return datetime.fromisoformat(m.group(1)), m.group(2)


def _refresh_many(team_codes: list[str]) -> None:
    with ThreadPoolExecutor(max_workers=5) as ex:
        list(ex.map(lambda t: refresh_team(t), team_codes))


@router.get("/v1/clips")
def clips(
    team: Optional[str] = Query(default=None, max_length=8),
    limit: int = Query(default=10),
    cursor: Optional[str] = Query(default=None),
    uid: int = Depends(require_user),
):
    """Newest-first official Shorts.

    team 생략 → 내 응원팀. 응원팀이 없거나 공식 채널이 없는 경우(콜드 케이스)와
    team=ALL → 전 구단을 업로드 시각 최신순으로 섞어서 보여준다.
    """
    if team is None or team == "":
        with engine().begin() as conn:
            team = conn.execute(select(users.c.team_code).where(users.c.id == uid)).scalar()
    # ALL, 응원팀 없음, 공식 채널 미확인 팀 → 콜드 케이스(전 구단 최신순).
    resolved = team if team in TEAM_CHANNELS else None
    limit = clamp_limit(limit)
    before = None
    if cursor:
        before = _dec_clip_cursor(cursor)
        if before is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "cursor가 올바르지 않습니다.")
    else:
        _refresh_many([resolved] if resolved else list(TEAM_CHANNELS))
    rows = list_clips(resolved, limit + 1, before)
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = _enc_clip_cursor(rows[-1]["published_at"], rows[-1]["video_id"])
    items = [{
        "video_id": r["video_id"],
        "team_code": r["team_code"],
        "title": r["title"],
        "published_at": r["published_at"].isoformat() + "Z",
        "thumbnail_url": r["thumbnail_url"],
        "url": f"https://www.youtube.com/shorts/{r['video_id']}",
    } for r in rows]
    return {
        "mode": "team" if resolved else "all",
        "team": resolved,
        "items": items,
        "next_cursor": next_cursor,
        "source": "YouTube 구단 공식 채널 Shorts 재생목록 (RSS)",
    }


# ---- standings ----------------------------------------------------------------

def compute_standings(rows) -> list[dict]:
    """rows: iterable of (home, away, home_score, away_score)."""
    rec: dict[str, dict] = defaultdict(lambda: {"w": 0, "l": 0, "d": 0})
    for home, away, hs, as_ in rows:
        if hs is None or as_ is None:
            continue
        if hs == as_:
            rec[home]["d"] += 1
            rec[away]["d"] += 1
        elif hs > as_:
            rec[home]["w"] += 1
            rec[away]["l"] += 1
        else:
            rec[away]["w"] += 1
            rec[home]["l"] += 1
    table = []
    for code, r in rec.items():
        dec = r["w"] + r["l"]
        table.append({"team_code": code, "games": dec + r["d"], "wins": r["w"],
                      "losses": r["l"], "draws": r["d"],
                      "pct": round(r["w"] / dec, 3) if dec else 0.0})
    table.sort(key=lambda t: (-t["pct"], -t["wins"], t["team_code"]))
    if table:
        lw, ll = table[0]["wins"], table[0]["losses"]
        prev = None
        for i, t in enumerate(table):
            t["games_behind"] = ((lw - t["wins"]) + (t["losses"] - ll)) / 2
            # KBO-style shared rank for identical pct.
            t["rank"] = prev["rank"] if prev and prev["pct"] == t["pct"] else i + 1
            prev = t
    return table


@router.get("/v1/standings")
def standings(season: int = Query(default=2026, ge=1982, le=2100),
              uid: int = Depends(require_user)):
    base = and_(games.c.season == season, games.c.game_type == "regular",
                games.c.status == "final")
    with engine().begin() as conn:
        n_official = conn.execute(
            select(func.count()).select_from(games)
            .where(and_(base, games.c.source_type == "kbo_official"))
        ).scalar() or 0
        source = "kbo_official" if n_official else "sample"
        rows = conn.execute(
            select(games.c.home_team, games.c.away_team, games.c.home_score, games.c.away_score)
            .where(and_(base, games.c.source_type == source))
        ).all()
        names = dict(conn.execute(select(teams.c.code, teams.c.name_ko)).all())
        last_date = conn.execute(
            select(func.max(games.c.game_date)).where(and_(base, games.c.source_type == source))
        ).scalar()
    table = compute_standings(rows)
    for t in table:
        t["team_name"] = names.get(t["team_code"], t["team_code"])
    return {
        "season": season, "source": source, "sample": source != "kbo_official",
        "as_of": last_date, "items": table,
        "note": ("KBO 공식 일정·결과 적재분 기준" if source == "kbo_official"
                 else "공식 데이터가 적재되지 않아 데모 샘플 경기로 계산한 순위입니다."),
    }


# ---- my splits ------------------------------------------------------------------

def _my_final_rows(conn, uid: int):
    return conn.execute(
        select(attendances.c.game_id, attendances.c.cheer_team, games.c.home_team,
               games.c.away_team, games.c.home_score, games.c.away_score,
               games.c.status, games.c.stadium_id, games.c.game_date)
        .select_from(attendances.join(games, attendances.c.game_id == games.c.id))
        .where(and_(attendances.c.user_id == uid, games.c.status == "final"))
    ).mappings().all()


def _bucket_out(key: str, label: str, b: dict) -> dict:
    pct, n = winrate(b["w"], b["l"])
    return {"key": key, "label": label, "visits": b["v"], "wins": b["w"],
            "losses": b["l"], "draws": b["d"], "winrate_pct": pct, "winrate_n": n}


@router.get("/v1/stats/me/splits")
def my_splits(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        rows = _my_final_rows(conn, uid)
        tnames = dict(conn.execute(select(teams.c.code, teams.c.name_ko)).all())
        snames = dict(conn.execute(select(stadiums.c.id, stadiums.c.name_ko)).all())
    opp: dict[str, dict] = defaultdict(lambda: {"v": 0, "w": 0, "l": 0, "d": 0})
    std: dict[str, dict] = defaultdict(lambda: {"v": 0, "w": 0, "l": 0, "d": 0})
    for r in rows:
        res = game_result_for(r["cheer_team"], r["home_team"], r["away_team"],
                              r["home_score"], r["away_score"], r["status"])
        buckets = [std[r["stadium_id"]]]
        if r["cheer_team"] in (r["home_team"], r["away_team"]):
            o = r["away_team"] if r["cheer_team"] == r["home_team"] else r["home_team"]
            buckets.append(opp[o])
        for b in buckets:
            b["v"] += 1
            if res == "W": b["w"] += 1
            elif res == "L": b["l"] += 1
            elif res == "D": b["d"] += 1
    order = lambda item: (-item[1]["v"], item[0])  # noqa: E731
    return {
        "by_opponent": [_bucket_out(k, tnames.get(k, k), b) for k, b in sorted(opp.items(), key=order)],
        "by_stadium": [_bucket_out(k, snames.get(k, k), b) for k, b in sorted(std.items(), key=order)],
        "note": "종료된 경기만 집계합니다. 승률 분모는 승+패(무승부 제외).",
    }


# ---- winning hitters --------------------------------------------------------------

@router.get("/v1/stats/me/winning-hitters")
def my_winning_hitters(uid: int = Depends(require_user)):
    with engine().begin() as conn:
        rows = _my_final_rows(conn, uid)
        wins = []
        for r in rows:
            if game_result_for(r["cheer_team"], r["home_team"], r["away_team"],
                               r["home_score"], r["away_score"], r["status"]) == "W":
                wins.append(r)
        hits = {}
        if wins:
            hits = {h["game_id"]: h for h in conn.execute(
                select(game_winning_hits).where(
                    game_winning_hits.c.game_id.in_([w["game_id"] for w in wins]))
            ).mappings().all()}
    agg: dict[str, dict] = {}
    covered = 0
    for w in wins:
        h = hits.get(w["game_id"])
        if not h or h["team_code"] != w["cheer_team"]:
            continue
        covered += 1
        key = h["player_id"] or f"{h['team_code']}:{h['player_name']}"
        a = agg.setdefault(key, {"player_name": h["player_name"], "player_id": h["player_id"],
                                 "team_code": h["team_code"], "count": 0, "games": [],
                                 "sample": h["source_type"] == "sample"})
        a["count"] += 1
        a["games"].append(w["game_date"])
    ranking = sorted(agg.values(), key=lambda a: (-a["count"], a["player_name"]))
    for i, a in enumerate(ranking):
        a["games"].sort(reverse=True)
        a["rank"] = i + 1
    return {
        "wins": len(wins), "covered_wins": covered, "items": ranking,
        "sample": any(a["sample"] for a in ranking),
        "note": ("결승타 기록이 있는 승리 경기만 집계합니다."
                 + ("" if covered == len(wins) else f" (승리 {len(wins)}경기 중 {covered}경기에 결승타 기록)")),
    }


# ---- 내 승리의 주역: 승리투수 / 세이브 / 홈런 / 안타 -----------------------------------

_HERO_KINDS = {
    "win": (game_player_stats.c.win_pitcher, "승리투수", "회"),
    "save": (game_player_stats.c.save, "세이브", "회"),
    "hr": (game_player_stats.c.home_runs, "홈런", "개"),
    "hit": (game_player_stats.c.hits, "안타", "개"),
}


@router.get("/v1/stats/me/win-heroes")
def my_win_heroes(kind: str = Query(default="win"), uid: int = Depends(require_user)):
    """내가 간 날 응원팀이 이긴 경기에서 응원팀 선수의 승리투수·세이브·홈런·안타 합계 랭킹."""
    if kind not in _HERO_KINDS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "kind는 win|save|hr|hit")
    col, label, unit = _HERO_KINDS[kind]
    with engine().begin() as conn:
        rows = _my_final_rows(conn, uid)
        wins = {r["game_id"]: r for r in rows
                if game_result_for(r["cheer_team"], r["home_team"], r["away_team"],
                                   r["home_score"], r["away_score"], r["status"]) == "W"}
        stats = []
        if wins:
            stats = conn.execute(
                select(game_player_stats.c.game_id, game_player_stats.c.team_code,
                       game_player_stats.c.player_name, game_player_stats.c.player_id,
                       game_player_stats.c.source_type, col.label("value"))
                .where(game_player_stats.c.game_id.in_(list(wins)))
            ).mappings().all()
    covered, agg = set(), {}
    for s_ in stats:
        w = wins[s_["game_id"]]
        if s_["team_code"] != w["cheer_team"]:
            continue
        covered.add(s_["game_id"])
        if not s_["value"]:
            continue
        key = s_["player_id"] or f"{s_['team_code']}:{s_['player_name']}"
        a = agg.setdefault(key, {"player_name": s_["player_name"], "player_id": s_["player_id"],
                                 "team_code": s_["team_code"], "total": 0, "games": [],
                                 "sample": s_["source_type"] == "sample"})
        a["total"] += int(s_["value"])
        a["games"].append(w["game_date"])
    items = sorted(agg.values(), key=lambda a: (-a["total"], -len(a["games"]), a["player_name"]))
    prev, rank = None, 0
    for i, a in enumerate(items):
        if a["total"] != prev:
            rank, prev = i + 1, a["total"]
        a["rank"] = rank
        a["games"] = sorted(set(a["games"]), reverse=True)
        a["value"] = f"{a['total']}{unit}"
    return {
        "kind": kind, "label": label, "wins": len(wins), "covered_wins": len(covered),
        "items": items, "sample": any(a["sample"] for a in items),
        "note": (f"내가 간 날 응원팀이 이긴 경기의 {label} 기록이에요."
                 + ("" if len(covered) == len(wins) else
                    f" 승리 {len(wins)}경기 중 {len(covered)}경기에 선수 기록이 있어요.")),
    }
