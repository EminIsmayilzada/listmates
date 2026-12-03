"""app/report_stats.py: monthly numbers from hand-made activity events. Times are Baku unless noted."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import report_stats
from app.models import ActivityEvent
from app.report_stats import build_stats, compute_stats, count_stats, month_bounds
from app.scheduler import TIMEZONE as BAKU

DEC = "2026-12"
# 1 December 2026 is a Tuesday, 7 December a Monday.
assert date(2026, 12, 7).weekday() == 0


def baku(day: int, hour: int = 12, minute: int = 0, month: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=BAKU)


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def ev(type_: str, at: datetime, item: str | None = None, **data) -> dict:
    return {"type": type_, "createdAt": at, "itemId": item, "data": data}


def done(at, item="item_1"):
    return ev("task_completed", at, item)


# --- Counts and completion rate ---------------------------------------------

def test_counts():
    events = [
        ev("task_created", baku(1)), ev("task_created", baku(2)), ev("task_created", baku(3)),
        done(baku(2)), done(baku(4)),
        ev("task_missed", baku(5, 23, 59)),
        ev("nudge_received", baku(6), "item_9"),
        ev("game_played", baku(6), kind="word", solved=True, score=80),
        ev("task_created", baku(20, month=11)),  # November: not counted
    ]
    stats = count_stats(events, DEC)
    assert stats["month"] == DEC
    assert stats["tasksCreated"] == 3
    assert stats["tasksCompleted"] == 2
    assert stats["tasksMissed"] == 1
    assert stats["completionRate"] == 67
    assert stats["nudgesReceived"] == 1
    assert stats["gameDaysPlayed"] == 1
    assert stats["gamesSolved"] == 1


def test_empty_month():
    stats = count_stats([], DEC)
    assert stats == {
        "month": DEC, "tasksCreated": 0, "tasksCompleted": 0, "tasksMissed": 0, "completionRate": None,
        "activeDays": 0, "bestStreak": 0, "completedByWeekday": [0] * 7, "bestWeekday": None,
        "bestHour": None, "nudgesReceived": 0, "nudgedCompletedWithin24h": 0,
        "gameDaysPlayed": 0, "gamesSolved": 0,
    }


def test_no_on_time_rate_is_invented():
    assert not any("time" in key.lower() and key != "bestHour" for key in count_stats([], DEC))


@pytest.mark.parametrize("completed, missed, rate", [
    (0, 0, None),   # nothing to rate
    (2, 1, 67),
    (1, 2, 33),
    (1, 7, 13),     # 12.5 rounds half up
    (0, 3, 0),
    (4, 0, 100),
])
def test_completion_rate(completed, missed, rate):
    events = [done(baku(1 + i)) for i in range(completed)] + \
             [ev("task_missed", baku(1 + i)) for i in range(missed)]
    assert count_stats(events, DEC)["completionRate"] == rate


# --- Baku month boundaries ---------------------------------------------------

def test_month_bounds_in_utc():
    assert month_bounds(DEC) == (utc("2026-11-30T20:00:00Z"), utc("2026-12-31T20:00:00Z"))
    assert month_bounds("2027-01")[0] == utc("2026-12-31T20:00:00Z")


@pytest.mark.parametrize("moment, month", [
    ("2026-11-30T21:00:00Z", "2026-12"),  # 01:00 on 1 December in Baku
    ("2026-11-30T20:00:00Z", "2026-12"),  # midnight exactly
    ("2026-11-30T19:59:59Z", "2026-11"),
    ("2026-12-31T19:59:59Z", "2026-12"),
    ("2026-12-31T20:00:00Z", "2027-01"),
])
def test_baku_month_boundaries(moment, month):
    events = [ev("task_created", utc(moment))]
    for candidate in ("2026-11", "2026-12", "2027-01"):
        assert count_stats(events, candidate)["tasksCreated"] == (1 if candidate == month else 0)


def test_naive_datetimes_are_utc():
    # mongomock (and MongoDB without tz_aware) give naive datetimes, which are UTC.
    assert count_stats([ev("task_created", datetime(2026, 11, 30, 21, 0))], DEC)["tasksCreated"] == 1


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "26-12", "", "2026/12", "2026-00"])
def test_bad_month(month):
    with pytest.raises(ValueError):
        count_stats([], month)


# --- Active days and best streak --------------------------------------------

def test_active_days_and_best_streak():
    days = [1, 2, 3, 5, 7, 8]
    events = [done(baku(day)) for day in days] + [done(baku(2, 18))]  # two on the 2nd: still one day
    events.append(ev("task_created", baku(4)))  # not a completion: the 4th stays inactive
    stats = count_stats(events, DEC)
    assert stats["activeDays"] == 6
    assert stats["bestStreak"] == 3


def test_streak_uses_baku_days():
    # 23:30 on 1 December and 00:30 on 2 December in Baku: two days in a row (one UTC day).
    events = [done(utc("2026-12-01T19:30:00Z")), done(utc("2026-12-01T20:30:00Z"))]
    stats = count_stats(events, DEC)
    assert stats["activeDays"] == 2
    assert stats["bestStreak"] == 2


def test_streak_stays_inside_the_month():
    events = [done(baku(30, month=11)), done(baku(1)), done(baku(2))]
    assert count_stats(events, DEC)["bestStreak"] == 2


# --- Weekday and hour --------------------------------------------------------

def test_weekday_and_hour():
    events = [
        done(baku(7, 9, 30)), done(baku(14, 9, 5)), done(baku(21, 22)),  # 3 Mondays
        done(baku(1, 9, 59)),                                            # a Tuesday
        done(baku(6, 15)),                                               # a Sunday
    ]
    stats = count_stats(events, DEC)
    assert stats["completedByWeekday"] == [3, 1, 0, 0, 0, 0, 1]
    assert stats["bestWeekday"] == "Monday"
    assert stats["bestHour"] == 9


def test_hour_is_baku_time():
    # 05:30 UTC is 09:30 in Baku (UTC+4).
    assert count_stats([done(utc("2026-12-03T05:30:00Z"))], DEC)["bestHour"] == 9


def test_ties_pick_the_earliest():
    events = [done(baku(2, 18)), done(baku(1, 7))]  # Wednesday 18:00, Tuesday 07:00
    stats = count_stats(events, DEC)
    assert stats["bestWeekday"] == "Tuesday"
    assert stats["bestHour"] == 7


def test_only_completions_count_for_weekday_and_hour():
    stats = count_stats([ev("task_created", baku(7, 9)), ev("task_missed", baku(7, 23, 59))], DEC)
    assert stats["bestWeekday"] is None
    assert stats["bestHour"] is None


# --- Nudges ------------------------------------------------------------------

def test_nudged_completed_within_24h():
    nudge_time = baku(10, 8)
    events = [
        ev("nudge_received", nudge_time, "item_1"), done(nudge_time + timedelta(hours=23), "item_1"),  # yes
        ev("nudge_received", nudge_time, "item_2"), done(nudge_time + timedelta(hours=25), "item_2"),  # too late
        ev("nudge_received", nudge_time, "item_3"), done(nudge_time + timedelta(hours=1), "item_4"),   # other task
        ev("nudge_received", nudge_time, "item_5"), done(nudge_time - timedelta(hours=1), "item_5"),   # before
        ev("nudge_received", nudge_time, None), done(nudge_time + timedelta(hours=1), None),           # no task
        ev("nudge_received", nudge_time, "item_6"), done(nudge_time + timedelta(hours=24), "item_6"),  # exactly 24 h
    ]
    stats = count_stats(events, DEC)
    assert stats["nudgesReceived"] == 6
    assert stats["nudgedCompletedWithin24h"] == 2


def test_two_nudges_for_one_completion_both_count():
    events = [ev("nudge_received", baku(10, 8), "item_1"), ev("nudge_received", baku(10, 9), "item_1"),
              done(baku(10, 10), "item_1")]
    assert count_stats(events, DEC)["nudgedCompletedWithin24h"] == 2


def test_nudge_completed_early_next_month_counts():
    events = [ev("nudge_received", baku(31, 22), "item_1"), done(baku(1, 10, month=1, year=2027), "item_1")]
    stats = count_stats(events, DEC)
    assert stats["nudgedCompletedWithin24h"] == 1
    assert stats["tasksCompleted"] == 0  # the completion itself belongs to January


# --- Games -------------------------------------------------------------------

def test_games():
    events = [
        ev("game_played", baku(3, 9), kind="word", solved=True),
        ev("game_played", baku(3, 20), kind="sudoku", solved=False),
        ev("game_played", baku(4), kind="word", solved=True),
        ev("game_played", baku(5), kind="sudoku"),  # no "solved": not solved
    ]
    stats = count_stats(events, DEC)
    assert stats["gameDaysPlayed"] == 3
    assert stats["gamesSolved"] == 2


# --- Previous month ----------------------------------------------------------

def test_previous_month():
    events = [done(baku(15, month=11)), ev("task_missed", baku(16, month=11)), done(baku(3))]
    stats = build_stats(events, DEC)
    assert stats["tasksCompleted"] == 1
    previous = stats["previous"]
    assert previous["month"] == "2026-11"
    assert previous["tasksCompleted"] == 1
    assert previous["tasksMissed"] == 1
    assert previous["completionRate"] == 50
    assert "completedByWeekday" not in previous
    assert "previous" not in previous
    assert set(previous) == set(stats) - {"completedByWeekday", "previous"}


def test_previous_month_of_january():
    assert report_stats.previous_month("2027-01") == "2026-12"
    assert build_stats([], "2027-01")["previous"]["month"] == "2026-12"


# --- From the database -------------------------------------------------------

def test_compute_stats_reads_only_this_user_and_these_months(client):
    async def save():
        await ActivityEvent.insert_many([
            ActivityEvent(userId="user-a", type="task_completed", itemId="item_1",
                          createdAt=utc("2026-11-30T21:00:00Z")),       # December in Baku
            ActivityEvent(userId="user-a", type="task_missed", itemId="item_2",
                          createdAt=utc("2026-11-30T19:00:00Z")),       # November in Baku
            ActivityEvent(userId="user-a", type="task_created", createdAt=utc("2026-09-15T10:00:00Z")),  # too old
            ActivityEvent(userId="user-a", type="nudge_received", itemId="item_3",
                          createdAt=utc("2026-12-31T18:00:00Z")),
            ActivityEvent(userId="user-a", type="task_completed", itemId="item_3",
                          createdAt=utc("2027-01-01T06:00:00Z")),       # January, 12 h after the nudge
            ActivityEvent(userId="user-b", type="task_completed", itemId="item_9",
                          createdAt=utc("2026-12-05T10:00:00Z")),       # someone else
        ])
    client.portal.call(save)

    stats = client.portal.call(compute_stats, "user-a", DEC)
    assert stats["tasksCompleted"] == 1
    assert stats["tasksMissed"] == 0
    assert stats["nudgesReceived"] == 1
    assert stats["nudgedCompletedWithin24h"] == 1
    assert stats["bestHour"] == 1  # 21:00 UTC is 01:00 in Baku
    assert stats["previous"]["tasksMissed"] == 1
    assert stats["previous"]["tasksCreated"] == 0
