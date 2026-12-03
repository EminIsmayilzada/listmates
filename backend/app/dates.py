"""Days in Baku time, the app's calendar (games, today's tasks, reminders).

Code calls dates.today_in_baku() (through the module), so tests can replace it to pretend it is
another day.
"""
from datetime import date, datetime, time, timedelta, timezone

from app.config import TIMEZONE


def today_in_baku() -> date:
    """Today's date in Baku."""
    return datetime.now(TIMEZONE).date()


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """The Baku day's start and end (exclusive) in UTC, e.g. for createdAt queries."""
    start = datetime.combine(day, time(), tzinfo=TIMEZONE).astimezone(timezone.utc)
    return start, start + timedelta(days=1)
