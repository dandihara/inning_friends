"""시드 데이터. 모든 선수/경기/결과는 가상이며 라벨에 '샘플'을 반드시 붙인다.

공유 프로필 '문득야구' (KIA 팬) 최종 직관 12경기 = 8승 3패 1무 (72.7%, 8/11).
방문 구장 4곳: GWJ(광주), ICM(인천), DGS(대구), GGC(고척).
취소 1건, 연기 1건, 더블헤더 쌍 1쌍을 시드하지만 집계에는 포함되지 않는다.
2026-09-01 은 화요일.

Seed sentinel (meta_kv.inningmate_seed_version)로 초기 1회만 attendance를 삽입한다.
사용자가 삭제한 attendance는 재시작으로 복원되지 않는다. 명시적 reset=True만 재삽입한다.
"""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import delete, insert, select

from .db import (
    attendances, engine, game_player_stats, game_winning_hits, games, init_db,
    meta_kv, stadiums,
    teams, users,
)


SEED_VERSION = "2026-11-25.v3"

KBO_TEAMS = [
    ("KIA", "KIA 타이거즈", "#EA0029", "GWJ"),
    ("LG",  "LG 트윈스",   "#C30452", "SJM"),
    ("두산", "두산 베어스", "#131230", "SJM"),
    ("SSG", "SSG 랜더스",  "#CE0E2D", "ICM"),
    ("NC",  "NC 다이노스", "#315288", "CWM"),
    ("롯데", "롯데 자이언츠","#041E42", "BSS"),
    ("삼성", "삼성 라이온즈","#074CA1", "DGS"),
    ("KT",  "KT 위즈",     "#333333", "SWK"),
    ("한화", "한화 이글스", "#F28E2B", "DJH"),
    ("키움", "키움 히어로즈","#570514", "GGC"),
]

# 9 홈구장 (잠실 공유). 대전은 2025 신축 대전 한화생명 볼파크 반영.
# PHG(포항야구장)는 2026 공식 일정에서 재등장한 대체 구장 — 디자인/PNG에는 노출되지
# 않지만 공식 경기 정규화에 필요하므로 마스터에 포함한다.
STADIUMS = [
    ("GWJ", "광주-기아 챔피언스필드", "광주"),
    ("SJM", "서울 잠실야구장", "서울"),
    ("ICM", "인천 SSG랜더스필드", "인천"),
    ("CWM", "창원 NC파크", "창원"),
    ("BSS", "부산 사직야구장", "부산"),
    ("DGS", "대구 삼성라이온즈파크", "대구"),
    ("SWK", "수원 케이티위즈파크", "수원"),
    ("DJH", "대전 한화생명 볼파크", "대전"),
    ("GGC", "고척 스카이돔", "서울"),
    ("PHG", "포항야구장", "포항"),
]

# 문득야구 (KIA 팬) 직관 기록 12건 (final) → 8승 3패 1무, 4구장 (GWJ/ICM/DGS/GGC).
SEEDED_GAMES: list[tuple] = [
    # 6월
    ("2026-06-13", "KIA", "LG",  5, 3, "GWJ", 0, "final",     "시즌 첫 직관. 광주 더웠다."),
    ("2026-06-27", "SSG", "KIA", 2, 6, "ICM", 0, "final",     "원정 직관. 랜더스필드 스시 맛집."),
    # 7월
    ("2026-07-04", "KIA", "두산",4, 4, "GWJ", 0, "final",     "연장 승부 끝 무승부. 아쉽."),
    ("2026-07-18", "삼성","KIA", 1, 7, "DGS", 0, "final",     "대구 원정. 압승."),
    ("2026-07-25", "KIA", "NC",  3, 5, "GWJ", 0, "final",     "홈에서 패. 비 잠시 왔다."),
    # 8월
    ("2026-08-08", "KIA", "롯데",8, 2, "GWJ", 0, "final",     "주말 가족 직관."),
    ("2026-08-22", "삼성","KIA", 6, 2, "DGS", 0, "final",     "대구 원정. 아쉬운 패배."),
    ("2026-08-29", "KIA", "한화",2, 4, "GWJ", 0, "final",     "홈 패배. 우천 지연."),
    # 9월 (4건)
    ("2026-09-05", "키움","KIA", 1, 5, "GGC", 0, "final",     "고척돔 쾌적."),
    ("2026-09-12", "KIA", "LG",  6, 5, "GWJ", 0, "final",     "끝내기 승리. 함성!"),
    ("2026-09-19", "KIA", "두산",7, 2, "GWJ", 0, "final",     "홈 승리. 응원단 멋짐."),
    ("2026-09-26", "SSG", "KIA", 4, 8, "ICM", 0, "final",     "시즌 마지막 직관. 승리로 마무리."),
]

