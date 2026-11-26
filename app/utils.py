"""도메인 유틸리티. clock injection으로 테스트 가능."""
from __future__ import annotations

import os
from datetime import date, datetime, timezone, timedelta
from typing import Callable

ALLOWED_SEASONS: tuple[int, ...] = (2026,)
MIN_AGE_YEARS = 14
MEMO_MAX = 500
SEAT_MAX = 64
VALID_PRIVACY = {"private", "friends", "public"}
VALID_VERIFICATION = {"none", "photo", "onsite"}

KST = timezone(timedelta(hours=9))


def default_clock() -> datetime:
    """Asia/Seoul 현재 시각. 테스트에서는 fixed clock을 주입한다.
    환경변수 INNINGMATE_FIXED_CLOCK=yyyy-mm-dd로 고정할 수 있다 (export/QA 용)."""
    fixed = os.environ.get("INNINGMATE_FIXED_CLOCK")
    if fixed:
        try:
            d = date.fromisoformat(fixed)
            return datetime(d.year, d.month, d.day, 12, 0, 0)
        except ValueError:
            pass
    return datetime.now(KST).replace(tzinfo=None)


def exact_age(birth: date, now: datetime) -> int:
    today = now.date()
    years = today.year - birth.year
    if (today.month, today.day) < (birth.month, birth.day):
        years -= 1
    return years


def is_min_age(birthdate_iso: str, clock: Callable[[], datetime] = default_clock) -> bool:
    try:
        b = date.fromisoformat(birthdate_iso)
    except ValueError:
        return False
    if b > clock().date():
        return False
    return exact_age(b, clock()) >= MIN_AGE_YEARS


def game_result_for(cheer_team: str, home_team: str, away_team: str,
                    home_score: int | None, away_score: int | None,
                    status: str) -> str | None:
    if status != "final" or home_score is None or away_score is None:
        return None
    if cheer_team not in (home_team, away_team):
        return None
    if home_score == away_score:
        return "D"
    cheer_is_home = cheer_team == home_team
    cheer_score = home_score if cheer_is_home else away_score
    opp_score = away_score if cheer_is_home else home_score
    return "W" if cheer_score > opp_score else "L"


def winrate(wins: int, losses: int) -> tuple[str, int]:
    n = wins + losses
    if n == 0:
        return ("—", 0)
    pct = round(wins * 1000 / n) / 10
    return (f"{pct:.1f}%", n)


def valid_month(m: str) -> bool:
    """yyyy-mm. 연 2000-2100, 월 1-12."""
    if len(m) != 7 or m[4] != "-":
        return False
    try:
        y = int(m[:4]); mm = int(m[5:])
    except ValueError:
        return False
    return 2000 <= y <= 2100 and 1 <= mm <= 12
