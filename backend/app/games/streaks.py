"""Game streaks: days in a row with at least one finished daily game (playing counts, not only solving).

Saved on the user as currentStreak, longestStreak and lastStreakDate ("YYYY-MM-DD", Baku time).
The word game uses this now; Sudoku will call record_game_day() the same way.
"""
from datetime import date, timedelta

from app import store


def next_streak(current: int, longest: int, last: str | None, day: date) -> tuple[int, int]:
    """The streak after playing on `day`: unchanged if already played that day, +1 if the last
    game was the day before, otherwise a new streak of 1. longestStreak never goes down."""
    if last == day.isoformat():
        return current, longest
    current = current + 1 if last == (day - timedelta(days=1)).isoformat() else 1
    return current, max(longest, current)


def shown_streak(saved: dict | None, today: date) -> dict:
    """{current, longest} to show today. The saved currentStreak is only still alive if the last
    game was today or yesterday; after a longer gap it shows 0 until the next game."""
    if saved is None:
        return {"current": 0, "longest": 0}
    last = saved["lastStreakDate"]
    alive = last in (today.isoformat(), (today - timedelta(days=1)).isoformat())
    return {"current": saved["currentStreak"] if alive else 0, "longest": saved["longestStreak"]}


async def record_game_day(user_id: str, day: date) -> dict:
    """Count `day` as a game day for the user and return the new {current, longest}.

    The save only applies if nobody changed the streak since we read it (e.g. a word game and a
    Sudoku finished at the same moment); otherwise read it again and recount.
    """
    while True:
        saved = await store.get_streak(user_id)
        if saved is None:  # the account was deleted mid-game: nothing to count
            return {"current": 0, "longest": 0}
        last = saved["lastStreakDate"]
        current, longest = next_streak(saved["currentStreak"], saved["longestStreak"], last, day)
        if last == day.isoformat():
            return {"current": current, "longest": longest}
        if await store.save_streak(user_id, last, current, longest, day.isoformat()):
            return {"current": current, "longest": longest}