# 집계에 포함되지 않는 예시 (경기만 등록, 문득야구 attendance 없음).
# 사용자가 새 기록을 추가할 때 선택할 수 있는 '아직 등록되지 않은' 경기도 포함:
#  - 더블헤더 DH1/DH2 2026-07-11 광주
#  - 2026-09-20 KIA vs KT (사용자가 폼에서 신규 등록 시나리오로 활용)
EXTRA_GAMES: list[tuple] = [
    ("2026-09-02", "KIA", "삼성", None, None, "GWJ", 0, "canceled", "우천 취소. 방문 메모만 남김."),
    ("2026-09-09", "KIA", "NC",  None, None, "GWJ", 0, "postponed","우천 연기. 재편성 안내."),
    ("2026-07-11", "KIA", "LG",  3, 2, "GWJ", 1, "final",     ""),
    ("2026-07-11", "KIA", "LG",  4, 6, "GWJ", 2, "final",     ""),
    ("2026-09-20", "KIA", "KT",  None, None, "GWJ", 0, "scheduled", ""),
    ("2026-09-22", "KT",  "KIA", None, None, "SWK", 0, "scheduled", ""),
]


def _game_id(gd: str, home: str, away: str, dh: int) -> str:
    return f"KBO{gd.replace('-', '')}{home}{away}{dh}"


def _get_meta(conn, key: str) -> str | None:
    row = conn.execute(select(meta_kv.c.value).where(meta_kv.c.key == key)).first()
    return row[0] if row else None


def _set_meta(conn, key: str, value: str) -> None:
    conn.execute(delete(meta_kv).where(meta_kv.c.key == key))
    conn.execute(insert(meta_kv).values(key=key, value=value))


