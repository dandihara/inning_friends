"""도메인 규칙: 연령 경계, 승률 집계, 경기 결과 판정."""
from datetime import datetime

import pytest

from app.utils import exact_age, game_result_for, is_min_age, winrate


def _clock(y, m, d):
    def f(): return datetime(y, m, d, 12, 0, 0)
    return f


class TestExactAge:
    def test_birthday_today_turns_14(self):
        assert is_min_age("2012-04-10", _clock(2026, 4, 10)) is True

    def test_day_before_birthday_still_13(self):
        assert is_min_age("2012-04-10", _clock(2026, 4, 9)) is False

    def test_well_over_min(self):
        assert is_min_age("1995-01-01", _clock(2026, 11, 25)) is True

    def test_future_birthdate(self):
        assert is_min_age("2030-01-01", _clock(2026, 11, 25)) is False


class TestGameResult:
    def test_home_win(self):
        assert game_result_for("KIA", "KIA", "LG", 6, 5, "final") == "W"

    def test_away_win(self):
        assert game_result_for("KIA", "SSG", "KIA", 4, 8, "final") == "W"

    def test_loss(self):
        assert game_result_for("KIA", "KIA", "LG", 2, 5, "final") == "L"

    def test_draw(self):
        assert game_result_for("KIA", "KIA", "두산", 4, 4, "final") == "D"

    def test_canceled_excluded(self):
        assert game_result_for("KIA", "KIA", "LG", None, None, "canceled") is None

    def test_postponed_excluded(self):
        assert game_result_for("KIA", "KIA", "LG", None, None, "postponed") is None

    def test_non_participant_cheer(self):
        assert game_result_for("롯데", "KIA", "LG", 6, 5, "final") is None


class TestWinrate:
    def test_normal(self):
        s, n = winrate(8, 3)
        assert s == "72.7%" and n == 11

    def test_zero_denominator(self):
        s, n = winrate(0, 0)
        assert s == "—" and n == 0

    def test_draws_excluded_by_caller(self):
        # 승률 집계에서 D는 포함하지 않는다는 계약을 상위 테스트에서 검증
        s, n = winrate(5, 5)
        assert s == "50.0%" and n == 10
