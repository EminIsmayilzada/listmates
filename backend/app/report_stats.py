"""Monthly statistics for the AI report (issue #22), computed by code only.

The AI never computes or invents numbers (CLAUDE.md): it only gets the dict compute_stats() returns.
The only input is activity_events. They do not store due dates, so there is no on-time rate.

Months are calendar months in Asia/Baku time; every day and hour below is a Baku day or hour.
"""
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from app import store
from app.config import TIMEZONE

MONTH_PATTERN = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NUDGE_WINDOW = timedelta(hours=24)


# --- Months --------------------------------------------------------------------

def parse_month(month: str) -> tuple[int, int]:
    """Turn "2026-12" into (2026, 12). Raises ValueError for anything else."""
    if not isinstance(month, str) or not MONTH_PATTERN.match(month):
        raise ValueError(f"Month must look like 2026-12, not {month!r}")
    year, number = month.split("-")
    return int(year), int(number)


def previous_month(month: str) -> str:
    year, number = parse_month(month)
    return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"


def next_month(month: str) -> str:
    year, number = parse_month(month)
    return f"{year + 1}-01" if number == 12 else f"{year}-{number + 1:02d}"


def current_month(now: datetime | None = None) -> str:
    """The month it is now in Baku, e.g. "2026-12"."""
    now = datetime.now(TIMEZONE) if now is None else _baku_time(now)
    return f"{now.year}-{now.month:02d}"


def last_month(now: datetime | None = None) -> str:
    """The month before the current Baku month: what the monthly report covers."""
    return previous_month(current_month(now))


def month_bounds(month: str) -> tuple[datetime, datetime]:
    """The month's start and end (exclusive) in UTC: midnight on the 1st in Baku is 20:00 UTC the day before."""
    def start_of(text: str) -> datetime:
        year, number = parse_month(text)
        return datetime(year, number, 1, tzinfo=TIMEZONE).astimezone(timezone.utc)
    return start_of(month), start_of(next_month(month))


# --- Counting (pure: no database) --------------------------------------------

def _baku_time(moment: datetime) -> datetime:
    if moment.tzinfo is None:  # MongoDB (and mongomock) can give naive datetimes; they are UTC
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(TIMEZONE)


def _longest_run(days: set[date]) -> int:
    """The longest run of consecutive days in `days`."""
    best = 0
    for day in days:
        if day - timedelta(days=1) in days:
            continue  # not the start of a run
        length = 1
        while day + timedelta(days=length) in days:
            length += 1
        best = max(best, length)
    return best


def _rate(completed: int, missed: int) -> int | None:
    """completed / (completed + missed) as 0-100, rounded half up; None when both are 0."""
    total = completed + missed
    if total == 0:
        return None
    return (200 * completed + total) // (2 * total)  # integer maths: no float rounding surprises


def _first_most_common(counts: list[int]) -> int | None:
    """The index of the largest count (the first one on a tie), or None when every count is 0."""
    if not any(counts):
        return None
    return counts.index(max(counts))


def count_stats(events: list[dict], month: str) -> dict:
    """The numbers for one month from a list of events (dicts with type, createdAt, itemId, data).

    Only events inside the month count. Events after it may be passed too: they are used only to
    see whether a nudge late in the month was followed by a completion within 24 hours.
    """
    start, end = month_bounds(month)

    def utc(moment: datetime) -> datetime:
        return _baku_time(moment).astimezone(timezone.utc)

    inside = [event for event in events if start <= utc(event["createdAt"]) < end]
    by_type: dict[str, list[dict]] = {}
    for event in inside:
        by_type.setdefault(event["type"], []).append(event)

    completed = by_type.get("task_completed", [])
    missed = by_type.get("task_missed", [])
    nudges = by_type.get("nudge_received", [])
    games = by_type.get("game_played", [])

    completed_times = [_baku_time(event["createdAt"]) for event in completed]
    active_days = {moment.date() for moment in completed_times}

    by_weekday = [0] * 7
    for moment in completed_times:
        by_weekday[moment.weekday()] += 1
    best_weekday = _first_most_common(by_weekday)

    by_hour = [0] * 24
    for moment in completed_times:
        by_hour[moment.hour] += 1

    # A nudge counts when the same task was completed within 24 hours after it (even next month).
    completions_by_item: dict[str, list[datetime]] = {}
    for event in events:
        if event["type"] == "task_completed" and event.get("itemId"):
            completions_by_item.setdefault(event["itemId"], []).append(utc(event["createdAt"]))
    nudged_completed = 0
    for nudge in nudges:
        sent = utc(nudge["createdAt"])
        if any(sent <= done <= sent + NUDGE_WINDOW for done in completions_by_item.get(nudge.get("itemId"), [])):
            nudged_completed += 1

    return {
        "month": month,
        "tasksCreated": len(by_type.get("task_created", [])),
        "tasksCompleted": len(completed),
        "tasksMissed": len(missed),
        "completionRate": _rate(len(completed), len(missed)),
        "activeDays": len(active_days),
        "bestStreak": _longest_run(active_days),
        "completedByWeekday": by_weekday,
        "bestWeekday": None if best_weekday is None else WEEKDAYS[best_weekday],
        "bestHour": _first_most_common(by_hour),
        "nudgesReceived": len(nudges),
        "nudgedCompletedWithin24h": nudged_completed,
        "gameDaysPlayed": len({_baku_time(event["createdAt"]).date() for event in games}),
        "gamesSolved": sum(1 for event in games if (event.get("data") or {}).get("solved") is True),
    }


def build_stats(events: list[dict], month: str) -> dict:
    """count_stats for the month, plus "previous": the same numbers for the month before
    (without completedByWeekday)."""
    stats = count_stats(events, month)
    previous = count_stats(events, previous_month(month))
    previous.pop("completedByWeekday")
    stats["previous"] = previous
    return stats


# --- From the database -------------------------------------------------------

async def compute_stats(user_id: str, month: str) -> dict:
    """The user's statistics for `month` ("YYYY-MM", Baku time) and the month before.

    One query: from the start of the previous month to 24 hours after the end of this one
    (for nudges near the end of the month). Raises ValueError for a badly formed month.
    """
    start, _ = month_bounds(previous_month(month))
    _, end = month_bounds(month)
    events = await store.find_activity(user_id, start, end + NUDGE_WINDOW)
    return build_stats(events, month)
