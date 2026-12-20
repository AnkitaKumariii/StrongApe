from datetime import date, datetime, timezone

from app.core.dates import resolve_checkin_date, streak_is_alive

# 20:00 UTC on 10 March: it is already 11 March in India (UTC+5:30), still 10 March in the US.
NOW = datetime(2026, 3, 10, 20, 0, tzinfo=timezone.utc)


def test_checkin_uses_the_users_local_day():
    assert resolve_checkin_date(date(2026, 3, 11), NOW) == date(2026, 3, 11)
    assert resolve_checkin_date(date(2026, 3, 10), NOW) == date(2026, 3, 10)


def test_checkin_ignores_dates_that_are_not_today_anywhere():
    assert resolve_checkin_date(date(2026, 3, 13), NOW) == date(2026, 3, 10)
    assert resolve_checkin_date(date(2026, 3, 1), NOW) == date(2026, 3, 10)
    assert resolve_checkin_date(None, NOW) == date(2026, 3, 10)


def test_streak_breaks_only_after_a_full_missed_day():
    assert streak_is_alive(date(2026, 3, 10), NOW)
    assert streak_is_alive(date(2026, 3, 9), NOW)  # 10 March isn't over everywhere yet
    assert not streak_is_alive(date(2026, 3, 7), NOW)
    assert not streak_is_alive(None, NOW)
