"""Calendar-day helpers for check-ins and streaks.

Check-ins count per *local* day of the user, so someone in India who trains at
23:00 and again at 07:00 the next morning gets two days, not one. The browser
sends its local date; the server only accepts dates that are "today" somewhere
on Earth right now (UTC-12 to UTC+14).
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional

_EARLIEST_OFFSET = timedelta(hours=-12)
_LATEST_OFFSET = timedelta(hours=14)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def earliest_local_today(now: Optional[datetime] = None) -> date:
    """The local date in the westernmost time zone (UTC-12)."""
    return ((now or _utc_now()) + _EARLIEST_OFFSET).date()


def latest_local_today(now: Optional[datetime] = None) -> date:
    """The local date in the easternmost time zone (UTC+14)."""
    return ((now or _utc_now()) + _LATEST_OFFSET).date()


def is_plausible_local_today(value: date, now: Optional[datetime] = None) -> bool:
    return earliest_local_today(now) <= value <= latest_local_today(now)


def resolve_checkin_date(client_date: Optional[date], now: Optional[datetime] = None) -> date:
    """The user's local "today" if they sent a plausible one, otherwise the UTC date."""
    if client_date is not None and is_plausible_local_today(client_date, now):
        return client_date
    return (now or _utc_now()).date()


def streak_is_alive(last_checkin: Optional[date], now: Optional[datetime] = None) -> bool:
    """A streak breaks once the day after the last check-in has ended everywhere.

    Without the user's time zone this never shows a live streak as broken; at
    worst a broken one is shown for up to a day longer.
    """
    if last_checkin is None:
        return False
    return last_checkin >= earliest_local_today(now) - timedelta(days=1)