def seed_all(reset: bool = False) -> int:
    """시드. 최초 1회만 attendance 삽입(sentinel).
    reset=True 명시 호출 시에만 재삽입한다.
    반환: 이번에 삽입된 attendance 개수."""
    init_db()
    eng = engine()
    inserted = 0
    with eng.begin() as conn:
        # teams
        existing = {r[0] for r in conn.execute(select(teams.c.code)).all()}
        for code, name, color, sid in KBO_TEAMS:
            if code not in existing:
                conn.execute(insert(teams).values(code=code, name_ko=name, color_hex=color, stadium_id=sid))
        existing_s = {r[0] for r in conn.execute(select(stadiums.c.id)).all()}
        for sid, name, city in STADIUMS:
            if sid in existing_s:
                conn.execute(stadiums.update().where(stadiums.c.id == sid).values(name_ko=name, city=city))
            else:
                conn.execute(insert(stadiums).values(id=sid, name_ko=name, city=city))

        # user: 문득야구
        row = conn.execute(select(users.c.id).where(users.c.nickname == "문득야구")).first()
        if row:
            user_id = row[0]
        else:
            user_id = conn.execute(
                insert(users).values(
                    nickname="문득야구",
                    birthdate="1999-04-10",
                    team_code="KIA",
                    privacy="friends",
                    created_at=datetime(2026, 6, 1, 12, 0, 0),
                )
            ).inserted_primary_key[0]

        # games
        existing_g = {r[0] for r in conn.execute(select(games.c.id)).all()}
        for gd, home, away, hs, as_, sid, dh, status, _memo in SEEDED_GAMES + EXTRA_GAMES:
            gid = _game_id(gd, home, away, dh)
            if gid in existing_g:
                continue
            conn.execute(insert(games).values(
                id=gid, season=2026, game_date=gd, original_date=gd,
                doubleheader_no=dh, home_team=home, away_team=away,
                stadium_id=sid, home_score=hs, away_score=as_, status=status,
                game_type="regular",
                source_type="sample", is_sample=1,
                original_date_inferred=0,
            ))

        # 데모 경기 전용 결승타. 실존 선수로 오인되지 않도록 '샘플타자' 가명만 쓴다.
        existing_h = {r[0] for r in conn.execute(select(game_winning_hits.c.game_id)).all()}
        for i, (gd, home, away, hs, as_, sid, dh, status, _m) in enumerate(SEEDED_GAMES + EXTRA_GAMES):
            gid = _game_id(gd, home, away, dh)
            if gid in existing_h or status != "final" or hs is None or as_ is None or hs == as_:
                continue
            winner = home if hs > as_ else away
            conn.execute(insert(game_winning_hits).values(
                game_id=gid, team_code=winner,
                player_name=f"샘플타자{'ABC'[i % 3]}",
                player_id=None, source_type="sample", source_url=None,
            ))

        # 데모 경기 전용 선수 기록(승리투수/세이브/홈런/안타). 가명만 사용.
        have_stats = {r[0] for r in conn.execute(select(game_player_stats.c.game_id)).all()}
        for i, (gd, home, away, hs, as_, sid, dh, status, _m) in enumerate(SEEDED_GAMES + EXTRA_GAMES):
            gid = _game_id(gd, home, away, dh)
            if gid in have_stats or status != "final" or hs is None or as_ is None or hs == as_:
                continue
            winner = home if hs > as_ else away
            margin = abs(hs - as_)
            lines = [
                (f"샘플투수{'ABC'[i % 3]}", 0, 0, 1, 0),
                (f"샘플타자{'ABC'[i % 3]}", 2, 1 if i % 2 == 0 else 0, 0, 0),
                (f"샘플타자{'ABC'[(i + 1) % 3]}", 1 + i % 2, 1 if i % 3 == 0 else 0, 0, 0),
            ]
            if margin <= 3:
                lines.append((f"샘플마무리{'AB'[i % 2]}", 0, 0, 0, 1))
            for name, h, hr, wp, sv in lines:
                conn.execute(insert(game_player_stats).values(
                    game_id=gid, team_code=winner, player_name=name, player_id=None,
                    hits=h, home_runs=hr, win_pitcher=wp, save=sv, source_type="sample"))

        # attendance seeding: sentinel으로 첫 1회만. 사용자 삭제는 보존한다.
        sentinel = _get_meta(conn, "inningmate_seed_version")
        if reset:
            conn.execute(delete(attendances).where(attendances.c.user_id == user_id))
            sentinel = None  # 재삽입 강제

        if sentinel != SEED_VERSION:
            existing_a = {
                r[0] for r in conn.execute(
                    select(attendances.c.game_id).where(attendances.c.user_id == user_id)
                ).all()
            }
            for gd, home, away, hs, as_, sid, dh, status, memo in SEEDED_GAMES:
                gid = _game_id(gd, home, away, dh)
                if gid in existing_a:
                    continue
                conn.execute(insert(attendances).values(
                    user_id=user_id, game_id=gid, cheer_team="KIA",
                    seat="3루 내야", seat_private=1, memo=memo,
                    privacy="friends",
                    verification="photo" if "승리" in (memo or "") else "none",
                    created_at=datetime.fromisoformat(gd + "T20:00:00"),
                ))
                inserted += 1
            _set_meta(conn, "inningmate_seed_version", SEED_VERSION)
    return inserted


def demo_user_id() -> int:
    eng = engine()
    with eng.begin() as conn:
        row = conn.execute(select(users.c.id).where(users.c.nickname == "문득야구")).first()
        return int(row[0]) if row else 0


if __name__ == "__main__":
    n = seed_all(reset=False)
    print(f"seeded attendances: {n}")
